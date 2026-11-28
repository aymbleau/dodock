# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Email Group (distribution lists: import, oppositions, desk dialog).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
import re
from pathlib import Path
from unittest.mock import MagicMock, patch  # @dokos

import frappe
from frappe import scrub
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.modules.utils import get_doc_path
from frappe.tests import IntegrationTestCase
from frappe.tests.utils import FrappeTestCase


# @dokos
class TestDokosEmailGroupSourcesDisplay(FrappeTestCase):
	"""@dokos: dynamic mailing lists keep their sources table in the settings tab.

	The form mounts SourcesTable in ``import_sources_display``; dropping this HTML field
	prevents the table from appearing. The legacy import fields must remain hidden while
	their stored values are retained for migration.
	"""

	def test_sources_display_and_legacy_fields(self):
		path = Path(frappe.get_app_path("frappe", "email", "doctype", "email_group", "email_group.json"))
		definition = json.loads(path.read_text())
		fields = {field["fieldname"]: field for field in definition["fields"]}
		self.assertIn("import_sources_display", definition["field_order"])
		order = definition["field_order"]
		self.assertLess(order.index("settings_tab"), order.index("import_sources_display"))
		self.assertLess(order.index("import_sources_display"), order.index("synchronization_tab"))
		self.assertEqual(fields["import_sources_display"]["fieldtype"], "HTML")
		self.assertEqual(
			fields["import_sources_display"]["depends_on"],
			"eval:doc.membership_mode === 'Dynamic' && !doc.__islocal",
		)
		self.assertTrue(fields["import_doctype"]["hidden"])
		self.assertTrue(fields["import_filters_display"]["hidden"])


# @dokos
class TestDokosEmailGroupSendingPreferences(IntegrationTestCase):
	"""Keep the mailing-list sending preferences and their per-message tracking choice."""

	# @dokos
	def test_preferences_are_available_in_settings(self):
		path = Path(frappe.get_app_path("frappe", "email", "doctype", "email_group", "email_group.json"))
		definition = json.loads(path.read_text())
		fields = {field["fieldname"]: field for field in definition["fields"]}
		order = definition["field_order"]
		for fieldname in ("track_opens_by_default", "preferred_email_account"):
			self.assertLess(order.index("settings_tab"), order.index(fieldname))
			self.assertLess(order.index(fieldname), order.index("synchronization_tab"))
		self.assertEqual(fields["track_opens_by_default"]["default"], "0")
		self.assertEqual(fields["preferred_email_account"]["options"], "Email Account")

	# @dokos
	def test_communication_keeps_per_message_tracking_field(self):
		path = Path(frappe.get_app_path("frappe", "core", "doctype", "communication", "communication.json"))
		definition = json.loads(path.read_text())
		fields = {field["fieldname"]: field for field in definition["fields"]}
		self.assertIn("mailing_list_open_tracking", definition["field_order"])
		field = fields["mailing_list_open_tracking"]
		self.assertEqual(field["fieldtype"], "Select")
		self.assertEqual(field["default"], "Default")
		self.assertEqual(field["options"], "Default\nEnabled\nDisabled")
		self.assertTrue(field["hidden"])
		self.assertTrue(field["read_only"])

	# @dokos
	def test_send_preserves_choice_and_defaults_to_disabled(self):
		from frappe.core.doctype.communication import email
		from frappe.email.doctype.email_group import email_group as email_group_module

		with (
			patch.object(frappe.permissions, "is_system_user", return_value=True),
			patch.object(frappe, "has_permission"),
			patch.object(frappe.db, "get_value"),
			patch.object(email_group_module, "validate_email_group_recipients"),
			patch.object(email, "_make") as make,
		):
			for value, expected in ((None, 0), (0, 0), (1, 1)):
				email.make(doctype="Email Group", name="test-list", send_email=1, track_email_opens=value)
				self.assertEqual(make.call_args.kwargs["track_email_opens"], expected)

	# @dokos
	def test_queued_email_keeps_its_tracking_choice(self):
		from frappe.email.doctype.email_queue.email_queue import SendMailContext

		context = object.__new__(SendMailContext)
		context.queue_doc = frappe._dict(reference_doctype="Email Group", communication="test-message")
		context.email_account_doc = frappe._dict(track_email_status=1)
		with patch.object(frappe.db, "get_value") as get_value:
			get_value.return_value = "Disabled"
			self.assertEqual(context.get_tracker_str("person@example.com"), "")
			context.email_account_doc.track_email_status = 0
			get_value.return_value = "Enabled"
			self.assertIn("mark_email_as_seen", context.get_tracker_str("person@example.com"))
			get_value.return_value = "Default"
			self.assertEqual(context.get_tracker_str("person@example.com"), "")


