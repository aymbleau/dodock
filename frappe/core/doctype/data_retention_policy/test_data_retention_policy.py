# Copyright (c) 2026, Dokos SAS and Contributors
# For license information, please see license.txt

import json
import os
from typing import TYPE_CHECKING

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, nowdate
from frappe.utils.logging import connection_for

if TYPE_CHECKING:
	from frappe.contacts.doctype.contact.contact import Contact
	from frappe.core.doctype.access_log.access_log import AccessLog
	from frappe.core.doctype.activity_log.activity_log import ActivityLog
	from frappe.core.doctype.communication.communication import Communication
	from frappe.core.doctype.data_retention_policy.data_retention_policy import (
		DataRetentionPolicy,
	)
	from frappe.core.doctype.user.user import User

# Expected configuration for every standard policy shipped with frappe.
STANDARD_POLICIES = [
	{
		"name": "RET-RULE-USER",
		"doc_type": "User",
		"action_type": "Anonymize",
		"data_retention_period": 1825,
		"custom_reference_date": "last_active",
		"reference_date": "Other Document Date Field",
	},
	{
		"name": "RET-RULE-CONTACT",
		"doc_type": "Contact",
		"action_type": "Anonymize",
		"data_retention_period": 1095,
		"reference_date": "Document Last Modification",
	},
	{
		"name": "RET-RULE-ADDRESS",
		"doc_type": "Address",
		"action_type": "Anonymize",
		"data_retention_period": 1095,
		"reference_date": "Document Last Modification",
	},
	{
		"name": "RET-RULE-COMMUNICATION",
		"doc_type": "Communication",
		"action_type": "Anonymize",
		"data_retention_period": 1095,
		"reference_date": "Document Creation",
	},
	{
		"name": "RET-RULE-COMMENT",
		"doc_type": "Comment",
		"action_type": "Anonymize",
		"data_retention_period": 730,
		"reference_date": "Document Creation",
	},
	{
		"name": "RET-RULE-ACCESS-LOG",
		"doc_type": "Access Log",
		"action_type": "Delete",
		"data_retention_period": 365,
		"reference_date": "Document Creation",
	},
	{
		"name": "RET-RULE-ACTIVITY-LOG",
		"doc_type": "Activity Log",
		"action_type": "Delete",
		"data_retention_period": 365,
		"reference_date": "Document Creation",
	},
	{
		"name": "RET-RULE-EMAIL-GROUP-MEMBER",
		"doc_type": "Email Group Member",
		"action_type": "Delete",
		"data_retention_period": 1095,
		"reference_date": "Document Last Modification",
	},
	{
		"name": "RET-RULE-EMAIL-UNSUBSCRIBE",
		"doc_type": "Email Unsubscribe",
		"action_type": "Delete",
		"data_retention_period": 1825,
		"reference_date": "Document Creation",
	},
	{
		"name": "RET-RULE-PD-DELETION-REQUEST",
		"doc_type": "Personal Data Deletion Request",
		"action_type": "Delete",
		"data_retention_period": 1095,
		"reference_date": "Document Creation",
	},
]


