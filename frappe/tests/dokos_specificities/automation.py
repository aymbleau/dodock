# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Automation (Auto Repeat).

Covers the three fork specificities that the upstream permission port (PR #42604,
ft-pr-42604 / MR !10872) silently reverted to upstream's shape: the `document_title`
title-field population, the `submit_after_creation` fieldname the fork never renamed,
and the Auto Repeat Log written on the single-document notification branch.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import ast
import inspect

import frappe
from frappe.automation.doctype.auto_repeat.auto_repeat import AutoRepeat
from frappe.automation.doctype.auto_repeat.test_auto_repeat import add_custom_fields
from frappe.tests.utils import FrappeTestCase
from frappe.utils import today


class AutoRepeatFixture(FrappeTestCase):
	"""Auto Repeat writes back to `<reference>.auto_repeat`, a Custom Field that
	test_auto_repeat.py installs for ToDo. Install it here too (and drop it again), so these
	guards run standalone via --module frappe.tests.dokos_specificities.automation.
	"""

	@classmethod
	def setUpClass(cls):
		cls.custom_field = add_custom_fields()
		cls.addClassCleanup(cls.custom_field.delete)
		return super().setUpClass()

	def _make_todo(self, description="dokos auto repeat guard"):
		return frappe.get_doc(doctype="ToDo", description=description, assigned_by="Administrator").insert(
			ignore_permissions=True
		)


class TestDokosAutoRepeatReferenceTitle(AutoRepeatFixture):
	"""@dokos: Auto Repeat populates its own `document_title` title field.

	The fork's Auto Repeat DocType declares ``"title_field": "document_title"`` and fills
	it from the reference document via ``get_reference_title()``, called from
	``validate()``. Upstream frappe has neither the field nor the method.

	The PR #42604 port (auto repeat reference permissions) rewrote the head of
	``validate()`` against upstream's version: it inserted ``validate_reference_permission()``
	and, in the same hunk, dropped both the ``self.get_reference_title()`` call *and* the
	method definition — Mode A, an untagged fork specificity removed wholesale. Nothing
	crashes; every Auto Repeat simply renders untitled in list views, link fields and
	breadcrumbs, and an existing record's title silently stops tracking a renamed reference.
	"""

	def test_document_title_is_filled_from_the_reference_document(self):
		todo = self._make_todo("dokos guard — title source")
		auto_repeat = frappe.get_doc(
			doctype="Auto Repeat",
			reference_doctype="ToDo",
			reference_document=todo.name,
			frequency="Daily",
			start_date=today(),
		).insert(ignore_permissions=True)

		title_field = frappe.get_meta("ToDo").get_title_field() or "name"
		expected = frappe.db.get_value("ToDo", todo.name, title_field)

		self.assertEqual(
			auto_repeat.document_title,
			expected,
			"@dokos: validate() must call get_reference_title() so the Auto Repeat "
			"title_field `document_title` tracks the reference document.",
		)

	def test_validate_calls_get_reference_title(self):
		names = {
			node.func.attr
			for node in ast.walk(ast.parse(inspect.getsource(AutoRepeat.validate).strip()))
			if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
		}
		self.assertIn(
			"get_reference_title",
			names,
			"@dokos: AutoRepeat.validate() must keep the get_reference_title() call — "
			"upstream has no `document_title` field and ports drop it with the hunk.",
		)


