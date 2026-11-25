# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Data protection (GDPR / data retention).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
from datetime import date
from pathlib import Path
from typing import ClassVar

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosAddressPIIFields(FrappeTestCase):
	"""@dokos: personal fields on the Address DocType keep is_personal_identification_data.

	The Data Retention Policies feature (origin 731e76a5f4) flags personal-data fields with
	``is_personal_identification_data`` so DataRetentionPolicy.get_pii_fields() can anonymize
	them when a retention period elapses (GDPR — FR market). ``address_title`` carried the
	flag like every other personal field (address_line1/2, city, county, state, pincode,
	email_id, phone, fax, map_location).

	The quick-entry/mandatory port (#40149, fix: show address title requirement) re-imported
	address.json and silently dropped the flag from ``address_title`` while adding
	``allow_in_quick_entry`` / ``mandatory_depends_on``. DocType JSON carries no ``@dokos``
	marker, so nothing flagged the loss: the address title would no longer be anonymized,
	leaking personal data past its retention period. This guard reads the JSON on disk and
	fails if any personal Address field loses the flag.
	"""

	# Personal-data fields that must stay flagged for the retention/anonymization policy.
	_PII_FIELDS: ClassVar[set[str]] = {
		"address_title",
		"address_line1",
		"address_line2",
		"city",
		"county",
		"state",
		"pincode",
		"email_id",
		"phone",
		"fax",
		"map_location",
	}

	def test_personal_address_fields_keep_pii_flag(self):
		path = Path(frappe.get_app_path("frappe")) / "contacts/doctype/address/address.json"
		schema = json.loads(path.read_text(encoding="utf-8"))
		flagged = {f["fieldname"] for f in schema["fields"] if f.get("is_personal_identification_data")}
		missing = self._PII_FIELDS - flagged
		self.assertFalse(
			missing,
			f"@dokos: these Address personal-data fields lost is_personal_identification_data: "
			f"{sorted(missing)}. DataRetentionPolicy.get_pii_fields() will no longer anonymize "
			"them (GDPR leak). Re-add the flag — a DocType JSON re-import dropped it (origin "
			"731e76a5f4, data retention policies).",
		)


class TestDokosPIIFieldManifest(FrappeTestCase):
	"""@dokos: every DocType JSON keeps the is_personal_identification_data flags it ships.

	``is_personal_identification_data`` is a fork-only DocField property (origin 731e76a5f4,
	data retention policies), so no upstream JSON carries it. A port that adds its own
	property to the same fields is generated against upstream's copy and lands *on* the
	fork's line instead of next to it: #43800 (default import template fields) replaced the
	flag with ``in_import_template`` on eleven Address, Contact and User fields — both keys
	sort next to each other, so the diff reads like a rename. Nothing fails; the fields just
	stop being anonymized when their retention period elapses.

	TestDokosAddressPIIFields names one file, and #43800 hit two it does not name. This
	manifest pins every flagged field in the tree. A new flag does not need an entry here,
	but a removal does: delete the entry in the same commit, with the reason.
	"""

	_MANIFEST: ClassVar[dict[str, set[str]]] = {
		"contacts/doctype/address/address.json": {
			"address_line1",
			"address_line2",
			"address_title",
			"city",
			"county",
			"email_id",
			"fax",
			"map_location",
			"phone",
			"pincode",
			"state",
		},
		"contacts/doctype/contact/contact.json": {
			"department",
			"designation",
			"email_id",
			"first_name",
			"full_name",
			"gender",
			"last_name",
			"middle_name",
			"mobile_no",
			"phone",
			"salutation",
			"user",
		},
		"contacts/doctype/contact_email/contact_email.json": {"email_id"},
		"contacts/doctype/contact_phone/contact_phone.json": {"phone"},
		"core/doctype/access_log/access_log.json": {"user"},
		"core/doctype/activity_log/activity_log.json": {"content", "full_name", "subject", "user"},
		"core/doctype/comment/comment.json": {"comment_by", "comment_email", "ip_address"},
		"core/doctype/communication/communication.json": {
			"content",
			"phone_no",
			"sender",
			"sender_full_name",
		},
		"core/doctype/user/user.json": {
			"bio",
			"birth_date",
			"email",
			"first_name",
			"full_name",
			"gender",
			"interest",
			"last_name",
			"location",
			"middle_name",
			"mobile_no",
			"phone",
			"website",
		},
		"core/doctype/user_email/user_email.json": {"email_id"},
		"email/doctype/email_group_member/email_group_member.json": {"email"},
		"email/doctype/email_group_unsubscribe/email_group_unsubscribe.json": {
			"canonical_email",
			"email",
		},
		"email/doctype/email_unsubscribe/email_unsubscribe.json": {"email"},
		"website/doctype/personal_data_deletion_request/personal_data_deletion_request.json": {"email"},
	}

	def test_flagged_fields_keep_pii_flag(self):
		app_path = Path(frappe.get_app_path("frappe"))
		missing = {}
		for relative_path, expected in self._MANIFEST.items():
			schema = json.loads((app_path / relative_path).read_text(encoding="utf-8"))
			flagged = {f["fieldname"] for f in schema["fields"] if f.get("is_personal_identification_data")}
			if expected - flagged:
				missing[relative_path] = sorted(expected - flagged)
		self.assertFalse(
			missing,
			f"@dokos: these fields lost is_personal_identification_data: {missing}. "
			"DataRetentionPolicy.get_pii_fields() will no longer anonymize them (GDPR leak). "
			"Re-add the flag next to whatever property the port added (origin 731e76a5f4).",
		)