# @dokos
class TestDokosEmailGroupNatureLock(IntegrationTestCase):
	"""A list cannot change nature after an email has been queued."""

	# @dokos
	def test_nature_lock_field_is_protected(self):
		path = Path(frappe.get_app_path("frappe", "email", "doctype", "email_group", "email_group.json"))
		definition = json.loads(path.read_text())
		fields = {field["fieldname"]: field for field in definition["fields"]}
		self.assertIn("nature_locked", definition["field_order"])
		field = fields["nature_locked"]
		self.assertEqual(field["fieldtype"], "Check")
		self.assertEqual(field["default"], "0")
		self.assertTrue(field["hidden"])
		self.assertTrue(field["read_only"])

	# @dokos
	def test_existing_queue_locks_nature_and_empty_queue_does_not(self):
		from frappe.email.doctype.email_group.email_group import EmailGroup

		group = frappe._dict(name="test-list", nature_locked=0)
		with patch.object(frappe.db, "exists", return_value=False):
			self.assertFalse(EmailGroup.has_been_used(group))
		with patch.object(frappe.db, "exists", return_value=True):
			self.assertTrue(EmailGroup.has_been_used(group))
		group.nature_locked = 1
		with patch.object(frappe.db, "exists", return_value=False):
			self.assertTrue(EmailGroup.has_been_used(group))

	# @dokos
	def test_locked_nature_cannot_be_changed_or_cleared(self):
		from frappe.email.doctype.email_group.email_group import EmailGroup

		previous = MagicMock(email_group_type="Marketing", nature_locked=1)
		previous.has_been_used.return_value = True
		group = MagicMock(name="test-list", email_group_type="Service", nature_locked=0)
		group.name = "test-list"
		group.get_doc_before_save.return_value = previous
		with patch.object(frappe.db, "get_value"):
			with self.assertRaises(frappe.ValidationError):
				EmailGroup.validate_nature_lock(group)
			group.email_group_type = "Marketing"
			EmailGroup.validate_nature_lock(group)
			self.assertTrue(group.nature_locked)
			previous.nature_locked = 0
			previous.has_been_used.return_value = False
			group.email_group_type = "Service"
			EmailGroup.validate_nature_lock(group)
			self.assertFalse(group.nature_locked)


class TestDokosEmailGroupImportSource(FrappeTestCase):
	"""@dokos: ``EmailGroup.import_data`` must keep two behaviours of the pre-resolver import.

	The dokos#721 refactor (MR !11402) moved the import onto ``resolve_candidates`` and
	silently dropped both:

	- an import doctype that can never yield an address (no Email field, no contact
	  discovery) raised "No Email field found"; afterwards it imported nothing without a
	  word, so ``auto_update_email_groups`` never logged the broken group;
	- the source record's own ``unsubscribed`` flag was passed to ``synchronize_members``,
	  which turns it into a List opposition; afterwards an opted-out record came back as
	  a plain active member.
	"""

	def test_import_from_doctype_without_email_source_raises(self):
		group = make_email_group(f"_Test Guard No Source {frappe.generate_hash(length=8)}")
		with self.assertRaises(frappe.ValidationError):
			group.import_from("Note")

	def test_unsubscribed_source_record_gets_a_list_opposition(self):
		email = f"_test_guard_unsub_{frappe.generate_hash(length=8)}@example.com"
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Guard", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.db_set("unsubscribed", 1)
		group = make_email_group(f"_Test Guard Unsubscribed {frappe.generate_hash(length=8)}")

		group.import_from("User", json.dumps([["User", "name", "=", user.name]]))

		self.assertTrue(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{"email_group": group.name, "scope": "List", "status": "Active", "email": email},
			)
		)


class TestDokosEmailGroupUnsubscribeActiveKey(FrappeTestCase):
	"""@dokos: ``Email Group Unsubscribe.active_key`` carries the DB unique index.

	It is the only thing enforcing "one active opposition per target": ``create_opposition``
	looks it up, but concurrent writers and direct inserts rely on the index. The dokos#721
	re-export of the DocType JSON (MR !11402) dropped ``"unique": 1``.
	"""

	def test_active_key_is_unique(self):
		field = frappe.get_meta("Email Group Unsubscribe").get_field("active_key")
		self.assertTrue(field.unique)


