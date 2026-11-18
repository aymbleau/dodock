# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

# @dokos
from collections import Counter
from hashlib import sha256
from typing import Any

import frappe
from frappe import _
from frappe.query_builder.functions import Lower, Trim
from frappe.utils import now_datetime, validate_email_address

# @dokos
PUBLIC_STATUSES = ("added", "duplicate", "excluded", "error")


# @dokos
def add_members(
	email_group: str,
	candidates: list[str | dict[str, Any]],
	*,
	origin: dict[str, Any] | None = None,
	legal_basis: str | None = None,
	progress_callback=None,
) -> dict[str, Any]:
	group = get_writable_group(email_group)
	if legal_basis and legal_basis not in (
		"Consent (Opt-In)",
		"Legitimate Interest",
		"Contractual Necessity",
	):
		frappe.throw(_("Invalid legal basis."))
	# @dokos
	origin = prepare_origin(origin or {"origin_type": "Manual", "active": 1})
	validate_origin_permission(group.name, origin)
	results = []

	for index, candidate in enumerate(candidates):
		if progress_callback and index % 10 == 0:
			progress_callback(index, len(candidates))
		data = {"email": candidate} if isinstance(candidate, str) else candidate
		if not data.get("email"):
			results.append(make_result("error", "", reason=_("An email address is required.")))
			continue
		origins = [prepare_origin(item) for item in data.get("origins") or [data.get("origin") or origin]]
		try:
			for candidate_origin in origins:
				validate_origin_permission(group.name, candidate_origin)
			result = add_member(group, data["email"], origin=origins[0], legal_basis=legal_basis)
			if len(origins) > 1 and result["status"] in ("added", "duplicate"):
				member = get_member(group.name, normalize_email(data["email"]).casefold())
				for candidate_origin in origins[1:]:
					add_origin_to_member(member, data["email"], candidate_origin, legal_basis)
			results.append(result)
		except (frappe.ValidationError, frappe.InvalidEmailAddressError, frappe.LinkValidationError) as error:
			frappe.clear_last_message()
			results.append(make_result("error", data.get("email") or "", reason=str(error)))

	if progress_callback:
		progress_callback(len(candidates), len(candidates))
	return make_batch_result(results)


# @dokos
def add_member(group, email: str, *, origin: dict[str, Any], legal_basis: str | None = None) -> dict:
	normalized_email = normalize_email(email)
	canonical_email = normalized_email.casefold()
	member = get_member(group.name, canonical_email)
	exclusion = get_exclusion(group, canonical_email, member=member, include_inactive=False)
	if (
		member
		and member.unsubscribed
		and exclusion == "legacy_unsubscribe"
		and origin.get("origin_type") == "Manual"
		and has_revoked_opposition(group, canonical_email)
	):
		member.unsubscribed = 0
		member.save()
		group.update_total_subscribers()
		result = add_origin_to_member(member, normalized_email, origin, legal_basis)
		if result["status"] == "duplicate":
			return make_result("added", normalized_email, member=member.name, reactivated=True)
		result["already_active"] = False
		return result
	if exclusion:
		return make_result(
			"excluded", normalized_email, member=member.name if member else None, reason=exclusion
		)

	if member:
		if member.manually_removed:
			if origin.get("origin_type") in ("Dynamic", "Synchronized"):
				return make_result("excluded", normalized_email, member=member.name, reason="manually_removed")
			member.manually_removed = 0
		return add_origin_to_member(member, normalized_email, origin, legal_basis)

	values = {
		"doctype": "Email Group Member",
		"email_group": group.name,
		"email": normalized_email,
		"sources": [origin],
	}
	if legal_basis:
		values.update(
			legal_basis=legal_basis,
			legal_basis_recorded_on=now_datetime(),
			legal_basis_source="Explicit",
		)

	# @dokos
	savepoint = "email_group_member_add"
	frappe.db.savepoint(savepoint)
	try:
		member = frappe.get_doc(values).insert()
	# @dokos
	except (frappe.DuplicateEntryError, frappe.UniqueValidationError):
		frappe.db.rollback(save_point=savepoint)
		member = get_member(group.name, canonical_email)
		if not member:
			raise
		return add_origin_to_member(member, normalized_email, origin, legal_basis)

	return make_result("added", normalized_email, member=member.name)


