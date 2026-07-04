# Copyright (c) 2025, Frappe Technologies and Contributors
# See license.txt

import frappe
from frappe.boot import get_sidebar_items
from frappe.tests import IntegrationTestCase

# On IntegrationTestCase, the doctype test records and all
# link-field test record dependencies are recursively loaded
# Use these module variables to add/remove to/from that list
EXTRA_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]
IGNORE_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]


class IntegrationTestWorkspaceSidebar(IntegrationTestCase):
	def test_get_sidebar_items_propagates_doc_view(self):  # @dokos
		# doc_view drives which DocType view (Calendar, Planning, Kanban...) opens
		# when the sidebar link is clicked, so it must round-trip from the authored
		# `Workspace.sidebar_items` all the way to the boot payload the client reads.
		title = "Test Doc View Sidebar"
		workspace = frappe.get_doc(
			{
				"doctype": "Workspace",
				"title": title,
				"label": title,
				"category": "Modules",
				"module": "Desk",
				"public": 1,
				"sidebar_items": [
					{
						"label": "Calendar",
						"type": "Link",
						"link_type": "DocType",
						"link_to": "ToDo",
						"doc_view": "Calendar",
					},
				],
			}
		).insert(ignore_permissions=True, ignore_if_duplicate=True)
		self.addCleanup(frappe.delete_doc, "Workspace", workspace.name, force=True)

		sidebar_items = get_sidebar_items()
		item = next(i for i in sidebar_items[title.lower()]["items"] if i["label"] == "Calendar")
		self.assertEqual(item["doc_view"], "Calendar")