class TestDokosEmailGroupDialogLinks(FrappeTestCase):
	"""@dokos: desk email-group dialogs must not link to a DocType that no longer exists.

	dokos#721 turned Email Group Type / Email Legal Basis into Select values and deleted
	both DocTypes, but the "Create a distribution list" dialog kept ``fieldtype: "Link"``
	to them, so creating a list from a document failed. Every ``Link`` option in these
	bundles must still name a DocType that ships its JSON — a DB row alone is not enough,
	since a migrate never drops DocTypes deleted from the code.
	"""

	LINK_RE = re.compile(r'fieldtype:\s*"Link",\s*options:\s*"([^"]+)"')

	def test_dialog_link_options_exist(self):
		root = Path(frappe.get_app_path("frappe", "public", "js", "frappe", "email"))
		files = list(root.rglob("*.js"))
		self.assertTrue(files)
		for path in files:
			for doctype in self.LINK_RE.findall(path.read_text()):
				with self.subTest(file=path.name, doctype=doctype):
					self.assertTrue(self._ships(doctype))

	@staticmethod
	def _ships(doctype):
		row = frappe.db.get_value("DocType", doctype, ["module", "custom"], as_dict=True)
		if not row:
			return False
		if row.custom:
			return True
		return Path(get_doc_path(row.module, "DocType", doctype), f"{scrub(doctype)}.json").exists()


class TestDokosEmailGroupOppositionTargetPermission(FrappeTestCase):
	"""@dokos: an opposition needs write access on every Email Group its scope covers.

	``check_opposition_target_permission`` checked the "Type" scope against ``email_group``,
	which is always empty for that scope, so it only asked for write on *some* Email Group.
	A manager restricted by User Permissions to one group could then block a whole type, and
	"All Email Groups" (and any Desk or REST insert, which skips the service) had no target
	check at all. The check now lives in the controller too.
	"""

	RESTRICTED = "_test_guard_restricted_manager@example.com"
	MANAGER = "_test_guard_manager@example.com"

	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		suffix = frappe.generate_hash(length=8)
		self.own_group = make_email_group(f"_Test Guard Own {suffix}")
		self.other_group = make_email_group(f"_Test Guard Other {suffix}")
		for email in (self.RESTRICTED, self.MANAGER):
			self._make_manager(email)
		frappe.permissions.clear_user_permissions_for_doctype("Email Group", self.RESTRICTED)
		# Two allowed groups: with only one, it becomes the user's default email_group and
		# the Type/All scope validation rejects the record before any permission check.
		for group in (self.own_group, make_email_group(f"_Test Guard Own 2 {suffix}")):
			frappe.permissions.add_user_permission("Email Group", group.name, self.RESTRICTED)

	def test_restricted_manager_cannot_block_groups_they_cannot_write(self):
		from frappe.email.doctype.email_group.email_group_service import create_opposition

		frappe.set_user(self.RESTRICTED)
		for target in ({"scope": "Type", "email_group_type": "Marketing"}, {"scope": "All Email Groups"}):
			with self.subTest(target=target):
				with self.assertRaises(frappe.PermissionError):
					create_opposition(self._email(), **target)
				with self.assertRaises(frappe.PermissionError):
					self._opposition(target).insert()

	def test_managers_keep_access_to_the_groups_they_can_write(self):
		frappe.set_user(self.RESTRICTED)
		self._opposition({"scope": "List", "email_group": self.own_group.name}).insert()

		frappe.set_user(self.MANAGER)
		for target in (
			{"scope": "List", "email_group": self.other_group.name},
			{"scope": "Type", "email_group_type": "Marketing"},
			{"scope": "All Email Groups"},
		):
			with self.subTest(target=target):
				self._opposition(target).insert()

	def _opposition(self, target):
		return frappe.get_doc(
			{"doctype": "Email Group Unsubscribe", "email": self._email(), "status": "Active", **target}
		)

	@staticmethod
	def _email():
		return f"_test_guard_opposition_{frappe.generate_hash(length=8)}@example.com"

	@staticmethod
	def _make_manager(email):
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{"doctype": "User", "email": email, "first_name": "Guard", "send_welcome_email": 0}
			).insert(ignore_permissions=True)
		frappe.get_doc("User", email).add_roles("Newsletter Manager")