# @dokos
def add_origin_to_member(member, email: str, origin: dict, legal_basis: str | None = None) -> dict:
	origin_key = get_origin_key(origin)
	# @dokos
	existing = next(
		(
			source
			for source in member.sources
			if (
				source.origin_key
				if source.origin_type == "Dynamic" and not source.source and not source.active
				else get_origin_key(source.as_dict())
			) == origin_key
		),
		None,
	)
	if existing and existing.active:
		return make_result("duplicate", email, member=member.name)

	# @dokos: a new origin on a member that is already active is not a new subscription for the
	# caller — add_subscribers() must keep reporting it as "already subscribed" (no welcome email).
	already_active = member.membership_status == "Active"
	reactivated = bool(existing)
	if existing:
		existing.active = 1
		existing.ended_on = None
		copy_origin_references(existing, origin)
	else:
		member.append("sources", origin)

	if legal_basis and not already_active:
		member.legal_basis = legal_basis
		member.legal_basis_recorded_on = now_datetime()
		member.legal_basis_source = "Explicit"
	member.save()
	# @dokos
	frappe.get_doc("Email Group", member.email_group).update_total_subscribers()
	return make_result(
		"added", email, member=member.name, reactivated=reactivated, already_active=already_active
	)


# @dokos
def deactivate_origin(
	email_group: str,
	*,
	member_name: str | None = None,
	email: str | None = None,
	origin: dict[str, Any] | None = None,
) -> dict[str, Any]:
	group = get_writable_group(email_group)
	origin = origin or {"origin_type": "Manual"}
	# @dokos
	origin = prepare_origin(origin)
	validate_origin_permission(group.name, origin)
	member = (
		frappe.get_doc("Email Group Member", member_name)
		if member_name
		else get_member(group.name, normalize_email(email or "").casefold())
	)
	if not member or member.email_group != group.name:
		frappe.throw(_("Email group member not found."), frappe.DoesNotExistError)

	origin_key = get_origin_key(origin)
	# @dokos
	source = next(
		(row for row in member.sources if (row.origin_key or get_origin_key(row.as_dict())) == origin_key),
		None,
	)
	if not source or not source.active:
		return {"member": member.name, "membership_status": member.membership_status, "changed": False}

	source.active = 0
	source.ended_on = now_datetime()
	member.save()
	# @dokos
	group.update_total_subscribers()
	return {"member": member.name, "membership_status": member.membership_status, "changed": True}


# @dokos
def synchronize_members(
	email_group: str,
	candidates: list[dict[str, Any]],
	*,
	origin_type: str,
	source: str | None = None,
	reference_doctype: str | None = None,
	filter_snapshot: str | None = None,
	preserved_origins: set[tuple[str, str]] | None = None,
) -> dict[str, Any]:
	get_writable_group(email_group)
	results = []
	active_keys = set()

	# @dokos
	savepoint = "email_group_synchronization"
	frappe.db.savepoint(savepoint)
	try:
		for candidate in candidates:
			origin = {
				"origin_type": origin_type,
				"source": source,
				"reference_doctype": candidate.get("reference_doctype") or reference_doctype,
				"reference_name": candidate.get("reference_name"),
				"filter_snapshot": filter_snapshot,
				"contact": candidate.get("contact"),
				"user": candidate.get("user"),
				"active": 1,
			}
			active_keys.add(get_origin_key(origin))
			result = add_members(email_group, [candidate], origin=origin)["results"][0]
			results.append(result)
			if candidate.get("unsubscribed") and result["status"] in {"added", "duplicate"}:
				create_opposition(candidate["email"], scope="List", email_group=email_group, source="API")
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	# @dokos
	if any(result["status"] == "error" for result in results):
		frappe.db.rollback(save_point=savepoint)
		for result in results:
			if result["status"] == "added":
				result.update(
					status="error",
					member=None,
					reason=_("The synchronization was rolled back because a candidate failed."),
					reactivated=False,
				)
		return make_batch_result(results)

	deactivate_missing_origins(
		email_group,
		origin_type=origin_type,
		source=source,
		reference_doctype=reference_doctype,
		active_keys=active_keys,
		preserved_origins=preserved_origins,
	)
	return make_batch_result(results)


