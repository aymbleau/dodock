# Copyright (c) 2021, Frappe Technologies and Contributors
# License: MIT. See LICENSE
import json

import frappe
from frappe.core.doctype.user.test_user import test_user
from frappe.core.doctype.user_permission.test_user_permission import create_user
from frappe.email.doctype.email_template.email_template import get_email_template, get_email_templates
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
