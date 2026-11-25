# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Automation (Auto Repeat).

Covers the three fork specificities that the upstream permission port (PR #42604,
ft-pr-42604 / MR !10872) silently reverted to upstream's shape: the `document_title`
title-field population, the `submit_after_creation` fieldname the fork never renamed,
and the Auto Repeat Log written on the single-document notification branch.

Plus the two the follow-up port (PR #42682, ft-pr-42682 / MR !11125) landed on: the
System-Manager-only permission rule the fork ships on Auto Repeat, and the ordering that
keeps the fork's Auto Repeat Log purge behind on_trash()'s new permission check.

Plus the runtime bindings the invoice-period port (PR #44189, ft-pr-44189 / MR !11793)
deleted: the ``add_auto_repeat_log()`` method and the date helpers ``AutoRepeatScheduler``
calls.

Plus the ``repeat_on_days`` field definition the attach-print port (PR #47228,
ft-pr-47228 / MR !13068) replaced in auto_repeat.json.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import ast
import inspect
import json

import frappe
from frappe.automation.doctype.auto_repeat.auto_repeat import AutoRepeat, AutoRepeatScheduler
from frappe.automation.doctype.auto_repeat.test_auto_repeat import add_custom_fields
from frappe.tests.utils import FrappeTestCase
from frappe.utils import getdate, today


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

	def test_no_auto_repeat_method_reads_the_upstream_fieldname(self):
		reads = sorted(
			{
				node.lineno
				for node in ast.walk(ast.parse(inspect.getsource(AutoRepeat)))
				if isinstance(node, ast.Attribute)
				and node.attr == "submit_on_creation"
				and isinstance(node.value, ast.Name)
				and node.value.id == "self"
			}
		)
		self.assertEqual(
			reads,
			[],
			"@dokos: AutoRepeat reads `self.submit_on_creation`; the fork's field is "
			"`submit_after_creation` (upstream validate_attach_print, PR #47228).",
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


class TestDokosAutoRepeatFieldDefinitions(FrappeTestCase):
	"""@dokos: every fieldname in Auto Repeat's ``field_order`` keeps its field definition.

	The fork's ``repeat_on_days`` Table (Auto Repeat Day) is the last entry of ``fields``.
	The PR #47228 port (attach print, ft-pr-47228 / MR !13068) appended upstream's
	``attach_print`` at the same place and ``-Xtheirs`` replaced the fork's definition with
	it, while ``field_order`` and ``AutoRepeatScheduler`` kept using ``repeat_on_days``.
	The weekly schedule then loses its days field on migrate.
	"""

	def test_field_order_entries_are_all_defined(self):
		path = frappe.get_app_path("frappe", "automation", "doctype", "auto_repeat", "auto_repeat.json")
		with open(path) as f:
			doctype = json.load(f)
		defined = {df["fieldname"] for df in doctype["fields"]}
		self.assertEqual(
			[fieldname for fieldname in doctype["field_order"] if fieldname not in defined],
			[],
			"@dokos: auto_repeat.json lists fields in field_order with no definition.",
		)

	def test_repeat_on_days_is_a_table_of_auto_repeat_days(self):
		field = frappe.get_meta("Auto Repeat").get_field("repeat_on_days")
		self.assertIsNotNone(field, "@dokos: Auto Repeat lost its `repeat_on_days` field.")
		self.assertEqual((field.fieldtype, field.options), ("Table", "Auto Repeat Day"))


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


class TestDokosAutoRepeatRuntimeBindings(AutoRepeatFixture):
	"""@dokos: the fork's Auto Repeat code paths keep the names they call at runtime.

	The PR #44189 port (invoice period from the reference document) was cherry-picked with
	``-Xtheirs``. Upstream's side of the conflict deleted three things the fork still calls:

	- the ``add_auto_repeat_log()`` method, while both ``# @dokos`` call sites in
	  ``create_documents()`` stayed (``TestDokosAutoRepeatLog`` only checks the call sites);
	- the ``add_months`` / ``add_years`` / ``add_to_date`` / ``cint`` / ``get_first_day`` /
	  ``get_last_day`` imports that the fork-only ``AutoRepeatScheduler`` uses;
	- and it did not import ``month_diff`` / ``relativedelta``, which upstream's new period
	  code uses.

	Mode A: the module imports fine, and every scheduled run then fails with ``NameError`` or
	``AttributeError``. ``create_documents()`` catches the error and disables the Auto Repeat.
	"""

	def _make_auto_repeat(self, **kwargs):
		todo = self._make_todo("dokos guard — runtime bindings")
		return todo, frappe.get_doc(
			doctype="Auto Repeat",
			reference_doctype="ToDo",
			reference_document=todo.name,
			frequency="Daily",
			start_date=today(),
			**kwargs,
		).insert(ignore_permissions=True)

	def test_add_auto_repeat_log_writes_a_log(self):
		todo, auto_repeat = self._make_auto_repeat()
		auto_repeat.add_auto_repeat_log(todo)

		self.assertTrue(
			frappe.db.exists(
				"Auto Repeat Log",
				{"auto_repeat": auto_repeat.name, "generated_docname": todo.name, "docstatus": 1},
			),
			"@dokos: add_auto_repeat_log() must record a submitted Auto Repeat Log.",
		)

	def test_scheduler_resolves_every_frequency(self):
		weekly_days = [frappe._dict(day="Wednesday")]
		cases = [
			(dict(frequency="Monthly", repeat_on_last_day=1), "2025-01-01", "2025-02-28"),
			(dict(frequency="Monthly", repeat_on_day=5), "2025-01-15", "2025-02-05"),
			(dict(frequency="Quarterly"), "2025-01-01", "2025-04-01"),
			(dict(frequency="Yearly"), "2025-01-01", "2026-01-01"),
			(dict(frequency="Weekly", repeat_on_days=weekly_days), "2025-01-06", "2025-01-15"),
			(dict(frequency="Fortnightly"), "2025-01-01", "2025-01-15"),
		]
		for settings, start, expected in cases:
			with self.subTest(**{k: v for k, v in settings.items() if k != "repeat_on_days"}):
				scheduler = AutoRepeatScheduler(frappe._dict(start_date=start, **settings))
				self.assertEqual(getdate(scheduler.get_next_date(start)), getdate(expected))

	def test_period_is_set_for_month_based_frequencies(self):
		auto_repeat = frappe._dict(
			frequency="Monthly", start_date=getdate("2025-01-01"), next_schedule_date="2025-03-01"
		)
		new_doc = frappe._dict(meta=frappe._dict(get_field=lambda fieldname: True))
		new_doc.set = new_doc.__setitem__
		reference_doc = frappe._dict(
			from_date=getdate("2025-01-01"),
			posting_date=getdate("2025-01-01"),
			meta=frappe._dict(fields=[frappe._dict(fieldname="posting_date", fieldtype="Date", reqd=1)]),
		)

		AutoRepeat.set_auto_repeat_period(auto_repeat, new_doc, reference_doc)

		self.assertEqual((new_doc.from_date, new_doc.to_date), (getdate("2025-03-01"), getdate("2025-03-31")))


class TestDokosAutoRepeatRoleFixture(FrappeTestCase):
	"""@dokos: the fork's Auto Repeat DocType grants System Manager and nothing else.

	Upstream's ``auto_repeat.json`` also grants ``Accounts Manager`` and ``Accounts User``
	— ERPNext roles that do not exist in Dodock, the framework. ``a29ac30640``
	("fix: Remove Dokos specific roles") stripped them, and the fork has shipped a
	single System-Manager rule ever since.

	Nothing crashes when a port re-imports upstream's JSON: the roles are simply created
	implicitly and every ERPNext "Accounts User" silently gains full rights on every
	Auto Repeat in the site — a permission widening no one asked for (Mode B, untagged,
	and invisible in a Python diff).

	The reverse direction bites too, and did: upstream PR #42682's new reference-permission
	tests assume ``Accounts User`` can write and delete an Auto Repeat because *their*
	fixture grants it. On the fork it cannot, so both tests failed on their preconditions
	until ``create_user_without_reference_access()`` was taught to grant the role
	explicitly (see ``grant_auto_repeat_access()`` in test_auto_repeat.py).
	"""

	def test_shipped_permissions_name_only_framework_roles(self):
		path = frappe.get_app_path("frappe", "automation", "doctype", "auto_repeat", "auto_repeat.json")
		with open(path) as f:
			roles = {perm["role"] for perm in json.load(f)["permissions"]}

		self.assertEqual(
			roles,
			{"System Manager"},
			"@dokos: auto_repeat.json must grant System Manager only — upstream's "
			"Accounts Manager / Accounts User rules are ERPNext roles the framework does not ship "
			"(a29ac30640). Re-importing upstream's JSON silently widens who may edit every "
			"Auto Repeat, and breaks the reference-permission tests' preconditions.",
		)


class TestDokosAutoRepeatOnTrashPermissionOrder(FrappeTestCase):
	"""@dokos: on_trash() purges the fork-only Auto Repeat Log — never before the permission check.

	``on_trash()`` cancels and force-deletes every ``Auto Repeat Log`` of the record; that
	whole block is fork-only (upstream has no such DocType). Upstream PR #42682 then added
	``self.validate_reference_permission()`` as the *first* statement of on_trash, so a user
	without write access to the reference document is stopped before anything is destroyed.

	Those two only coexist safely in that order. A later port that reproduces upstream's
	on_trash and re-appends the fork's log cleanup above the check — or moves the check down
	to sit next to the unlink it guards — would have a denied delete still cancel and
	force-delete the auto repeat history first. ``force=True`` deletes do not come back.
	"""

	def test_permission_check_runs_before_the_auto_repeat_log_purge(self):
		body = ast.parse(inspect.getsource(AutoRepeat.on_trash).strip()).body[0].body

		def calls(node):
			return {
				n.func.attr
				for n in ast.walk(node)
				if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
			}

		check_at = next(
			(i for i, stmt in enumerate(body) if "validate_reference_permission" in calls(stmt)),
			None,
		)
		self.assertIsNotNone(
			check_at, "on_trash() no longer checks the reference document's write permission"
		)

		purge_at = next(
			(i for i, stmt in enumerate(body) if "Auto Repeat Log" in ast.dump(stmt)),
			None,
		)
		self.assertIsNotNone(
			purge_at,
			"@dokos: on_trash() must still purge the record's Auto Repeat Logs (fork-only DocType).",
		)

		self.assertLess(
			check_at,
			purge_at,
			"@dokos: validate_reference_permission() must run before the Auto Repeat Log purge — "
			"otherwise a delete the fork is about to refuse has already force-deleted the history.",
		)