class TestDokosDocFieldDataRetentionSchema(FrappeTestCase):
	"""@dokos: the DocField schema itself keeps the Data Retention fields.

	The Data Retention Policies feature (origin 731e76a5f4) adds two fork-only fields to
	the DocField DocType: the ``data_retention_section`` Section Break and the
	``is_personal_identification_data`` Check that DataRetentionPolicy.get_pii_fields()
	reads to know which columns to anonymize. DocType JSON carries no ``@dokos`` marker,
	so the Attachment Gallery port #40781 re-imported docfield.json from upstream and
	deleted both field *definitions* while leaving them in ``field_order`` — a broken
	schema, and after migrate the tabDocField column (and every stored flag) is dropped:
	no field would ever be anonymized again. This guard reads the JSON on disk and fails
	if either definition disappears or ``field_order`` references a missing field.
	"""

	def _schema(self):
		path = Path(frappe.get_app_path("frappe")) / "core/doctype/docfield/docfield.json"
		return json.loads(path.read_text(encoding="utf-8"))

	def test_data_retention_fields_defined(self):
		schema = self._schema()
		fields = {f["fieldname"]: f for f in schema["fields"]}
		for fieldname in ("data_retention_section", "is_personal_identification_data"):
			self.assertIn(
				fieldname,
				fields,
				f"@dokos: DocField lost its '{fieldname}' field definition (origin 731e76a5f4, "
				"data retention policies). A DocType JSON re-import clobbered it — restore the "
				"definition or DataRetentionPolicy.get_pii_fields() can never anonymize anything.",
			)
		self.assertEqual(fields["is_personal_identification_data"]["fieldtype"], "Check")

	def test_field_order_has_no_orphans(self):
		schema = self._schema()
		defined = {f["fieldname"] for f in schema["fields"]}
		orphans = [f for f in schema.get("field_order", []) if f not in defined]
		self.assertFalse(
			orphans,
			f"@dokos: docfield.json field_order references fields with no definition: {orphans}. "
			"A partial JSON re-import removed the definitions but kept the ordering entries.",
		)


class TestDokosUserRetentionNoticeArgs(FrappeTestCase):
	"""@dokos: UserRetentionHandler keeps the names its inactive-account notice needs.

	The handler is fork-only code at the end of personal_data_deletion_request.py, a file that
	also exists upstream. It builds the notice with ``get_url`` and ``format_date``, two imports
	the fork adds to the upstream ``from frappe.utils import (...)`` block. The frappe#47929 port
	(!13295) resolved a conflict on that block to the upstream side and dropped ``get_url``: the
	module still imports, and the daily retention job raises NameError when it warns a user.
	"""

	def test_notice_args_resolve(self):
		from frappe.utils import format_date, get_url
		from frappe.website.doctype.personal_data_deletion_request.personal_data_deletion_request import (
			UserRetentionHandler,
		)

		handler = object.__new__(UserRetentionHandler)
		action_date = date(2030, 1, 15)
		args = handler.get_notice_args(frappe._dict(email="retention_notice@example.com"), action_date)

		self.assertEqual(
			args,
			{
				"email": "retention_notice@example.com",
				"host_name": get_url(),
				"deletion_date": format_date(action_date),
				"login_url": get_url("/login"),
			},
		)


class TestDokosDataRetentionHandlersResolve(FrappeTestCase):
	"""@dokos: every class named in the data_retention_handlers hook exists.

	The handlers are fork-only classes that live in files shared with upstream, such as
	UserRetentionHandler at the end of personal_data_deletion_request.py. The frappe#48299
	port (!13585) resolved a conflict on that file to the upstream side and deleted the
	class, while hooks.py still names it: the daily retention job for User raised
	AttributeError in frappe.get_attr.
	"""

	def test_handlers_resolve(self):
		from frappe.core.doctype.data_retention_policy.data_retention_policy import DataRetentionHandler

		handlers = frappe.get_hooks("data_retention_handlers")
		self.assertIn("User", handlers)
		for doctype, paths in handlers.items():
			for path in paths:
				with self.subTest(doctype=doctype, path=path):
					self.assertTrue(issubclass(frappe.get_attr(path), DataRetentionHandler))
