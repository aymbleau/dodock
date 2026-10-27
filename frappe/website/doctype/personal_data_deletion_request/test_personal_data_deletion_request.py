# Copyright (c) 2021, Frappe Technologies and Contributors
# License: MIT. See LICENSE


from datetime import datetime, timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime
from frappe.website.doctype.personal_data_deletion_request.personal_data_deletion_request import (
	process_data_deletion_request,
	process_inactive_website_users,
	remove_unverified_record,
)
from frappe.website.doctype.personal_data_download_request.test_personal_data_download_request import (
	create_user_if_not_exists,
)


class TestPersonalDataDeletionRequest(IntegrationTestCase):
	def setUp(self):
		create_user_if_not_exists(email="test_delete@example.com")
		self.delete_request = frappe.get_doc(
			{"doctype": "Personal Data Deletion Request", "email": "test_delete@example.com"}
		)
		self.delete_request.save(ignore_permissions=True)

	def test_delete_request(self):
		email_queue = frappe.get_all("Email Queue", fields=["*"], order_by="creation desc", limit=1)

		self.assertEqual(self.delete_request.status, "Pending Verification")
		self.assertTrue("Subject: Confirm Deletion of Account" in email_queue[0].message)

	def test_anonymized_data(self):
		todo = frappe.get_doc({"doctype": "ToDo", "description": "owned by a deleted user"}).insert()
		frappe.db.set_value(
			"ToDo",
			todo.name,
			{"owner": self.delete_request.email, "modified_by": self.delete_request.email},
			update_modified=False,
		)

		self.delete_request.status = "Pending Approval"
		self.delete_request.save()
		with patch("frappe.enqueue", wraps=frappe.enqueue) as enqueue:
			self.delete_request.trigger_data_deletion()
		self.delete_request.reload()

		self.assertNotIn(
			"frappe.core.doctype.user.user.rewrite_owner_fields",
			[call.args[0] for call in enqueue.call_args_list if call.args],
		)
		self.assertFalse(frappe.flags.in_personal_data_deletion)

		deleted_user = frappe.get_all(
			"User",
			filters={"name": self.delete_request.name},
			fields=["first_name", "last_name", "phone", "birth_date"],
		)[0]

		self.assertEqual(deleted_user.first_name, self.delete_request.anonymization_value_map["Data"])
		self.assertEqual(deleted_user.last_name, self.delete_request.anonymization_value_map["Data"])
		self.assertEqual(deleted_user.phone, self.delete_request.anonymization_value_map["Phone"])
		self.assertEqual(
			deleted_user.birth_date,
			datetime.strptime(self.delete_request.anonymization_value_map["Date"], "%Y-%m-%d").date(),
		)

		self.assertEqual(frappe.db.get_value("ToDo", todo.name, "owner"), self.delete_request.name)
		self.assertEqual(frappe.db.get_value("ToDo", todo.name, "modified_by"), self.delete_request.name)

		self.assertEqual(self.delete_request.status, "Deleted")

	def test_unverified_record_removal(self):
		date_time_obj = datetime.strptime(self.delete_request.creation, "%Y-%m-%d %H:%M:%S.%f") + timedelta(
			days=-7
		)
		self.delete_request.db_set("creation", date_time_obj)
		self.delete_request.db_set("status", "Pending Verification")

		remove_unverified_record()
		self.assertFalse(frappe.db.exists("Personal Data Deletion Request", self.delete_request.name))

	def test_process_auto_request(self):
		frappe.db.set_single_value("Website Settings", "auto_account_deletion", "1")
		date_time_obj = datetime.strptime(self.delete_request.creation, "%Y-%m-%d %H:%M:%S.%f") + timedelta(
			hours=-2
		)
		self.delete_request.db_set("creation", date_time_obj)
		self.delete_request.db_set("status", "Pending Approval")

		process_data_deletion_request()
		self.delete_request.reload()
		self.assertEqual(self.delete_request.status, "Deleted")


INACTIVITY_SETTINGS = {
	"delete_inactive_website_users": 1,
	"inactive_website_user_days": 730,
	"inactive_website_user_deletion_delay": 60,
}


class TestInactiveWebsiteUsers(IntegrationTestCase):
	EMAIL = "inactive_website_user@example.com"

	def setUp(self):
		self.enterContext(self.change_settings("System Settings", INACTIVITY_SETTINGS))
		create_user_if_not_exists(email=self.EMAIL)
		self.set_user_values(self.EMAIL, last_active=add_days(now_datetime(), -800))

	def set_user_values(self, email, **values):
		frappe.db.set_value("User", email, values, update_modified=False)

	def warning_sent_on(self, email):
		return frappe.db.get_value("User", email, "inactivity_warning_sent_on")

	def test_warns_an_inactive_website_user_once(self):
		process_inactive_website_users()

		self.assertTrue(self.warning_sent_on(self.EMAIL))
		self.assertTrue(
			frappe.db.exists(
				"Email Queue Recipient",
				{"recipient": self.EMAIL, "creation": (">", add_days(now_datetime(), -1))},
			)
		)
		self.assertFalse(frappe.db.exists("Personal Data Deletion Request", {"email": self.EMAIL}))

	def test_leaves_other_users_alone(self):
		recent = "recent_website_user@example.com"
		create_user_if_not_exists(email=recent)
		self.set_user_values(recent, last_active=add_days(now_datetime(), -10))

		system_user = "inactive_system_user@example.com"
		create_user_if_not_exists(email=system_user)
		self.set_user_values(system_user, user_type="System User", last_active=add_days(now_datetime(), -800))

		disabled = "disabled_website_user@example.com"
		create_user_if_not_exists(email=disabled)
		self.set_user_values(disabled, enabled=0, last_active=add_days(now_datetime(), -800))

		self.set_user_values("Administrator", last_active=add_days(now_datetime(), -800))

		process_inactive_website_users()

		for email in (recent, system_user, disabled, "Administrator"):
			self.assertFalse(self.warning_sent_on(email), email)

	def test_keeps_a_user_who_logs_in_after_the_warning(self):
		process_inactive_website_users()
		self.set_user_values(
			self.EMAIL,
			inactivity_warning_sent_on=add_days(now_datetime(), -61),
			last_active=add_days(now_datetime(), -1),
		)

		process_inactive_website_users()

		self.assertTrue(frappe.db.get_value("User", self.EMAIL, "enabled"))
		self.assertFalse(self.warning_sent_on(self.EMAIL))
		self.assertFalse(frappe.db.exists("Personal Data Deletion Request", {"email": self.EMAIL}))

	def test_deletes_a_user_still_inactive_after_the_delay(self):
		process_inactive_website_users()
		self.set_user_values(self.EMAIL, inactivity_warning_sent_on=add_days(now_datetime(), -61))

		process_inactive_website_users()

		request = frappe.get_last_doc("Personal Data Deletion Request", filters={"email": self.EMAIL})
		self.assertEqual(request.status, "Deleted")
		self.assertFalse(frappe.db.exists("User", self.EMAIL))
		self.assertTrue(frappe.db.exists("User", request.name))

	def test_does_nothing_when_disabled(self):
		with self.change_settings("System Settings", delete_inactive_website_users=0):
			process_inactive_website_users()

		self.assertFalse(self.warning_sent_on(self.EMAIL))
