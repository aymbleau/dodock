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

	def test_revocation_releases_active_key(self):
		opposition = self.make_unsubscribe()
		opposition.insert()
		opposition.revoke("Subscription renewed")
		self.make_unsubscribe(email=opposition.email, email_group=opposition.email_group).insert()

	def test_list_scope_rejects_type_target(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_unsubscribe(email_group_type="Unexpected").insert()
