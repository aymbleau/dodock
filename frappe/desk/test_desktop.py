# Copyright (c) 2015, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE

import frappe
from frappe.desk.desktop import get_desktop_page
from frappe.desk.doctype.workspace.workspace import save_page
from frappe.tests import IntegrationTestCase


class TestDesktop(IntegrationTestCase):
	DESK_USER = "test-desktop-desk-user@example.com"

	def test_get_desktop_page_accepts_native_dict(self):
		workspace = frappe.db.get_value("Workspace", {"public": 1}, "name")
		# page as a native dict instead of a JSON string (frappe.parse_json passthrough)
		result = get_desktop_page({"name": workspace})
		self.assertIsInstance(result, dict)
		self.assertIn("charts", result)

	def test_custom_block_with_a_translated_label_stays_on_the_page(self):
		block = "Acme Occupancy Block"
		page = f"Test Acme Page-{self.DESK_USER}"
		frappe.get_doc(
			{
				"doctype": "Translation",
				"language": "fr",
				"source_text": block,
				"translated_text": "Bloc d'occupation Acme",
			}
		).insert()
		frappe.get_doc(
			{
				"doctype": "User",
				"email": self.DESK_USER,
				"first_name": "Jane",
				"send_welcome_email": 0,
				"roles": [{"role": "Desk User"}],
			}
		).insert()
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user(self.DESK_USER)

		frappe.get_doc({"doctype": "Custom HTML Block", "name": block, "html": "<p>Acme</p>"}).insert()
		frappe.get_doc(
			{
				"doctype": "Workspace",
				"title": "Test Acme Page",
				"label": page,
				"content": "[]",
				"module": "Desk",
				"type": "Workspace",
				"for_user": self.DESK_USER,
			}
		).insert(ignore_permissions=True)
		save_page(
			name=page,
			public=0,
			new_widgets={"custom_block": [{"custom_block_name": block, "label": block}]},
			blocks=frappe.as_json(
				[{"type": "custom_block", "data": {"custom_block_name": block, "col": 12}}]
			),
		)

		self.addCleanup(setattr, frappe.local, "lang", frappe.local.lang)
		frappe.local.lang = "fr"
		items = get_desktop_page({"name": page, "title": "Test Acme Page", "public": 0})["custom_blocks"][
			"items"
		]

		# The desk finds a block's data by the name stored in the page content, whatever the language.
		self.assertEqual([item.get("label") for item in items], ["Bloc d'occupation Acme"])
		self.assertEqual([item.get("original_label") for item in items], [block])
