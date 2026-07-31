import frappe
from frappe.query_builder import DocType
from frappe.query_builder.functions import Trim


def execute():
	"""Strip stray whitespace from stored email addresses.

	Addresses are compared verbatim between `Contact Email`, `Contact.email_id` and
	`Email Group Member.email`. MariaDB ignores trailing spaces but not leading ones, so a
	single untrimmed child row silently breaks every Contact <-> Email Group lookup: the
	membership never shows on the contact, and adding or removing it does nothing.
	"""
	normalize_contact_emails()
	normalize_email_group_members()
	trim_field("Contact", "email_id")

	# addresses that could not be matched before now can, so rebuild the contact/user links
	from frappe.patches.v16_0.populate_email_group_member_contact_user import (
		execute as populate_contact_user,
	)

	populate_contact_user()


def get_untrimmed_rows(doctype: str, fieldname: str, extra_fields: tuple = ()) -> list[frappe._dict]:
	"""Return the rows whose email field carries leading or trailing whitespace."""
	table = DocType(doctype)
	field = table[fieldname]

	return (
		frappe.qb.from_(table)
		.select(table.name, field.as_("value"), *(table[f] for f in extra_fields))
		.where(field.isnotnull() & (field != Trim(field)))
	).run(as_dict=True)


def trim_field(doctype: str, fieldname: str) -> None:
	"""Trim a field that carries no uniqueness constraint."""
	for row in get_untrimmed_rows(doctype, fieldname):
		frappe.db.set_value(doctype, row.name, fieldname, row.value.strip(), update_modified=False)


def group_by_trimmed_value(rows: list[frappe._dict], *key_fields: str) -> dict[tuple, list]:
	"""Bucket rows by the key they will collide on once their email is trimmed."""
	buckets: dict[tuple, list] = {}
	for row in rows:
		key = (*(row.get(f) for f in key_fields), row.value.strip())
		buckets.setdefault(key, []).append(row)

	return buckets


def normalize_contact_emails() -> None:
	"""Trim `Contact Email.email_id`, merging rows that become duplicates of a sibling."""
	rows = get_untrimmed_rows("Contact Email", "email_id", ("parent", "parenttype", "is_primary"))

	for (parent, parenttype, email), duplicates in group_by_trimmed_value(
		rows, "parent", "parenttype"
	).items():
		# an already-trimmed sibling wins; otherwise promote one of the untrimmed rows
		survivor = frappe.db.get_value(
			"Contact Email", {"parent": parent, "parenttype": parenttype, "email_id": email}
		)
		if not survivor:
			duplicates.sort(key=lambda r: (0 if r.is_primary else 1, r.name))
			survivor = duplicates[0].name
			frappe.db.set_value("Contact Email", survivor, "email_id", email, update_modified=False)

		for row in duplicates:
			if row.name == survivor:
				continue
			# keep the primary flag on the surviving row
			if row.is_primary:
				frappe.db.set_value("Contact Email", survivor, "is_primary", 1, update_modified=False)
			frappe.db.delete("Contact Email", {"name": row.name})


def normalize_email_group_members() -> None:
	"""Trim `Email Group Member.email`, honouring the (email_group, email) unique index."""
	rows = get_untrimmed_rows("Email Group Member", "email", ("email_group", "unsubscribed"))
	affected_groups = set()

	for (email_group, email), duplicates in group_by_trimmed_value(rows, "email_group").items():
		survivor = frappe.db.get_value("Email Group Member", {"email_group": email_group, "email": email})
		if not survivor:
			survivor = duplicates[0].name
			frappe.db.set_value("Email Group Member", survivor, "email", email, update_modified=False)

		for row in duplicates:
			if row.name == survivor:
				continue
			# never silently resubscribe someone who had opted out
			if row.unsubscribed:
				frappe.db.set_value("Email Group Member", survivor, "unsubscribed", 1, update_modified=False)
			frappe.db.delete("Email Group Member", {"name": row.name})
			affected_groups.add(email_group)

	# frappe.db.delete bypasses the controller hook that keeps this count in sync
	for email_group in affected_groups:
		frappe.db.set_value(
			"Email Group",
			email_group,
			"total_subscribers",
			frappe.db.count("Email Group Member", {"email_group": email_group}),
			update_modified=False,
		)
