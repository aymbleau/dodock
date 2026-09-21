import frappe


def execute() -> None:
	"""Seed the sync position (`sync_from_uid`) of IMAP folders mapped to a doctype.

	IMAP UIDs are scoped to a single folder, but `ALL`-mode sync used to build one
	account-wide `MAX(uid)` floor for every folder. On accounts with a high-UID folder
	(e.g. INBOX) alongside a low-UID append-to folder (e.g. "Factures"), that floor was far
	above the low-UID folder's own range, so it silently fetched nothing (origin e1a5f0930d).

	A folder mapped to an `append_to` doctype exists to pick up the mail filed into it, so
	it starts at UID 1 and drains its backlog on the next sync (existing emails are
	de-duplicated by message_id, so no duplicate documents are created).

	Unmapped folders are deliberately left at 0: `EmailServer.check_imap_uidvalidity()`
	positions those against the server's own `uidnext`, which this offline patch cannot
	know — seeding them from `get_max_email_uid()` alone could land above a low-UID
	folder's range and reintroduce the very bug above.

	This patch originally seeded a fork field named `last_synced_uid`, which held the last
	UID already synced rather than the first one to fetch. Sites that ran that version are
	converted by `migrate_imap_folder_sync_cursor`, which runs after this one.
	"""
	if not frappe.db.has_column("IMAP Folder", "sync_from_uid"):
		return

	accounts = frappe.get_all(
		"Email Account",
		filters={"use_imap": 1, "email_sync_option": "ALL"},
		pluck="name",
	)
	for account in accounts:
		folders = frappe.get_all(
			"IMAP Folder",
			filters={
				"parent": account,
				"parenttype": "Email Account",
				"sync_from_uid": 0,
				"append_to": ("is", "set"),
			},
			pluck="name",
		)
		for folder in folders:
			frappe.db.set_value("IMAP Folder", folder, "sync_from_uid", 1, update_modified=False)
