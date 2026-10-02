# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Email Group (distribution lists: import, oppositions, desk dialog).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
import re
from pathlib import Path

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
