# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

# Resolves documents to email candidates without writes.
from collections import Counter
from datetime import UTC, datetime, timezone
from typing import Any

import frappe
from frappe import _
from frappe.utils import cint, parse_addr, validate_email_address

# @dokos
RESOLVER_STATUSES = (
	"admissible",
	"duplicate",
	"excluded",
	"no_email",
	"no_contact",
	"no_permission",
	"error",
)

BULK_ADD_BACKGROUND_THRESHOLD = 100
# @dokos: the Desk preview only resolves a sample of a large selection; the rest is resolved on add.
PREVIEW_MAX_SAMPLE = 200
BULK_ADD_JOB_METHOD = (
	"frappe.email.doctype.email_group.email_group_resolver.run_background_candidate_selection"
)
BULK_PREVIEW_BACKGROUND_THRESHOLD = 100
BULK_PREVIEW_JOB_METHOD = "frappe.email.doctype.email_group.email_group_resolver.run_background_candidate_preview"


# @dokos
@frappe.whitelist()
def can_create_customer_contact(customer: str) -> bool:
	from frappe.email.doctype.email_group_settings.email_group_settings import ensure_enabled

	ensure_enabled()
	frappe.has_permission("Customer", "read", doc=customer, throw=True)
	frappe.has_permission("Contact", "create", throw=True)
	if frappe.db.get_value("Customer", customer, "customer_primary_contact"):
		return False
	return not bool(
		frappe.db.exists(
			"Dynamic Link",
			{"parenttype": "Contact", "link_doctype": "Customer", "link_name": customer},
		)
	)


# @dokos
def resolve_candidates(
	references: list[dict[str, Any] | Any],
	*,
	email_group: str,
	selection_mode: str = "Primary Contact",
	contact_discovery: str = "Dynamic Link",
	contact_fields: list[str | dict[str, Any]] | None = None,
	generic_email_field: str | None = None,
	explicit_generic_emails: list[str] | None = None,
	allow_generic_fallback: bool = False,
	progress_callback=None,
) -> dict[str, Any]:
	"""Resolve documents to email candidates without writes.

	References are Contact, User, or business documents. Returns unique
	candidates with contact/user linkage, origin, and eligibility.
	"""
	from frappe.email.doctype.email_group_settings.email_group_settings import ensure_enabled

	ensure_enabled()
	group = frappe.get_doc("Email Group", email_group)
	results: list[dict[str, Any]] = []

	normalized_references = normalize_references(references)
	for index, reference in enumerate(normalized_references, 1):
		results.extend(
			resolve_reference(
				reference,
				group=group,
				selection_mode=selection_mode,
				contact_discovery=contact_discovery,
				contact_fields=contact_fields,
				generic_email_field=generic_email_field,
				allow_generic_fallback=allow_generic_fallback,
			)
		)
		if progress_callback and (index % 25 == 0 or index == len(normalized_references)):
			progress_callback(index, len(normalized_references))

	for email in explicit_generic_emails or []:
		results.append(
			build_email_candidate(
				email,
				group=group,
				reference_doctype=None,
				reference_name=None,
				contact=None,
				user=None,
				origin="generic_explicit",
				is_fallback=False,
			)
		)

	results = apply_candidate_refiners(results, group.name, normalize_references(references))
	results = deduplicate_candidates(results)
	return {
		**make_resolver_result(results),
		"summary": get_resolution_summary(references, results),
	}


# @dokos
def is_reference_doctype_enabled(doctype: str) -> bool:
	from frappe.email.doctype.email_group_settings.email_group_settings import is_doctype_enabled

	return is_doctype_enabled(doctype)


# @dokos
def normalize_references(references: list[dict[str, Any] | Any]) -> list[dict[str, str]]:
	normalized = []
	for reference in references or []:
		if hasattr(reference, "doctype") and hasattr(reference, "name"):
			normalized.append({"reference_doctype": reference.doctype, "reference_name": reference.name})
		elif isinstance(reference, dict) and reference.get("reference_doctype"):
			normalized.append(
				{
					"reference_doctype": reference["reference_doctype"],
					"reference_name": reference.get("reference_name") or reference.get("name"),
				}
			)
		elif isinstance(reference, (list, tuple)) and len(reference) == 2:
			normalized.append({"reference_doctype": reference[0], "reference_name": reference[1]})
	return normalized


# @dokos
def resolve_reference(
	reference: dict[str, str],
	*,
	group,
	selection_mode: str,
	contact_discovery: str,
	contact_fields,
	generic_email_field: str | None,
	allow_generic_fallback: bool,
) -> list[dict[str, Any]]:
	doctype = reference["reference_doctype"]
	name = reference["reference_name"]
	if not doctype or not name:
		return [make_status_row(reference, None, None, "error", reason="missing_reference")]
	if not frappe.has_permission(doctype, "read", doc=name):
		return [make_status_row(reference, None, None, "no_permission", reason="no_permission")]
	if not is_reference_doctype_enabled(doctype):
		return [make_status_row(reference, None, None, "excluded", reason="doctype_disabled")]
	if not frappe.db.exists(doctype, name):
		return [make_status_row(reference, None, None, "error", reason="missing_document")]

	if doctype == "Contact":
		return resolve_contact_reference(
			name, group=group, reference=reference, selection_mode=selection_mode
		)
	validate_generic_email_field(doctype, generic_email_field)  # @dokos
	if doctype == "User":
		return resolve_user_reference(
			name,
			group=group,
			reference=reference,
			selection_mode=selection_mode,
			contact_discovery=contact_discovery,
			generic_email_field=generic_email_field,
			allow_generic_fallback=allow_generic_fallback,
		)
	return resolve_generic_reference(
		doctype,
		name,
		group=group,
		reference=reference,
		selection_mode=selection_mode,
		contact_discovery=contact_discovery,
		contact_fields=contact_fields,
		generic_email_field=generic_email_field,
		allow_generic_fallback=allow_generic_fallback,
	)


# @dokos
def resolve_contact_reference(
	contact_name: str, *, group, reference: dict, selection_mode: str
) -> list[dict]:
	"""Return the primary Contact address or every address in All Contacts mode."""
	primary_email = frappe.db.get_value("Contact", contact_name, "email_id")
	if selection_mode == "All Contacts":
		from frappe.contacts.doctype.contact.contact import get_contact_email_ids

		emails = get_contact_email_ids(contact_name)
	else:
		emails = [primary_email] if primary_email and str(primary_email).strip() else []
	if not emails:
		return [
			make_status_row(
				reference,
				None,
				contact_name,
				"no_email",
				reason="no_email",
				completion_target=get_completion_target(reference, contact=contact_name),
			)
		]

	user = frappe.db.get_value("Contact", contact_name, "user") or None
	results = []
	for email in emails:
		if commercial_exclusion := contact_commercial_exclusion(reference, contact_name, email):
			results.append(commercial_exclusion)
			continue
		results.append(
			build_email_candidate(
				email,
				group=group,
				reference_doctype="Contact",
				reference_name=contact_name,
				contact=contact_name,
				user=user,
				origin="contact",
				is_primary_email=bool(
					primary_email and str(email).strip().casefold() == str(primary_email).strip().casefold()
				),
			)
		)
	return results


