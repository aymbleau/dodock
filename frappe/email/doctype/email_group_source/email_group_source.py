# Copyright (c) 2026, Dokos SAS and contributors
# For license information, please see license.txt

import json

# @dokos
from collections import Counter
from contextlib import contextmanager

import frappe
from frappe import _
from frappe.model.document import Document

# @dokos
STANDARD_FIELDS = {"name", "owner", "creation", "modified", "modified_by", "docstatus", "idx"}
EMAIL_FIELD_TYPES = {"Data", "Small Text", "Text", "Code", "Read Only"}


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
		generic_email_field: DF.Literal[None]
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

	# @dokos
	def on_trash(self):
		group_meta = frappe.get_meta("Email Group")
		if (
			group_meta.has_field("import_source")
			and frappe.db.get_value("Email Group", self.email_group, "import_source") == self.name
		):
			frappe.has_permission("Email Group", "write", doc=self.email_group, throw=True)
			frappe.db.set_value("Email Group", self.email_group, "import_source", None)
		from frappe.email.doctype.email_group.email_group_service import deactivate_source_origins

		deactivate_source_origins(self.email_group, self.name, unlink=True)

	# @dokos
	def _validate_source_doctype(self):
		meta = frappe.get_meta(self.source_doctype)
		if meta.istable or meta.issingle:
			frappe.throw(_("Source DocType must be a non-single document type."))
		frappe.has_permission(self.source_doctype, "read", throw=True)

	def _validate_filters(self):
		if not self.filters:
			self.filters = "[]"
			return

		try:
			filters = frappe.parse_json(self.filters)
		except TypeError, json.JSONDecodeError:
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
	from frappe.email.doctype.email_group.email_group_resolver import RESOLVER_STATUSES, resolve_candidates
	from frappe.email.doctype.email_group.email_group_service import get_eligibility, get_writable_group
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
	projection_candidates = {}
	projection_uncertain = False
	resolution_errors = []
	source_summaries = []
	resolution_counts = Counter()
	page_size = 250

	for source_row in source_docs:
		source = frappe.get_doc("Email Group Source", source_row.name)
		projection_candidates[source.name] = []
		if source.contact_discovery == "None" and not source.generic_email_field:
			projection_uncertain = True
		frappe.has_permission(source.source_doctype, "read", throw=True)
		filters = frappe.parse_json(source.filters or "[]")
		unsubscribe_field = frappe.get_meta(source.source_doctype).get_field("unsubscribed")
		source_counts = Counter()
		record_count = 0
		doctype_start = 0
		references = []

		while True:
			documents = frappe.get_list(
				source.source_doctype,
				filters=filters,
				fields=["name", "unsubscribed"] if unsubscribe_field else ["name"],
				order_by="name asc",
				limit_start=doctype_start,
				limit=page_size,
			)
			if not documents:
				break
			if unsubscribe_field and any(document.get("unsubscribed") for document in documents):
				projection_uncertain = True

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
			projection_candidates[source.name] = resolved["results"]
			if resolved["counts"].get("error") or resolved["counts"].get("no_permission"):
				projection_uncertain = True
			resolution_counts.update(resolved["counts"])
			for candidate in resolved["results"]:
				if candidate["status"] in ("error", "no_permission"):
					resolution_errors.append({
						"reference_doctype": candidate["reference_doctype"],
						"reference_name": candidate["reference_name"],
						"reason": candidate.get("reason"),
					})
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
	manual_sources = (
		frappe.get_all(
			"Email Group Member Source",
			filters={
				"parenttype": "Email Group Member",
				"parent": ["in", member_names],
				"origin_type": ["in", ["Manual", "Generic"]],
				"active": 1,
			},
			fields=["parent", "origin_type"],
			limit=0,
		)
		if member_names
		else []
	)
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

	projection = project_synchronization(group, projection_candidates) if not projection_uncertain else None
	if projection is not None:
		blocked = projection.pop("blocked")
		for row in rows:
			if row["status"] == "new" and row["canonical_email"] in blocked:
				row["status"] = "excluded"
				row["reason"] = "manually_removed"
			row["change"] = "exit" if row["canonical_email"] in projection["exits"] else (
				"entry" if row["canonical_email"] in projection["entries"] else "unchanged"
			)
		existing_emails = {row["canonical_email"] for row in rows}
		for member in projection.pop("departing"):
			if (member.canonical_email or member.email.casefold()) in existing_emails:
				continue
			rows.append({
				"email": member.email,
				"canonical_email": member.canonical_email or member.email.casefold(),
				"status": "leaving",
				"change": "exit",
				"reason": "",
				"sources": [],
				"manual_retained": False,
			})
		projection["entries"] = len(projection["entries"])
		projection["exits"] = len(projection["exits"])
	rows.sort(key=lambda row: row["canonical_email"])
	counts = Counter(row["status"] for row in rows)
	return {
		"projection": projection,
		"sources": source_summaries,
		"resolution_errors": resolution_errors,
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
				row.get("manual_retained", False) or row["status"] == "manual_retained" for row in rows
			),
			"no_contact": resolution_counts.get("no_contact", 0),
			"no_email": resolution_counts.get("no_email", 0),
			"errors": resolution_counts.get("error", 0) + resolution_counts.get("no_permission", 0),
		},
	}


