# @dokos: per-folder IMAP UID cursor backfill (no upstream equivalent)
import frappe
from frappe.email.doctype.email_account.email_account import get_max_email_uid
from frappe.utils import cint


def execute() -> None:
	"""Seed the per-folder IMAP UID cursor (`last_synced_uid`).

	IMAP UIDs are scoped to a single folder, but `ALL`-mode sync previously used an
	account-wide `MAX(uid)` floor for every folder. On accounts with a high-UID folder
	(e.g. INBOX) alongside a low-UID append-to folder (e.g. "Factures"), that floor was
	far above the low-UID folder's own range, so it silently fetched nothing.

	- Append-to folders start at 0 so their never-fetched backlog is drained on the next
	  sync (existing emails are de-duplicated by message_id, so no duplicate documents).
	- Other folders inherit the previous account-wide cursor to avoid re-scanning a large
	  INBOX from UID 1.
	"""
	accounts = frappe.get_all(
		"Email Account",
		filters={"use_imap": 1, "email_sync_option": "ALL"},
		pluck="name",
	)
	for account in accounts:
		account_cursor = max(cint(get_max_email_uid(account)) - 1, 0)
		folders = frappe.get_all(
			"IMAP Folder",
			filters={"parent": account, "parenttype": "Email Account"},
			fields=["name", "append_to"],
		)
		for folder in folders:
			cursor = 0 if folder.append_to else account_cursor
			frappe.db.set_value("IMAP Folder", folder.name, "last_synced_uid", cursor, update_modified=False)