# @dokos
def contact_commercial_exclusion(reference: dict, contact_name: str, email: str) -> dict | None:
	if frappe.db.get_value("Contact", contact_name, "unsubscribed"):
		return make_status_row(reference, email, contact_name, "excluded", reason="contact_unsubscribed")
	return None


# @dokos
def resolve_user_reference(
	user_name: str,
	*,
	group,
	reference: dict,
	selection_mode: str,
	contact_discovery: str,
	generic_email_field: str | None,
	allow_generic_fallback: bool,
) -> list[dict]:
	"""Return the User own address; contact discovery is skipped."""
	fieldname = generic_email_field or "email"
	email = frappe.db.get_value("User", user_name, fieldname)
	if not email or not str(email).strip():
		return [
			make_status_row(
				reference,
				None,
				None,
				"no_email",
				reason="no_email",
				completion_target=get_completion_target(reference, email_field=fieldname),
			)
		]
	return [
		build_email_candidate(
			email,
			group=group,
			reference_doctype="User",
			reference_name=user_name,
			contact=None,
			user=user_name,
			origin="direct",
		)
	]


# @dokos
def validate_generic_email_field(doctype: str, fieldname: str | None):
	"""Only an Email field the user may read can be used as a fallback address.

	The fieldname comes from the client and is read with ``frappe.db.get_value``; without
	this check any column (permlevel-restricted ones included) of a readable document was
	echoed back through the error rows of the resolver.
	"""
	if fieldname and not is_readable_email_field(doctype, fieldname):
		frappe.throw(
			_("{0} is not an email field of {1} you can read.").format(fieldname, _(doctype)),
			frappe.PermissionError,
		)


# @dokos
def is_readable_email_field(doctype: str, fieldname: str) -> bool:
	meta = frappe.get_meta(doctype)
	field = meta.get_field(fieldname)
	if not field or field.options != "Email":
		return False
	return not field.permlevel or field.permlevel in meta.get_permlevel_access("read")


# @dokos
def is_writable_email_field(doctype: str, fieldname: str) -> bool:
	meta = frappe.get_meta(doctype)
	field = meta.get_field(fieldname)
	if not field or field.options != "Email" or field.hidden or field.read_only:
		return False
	return not field.permlevel or field.permlevel in meta.get_permlevel_access("write")


# @dokos
def get_completion_target(
	reference: dict, *, contact: str | None = None, email_field: str | None = None
) -> dict[str, str] | None:
	if contact and frappe.has_permission("Contact", "write", doc=contact):
		return {"doctype": "Contact", "name": contact}

	doctype = reference.get("reference_doctype")
	name = reference.get("reference_name")
	if not doctype or not name or doctype == "Contact" or not email_field:
		return None
	if not frappe.has_permission(doctype, "write", doc=name):
		return None
	if not is_writable_email_field(doctype, email_field):
		return None
	return {"doctype": doctype, "name": name}


# @dokos
def resolve_generic_reference(
	doctype: str,
	name: str,
	*,
	group,
	reference: dict,
	selection_mode: str,
	contact_discovery: str,
	contact_fields,
	generic_email_field: str | None,
	allow_generic_fallback: bool,
) -> list[dict]:
	if selection_mode == "Direct Email":
		return resolve_direct_email(
			doctype, name, group=group, reference=reference, fieldname=generic_email_field
		)

	contacts = discover_contacts(doctype, name, discovery=contact_discovery, contact_fields=contact_fields)
	if not contacts:
		if generic_email_field and allow_generic_fallback:
			return resolve_direct_email(
				doctype,
				name,
				group=group,
				reference=reference,
				fieldname=generic_email_field,
				is_fallback=True,
			)
		row = make_status_row(reference, None, None, "no_contact", reason="no_contact")
		if generic_email_field:
			row["generic_available"] = bool(
				(frappe.db.get_value(doctype, name, generic_email_field) or "").strip()
			)
		return [row]

	if selection_mode == "All Contacts":
		selected = contacts
	else:
		selected = [pick_primary_contact(contacts)]

	results = []
	for contact_name in selected:
		email = frappe.db.get_value("Contact", contact_name, "email_id")
		if not email or not str(email).strip():
			results.append(
				make_status_row(
					reference,
					None,
					contact_name,
					"no_email",
					reason="no_email",
					completion_target=get_completion_target(
						reference, contact=contact_name, email_field=generic_email_field
					),
				)
			)
			continue
		if commercial_exclusion := contact_commercial_exclusion(reference, contact_name, email):
			results.append(commercial_exclusion)
			continue
		results.append(
			build_email_candidate(
				email,
				group=group,
				reference_doctype=doctype,
				reference_name=name,
				contact=contact_name,
				user=frappe.db.get_value("Contact", contact_name, "user") or None,
				origin="contact",
				is_primary_email=True,
			)
		)
	if generic_email_field and allow_generic_fallback and any(row["status"] == "no_email" for row in results):
		generic_email = frappe.db.get_value(doctype, name, generic_email_field)
		if generic_email and str(generic_email).strip():
			results.extend(
				resolve_direct_email(
					doctype,
					name,
					group=group,
					reference=reference,
					fieldname=generic_email_field,
					is_fallback=True,
				)
			)
	return results


# @dokos
def resolve_direct_email(
	doctype: str, name: str, *, group, reference: dict, fieldname: str | None, is_fallback: bool = False
) -> list[dict]:
	if not fieldname:
		return [make_status_row(reference, None, None, "error", reason="missing_generic_email_field")]
	raw = frappe.db.get_value(doctype, name, fieldname)
	if raw is None:
		return [make_status_row(reference, None, None, "error", reason="missing_generic_email_field")]
	if not str(raw).strip():
		return [
			make_status_row(
				reference,
				None,
				None,
				"no_email",
				reason="no_email",
				completion_target=get_completion_target(reference, email_field=fieldname),
			)
		]
	return [
		build_email_candidate(
			raw,
			group=group,
			reference_doctype=doctype,
			reference_name=name,
			contact=None,
			user=name if doctype == "User" else None,
			origin="generic_fallback" if is_fallback else "direct",
			is_fallback=is_fallback,
		)
	]


