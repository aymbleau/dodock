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


class TestDokosWebPageTextAlignTranslatedInFrench(FrappeTestCase):
	"""@dokos: Web Page "Text Align" reads "Gauche" / "Droite" in French, not "Parti" / "Droit" (dodock#95).

	The Select control translates each option in the context of the field's parent DocType. The
	context-free "Left" is "Parti" in the CRM and Insights French catalogs, which override Frappe's
	when installed after it, and Frappe's own context-free "Right" is "Droit". Web Page therefore
	needs its own entries in ``frappe/contextual_translations.py`` and ``fr.po``.
	"""

	ALIGNMENTS: ClassVar[dict[str, str]] = {"Left": "Gauche", "Right": "Droite"}

	def test_text_align_options_are_extracted_in_web_page_context(self):
		options = frappe.get_meta("Web Page").get_field("text_align").options.split("\n")
		self.assertLessEqual(set(self.ALIGNMENTS), set(options))

		source = Path(frappe.get_app_path("frappe", "contextual_translations.py")).read_text(encoding="utf-8")
		missing = [o for o in self.ALIGNMENTS if f'_("{o}", context="Web Page")' not in source]
		self.assertFalse(missing, f"@dokos: contextual_translations.py lost the Web Page entries {missing}.")

	def test_text_align_options_are_translated_in_french(self):
		from babel.messages.pofile import read_po

		po_path = Path(frappe.get_app_path("frappe", "locale", "fr.po"))
		with po_path.open("rb") as fileobj:
			catalog = read_po(fileobj)

		wrong = {
			option: getattr(catalog.get(option, context="Web Page"), "string", None)
			for option, expected in self.ALIGNMENTS.items()
			if getattr(catalog.get(option, context="Web Page"), "string", None) != expected
		}
		self.assertFalse(wrong, f"@dokos: fr.po has the wrong Web Page alignment translations: {wrong}")


class TestDokosFrenchCatalogHasNoDuplicateEntry(FrappeTestCase):
	"""@dokos: ``fr.po`` defines each ``(msgctxt, msgid)`` once.

	Backport bots resolve ``fr.po`` conflicts with ``-Xtheirs``, and a cherry-pick appends the
	source branch's entries even when the target branch already has them (dodock!13470 added a
	second ``Connected``). gettext rejects the file, and babel keeps only the last copy.
	"""

	def test_no_message_is_defined_twice(self):
		import re

		po_path = Path(frappe.get_app_path("frappe", "locale", "fr.po"))
		seen, duplicates = set(), []
		for entry in re.split(r"\n\s*\n", po_path.read_text(encoding="utf-8")):
			lines = [line for line in entry.splitlines() if not line.startswith("#")]
			fields, current = {}, None
			for line in lines:
				keyword = re.match(r'(msgctxt|msgid|msgid_plural|msgstr(?:\[\d+\])?) "(.*)"$', line)
				if keyword:
					current = keyword.group(1)
					fields[current] = keyword.group(2)
				elif current and line.startswith('"'):
					fields[current] += line[1:-1]
			if "msgid" not in fields or fields["msgid"] == "":
				continue
			key = (fields.get("msgctxt"), fields["msgid"])
			if key in seen:
				duplicates.append(key)
			seen.add(key)

		self.assertFalse(duplicates, f"@dokos: fr.po defines these messages twice: {duplicates}")