# @dokos
def project_synchronization(group, candidates_by_source):
	from frappe.email.doctype.email_group.email_group_service import get_origin_key

	source_names = set(
		frappe.get_all("Email Group Source", filters={"email_group": group.name}, pluck="name", limit=0)
	)
	visible_sources = set(
		frappe.get_list("Email Group Source", filters={"email_group": group.name}, pluck="name", limit=0)
	)
	members = frappe.get_all(
		"Email Group Member",
		filters={"email_group": group.name},
		fields=["name", "email", "canonical_email", "membership_status", "manually_removed"],
		limit=0,
	)
	visible_members = set(
		frappe.get_list("Email Group Member", filters={"email_group": group.name}, pluck="name", limit=0)
	)
	if (
		not candidates_by_source
		or visible_sources != source_names
		or visible_members != {member.name for member in members}
	):
		return None

	by_email = {(member.canonical_email or member.email).casefold(): member for member in members}
	before = {email for email, member in by_email.items() if member.membership_status == "Active"}
	matched_origins = set()
	retained_excluded = set()
	after = set()
	for source, candidates in candidates_by_source.items():
		for candidate in candidates:
			email = candidate.get("canonical_email")
			if not email:
				continue
			origin = get_origin_key({
				"origin_type": "Dynamic",
				"source": source,
				"reference_doctype": candidate.get("reference_doctype"),
				"reference_name": candidate.get("reference_name"),
			})
			if candidate["status"] == "excluded":
				retained_excluded.add((email, origin))
			elif candidate["status"] in ("admissible", "duplicate"):
				matched_origins.add(origin)
				if not (by_email.get(email) and by_email[email].manually_removed):
					after.add(email)

	if members:
		origins = frappe.get_all(
			"Email Group Member Source",
			filters={
				"parenttype": "Email Group Member",
				"parent": ["in", [member.name for member in members]],
				"active": 1,
			},
			fields=["parent", "origin_type", "source", "origin_key"],
			limit=0,
		)
		by_name = {member.name: (member.canonical_email or member.email).casefold() for member in members}
		parents_with_origins = {origin.parent for origin in origins}
		after.update(
			by_name[member.name]
			for member in members
			if member.membership_status == "Active" and member.name not in parents_with_origins
		)
		for origin in origins:
			email = by_name[origin.parent]
			if email not in before:
				continue
			if origin.origin_type != "Dynamic" or origin.source not in source_names:
				after.add(email)
			elif origin.source in candidates_by_source and (
				origin.origin_key in matched_origins or (email, origin.origin_key) in retained_excluded
			):
				after.add(email)
	entries, exits = after - before, before - after
	return {
		"current": len(before),
		"total": len(after),
		"entries": entries,
		"exits": exits,
		"departing": [by_email[email] for email in exits],
		"blocked": {email for email, member in by_email.items() if member.manually_removed},
	}


# @dokos
def synchronize_sources(email_group: str, *, run_as_responsible: bool = False) -> list[dict]:
	from frappe.email.doctype.email_group.email_group_service import deactivate_source_origins

	sources = frappe.get_all(
		"Email Group Source",
		filters={"email_group": email_group},
		pluck="name",
	)
	results = []
	for source_name in sources:
		source = frappe.get_doc("Email Group Source", source_name)
		source.db_set({"last_sync_status": "Running", "last_sync_error": None}, update_modified=False)
		frappe.db.savepoint("email_group_sync_source")
		if not source.enabled:
			try:
				# @dokos
				with source_execution_user(source, run_as_responsible):
					deactivated = deactivate_source_origins(email_group, source.name)
				source.db_set(
					{
						"last_sync_status": "Succeeded",
						"last_sync_at": frappe.utils.now_datetime(),
						"last_sync_summary": _("{0} origins removed from disabled source").format(
							deactivated
						),
						"last_sync_error": None,
					},
					update_modified=False,
				)
				results.append({"source": source.name, "status": "Succeeded", "origins_removed": deactivated})
			except Exception as exc:
				frappe.db.rollback(save_point="email_group_sync_source")
				results.append(mark_source_sync_failed(source, "cleanup failed", exc))
			continue
		try:
			# @dokos
			with source_execution_user(source, run_as_responsible):
				result = (
					synchronize_source(source, check_existing_access=True)
					if run_as_responsible
					else synchronize_source(source)
				)
			source.db_set(
				{
					"last_sync_status": result["status"],
					"last_sync_at": frappe.utils.now_datetime(),
					"last_sync_summary": result["summary"],
					"last_sync_error": None,
				},
				update_modified=False,
			)
			results.append(result)
		except Exception as exc:
			frappe.db.rollback(save_point="email_group_sync_source")
			results.append(mark_source_sync_failed(source, "synchronization failed", exc))
	return results


