# Copyright (c) 2026, Dokos SAS and contributors
# For license information, please see license.txt

import copy  # @dokos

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

	# @dokos
	def apply_fieldlevel_read_permissions(self):
		from frappe.email.doctype.email_group.email_group import get_readable_member_sources

		member = frappe.get_doc("Email Group Member", self.parent)
		member.check_permission("read")
		readable = get_readable_member_sources(member.email_group, [self])
		if not readable.get(self.parent):
			frappe.throw(_("Not permitted to read this origin."), frappe.PermissionError)
		super().apply_fieldlevel_read_permissions()

	# @dokos
	def copy_with_fieldlevel_read_permissions(self):
		doc = frappe.get_doc(copy.deepcopy(self.as_dict()))
		doc.apply_fieldlevel_read_permissions()
		return doc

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
		from frappe.email.doctype.email_group.email_group_service import get_origin_key

		return get_origin_key(self.as_dict())


# @dokos
def get_permission_query_conditions(user=None, filters=None):
	from frappe.email.doctype.email_group.email_group import get_readable_member_sources

	user = user or frappe.session.user
	if user == "Administrator":
		return ""
	previous_user = frappe.session.user
	try:
		if user != previous_user:
			frappe.set_user(user)
		parent = filters.get("parent") if isinstance(filters, dict) else None
		member_filters = {"name": parent} if isinstance(parent, str) and parent else None
		members = frappe.get_list(
			"Email Group Member", filters=member_filters, fields=["name", "email_group"], limit=0
		)
		if not members:
			return "1 = 0"
		groups = {row.name: row.email_group for row in members}
		origins = frappe.get_all(
			"Email Group Member Source",
			filters={"parenttype": "Email Group Member", "parent": ["in", list(groups)]},
			fields=["name", "parent", "origin_type", "source", "reference_doctype", "reference_name"],
			limit=0,
		)
		by_group = {}
		for origin in origins:
			by_group.setdefault(groups[origin.parent], []).append(origin)
		allowed = []
		for group, rows in by_group.items():
			for readable in get_readable_member_sources(group, rows).values():
				allowed.extend(origin.name for origin in readable)
		if not allowed:
			return "1 = 0"
		values = ", ".join(frappe.db.escape(name) for name in allowed)
		return f"`tabEmail Group Member Source`.`name` in ({values})"
	finally:
		if user != previous_user:
			frappe.set_user(previous_user)


def on_doctype_update():
	frappe.db.add_unique("Email Group Member Source", ("parent", "origin_key"))