class TestDokosEmailGroupComposerRecipients(FrappeTestCase):
	"""@dokos: ``communication.email.make`` checks mailing-list recipients before sending.

	A mail sent from an Email Group must put the list addresses in BCC, and only addresses
	still eligible. ``make`` runs ``validate_email_group_recipients`` before ``_make``, so
	nothing is created or queued for a bad recipient set. The port of upstream #44558
	(MR !11878) replaced this block with upstream's ``else:`` permission fallback.
	"""

	def test_make_rejects_mailing_list_addresses_outside_bcc(self):
		from frappe.core.doctype.communication.email import make
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"_Test Guard Composer {frappe.generate_hash(length=8)}")
		email = f"_test_guard_composer_{frappe.generate_hash(length=8)}@example.com"
		add_members(group.name, [email], origin={"origin_type": "Manual", "active": 1})
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"_test_guard_composer_manager_{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Guard",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager", "Desk User")

		frappe.set_user(manager.name)
		self.addCleanup(frappe.set_user, "Administrator")
		with patch("frappe.core.doctype.communication.email._make") as _make:
			with self.assertRaises(frappe.ValidationError):
				make(doctype="Email Group", name=group.name, send_email=1, recipients=email)
			_make.assert_not_called()


class TestDokosContactCommunicationPreferences(FrappeTestCase):
	"""Guard the Contact form integration for mailing-list communication preferences."""

	def test_contact_communication_preferences_keep_their_integration(self):
		from frappe.contacts.doctype.contact import contact as contact_module

		app_path = Path(frappe.get_app_path("frappe"))
		contact_dir = app_path / "contacts/doctype/contact"
		contact_js = (contact_dir / "contact.js").read_text(encoding="utf-8")
		fields = {
			field["fieldname"]: field
			for field in json.loads((contact_dir / "contact.json").read_text(encoding="utf-8"))["fields"]
		}
		for name, fieldtype in (("email_groups_section", "Section Break"), ("email_groups_html", "HTML")):
			self.assertEqual(
				fields.get(name, {}).get("fieldtype"),
				fieldtype,
				f"@dokos: Contact requires {name} as {fieldtype} to display communication preferences.",
			)
		for name in ("get_communication_preferences", "set_commercial_opposition"):
			method = getattr(contact_module, name, None)
			self.assertTrue(callable(method), f"@dokos: Contact is missing the {name} endpoint.")
			self.assertIn(
				method, frappe.whitelisted, f"@dokos: Contact.{name} must be callable from the form."
			)
			self.assertIn(name, contact_js, f"@dokos: the Contact form must call {name}.")


