# Copyright (c) 2021, Frappe Technologies and Contributors
# License: MIT. See LICENSE
import json  # @dokos

import frappe
from frappe.core.doctype.doctype.test_doctype import new_doctype  # @dokos
from frappe.tests import IntegrationTestCase

TARGET_DOCTYPE = "Test Print Heading Target"  # @dokos


# @dokos: automatic print heading from a condition
class TestPrintHeading(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if not frappe.db.exists("DocType", TARGET_DOCTYPE):
			new_doctype(
				TARGET_DOCTYPE,
				fields=[
					{"fieldname": "title", "fieldtype": "Data", "label": "Title"},
					{"fieldname": "is_return", "fieldtype": "Check", "label": "Is Return"},
					{
						"fieldname": "select_print_heading",
						"fieldtype": "Link",
						"label": "Print Heading",
						"options": "Print Heading",
					},
				],
			).insert()

	def tearDown(self):
		frappe.db.rollback()

	def make_heading(self, **kwargs):
		return frappe.get_doc(
			{
				"doctype": "Print Heading",
				"print_heading": f"Test Heading {frappe.generate_hash(length=8)}",
				"document_type": TARGET_DOCTYPE,
				**kwargs,
			}
		).insert()

	def make_target(self, **kwargs):
		return frappe.get_doc({"doctype": TARGET_DOCTYPE, **kwargs}).insert()

	def test_filters_condition_sets_heading(self):
		heading = self.make_heading(
			condition_type="Filters", filters=json.dumps([[TARGET_DOCTYPE, "is_return", "=", 1]])
		)
		self.assertEqual(self.make_target(is_return=1).select_print_heading, heading.name)
		self.assertFalse(self.make_target(is_return=0).select_print_heading)

	def test_python_condition_sets_heading(self):
		heading = self.make_heading(condition_type="Python", condition='doc.title == "Proforma"')
		self.assertEqual(self.make_target(title="Proforma").select_print_heading, heading.name)
		self.assertFalse(self.make_target(title="Other").select_print_heading)

	def test_manual_heading_is_kept(self):
		self.make_heading(condition_type="Python", condition="doc.is_return")
		manual = self.make_heading(document_type=None)
		doc = self.make_target(is_return=1, select_print_heading=manual.name)
		self.assertEqual(doc.select_print_heading, manual.name)

	def test_heading_without_condition_is_not_applied(self):
		self.make_heading(condition_type="Filters", filters="[]")
		self.make_heading(condition_type="Python", condition="")
		self.assertFalse(self.make_target(title="Anything").select_print_heading)

	def test_failing_condition_does_not_block_save(self):
		self.make_heading(condition_type="Python", condition="doc.title.startswith('Z')")
		self.assertFalse(self.make_target().select_print_heading)

	def test_invalid_settings_are_rejected(self):
		self.assertRaises(
			frappe.ValidationError, self.make_heading, condition_type="Python", condition="doc.title =="
		)
		self.assertRaises(frappe.ValidationError, self.make_heading, document_type="ToDo")
