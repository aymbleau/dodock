# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Communication (email relink doctype search, inbound mail).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import re
from pathlib import Path
from unittest.mock import patch

import frappe
import frappe.email
from frappe.email.receive import InboundMail
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_to_date


class TestDokosCommunicationDoctypeSearch(FrappeTestCase):
	"""@dokos: ``frappe.email.get_communication_doctype`` keeps two fork behaviours.

	The link query behind the Communication "Relink" dialog diverges from upstream on two
	points, both introduced by dd6aae36b6 ("fix: realign with Dokos code"):

	1. the readable-doctype list comes from ``frappe.permissions.get_doctypes_with_read()``
	   (DocPerm / Custom DocPerm) instead of ``UserPermissions.can_read``, which drops every
	   doctype flagged "User Cannot Search" (``read_only``) and folds in DocShare grants;
	2. the ``txt`` match runs against the **translated** doctype label
	   (``re.search(..., _(dt), re.IGNORECASE)``), so a localised install can search
	   doctypes by their own language.

	Upstream #39479 ("unify doctype sources in email relink search") rewrote the whole body:
	it swapped (1) back to ``frappe.get_user().get_can_read()`` and dropped (2) entirely —
	``txt`` became unused, so the link field returned every readable doctype whatever the
	user typed. Mode A for the three stripped ``# @dokos`` markers, Mode B for the silent
	behaviour swap. Restored on top of the port's actual intent (always query DocType rather
	than the ``communication_doctypes`` dashboard hook), which is kept.
	"""

	def _search(self, txt):
		return frappe.email.get_communication_doctype(
			doctype="DocType", txt=txt, searchfield="name", start=0, page_len=20, filters={}
		)

	def test_read_list_comes_from_doctypes_with_read(self):
		"""The permitted set must be DocPerm-derived, not ``UserPermissions.can_read``."""
		with (
			patch("frappe.permissions.get_doctypes_with_read", return_value=["ToDo"]),
			patch("frappe.utils.user.UserPermissions.get_can_read", return_value=["Note"]),
		):
			found = {row[0] for row in self._search("")}

		self.assertIn(
			"ToDo",
			found,
			"@dokos: get_communication_doctype must source its readable doctypes from "
			"frappe.permissions.get_doctypes_with_read() — upstream #39479 reverted it to "
			"frappe.get_user().get_can_read().",
		)
		self.assertNotIn(
			"Note",
			found,
			"@dokos: get_communication_doctype is reading UserPermissions.can_read again "
			"(upstream #39479) instead of frappe.permissions.get_doctypes_with_read().",
		)

	def test_results_are_filtered_on_the_translated_label(self):
		"""``txt`` must still filter, and must match the translated label."""
		translations = {"ToDo": "Tâche"}

		with (
			patch("frappe.permissions.get_doctypes_with_read", return_value=["ToDo", "Note"]),
			patch("frappe.email._", side_effect=lambda dt, *args, **kwargs: translations.get(dt, dt)),
		):
			found = {row[0] for row in self._search("tâch")}

		self.assertIn(
			"ToDo",
			found,
			"@dokos: get_communication_doctype must match `txt` against the *translated* "
			"doctype label so localised installs can search in their own language.",
		)
		self.assertNotIn(
			"Note",
			found,
			"@dokos: get_communication_doctype stopped filtering on `txt` — upstream #39479 "
			"dropped the filter, turning the relink link field into an unfiltered dump of "
			"every readable doctype.",
		)


class TestDokosInboundMailReloadsAfterAttachments(FrappeTestCase):
	"""@dokos: ``InboundMail.process()`` reloads the Communication *after* saving attachments.

	Upstream reloads right after ``insert()`` ("Communication might have been modified by
	some hooks") and then calls ``save_attachments_in_doc()``. Saving an attachment fires
	``add_comment`` on the Communication, which bumps its ``modified`` timestamp in the DB —
	so the in-memory doc is stale by the time ``communication.save()`` runs and every
	incoming mail carrying an attachment dies with ``TimestampMismatchError``. The fork
	commented that early reload out and moved the reload *after* the attachments are saved
	(origin be08c61d43b, four ``# @dokos`` markers).

	The port of upstream #42613 ("Sanitize html in email without overwriting content")
	re-snapshotted the whole hunk instead of only the ``content`` assignment it needed:
	the early ``reload()`` came back, the post-attachment one and its explanatory comment
	were dropped, and all four markers went with them (Mode A). The port's actual intent —
	``escape_html`` for non-``text/html`` bodies — is kept.
	"""

	MAIL = rb"""MIME-Version: 1.0
Content-Type: text/html; charset=utf-8
Content-Transfer-Encoding: 8bit
From: sender@example.com
To: receive@example.com
Subject: Inbound mail with an attachment

<div>Body</div>
"""

	def test_process_survives_attachment_touching_modified(self):
		"""Saving attachments bumps ``modified`` in the DB; ``save()`` must not blow up."""
		touched = []

		def save_attachments_in_doc(_self, communication):
			# What add_comment() does behind the scenes when an attachment is saved.
			frappe.db.set_value(
				"Communication",
				communication.name,
				"modified",
				add_to_date(communication.modified, seconds=5),
				update_modified=False,
			)
			touched.append(communication.name)
			return []

		mail = InboundMail(self.MAIL, frappe._dict({"email_id": "receive@example.com"}))

		try:
			with patch.object(InboundMail, "save_attachments_in_doc", save_attachments_in_doc):
				try:
					communication = mail.process()
				except frappe.TimestampMismatchError:
					self.fail(
						"@dokos: InboundMail.process() reloaded the Communication *before* saving "
						"attachments (upstream order), so save() hit a stale timestamp. The reload "
						"must happen after save_attachments_in_doc() — see be08c61d43b."
					)

			self.assertTrue(touched, "save_attachments_in_doc was not called by process()")
			self.assertEqual(
				communication._attachments,
				[],
				"@dokos: process() must assign _attachments from save_attachments_in_doc()'s "
				"return value, after the reload.",
			)
		finally:
			frappe.db.rollback()


