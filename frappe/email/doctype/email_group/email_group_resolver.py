# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

# Resolves documents to email candidates without writes; Contact uses its primary email only.
from collections import Counter
from typing import Any

import frappe
from frappe import _
from frappe.utils import parse_addr, validate_email_address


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
) -> dict[str, Any]:
	"""Resolve documents to email candidates without writes.

	References are Contact, User, or business documents. Returns unique
	candidates with contact/user linkage, origin, and eligibility.
	"""
	group = frappe.get_doc("Email Group", email_group)
	results: list[dict[str, Any]] = []
	seen_canonicals: set[str] = set()

	for reference in normalize_references(references):
		for candidate in resolve_reference(
			reference,
			group=group,
			selection_mode=selection_mode,
			contact_discovery=contact_discovery,
			contact_fields=contact_fields,
			generic_email_field=generic_email_field,
			allow_generic_fallback=allow_generic_fallback,
		):
			if candidate.get("canonical_email") and candidate["canonical_email"] in seen_canonicals:
				results.append(
					{
						**candidate,
						"status": "duplicate",
						"reason": "duplicate_in_batch",
						"member": candidate.get("member"),
					}
				)
				continue
			if candidate.get("canonical_email"):
				seen_canonicals.add(candidate["canonical_email"])
			results.append(candidate)

	for email in explicit_generic_emails or []:
		candidate = build_email_candidate(
			email,
			group=group,
			reference_doctype=None,
			reference_name=None,
			contact=None,
			user=None,
			origin="generic_explicit",
			is_fallback=False,
		)
		if candidate.get("canonical_email") and candidate["canonical_email"] in seen_canonicals:
			results.append({**candidate, "status": "duplicate", "reason": "duplicate_in_batch"})
			continue
		if candidate.get("canonical_email"):
			seen_canonicals.add(candidate["canonical_email"])
		results.append(candidate)

	return make_resolver_result(results)


# @dokos
def normalize_references(references: list[dict[str, Any] | Any]) -> list[dict[str, str]]:
	normalized = []
	for reference in references or []:
		if hasattr(reference, "doctype") and hasattr(reference, "name"):
			normalized.append(
				{"reference_doctype": reference.doctype, "reference_name": reference.name}
			)
		elif isinstance(reference, dict) and reference.get("reference_doctype"):
			normalized.append(
				{
					"reference_doctype": reference["reference_doctype"],
					"reference_name": reference.get("reference_name")
					or reference.get("name"),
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
		return [make_status_row(reference, None, None, "error", reason=_("A referenced document name is required."))]
	if not frappe.has_permission(doctype, "read", doc=name):
		return [make_status_row(reference, None, None, "no_permission", reason="no_permission")]
	if not frappe.db.exists(doctype, name):
		return [make_status_row(reference, None, None, "error", reason=_("Referenced document not found."))]

	if doctype == "Contact":
		return resolve_contact_reference(name, group=group, reference=reference)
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
def resolve_contact_reference(contact_name: str, *, group, reference: dict) -> list[dict]:
	"""Return the Contact primary email; no generic fallback is applied."""
	email = frappe.db.get_value("Contact", contact_name, "email_id")
	if not email or not str(email).strip():
		return [make_status_row(reference, None, contact_name, "no_email", reason="no_email")]
	return [
		build_email_candidate(
			email,
			group=group,
			reference_doctype="Contact",
			reference_name=contact_name,
			contact=contact_name,
			user=frappe.db.get_value("Contact", contact_name, "user") or None,
			origin="contact",
		)
	]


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
		return [make_status_row(reference, None, None, "no_email", reason="no_email")]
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
		return resolve_direct_email(doctype, name, group=group, reference=reference, fieldname=generic_email_field)

	contacts = discover_contacts(doctype, name, discovery=contact_discovery, contact_fields=contact_fields)
	if not contacts:
		if generic_email_field and allow_generic_fallback:
			return resolve_direct_email(
				doctype, name, group=group, reference=reference, fieldname=generic_email_field, is_fallback=True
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
			results.append(make_status_row(reference, None, contact_name, "no_email", reason="no_email"))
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
		return [make_status_row(reference, None, None, "no_email", reason="no_email")]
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
def discover_contacts(
	doctype: str, name: str, *, discovery: str, contact_fields
) -> list[str]:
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
			reason=_("An email address is required."),
		)
	try:
		normalized = validate_email_address(address, throw=True)
	except Exception as error:
		frappe.clear_last_message()
		return make_status_row(
			{"reference_doctype": reference_doctype, "reference_name": reference_name},
			text,
			contact,
			"error",
			reason=str(error),
		)

	canonical = normalized.casefold()
	eligibility = get_eligibility(group.name, normalized, require_active_membership=False)
	if not eligibility["eligible"]:
		return {
			"email": normalized,
			"canonical_email": canonical,
			"reference_doctype": reference_doctype,
			"reference_name": reference_name,
			"contact": contact,
			"user": user or frappe.db.get_value("User", {"email": normalized}, "name"),
			"origin": origin,
			"is_fallback": is_fallback,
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
			"user": user or member.user or None,
			"origin": origin,
			"is_fallback": is_fallback,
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
		"user": user or frappe.db.get_value("User", {"email": normalized}, "name"),
		"origin": origin,
		"is_fallback": is_fallback,
		"status": "admissible",
		"reason": None,
		"member": member.name if member else None,
	}


# @dokos
def make_status_row(reference: dict, email, contact, status: str, *, reason=None) -> dict[str, Any]:
	text = str(email).strip() if email else None
	return {
		"email": text,
		"canonical_email": text.casefold() if text else None,
		"reference_doctype": reference.get("reference_doctype"),
		"reference_name": reference.get("reference_name"),
		"contact": contact,
		"user": None,
		"origin": "contact" if contact else "direct",
		"is_fallback": False,
		"status": status,
		"reason": reason,
		"member": None,
	}


# @dokos
def make_resolver_result(results: list[dict[str, Any]]) -> dict[str, Any]:
	counts = Counter(result["status"] for result in results)
	return {
		"results": results,
		"counts": {status: counts.get(status, 0) for status in RESOLVER_STATUSES},
	}
