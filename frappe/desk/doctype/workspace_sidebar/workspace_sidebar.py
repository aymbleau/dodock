# Copyright (c) 2025, Frappe Technologies and contributors
# For license information, please see license.txt

"""The v16 sidebar store, kept as an inert archive.

Nothing reads this at runtime and nothing writes a row to it. It stays because it is where a
v16 site's sidebars actually are: the conversion in
`frappe.desk.doctype.sidebar.sidebar` reads these rows, and keeping them is what
makes that conversion re-runnable -- a site migrated by a bad build can be migrated again from
the same source, and nothing anywhere in the upgrade destroys anything.

Retiring, and deliberately not before the rest: while it is here a site migrated by a bad
build can be migrated again from the same rows. It goes with the icon-grid batch, on one of the
two triggers written down in `frappe/desk/RETIRING.md`.
"""

import frappe
from frappe import _
from frappe.model.document import Document


class WorkspaceSidebar(Document):
	_DOCTYPE_NAME = "Workspace Sidebar"

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.desk.doctype.workspace_sidebar_item.workspace_sidebar_item import WorkspaceSidebarItem
		from frappe.types import DF

		app: DF.Autocomplete | None
		for_user: DF.Link | None
		items: DF.Table[WorkspaceSidebarItem]
		module: DF.Text | None
		module_onboarding: DF.Link | None
		standard: DF.Check
		title: DF.Data | None
	# end: auto-generated types

	def validate(self):
		self.refuse_new_rows()

	def refuse_new_rows(self):
		"""An archive takes no new entries.

		A row created here would be a sidebar nothing renders, and -- worse -- a source the
		conversion would read on its next run and turn into a layer somebody never authored.
		Editing an existing row is refused for the same reason.

		Deleting is deliberately not refused: an operator clearing out an archive they have
		finished with is doing the one thing to it that is safe.
		"""
		if frappe.flags.in_migrate or frappe.flags.in_patch or frappe.flags.in_install:
			return

		sidebar_name = f"My Workspaces-{workspace.for_user}"
		existing_sidebar = frappe.db.exists("Workspace Sidebar", sidebar_name)

		if existing_sidebar:
			private_sidebar = frappe.get_doc("Workspace Sidebar", existing_sidebar)
		else:
			# clone sidebar
			base_sidebar = frappe.get_doc("Workspace Sidebar", "My Workspaces")
			private_sidebar = frappe.copy_doc(base_sidebar)
			private_sidebar.title = sidebar_name
			private_sidebar.for_user = workspace.for_user
			private_sidebar.owner = workspace.for_user
			private_sidebar.items = []

		sidebar_item = {
			"label": workspace.title,
			"type": "Link",
			"link_to": f"{workspace.title}-{workspace.for_user}",
			"link_type": "Workspace",
			"icon": workspace.icon,
		}

		private_sidebar.append("items", sidebar_item)

		if existing_sidebar:
			private_sidebar.save()
		else:
			private_sidebar.insert()

	except Exception as e:
		frappe.log_error(title="Error in Adding Private Workspaces", message=e)


@site_cache()
def auto_generate_sidebar_from_module():
	"""Auto generate sidebar from module"""
	sidebars = []
	for module in frappe.get_all("Module Def", pluck="name"):
		if not (
			frappe.db.exists("Workspace Sidebar", {"module": module, "for_user": None})
			or frappe.db.exists("Workspace Sidebar", {"name": module, "for_user": None})
		):
			module_info = get_module_info(module)
			sidebar_items = create_sidebar_items(module_info)
			sidebar = frappe.new_doc("Workspace Sidebar")
			sidebar.title = module
			sidebar.items = sidebar_items
			sidebar.module = module
			sidebar.header_icon = "hammer"
			sidebars.append(sidebar)
	return sidebars


def get_module_info(module_name):
	entities = ["Workspace", "Dashboard", "DocType", "Report", "Page"]
	module_info = {}

	for entity in entities:
		module_info[entity] = {}
		filters = [{"module": module_name}]
		pluck = "name"
		fieldnames = ["name"]
		if entity.lower() == "doctype":
			filters.append({"istable": 0})
		if entity.lower() == "page":
			fieldnames.append("title")
			pluck = None
		module_info[entity] = frappe.get_all(
			entity, filters=filters, fields=fieldnames, pluck=pluck, order_by="creation asc"
		)
