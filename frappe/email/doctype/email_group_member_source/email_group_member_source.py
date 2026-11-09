# Copyright (c) 2026, Dokos SAS and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime


# @dokos
class EmailGroupMemberSource(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		active: DF.Check
		contact: DF.Link | None
		ended_on: DF.Datetime | None
		origin_key: DF.Data | None
		origin_type: DF.Literal["Dynamic", "Generic", "Import", "Manual", "Synchronized", "Legacy"]
		parent: DF.Data
		parentfield: DF.Data
		parenttype: DF.Data
		reference_doctype: DF.Link | None
		reference_name: DF.DynamicLink | None
		filter_snapshot: DF.LongText | None
		import_filename: DF.Data | None
		source: DF.Link | None
		started_on: DF.Datetime | None
		user: DF.Link | None
		started_by: DF.Link | None
	# end: auto-generated types

	def validate(self):
		# @dokos
		if self.is_new():
			self.started_on = self.started_on or now_datetime()
			self.started_by = self.started_by or frappe.session.user
		# @dokos
		if self.origin_type == "Legacy" and self.is_new():
			frappe.throw(_("Legacy origins are reserved for existing records."))
		self._validate_origin()
		self.origin_key = self._get_origin_key()
		if not self.active and not self.ended_on:
			self.ended_on = now_datetime()
		elif self.active:
			self.ended_on = None

	def _validate_origin(self):
		# @dokos
		if self.origin_type == "Dynamic":
			if not (
				(self.source and self.reference_doctype and self.reference_name)
				or (not self.source and not self.active and self.origin_key)
			):
				frappe.throw(_("A dynamic origin requires a source and a referenced document."))
		elif self.origin_type == "Manual":
			if self.source:
				frappe.throw(_("A manual origin cannot reference a source."))
			if bool(self.reference_doctype) != bool(self.reference_name):
				frappe.throw(_("A manual origin must provide both referenced document fields."))
		elif self.origin_type == "Generic":
			if self.source or not (self.reference_doctype and self.reference_name):
				frappe.throw(_("A generic origin requires a referenced document without a source."))
		# @dokos
		elif self.origin_type == "Import":
			if self.source or bool(self.reference_doctype) != bool(self.reference_name):
				frappe.throw(_("An import origin must provide both referenced document fields or neither."))
		elif self.origin_type == "Synchronized":
			if self.source or not (self.reference_doctype and self.reference_name):
				frappe.throw(_("A synchronized origin requires a referenced document without a source."))
		elif self.origin_type == "Legacy":
			if bool(self.reference_doctype) != bool(self.reference_name):
				frappe.throw(_("A legacy origin must provide both referenced document fields."))
			if self.source:
				frappe.throw(_("A legacy origin cannot reference a source."))

	def _get_origin_key(self):
		# @dokos
		if self.origin_type == "Dynamic" and not self.source and not self.active and self.origin_key:
			return self.origin_key
		if self.origin_type in ("Manual", "Import") and not self.reference_doctype:
			return self.origin_type.lower()
		return "|".join(
			[
				self.origin_type.lower(),
				self.source or "",
				self.reference_doctype or "",
				self.reference_name or "",
			]
		)


def on_doctype_update():
	frappe.db.add_unique("Email Group Member Source", ("parent", "origin_key"))
