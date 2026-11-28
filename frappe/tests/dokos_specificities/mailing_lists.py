# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — mailing lists (Email Group service, resolver, oppositions).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

from unittest.mock import MagicMock, patch

import frappe
from frappe.email.doctype.email_group import email_group as email_group_module
from frappe.email.doctype.email_group import email_group_service
from frappe.email.doctype.email_group.email_group_resolver import (
	get_document_memberships,
	preview_candidates,
)
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests.utils import FrappeTestCase


def make_user(prefix):
	email = f"{prefix}_{frappe.generate_hash(length=8)}@example.com"
	return frappe.get_doc(
		{"doctype": "User", "email": email, "first_name": f"Secret{frappe.generate_hash(length=6)}"}
	).insert(ignore_permissions=True)


class TestDokosResolverGenericEmailField(FrappeTestCase):
	"""@dokos: the resolver only reads a client-supplied ``generic_email_field`` if it is an
	Email field the user can read.

	The fieldname went straight into ``frappe.db.get_value``; when the value was not an email,
	the error row echoed it back as ``email``/``canonical_email``, and
	``get_document_memberships`` returned it in ``emails``. Any column of a readable document
	(permlevel-restricted ones included) could be read that way (!11281).
	"""

	def setUp(self):
		self.group = make_email_group(f"_Test Guard Resolver {frappe.generate_hash(length=8)}")
		self.user = make_user("_test_guard_resolver")

	def test_memberships_do_not_echo_a_non_email_field(self):
		result = get_document_memberships("User", self.user.name, generic_email_field="first_name")
		self.assertNotIn(self.user.first_name.casefold(), result["emails"])

	def test_preview_rejects_a_non_email_field(self):
		with self.assertRaises(frappe.PermissionError):
			preview_candidates(
				[{"reference_doctype": "User", "reference_name": self.user.name}],
				self.group.name,
				generic_email_field="first_name",
			)


class TestDokosEmailGroupImportFailsLoudly(FrappeTestCase):
	"""@dokos: an import whose synchronisation rolled back must raise.

	``synchronize_members`` rolls the whole batch back on any candidate error and returns
	normally. ``import_data`` returned 0 and ``auto_update_email_groups`` saw a success, so
	the list stopped updating without an Error Log (!11280).
	"""

	def test_rolled_back_import_raises(self):
		group = make_email_group(f"_Test Guard Rollback {frappe.generate_hash(length=8)}")
		with (
			patch.object(email_group_service, "add_member", side_effect=frappe.ValidationError("boom")),
			self.assertRaises(frappe.ValidationError),
		):
			group.import_from("User")


class TestDokosOppositionKeepsExternalOptOut(FrappeTestCase):
	"""@dokos: an opposition change must not clear an opt-out recorded elsewhere.

	``refresh_legacy_unsubscribed`` rebuilds ``unsubscribed`` from oppositions only, so a flag
	set by the member checkbox, an ERPNext Email Campaign or a Newsletter unsubscribe (no
	opposition behind it) was reset to 0 by any opposition created or revoked for the same
	address — re-subscribing the person (!11211).
	"""

	def test_opposition_on_another_list_keeps_the_flag(self):
		email = f"_test_guard_optout_{frappe.generate_hash(length=8)}@example.com"
		group = make_email_group(f"_Test Guard Opt-out {frappe.generate_hash(length=8)}")
		other = make_email_group(f"_Test Guard Other {frappe.generate_hash(length=8)}")
		email_group_service.add_members(group.name, [email])
		member = frappe.db.get_value("Email Group Member", {"email_group": group.name, "email": email})
		frappe.db.set_value("Email Group Member", member, "unsubscribed", 1)

		opposition = email_group_service.create_opposition(email, scope="List", email_group=other.name)
		self.assertTrue(frappe.db.get_value("Email Group Member", member, "unsubscribed"))

		email_group_service.revoke_opposition(opposition.name, "guard")
		self.assertTrue(frappe.db.get_value("Email Group Member", member, "unsubscribed"))


class TestDokosGlobalUnsubscribeMatch(FrappeTestCase):
	"""@dokos: a global Email Unsubscribe matches whatever its case or surrounding spaces.

	Rewritten from raw SQL to frappe.qb; this pins the normalisation it must keep.
	"""

	def test_global_unsubscribe_is_normalised(self):
		local = f"_test_guard_global_{frappe.generate_hash(length=8)}"
		frappe.get_doc(
			{
				"doctype": "Email Unsubscribe",
				"email": f" {local.upper()}@Example.com",
				"global_unsubscribe": 1,
			}
		).db_insert()
		self.assertTrue(email_group_service.has_global_email_unsubscribe(f"{local}@example.com"))


class TestDokosAddSubscribersAlreadyActive(FrappeTestCase):
	"""@dokos: re-adding an address that is already an active member is "already subscribed".

	The multi-source service reports "added" when it only attaches a new Manual source to an
	active member, so every migrated (Legacy-sourced) or imported member re-added from the
	Contact card printed "1 subscribers added" and got the welcome email again (!11211).
	The fix (4524b1427b1) had only landed on v5-dev.
	"""

	def test_active_non_manual_member_is_already_subscribed(self):
		group = make_email_group(f"_Test Guard Legacy Member {frappe.generate_hash(length=8)}")
		email = f"_test_guard_legacy_{frappe.generate_hash(length=8)}@example.com"
		member = frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": group.name,
				"email": email,
			}
		).insert(ignore_permissions=True)
		# Model a pre-migration record without creating a new Legacy source through validation.
		frappe.db.set_value(
			"Email Group Member Source",
			member.sources[0].name,
			{"origin_type": "Legacy", "origin_key": "legacy|||", "active": 1},
			update_modified=False,
		)

		frappe.clear_messages()
		with patch.object(email_group_module, "send_welcome_email") as send_welcome_email:
			email_group_module.add_subscribers(group.name, [email])

		messages = " ".join(msg.get("message", "") for msg in frappe.get_message_log())
		self.assertIn("already subscribed", messages)
		send_welcome_email.assert_not_called()


