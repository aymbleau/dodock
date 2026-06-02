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

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		if not frappe.flags.in_migrate:
			self.user = frappe.get_user()
			self.can_read = self.get_cached("user_perm_can_read", self.get_can_read_items)
			self.allowed_modules = self.get_cached("user_allowed_modules", self.get_allowed_modules)

		self.allowed_pages = get_allowed_pages(cache=True)
		self.allowed_reports = get_allowed_reports(cache=True)
		self.restricted_doctypes = frappe.cache.get_value("domain_restricted_doctypes")
		self.restricted_pages = frappe.cache.get_value("domain_restricted_pages")

	def get_can_read_items(self):
		if not self.user.can_read:
			self.user.build_permissions()

	def before_save(self):
		self.export_sidebar()
		if not self.for_user:
			self.set_module()

	def export_sidebar(self):
		allow_export = (
			self.app and self.standard and not frappe.flags.in_import and frappe.conf.developer_mode
		)
		if allow_export:
			folder_path = create_directory_on_app_path("workspace_sidebar", self.app)
			file_path = os.path.join(folder_path, f"{frappe.scrub(self.title)}.json")
			doc_export = self.as_dict(no_nulls=True, no_private_properties=True)
			doc_export = strip_default_fields(self, doc_export)
			with open(file_path, "w+") as doc_file:
				doc_file.write(frappe.as_json(doc_export) + "\n")

	def on_trash(self):
		if is_workspace_manager():
			if frappe.conf.developer_mode and self.app:
				delete_file(self.app, self.title)
		else:
			frappe.throw(_("You need to be Workspace Manager to delete a public workspace."))

	def after_rename(self, old, new, merge):
		if self.standard:
			delete_file(self.app, old)
			self.export_sidebar()

	def is_item_allowed(self, name, item_type, allowed_workspaces):
		if frappe.session.user == "Administrator":
			return True

		item_type = item_type.lower()

		if item_type == "doctype":
			return (
				name in (self.can_read or [])
				and name in (self.restricted_doctypes or [])
				and frappe.has_permission(name)
			)
		if item_type == "page":
			return name in self.allowed_pages and name in self.restricted_pages
		if item_type == "report":
			return name in self.allowed_reports
		if item_type == "help":
			return True
		if item_type == "dashboard":
			return True
		if item_type == "url":
			return True
		if item_type == "workspace":
			return name in allowed_workspaces

	def get_cached(self, cache_key, fallback_fn):
		value = frappe.cache.get_value(cache_key, user=frappe.session.user)
		if value is not None:
			return value

		value = fallback_fn()

		# Expire every six hour
		frappe.cache.set_value(cache_key, value, frappe.session.user, 21600)
		return value

	def set_module(self):
		if not self.module:
			self.module = self.get_module_from_items()

	def get_module_from_items(self):
		all_modules_in_sidebars = []

		for item in self.items:
			if item.type != "Section Break" and item.type != "Sidebar Item Group" and item.link_type != "URL":
				try:
					all_modules_in_sidebars.append(frappe.get_doc(item.link_type, item.link_to).module)
				except frappe.DoesNotExistError as e:
					frappe.logger().error(e)
		from collections import Counter

		counts = Counter(all_modules_in_sidebars)
		if counts and counts.most_common(1)[0]:
			return counts.most_common(1)[0][0]

	def get_allowed_modules(self):
		if not self.user.allow_modules:
			self.user.build_permissions()

		return self.user.allow_modules


def delete_file(app, title):
	folder_path = create_directory_on_app_path("workspace_sidebar", app)
	file_path = os.path.join(folder_path, f"{frappe.scrub(title)}.json")
	if os.path.exists(file_path):
		os.remove(file_path)


def is_workspace_manager():
	return "Workspace Manager" in frappe.get_roles()


def create_workspace_sidebar_for_workspaces():
	from frappe.query_builder import DocType

	workspace = DocType("Workspace")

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
