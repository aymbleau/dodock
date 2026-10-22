# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Document model (frappe/model/document.py).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import ast
import inspect
import textwrap
from collections import Counter
from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase

DOCUMENT_PY = Path(frappe.get_app_path("frappe", "model", "document.py"))


class TestDokosDocumentModelMerge(FrappeTestCase):
	"""@dokos: fork code of BaseDocument and Document must survive their merge.

	Upstream #44765 merged ``BaseDocument`` into ``Document``: ``base_document.py`` became a
	re-export shim and ``document.py`` holds both classes' code. The port
	(ft-pr-44765/v5-dev, dokos/dodock!12093) resolved the conflicts to the upstream side, which
	dropped every fork change of both files and pasted the controller helpers in twice (the
	second, upstream copy overriding the fork one). Nothing crashed at import; submit, link
	validation, search titles and realtime list updates broke at runtime. These guards fail if
	a fork change of the merged module is dropped again.
	"""

	def test_module_defines_each_helper_once(self):
		# A duplicated top-level def is the signature of a conflict resolved by pasting both
		# sides: the last definition silently wins. get_doc is the only legit @overload group.
		tree = ast.parse(DOCUMENT_PY.read_text())
		names = Counter(node.name for node in tree.body if isinstance(node, ast.FunctionDef | ast.ClassDef))
		duplicates = {name: count for name, count in names.items() if count > 1 and name != "get_doc"}
		self.assertFalse(duplicates, f"@dokos: frappe/model/document.py defines these twice: {duplicates}")

	def test_base_document_shim_reexports_document(self):
		from frappe.model import base_document, document

		self.assertIs(base_document.BaseDocument, document.Document)
		self.assertIs(base_document.get_controller, document.get_controller)
		# Pickles of extended doctypes made before the merge reference this path.
		self.assertIs(base_document._reconstruct_extended_instance, document._reconstruct_extended_instance)

	def test_unpickling_keeps_the_doctype_for_computed_tables(self):
		# Fork fix: the doctype is pickled with extended instances, so unpickling can wrap the
		# computed child table properties of a class built in a fresh process.
		from frappe.model.document import _reconstruct_extended_instance

		self.assertIn("doctype", inspect.signature(_reconstruct_extended_instance).parameters)

	def test_fork_methods_and_parameters_exist(self):
		from frappe.model import document
		from frappe.model.document import Document

		# Callers outside the module: desk/search.py, communication.py, model/naming.py.
		for method in ("get_virtual_field_value", "_prefetch_link_values"):
			self.assertTrue(hasattr(Document, method), f"@dokos: Document.{method}() was dropped")
		expected_params = {
			"get_invalid_links": "link_value_cache",
			"set_new_name": "draft_name",
			"notify_update": "all_users",
		}
		for method, param in expected_params.items():
			self.assertIn(
				param,
				inspect.signature(getattr(Document, method)).parameters,
				f"@dokos: Document.{method}() lost its `{param}` parameter",
			)
		self.assertTrue(callable(getattr(document, "get_docs", None)), "@dokos: get_docs() was dropped")

	def test_fork_behaviour_stays_in_its_methods(self):
		# Source-level checks for fork branches that need a full submit/insert cycle to
		# exercise. Each pair is (method, snippet that carries the fork behaviour).
		from frappe.model.document import Document

		expected = [
			("insert", "draft_name="),  # name_after_submit: insert under a draft name
			("_save", "name_after_submit"),  # ... then rename to the final name on submit
			("_save", "self.add_submitted_record()"),
			("_save", "self.register_seal()"),
			("_validate_links", "self._prefetch_link_values()"),
			("get_valid_dict", "self.get_virtual_field_value(df)"),
			("_validate_code_fields", '"PythonBlock"'),
			("check_if_latest", '_("Error: {1} {0} has been modified after you have opened it")'),
		]
		for method, snippet in expected:
			source = inspect.getsource(getattr(Document, method))
			# assertTrue, not assertIn: a failure would otherwise dump the whole method
			self.assertTrue(snippet in source, f"@dokos: Document.{method}() lost `{snippet}`")

	def test_as_dict_keeps_the_draft_name(self):
		doc = frappe.new_doc("ToDo")
		doc._draft_name = "draft-name"
		self.assertEqual(doc.as_dict().get("_draft_name"), "draft-name")

	def test_doc_event_handler_with_type_checking_annotation(self):
		# Python 3.14 evaluates annotations in inspect.signature(); a handler annotated with a
		# TYPE_CHECKING-only type must not raise NameError when hooks are dispatched.
		from frappe.model.document import _accepts_method_argument

		namespace = {}
		exec(
			textwrap.dedent(
				"""
				def handler(doc: UndefinedTypeCheckingOnly, method=None):
					pass
				"""
			),
			namespace,
		)
		try:
			self.assertTrue(_accepts_method_argument(namespace["handler"]))
		except NameError:
			self.fail("@dokos: _accepts_method_argument() evaluates handler annotations")