# @dokos
@contextmanager
def source_execution_user(source, run_as_responsible: bool):
	if not run_as_responsible:
		yield
		return

	user = source.responsible_user
	if not user or user == "Guest" or not frappe.db.get_value("User", user, "enabled"):
		frappe.throw(_("The source needs an enabled responsible user for scheduled synchronization."))

	previous_user = frappe.session.user
	try:
		frappe.set_user(user)
		frappe.has_permission("Email Group", "write", doc=source.email_group, throw=True)
		frappe.has_permission("Email Group Source", "read", doc=source, throw=True)
		frappe.has_permission(source.source_doctype, "read", throw=True)
		yield
	finally:
		frappe.set_user(previous_user)


# @dokos
def mark_source_sync_failed(source, title: str, exc: Exception) -> dict:
	traceback = frappe.get_traceback()
	if isinstance(exc, frappe.PermissionError):
		error = _("The user running the synchronization lacks permission to access this source or its records.")
	elif isinstance(exc, frappe.ValidationError) and str(exc):
		error = str(exc)
	elif title == "cleanup failed":
		error = _("Could not remove origins from the disabled source. See the error log for technical details.")
	else:
		error = _("Synchronization failed. See the error log for technical details.")
	source.db_set(
		{
			"last_sync_status": "Failed",
			"last_sync_at": frappe.utils.now_datetime(),
			"last_sync_summary": None,
			"last_sync_error": error,
		},
		update_modified=False,
	)
	frappe.log_error(
		title=_("Email Group Source {0}: {1}").format(source.name, _(title)),
		message=traceback,
		reference_doctype="Email Group Source",
		reference_name=source.name,
	)
	return {"source": source.name, "status": "Failed", "error": error}