# @dokos
def deactivate_missing_origins(
	email_group: str,
	*,
	origin_type: str,
	source: str | None,
	reference_doctype: str | None,
	active_keys: set[str],
	preserved_origins: set[tuple[str, str]] | None = None,
):
	members = frappe.get_all("Email Group Member", filters={"email_group": email_group}, pluck="name")
	if not members:
		# @dokos
		return 0

	filters = {"parent": ["in", members], "origin_type": origin_type, "active": 1}
	if source:
		filters["source"] = source
	if reference_doctype:
		filters["reference_doctype"] = reference_doctype

	changed_members = set()
	# @dokos
	deactivated_count = 0
	for row in frappe.get_all(
		"Email Group Member Source", filters=filters, fields=["name", "parent", "origin_key"]
	):
		if row.origin_key not in active_keys and (row.parent, row.origin_key) not in (preserved_origins or set()):
			frappe.db.set_value(
				"Email Group Member Source",
				row.name,
				{"active": 0, "ended_on": now_datetime()},
				update_modified=False,
			)
			changed_members.add(row.parent)
			# @dokos
			deactivated_count += 1

	for member_name in changed_members:
		member = frappe.get_doc("Email Group Member", member_name)
		member.save()

	# @dokos
	frappe.get_doc("Email Group", email_group).update_total_subscribers()
	return deactivated_count


# @dokos
def deactivate_source_origins(email_group: str, source: str, *, unlink: bool = False) -> int:
	get_writable_group(email_group)
	deactivated = deactivate_missing_origins(
		email_group,
		origin_type="Dynamic",
		source=source,
		reference_doctype=None,
		active_keys=set(),
	)
	if unlink:
		members = frappe.get_all("Email Group Member", filters={"email_group": email_group}, pluck="name")
		if members:
			frappe.db.set_value(
				"Email Group Member Source",
				{
					"parent": ["in", members],
					"origin_type": "Dynamic",
					"source": source,
				},
				"source",
				None,
				update_modified=False,
			)
	return deactivated


# @dokos
def create_opposition(
	email: str,
	*,
	scope: str,
	email_group: str | None = None,
	email_group_type: str | None = None,
	source: str = "Manual",
	reason: str | None = None,
	reconcile_all_groups: bool = True,
):
	normalized_email = normalize_email(email)
	check_opposition_target_permission(scope, email_group, email_group_type)
	# @dokos
	legacy_email_group = None if reconcile_all_groups else email_group
	legacy_email_group_type = email_group_type if scope == "Type" else None
	preserve_legacy_unsubscribes(
		normalized_email.casefold(),
		email_group=legacy_email_group,
		email_group_type=legacy_email_group_type,
	)
	active_key = "|".join([normalized_email.casefold(), scope, email_group or email_group_type or ""])
	existing = frappe.db.get_value("Email Group Unsubscribe", {"active_key": active_key}, "name")
	if existing:
		return frappe.get_doc("Email Group Unsubscribe", existing)

	doc = frappe.get_doc(
		{
			"doctype": "Email Group Unsubscribe",
			"email": normalized_email,
			"scope": scope,
			"email_group": email_group,
			"email_group_type": email_group_type,
			"status": "Active",
			"source": source,
			"reason": reason,
		}
	).insert()
	refresh_legacy_unsubscribed(
		normalized_email.casefold(),
		email_group=legacy_email_group,
		email_group_type=legacy_email_group_type,
	)
	return doc


# @dokos
@frappe.whitelist(methods=["POST"])
def unsubscribe_email_from_commercial_groups(email: str, email_group: str | None = None) -> dict[str, int]:
	normalized_email = normalize_email(email)
	canonical_email = normalized_email.casefold()
	if email_group:
		check_opposition_target_permission("List", email_group, None)
		if frappe.db.get_value("Email Group", email_group, "email_group_type") != "Marketing":
			frappe.throw(_("Only Marketing mailing lists can be targeted."))
		scope = "List"
		active_key = f"{canonical_email}|List|{email_group}"
		opposition_args = {"scope": scope, "email_group": email_group}
	else:
		check_opposition_target_permission("Type", None, "Marketing")
		scope = "Type"
		active_key = f"{canonical_email}|Type|Marketing"
		opposition_args = {"scope": scope, "email_group_type": "Marketing"}
	was_opposed = frappe.db.exists("Email Group Unsubscribe", {"active_key": active_key})
	reason = _(
		"Removed from a commercial mailing list."
		if email_group
		else "Removed from all commercial mailing lists."
	)
	create_opposition(
		normalized_email,
		**opposition_args,
		reason=reason,
		reconcile_all_groups=not bool(email_group),
	)
	return {"created": 0 if was_opposed else 1, "existing": 1 if was_opposed else 0}


