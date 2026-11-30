# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Email Account auto-replies.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import email
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosAutoReplyFilters(FrappeTestCase):
	"""@dokos: send_auto_reply() skips no-reply and bounce senders, replies ("Re:", "RE :",
	"AW:") and automatic mails (Auto-Submitted, Precedence bulk/junk/list, List-Id).

	Upstream's InboundMail.is_auto_submitted() (frappe#48224) only covers Auto-Submitted,
	X-Autoreply/X-Autorespond and Precedence bulk/junk: it auto-replies to mailing lists.
	The port of its v16 backport (dokos/dodock!13524) deleted the fork's tests for these
	filters in test_email_account.py.
	"""

	def send_auto_reply(self, sender="customer@example.com", subject="Question", headers=""):
		account = frappe.new_doc("Email Account")
		account.update({"email_id": "support@example.com", "enable_auto_reply": 1})
		mail = SimpleNamespace(
			from_email=sender,
			mail=email.message_from_string(f"{headers}From: {sender}\nSubject: {subject}\n\nbody"),
		)
		communication = SimpleNamespace(
			subject=subject,
			reference_doctype=None,
			reference_name=None,
			incoming_email_account=None,
			name="COMM-0001",
			as_dict=lambda: {},
		)
		with (
			patch("frappe.core.doctype.communication.email.set_incoming_outgoing_accounts"),
			patch("frappe.sendmail") as sendmail,
		):
			account.send_auto_reply(communication, mail)
		return sendmail.called

	def test_replies_to_a_regular_mail(self):
		self.assertTrue(self.send_auto_reply())

	def test_no_auto_reply_to_noreply_or_bounce_senders(self):
		for sender in ("no-reply@example.com", "postmaster@example.com", "MAILER-DAEMON@example.com"):
			with self.subTest(sender=sender):
				self.assertFalse(self.send_auto_reply(sender=sender))

	def test_no_auto_reply_to_responses(self):
		for subject in ("Re: x", "RE : x", "re:x", "AW: x"):
			with self.subTest(subject=subject):
				self.assertFalse(self.send_auto_reply(subject=subject))

	def test_no_auto_reply_to_automatic_mails(self):
		for headers in (
			"Auto-Submitted: auto-generated\n",
			"Precedence: bulk\n",
			"Precedence: list\n",
			"List-Id: <news.example.com>\n",
		):
			with self.subTest(headers=headers):
				self.assertFalse(self.send_auto_reply(headers=headers))
		self.assertTrue(self.send_auto_reply(headers="Auto-Submitted: no\n"))


class TestDokosListUnsubscribeHeader(FrappeTestCase):
	"""@dokos: QueueBuilder.prepare_email_content() sets List-Unsubscribe to the reply-to
	address when the mail carries an unsubscribe link (fork backport, dokos/dodock!9146).

	The port of frappe#48289 (dokos/dodock!13555, -Xtheirs) replaced the In-Reply-To block
	with set_thread_headers() and deleted the header with it.
	"""

	def prepare(self, add_unsubscribe_link):
		from frappe.email.doctype.email_queue.email_queue import QueueBuilder

		return QueueBuilder(
			recipients=["guard@example.com"],
			sender="admin@example.com",
			subject="Guard",
			message="body",
			reply_to="replies@example.com",
			add_unsubscribe_link=add_unsubscribe_link,
		).prepare_email_content()

	def test_list_unsubscribe_follows_reply_to(self):
		self.assertEqual(self.prepare(1).msg_root["List-Unsubscribe"], "replies@example.com")
		self.assertIsNone(self.prepare(0).msg_root["List-Unsubscribe"])