# @dokos
def synchronize_source(source, *, check_existing_access: bool = False) -> dict:
	from frappe.email.doctype.email_group.email_group_resolver import resolve_candidates
	from frappe.email.doctype.email_group.email_group_service import get_origin_key, synchronize_members

	# @dokos
	if source.contact_discovery == "None" and not source.generic_email_field:
		frappe.throw(_("Choose an email field before synchronizing a source without contact discovery."))

	member_names = frappe.get_all(
		"Email Group Member", filters={"email_group": source.email_group}, pluck="name"
	)
	# @dokos
	previous_rows = (
		frappe.get_all(
			"Email Group Member Source",
			filters={
				"parent": ["in", member_names],
				"origin_type": "Dynamic",
				"source": source.name,
				"active": 1,
			},
			fields=["parent", "origin_key", "reference_doctype", "reference_name"],
		)
		if member_names
		else []
	)
	previous_origins = {row.origin_key for row in previous_rows}
	filters = frappe.parse_json(source.filters or "[]")
	unsubscribed_field = (
		"unsubscribed" if frappe.get_meta(source.source_doctype).get_field("unsubscribed") else None
	)
	unsubscribed_names = set()
	page_size = 250
	start = 0
	references = []
	while True:
		documents = frappe.get_list(
			source.source_doctype,
			filters=filters,
			fields=["name", unsubscribed_field] if unsubscribed_field else ["name"],
			order_by="name asc",
			limit_start=start,
			limit=page_size,
		)
		if not documents:
			break
		if unsubscribed_field:
			unsubscribed_names.update(
				document.name for document in documents if document.get(unsubscribed_field)
			)
		references.extend(
			{"reference_doctype": source.source_doctype, "reference_name": document.name}
			for document in documents
		)
		start += len(documents)
		if len(documents) < page_size:
			break

	# @dokos
	if check_existing_access:
		visible_names = {row["reference_name"] for row in references}
		for row in previous_rows:
			if (
				row.reference_doctype == source.source_doctype
				and row.reference_name
				and row.reference_name not in visible_names
				and frappe.db.exists(row.reference_doctype, row.reference_name)
				and not frappe.has_permission(row.reference_doctype, "read", doc=row.reference_name)
			):
				frappe.throw(
					_("Some existing source documents are no longer accessible to the responsible user."),
					exc=frappe.PermissionError,
				)

	resolved = resolve_candidates(
		references,
		email_group=source.email_group,
		selection_mode=source.selection_mode,
		contact_discovery=source.contact_discovery,
		contact_fields=[row.fieldname for row in source.contact_fields],
		generic_email_field=source.generic_email_field,
		allow_generic_fallback=bool(source.generic_email_field and source.selection_mode != "Direct Email"),
	)
	counts = resolved["counts"]
	failed_references = {
		(candidate["reference_doctype"], candidate["reference_name"])
		for candidate in resolved["results"]
		if candidate["status"] in ("error", "no_permission")
	}
	candidates = [
		{
			"email": candidate["email"],
			"reference_doctype": candidate["reference_doctype"],
			"reference_name": candidate["reference_name"],
			"contact": candidate.get("contact"),
			"user": candidate.get("user"),
			"unsubscribed": candidate["reference_name"] in unsubscribed_names,
		}
		for candidate in resolved["results"]
		if candidate["status"] in ("admissible", "duplicate")
	]
	# @dokos
	member_emails = (
		{
			row.name: (row.canonical_email or row.email).casefold()
			for row in frappe.get_all(
				"Email Group Member",
				filters={"name": ["in", member_names]},
				fields=["name", "email", "canonical_email"],
			)
		}
		if member_names
		else {}
	)
	excluded_origins = {
		(
			candidate["canonical_email"],
			get_origin_key(
				{
					"origin_type": "Dynamic",
					"source": source.name,
					"reference_doctype": candidate["reference_doctype"],
					"reference_name": candidate["reference_name"],
				}
			),
		)
		for candidate in resolved["results"]
		if candidate["status"] == "excluded" and candidate.get("canonical_email")
	}
	preserved_origins = {
		(row.parent, row.origin_key)
		for row in previous_rows
		if (member_emails.get(row.parent), row.origin_key) in excluded_origins
		or (row.reference_doctype, row.reference_name) in failed_references
	}
	result = synchronize_members(
		source.email_group,
		candidates,
		origin_type="Dynamic",
		source=source.name,
		filter_snapshot=frappe.as_json(filters),
		preserved_origins=preserved_origins,
	)
	if result["counts"]["error"]:
		frappe.throw(
			_("The source synchronization returned {0} errors.").format(result["counts"]["error"]),
			title=_("Source synchronization failed"),
		)
	result_counts = result["counts"]
	# @dokos
	new_members = {
		row["member"]
		for row in result["results"]
		if row["status"] == "added" and not row["already_active"] and row["member"]
	}
	new_active_addresses = (
		frappe.db.count("Email Group Member", {"name": ["in", list(new_members)], "membership_status": "Active"})
		if new_members
		else 0
	)
	member_names = frappe.get_all(
		"Email Group Member", filters={"email_group": source.email_group}, pluck="name"
	)
	active_origins = (
		set(
			frappe.get_all(
				"Email Group Member Source",
				filters={
					"parent": ["in", member_names],
					"origin_type": "Dynamic",
					"source": source.name,
					"active": 1,
				},
				pluck="origin_key",
			)
		)
		if member_names
		else set()
	)
	error_count = result_counts["error"] + counts["error"] + counts["no_permission"]
	return {
		"source": source.name,
		"status": "Failed" if failed_references else "Succeeded",
		"counts": result_counts,
		"resolution_counts": dict(counts),
		"resolution_errors": [
			{
				"reference_doctype": candidate["reference_doctype"],
				"reference_name": candidate["reference_name"],
				"reason": candidate.get("reason"),
			}
			for candidate in resolved["results"]
			if candidate["status"] in ("error", "no_permission")
		],
		"new_active_addresses": new_active_addresses,
		"summary": _(
			"{0} records, {1} addresses resolved, {2} added, {3} unchanged, {4} origins removed, {5} excluded, {6} without email, {7} without Contact, {8}"
		).format(
			len(references),
			sum(counts[status] for status in ("admissible", "duplicate", "excluded")),
			new_active_addresses,
			result_counts["duplicate"],
			len(previous_origins - active_origins),
			result_counts["excluded"] + counts["excluded"],
			counts["no_email"],
			counts["no_contact"],
			(_("{0} error") if error_count == 1 else _("{0} errors")).format(error_count),
		),
	}
