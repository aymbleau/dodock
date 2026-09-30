# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — translations.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

from pathlib import Path
from typing import ClassVar
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosFieldtypeCheckTranslatedAsCheckbox(FrappeTestCase):
	"""@dokos: the ``Check`` fieldtype reads "Case à cocher" in French, not "Chèque" (dodock#112).

	The Select control translates each option in the context of the field's parent DocType
	(``df.context || df.parent || doctype`` in ``controls/select.js``). ``Check`` only has a
	fieldtype meaning, so every DocType whose Select lists fieldtypes needs a contextual entry in
	``frappe/contextual_translations.py`` and ``fr.po``. Without one, the lookup falls back to the
	context-free ``Check``, which ERPNext's French catalog translates as "Chèque". That is what
	Customize Form showed, since only ``DocField`` was covered.

	A ``.pot`` regeneration or an upstream port of ``contextual_translations.py`` / ``fr.po`` drops
	these entries silently. When a new DocType starts listing fieldtypes, add it here too.
	"""

	FIELDTYPE_CONTEXTS: ClassVar[tuple[str, ...]] = (
		"DocField",
		"Custom Field",
		"Customize Form Field",
		"Report Column",
		"Report Filter",
		"Web Form Field",
		"Web Template Field",
	)

	def test_every_fieldtype_context_is_extracted(self):
		import ast

		source = Path(frappe.get_app_path("frappe", "contextual_translations.py"))
		extracted = {
			keyword.value.value
			for node in ast.walk(ast.parse(source.read_text(encoding="utf-8")))
			if isinstance(node, ast.Call)
			and getattr(node.func, "id", None) == "_"
			and node.args
			and getattr(node.args[0], "value", None) == "Check"
			for keyword in node.keywords
			if keyword.arg == "context"
		}
		self.assertFalse(
			set(self.FIELDTYPE_CONTEXTS) - extracted,
			"@dokos: contextual_translations.py lost a `_('Check', context=...)` entry; that "
			"fieldtype select falls back to ERPNext's 'Chèque'.",
		)

	def test_every_fieldtype_context_is_translated_in_french(self):
		from babel.messages.pofile import read_po

		po_path = Path(frappe.get_app_path("frappe", "locale", "fr.po"))
		with po_path.open("rb") as fileobj:
			catalog = read_po(fileobj)

		wrong = {
			context: getattr(catalog.get("Check", context=context), "string", None)
			for context in self.FIELDTYPE_CONTEXTS
			if getattr(catalog.get("Check", context=context), "string", None) != "Case à cocher"
		}
		self.assertFalse(wrong, f"@dokos: fr.po is missing 'Case à cocher' for these contexts: {wrong}")

	def test_contextual_lookup_beats_the_context_free_translation(self):
		# the ERPNext-induced situation: the plain "Check" is a cheque, the contextual one a checkbox
		translations = {"Check": "Chèque", "Check:::Customize Form Field": "Case à cocher"}

		with patch("frappe.translate.get_all_translations", return_value=translations):
			self.assertEqual(frappe._("Check", lang="fr", context="Customize Form Field"), "Case à cocher")
