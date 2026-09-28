# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

# @dokos
from collections import Counter

import click

import frappe
from frappe.utils import now_datetime, validate_email_address

# @dokos: plain literals, not N_(): N_ only exists on develop (upstream #40961) and
# v5-dev's extractor does not know it, so importing it breaks `bench migrate` here.
LEGACY_GROUP_TYPE = "Legacy"
LEGACY_LEGAL_BASIS = "Legacy - Undocumented"
# @dokos: must be one of Email Group Member.legal_basis_source's options. It is written with
# db.set_value (no validation), so an off-list value only breaks the member's next save().
LEGACY_LEGAL_BASIS_SOURCE = "Historical"
BATCH_SIZE = 500
ANOMALY_SAMPLE_SIZE = 20


# @dokos
def execute():
	"""Upgrade email groups without changing their sending behaviour."""
	ensure_legacy_references()
	qualified_groups = qualify_legacy_groups()
	result = migrate_legacy_members(get_legacy_groups())

	click.secho(
		"Migrated legacy email groups: "
		f"{qualified_groups} group(s) qualified, "
		f"{result['members']} member(s) migrated, "
		f"{result['duplicates']} duplicate(s) merged, "
		f"{result['oppositions']} opposition(s) created, "
		f"{result['anomalies']} anomaly/anomalies retained."
	)

	if result["anomalies"]:
		frappe.log_error(
			message="\n".join(result["anomaly_samples"]),
			title=f"Legacy email group migration retained {result['anomalies']} invalid address(es)",
		)


# @dokos
def ensure_legacy_references():
	for doctype, title in (
		("Email Group Type", LEGACY_GROUP_TYPE),
		("Email Legal Basis", LEGACY_LEGAL_BASIS),
	):
		if not frappe.db.exists(doctype, title):
			frappe.get_doc({"doctype": doctype, "title": title, "enabled": 1}).insert(ignore_permissions=True)
		elif not frappe.db.get_value(doctype, title, "enabled"):
			frappe.db.set_value(doctype, title, "enabled", 1, update_modified=False)


# @dokos
def qualify_legacy_groups() -> int:
	legacy_groups = frappe.get_all(
		"Email Group",
		filters={"email_group_type": ["is", "not set"]},
		pluck="name",
	)
	# A list with only one missing value is legacy too. Fetching both sets avoids
	# overwriting either value when an administrator has already classified the list.
	legacy_groups = set(legacy_groups)
	legacy_groups.update(
		frappe.get_all(
			"Email Group",
			filters={"default_legal_basis": ["is", "not set"]},
			pluck="name",
		)
	)

	for name in legacy_groups:
		values = frappe.db.get_value(
			"Email Group", name, ("email_group_type", "default_legal_basis", "membership_mode"), as_dict=True
		)
		updates = {}
		if not values.email_group_type:
			updates["email_group_type"] = LEGACY_GROUP_TYPE
		if not values.default_legal_basis:
			updates["default_legal_basis"] = LEGACY_LEGAL_BASIS
		if not values.membership_mode:
			updates["membership_mode"] = "Static"
		if updates:
			frappe.db.set_value("Email Group", name, updates, update_modified=False)

	return len(legacy_groups)


# @dokos
def get_legacy_groups() -> list[str]:
	groups = set(frappe.get_all("Email Group", filters={"email_group_type": LEGACY_GROUP_TYPE}, pluck="name"))
	groups.update(
		frappe.get_all("Email Group", filters={"default_legal_basis": LEGACY_LEGAL_BASIS}, pluck="name")
	)
	return sorted(groups)


# @dokos
def migrate_legacy_members(email_groups: list[str]) -> dict:
	result = Counter(members=0, duplicates=0, oppositions=0, anomalies=0)
	result["anomaly_samples"] = []
	if not email_groups:
		return result

	last_creation = "0001-01-01 00:00:00"
	last_name = ""
	affected_groups = set()

	while rows := get_member_batch(email_groups, last_creation, last_name):
		for row in rows:
			last_creation, last_name = row.creation, row.name
			if not is_legacy_member(row):
				continue

			canonical_email = (row.email or "").strip().casefold()
			survivor = frappe.db.get_value(
				"Email Group Member",
				{
					"email_group": row.email_group,
					"canonical_email": canonical_email,
					"name": ["!=", row.name],
				},
				"name",
			)

			if survivor:
				merge_member(survivor, row)
				result["duplicates"] += 1
				member_name = survivor
			else:
				member_name = row.name
				migrate_member(row, canonical_email)
				result["members"] += 1

			affected_groups.add(row.email_group)
			valid_email = validate_email_address((row.email or "").strip(), throw=False)
			if not valid_email:
				frappe.db.set_value(
					"Email Group Member", member_name, "unsubscribed", 1, update_modified=False
				)
				result["anomalies"] += 1
				if len(result["anomaly_samples"]) < ANOMALY_SAMPLE_SIZE:
					result["anomaly_samples"].append(
						f"Email Group {row.email_group}, member {member_name}: {row.email!r}"
					)
			elif frappe.db.get_value(
				"Email Group Member", member_name, "unsubscribed"
			) and ensure_list_opposition(row.email_group, valid_email):
				result["oppositions"] += 1

	for email_group in affected_groups:
		frappe.db.set_value(
			"Email Group",
			email_group,
			"total_subscribers",
			frappe.db.count(
				"Email Group Member",
				{"email_group": email_group, "membership_status": "Active"},
			),
			update_modified=False,
		)

	return result