class TestDokosCommentCacheSeenFlag(FrappeTestCase):
	"""@dokos: the parent's ``_comments`` cache keeps each entry's ``seen`` flag.

	The fork's unseen-communications indicator (list_view.js ``has_unseen_communications``,
	origin c17240d08fb) and ``desk.form.load._mark_all_comms_as_seen`` both read ``seen`` from
	``_comments``. Upstream #42927 cut every entry down to ``{"name": ...}``, stopped rewriting
	an entry already present (so a ``seen`` flip was never recorded) and stopped returning the
	blob from list queries -> the indicator silently never lit. Restored: entries keep ``seen``,
	a known entry is rewritten when it flips, and list rows get a derived
	``_has_unseen_communications`` instead of the blob (keeping #42927's no-blob intent).
	"""

	def setUp(self):
		self.todo = frappe.get_doc(doctype="ToDo", description="dokos comment cache seen").insert()

	def _cache_entry(self, seen):
		from frappe.core.doctype.comment.comment import update_comment_in_doc

		update_comment_in_doc(
			frappe._dict(
				doctype="Communication",
				name="dokos-seen-comm",
				reference_doctype="ToDo",
				reference_name=self.todo.name,
				content="hello",
				seen=seen,
			)
		)
		return frappe.parse_json(frappe.db.get_value("ToDo", self.todo.name, "_comments"))

	def _list_flag(self):
		row = frappe.get_list(
			"ToDo", filters={"name": self.todo.name}, fields=["name"], with_comment_count=1
		)[0]
		self.assertNotIn("_comments", row)
		return row._has_unseen_communications

	def test_seen_flip_is_recorded_and_surfaced_on_list_rows(self):
		self.assertEqual(self._cache_entry(0), [{"name": "dokos-seen-comm", "seen": 0}])
		self.assertEqual(self._list_flag(), True)

		# upstream skips an entry that is already cached: the flip must still land
		self.assertEqual(self._cache_entry(1), [{"name": "dokos-seen-comm", "seen": 1}])
		self.assertEqual(self._list_flag(), False)

	def test_flag_reaches_distinct_rows_that_alias_the_name(self):
		# #44391 decorates distinct rows that carry the name under an alias: the flag rides along
		self._cache_entry(0)
		args = dict(
			filters={"name": self.todo.name}, fields=["name as id"], distinct=True, with_comment_count=1
		)
		row = frappe.get_list("ToDo", **args)[0]
		self.assertTrue(row.get("_has_unseen_communications"))

	def test_legacy_entries_are_trimmed_but_keep_seen(self):
		from frappe.core.doctype.comment.comment import update_comments_in_parent

		update_comments_in_parent(
			"ToDo",
			self.todo.name,
			[{"comment": "old preview", "by": "a@example.com", "name": "old", "seen": 0}],
		)
		self.assertEqual(
			frappe.parse_json(frappe.db.get_value("ToDo", self.todo.name, "_comments")),
			[{"name": "old", "seen": 0}],
		)


