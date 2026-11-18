# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Contacts (Address portal web list, Contact email groups).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
from pathlib import Path

import frappe
from frappe.contacts.doctype.address.address import get_address_list
from frappe.contacts.doctype.contact.contact import (
	add_to_email_group,
	get_email_groups_for_contact,
	remove_from_email_group,
)
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests.utils import FrappeTestCase


class TestDokosAddressListHidesDisabled(FrappeTestCase):
	"""@dokos: the portal Address list must not show disabled addresses.

	``get_address_list`` (the portal web-list ``get_list`` callback) appends a
	``disabled = 0`` filter so a customer never sees addresses they have disabled
	(origin 1e78ac35ba, "fix(address web_form): Don't list disabled addresses").
	Upstream frappe has no such filter — the ``disabled`` field is a dokos addition —
	so the portal-list rewrite (PR #40180, "reuse address templates in portal list")
	silently dropped it. The filter carries no ``@dokos`` marker; this guard fails if a
	future port drops it again.

	Both the list-filter form (``[[...]]``, the portal default) and the dict-filter form
	(``frappe._dict(...)``) must apply the exclusion — the rewrite branches on the filter
	type.
	"""

	def _make_address(self, title, disabled):
		existing = frappe.db.get_value("Address", {"address_title": title})
		if existing:
			frappe.db.set_value("Address", existing, "disabled", disabled)
			return existing
		return (
			frappe.get_doc(
				{
					"doctype": "Address",
					"address_title": title,
					"address_type": "Office",
					"address_line1": "_Test Address Line 1",
					"city": "_Test City",
					"country": "India",
					"disabled": disabled,
				}
			)
			.insert()
			.name
		)

	def setUp(self):
		if not frappe.db.exists("Address Template", "India"):
			frappe.get_doc({"doctype": "Address Template", "country": "India", "is_default": 1}).insert()
		self.enabled = self._make_address("_Test Addr Guard Enabled", disabled=0)
		self.disabled = self._make_address("_Test Addr Guard Disabled", disabled=1)

	def test_list_filter_form_excludes_disabled(self):
		rows = get_address_list("Address", None, [["name", "in", [self.enabled, self.disabled]]], 0)
		names = {row.name for row in rows}
		self.assertIn(self.enabled, names)
		self.assertNotIn(
			self.disabled,
			names,
			"@dokos: get_address_list returned a disabled address (list-filter form). The "
			"`disabled = 0` filter (origin 1e78ac35ba) was dropped — restore it.",
		)

	def test_dict_filter_form_excludes_disabled(self):
		rows = get_address_list("Address", None, frappe._dict(name=self.disabled), 0)
		self.assertEqual(
			[row.name for row in rows],
			[],
			"@dokos: get_address_list returned a disabled address (dict-filter form). The "
			"`disabled = 0` filter (origin 1e78ac35ba) was dropped — restore it.",
		)


class TestDokosAddressTitleField(FrappeTestCase):
	"""@dokos: Address keeps ``title_field: address_title``.

	Origin 2434bfbffc, ``fix: Address title``. ``Address.autoname`` builds the document name
	from ``address_title`` (falling back to the first linked document's title), so
	``address_title`` — not the auto-generated name — is what should render wherever an
	Address link shows its title.

	Upstream's address.json sets no ``title_field``, which makes this fork-only state in an
	upstream-owned fixture: the icon/documentation port (#43092, dokos/dodock!11110) dropped
	it while adding an icon, and DocType JSON carries no ``@dokos`` marker to notice it going.
	The same shape already cost Domain its ``title_field`` in an earlier port.
	"""

	def test_address_json_keeps_title_field(self):
		fixture = json.loads(
			(Path(frappe.get_app_path("frappe")) / "contacts/doctype/address/address.json").read_text(
				encoding="utf-8"
			)
		)
		self.assertEqual(
			fixture.get("title_field"),
			"address_title",
			"@dokos: Address lost `title_field: address_title` — Address.autoname builds the "
			"name from address_title, so link titles fall back to the raw document name.",
		)

	def test_address_meta_exposes_the_title_field(self):
		self.assertEqual(
			frappe.get_meta("Address").title_field,
			"address_title",
			"@dokos: Address.title_field is not reaching the meta — link titles and the "
			"form heading will show the document name instead.",
		)


def _make_contact(first_name, email=None, save=True):
	contact = frappe.get_doc(
		{"doctype": "Contact", "first_name": first_name, "status": "Open", "salutation": "Mr"}
	)
	if email:
		contact.add_email(email, 1)
	if save:
		contact.flags.ignore_permissions = True
		contact.insert()
	return contact


