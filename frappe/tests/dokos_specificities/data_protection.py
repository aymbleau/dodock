# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Data protection (GDPR / data retention).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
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
