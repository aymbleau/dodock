import frappe
from frappe.realtime import has_permission
from frappe.tests import IntegrationTestCase


class TestRealtimeHasPermission(IntegrationTestCase):
	def tearDown(self) -> None:
		frappe.set_user("Administrator")

	def test_accepts_ptype(self):
		# Apps (e.g. helpdesk) override this whitelisted method and delegate with a ptype argument
		self.assertTrue(has_permission("User", "Administrator", "read"))
		self.assertTrue(has_permission("User", "Administrator", ptype="write"))

	def test_defaults_to_read(self):
		self.assertTrue(has_permission("User", "Administrator"))

	def test_denied(self):
		frappe.set_user("Guest")
		self.assertRaises(frappe.PermissionError, has_permission, "User", "Administrator", "read")
