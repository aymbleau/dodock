# Copyright (c) 2021, Frappe Technologies and Contributors
# License: MIT. See LICENSE
import json
from unittest.mock import patch  # @dokos

import frappe

# @dokos
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests import IntegrationTestCase
from frappe.utils import validate_url


# @dokos
def eligible_user_emails(filters=None):
	"""User emails minus legacy global unsubscribes, which the import excludes."""
	emails = frappe.get_all("User", filters=filters or [["email", "!=", ""]], pluck="email")
	unsubscribed = {
		email.strip().casefold()
		for email in frappe.get_all("Email Unsubscribe", filters={"global_unsubscribe": 1}, pluck="email")
		if email and email.strip()
	}
	return [email for email in emails if email.strip().casefold() not in unsubscribed]


class TestEmailGroup(IntegrationTestCase):
	# @dokos
	def test_new_group_requires_type_and_legal_basis(self):
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "Email Group",
					"title": f"_Test Missing Metadata {frappe.generate_hash(length=8)}",
				}
			).insert()

	# @dokos
	def test_existing_group_can_remain_unqualified_until_migration(self):
		email_group = make_email_group(f"_Test Historical {frappe.generate_hash(length=8)}")
		# @dokos
		frappe.db.set_value(
			"Email Group",
			email_group.name,
			{"email_group_type": None, "default_legal_basis": None},
			update_modified=False,
		)
		email_group.reload()

		self.assertFalse(email_group.email_group_type)
		self.assertFalse(email_group.default_legal_basis)

	def test_import_with_filters(self):  # @dokos
		"""Import should only fetch records matching the stored filters."""
		email_group = make_email_group("Filtered Import")

		filters = [["User", "user_type", "=", "Website User"]]
		email_group.import_from("User", json.dumps(filters), auto_update=False)

		members = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="email"
		)
		website_users = eligible_user_emails({"user_type": "Website User"})
		all_users = frappe.get_all("User", pluck="email")

		self.assertEqual(sorted(members), sorted(website_users))
		# Filters must have excluded some users
		self.assertLess(len(members), len(all_users))

	def test_import_without_filters(self):  # @dokos
		"""Import without filters should fetch all records."""
		email_group = make_email_group("Unfiltered Import")

		email_group.import_from("User")
		members = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="email"
		)
		all_user_emails = eligible_user_emails()
		self.assertEqual(set(members), set(all_user_emails))

	def test_import_stores_config_for_auto_update(self):  # @dokos
		"""import_from should persist doctype, filters, and auto_update flag."""
		email_group = make_email_group("Auto Update Config")

		filters = [["User", "user_type", "=", "System User"]]
		email_group.import_from("User", json.dumps(filters), auto_update=True)

		email_group.reload()
		self.assertEqual(email_group.import_doctype, "User")
		self.assertEqual(json.loads(email_group.import_filters), filters)
		self.assertTrue(email_group.auto_update)

	def test_auto_update_applies_filters(self):  # @dokos
		"""auto_update_email_groups should respect stored filters."""
		from frappe.email.doctype.email_group.email_group import auto_update_email_groups

		email_group = make_email_group("Auto Update Test")

		filters = [["User", "user_type", "=", "Website User"]]
		email_group.import_from("User", json.dumps(filters), auto_update=True)

		# Clear members and re-run auto update
		frappe.db.delete("Email Group Member", {"email_group": email_group.name})
		auto_update_email_groups()

		members = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="email"
		)
		website_users = eligible_user_emails({"user_type": "Website User"})
		self.assertEqual(sorted(members), sorted(website_users))

	def test_auto_update_continues_past_a_broken_group(self):  # @dokos
		"""One group with an unusable import source must not block the other groups."""
		from frappe.email.doctype.email_group.email_group import auto_update_email_groups

		# @dokos
		broken_group = make_email_group("Broken Source")
		broken_group.db_set({"auto_update": 1, "import_doctype": "Note"})

		# @dokos
		healthy_group = make_email_group("Healthy Source")
		healthy_group.import_from("User", auto_update=True)
		frappe.db.delete("Email Group Member", {"email_group": healthy_group.name})

		auto_update_email_groups()

		self.assertTrue(frappe.db.exists("Email Group Member", {"email_group": healthy_group.name}))
		self.assertTrue(
			frappe.db.exists(
				"Error Log", {"reference_doctype": "Email Group", "reference_name": broken_group.name}
			)
		)

	def test_import_from_read_only_email_field(self):  # @dokos
		"""The import picker offers any Email-option field, so a Read Only one must import too."""
		email_field = frappe.get_meta("User").get_field("email")
		# @dokos
		email_group = make_email_group("Read Only Email")

		with patch.object(email_field, "fieldtype", "Read Only"):
			email_group.import_from("User")

		self.assertTrue(frappe.db.exists("Email Group Member", {"email_group": email_group.name}))

	def test_reimport_deactivates_non_matching_members(self):  # @dokos
		"""Re-importing keeps membership history while narrowing active members."""
		email_group = make_email_group("Cleanup Test")

		# Import all users first
		email_group.import_from("User")
		all_members = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="email"
		)

		# Re-import with a filter — members outside the filter should be removed
		filters = [["User", "user_type", "=", "Website User"]]
		email_group.import_from("User", json.dumps(filters))

		# @dokos
		remaining = frappe.get_all(
			"Email Group Member",
			filters={"email_group": email_group.name, "membership_status": "Active"},
			pluck="email",
		)
		website_users = eligible_user_emails({"user_type": "Website User"})
		self.assertEqual(sorted(remaining), sorted(website_users))
		# @dokos
		self.assertEqual(
			frappe.db.count("Email Group Member", {"email_group": email_group.name}),
			len(all_members),
		)

	def test_import_excludes_globally_unsubscribed_email(self):  # @dokos
		"""A globally unsubscribed address must never become a member, even via import."""
		from frappe.email.doctype.email_group.email_group_service import synchronize_members

		email = f"excluded.{frappe.generate_hash(length=8)}@example.com"
		frappe.get_doc({"doctype": "Email Unsubscribe", "email": email, "global_unsubscribe": 1}).insert(
			ignore_permissions=True
		)
		try:
			email_group = make_email_group(f"Exclusion {frappe.generate_hash(length=8)}")
			result = synchronize_members(email_group.name, [{"email": email}], origin_type="Manual")
			self.assertEqual(result["results"][0]["status"], "excluded")
			self.assertFalse(frappe.db.exists("Email Group Member", {"email_group": email_group.name}))
		finally:
			frappe.db.delete("Email Unsubscribe", {"email": email})

	def test_add_subscribers_reports_already_subscribed(self):  # @dokos
		"""A second add of the same address must not silently report "0 subscribers added"."""
		from frappe.email.doctype.email_group.email_group import add_subscribers

		email_group = make_email_group("Duplicate Subscriber")
		email = "duplicate.subscriber@example.com"

		self.assertEqual(add_subscribers(email_group.name, [email]), 1)

		frappe.clear_messages()
		self.assertEqual(add_subscribers(email_group.name, [email]), 1)

		messages = " ".join(msg.get("message", "") for msg in frappe.get_message_log())
		self.assertIn("0 subscribers added", messages)
		self.assertIn("1 already subscribed to this group", messages)

	def test_welcome_url(self):
		email_group = make_email_group("Test")
		email_group.welcome_url = "http://example.com/welcome?hello=world"
		email_group.add_query_parameters = 1
		email_group.save()

		welcome_url = email_group.get_welcome_url("mail@example.org")
		self.assertTrue(validate_url(welcome_url))
		self.assertIn(email_group.welcome_url, welcome_url)
		self.assertIn("email_group=Test", welcome_url)
		self.assertIn("email=mail%40example.org", welcome_url)

		email_group.add_query_parameters = 0
		welcome_url = email_group.get_welcome_url("mail@example.org")
		self.assertTrue(validate_url(welcome_url))
		self.assertIn(email_group.welcome_url, welcome_url)
		self.assertNotIn("email_group=Test", welcome_url)
		self.assertNotIn("email=mail%40example.org", welcome_url)

		email_group.welcome_url = ""
		self.assertEqual(email_group.get_welcome_url(), None)
