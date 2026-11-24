# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Transactional email templates.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_field
from frappe.email.doctype.email_template.email_template import get_email_template, get_email_templates
from frappe.permissions import add_user_permission
from frappe.tests import IntegrationTestCase
from frappe.tests.utils import FrappeTestCase


class TestDokosEmailMastheadBranding(FrappeTestCase):
	"""@dokos: the standard email masthead falls back to Dokos branding, not Frappe's.

	``templates/emails/standard.html`` renders the masthead link/logo for every
	transactional email built ``with_container``/``header``. When the site configures no
	custom brand logo or ``site_url``, the template's hard-coded defaults must be the Dokos
	ones — ``https://dokos.io`` and ``/assets/frappe/images/dokos-logo.png`` — so a stock
	Dodock install never links its emails to frappeframework.com or ships a Frappe logo.

	Neither default carries a structural marker (they are plain Jinja fallbacks), so the
	espresso email redesign (frappe#41026) reverted both to Frappe's
	(``https://frappeframework.com`` / ``frappe-framework-logo.svg``) — a Mode-B clobber
	that renders fine but ships Frappe branding on a dokos email. Restored + re-tagged with
	an inline ``{# @dokos #}`` marker. This guard reads the template on disk: the dokos
	defaults must be present and the upstream ones must not reappear.
	"""

	@classmethod
	def _source(cls):
		path = Path(frappe.get_app_path("frappe")) / "templates/emails/standard.html"
		return path.read_text(encoding="utf-8")

	def test_dokos_masthead_defaults_present(self):
		source = self._source()
		for needle, what in (
			("'https://dokos.io'", "dokos.io default masthead link"),
			("'/assets/frappe/images/dokos-logo.png'", "dokos-logo.png default brand logo"),
		):
			self.assertIn(
				needle,
				source,
				f"@dokos: the standard email masthead dropped its {what} ({needle}) — the "
				"espresso email redesign (frappe#41026) reverted it to Frappe branding.",
			)

	def test_upstream_masthead_defaults_absent(self):
		source = self._source()
		for needle, what in (
			("frappeframework.com", "frappeframework.com default link"),
			("frappe-framework-logo.svg", "Frappe framework default logo"),
		):
			self.assertNotIn(
				needle,
				source,
				f"@dokos: upstream's {what} ({needle}) reappeared in the standard email "
				"masthead — dokos branding must not be reverted to Frappe's.",
			)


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


class TestDokosEmailTemplatePermissions(IntegrationTestCase):
	"""@dokos: Email Template link search & fetch respect permissions (0130b957b93).

	``get_email_templates`` (the composer's Email Template link query) applies User
	Permissions — a template scoped to a company the user can't see is hidden — while
	staying readable to every plain desk user through the automatic ``Desk User`` role;
	``get_email_template`` checks ``read`` before rendering.

	These tests used to live in ``email_template/test_email_template.py``. The composer
	redesign port (frappe#42170) replaced that upstream test file wholesale and deleted
	them (Mode A for the tests; the fix itself survived by luck). They live here now so
	the next port of the upstream file cannot take them along.

	frappe#44306 (JSON-string ``filters``) then took upstream's signature and first lines
	over the fork's: ``as_dict``, ``reference_doctype`` and ``ignore_user_permissions``
	left the signature while the ``get_list`` call kept using them, so every search raised
	``NameError`` (Mode A). ``test_search_forwards_search_widget_context`` also fails on the
	quieter resolution, where the names are dropped from both sides and ``frappe.call``
	discards the context that ``search_widget`` sends.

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

	def search(self) -> list[str]:
		return [
			row[0]
			for row in get_email_templates(
				doctype="Email Template",
				txt="_Test Email Template",
				searchfield="name",
				start=0,
				page_len=20,
				filters={},
			)
		]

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

	def test_search_forwards_search_widget_context(self):
		with patch("frappe.get_list", return_value=[]) as get_list:
			get_email_templates(
				doctype="Email Template",
				txt="",
				searchfield="name",
				start=0,
				page_len=20,
				filters={"reference_doctype": "ToDo"},
				as_dict=True,
				reference_doctype="Communication",
				ignore_user_permissions=True,
			)

		kwargs = get_list.call_args.kwargs
		self.assertFalse(kwargs["as_list"])
		self.assertEqual(kwargs["reference_doctype"], "Communication")
		self.assertTrue(kwargs["ignore_user_permissions"])
		self.assertEqual(kwargs["or_filters"][0], ["reference_doctype", "=", "ToDo"])

	def test_search_accepts_json_string_filters(self):
		"""frappe#44306: `filters` may arrive as a JSON string; the fork's search must keep that."""
		with patch("frappe.get_list", return_value=[]) as get_list:
			get_email_templates(
				doctype="Email Template",
				txt="",
				searchfield="name",
				start=0,
				page_len=20,
				filters=json.dumps({"reference_doctype": "ToDo"}),
			)

		self.assertEqual(get_list.call_args.kwargs["or_filters"][0], ["reference_doctype", "=", "ToDo"])

	def test_get_email_template_checks_read_permission(self):
		doc = {"doctype": "User", "name": "Administrator"}

		with self.set_user(RESTRICTED_USER):
			self.assertTrue(get_email_template(ALLOWED_TEMPLATE, doc)["subject"])
			self.assertRaises(frappe.PermissionError, get_email_template, RESTRICTED_TEMPLATE, doc)

		with self.set_user(PLAIN_USER):
			self.assertTrue(get_email_template(RESTRICTED_TEMPLATE, doc)["subject"])


class TestDokosEmailSubjectHeader(FrappeTestCase):
	"""@dokos: ``EMail.make`` encodes the Subject with ``email.header.Header``.

	Dodock sends mail with ``policy.SMTP`` (a2140d2d0aa) and encodes the subject itself, so a
	non-ASCII subject goes out as an RFC 2047 encoded word. Upstream builds the Subject from the
	plain string and no longer imports ``Header``. The port of frappe#48155 removed the import
	because its last upstream use went away, which left the fork's Subject line with an
	undefined name: every outgoing email failed with ``NameError``.
	"""

	def test_non_ascii_subject_is_encoded(self):
		from frappe.email.email_body import get_email

		mail = get_email(
			recipients=["recipient@example.com"],
			sender="sender@example.com",
			subject="Réunion d'équipe",
			msg="Bonjour",
		).as_string()

		subject_line = next(line for line in mail.splitlines() if line.startswith("Subject:"))
		self.assertIn("=?utf-8?", subject_line.lower())
