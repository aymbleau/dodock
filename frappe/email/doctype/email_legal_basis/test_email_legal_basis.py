# @dokos
import frappe
from frappe.tests import IntegrationTestCase


class TestEmailLegalBasis(IntegrationTestCase):
	def test_title_is_unique(self):
		title = f"_Test Legal Basis {frappe.generate_hash(length=8)}"
		frappe.get_doc({"doctype": "Email Legal Basis", "title": title}).insert()
		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc({"doctype": "Email Legal Basis", "title": title}).insert()