# @dokos
def discover_contacts(doctype: str, name: str, *, discovery: str, contact_fields) -> list[str]:
	if discovery == "None":
		return []
	for handler in get_discovery_handlers(doctype):
		contacts = frappe.get_attr(handler)(doctype, name) or []
		return [
			c
			for c in contacts
			if frappe.db.exists("Contact", c) and frappe.has_permission("Contact", "read", doc=c)
		]
	if discovery == "Dynamic Link":
		rows = frappe.get_list(
			"Contact",
			filters=[
				["Dynamic Link", "link_doctype", "=", doctype],
				["Dynamic Link", "link_name", "=", name],
				["Dynamic Link", "parenttype", "=", "Contact"],
			],
			fields=["name", "is_primary_contact", "creation"],
			order_by="is_primary_contact DESC, creation ASC",
		)
		return [row.name for row in rows if frappe.has_permission("Contact", "read", doc=row.name)]
	if discovery == "Configured Link Fields":
		contacts = []
		for fieldname in normalize_contact_fields(contact_fields):
			contact_name = frappe.db.get_value(doctype, name, fieldname)
			if contact_name and frappe.db.exists("Contact", contact_name):
				if frappe.has_permission("Contact", "read", doc=contact_name):
					contacts.append(contact_name)
		return contacts
	if discovery == "Contact":
		if doctype == "Contact":
			return [name]
		return []
	return []


# @dokos
def normalize_contact_fields(contact_fields) -> list[str]:
	if not contact_fields:
		return []
	fields = []
	for entry in contact_fields:
		if isinstance(entry, dict):
			if entry.get("fieldname"):
				fields.append(entry["fieldname"])
		elif isinstance(entry, str) and entry:
			fields.append(entry)
	return fields


# @dokos
def pick_primary_contact(contacts: list[str]) -> str:
	for contact_name in contacts:
		if frappe.db.get_value("Contact", contact_name, "is_primary_contact"):
			return contact_name
	return contacts[0]


# @dokos
def build_email_candidate(
	raw_email: str,
	*,
	group,
	reference_doctype: str | None,
	reference_name: str | None,
	contact: str | None,
	user: str | None,
	origin: str,
	is_fallback: bool = False,
	is_primary_email: bool = False,
) -> dict[str, Any]:
	from frappe.email.doctype.email_group.email_group_service import get_eligibility, get_member

	text = str(raw_email or "").strip()
	address = parse_addr(text)[1] if text else ""
	if not address:
		return make_status_row(
			{"reference_doctype": reference_doctype, "reference_name": reference_name},
			None,
			contact,
			"error",
			reason="missing_email",
		)
	reason = None
	try:
		normalized = validate_email_address(address, throw=True)
	except frappe.InvalidEmailAddressError:
		reason = "invalid_email"
	except Exception:
		reason = "validation_failed"
	if reason:
		frappe.clear_last_message()
		return make_status_row(
			{"reference_doctype": reference_doctype, "reference_name": reference_name},
			text,
			contact,
			"error",
			reason=reason,
		)

	canonical = normalized.casefold()
	eligibility = get_eligibility(group.name, normalized, require_active_membership=False)
	display = get_contact_display(contact)
	if not eligibility["eligible"]:
		return {
			"email": normalized,
			"canonical_email": canonical,
			"reference_doctype": reference_doctype,
			"reference_name": reference_name,
			"contact": contact,
			**display,
			"user": user or frappe.db.get_value("User", {"email": normalized}, "name"),
			"origin": origin,
			"is_fallback": is_fallback,
			"is_primary_email": is_primary_email,
			"status": "excluded",
			"reason": eligibility["reason"],
			"member": eligibility.get("member"),
		}

	member = get_member(group.name, canonical)
	if member and member.membership_status == "Active":
		return {
			"email": normalized,
			"canonical_email": canonical,
			"reference_doctype": reference_doctype,
			"reference_name": reference_name,
			"contact": contact,
			**display,
			"user": user or member.user or None,
			"origin": origin,
			"is_fallback": is_fallback,
			"is_primary_email": is_primary_email,
			"status": "duplicate",
			"reason": "already_member",
			"member": member.name,
		}

	return {
		"email": normalized,
		"canonical_email": canonical,
		"reference_doctype": reference_doctype,
		"reference_name": reference_name,
		"contact": contact,
		**display,
		"user": user or frappe.db.get_value("User", {"email": normalized}, "name"),
		"origin": origin,
		"is_fallback": is_fallback,
		"is_primary_email": is_primary_email,
		"status": "admissible",
		"reason": None,
		"member": member.name if member else None,
	}


# @dokos
def make_status_row(
	reference: dict,
	email,
	contact,
	status: str,
	*,
	reason=None,
	completion_target: dict[str, str] | None = None,
) -> dict[str, Any]:
	text = str(email).strip() if email else None
	return {
		"email": text,
		"canonical_email": text.casefold() if text else None,
		"reference_doctype": reference.get("reference_doctype"),
		"reference_name": reference.get("reference_name"),
		"contact": contact,
		"can_complete": bool(completion_target),
		"completion_target": completion_target,
		**get_contact_display(contact),
		"user": None,
		"origin": "contact" if contact else "direct",
		"is_fallback": False,
		"status": status,
		"reason": reason,
		"member": None,
	}


# @dokos
def get_contact_display(contact: str | None) -> dict[str, Any]:
	"""Display fields for a candidate row; empty when no Contact is linked."""
	if not contact:
		return {}
	try:
		values = frappe.db.get_value(
			"Contact", contact, ["full_name", "designation", "image", "is_primary_contact"], as_dict=True
		)
	except Exception:
		return {}
	if not values:
		return {}
	return {
		"full_name": values.get("full_name") or contact,
		"designation": values.get("designation"),
		"image": values.get("image"),
		"is_primary_contact": bool(values.get("is_primary_contact")),
	}


# @dokos
def get_discovery_handlers(doctype: str) -> list[str]:
	handlers = frappe.get_hooks("email_group_contact_discovery") or {}
	return list(handlers.get(doctype) or [])


# @dokos
def apply_candidate_refiners(
	results: list[dict[str, Any]], email_group: str, references: list[dict[str, str]]
) -> list[dict[str, Any]]:
	context = {"email_group": email_group, "references": references}
	for dotted_path in frappe.get_hooks("email_group_candidate_refiners") or []:
		refined = frappe.get_attr(dotted_path)(list(results), context)
		if refined is not None:
			results = refined
	return results


