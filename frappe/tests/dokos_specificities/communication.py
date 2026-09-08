# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Communication (email relink doctype search, inbound mail).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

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
			doctype="DocType", txt=txt, searchfield="name", start=0, page_len=20, filters=None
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