class TestDataRetentionPolicy(IntegrationTestCase):
	def setUp(self):
		frappe.db.delete("Data Retention Policy")
		frappe.db.delete("Data Retention Log")

	def create_policy(self, doctype, action_type="Anonymize", period=365, **values) -> "DataRetentionPolicy":
		policy: DataRetentionPolicy = frappe.get_doc(
			{
				"doctype": "Data Retention Policy",
				"doc_type": doctype,
				"action_type": action_type,
				"data_retention_period": period,
				"reference_date": "Document Creation",
				**values,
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

		connection_for("Activity Log").set_value(
			"Activity Log", log.name, "creation", add_days(nowdate(), -400)
		)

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

		connection_for("Access Log").set_value("Access Log", log.name, "creation", add_days(nowdate(), -400))

		policy: DataRetentionPolicy = self.create_policy("Access Log", action_type="Delete")
		policy.execute_policy()

		self.assertFalse(connection_for("Access Log").exists("Access Log", log.name))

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
		self.assertFalse(
			frappe.db.exists(
				"Deleted Document", {"deleted_doctype": "Communication", "deleted_name": comm.name}
			)
		)
		self.assertTrue(
			frappe.db.exists(
				"Data Retention Log",
				{"action_type": "Delete", "doc_type": "Communication", "document_name": comm.name},
			)
		)

	def test_anonymization_removes_history_and_is_logged(self):
		user = self.make_user("test_user_history@example.com", first_name="John")
		user.first_name = "Johnny"
		user.save(ignore_permissions=True)
		self.assertTrue(frappe.db.exists("Version", {"ref_doctype": "User", "docname": user.name}))
		frappe.db.set_value("User", user.name, "creation", add_days(nowdate(), -400))

		self.create_policy("User").execute_policy()

		self.assertFalse(frappe.db.exists("Version", {"ref_doctype": "User", "docname": user.name}))
		self.assertTrue(
			frappe.db.exists(
				"Data Retention Log",
				{"action_type": "Anonymize", "doc_type": "User", "document_name": user.name},
			)
		)

	def test_custom_reference_date_selects_records(self):
		active = self.make_user("test_user_active@example.com", last_active=add_days(nowdate(), -1))
		inactive = self.make_user("test_user_inactive@example.com", last_active=add_days(nowdate(), -400))
		never_logged_in = self.make_user("test_user_never_logged_in@example.com")
		for user in (active, inactive, never_logged_in):
			frappe.db.set_value("User", user.name, "creation", add_days(nowdate(), -400))

		policy = self.create_policy(
			"User", reference_date="Other Document Date Field", custom_reference_date="last_active"
		)

		self.assertEqual(
			{record.name for record in policy.get_expired_records()}
			& {u.name for u in (active, inactive, never_logged_in)},
			{inactive.name, never_logged_in.name},
		)

	def make_user(self, email, **values) -> "User":
		if frappe.db.exists("User", email):
			frappe.delete_doc("User", email)
		user: User = frappe.get_doc({"doctype": "User", "email": email, "first_name": "Test"}).insert(
			ignore_permissions=True
		)  # type: ignore
		if values:
			frappe.db.set_value("User", user.name, values)
			user.reload()
		return user

	def test_disabled_policy_not_executed(self):
		"""A disabled policy must be skipped by execute_all_policies."""
		from frappe.core.doctype.data_retention_policy.data_retention_policy import execute_all_policies

		log: AccessLog = frappe.get_doc(
			{
				"doctype": "Access Log",
				"user": "Administrator",
				"method": "GET",
				"page": "Dashboard",
			}
		).insert(ignore_permissions=True)  # type: ignore
		connection_for("Access Log").set_value("Access Log", log.name, "creation", add_days(nowdate(), -400))

		policy = self.create_policy("Access Log", action_type="Delete")
		frappe.db.set_value("Data Retention Policy", policy.name, "disabled", 1)

		execute_all_policies()

		self.assertTrue(
			connection_for("Access Log").exists("Access Log", log.name),
			"Disabled policy must not process records",
		)

	def test_not_yet_expired_records_are_skipped(self):
		"""Records within the retention window must not be processed."""
		log: AccessLog = frappe.get_doc(
			{
				"doctype": "Access Log",
				"user": "Administrator",
				"method": "GET",
				"page": "Dashboard",
			}
		).insert(ignore_permissions=True)  # type: ignore
		connection_for("Access Log").set_value("Access Log", log.name, "creation", add_days(nowdate(), -1))

		policy = self.create_policy("Access Log", action_type="Delete", period=365)
		policy.execute_policy()

		self.assertTrue(
			connection_for("Access Log").exists("Access Log", log.name),
			"Record within retention window must not be deleted",
		)


class TestStandardDataRetentionPolicies(IntegrationTestCase):
	"""Tests for the standard policy JSON files and their protection."""

	def setUp(self):
		frappe.db.delete("Data Retention Policy")
		frappe.db.delete("Data Retention Log")

	# ------------------------------------------------------------------ #
	# Helpers                                                              #
	# ------------------------------------------------------------------ #

	def _standard_policy_path(self, policy_name: str) -> str:
		scrubbed = frappe.scrub(policy_name)
		return frappe.get_app_path("frappe", "core", "data_retention_policy", scrubbed, f"{scrubbed}.json")

	def _load_policy_file(self, policy_name: str) -> dict:
		path = self._standard_policy_path(policy_name)
		self.assertTrue(os.path.exists(path), f"Standard policy file missing: {path}")
		with open(path) as f:
			return json.load(f)

	def _insert_standard_policy(self, spec: dict) -> "DataRetentionPolicy":
		"""Insert a standard policy record, bypassing the import-only guard via in_import."""
		frappe.flags.in_import = True
		try:
			doc = frappe.get_doc(
				{
					"doctype": "Data Retention Policy",
					"name": spec["name"],
					"doc_type": spec["doc_type"],
					"action_type": spec["action_type"],
					"data_retention_period": spec["data_retention_period"],
					"reference_date": spec["reference_date"],
					"is_standard": 1,
				}
			)
			doc.flags.ignore_permissions = True
			doc.insert()
		finally:
			frappe.flags.in_import = False
		return doc  # type: ignore

	def _with_production_mode(self):
		"""Context manager that disables developer_mode and in_test."""

		class _Ctx:
			def __init__(self_):
				self_._prev_dev = frappe.local.conf.get("developer_mode")

			def __enter__(self_):
				frappe.local.conf["developer_mode"] = 0
				frappe.flags.in_test = False
				return self_

			def __exit__(self_, *_):
				if self_._prev_dev:
					frappe.local.conf["developer_mode"] = self_._prev_dev
				else:
					frappe.local.conf.pop("developer_mode", None)
				frappe.flags.in_test = True

		return _Ctx()

	# ------------------------------------------------------------------ #
	# File-level tests                                                     #
	# ------------------------------------------------------------------ #

	def test_standard_policy_files_exist(self):
		"""Every standard policy must have a JSON file in the right location."""
		for spec in STANDARD_POLICIES:
			with self.subTest(policy=spec["name"]):
				path = self._standard_policy_path(spec["name"])
				self.assertTrue(os.path.exists(path), f"Missing: {path}")

	def test_standard_policy_file_content(self):
		"""Each JSON file must carry the expected field values."""
		for spec in STANDARD_POLICIES:
			with self.subTest(policy=spec["name"]):
				data = self._load_policy_file(spec["name"])
				self.assertEqual(data.get("is_standard"), 1, "is_standard must be 1")
				self.assertEqual(data.get("doc_type"), spec["doc_type"])
				self.assertEqual(data.get("action_type"), spec["action_type"])
				self.assertEqual(data.get("data_retention_period"), spec["data_retention_period"])
				self.assertEqual(data.get("reference_date"), spec["reference_date"])

	def test_importable_doctypes_hook_registered(self):
		"""'Data Retention Policy' must appear in the importable_doctypes hook."""
		self.assertIn(
			"Data Retention Policy",
			frappe.get_hooks("importable_doctypes"),
			"'Data Retention Policy' must be listed in importable_doctypes",
		)

	# ------------------------------------------------------------------ #
	# Protection tests                                                     #
	# ------------------------------------------------------------------ #

	def test_standard_policy_cannot_be_modified_in_production(self):
		"""Saving a standard policy in production (non-developer, non-import) must raise PermissionError."""
		doc = self._insert_standard_policy(STANDARD_POLICIES[0])

		with self._with_production_mode():
			doc.data_retention_period = 9999
			with self.assertRaises(frappe.PermissionError):
				doc.save()

	def test_standard_policy_disabled_toggle_is_allowed_in_production(self):
		"""Toggling 'disabled' must be the one change permitted on a standard policy in production."""
		doc = self._insert_standard_policy(STANDARD_POLICIES[1])

		with self._with_production_mode():
			doc.disabled = 1
			doc.save()  # must NOT raise

		self.assertEqual(
			frappe.db.get_value("Data Retention Policy", doc.name, "disabled"),
			1,
		)

	def test_standard_policy_cannot_be_deleted_in_production(self):
		"""frappe.delete_doc on a standard policy must raise PermissionError in production."""
		doc = self._insert_standard_policy(STANDARD_POLICIES[2])

		try:
			with self._with_production_mode():
				with self.assertRaises(frappe.PermissionError):
					frappe.delete_doc("Data Retention Policy", doc.name, force=True)
		finally:
			frappe.db.delete("Data Retention Policy", {"name": doc.name})

	def test_import_flag_bypasses_deletion_guard(self):
		"""frappe.flags.in_import must allow deleting a standard policy (for sync re-import)."""
		doc = self._insert_standard_policy(STANDARD_POLICIES[3])

		frappe.flags.in_import = True
		try:
			frappe.delete_doc("Data Retention Policy", doc.name, force=True)
		finally:
			frappe.flags.in_import = False

		self.assertFalse(frappe.db.exists("Data Retention Policy", doc.name))

	# ------------------------------------------------------------------ #
	# execute_all_policies interaction                                     #
	# ------------------------------------------------------------------ #

	def test_disabled_standard_policy_not_executed(self):
		"""A disabled standard policy must be skipped by execute_all_policies."""
		from frappe.core.doctype.data_retention_policy.data_retention_policy import execute_all_policies

		log: AccessLog = frappe.get_doc(
			{
				"doctype": "Access Log",
				"user": "Administrator",
				"method": "GET",
				"page": "Dashboard",
			}
		).insert(ignore_permissions=True)  # type: ignore
		connection_for("Access Log").set_value("Access Log", log.name, "creation", add_days(nowdate(), -400))

		doc = self._insert_standard_policy(
			{
				"name": "RET-RULE-ACCESS-LOG",
				"doc_type": "Access Log",
				"action_type": "Delete",
				"data_retention_period": 365,
				"reference_date": "Document Creation",
			}
		)
		frappe.db.set_value("Data Retention Policy", doc.name, "disabled", 1)

		execute_all_policies()

		self.assertTrue(
			connection_for("Access Log").exists("Access Log", log.name),
			"Disabled standard policy must not process records",
		)
