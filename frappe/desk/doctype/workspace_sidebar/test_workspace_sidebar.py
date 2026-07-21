# Copyright (c) 2025, Frappe Technologies and Contributors
# See license.txt

import frappe
from frappe.boot import add_sidebar_entry, get_sidebar_items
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

		# `get_workspaces()` (reached via `get_sidebar_items`) is `@request_cache`-memoised.
		# A live boot always starts with a fresh cache, but the test runner reuses one request
		# across methods, so an earlier test may have cached a workspace list that predates the
		# one just inserted. Clear it so the sidebar payload reflects the workspace under test.
		if getattr(frappe.local, "request_cache", None):
			frappe.local.request_cache.clear()

		sidebar_items = get_sidebar_items()
		item = next(i for i in sidebar_items[title.lower()]["items"] if i["label"] == "Calendar")
		self.assertEqual(item["doc_view"], "Calendar")

	def test_get_sidebar_items_renders_link_less_items(self):
		# `Spacer` and `Sidebar Item Group` carry no `link_type` by design. They must reach the boot
		# payload untouched instead of being handed to the permission check, which used to raise
		# `AttributeError: 'NoneType' object has no attribute 'lower'` and fail the whole session
		# boot for every non-Administrator user.
		title = "Test Link Less Sidebar"
		workspace = frappe.get_doc(
			{
				"doctype": "Workspace",
				"title": title,
				"label": title,
				"category": "Modules",
				"module": "Desk",
				"public": 1,
				"sidebar_items": [
					{"label": "Breathing Room", "type": "Spacer"},
					{"label": "Grouped Reports", "type": "Sidebar Item Group"},
					{"label": "Todos", "type": "Link", "link_type": "DocType", "link_to": "ToDo"},
				],
			}
		).insert(ignore_permissions=True, ignore_if_duplicate=True)
		self.addCleanup(frappe.delete_doc, "Workspace", workspace.name, force=True)

		with self.set_user("test@example.com"):
			# See the note on the memoised workspace list in the test above.
			if getattr(frappe.local, "request_cache", None):
				frappe.local.request_cache.clear()
			sidebar_items = get_sidebar_items()

		labels = [i["label"] for i in sidebar_items[title.lower()]["items"]]
		self.assertEqual(labels, ["Breathing Room", "Grouped Reports", "Todos"])

	def test_add_sidebar_entry_normalizes_legacy_item_type(self):
		# A `Card Break` copy-pasted from a workspace's `links` table into `sidebar_items` isn't a
		# valid `Workspace Sidebar Item` type and carries no `link_type`. It must render as a plain
		# label -- the client builds its renderer class name from `type` and would throw otherwise.
		items = [
			frappe._dict({"label": "Claims", "type": "Card Break"}),
			frappe._dict({"label": "Todos", "type": "Link", "link_type": "DocType", "link_to": "ToDo"}),
		]

		sidebar_items = self.build_sidebar_entry("Legacy Sidebar", items)

		entry = next(i for i in sidebar_items["legacy sidebar"]["items"] if i["label"] == "Claims")
		self.assertEqual(entry["type"], "Section Break")

	def test_add_sidebar_entry_hides_decorative_only_sidebar(self):
		# Decoration alone doesn't earn a sidebar: without a single link the user may open, the
		# workspace stays out of the boot payload (mirrors `Desktop Icon.is_permitted`).
		items = [
			frappe._dict({"label": "Claims", "type": "Card Break"}),
			frappe._dict({"label": "Breathing Room", "type": "Spacer"}),
			frappe._dict({"label": "Reports", "type": "Section Break"}),
		]

		self.assertEqual(self.build_sidebar_entry("Decorative Sidebar", items), {})

	def build_sidebar_entry(self, title, items):
		"""Run `items` through the boot's per-item filter as a non-Administrator user."""
		sidebar_items = {}
		with self.set_user("test@example.com"):
			add_sidebar_entry(
				sidebar_items,
				title=title,
				items=items,
				module="Desk",
				app="frappe",
				header_icon=None,
				module_onboarding=None,
				perm_ctx=frappe.new_doc("Workspace"),
			)
		return sidebar_items
