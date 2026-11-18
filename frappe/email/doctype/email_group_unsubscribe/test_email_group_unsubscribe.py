# @dokos
import frappe

# @dokos
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests import IntegrationTestCase


class TestEmailGroupUnsubscribe(IntegrationTestCase):
	def make_email_group(self):
		return make_email_group(f"_Test Unsubscribe Group {frappe.generate_hash(length=8)}")

	def make_unsubscribe(self, **overrides):
		email_group = self.make_email_group()
		data = {
			"doctype": "Email Group Unsubscribe",
			"email": f"unsub-{frappe.generate_hash(length=8)}@example.com",
			"scope": "List",
			"email_group": email_group.name,
			"source": "Manual",
		}
		data.update(overrides)
		return frappe.get_doc(data)

	def test_only_one_active_opposition_per_target(self):
		opposition = self.make_unsubscribe()
		opposition.insert()
		# @dokos
		with self.assertRaises((frappe.DuplicateEntryError, frappe.UniqueValidationError)):
			self.make_unsubscribe(email=opposition.email, email_group=opposition.email_group).insert()

	# @dokos
	def test_revocation_releases_active_key(self):
		from frappe.email.doctype.email_group.email_group_service import (
			add_members,
		)

		opposition = self.make_unsubscribe()
		member = add_members(opposition.email_group, [opposition.email])["results"][0]["member"]
		opposition.insert()
		self.assertEqual(frappe.db.get_value("Email Group Member", member, "membership_status"), "Inactive")
		frappe.db.set_value("Email Group Member", member, {"unsubscribed": 0, "membership_status": "Active"})
		legacy_member = add_members(opposition.email_group, ["legacy-flag@example.com"])["results"][0][
			"member"
		]
		frappe.db.set_value("Email Group Member", legacy_member, "unsubscribed", 1)
		from frappe.patches.dokos.v5_0.reconcile_email_group_oppositions import execute

		execute()
		self.assertEqual(frappe.db.get_value("Email Group Member", member, "unsubscribed"), 1)
		self.assertEqual(frappe.db.get_value("Email Group Member", member, "membership_status"), "Inactive")
		self.assertEqual(
			frappe.db.get_value("Email Group Member", legacy_member, "membership_status"), "Inactive"
		)
		opposition.revoke("Subscription renewed")
		self.assertEqual(frappe.db.get_value("Email Group Member", member, "membership_status"), "Inactive")
		self.assertTrue(frappe.db.get_value("Email Group Member", member, "unsubscribed"))
		self.assertEqual(add_members(opposition.email_group, [opposition.email])["results"][0]["status"], "added")
		self.assertEqual(frappe.db.get_value("Email Group Member", member, "membership_status"), "Active")
		service_group = self.make_email_group()
		service_group.email_group_type = "Service"
		service_group.save()
		service_member = add_members(service_group.name, [opposition.email])["results"][0]["member"]
		type_opposition = self.make_unsubscribe(
			email=opposition.email, scope="Type", email_group=None, email_group_type="Marketing"
		).insert()
		self.assertEqual(frappe.db.get_value("Email Group Member", member, "membership_status"), "Inactive")
		self.assertEqual(
			frappe.db.get_value("Email Group Member", service_member, "membership_status"), "Active"
		)
		execute()
		self.assertEqual(
			frappe.db.get_value("Email Group Member", service_member, "membership_status"), "Active"
		)
		type_opposition.revoke("Subscription renewed")
		opposition.status = "Active"
		opposition.save()
		self.assertEqual(frappe.db.get_value("Email Group Member", member, "membership_status"), "Inactive")
		opposition.email_group = service_group.name
		opposition.save()
		self.assertEqual(frappe.db.get_value("Email Group Member", member, "membership_status"), "Inactive")
		self.assertTrue(frappe.db.get_value("Email Group Member", member, "unsubscribed"))
		self.assertEqual(
			frappe.db.get_value("Email Group Member", service_member, "membership_status"), "Inactive"
		)
		self.make_unsubscribe(
			email=opposition.email,
			email_group=frappe.db.get_value("Email Group Member", member, "email_group"),
		).insert()

	def test_list_scope_rejects_type_target(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_unsubscribe(email_group_type="Unexpected").insert()
