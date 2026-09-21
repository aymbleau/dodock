# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Email Account (per-folder IMAP sync).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.

These guards deliberately live here rather than in
``frappe/email/doctype/email_account/test_email_account.py``: two successive ports of the
same upstream series (frappe#42092, then frappe#42094) replaced that file's tail with
upstream's own tests, deleting the fork's coverage along with it. A guard kept inside the
clobbered file disappears with the behaviour it was meant to protect.
"""

from pathlib import Path

import frappe
from frappe.email.doctype.email_account import email_account as email_account_module
from frappe.email.doctype.email_account.email_account import EmailAccount, get_max_email_uid
from frappe.email.receive import InboundMail
from frappe.patches.dokos.v5_0.migrate_imap_folder_sync_cursor import converted_sync_from_uid
from frappe.tests.utils import FrappeTestCase


class TestDokosImapCursorMigration(FrappeTestCase):
	"""@dokos: the fork's per-folder IMAP cursor converts to upstream's with a shift of one.

	The fork tracked the position of each IMAP folder in ``last_synced_uid`` (origin
	e1a5f0930d): the last UID already synced, turned into the fetch range
	``UID {last_synced_uid + 1}:*``. The port of frappe#42094 converged on upstream's
	``sync_from_uid``, which instead holds the *first* UID to fetch
	(``UID {sync_from_uid}:*``) — one more than the fork's value.

	The port renamed the field in ``imap_folder.json`` without migrating the data, so every
	live watermark was orphaned. ``migrate_imap_folder_sync_cursor`` carries them over, and
	an off-by-one there either re-fetches one mail forever or skips one permanently — both
	silent. The conversion is kept in a helper so this guard does not need a site that still
	carries the dropped column.
	"""

	def test_last_synced_uid_shifts_by_one(self):
		self.assertEqual(converted_sync_from_uid(7, None), 8)
		self.assertEqual(converted_sync_from_uid(4096, "ToDo"), 4097)

	def test_never_synced_folder_drains_only_when_mapped(self):
		# 0 meant "drain this folder from UID 1", which only a folder mapped to an
		# append_to doctype wants; an unmapped one is positioned by the runtime clamp in
		# EmailServer.check_imap_uidvalidity(), which knows the server's real uidnext.
		self.assertEqual(converted_sync_from_uid(0, "ToDo"), 1)
		self.assertIsNone(converted_sync_from_uid(0, None))

	def test_converted_cursor_matches_the_account_wide_floor(self):
		"""The shift is not arbitrary: it has to agree with get_max_email_uid().

		``get_max_email_uid()`` returns ``MAX(uid) + 1`` — already a "fetch from here"
		value, the same thing ``sync_from_uid`` holds. A folder synced up to the account's
		highest UID must therefore convert to exactly that floor; asserting it against the
		real function is what pins the *direction* of the shift, which a bare ``N -> N + 1``
		check cannot.
		"""
		account = "_Test Email Account 1"
		highest_uid = 4242
		frappe.get_doc(
			{
				"doctype": "Communication",
				"communication_type": "Communication",
				"communication_medium": "Email",
				"sent_or_received": "Received",
				"email_account": account,
				"subject": "dokos guard: per-folder IMAP cursor",
				"content": "dokos guard",
				"uid": highest_uid,
			}
		).insert(ignore_permissions=True)

		self.assertEqual(get_max_email_uid(account), highest_uid + 1)
		self.assertEqual(converted_sync_from_uid(highest_uid, None), get_max_email_uid(account))


class TestDokosInboundMailCrossFolderRelink(FrappeTestCase):
	"""@dokos: a mail already imported without a reference is linked on the next folder.

	A mail first seen in a folder with no ``append_to`` (INBOX) lands unlinked. When the
	same message is later seen in a folder mapped to a doctype — the user filing an invoice
	into "Factures" after it has already reached the inbox — it must still get its parent
	document. This is the whole point of mapping a folder, and it is the behaviour the
	per-folder sync feature exists to serve.

	The production block (``receive.py``, ``InboundMail.process``) survived the port of
	frappe#42094 untouched, but the test covering it was deleted with the rest of the
	fork's tail. Upstream's replacement asserts the opposite question — that a message seen
	in two folders is de-duplicated to one Communication — and never checks that the second
	sighting attaches the reference.
	"""

	def get_test_mail(self, fname):
		# not frappe.get_app_path(): it scrubs "-" to "_" and the fixtures are hyphenated
		path = Path(email_account_module.__file__).parent / "test_mails" / fname
		return path.read_text()

	def base_email_account(self):
		"""An EmailAccount of the base class.

		An installed app may register an override for Email Account (helpdesk does, via
		``override_doctype_class``), and this guard exercises EmailAccount's own contract.
		"""
		account = EmailAccount(frappe.get_doc("Email Account", "_Test Email Account 1").as_dict())
		account.enable_incoming = 1
		account.use_imap = 1
		# no account-level append_to, so the first pass cannot subject-match an existing
		# document either: the mail lands unlinked, exactly as it does from a plain INBOX
		account.append_to = None
		return account

	def test_mail_already_imported_without_reference_is_linked_on_the_next_folder(self):
		email_account = self.base_email_account()

		# a Message-Id of its own: the fixture's is shared with other tests, and
		# is_exist_in_system() matches on it
		mail_content = self.get_test_mail(fname="incoming-2.raw").replace(
			"<54A4EFFA-AD17-456A-9851-9715574DF0C9@gmail.com>", f"<{frappe.generate_hash()}@example.com>"
		)

		from_inbox = InboundMail(mail_content, email_account, 91, 1, None)
		communication = from_inbox.process()
		self.assertIsNone(communication.reference_doctype)

		# same message, now seen from a folder mapped to ToDo
		from_folder = InboundMail(mail_content, email_account, 3, 1, "ToDo")
		communication = from_folder.process()

		self.assertEqual(communication.reference_doctype, "ToDo")
		self.assertTrue(frappe.db.exists("ToDo", communication.reference_name))
