# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Contacts (Address portal web list).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
from pathlib import Path

import frappe
from frappe.contacts.doctype.address.address import get_address_list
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