class TestDokosContactEmailGroupTrimming(FrappeTestCase):
	"""@dokos: the Contact email-group workflow tolerates leading/trailing spaces.

	Dokos adds an email-group panel to the Contact form (``add_to_email_group`` /
	``remove_from_email_group`` / ``get_email_groups_for_contact``) and trims email ids on
	save (``normalize_email_ids``). These guards used to live in the upstream-owned
	``test_contact.py``, where ports kept breaking them: #42376 (dodock!10766) deleted all
	four, and #43594 (dodock!11318) dropped their ``make_email_group`` import so they errored
	with NameError. They live here so an upstream rewrite of ``test_contact.py`` can no
	longer take them down.
	"""

	def test_email_ids_are_trimmed_on_save(self):
		contact = _make_contact("Whitespace", save=False)
		contact.append("email_ids", {"email_id": "  padded@example.com  ", "is_primary": 1})
		contact.flags.ignore_permissions = True
		contact.insert()

		self.assertEqual(contact.email_ids[0].email_id, "padded@example.com")
		self.assertEqual(contact.email_id, "padded@example.com")
		self.assertEqual(
			frappe.db.get_value("Contact Email", contact.email_ids[0].name, "email_id"),
			"padded@example.com",
		)

	def test_email_group_membership_survives_untrimmed_stored_email(self):
		"""A legacy row with a leading space must still resolve to its group memberships.

		MariaDB ignores trailing spaces but not leading ones, so an untrimmed `Contact Email`
		row used to make the membership invisible and un-removable from the contact form.
		"""
		email = "legacy.member@example.com"
		contact = _make_contact("Legacy Member", email)
		group = make_email_group("Legacy Membership")

		add_to_email_group(contact.name, group.name, email)

		# simulate the legacy dirty data the normalisation now prevents
		frappe.db.set_value("Contact Email", contact.email_ids[0].name, "email_id", f" {email}")

		memberships = get_email_groups_for_contact(contact.name)
		self.assertEqual([m.email_group for m in memberships], [group.name])

		remove_from_email_group(memberships[0].name, contact.name)
		self.assertEqual(get_email_groups_for_contact(contact.name), [])

	def test_add_to_email_group_accepts_untrimmed_email(self):
		email = "untrimmed.arg@example.com"
		contact = _make_contact("Untrimmed Arg", email)
		group = make_email_group("Untrimmed Arg")

		add_to_email_group(contact.name, group.name, f"  {email} ")

		self.assertTrue(frappe.db.exists("Email Group Member", {"email_group": group.name, "email": email}))

	def test_add_to_email_group_rejects_foreign_email(self):
		contact = _make_contact("Foreign Email", "owner@example.com")
		group = make_email_group("Foreign Email")

		with self.assertRaises(frappe.ValidationError):
			add_to_email_group(contact.name, group.name, "someone.else@example.com")


class TestDokosAddressNoAutoLinkForSystemUser(FrappeTestCase):
	"""@dokos: an Address created by a System User is not auto-linked to the parties of
	that user's own Contact (origin e8b505804ca). System Users manage addresses for many
	parties. The frappe#46595 port (!13283, -Xtheirs) dropped the user_type check while it
	replaced the email lookup with `get_user_contacts`.
	"""

	def _link_address_as(self, user_type):
		from frappe.core.doctype.user.test_user import test_user

		roles = ["System Manager"] if user_type == "System User" else []
		with test_user(roles=roles, generated_id=True) as user:
			self.assertEqual(user.user_type, user_type)
			# the User's own Contact is created synchronously only when frappe.in_test is set
			if not frappe.db.exists("Contact", {"user": user.name}):
				frappe.get_doc(
					doctype="Contact",
					first_name=frappe.generate_hash(length=8),
					user=user.name,
					email_ids=[{"email_id": user.email, "is_primary": 1}],
				).insert(ignore_permissions=True)
			for name in frappe.get_all("Contact", {"user": user.name}, pluck="name"):
				contact = frappe.get_doc("Contact", name)
				contact.append("links", {"link_doctype": "User", "link_name": "Administrator"})
				contact.save(ignore_permissions=True)

			address = frappe.new_doc("Address")
			address.owner = user.name
			linked = address.link_address()
			return linked, [(link.link_doctype, link.link_name) for link in address.links]

	def test_system_user_address_is_not_auto_linked(self):
		self.assertEqual(self._link_address_as("System User"), (False, []))

	def test_website_user_address_is_auto_linked(self):
		self.assertEqual(self._link_address_as("Website User"), (True, [("User", "Administrator")]))
