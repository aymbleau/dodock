# Copyright (c) 2026, Dokos SAS and contributors
# For license information, please see license.txt

import json

import frappe
from frappe import _
from frappe.model.document import Document

# @dokos
STANDARD_FIELDS = {"name", "owner", "creation", "modified", "modified_by", "docstatus", "idx"}
EMAIL_FIELD_TYPES = {"Data", "Small Text", "Text", "Code"}


# @dokos
class EmailGroupSource(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.email.doctype.email_group_source_contact_field.email_group_source_contact_field import (
			EmailGroupSourceContactField,
		)
		from frappe.types import DF

		contact_discovery: DF.Literal["Contact", "Dynamic Link", "Configured Link Fields", "None"]
		contact_fields: DF.Table[EmailGroupSourceContactField]
		email_group: DF.Link
		enabled: DF.Check
		filters: DF.Code | None
		generic_email_field: DF.Data | None
		last_sync_at: DF.Datetime | None
		last_sync_error: DF.LongText | None
		last_sync_job_id: DF.Data | None
		last_sync_status: DF.Literal["Never Synced", "Queued", "Running", "Succeeded", "Failed"]
		last_sync_summary: DF.SmallText | None
		responsible_user: DF.Link
		selection_mode: DF.Literal["Primary Contact", "All Contacts", "Direct Email"]
		source_doctype: DF.Link
	# end: auto-generated types

	def validate(self):
		self._validate_source_doctype()
		self._validate_filters()
		self._validate_resolution_configuration()

	def _validate_source_doctype(self):
		meta = frappe.get_meta(self.source_doctype)
		if meta.istable or meta.issingle:
			frappe.throw(_("Source DocType must be a non-single document type."))

	def _validate_filters(self):
		if not self.filters:
			self.filters = "[]"
			return

		try:
			filters = frappe.parse_json(self.filters)
		except (TypeError, json.JSONDecodeError):
			frappe.throw(_("Filters must be valid JSON."))

		if not isinstance(filters, list | dict):
			frappe.throw(_("Filters must be a JSON object or list."))

		if isinstance(filters, dict):
			for fieldname in filters:
				self._validate_filter_field(self.source_doctype, fieldname)
			return

		for condition in filters:
			if not isinstance(condition, list) or len(condition) not in (3, 4):
				frappe.throw(_("Each filter must contain three or four values."))

			if len(condition) == 3:
				fieldname = condition[0]
			else:
				filter_doctype, fieldname = condition[0], condition[1]
				if filter_doctype != self.source_doctype:
					frappe.throw(_("Filters can only target the source DocType."))

			self._validate_filter_field(self.source_doctype, fieldname)

	def _validate_filter_field(self, doctype: str, fieldname: str):
		if fieldname in STANDARD_FIELDS:
			return
		if not frappe.get_meta(doctype).get_field(fieldname):
			frappe.throw(_("{0} is not a field of {1}.").format(fieldname, doctype))

	def _validate_resolution_configuration(self):
		if self.selection_mode == "Direct Email":
			if self.contact_discovery != "None":
				frappe.throw(_("Direct Email requires Contact Discovery to be None."))
			if not self.generic_email_field:
				frappe.throw(_("Direct Email requires a generic email field."))
		else:
			if self.contact_discovery == "None":
				frappe.throw(_("Contact selection requires a contact discovery method."))
			if self.contact_discovery == "Contact" and self.source_doctype != "Contact":
				frappe.throw(_("Contact discovery can only be used with the Contact DocType."))
			if self.contact_discovery == "Configured Link Fields":
				self._validate_contact_fields()

		if self.generic_email_field:
			self._validate_email_field(self.generic_email_field)

	def _validate_contact_fields(self):
		if not self.contact_fields:
			frappe.throw(_("Configured Link Fields requires at least one Contact field."))

		fieldnames = set()
		for row in self.contact_fields:
			if row.fieldname in fieldnames:
				frappe.throw(_("A Contact field can only be configured once."))
			fieldnames.add(row.fieldname)

			field = frappe.get_meta(self.source_doctype).get_field(row.fieldname)
			if not field or field.fieldtype != "Link" or field.options != "Contact":
				frappe.throw(_("{0} must be a Link field to Contact.").format(row.fieldname))

	def _validate_email_field(self, fieldname: str):
		field = frappe.get_meta(self.source_doctype).get_field(fieldname)
		if not field or field.fieldtype not in EMAIL_FIELD_TYPES or field.options != "Email":
			frappe.throw(_("{0} must be an Email field of {1}.").format(fieldname, self.source_doctype))
