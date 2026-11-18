# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Email Group (distribution lists: import, oppositions, desk dialog).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
import re
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.modules.utils import get_doc_path
from frappe.tests.utils import FrappeTestCase
from frappe.utils import scrub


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


class TestDokosEmailGroupComposerRecipientsCheck(FrappeTestCase):
	"""@dokos: ``communication.email.make`` checks mailing-list recipients before it builds anything.

	Sending from an Email Group (ca2175c93c1) must put its addresses in BCC and only to
	eligible members. ``make`` calls ``validate_email_group_recipients`` right after the
	email permission check, before ``_make`` renders the print, the attachments and the
	Communication. The port of frappe#44537 (fallback create permission, !11872) resolved
	its conflict to the upstream side and dropped the block.
	"""

	def test_make_rejects_mailing_list_addresses_outside_bcc_before_building(self):
		from frappe.core.doctype.communication import email

		group = make_email_group(f"_Test Guard Composer {frappe.generate_hash(length=8)}")
		with (
			patch.object(email, "_make", side_effect=AssertionError("_make reached")),
			self.assertRaises(frappe.ValidationError),
		):
			email.make(
				doctype="Email Group",
				name=group.name,
				recipients="member@example.com",
				content="test",
				subject="test",
				send_email=1,
			)


class TestDokosEmailGroupQueueEligibleMembers(FrappeTestCase):
	"""@dokos: ``QueueBuilder`` drops Email Group recipients that are not eligible members.

	A mailing-list send (ca2175c93c1) only reaches the addresses ``get_copy_addresses_data``
	returns for the group. The port of frappe#47921 (!13274) resolved its conflict to the
	upstream side and dropped the filter, so every recipient got the email.
	"""

	def test_non_member_is_filtered_out_of_an_email_group_send(self):
		from frappe.email.doctype.email_group import email_group
		from frappe.email.doctype.email_queue.email_queue import QueueBuilder

		group = make_email_group(f"_Test Guard Queue {frappe.generate_hash(length=8)}")
		builder = QueueBuilder(
			recipients=["member@example.com", "outsider@example.com"],
			sender="admin@example.com",
			subject="test",
			message="test",
			reference_doctype="Email Group",
			reference_name=group.name,
		)
		with patch.object(
			email_group, "get_copy_addresses_data", return_value={"emails": ["member@example.com"]}
		):
			self.assertEqual(builder.final_recipients(), ["member@example.com"])
