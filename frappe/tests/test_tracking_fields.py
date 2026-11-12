# @dokos
# Copyright (c) 2026, Dokos SAS and Contributors
# License: MIT. See LICENSE

import frappe
from frappe.core.doctype.doctype.test_doctype import new_doctype
from frappe.desk.listview import get_group_by_count
from frappe.desk.reportview import get
from frappe.model import get_tracking_fields
from frappe.tests import IntegrationTestCase


class TestTrackingFields(IntegrationTestCase):
	"""_submitted, _submitted_by and _printed can be read in lists and reports."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.doctype = new_doctype(
			is_submittable=1,
			track_print=1,
			permissions=[{"role": "All", "read": 1, "write": 1, "create": 1, "submit": 1}],
		).insert(ignore_if_duplicate=True)
		cls.addClassCleanup(frappe.delete_doc, "DocType", cls.doctype.name, force=True)
		frappe.db.commit()

	def setUp(self):
		previous_form_dict = frappe.local.form_dict
		self.addCleanup(setattr, frappe.local, "form_dict", previous_form_dict)
		self.addCleanup(frappe.set_user, "Administrator")
		self.doc = frappe.get_doc(doctype=self.doctype.name, some_fieldname="tracked").insert()
		self.doc.submit()

	def test_get_tracking_fields_follows_the_doctype(self):
		self.assertEqual(
			get_tracking_fields(frappe.get_meta(self.doctype.name)),
			("_submitted", "_submitted_by", "_printed"),
		)
		self.assertEqual(get_tracking_fields(frappe.get_meta("ToDo")), ())

	def test_user_can_read_and_filter_tracking_fields(self):
		frappe.set_user("test1@example.com")
		rows = frappe.get_list(
			self.doctype.name,
			fields=["name", "_submitted", "_submitted_by", "_printed"],
			filters={"_submitted_by": "Administrator", "name": self.doc.name},
			order_by="_submitted desc",
		)
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0]._submitted_by, "Administrator")
		self.assertIsNotNone(rows[0]._submitted)

	def test_report_view_and_group_by(self):
		frappe.set_user("test1@example.com")
		frappe.local.form_dict = frappe._dict(
			doctype=self.doctype.name,
			fields=[f"`tab{self.doctype.name}`.`name`", f"`tab{self.doctype.name}`.`_submitted_by`"],
			filters=[[self.doctype.name, "_submitted", "is", "set"]],
		)
		result = get()
		self.assertIn("_submitted_by", result["keys"])
		self.assertIn(self.doc.name, [row[0] for row in result["values"]])

		counts = get_group_by_count(self.doctype.name, [], "_submitted_by")
		self.assertIn("Administrator", [row.name for row in counts])

	def test_tracking_fields_are_refused_where_missing(self):
		frappe.set_user("test1@example.com")
		frappe.get_doc(doctype="ToDo", description="tracking fields").insert()
		rows = frappe.get_list("ToDo", fields=["name", "_submitted"], limit=1)
		self.assertTrue(rows)
		self.assertNotIn("_submitted", rows[0])
		with self.assertRaises(ValueError):
			get_group_by_count("ToDo", [], "_submitted_by")
