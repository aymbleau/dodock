# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — fork-only fieldtypes (Block Editor).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
from pathlib import Path
from typing import ClassVar
from unittest.mock import patch

import frappe
from frappe.model import data_fieldtypes
from frappe.tests.utils import FrappeTestCase


class TestDokosBlockEditorFieldtype(FrappeTestCase):
	"""@dokos: "Block Editor" is a fork-only fieldtype and must stay selectable.

	Dodock ships a Block Editor control that upstream frappe does not have, so every
	upstream re-import of a fieldtype list silently removes it. The Attachment Gallery
	port #40781 replaced the ``fieldtype`` Select options of DocField, Custom Field and
	Customize Form Field with upstream's list (adding "Attachment Gallery"), dropping
	"Block Editor" from all three: the type disappears from every field-type picker, and
	the next typing regeneration would drop it from the DF.Literal blocks too. The Python
	``data_fieldtypes`` tuple and model.js kept it (``// @dokos`` marker), which is exactly
	the split this guard pins down: the JSON options must stay in sync with the model.

	The Ignore Versioning port #42624 replaced ``get_diff``'s ``blacklisted_fields`` with
	upstream's list, dropping "Block Editor": its JSON would then go through the formatter
	before being compared and stored in the Version log, instead of staying raw like the
	other editors' content.
	"""

	_SCHEMAS: ClassVar[tuple[str, ...]] = (
		"core/doctype/docfield/docfield.json",
		"custom/doctype/custom_field/custom_field.json",
		"custom/doctype/customize_form_field/customize_form_field.json",
	)

	def test_block_editor_in_model_fieldtypes(self):
		self.assertIn(
			"Block Editor",
			data_fieldtypes,
			"@dokos: 'Block Editor' left frappe.model.data_fieldtypes — the fork control "
			"would no longer be treated as a value-bearing fieldtype.",
		)

	def test_block_editor_values_are_versioned_raw(self):
		from frappe.core.doctype.version.version import get_diff
		from frappe.model.base_document import BaseDocument

		df = frappe.get_meta("Note").get_field("content")
		self.addCleanup(setattr, df, "fieldtype", df.fieldtype)
		df.fieldtype = "Block Editor"

		old = frappe.get_doc({"doctype": "Note", "title": "Block Editor guard", "content": "{}"})
		new = frappe.get_doc({"doctype": "Note", "title": "Block Editor guard", "content": '{"blocks": []}'})

		# a sentinel formatter makes "was get_formatted called?" visible in the diff
		with patch.object(BaseDocument, "get_formatted", return_value="<formatted>"):
			diff = get_diff(old, new)

		# formatted, both sides collapse to the sentinel and the change disappears entirely
		self.assertEqual(
			[list(row) for row in (diff.changed if diff else []) if row[0] == "content"],
			[["content", "{}", '{"blocks": []}']],
			"@dokos: 'Block Editor' left get_diff's blacklisted_fields — its JSON is run "
			"through the formatter before being compared and stored in the Version log.",
		)

	def test_block_editor_has_a_column_type_on_every_database(self):
		from frappe.database.mariadb.database import MariaDBDatabase
		from frappe.database.postgres.database import PostgresDatabase

		for database in (MariaDBDatabase, PostgresDatabase):
			db = database.__new__(database)
			db.setup_type_map()
			self.assertEqual(
				db.type_map.get("Block Editor"),
				("json", ""),
				f"@dokos: 'Block Editor' left {database.__name__}.type_map — a Block Editor "
				"field gets no column and its content is not saved.",
			)
