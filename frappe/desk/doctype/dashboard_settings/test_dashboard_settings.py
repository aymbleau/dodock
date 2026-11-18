# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE
from unittest.mock import patch

import frappe
from frappe.core.doctype.user.test_user import test_user
from frappe.desk.doctype.dashboard_settings.dashboard_settings import create_dashboard_settings
from frappe.tests import IntegrationTestCase


class TestDashboardSettings(IntegrationTestCase):
	"""Document-level access to Dashboard Settings is scoped to the matching user.

	The record name IS the user id, so `has_permission` only has to compare the
	two. These tests pin both halves of that rule: the owning user must keep
	access (the "Desk User" role grants read/write and nothing else narrows it),
	and another user must not gain it.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.owner_user = "test@example.com"
		cls.other_user = "test1@example.com"
		# create_dashboard_settings is idempotent and commits its own insert
		for user in (cls.owner_user, cls.other_user):
			create_dashboard_settings(user)

	def test_user_keeps_access_to_own_settings(self):
		"""Non-lockout guard: tightening must not cut the owning user off."""
		with self.set_user(self.owner_user):
			doc = frappe.get_doc("Dashboard Settings", self.owner_user)
			self.assertTrue(doc.has_permission("read"))
			self.assertTrue(doc.has_permission("write"))
			self.assertTrue(frappe.has_permission("Dashboard Settings", "read", doc=doc))

	def test_user_cannot_access_another_users_settings(self):
		with self.set_user(self.owner_user):
			other = frappe.get_doc("Dashboard Settings", self.other_user)
			self.assertFalse(other.has_permission("read"))
			with self.assertRaises(frappe.PermissionError):
				other.check_permission("read")

	def test_administrator_retains_access(self):
		with self.set_user("Administrator"):
			for user in (self.owner_user, self.other_user):
				doc = frappe.get_doc("Dashboard Settings", user)
				self.assertTrue(doc.has_permission("read"))

	def test_create_dashboard_settings_only_for_the_session_user(self):
		with (
			test_user(roles=["Desk User"]) as user,
			test_user(roles=["Desk User"]) as other,
			self.set_user(user.name),
			patch.object(frappe.db, "commit"),
		):
			self.assertRaises(frappe.PermissionError, create_dashboard_settings, other.name)
			self.assertEqual(create_dashboard_settings(user.name).name, user.name)