class TestDokosEmailGroupUnsubscribeEndpoint(FrappeTestCase):
	"""@dokos: frappe.email.queue.unsubscribe sends an Email Group link to the mailing-list
	preference pages (List/Marketing oppositions), accepts POST from their forms, and keeps
	the TTL constants the preference links import.

	The port of frappe#48305 (dokos/dodock!13559, -Xtheirs) deleted the Email Group branch,
	the constants and methods=["GET", "POST"]: a newsletter link then wrote a plain
	Email Unsubscribe on the group. Its encrypted `token` must be decoded before that branch.

	The preference and confirmation links the fork builds carry the address encrypted too,
	and the POST check verifies the signed token (encryption is randomised).
	"""

	def setUp(self):
		previous_form_dict = frappe.local.form_dict
		previous_request = getattr(frappe.local, "request", None)
		self.addCleanup(setattr, frappe.local, "form_dict", previous_form_dict)
		self.addCleanup(setattr, frappe.local, "request", previous_request)
		self.group = make_email_group(f"Guard unsubscribe {frappe.generate_hash(length=8)}")
		self.email = f"guard.{frappe.generate_hash(length=8)}@example.com"

	def call(self, method, action=None):
		from frappe.email.queue import UNSUBSCRIBE_METHOD, get_unsubcribed_url, unsubscribe
		from frappe.utils.password import encrypt

		url = get_unsubcribed_url("Email Group", self.group.name, self.email, UNSUBSCRIBE_METHOD, None)
		self.assertNotIn("guard.", url)
		frappe.local.form_dict = frappe._dict(action=action) if action else frappe._dict()
		frappe.local.request = frappe._dict(method=method)
		unsubscribe("Email Group", self.group.name, token=encrypt(self.email))

	def test_token_link_opens_preferences(self):
		with patch("frappe.email.queue.return_mailing_list_preferences") as preferences:
			self.call("GET")
		preferences.assert_called_once_with(self.email, self.group.name)
		self.assertFalse(frappe.db.exists("Email Unsubscribe", {"email": self.email}))

	def test_confirmed_post_creates_list_opposition(self):
		with patch.object(frappe.db, "commit"):
			self.call("POST", action="confirm-list")
		self.assertTrue(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{"canonical_email": self.email, "scope": "List", "email_group": self.group.name},
			)
		)

	def test_endpoint_contract(self):
		from frappe.email import queue

		self.assertIn("POST", frappe.allowed_http_methods_for_whitelisted_func[queue.unsubscribe])
		self.assertEqual(queue.MAILING_LIST_PREFERENCE_TOKEN_TTL, 1800)
		self.assertEqual(queue.MAILING_LIST_PREFERENCE_REQUEST_TTL, 300)

	def test_preference_links_hide_the_address(self):
		from urllib.parse import parse_qs, urlparse

		from frappe.email.queue import (
			return_mailing_list_confirmation,
			return_mailing_list_preferences,
			verify_mailing_list_confirmation,
		)

		with patch("frappe.respond_as_web_page") as page:
			return_mailing_list_preferences(self.email, self.group.name)
			return_mailing_list_confirmation(self.email, self.group.name, "list")
		urls = [
			url.replace("&amp;", "&")
			for call in page.call_args_list
			for url in re.findall(r'(?:href|action)="([^"]+)"', call.args[1])
		]
		self.assertEqual(len(urls), 3)
		for url in urls:
			self.assertNotIn("guard.", url)
			self.assertIn("token=", url)

		query = urlparse(urls[-1]).query
		args = frappe._dict({key: values[0] for key, values in parse_qs(query).items()})
		frappe.local.request = frappe._dict(query_string=query.encode(), args=args)
		self.assertTrue(verify_mailing_list_confirmation("Email Group", self.group.name, self.email))
		frappe.local.request = frappe._dict(
			query_string=query.replace("confirm-list", "confirm-marketing").encode(),
			args=frappe._dict(args, action="confirm-marketing"),
		)
		self.assertFalse(verify_mailing_list_confirmation("Email Group", self.group.name, self.email))


class TestDokosEmailQueueMailingListEligibility(FrappeTestCase):
	"""@dokos: ``EmailQueue.send()`` sends a mailing list email only to the addresses that are
	still eligible when it runs, and marks the queue "Sent" when none is left.

	The frappe#48557 backport (!13748, -Xtheirs) replaced this block with the new
	``claim()`` call. The eligibility check runs before the claim, so a refused send stays
	"Not Sent"; the filter runs after it, because the claim reloads the recipients.
	"""

	def setUp(self):
		self.group = make_email_group(f"_Test Guard Queue {frappe.generate_hash(length=8)}")
		self.allowed = f"allowed.{frappe.generate_hash(length=8)}@example.com"
		self.blocked = f"blocked.{frappe.generate_hash(length=8)}@example.com"
		self.queue = frappe.get_doc(
			{
				"doctype": "Email Queue",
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
		self.addCleanup(frappe.db.commit)
		self.addCleanup(frappe.delete_doc, "Email Queue", self.queue.name, force=True)

	def send(self, eligible):
		mail_context = MagicMock()
		mail_context.__enter__.return_value = mail_context
		mail_context.build_message.return_value = "Test message"
		with (
			patch.object(type(self.queue), "get_current_email_group_recipients", **eligible),
			patch("frappe.email.doctype.email_queue.email_queue.SendMailContext", return_value=mail_context),
			patch(
				"frappe.email.doctype.email_queue.email_queue.notify_email_group_delivery_result"
			) as notify,
		):
			self.queue.send(force_send=True)
		return mail_context, notify

	def test_send_skips_addresses_no_longer_eligible(self):
		mail_context, _notify = self.send({"return_value": {self.allowed}})
		self.assertEqual([call.args for call in mail_context.build_message.call_args_list], [(self.allowed,)])

	def test_queue_is_sent_when_no_address_is_eligible(self):
		mail_context, notify = self.send({"return_value": set()})
		mail_context.build_message.assert_not_called()
		notify.assert_called_once()
		self.assertEqual(frappe.db.get_value("Email Queue", self.queue.name, "status"), "Sent")

	def test_refused_send_leaves_queue_not_sent(self):
		with self.assertRaises(frappe.ValidationError):
			self.send({"side_effect": frappe.ValidationError})
		self.assertEqual(frappe.db.get_value("Email Queue", self.queue.name, "status"), "Not Sent")
