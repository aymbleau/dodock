# @dokos
import frappe

# @dokos
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests import IntegrationTestCase


class TestEmailGroupSource(IntegrationTestCase):
	def setUp(self):
		self.email_group = make_email_group(f"_Test Source Group {frappe.generate_hash(length=8)}")

	def make_source(self, **overrides):
		data = {
			"doctype": "Email Group Source",
			"email_group": self.email_group.name,
			"source_doctype": "User",
			"contact_discovery": "None",
			"selection_mode": "Direct Email",
			"generic_email_field": "email",
			"responsible_user": "Administrator",
		}
		data.update(overrides)
		return frappe.get_doc(data)

	def test_direct_email_source_accepts_user_email(self):
		self.make_source().insert()

	def test_direct_email_source_requires_email_field(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_source(generic_email_field=None).insert()

	def test_contact_source_requires_contact_discovery(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_source(selection_mode="Primary Contact").insert()

	def test_filters_reject_unknown_fields(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_source(filters='[["missing_field", "=", 1]]').insert()
