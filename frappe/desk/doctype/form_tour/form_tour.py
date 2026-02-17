# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE

import json

import frappe
from frappe.model.document import Document
from frappe.modules.export_file import export_to_files


class FormTour(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.desk.doctype.form_tour_step.form_tour_step import FormTourStep
		from frappe.types import DF

		dashboard_name: DF.Link | None
		first_document: DF.Check
		include_name_field: DF.Check
		is_standard: DF.Check
		language: DF.Link
		list_name: DF.Literal[
			"List", "Report", "Dashboard", "Kanban", "Gantt", "Calendar", "File", "Image", "Inbox", "Map"
		]
		module: DF.Link | None
		new_document_form: DF.Check
		page_name: DF.Link | None
		page_route: DF.SmallText | None
		reference_doctype: DF.Link | None
		report_name: DF.Link | None
		save_on_complete: DF.Check
		steps: DF.Table[FormTourStep]
		title: DF.Data
		track_steps: DF.Check
		ui_tour: DF.Check
		view_name: DF.Literal["Workspaces", "List", "Form", "Tree", "Page"]
		workspace_name: DF.Link | None
	# end: auto-generated types

	def before_save(self):
		if self.is_standard and not self.module:
			if self.workspace_name:
				self.module = frappe.db.get_value("Workspace", self.workspace_name, "module")
			elif self.dashboard_name:
				dashboard_doctype = frappe.db.get_value("Dashboard", self.dashboard_name, "module")
				self.module = frappe.db.get_value("DocType", dashboard_doctype, "module")
			else:
				self.module = "Desk"
		if not self.ui_tour:
			meta = frappe.get_meta(self.reference_doctype)
			for step in self.steps:
				if step.is_table_field and step.parent_fieldname:
					parent_field_df = meta.get_field(step.parent_fieldname)
					step.child_doctype = parent_field_df.options
					field_df = frappe.get_meta(step.child_doctype).get_field(step.fieldname)
					step.label = field_df.label
					step.fieldtype = field_df.fieldtype
				else:
					field_df = meta.get_field(step.fieldname)
					step.label = field_df.label
					step.fieldtype = field_df.fieldtype

	def on_update(self):
		frappe.cache.delete_key("bootinfo")

		if frappe.conf.developer_mode and self.is_standard:
			export_to_files([["Form Tour", self.name]], self.module)

	def on_trash(self):
		frappe.cache.delete_key("bootinfo")


@frappe.whitelist()
def reset_tour(tour_name: str):
<<<<<<< HEAD
	frappe.only_for("System Manager")
=======
>>>>>>> 9eef4f6dae (fix: force type check in whitelisted methods (#37044))
	for user in frappe.get_all("User", pluck="name"):
		user_doc = frappe.get_doc("User", user.name)
		onboarding_status = frappe.parse_json(user_doc.onboarding_status) or {}  # @dokos
		if onboarding_status:  # @dokos
			onboarding_status.pop(tour_name, None)
			user_doc.onboarding_status = frappe.as_json(onboarding_status)
			user_doc.save(ignore_permissions=True)


@frappe.whitelist()
def update_user_status(value: str, step: str):
	from frappe.utils.telemetry import capture

	# step = frappe.parse_json(step)
	# tour = frappe.parse_json(value)

	frappe.db.set_value("User", frappe.session.user, "onboarding_status", value, update_modified=False)

	frappe.cache.hdel("bootinfo", frappe.session.user)


def get_onboarding_ui_tours():
	if not frappe.get_system_settings("enable_onboarding"):
		return []

	ui_tours = frappe.get_all(
		"Form Tour", filters={"ui_tour": 1, "language": frappe.local.lang}, fields=["page_route", "name"]
	)

	return [[tour.name, json.loads(tour.page_route)] for tour in ui_tours]