# @dokos
def deduplicate_candidates(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
	seen: set[str] = set()
	deduplicated = []
	for candidate in results:
		canonical = candidate.get("canonical_email")
		if canonical and canonical in seen and candidate["status"] == "admissible":
			deduplicated.append({**candidate, "status": "duplicate", "reason": "duplicate_in_batch"})
			continue
		if canonical:
			seen.add(canonical)
		deduplicated.append(candidate)
	return deduplicated


# @dokos
def make_resolver_result(results: list[dict[str, Any]]) -> dict[str, Any]:
	counts = Counter(result["status"] for result in results)
	return {
		"results": results,
		"counts": {status: counts.get(status, 0) for status in RESOLVER_STATUSES},
	}


# @dokos
@frappe.whitelist()
def get_add_from_sources(email_group: str) -> list[dict[str, Any]]:
	from frappe.email.doctype.email_group.email_group_service import get_writable_group

	get_writable_group(email_group)
	sources = frappe.get_hooks("email_group_add_from_sources") or []
	return [
		{
			"key": source.get("key"),
			"label": source["label"],
			"doctype": source["doctype"],
			"reference_doctype": source.get("reference_doctype"),
			"method": source["method"],
			"include_children": bool(source.get("include_children", False)),
		}
		for source in sources
		if isinstance(source, dict)
		and source.get("label")
		and source.get("doctype")
		and source.get("method")
		and frappe.db.exists("DocType", source["doctype"])
	]


# @dokos
@frappe.whitelist()
def get_matching_document_names(
	email_group: str,
	doctype: str,
	filters: list | dict | str | None = None,
	source_email_group: str | None = None,
) -> list[str]:
	from frappe.client import get_list
	from frappe.email.doctype.email_group.email_group_service import get_writable_group
	from frappe.types.filter import Filters

	get_writable_group(email_group)
	if source_email_group:
		if doctype != "Email Group Member" or source_email_group == email_group:
			frappe.throw(_("Invalid source mailing list."))
		frappe.has_permission("Email Group", "read", doc=source_email_group, throw=True)
		filters = {
			"email_group": source_email_group,
			"membership_status": "Active",
			"unsubscribed": 0,
		}
	elif not check_doctype_eligibility(doctype)["eligible"]:
		frappe.throw(_("This document type cannot provide mailing list recipients."))

	filters = frappe.parse_json(filters) if isinstance(filters, str) else filters
	filters = Filters(filters or [], doctype=doctype)
	names = []
	page_size = 500
	while True:
		page_filters = list(filters)
		if names:
			page_filters.append([doctype, "name", ">", names[-1]])
		rows = get_list(
			doctype,
			fields=["name"],
			filters=page_filters,
			order_by="name asc",
			limit_page_length=page_size,
		)
		names.extend(row.name for row in rows)
		if len(rows) < page_size:
			return names


# @dokos
@frappe.whitelist()
def preview_candidates(
	references: list[dict[str, Any]] | str,
	email_group: str,
	selection_mode: str = "Primary Contact",
	contact_discovery: str = "Dynamic Link",
	contact_fields: list[str | dict[str, Any]] | str | None = None,
	generic_email_field: str | None = None,
	explicit_generic_emails: list[str] | str | None = None,
	allow_generic_fallback: bool = False,
	source_email_group: str | None = None,
	sample_limit: int | str | None = None,
) -> dict[str, Any]:
	"""Preview candidates without writes.

	With `sample_limit`, only the first documents are resolved, so a large selection
	does not time out the request. The result then carries a `preview` entry with the
	number of documents in the selection and in the sample.
	"""
	from frappe.email.doctype.email_group.email_group_service import get_writable_group

	get_writable_group(email_group)
	normalized_references = (
		frappe.parse_json(references) if isinstance(references, str) else (references or [])
	)
	validate_source_email_group(email_group, normalized_references, source_email_group)
	total_documents = len(normalize_references(normalized_references))
	sample_limit = min(cint(sample_limit), PREVIEW_MAX_SAMPLE) if sample_limit else 0
	truncated = bool(sample_limit) and total_documents > sample_limit
	if truncated:
		normalized_references = normalize_references(normalized_references)[:sample_limit]
	result = resolve_candidates(
		normalized_references,
		email_group=email_group,
		selection_mode=selection_mode,
		contact_discovery=contact_discovery,
		contact_fields=frappe.parse_json(contact_fields)
		if isinstance(contact_fields, str)
		else contact_fields,
		generic_email_field=generic_email_field,
		explicit_generic_emails=frappe.parse_json(explicit_generic_emails)
		if isinstance(explicit_generic_emails, str)
		else explicit_generic_emails,
		allow_generic_fallback=bool(allow_generic_fallback),
	)
	if sample_limit:
		result["preview"] = {
			"truncated": truncated,
			"total_documents": total_documents,
			"sampled_documents": min(total_documents, sample_limit),
		}
	return result


# @dokos
@frappe.whitelist()
def start_candidate_preview(
	references, email_group: str, selection_mode: str = "Primary Contact",
	generic_email_field: str | None = None, allow_generic_fallback: bool = False,
	source_email_group: str | None = None,
):
	from frappe.email.doctype.email_group.email_group_service import get_writable_group

	get_writable_group(email_group)
	references = frappe.parse_json(references) if isinstance(references, str) else references
	arguments = {
		"references": references, "email_group": email_group, "selection_mode": selection_mode,
		"generic_email_field": generic_email_field, "allow_generic_fallback": allow_generic_fallback,
		"source_email_group": source_email_group,
	}
	if len(normalize_references(references)) < BULK_PREVIEW_BACKGROUND_THRESHOLD:
		return preview_candidates(**arguments)
	job_id = f"email_group_preview_{frappe.generate_hash(length=32)}"
	frappe.enqueue(BULK_PREVIEW_JOB_METHOD, queue="long", job_id=job_id, arguments=arguments)
	return {"queued": True, "job_id": job_id}


# @dokos
def run_background_candidate_preview(arguments):
	from redis.exceptions import RedisError
	from rq import get_current_job

	from frappe.email.doctype.email_group.email_group_service import get_writable_group

	get_writable_group(arguments["email_group"])
	validate_source_email_group(arguments["email_group"], arguments["references"], arguments.get("source_email_group"))
	job = get_current_job()

	def report_progress(processed, total):
		if job:
			try:
				job.meta["preview_progress"] = {"processed": processed, "total": total}
				job.save_meta()
			except RedisError:
				frappe.log_error(title=_("Could not update preview progress"))

	return resolve_candidates(
		arguments["references"],
		email_group=arguments["email_group"],
		selection_mode=arguments.get("selection_mode") or "Primary Contact",
		generic_email_field=arguments.get("generic_email_field"),
		allow_generic_fallback=frappe.utils.cint(arguments.get("allow_generic_fallback")),
		progress_callback=report_progress,
	)


# @dokos
@frappe.whitelist()
def get_candidate_preview_job(email_group: str, job_id: str):
	from frappe.email.doctype.email_group.email_group_service import get_writable_group
	from frappe.utils.background_jobs import get_job

	get_writable_group(email_group)
	if not job_id.startswith("email_group_preview_"):
		frappe.throw(_("Invalid background task."), frappe.PermissionError)
	job = get_job(job_id)
	if not job:
		return {"status": "unavailable"}
	job_kwargs = job.kwargs
	if (
		job_kwargs.get("method") != BULK_PREVIEW_JOB_METHOD
		or job_kwargs.get("user") != frappe.session.user
		or job_kwargs.get("kwargs", {}).get("arguments", {}).get("email_group") != email_group
	):
		frappe.throw(_("Not permitted to view this background task."), frappe.PermissionError)
	status = job.get_status()
	if status == "started" and not candidate_selection_job_has_live_execution(job):
		return {"status": "uncertain"}
	if status == "finished":
		return {"status": "finished", "result": job.return_value()}
	if status in ("failed", "stopped", "canceled"):
		return {"status": "failed"}
	return {
		"status": str(status.value if hasattr(status, "value") else status),
		"progress": job.meta.get("preview_progress") if status == "started" else None,
	}


# @dokos
@frappe.whitelist()
def start_candidate_preview(
	references: list[dict[str, Any]] | str,
	email_group: str,
	selection_mode: str = "Primary Contact",
	generic_email_field: str | None = None,
	allow_generic_fallback: bool = False,
	source_email_group: str | None = None,
):
	from frappe.email.doctype.email_group.email_group_service import get_writable_group

	get_writable_group(email_group)
	references = frappe.parse_json(references) if isinstance(references, str) else references
	arguments = {
		"references": references, "email_group": email_group, "selection_mode": selection_mode,
		"generic_email_field": generic_email_field, "allow_generic_fallback": allow_generic_fallback,
		"source_email_group": source_email_group,
	}
	if len(normalize_references(references)) < BULK_PREVIEW_BACKGROUND_THRESHOLD:
		return preview_candidates(**arguments)
	job_id = f"email_group_preview_{frappe.generate_hash(length=32)}"
	frappe.enqueue(BULK_PREVIEW_JOB_METHOD, queue="long", job_id=job_id, arguments=arguments)
	return {"queued": True, "job_id": job_id}


# @dokos
def run_background_candidate_preview(arguments):
	from redis.exceptions import RedisError
	from rq import get_current_job

	from frappe.email.doctype.email_group.email_group_service import get_writable_group

	get_writable_group(arguments["email_group"])
	validate_source_email_group(arguments["email_group"], arguments["references"], arguments.get("source_email_group"))
	job = get_current_job()

	def report_progress(processed, total):
		if job:
			try:
				job.meta["preview_progress"] = {"processed": processed, "total": total}
				job.save_meta()
			except RedisError:
				frappe.log_error(title=_("Could not update preview progress"))

	return resolve_candidates(
		arguments["references"],
		email_group=arguments["email_group"],
		selection_mode=arguments.get("selection_mode") or "Primary Contact",
		generic_email_field=arguments.get("generic_email_field"),
		allow_generic_fallback=frappe.utils.cint(arguments.get("allow_generic_fallback")),
		progress_callback=report_progress,
	)


# @dokos
@frappe.whitelist()
def get_candidate_preview_job(email_group: str, job_id: str):
	from frappe.email.doctype.email_group.email_group_service import get_writable_group
	from frappe.utils.background_jobs import get_job

	get_writable_group(email_group)
	if not job_id.startswith("email_group_preview_"):
		frappe.throw(_("Invalid background task."), frappe.PermissionError)
	job = get_job(job_id)
	if not job:
		return {"status": "unavailable"}
	job_kwargs = job.kwargs
	if (
		job_kwargs.get("method") != BULK_PREVIEW_JOB_METHOD
		or job_kwargs.get("user") != frappe.session.user
		or job_kwargs.get("kwargs", {}).get("arguments", {}).get("email_group") != email_group
	):
		frappe.throw(_("Not permitted to view this background task."), frappe.PermissionError)
	status = job.get_status()
	if status == "started" and not candidate_selection_job_has_live_execution(job):
		return {"status": "uncertain"}
	if status == "finished":
		return {"status": "finished", "result": job.return_value()}
	if status in ("failed", "stopped", "canceled"):
		return {"status": "failed"}
	return {
		"status": str(status.value if hasattr(status, "value") else status),
		"progress": job.meta.get("preview_progress") if status == "started" else None,
	}


# @dokos
@frappe.whitelist()
def add_candidate_selection(
	references: list[dict[str, Any]] | str,
	email_group: str,
	selection: list[str] | str,
	selection_mode: str = "Primary Contact",
	contact_discovery: str = "Dynamic Link",
	contact_fields: list[str | dict[str, Any]] | str | None = None,
	generic_email_field: str | None = None,
	explicit_generic_emails: list[str] | str | None = None,
	allow_generic_fallback: bool = False,
	legal_basis: str | None = None,
	source_email_group: str | None = None,
	filter_context: dict[str, Any] | str | None = None,
	select_all: bool = False,
) -> dict[str, Any]:
	# @dokos
	from frappe.email.doctype.email_group.email_group_service import get_writable_group

	get_writable_group(email_group)
	arguments = {
		"references": frappe.parse_json(references) if isinstance(references, str) else references,
		"email_group": email_group,
		"selection": frappe.parse_json(selection) if isinstance(selection, str) else selection,
		"selection_mode": selection_mode,
		"contact_discovery": contact_discovery,
		"contact_fields": contact_fields,
		"generic_email_field": generic_email_field,
		"explicit_generic_emails": explicit_generic_emails,
		"allow_generic_fallback": allow_generic_fallback,
		"legal_basis": legal_basis,
		"source_email_group": source_email_group,
		"filter_context": filter_context,
		"select_all": bool(cint(select_all)),
	}
	requested, invalid = normalize_selection(arguments["selection"])
	if (
		arguments["select_all"]
		or max(len(normalize_references(arguments["references"])), len(set(requested)) + len(set(invalid)))
		>= BULK_ADD_BACKGROUND_THRESHOLD
	):
		job_id = f"email_group_add_{frappe.generate_hash(length=32)}"
		frappe.enqueue(BULK_ADD_JOB_METHOD, queue="long", job_id=job_id, arguments=arguments)
		return {"queued": True, "job_id": job_id}
	return run_background_candidate_selection(arguments)


# @dokos
def run_background_candidate_selection(arguments: dict[str, Any]) -> dict[str, Any]:
	from redis.exceptions import RedisError
	from rq import get_current_job

	job = get_current_job()

	def report_progress(phase, processed=0, total=0):
		if job:
			try:
				job.meta["email_group_add_progress"] = {
					"phase": phase,
					"processed": processed,
					"total": total,
				}
				job.save_meta()
			except RedisError:
				pass

	report_progress("resolving")
	return _add_candidate_selection(**arguments, progress_callback=report_progress if job else None)


# @dokos
@frappe.whitelist()
def get_candidate_selection_job(email_group: str, job_id: str) -> dict[str, Any]:
	from frappe.email.doctype.email_group.email_group_service import get_writable_group
	from frappe.utils.background_jobs import get_job

	get_writable_group(email_group)
	if not job_id.startswith("email_group_add_"):
		frappe.throw(_("Invalid background task."), frappe.PermissionError)
	job = get_job(job_id)
	if not job:
		return {"status": "unavailable"}
	job_kwargs = job.kwargs
	if (
		job_kwargs.get("method") != BULK_ADD_JOB_METHOD
		or job_kwargs.get("user") != frappe.session.user
		or job_kwargs.get("kwargs", {}).get("arguments", {}).get("email_group") != email_group
	):
		frappe.throw(_("Not permitted to view this background task."), frappe.PermissionError)
	status = job.get_status()
	if status == "started" and not candidate_selection_job_has_live_execution(job):
		status = job.get_status()
		if status == "started":
			return {"status": "uncertain"}
	if status == "finished":
		return {"status": "finished", "result": job.return_value()}
	if status in ("failed", "stopped", "canceled"):
		return {"status": "failed"}
	response = {"status": str(status.value if hasattr(status, "value") else status)}
	if status == "started":
		response["progress"] = job.meta.get("email_group_add_progress")
	return response


# @dokos
def candidate_selection_job_has_live_execution(job) -> bool:
	connection = job.connection
	execution_registry = job.execution_registry
	started_registry = job.started_job_registry
	now = datetime.now(UTC).timestamp()
	execution_ids = connection.zrange(execution_registry.key, 0, -1)
	for execution_id in execution_ids:
		if isinstance(execution_id, bytes):
			execution_id = execution_id.decode()
		expires_at = connection.zscore(started_registry.key, f"{job.id}:{execution_id}")
		if expires_at is not None and expires_at > now:
			return True
	if not execution_ids and job.started_at:
		started_at = job.started_at
		if started_at.tzinfo is None:
			started_at = started_at.replace(tzinfo=UTC)
		return now - started_at.timestamp() < 30
	return False


# @dokos
def _add_candidate_selection(
	references,
	email_group,
	selection,
	selection_mode="Primary Contact",
	contact_discovery="Dynamic Link",
	contact_fields=None,
	generic_email_field=None,
	explicit_generic_emails=None,
	allow_generic_fallback=False,
	legal_basis=None,
	source_email_group=None,
	filter_context=None,
	progress_callback=None,
	select_all=False,
) -> dict[str, Any]:
	from frappe.email.doctype.email_group.email_group_service import (
		PUBLIC_STATUSES,
		add_members,
		get_writable_group,
	)

	get_writable_group(email_group)
	# @dokos
	filter_snapshot = None
	if filter_context is not None and filter_context != "":
		context = frappe.parse_json(filter_context) if isinstance(filter_context, str) else filter_context
		normalized = normalize_references(
			frappe.parse_json(references) if isinstance(references, str) else references
		)
		if not isinstance(context, dict) or not isinstance(context.get("doctype"), str):
			frappe.throw(_("Invalid filter context."))
		doctype = context["doctype"]
		if any(reference["reference_doctype"] != doctype for reference in normalized):
			frappe.throw(_("The selected documents do not match the filter."))
		current_names = get_matching_document_names(email_group, doctype, context.get("filters"))
		if set(current_names) != {reference["reference_name"] for reference in normalized}:
			return {"filter_changed": True}
		# @dokos
		filter_snapshot = frappe.as_json(context.get("filters") or [])
	resolved = preview_candidates(
		references,
		email_group,
		selection_mode=selection_mode,
		contact_discovery=contact_discovery,
		contact_fields=contact_fields,
		generic_email_field=generic_email_field,
		explicit_generic_emails=explicit_generic_emails,
		allow_generic_fallback=allow_generic_fallback,
		source_email_group=source_email_group,
	)
	admissible = {
		candidate["canonical_email"]
		for candidate in resolved["results"]
		if candidate["status"] == "admissible"
	}
	candidates_by_email = {}
	for candidate in resolved["results"]:
		if candidate["status"] in ("admissible", "duplicate") and candidate.get("reason") in (
			None,
			"duplicate_in_batch",
		):
			candidates_by_email.setdefault(candidate.get("canonical_email"), []).append(candidate)
	# @dokos: `select_all` adds every admissible address, for previews that only showed a sample.
	requested, invalid = normalize_selection(sorted(admissible) if select_all else selection)
	seen: set[str] = set()
	candidates_to_add = []
	skipped = []
	for canonical in requested:
		if canonical in seen:
			continue
		seen.add(canonical)
		if canonical in admissible:
			candidates = candidates_by_email[canonical]
			candidates_to_add.append(
				{
					"email": candidates[0]["email"],
					"origins": [
						{
							"origin_type": "Generic" if candidate.get("is_fallback") else "Manual",
							"reference_doctype": candidate.get("reference_doctype"),
							"reference_name": candidate.get("reference_name"),
							"filter_snapshot": filter_snapshot,
							"contact": candidate.get("contact"),
							"user": candidate.get("user"),
						}
						for candidate in candidates
					],
				}
			)
		else:
			skipped.append(skip_selection_entry(resolved["results"], canonical))
	for email in invalid:
		skipped.append(
			{
				"status": "error",
				"email": email,
				"member": None,
				"reason": "invalid_email",
				"reactivated": False,
			}
		)

	# @dokos
	if progress_callback:
		progress_callback("adding", 0, len(candidates_to_add))
	added = (
		add_members(
			email_group,
			candidates_to_add,
			legal_basis=legal_basis,
			progress_callback=(lambda done, total: progress_callback("adding", done, total))
			if progress_callback
			else None,
		)
		if candidates_to_add
		else None
	)
	results = (added["results"] if added else []) + skipped
	counts = Counter(result["status"] for result in results)
	return {
		"results": results,
		"counts": {status: counts.get(status, 0) for status in PUBLIC_STATUSES},
		"summary": {
			**resolved["summary"],
			"selected": len(set(requested)) + len(set(invalid)),
			"added": counts.get("added", 0),
			"not_added": len(results) - counts.get("added", 0),
		},
	}


# @dokos
def validate_source_email_group(email_group, references, source_email_group):
	if not source_email_group:
		return
	if source_email_group == email_group:
		frappe.throw(_("A mailing list cannot be its own source."))
	frappe.has_permission("Email Group", "read", doc=source_email_group, throw=True)
	for reference in normalize_references(references):
		if reference["reference_doctype"] != "Email Group Member":
			frappe.throw(_("A mailing list source requires mailing list members."))
		member = frappe.db.get_value(
			"Email Group Member",
			reference["reference_name"],
			["email_group", "membership_status", "unsubscribed"],
			as_dict=True,
		)
		if (
			not member
			or member.email_group != source_email_group
			or member.membership_status != "Active"
			or member.unsubscribed
		):
			frappe.throw(_("The selected source member is not active."))


# @dokos
def get_resolution_summary(references, results):
	return {
		"documents": len(
			{(row["reference_doctype"], row["reference_name"]) for row in normalize_references(references)}
		),
		"candidates": len({row["canonical_email"] for row in results if row.get("canonical_email")}),
		"no_permission": len(
			{
				(row["reference_doctype"], row["reference_name"])
				for row in results
				if row["status"] == "no_permission"
			}
		),
		"no_contact": sum(row["status"] == "no_contact" for row in results),
		"no_email": sum(row["status"] == "no_email" for row in results),
		"excluded": len(
			{
				row["canonical_email"]
				for row in results
				if row["status"] == "excluded" and row.get("canonical_email")
			}
		),
	}


# @dokos
def normalize_selection(selection: list[str] | str) -> tuple[list[str], list[str]]:
	entries = frappe.parse_json(selection) if isinstance(selection, str) else (selection or [])
	requested = []
	invalid = []
	for entry in entries:
		text = str(entry or "").strip()
		clean = validate_email_address(text, throw=False) if text else None
		if clean:
			requested.append(clean.casefold())
		elif text:
			invalid.append(text)
	return requested, invalid


# @dokos
def skip_selection_entry(results: list[dict[str, Any]], canonical: str) -> dict[str, Any]:
	match = next(
		(candidate for candidate in results if candidate.get("canonical_email") == canonical),
		None,
	)
	if match is None:
		return {
			"status": "error",
			"email": canonical,
			"member": None,
			"reason": "not_resolved",
			"reactivated": False,
		}
	if match["status"] in ("excluded", "no_permission"):
		status = "excluded"
	elif match["status"] in ("duplicate",):
		status = "duplicate"
	else:
		status = "error"
	return {
		"status": status,
		"email": match.get("email") or canonical,
		"member": match.get("member"),
		"reason": match.get("reason"),
		"reactivated": False,
	}


# @dokos
@frappe.whitelist()
def get_eligible_doctypes() -> list[dict[str, str]]:
	from frappe.email.doctype.email_group_settings.email_group_settings import is_enabled

	if not is_enabled():
		return []

	candidates = {"Contact", "User"}
	for field_doctype, parent_field in (("DocField", "parent"), ("Custom Field", "dt")):
		for filters in (
			{"options": "Email"},
			{"fieldtype": "Link", "options": "Contact"},
		):
			candidates.update(frappe.get_all(field_doctype, filters=filters, pluck=parent_field))
	candidates.update(frappe.get_all("Email Group Source", filters={"enabled": 1}, pluck="source_doctype"))
	candidates.update(
		frappe.get_all(
			"Property Setter", filters={"property": ["in", ["fieldtype", "options"]]}, pluck="doc_type"
		)
	)
	candidates.intersection_update(
		frappe.get_all("DocType", filters={"istable": 0, "issingle": 0}, pluck="name")
	)
	eligible = [
		name
		for name in candidates
		if name and frappe.has_permission(name, "read") and check_doctype_eligibility(name)["eligible"]
	]
	labels = {name: _(name) for name in eligible}
	counts = Counter(labels.values())
	return [
		{
			"doctype": name,
			"label": f"{labels[name]} ({name})" if counts[labels[name]] > 1 else labels[name],
		}
		for name in sorted(eligible, key=lambda item: (labels[item].casefold(), item))
	]


# @dokos
@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def search_eligible_doctypes(
	doctype: str,
	txt: str,
	searchfield: str,
	start: int,
	page_len: int,
	filters: dict | str | list | None = None,
	as_dict: bool = False,
	reference_doctype: str | None = None,
	ignore_user_permissions: bool = False,
	link_fieldname: str | None = None,
):
	if doctype != "DocType":
		return []
	search = (txt or "").casefold()
	rows = [
		(row["doctype"], row["label"])
		for row in get_eligible_doctypes()
		if search in row["doctype"].casefold() or search in row["label"].casefold()
	]
	if txt:
		rows = rows[start : start + page_len]
	if as_dict:
		return [frappe._dict(name=name, description=label) for name, label in rows]
	return rows


# @dokos
@frappe.whitelist()
def check_doctype_eligibility(
	doctype: str, docname: str | None = None, docnames: list[str] | str | None = None
) -> dict[str, Any]:
	from frappe.email.doctype.email_group_settings.email_group_settings import is_doctype_enabled, is_enabled

	if docnames is not None:
		eligibility = check_doctype_eligibility(doctype)
		if not eligibility["eligible"] and eligibility["reason"] != "no_email_source":
			return eligibility
		names = frappe.parse_json(docnames) if isinstance(docnames, str) else docnames
		if not isinstance(names, list) or any(not isinstance(name, str) or not name for name in names):
			frappe.throw(_("Select valid documents to add to a mailing list."))
		summary = get_selection_summary(doctype, list(dict.fromkeys(names)))
		eligible = eligibility["eligible"] or summary["contacts"] > 0 or summary["with_email"] > 0
		return {
			"eligible": eligible,
			"reason": None if eligible else eligibility["reason"],
			"summary": summary,
		}

	if not is_enabled():
		return {"eligible": False, "reason": "disabled"}
	if not is_doctype_enabled(doctype):
		return {"eligible": False, "reason": "disabled_for_doctype"}
	if doctype in ("Contact", "User"):
		return {"eligible": True, "reason": None}
	if not frappe.db.exists("DocType", doctype):
		return {"eligible": False, "reason": "unknown_doctype"}
	if not frappe.has_permission(doctype, "read"):
		return {"eligible": False, "reason": "no_permission"}
	meta = frappe.get_meta(doctype)
	if meta.istable or meta.issingle:
		return {"eligible": False, "reason": "unsuitable_doctype"}
	if any(field.options == "Email" for field in meta.fields):
		return {"eligible": True, "reason": None}
	if any(field.fieldtype == "Link" and field.options == "Contact" for field in meta.fields):
		return {"eligible": True, "reason": None}
	if frappe.db.exists("Email Group Source", {"source_doctype": doctype, "enabled": 1}):
		return {"eligible": True, "reason": None}
	if docname and has_linked_contacts(doctype, docname):
		return {"eligible": True, "reason": None}
	return {"eligible": False, "reason": "no_email_source"}


# @dokos
def get_selection_summary(doctype, names):
	summary = dict.fromkeys(
		(
			"documents",
			"candidates",
			"contacts",
			"no_contact",
			"with_email",
			"no_email",
			"no_permission",
			"missing",
		),
		0,
	)
	summary["documents"] = len(names)
	candidate_emails = set()
	generic_field = _first_email_field(doctype) if doctype not in ("Contact", "User") else None
	for name in names:
		if not frappe.has_permission(doctype, "read", doc=name):
			summary["no_permission"] += 1
			continue
		if not frappe.db.exists(doctype, name):
			summary["missing"] += 1
			continue
		if doctype in ("Contact", "User"):
			fieldname = "email_id" if doctype == "Contact" else "email"
			email = frappe.db.get_value(doctype, name, fieldname)
			summary["with_email" if email and email.strip() else "no_email"] += 1
			if email:
				add_selection_candidate(candidate_emails, email)
			continue
		contacts = (
			discover_contacts(doctype, name, discovery="Dynamic Link", contact_fields=None)
			if frappe.has_permission("Contact", "read")
			else []
		)
		if contacts:
			summary["contacts"] += 1
			contact = pick_primary_contact(contacts)
			email = frappe.db.get_value("Contact", contact, "email_id")
			if email:
				add_selection_candidate(candidate_emails, email)
			else:
				summary["no_email"] += 1
		else:
			summary["no_contact"] += 1
			if generic_field:
				email = frappe.db.get_value(doctype, name, generic_field)
				if email and str(email).strip():
					summary["with_email"] += 1
					add_selection_candidate(candidate_emails, email)
	summary["candidates"] = len(candidate_emails)
	return summary


# @dokos
def add_selection_candidate(candidates, email):
	try:
		candidates.add(validate_email_address(str(email).strip(), throw=True).casefold())
	except frappe.InvalidEmailAddressError:
		frappe.clear_last_message()


# @dokos
def _first_email_field(doctype: str) -> str | None:
	try:
		meta = frappe.get_meta(doctype)
	except Exception:
		return None
	for field in meta.fields or []:
		if field.options == "Email":
			return field.fieldname
	return None


# @dokos
def has_linked_contacts(doctype: str, docname: str) -> bool:
	if not frappe.db.exists(doctype, docname):
		return False
	if not frappe.has_permission(doctype, "read", doc=docname):
		return False
	return bool(
		frappe.get_list(
			"Contact",
			filters=[
				["Dynamic Link", "link_doctype", "=", doctype],
				["Dynamic Link", "link_name", "=", docname],
				["Dynamic Link", "parenttype", "=", "Contact"],
			],
			limit=1,
		)
	)


# @dokos
@frappe.whitelist()
def get_document_memberships(
	doctype: str, name: str, generic_email_field: str | None = None
) -> dict[str, Any]:
	from frappe.contacts.doctype.contact.contact import get_contact_email_ids
	from frappe.email.doctype.email_group_settings.email_group_settings import is_enabled

	if not is_enabled():
		return {"emails": [], "lists": []}
	if not (doctype == "Contact" and frappe.db.get_value("Contact", name, "user") == frappe.session.user):
		frappe.has_permission(doctype, "read", doc=name, throw=True)
	if not is_reference_doctype_enabled(doctype):
		return {"emails": [], "lists": []}
	if doctype == "Contact" and frappe.db.get_value("Contact", name, "user") == frappe.session.user:
		from frappe.email.doctype.email_group_member.email_group_member import get_my_email_group_memberships

		memberships = get_my_email_group_memberships()
		result = _format_member_memberships(memberships)
		user_email = frappe.db.get_value("User", frappe.session.user, "email")
		result["account_email"] = user_email.strip().casefold() if user_email else None
		return result
	probe = _membership_probe_group()
	if not probe:
		return {"emails": [], "lists": []}
	if doctype == "Contact":
		emails = sorted({email.casefold() for email in get_contact_email_ids(name)})
	else:
		# @dokos: the sidebar runs on every form load, so drop an unusable field instead of failing
		if generic_email_field and not is_readable_email_field(doctype, generic_email_field):
			generic_email_field = None
		resolved = resolve_candidates(
			[{"reference_doctype": doctype, "reference_name": name}],
			email_group=probe,
			selection_mode="All Contacts",
			generic_email_field=generic_email_field,
			allow_generic_fallback=bool(generic_email_field),
		)
		emails = sorted(
			{
				candidate["canonical_email"]
				for candidate in resolved["results"]
				# @dokos: an error row carries the raw (non-email) value, it is not a membership
				if candidate.get("canonical_email") and candidate["status"] != "error"
			}
		)
	lists: dict[str, dict[str, Any]] = {}
	for canonical in emails:
		for member in frappe.get_list(
			"Email Group Member",
			filters={"canonical_email": canonical},
			fields=["name", "email", "email_group", "membership_status", "unsubscribed"],
			limit=0,
		):
			if not frappe.has_permission("Email Group", "read", doc=member.email_group):
				continue
			entry = lists.setdefault(
				member.email_group,
				{
					"email_group": member.email_group,
					"type": frappe.db.get_value("Email Group", member.email_group, "email_group_type"),
					"active_count": 0,
					"entries": [],
					"can_read": True,
					"can_write": frappe.has_permission("Email Group", "write", doc=member.email_group),
				},
			)
			if member.membership_status == "Active" and not member.unsubscribed:
				entry["active_count"] += 1
			entry["entries"].append(
				{
					"email": member.email,
					"status": member.membership_status,
					"unsubscribed": bool(member.unsubscribed),
					"member": member.name,
				}
			)
	return {"emails": emails, "lists": sorted(lists.values(), key=lambda row: row["email_group"])}


# @dokos
def _format_member_memberships(memberships: list[dict[str, Any]]) -> dict[str, Any]:
	lists: dict[str, dict[str, Any]] = {}
	emails = set()
	for membership in memberships:
		emails.add(membership["email"].strip().casefold())
		entry = lists.setdefault(
			membership["email_group"],
			{
				"email_group": membership["email_group"],
				"type": membership["type"],
				"active_count": 0,
				"entries": [],
				"can_read": False,
				"can_write": False,
				"self_service": True,
			},
		)
		if membership["membership_status"] == "Active" and not membership["unsubscribed"]:
			entry["active_count"] += 1
		entry["entries"].append(
			{
				"email": membership["email"],
				"status": membership["membership_status"],
				"unsubscribed": membership["unsubscribed"],
				"member": membership["name"],
			}
		)
	return {"emails": sorted(emails), "lists": sorted(lists.values(), key=lambda row: row["email_group"])}


# @dokos
def _membership_probe_group() -> str | None:
	for name in frappe.get_all("Email Group", pluck="name"):
		if frappe.has_permission("Email Group", "read", doc=name):
			return name
	return None
