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

	# @dokos
	def test_newsletter_manager_can_manage_multiple_sources(self):
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"source.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Source Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			user_source = self.make_source(filters='[["enabled", "=", 1]]').insert()
			contact_source = self.make_source(
				source_doctype="Contact",
				contact_discovery="Contact",
				selection_mode="All Contacts",
				generic_email_field=None,
				filters="[]",
			).insert()

			source_names = frappe.get_list(
				"Email Group Source",
				filters={"email_group": self.email_group.name},
				pluck="name",
			)
			self.assertCountEqual(source_names, [user_source.name, contact_source.name])

			user_source.filters = '[["enabled", "=", 0]]'
			user_source.save()
			self.assertEqual(
				frappe.db.get_value("Email Group Source", user_source.name, "filters"),
				'[["enabled", "=", 0]]',
			)
			frappe.delete_doc("Email Group Source", contact_source.name)
			self.assertFalse(frappe.db.exists("Email Group Source", contact_source.name))