# @dokos
@frappe.whitelist(methods=["POST"])
def get_my_email_group_unsubscribe_url(email: str, email_group: str | None = None) -> str:
	if frappe.session.user == "Guest":
		frappe.throw(_("Login required."), frappe.PermissionError)

	from frappe.email.doctype.email_group_member.email_group_member import get_my_email_group_memberships

	canonical_email = normalize_email(email).casefold()
	memberships = [
		membership
		for membership in get_my_email_group_memberships()
		if membership["email"].strip().casefold() == canonical_email
	]
	user_email = frappe.db.get_value("User", frappe.session.user, "email")
	is_account_email = bool(user_email and user_email.strip().casefold() == canonical_email)
	if not memberships and (email_group or not is_account_email):
		frappe.throw(
			_("You can only change preferences for your own mailing list memberships."),
			frappe.PermissionError,
		)

	if email_group:
		if not any(membership["email_group"] == email_group for membership in memberships):
			frappe.throw(
				_("You can only change preferences for your own mailing list memberships."),
				frappe.PermissionError,
			)
		if frappe.db.get_value("Email Group", email_group, "email_group_type") != "Marketing":
			frappe.throw(_("Only Marketing mailing lists can be targeted."))
		action = "confirm-list"
	else:
		marketing_groups = [
			membership["email_group"] for membership in memberships if membership["type"] == "Marketing"
		]
		if not marketing_groups and not is_account_email:
			frappe.throw(_("You have no Marketing mailing list memberships."), frappe.PermissionError)
		email_group = marketing_groups[0] if marketing_groups else ""
		action = "confirm-marketing"

	from frappe.utils.verified_command import get_signed_params

	params = {
		"doctype": "Email Group",
		"name": email_group,
		"email": normalize_email(email),
		"action": action,
	}
	return frappe.utils.get_url("api/method/frappe.email.queue.unsubscribe?" + get_signed_params(params))


# @dokos
def revoke_opposition(name: str, reason: str):
	doc = frappe.get_doc("Email Group Unsubscribe", name)
	doc.check_permission("write")
	check_opposition_target_permission(
		doc.scope, doc.email_group, doc.email_group_type, permission_type="write"
	)
	preserve_legacy_unsubscribes(doc.canonical_email)  # @dokos
	doc.revoke(reason)
	refresh_legacy_unsubscribed(doc.canonical_email)
	return doc


# @dokos
def get_eligibility(
	email_group: str, email: str, *, require_active_membership: bool = True
) -> dict[str, Any]:
	group = frappe.get_doc("Email Group", email_group)
	normalized_email = normalize_email(email)
	member = get_member(group.name, normalized_email.casefold())
	exclusion = get_exclusion(
		group,
		normalized_email.casefold(),
		member=member,
		include_inactive=require_active_membership,
	)
	return {
		"eligible": not exclusion,
		"reason": exclusion,
		"member": member.name if member else None,
		"email": normalized_email,
	}


# @dokos
def get_exclusion(group, canonical_email: str, *, member=None, include_inactive: bool) -> str | None:
	if include_inactive and (not member or member.membership_status != "Active"):
		return "inactive_membership"
	if has_global_email_unsubscribe(canonical_email):
		return "global_email_unsubscribe"

	for opposition in frappe.get_all(
		"Email Group Unsubscribe",
		filters={"canonical_email": canonical_email, "status": "Active"},
		fields=["scope", "email_group", "email_group_type"],
	):
		if opposition.scope == "All Email Groups":
			return "all_email_groups"
		if opposition.scope == "List" and opposition.email_group == group.name:
			return "email_group"
		if opposition.scope == "Type" and opposition.email_group_type == group.email_group_type:
			return "email_group_type"
	if member and member.unsubscribed:
		return "legacy_unsubscribe"
	return None


