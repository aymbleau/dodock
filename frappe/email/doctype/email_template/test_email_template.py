# Copyright (c) 2021, Frappe Technologies and Contributors
# License: MIT. See LICENSE
import json

import frappe
from frappe.core.doctype.user.test_user import test_user
from frappe.core.doctype.user_permission.test_user_permission import create_user
from frappe.custom.doctype.custom_field.custom_field import create_custom_field
from frappe.email.doctype.email_template.email_template import get_email_template, get_email_templates
from frappe.permissions import add_user_permission
from frappe.tests import IntegrationTestCase

# `Role` stands in for the customer's `Company` doctype: it only needs to be something a
# custom Link field on Email Template can point at, and User Permissions can restrict.
TARGET_DOCTYPE = "Role"
ALLOWED_COMPANY = "_Test Email Template Allowed Co"
RESTRICTED_COMPANY = "_Test Email Template Restricted Co"
# a role with desk access but no doctype permissions at all: this is what makes the test
# users "plain desk users", whose only access to Email Template comes from the automatic
# `Desk User` role
DESK_ROLE = "_Test Email Template Desk Role"
ROLES = (ALLOWED_COMPANY, RESTRICTED_COMPANY, DESK_ROLE)

ALLOWED_TEMPLATE = "_Test Email Template Allowed"
RESTRICTED_TEMPLATE = "_Test Email Template Restricted"
UNSCOPED_TEMPLATE = "_Test Email Template Unscoped"
TEMPLATES = (ALLOWED_TEMPLATE, RESTRICTED_TEMPLATE, UNSCOPED_TEMPLATE)

RESTRICTED_USER = "test_email_template_restricted@example.com"
PLAIN_USER = "test_email_template_plain@example.com"
USERS = (RESTRICTED_USER, PLAIN_USER)


class TestEmailTemplate(IntegrationTestCase):
	def test_get_email_template_returns_use_html(self):
		html_template = frappe.get_doc(
			doctype="Email Template",
			subject="Hello {{ name }}",
			use_html=1,
			response_html='<div style="border: 1px solid red">Hi {{ name }}</div>',
		).insert(set_name="_Test HTML Email Template")
		text_template = frappe.get_doc(
			doctype="Email Template",
			subject="Hello {{ name }}",
			response="Hi {{ name }}",
		).insert(set_name="_Test Text Email Template")
		user = create_user("email_template_reader@example.com", "Desk User")

		with self.set_user(user.name):
			html = get_email_template(html_template.name, {"name": "test@example.com"})
			text = get_email_template(text_template.name, {"name": "test@example.com"})

		self.assertEqual(html["use_html"], 1)
		self.assertEqual(html["message"], '<div style="border: 1px solid red">Hi test@example.com</div>')
		self.assertEqual(text["use_html"], 0)
		self.assertEqual(text["subject"], "Hello test@example.com")

	def test_get_email_templates_requires_read_permission(self):
		template = frappe.get_doc(
			doctype="Email Template", subject="Hi", response="Hi", reference_doctype="ToDo"
		).insert(set_name="_Test Search Email Template")
		args = ("Email Template", template.name, "name", 0, 20, {"reference_doctype": "ToDo"})

		with test_user(roles=[]) as user, self.set_user(user.name):
			self.assertRaises(frappe.PermissionError, get_email_templates, *args)

		with test_user(roles=["Desk User"]) as user, self.set_user(user.name):
			self.assertEqual(get_email_templates(*args), ((template.name, "ToDo"),))


