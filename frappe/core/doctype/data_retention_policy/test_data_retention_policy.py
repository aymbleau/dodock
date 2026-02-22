# Copyright (c) 2026, Dokos SAS and Contributors
# For license information, please see license.txt

from typing import TYPE_CHECKING

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, nowdate

if TYPE_CHECKING:
	from frappe.contacts.doctype.contact.contact import Contact
	from frappe.core.doctype.access_log.access_log import AccessLog
	from frappe.core.doctype.activity_log.activity_log import ActivityLog
	from frappe.core.doctype.communication.communication import Communication
	from frappe.core.doctype.data_retention_policy.data_retention_policy import (
		DataRetentionPolicy,
	)
	from frappe.core.doctype.user.user import User


class TestDataRetentionPolicy(IntegrationTestCase):
	def setUp(self):
		frappe.db.delete("Data Retention Policy")
		frappe.db.delete("Data Retention Log")

	def create_policy(self, doctype, action_type="Anonymize", period=365) -> DataRetentionPolicy:
		policy: DataRetentionPolicy = frappe.get_doc(
			{
				"doctype": "Data Retention Policy",
				"doc_type": doctype,
				"action_type": action_type,
				"data_retention_period": period,
				"reference_date": "Document Creation",
			}
		)  # type: ignore
		policy.insert()
		return policy

	def test_user_anonymization(self):
		user_name = "test_user_anonymize@example.com"
		if frappe.db.exists("User", user_name):
			frappe.delete_doc("User", user_name)

		user: User = frappe.get_doc(
			{
				"doctype": "User",
				"email": user_name,
				"first_name": "John",
				"last_name": "Doe",
				"mobile_no": "0612345678",
				"gender": "Male",
				"birth_date": "1990-01-01",
			}
		).insert(ignore_permissions=True)  # type: ignore

		frappe.db.set_value("User", user.name, "creation", add_days(nowdate(), -400))

		policy: DataRetentionPolicy = self.create_policy("User")
		policy.execute_policy()

		user.reload()
		self.assertNotEqual(user.first_name, "John")
		self.assertNotEqual(user.last_name, "Doe")
		self.assertNotEqual(user.mobile_no, "0612345678")
		self.assertNotEqual(getdate(user.birth_date), getdate("1990-01-01"))

	def test_contact_anonymization(self):
		contact: Contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Jane",
				"last_name": "Smith",
				"email_id": "jane.smith@example.com",
				"phone": "0123456789",
			}
		).insert(ignore_permissions=True)  # type: ignore

		frappe.db.set_value("Contact", contact.name, "creation", add_days(nowdate(), -400))

		policy: DataRetentionPolicy = self.create_policy("Contact")
		policy.execute_policy()

		contact.reload()
		self.assertNotEqual(contact.first_name, "Jane")
		self.assertNotEqual(contact.last_name, "Smith")
		self.assertNotEqual(contact.email_id, "jane.smith@example.com")
		self.assertNotEqual(contact.phone, "0123456789")

	def test_activity_log_anonymization(self):
		log: ActivityLog = frappe.get_doc(
			{
				"doctype": "Activity Log",
				"operation": "Login",
				"subject": "User Login",
				"content": "User test@example.com logged in",
			}
		).insert(ignore_permissions=True)  # type: ignore

		frappe.db.set_value("Activity Log", log.name, "creation", add_days(nowdate(), -400))

		policy: DataRetentionPolicy = self.create_policy("Activity Log")
		policy.execute_policy()

		log.reload()
		self.assertNotEqual(log.subject, "User Login")
		self.assertNotEqual(log.content, "User test@example.com logged in")

	def test_access_log_deletion(self):
		log: AccessLog = frappe.get_doc(
			{
				"doctype": "Access Log",
				"user": "Administrator",
				"method": "GET",
				"page": "Dashboard",
			}
		).insert(ignore_permissions=True)  # type: ignore

		frappe.db.set_value("Access Log", log.name, "creation", add_days(nowdate(), -400))

		policy: DataRetentionPolicy = self.create_policy("Access Log", action_type="Delete")
		policy.execute_policy()

		self.assertFalse(frappe.db.exists("Access Log", log.name))

	def test_communication_deletion(self):
		comm: Communication = frappe.get_doc(
			{
				"doctype": "Communication",
				"communication_type": "Communication",
				"sender": "test@example.com",
				"subject": "Test Communication",
				"content": "This is a test communication",
			}
		).insert(ignore_permissions=True)  # type: ignore

		frappe.db.set_value("Communication", comm.name, "creation", add_days(nowdate(), -400))

		policy: DataRetentionPolicy = self.create_policy("Communication", action_type="Delete")
		policy.execute_policy()

		self.assertFalse(frappe.db.exists("Communication", comm.name))