# @dokos
def has_revoked_opposition(group, canonical_email: str) -> bool:
	return any(
		(
			opposition.scope == "All Email Groups"
			or (opposition.scope == "Type" and opposition.email_group_type == group.email_group_type)
			or (opposition.scope == "List" and opposition.email_group == group.name)
		)
		for opposition in frappe.get_all(
			"Email Group Unsubscribe",
			filters={"canonical_email": canonical_email, "status": "Revoked"},
			fields=["scope", "email_group", "email_group_type"],
		)
	)


# @dokos
def preserve_legacy_unsubscribes(
	canonical_email: str, *, email_group: str | None = None, email_group_type: str | None = None
):
	"""Turn opt-outs recorded outside this service into List oppositions.

	refresh_legacy_unsubscribed() rebuilds ``unsubscribed`` from oppositions only. A flag set
	elsewhere (the member checkbox, an ERPNext Email Campaign or Newsletter unsubscribe) has no
	opposition behind it, so the next opposition change for that address reset it to 0 and
	re-subscribed the person. Recording it as an opposition first keeps it.
	"""
	# @dokos
	filters = {"canonical_email": canonical_email, "unsubscribed": 1}
	if email_group:
		filters["email_group"] = email_group
	if email_group_type:
		groups = frappe.get_all("Email Group", filters={"email_group_type": email_group_type}, pluck="name")
		if not groups:
			return
		filters["email_group"] = ["in", groups]
	for member in frappe.get_all(
		"Email Group Member",
		filters=filters,
		fields=["name", "email", "email_group"],
	):
		group = frappe.get_doc("Email Group", member.email_group)
		if get_exclusion(group, canonical_email, member=None, include_inactive=False):
			continue
		frappe.get_doc(
			{
				"doctype": "Email Group Unsubscribe",
				"email": member.email,
				"scope": "List",
				"email_group": member.email_group,
				"status": "Active",
				"source": "Migration",
				"reason": _("Unsubscribed outside the mailing list service"),
			}
		).insert(ignore_permissions=True)


# @dokos
def refresh_legacy_unsubscribed(
	canonical_email: str, *, email_group: str | None = None, email_group_type: str | None = None
):
	# @dokos
	filters = {"canonical_email": canonical_email}
	if email_group:
		filters["email_group"] = email_group
	if email_group_type:
		groups = frappe.get_all("Email Group", filters={"email_group_type": email_group_type}, pluck="name")
		if not groups:
			return
		filters["email_group"] = ["in", groups]
	for member_name in frappe.get_all("Email Group Member", filters=filters, pluck="name"):
		member = frappe.get_doc("Email Group Member", member_name)
		group = frappe.get_doc("Email Group", member.email_group)
		blocked = bool(
			member.unsubscribed or get_exclusion(group, canonical_email, member=None, include_inactive=False)
		)
		frappe.db.set_value(
			"Email Group Member",
			member.name,
			{
				"unsubscribed": blocked,
				"membership_status": "Active"
				if not blocked and any(source.active for source in member.sources)
				else "Inactive",
			},
			update_modified=False,
		)
		group.update_total_subscribers()


# @dokos
def has_global_email_unsubscribe(canonical_email: str) -> bool:
	unsubscribe = frappe.qb.DocType("Email Unsubscribe")
	return bool(
		frappe.qb.from_(unsubscribe)
		.select(unsubscribe.name)
		.where(unsubscribe.global_unsubscribe == 1)
		.where(Lower(Trim(unsubscribe.email)) == canonical_email)
		.limit(1)
		.run()
	)


# @dokos
def get_writable_group(email_group: str):
	group = frappe.get_doc("Email Group", email_group)
	group.check_permission("write")
	return group


# @dokos
def validate_origin_permission(email_group: str, origin: dict[str, Any]):
	if source := origin.get("source"):
		frappe.has_permission("Email Group Source", "read", doc=source, throw=True)
		if frappe.db.get_value("Email Group Source", source, "email_group") != email_group:
			frappe.throw(_("The source must belong to the target mailing list."))
	if reference_doctype := origin.get("reference_doctype"):
		reference_name = origin.get("reference_name")
		if not reference_name:
			frappe.throw(_("A referenced document name is required."))
		frappe.has_permission(reference_doctype, "read", doc=reference_name, throw=True)


