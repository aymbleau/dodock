import frappe
from frappe.utils import cint


def execute() -> None:
	"""Carry the fork's `last_synced_uid` over to upstream's `sync_from_uid`.

	The fork tracked the per-folder IMAP position in `last_synced_uid` (origin e1a5f0930d),
	holding the last UID already synced and building the rule `UID {last_synced_uid + 1}:*`.
	The port of frappe#42094 converged on upstream's `sync_from_uid`, which holds the *first*
	UID to fetch (`UID {sync_from_uid}:*`) — one more than the fork's value.

	Frappe leaves a column behind when its field is removed from the DocType, so the old
	values are still readable here and are shifted by one. A fork folder sitting at 0 meant
	"drain this folder from UID 1": that is kept for `append_to` folders, which exist to
	pick up mail filed into them. Other folders are left at 0 so upstream's clamp in
	`EmailServer.check_imap_uidvalidity()` positions them instead of re-scanning a large
	INBOX from UID 1.
	"""
	if not frappe.db.has_column("IMAP Folder", "last_synced_uid"):
		return

	if not frappe.db.has_column("IMAP Folder", "sync_from_uid"):
		return

	imap_folder = frappe.qb.DocType("IMAP Folder")
	folders = (
		frappe.qb.from_(imap_folder)
		.select(imap_folder.name, imap_folder.append_to, imap_folder["last_synced_uid"])
		.where(imap_folder.parenttype == "Email Account")
		.where(imap_folder.sync_from_uid == 0)
		.run(as_dict=True)
	)

	for folder in folders:
		sync_from_uid = converted_sync_from_uid(folder.last_synced_uid, folder.append_to)
		if sync_from_uid is None:
			continue

		frappe.db.set_value("IMAP Folder", folder.name, "sync_from_uid", sync_from_uid, update_modified=False)


def converted_sync_from_uid(last_synced_uid, append_to) -> int | None:
	"""Return the `sync_from_uid` for a fork `last_synced_uid`, or None to leave it alone.

	`last_synced_uid` is the last UID already synced, `sync_from_uid` the first one to
	fetch, hence the shift by one. Kept separate from `execute()` so the shift is covered
	by `frappe.tests.dokos_specificities.email_account` without needing a site that still
	carries the dropped column.
	"""
	if last_synced_uid := cint(last_synced_uid):
		return last_synced_uid + 1

	# 0 meant "drain this folder from UID 1", which only mapped folders want
	return 1 if append_to else None
