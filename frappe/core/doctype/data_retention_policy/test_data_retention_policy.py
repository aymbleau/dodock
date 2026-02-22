# Copyright (c) 2026, Dokos SAS and Contributors
# For license information, please see license.txt

from typing import TYPE_CHECKING

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, nowdate

if TYPE_CHECKING:
	from frappe.core.doctype.data_retention_policy.data_retention_policy import (
		DataRetentionPolicy,
	)


class TestDataRetentionPolicy(IntegrationTestCase):
	def setUp(self):
		frappe.db.delete("Data Retention Policy")
		frappe.db.delete("Data Retention Log")

	def create_policy(self, doctype, period=365):
		policy = frappe.get_doc(
			{
				"doctype": "Data Retention Policy",
				"doc_type": doctype,
				"action_type": "Anonymize",
				"data_retention_period": period,
				"reference_date": "Document Creation",
			}
		)
		policy.insert()
		return policy

	def set_pii_fields(self, doctype, fieldnames):
		meta = frappe.get_meta(doctype)
		for fieldname in fieldnames:
			field = meta.get_field(fieldname)
			if field:
				field.is_personal_identification_data = 1

	def test_user_anonymization(self):
		user_name = "test_user_anonymize@example.com"
		if frappe.db.exists("User", user_name):
			frappe.delete_doc("User", user_name)

		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": user_name,
				"first_name": "John",
				"last_name": "Doe",
				"mobile_no": "0612345678",
				"gender": "Male",
				"birth_date": "1990-01-01",
			}
		).insert(ignore_permissions=True)

		self.set_pii_fields("User", ["first_name", "last_name", "mobile_no", "birth_date"])

		frappe.db.set_value("User", user.name, "creation", add_days(nowdate(), -400))

		policy: "DataRetentionPolicy" = self.create_policy("User")
		policy.execute_policy()

		user.reload()
		self.assertNotEqual(user.first_name, "John")
		self.assertNotEqual(user.last_name, "Doe")
		self.assertNotEqual(user.mobile_no, "0612345678")
		self.assertNotEqual(getdate(user.birth_date), getdate("1990-01-01"))

	def test_contact_anonymization(self):
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Jane",
				"last_name": "Smith",
				"email_id": "jane.smith@example.com",
				"phone": "0123456789",
			}
		).insert(ignore_permissions=True)

		self.set_pii_fields("Contact", ["first_name", "last_name", "email_id", "phone"])

		frappe.db.set_value("Contact", contact.name, "creation", add_days(nowdate(), -400))

		policy: "DataRetentionPolicy" = self.create_policy("Contact")
		policy.execute_policy()

		contact.reload()
		self.assertNotEqual(contact.first_name, "Jane")
		self.assertNotEqual(contact.last_name, "Smith")
		self.assertNotEqual(contact.email_id, "jane.smith@example.com")
		self.assertNotEqual(contact.phone, "0123456789")

	def test_customer_anonymization(self):
		if not frappe.db.exists("DocType", "Customer"):
			return

		customer = frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": "Test Customer",
				"customer_type": "Individual",
				"email_id": "customer@example.com",
				"mobile_no": "0987654321",
			}
		).insert(ignore_permissions=True)

		self.set_pii_fields("Customer", ["customer_name", "email_id", "mobile_no"])

		frappe.db.set_value("Customer", customer.name, "creation", add_days(nowdate(), -400))

		policy: "DataRetentionPolicy" = self.create_policy("Customer")
		policy.execute_policy()

		customer.reload()
		self.assertNotEqual(customer.customer_name, "Test Customer")
		self.assertNotEqual(customer.email_id, "customer@example.com")
		self.assertNotEqual(customer.mobile_no, "0987654321")

	def test_supplier_anonymization(self):
		if not frappe.db.exists("DocType", "Supplier"):
			return

		supplier = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": "Test Supplier",
				"supplier_type": "Individual",
				"email_id": "supplier@example.com",
				"mobile_no": "0555555555",
			}
		).insert(ignore_permissions=True)

		self.set_pii_fields("Supplier", ["supplier_name", "email_id", "mobile_no"])

		frappe.db.set_value("Supplier", supplier.name, "creation", add_days(nowdate(), -400))

		policy: "DataRetentionPolicy" = self.create_policy("Supplier")
		policy.execute_policy()

		supplier.reload()
		self.assertNotEqual(supplier.supplier_name, "Test Supplier")
		self.assertNotEqual(supplier.email_id, "supplier@example.com")
		self.assertNotEqual(supplier.mobile_no, "0555555555")