# @dokos
def is_legacy_member(row) -> bool:
	return bool(
		row.legal_basis_source == LEGACY_LEGAL_BASIS_SOURCE
		or not row.canonical_email
		or not row.legal_basis
		or not row.legal_basis_source
		or not row.membership_status
	)


# @dokos
def get_member_batch(email_groups, last_creation, last_name):
	return frappe.db.sql(
		"""
			select name, email_group, email, canonical_email, contact, user, unsubscribed,
				legal_basis, legal_basis_recorded_on, legal_basis_source, membership_status, creation
			from `tabEmail Group Member`
			where email_group in %(email_groups)s
				and (
					(creation > %(last_creation)s)
					or (creation = %(last_creation)s and name > %(last_name)s)
				)
			order by creation, name
			limit %(batch_size)s
		""",
		{
			"email_groups": tuple(email_groups),
			"last_creation": last_creation,
			"last_name": last_name,
			"batch_size": BATCH_SIZE,
		},
		as_dict=True,
	)


# @dokos
def migrate_member(row, canonical_email):
	ensure_legacy_sources(row.name, row.contact, row.user)
	frappe.db.set_value(
		"Email Group Member",
		row.name,
		{
			"email": (row.email or "").strip(),
			"canonical_email": canonical_email,
			"legal_basis": row.legal_basis or LEGACY_LEGAL_BASIS,
			"legal_basis_recorded_on": row.legal_basis_recorded_on or now_datetime(),
			"legal_basis_source": row.legal_basis_source or LEGACY_LEGAL_BASIS_SOURCE,
			"membership_status": row.membership_status or "Active",
		},
		update_modified=False,
	)


# @dokos
def merge_member(survivor_name, duplicate):
	copy_sources(duplicate.name, survivor_name)
	ensure_legacy_sources(survivor_name, duplicate.contact, duplicate.user)

	survivor = frappe.db.get_value(
		"Email Group Member",
		survivor_name,
		("unsubscribed", "contact", "user", "legal_basis", "legal_basis_recorded_on", "legal_basis_source"),
		as_dict=True,
	)
	updates = {
		"unsubscribed": int(bool(survivor.unsubscribed or duplicate.unsubscribed)),
		"contact": survivor.contact or duplicate.contact,
		"user": survivor.user or duplicate.user,
		"legal_basis": survivor.legal_basis or duplicate.legal_basis or LEGACY_LEGAL_BASIS,
		"legal_basis_recorded_on": survivor.legal_basis_recorded_on
		or duplicate.legal_basis_recorded_on
		or now_datetime(),
		"legal_basis_source": survivor.legal_basis_source
		or duplicate.legal_basis_source
		or LEGACY_LEGAL_BASIS_SOURCE,
		"membership_status": "Active",
	}
	frappe.db.set_value("Email Group Member", survivor_name, updates, update_modified=False)
	frappe.db.delete("Email Group Member Source", {"parent": duplicate.name})
	frappe.db.delete("Email Group Member", {"name": duplicate.name})


# @dokos
def ensure_legacy_sources(member_name, contact=None, user=None):
	origins = []
	if contact:
		origins.append(("Contact", contact, contact, None))
	if user:
		origins.append(("User", user, None, user))
	if not origins:
		origins.append((None, None, None, None))

	for reference_doctype, reference_name, source_contact, source_user in origins:
		insert_source_if_missing(
			member_name,
			{
				"origin_type": "Legacy",
				"reference_doctype": reference_doctype,
				"reference_name": reference_name,
				"contact": source_contact,
				"user": source_user,
				"active": 1,
			},
		)


# @dokos
def copy_sources(source_member, target_member):
	for source in frappe.get_all(
		"Email Group Member Source",
		filters={"parent": source_member},
		fields=[
			"origin_type",
			"source",
			"reference_doctype",
			"reference_name",
			"contact",
			"user",
			"active",
			"started_on",
			"ended_on",
		],
	):
		insert_source_if_missing(target_member, source)


# @dokos
def insert_source_if_missing(member_name, values):
	origin_key = get_origin_key(values)
	existing = frappe.db.get_value(
		"Email Group Member Source",
		{"parent": member_name, "origin_key": origin_key},
		("name", "active", "contact", "user"),
		as_dict=True,
	)
	if existing:
		updates = {}
		if values.get("active") and not existing.active:
			updates.update(active=1, ended_on=None)
		if values.get("contact") and not existing.contact:
			updates["contact"] = values["contact"]
		if values.get("user") and not existing.user:
			updates["user"] = values["user"]
		if updates:
			frappe.db.set_value("Email Group Member Source", existing.name, updates, update_modified=False)
		return

	frappe.get_doc(
		{
			"doctype": "Email Group Member Source",
			"parent": member_name,
			"parenttype": "Email Group Member",
			"parentfield": "sources",
			**values,
		}
	).insert(ignore_permissions=True)


# @dokos
def get_origin_key(values):
	if values.get("origin_type") == "Manual":
		return "manual"
	return "|".join(
		[
			(values.get("origin_type") or "").lower(),
			values.get("source") or "",
			values.get("reference_doctype") or "",
			values.get("reference_name") or "",
		]
	)


# @dokos
def ensure_list_opposition(email_group, email) -> bool:
	canonical_email = email.strip().casefold()
	active_key = "|".join([canonical_email, "List", email_group])
	if frappe.db.exists("Email Group Unsubscribe", {"active_key": active_key}):
		return False

	frappe.get_doc(
		{
			"doctype": "Email Group Unsubscribe",
			"email": email,
			"scope": "List",
			"email_group": email_group,
			"status": "Active",
			"source": "Migration",
			"reason": "Legacy unsubscribe",
		}
	).insert(ignore_permissions=True)
	return True
