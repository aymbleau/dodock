# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — fork-only fieldtypes (Block Editor).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
from pathlib import Path
from typing import ClassVar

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