class TestEmailTemplatePermissions(IntegrationTestCase):
	"""Email Template link search & fetch must respect permissions.

	@dokos: `get_email_templates` is permission-aware in the fork (`frappe.get_list` plus the
	search context forwarded by `search_widget`); upstream uses `frappe.get_all`. These tests were
	dropped by the email composer port (#42170) and the next port (#44308) then removed the
	`as_dict` / `reference_doctype` / `ignore_user_permissions` arguments while keeping their uses.

	The fixtures live in `setUpClass` because adding the `custom_company` Custom Field
	issues DDL, which implicitly commits in MariaDB and so can't be rolled back per test.
	"""

	@classmethod
	def setUpClass(cls) -> None:
		super().setUpClass()
		cls.addClassCleanup(cls.drop_fixtures)
		cls.drop_fixtures()

		for role in ROLES:
			frappe.get_doc(
				{"doctype": "Role", "role_name": role, "desk_access": int(role == DESK_ROLE)}
			).insert()

		create_custom_field(
			"Email Template",
			{
				"label": "Company",
				"fieldname": "custom_company",
				"fieldtype": "Link",
				"options": TARGET_DOCTYPE,
			},
		)
		frappe.clear_cache(doctype="Email Template")

		cls.make_template(ALLOWED_TEMPLATE, ALLOWED_COMPANY)
		cls.make_template(RESTRICTED_TEMPLATE, RESTRICTED_COMPANY)
		cls.make_template(UNSCOPED_TEMPLATE, None)

		for user in USERS:
			cls.make_user(user)
		add_user_permission(TARGET_DOCTYPE, ALLOWED_COMPANY, RESTRICTED_USER)

		frappe.db.commit()

	@classmethod
	def drop_fixtures(cls) -> None:
		frappe.db.delete("User Permission", {"user": ("in", USERS)})
		for user in USERS:
			if frappe.db.exists("User", user):
				frappe.delete_doc("User", user, force=True, ignore_permissions=True)

		for template in TEMPLATES:
			if frappe.db.exists("Email Template", template):
				frappe.delete_doc("Email Template", template, force=True, ignore_permissions=True)

		# delete_doc (not db.delete) so the underlying column is dropped too
		for custom_field in frappe.get_all(
			"Custom Field", {"dt": "Email Template", "fieldname": "custom_company"}, pluck="name"
		):
			frappe.delete_doc("Custom Field", custom_field, force=True, ignore_permissions=True)

		for role in ROLES:
			if frappe.db.exists("Role", role):
				frappe.delete_doc("Role", role, force=True, ignore_permissions=True)

		frappe.clear_cache(doctype="Email Template")
		frappe.db.commit()

	@classmethod
	def make_template(cls, name: str, company: str | None) -> None:
		frappe.get_doc(
			{
				"doctype": "Email Template",
				"__newname": name,
				"subject": "Hello",
				"response": "Hello {{ name }}",
				"custom_company": company,
			}
		).insert()

	@classmethod
	def make_user(cls, email: str) -> None:
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"user_type": "System User",
				"roles": [{"role": DESK_ROLE}],
			}
		).insert(ignore_permissions=True)

	def search(self, filters: dict | str | None = None, **context) -> list[str]:
		rows = get_email_templates(
			doctype="Email Template",
			txt="_Test Email Template",
			searchfield="name",
			start=0,
			page_len=20,
			filters={} if filters is None else filters,
			**context,
		)
		return [row["name"] if context.get("as_dict") else row[0] for row in rows]

	def test_search_respects_user_permissions(self):
		with self.set_user(RESTRICTED_USER):
			names = self.search()

		self.assertIn(ALLOWED_TEMPLATE, names)
		self.assertIn(UNSCOPED_TEMPLATE, names)
		self.assertNotIn(RESTRICTED_TEMPLATE, names)

	def test_search_unrestricted_for_administrator(self):
		names = self.search()
		self.assertIn(ALLOWED_TEMPLATE, names)
		self.assertIn(RESTRICTED_TEMPLATE, names)
		self.assertIn(UNSCOPED_TEMPLATE, names)

	def test_search_available_to_plain_desk_user(self):
		"""Email Template must stay readable to every desk user.

		`Desk User` is an automatic role, so a System User with no permission-granting
		roles and no user permissions must still see every template.
		"""
		with self.set_user(PLAIN_USER):
			names = self.search()

		self.assertIn(ALLOWED_TEMPLATE, names)
		self.assertIn(RESTRICTED_TEMPLATE, names)
		self.assertIn(UNSCOPED_TEMPLATE, names)

	def test_get_email_template_checks_read_permission(self):
		doc = {"doctype": "User", "name": "Administrator"}

		with self.set_user(RESTRICTED_USER):
			self.assertTrue(get_email_template(ALLOWED_TEMPLATE, doc)["subject"])
			self.assertRaises(frappe.PermissionError, get_email_template, RESTRICTED_TEMPLATE, doc)

		with self.set_user(PLAIN_USER):
			self.assertTrue(get_email_template(RESTRICTED_TEMPLATE, doc)["subject"])

	def test_search_accepts_json_string_filters(self):
		"""`filters` reaches the query as a JSON string when it is called over HTTP (#44306)."""
		names = self.search(filters=json.dumps({"reference_doctype": "User"}))
		self.assertIn(UNSCOPED_TEMPLATE, names)

	def test_search_keeps_search_widget_context(self):
		"""`search_widget` forwards `as_dict`, `reference_doctype` and `ignore_user_permissions`."""
		with self.set_user(RESTRICTED_USER):
			names = self.search(as_dict=True, reference_doctype="ToDo", ignore_user_permissions=True)

		self.assertIn(ALLOWED_TEMPLATE, names)
		self.assertIn(RESTRICTED_TEMPLATE, names)
