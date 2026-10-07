# Copyright (c) 2026, Dokos SAS and contributors
# For license information, please see license.txt

import json

# @dokos
from collections import Counter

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
		from frappe.email.doctype.email_group_source_contact_field.email_group_source_contact_field import EmailGroupSourceContactField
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


# @dokos
@frappe.whitelist()
def preview_sources(email_group: str, start: int = 0, page_length: int = 50) -> dict:
	from frappe.email.doctype.email_group.email_group_service import get_eligibility, get_writable_group
	from frappe.email.doctype.email_group.email_group_resolver import RESOLVER_STATUSES, resolve_candidates
	from frappe.utils import cint

	group = get_writable_group(email_group)
	start = max(cint(start), 0)
	page_length = min(max(cint(page_length) or 50, 1), 100)
	source_docs = frappe.get_list(
		"Email Group Source",
		filters={"email_group": group.name, "enabled": 1},
		fields=["name"],
		order_by="source_doctype asc, name asc",
		limit=0,
	)
	aggregated = {}
	source_summaries = []
	resolution_counts = Counter()
	page_size = 250

	for source_row in source_docs:
		source = frappe.get_doc("Email Group Source", source_row.name)
		frappe.has_permission(source.source_doctype, "read", throw=True)
		filters = frappe.parse_json(source.filters or "[]")
		source_counts = Counter()
		record_count = 0
		doctype_start = 0
		references = []

		while True:
			documents = frappe.get_list(
				source.source_doctype,
				filters=filters,
				fields=["name"],
				order_by="name asc",
				limit_start=doctype_start,
				limit=page_size,
			)
			if not documents:
				break

			record_count += len(documents)
			references.extend(
				{"reference_doctype": source.source_doctype, "reference_name": document.name}
				for document in documents
			)
			doctype_start += len(documents)
			if len(documents) < page_size:
				break

		if references:
			resolved = resolve_candidates(
				references,
				email_group=group.name,
				selection_mode=source.selection_mode,
				contact_discovery=source.contact_discovery,
				contact_fields=[row.fieldname for row in source.contact_fields],
				generic_email_field=source.generic_email_field,
				allow_generic_fallback=bool(
					source.generic_email_field and source.selection_mode != "Direct Email"
				),
			)
			source_counts.update(resolved["counts"])
			resolution_counts.update(resolved["counts"])
			for candidate in resolved["results"]:
				canonical_email = candidate.get("canonical_email")
				if not canonical_email:
					continue
				entry = aggregated.setdefault(
					canonical_email,
					{
						"email": candidate["email"],
						"canonical_email": canonical_email,
						"statuses": [],
						"reasons": [],
						"members": [],
						"sources": [],
					},
				)
				entry["statuses"].append(candidate["status"])
				if candidate.get("reason") and candidate["reason"] not in entry["reasons"]:
					entry["reasons"].append(candidate["reason"])
				if (
					candidate["status"] == "duplicate"
					and candidate.get("member")
					and candidate["member"] not in entry["members"]
				):
					entry["members"].append(candidate["member"])
				source_info = {"name": source.name, "source_doctype": source.source_doctype}
				if source_info not in entry["sources"]:
					entry["sources"].append(source_info)

		source_summaries.append(
			{
				"name": source.name,
				"source_doctype": source.source_doctype,
				"filters": frappe.as_json(filters),
				"records": record_count,
				"counts": {key: source_counts.get(key, 0) for key in RESOLVER_STATUSES},
			}
		)

	rows = []
	for entry in aggregated.values():
		if entry["members"]:
			status = "active"
		elif "admissible" in entry["statuses"]:
			status = "new"
		else:
			status = "excluded"
		rows.append(
			{
				"email": entry["email"],
				"canonical_email": entry["canonical_email"],
				"status": status,
				"reason": ", ".join(entry["reasons"]) if status == "excluded" else "",
				"sources": entry["sources"],
				"manual_retained": bool(entry.get("manual_retained")),
			}
		)

	members = frappe.get_list(
		"Email Group Member",
		filters={"email_group": group.name, "membership_status": "Active"},
		fields=["name", "email", "canonical_email"],
		limit=0,
	)
	member_names = [member.name for member in members]
	manual_sources = frappe.get_all(
		"Email Group Member Source",
		filters={
			"parenttype": "Email Group Member",
			"parent": ["in", member_names],
			"origin_type": ["in", ["Manual", "Generic"]],
			"active": 1,
		},
		fields=["parent", "origin_type"],
		limit=0,
	) if member_names else []
	manual_origins = {}
	for source in manual_sources:
		manual_origins.setdefault(source.parent, set()).add(source.origin_type)
	known_emails = set(aggregated)
	for member in members:
		if member.name not in manual_origins:
			continue
		canonical_email = member.canonical_email or member.email.casefold()
		if canonical_email in known_emails:
			entry = aggregated[canonical_email]
			entry["manual_retained"] = True
			for origin in sorted(manual_origins[member.name]):
				source_info = {"name": origin, "source_doctype": "Manual"}
				if source_info not in entry["sources"]:
					entry["sources"].append(source_info)
			continue
		eligibility = get_eligibility(group.name, member.email)
		rows.append(
			{
				"email": member.email,
				"canonical_email": canonical_email,
				"status": "manual_retained" if eligibility["eligible"] else "excluded",
				"reason": eligibility["reason"] or "",
				"manual_retained": True,
				"sources": [
					{"name": origin, "source_doctype": "Manual"}
					for origin in sorted(manual_origins[member.name])
				],
			}
		)

	rows.sort(key=lambda row: row["canonical_email"])
	counts = Counter(row["status"] for row in rows)
	return {
		"sources": source_summaries,
		"rows": rows[start : start + page_length],
		"start": start,
		"page_length": page_length,
		"total": len(rows),
		"has_more": start + page_length < len(rows),
		"counts": {
			"new": counts.get("new", 0),
			"active": counts.get("active", 0),
			"excluded": counts.get("excluded", 0),
			"manual_retained": sum(
				row.get("manual_retained", False) or row["status"] == "manual_retained"
				for row in rows
			),
			"no_contact": resolution_counts.get("no_contact", 0),
			"no_email": resolution_counts.get("no_email", 0),
			"errors": resolution_counts.get("error", 0),
		},
	}