class TestDokosUnsubscribeTokenKeepsPreferenceFlow(FrappeTestCase):
	"""`frappe.email.queue.unsubscribe` takes upstream's encrypted `token` and keeps the fork's flow.

	The port of #48294 (MR !13580) took upstream's side of three conflicts in queue.py. That
	dropped the two MAILING_LIST_PREFERENCE_*_TTL constants (ImportError in the Email Group
	tests), POST on the endpoint (the preference and confirmation forms post to it) and the
	whole Email Group branch, so a mailing-list link added an Email Unsubscribe for the group
	instead of showing the preference page. The fork's `if not email` check also ran before
	the token was decrypted, so every new token link opened "invalid link".
	"""

	def setUp(self):
		frappe.local.form_dict = frappe._dict()
		self.email = f"{frappe.generate_hash(length=8)}@example.com"
		self.addCleanup(frappe.db.commit)
		self.addCleanup(frappe.db.delete, "Email Unsubscribe", {"email": self.email})

	def test_fork_constants_and_post_survive(self):
		from frappe.email import queue

		self.assertTrue(queue.MAILING_LIST_PREFERENCE_TOKEN_TTL)
		self.assertTrue(queue.MAILING_LIST_PREFERENCE_REQUEST_TTL)
		self.assertIn("POST", frappe.allowed_http_methods_for_whitelisted_func[queue.unsubscribe])

	def test_token_link_unsubscribes_the_encrypted_recipient(self):
		from frappe.email.queue import unsubscribe
		from frappe.utils.password import encrypt

		unsubscribe(doctype="User", name="Administrator", token=encrypt(self.email))
		self.assertTrue(
			frappe.db.exists(
				"Email Unsubscribe",
				{"email": self.email, "reference_doctype": "User", "reference_name": "Administrator"},
			)
		)

	def test_email_group_token_link_opens_the_preference_page(self):
		from frappe.email.queue import unsubscribe
		from frappe.utils.password import encrypt

		group = make_email_group(f"Guard {frappe.generate_hash(length=6)}")
		self.addCleanup(frappe.delete_doc, "Email Group", group.name, force=True)

		unsubscribe(doctype="Email Group", name=group.name, token=encrypt(self.email))
		self.assertEqual(frappe.local.message_title, "Email Preferences")
		self.assertFalse(frappe.db.exists("Email Unsubscribe", {"email": self.email}))


class TestDokosEmailQueueSendRechecksEmailGroup(FrappeTestCase):
	"""@dokos: EmailQueue.send() rechecks Email Group eligibility at send time.

	It resolves the audience before upstream's claim() (#48548), so that a validation error
	leaves the queue "Not Sent", and filters the recipients after it, since claim() reloads
	them. The port (!13744) dropped the whole block and mailed opposed members.
	"""

	def setUp(self):
		from frappe.email.doctype.email_group.email_group_service import add_members

		self.group = make_email_group(f"_Test Guard Queue {frappe.generate_hash(length=8)}")
		self.allowed = f"allowed.{frappe.generate_hash(length=8)}@example.com"
		self.blocked = f"blocked.{frappe.generate_hash(length=8)}@example.com"
		add_members(
			self.group.name, [self.allowed, self.blocked], origin={"origin_type": "Manual", "active": 1}
		)
		self.addCleanup(frappe.db.commit)

	def make_queue(self):
		communication = frappe.get_doc(
			{
				"doctype": "Communication",
				"communication_type": "Communication",
				"communication_medium": "Email",
				"reference_doctype": "Email Group",
				"reference_name": self.group.name,
				"sent_or_received": "Sent",
				"subject": "List message",
				"sender": "sender@example.com",
				"bcc": f"{self.allowed}, {self.blocked}",
			}
		).insert(ignore_permissions=True)
		queue = frappe.get_doc(
			{
				"doctype": "Email Queue",
				"communication": communication.name,
				"reference_doctype": "Email Group",
				"reference_name": self.group.name,
				"sender": "sender@example.com",
				"message": "Test message",
				"status": "Not Sent",
				"priority": 1,
				"recipients": [
					{"recipient": self.allowed, "status": "Not Sent"},
					{"recipient": self.blocked, "status": "Not Sent"},
				],
			}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Email Queue", queue.name, force=True)
		return queue

	def send(self, queue):
		mail_context = MagicMock()
		mail_context.__enter__.return_value = mail_context
		mail_context.email_account_doc.append_emails_to_sent_folder = False
		mail_context.build_message.return_value = "Test message"
		with patch("frappe.email.doctype.email_queue.email_queue.SendMailContext", return_value=mail_context):
			queue.send()
		return [call.args for call in mail_context.build_message.call_args_list]

	def test_opposed_member_is_not_mailed(self):
		from frappe.email.doctype.email_group.email_group_service import create_opposition

		queue = self.make_queue()
		create_opposition(self.blocked, scope="List", email_group=self.group.name)

		self.assertEqual(self.send(queue), [(self.allowed,)])

	def test_invalid_mailing_list_queue_is_not_claimed(self):
		queue = self.make_queue()
		frappe.db.set_value("Communication", queue.communication, "recipients", self.allowed)

		self.assertRaises(frappe.ValidationError, self.send, queue)
		self.assertEqual(frappe.db.get_value("Email Queue", queue.name, "status"), "Not Sent")