class TestDokosComposerDraftDropsAddressing(FrappeTestCase):
	"""@dokos: the email composer never restores recipients/cc/bcc/sender from a cached draft.

	``set_values_from_last_edited_communication`` re-applies the last unsent draft, cached
	per document. The fork strips the addressing fields before ``dialog.set_values`` so a
	"Reply" reopened after a "Reply All" (or on another thread of the same document) keeps
	the addressing it was opened with (2571b117948, "fix: Reply all in communications").

	The loop carried no marker, and the composer redesign port (frappe#42170) rewrote the
	method without it — the draft then silently overrode the fresh recipients. Restored and
	re-tagged ``// @dokos``; this guard reads the method body on disk.
	"""

	def test_draft_restore_deletes_addressing_fields(self):
		path = Path(frappe.get_app_path("frappe")) / "public/js/frappe/views/communication.js"
		source = path.read_text(encoding="utf-8")
		start = source.index("async set_values_from_last_edited_communication(")
		end = source.index("await this.dialog.set_values(last_edited)", start)
		body = source[start:end]
		self.assertRegex(
			body,
			re.compile(
				r'for \(const fieldname of \["recipients", "cc", "bcc", "sender"\]\)\s*\{\s*'
				r"delete last_edited\[fieldname\];"
			),
			"@dokos: set_values_from_last_edited_communication must delete recipients/cc/bcc/"
			"sender from the cached draft before dialog.set_values — the composer redesign "
			"port (frappe#42170) dropped it, so a stale draft overrides a reply's recipients.",
		)


class TestDokosAutoReplySkipsAutomaticMail(FrappeTestCase):
	"""@dokos: an Email Account does not auto-reply to automatic mail or to replies.

	``send_auto_reply`` skips no-reply senders, "Re:" / "RE :" / "AW:" subjects and mail that
	``is_an_automatic_email`` flags (Auto-Submitted, Precedence bulk/junk/list, List-Id).
	Their integration tests live in the upstream ``test_email_account.py``; the frappe#48224
	port (!13547) resolved its conflict to upstream's side and deleted all five (Mode A).
	"""

	def test_helpers(self):
		from frappe.email.doctype.email_account.email_account import (
			is_a_response_email_subject,
			is_an_automatic_email,
		)

		for subject in ("Re: x", "RE : x", "re:x", "AW: x"):
			self.assertTrue(is_a_response_email_subject(subject), subject)
		self.assertFalse(is_a_response_email_subject("Remarks"))

		for headers, expected in (
			({}, False),
			({"Auto-Submitted": "no"}, False),
			({"Auto-Submitted": "auto-generated"}, True),
			({"Precedence": "bulk"}, True),
			({"List-Id": "<news.example.com>"}, True),
		):
			self.assertEqual(is_an_automatic_email(headers), expected, headers)

	def test_integration_tests_kept(self):
		from frappe.email.doctype.email_account.test_email_account import TestEmailAccount

		for name in (
			"receive_variant_of_test_mail",
			"test_auto_reply_to_regular_sender",
			"test_no_auto_reply_to_noreply_addresses",
			"test_no_auto_reply_to_automatic_emails",
			"test_no_auto_reply_to_responses",
		):
			self.assertTrue(hasattr(TestEmailAccount, name), f"@dokos: TestEmailAccount.{name} was dropped")


class TestDokosListUnsubscribeHeader(FrappeTestCase):
	"""@dokos: a queued mail with an unsubscribe link carries ``List-Unsubscribe: <Reply-To>``.

	``QueueBuilder.prepare_email_content`` sets the header from ``reply_to`` (origin
	5ceea19f334). The frappe#48265 port (!13569) moved the thread headers into
	``set_thread_headers`` and its conflict resolution dropped the header (Mode A).
	"""

	def build(self, add_unsubscribe_link):
		from frappe.email.doctype.email_queue.email_queue import QueueBuilder

		return QueueBuilder(
			recipients=["someone@example.com"],
			sender="admin@example.com",
			reply_to="unsubscribe@example.com",
			subject="List-Unsubscribe guard",
			message="<p>body</p>",
			add_unsubscribe_link=add_unsubscribe_link,
		).prepare_email_content()

	def test_header_follows_reply_to(self):
		self.assertEqual(self.build(1).msg_root["List-Unsubscribe"], "unsubscribe@example.com")
		self.assertIsNone(self.build(0).msg_root["List-Unsubscribe"])


class TestDokosCommentAppliedFromResponse(FrappeTestCase):
	"""@dokos: a posted comment is added to the timeline from the add_comment response.

	The form footer passes the response of ``add_comment`` to ``frm.apply_docinfo_update``,
	so the comment shows without the realtime event (origin 06ec8a398b4). The frappe#48204
	port (!13546) changed the callback to ``.then(() => ...)``: ``comment`` then named the
	HTML content, which apply_docinfo_update ignores, and the comment only showed after a
	reload when the socket was down (Mode B).
	"""

	def test_footer_applies_the_add_comment_response(self):
		js = Path(frappe.get_app_path("frappe")) / "public/js/frappe/form/footer/footer.js"
		source = js.read_text(encoding="utf-8")
		callback = re.search(
			r'"frappe\.desk\.form\.utils\.add_comment".*?\.then\(\((\w*)\) => \{(.*?)\.finally', source, re.S
		)
		self.assertIsNotNone(callback, "add_comment callback not found in footer.js")
		param, body = callback.groups()
		self.assertTrue(param, "@dokos: the add_comment callback discards the response")
		self.assertRegex(body, rf"apply_docinfo_update\(\{{\s*doc: {param},")