# @dokos
def check_opposition_target_permission(scope, email_group, email_group_type, *, permission_type="create"):
	frappe.has_permission("Email Group Unsubscribe", permission_type, throw=True)
	check_opposition_groups_permission(scope, email_group, email_group_type)


# @dokos
def check_opposition_groups_permission(scope, email_group, email_group_type):
	"""An opposition blocks every group its scope covers, so the user must be able to write each of them."""
	for group in get_opposition_groups(scope, email_group, email_group_type):
		frappe.has_permission("Email Group", "write", doc=group, throw=True)


# @dokos
def get_opposition_groups(scope, email_group, email_group_type) -> list[str]:
	if scope == "List":
		return [email_group] if email_group else []
	filters = {"email_group_type": email_group_type} if scope == "Type" else {}
	return frappe.get_all("Email Group", filters=filters, pluck="name")


# @dokos
def record_opposition_events(opposition, transition: str) -> None:
	from frappe.email.doctype.email_group_member.email_group_member import record_member_event

	groups = get_opposition_groups(opposition.scope, opposition.email_group, opposition.email_group_type)
	for email_group in groups:
		member_name = frappe.db.get_value(
			"Email Group Member",
			{"email_group": email_group, "canonical_email": opposition.canonical_email},
			"name",
		)
		if not member_name:
			continue

		member = frappe.get_doc("Email Group Member", member_name)
		if transition == "revoked":
			event_type = "Opposition Revoked"
			reason = opposition.revocation_reason
		else:
			group_type = frappe.db.get_value("Email Group", email_group, "email_group_type")
			event_type = "Commercial Opposition" if group_type == "Marketing" else "Unsubscribed"
			reason = opposition.reason
		record_member_event(
			member,
			event_type,
			reason=reason,
			reference_doctype=opposition.doctype,
			reference_name=opposition.name,
			persist=True,
		)


# @dokos
def get_member(email_group: str, canonical_email: str):
	name = frappe.db.get_value(
		"Email Group Member",
		{"email_group": email_group, "canonical_email": canonical_email},
		"name",
	)
	return frappe.get_doc("Email Group Member", name) if name else None


# @dokos
def normalize_email(email: str) -> str:
	normalized = validate_email_address((email or "").strip(), throw=True)
	if "," in normalized:
		frappe.throw(_("Only one email address can be processed per candidate."))
	return normalized


# @dokos
def get_origin_key(origin: dict[str, Any]) -> str:
	# @dokos
	if origin.get("origin_type") in ("Manual", "Import") and not origin.get("reference_doctype"):
		return origin["origin_type"].lower()
	key = "|".join(
		[
			(origin.get("origin_type") or "").lower(),
			origin.get("source") or "",
			origin.get("reference_doctype") or "",
			origin.get("reference_name") or "",
		]
	)
	if origin.get("origin_type") in ("Manual", "Generic") and origin.get("filter_snapshot"):
		key += "|" + sha256(origin["filter_snapshot"].encode()).hexdigest()[:16]
	return key


# @dokos
def prepare_origin(origin: dict[str, Any]) -> dict[str, Any]:
	prepared = {**origin}
	prepared.setdefault("active", 1)
	prepared["origin_key"] = get_origin_key(prepared)
	return prepared


# @dokos
def copy_origin_references(target, origin):
	for fieldname in ("source", "reference_doctype", "reference_name", "contact", "user"):
		if origin.get(fieldname) and not target.get(fieldname):
			target.set(fieldname, origin[fieldname])


# @dokos
def make_result(status, email, *, member=None, reason=None, reactivated=False, already_active=False):
	return {
		"status": status,
		"email": email,
		"member": member,
		"reason": reason,
		"reactivated": reactivated,
		"already_active": already_active,
	}


# @dokos
def make_batch_result(results: list[dict[str, Any]]) -> dict[str, Any]:
	counts = Counter(result["status"] for result in results)
	return {
		"results": results,
		"counts": {status: counts.get(status, 0) for status in PUBLIC_STATUSES},
	}