class TestDokosAutoRepeatSubmitAfterCreation(AutoRepeatFixture):
	"""@dokos: the fork's fieldname stays `submit_after_creation`, not upstream's
	`submit_on_creation`.

	Upstream renamed the Check field to ``submit_on_creation``; the fork did not — the
	DocType JSON, ``auto_repeat.js`` (``toggle_submit_after_creation``), the generated
	``DF.Check`` annotation and ``make_new_document()``'s ``# @dokos`` submit line all use
	``submit_after_creation``.

	The PR #42604 port carried upstream's *context* lines into the fork and renamed
	``validate_submit_after_creation`` → ``validate_submit_on_creation`` along with its
	field read. ``Document`` defines no ``__getattr__``, so ``self.submit_on_creation``
	raises ``AttributeError`` — Mode B: it type-checks and imports fine, then every single
	Auto Repeat save blows up, since ``validate()`` calls it unconditionally.
	"""

	def test_fork_fieldname_is_the_one_in_the_doctype(self):
		fieldnames = {df.fieldname for df in frappe.get_meta("Auto Repeat").fields}
		self.assertIn("submit_after_creation", fieldnames)
		self.assertNotIn(
			"submit_on_creation",
			fieldnames,
			"@dokos: the fork never renamed this field; code must read `submit_after_creation`.",
		)

	def test_validation_reads_the_fork_fieldname(self):
		source = inspect.getsource(AutoRepeat.validate_submit_after_creation)
		self.assertIn("self.submit_after_creation", source)
		self.assertNotIn(
			"self.submit_on_creation",
			source,
			"@dokos: `submit_on_creation` does not exist on the fork's Auto Repeat — "
			"reading it raises AttributeError on every validate().",
		)

	def test_non_submittable_reference_raises_validation_error_not_attribute_error(self):
		todo = self._make_todo("dokos guard — submit after creation")
		self.assertFalse(frappe.get_meta("ToDo").is_submittable)

		auto_repeat = frappe.get_doc(
			doctype="Auto Repeat",
			reference_doctype="ToDo",
			reference_document=todo.name,
			submit_after_creation=1,
			frequency="Daily",
			start_date=today(),
		)
		# with the upstream fieldname in place this is an AttributeError, not a throw
		self.assertRaises(frappe.ValidationError, auto_repeat.insert, ignore_permissions=True)


class TestDokosAutoRepeatLog(FrappeTestCase):
	"""@dokos: create_documents() writes an Auto Repeat Log on *both* notification branches.

	``Auto Repeat Log`` is a fork-only DocType; ``create_documents()`` records one per
	generated document, in the multi-assignee loop *and* in the single-document ``else``
	branch — both lines carry a ``# @dokos`` marker.

	The PR #42604 port added upstream's owner-permission guard at the top of the same
	``try:`` block and, in that hunk, deleted the ``else`` branch's
	``self.add_auto_repeat_log(new_docs)  # @dokos`` while leaving the loop's copy intact —
	Mode A, and asymmetric: the branch that was lost is the *common* one (it runs whenever
	``generate_separate_documents_for_each_assignee`` is off), so auto repeat history simply
	stopped being recorded for ordinary schedules while the marker count still looked nearly
	right.
	"""

	def _notify_branch(self):
		"""Return the `if isinstance(new_docs, list): ... else: ...` If node that guards the
		two notification/logging branches inside create_documents()."""
		tree = ast.parse(inspect.getsource(AutoRepeat.create_documents).strip())
		for node in ast.walk(tree):
			if (
				isinstance(node, ast.If)
				and isinstance(node.test, ast.Call)
				and isinstance(node.test.func, ast.Name)
				and node.test.func.id == "isinstance"
				and "send_notification" in ast.dump(node)
			):
				return node
		self.fail("create_documents() no longer has the isinstance(new_docs, list) branch")

	@staticmethod
	def _calls(nodes):
		found = set()
		for statement in nodes:
			for node in ast.walk(statement):
				if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
					found.add(node.func.attr)
		return found

	def test_both_notification_branches_log(self):
		branch = self._notify_branch()

		self.assertIn(
			"add_auto_repeat_log",
			self._calls(branch.body),
			"@dokos: the multi-document branch must record an Auto Repeat Log.",
		)
		self.assertIn(
			"add_auto_repeat_log",
			self._calls(branch.orelse),
			"@dokos: the single-document branch must record an Auto Repeat Log too — "
			"this is the branch that runs for ordinary (non per-assignee) schedules.",
		)
