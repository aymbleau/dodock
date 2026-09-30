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


class TestDokosTranslatedDoctypeNameContext(FrappeTestCase):
	"""@dokos: names of translated DocTypes are translated with their DocType as context.

	The same word can mean different things depending on the DocType it names: ERPNext's US
	"Check" Mode of Payment is a cheque, while a bare "Check" elsewhere is a checkbox or a
	verification (dokos/dodock#112). Passing the DocType as context lets a catalog ship
	``msgctxt "Mode of Payment"`` for the finance meaning without hijacking every other "Check".
	Both ``_()`` and ``__()`` fall back to the context-free entry, so names without a contextual
	translation are unaffected.

	Upstream translates these names without a context. A port of search.py, client.py,
	reportview.py or the link/list/formatter JS that takes upstream's lines drops the context,
	and every contextual name translation silently falls back.
	"""

	TRANSLATIONS: ClassVar[dict[str, str]] = {
		"Country": "Pays",
		"Country:::DocType": "Contrée (doctype)",
	}

	def _patched(self):
		return patch("frappe.translate.get_all_translations", return_value=self.TRANSLATIONS)

	def test_context_free_names_still_fall_back(self):
		from frappe.desk.search import build_for_autosuggest

		with patch("frappe.translate.get_all_translations", return_value={"Country": "Pays"}):
			self.assertEqual(build_for_autosuggest([("Country",)], "DocType")[0]["label"], "Pays")

	def test_autosuggest_labels_use_the_doctype_context(self):
		from frappe.desk.search import build_for_autosuggest

		with self._patched():
			self.assertEqual(
				build_for_autosuggest([("Country",)], "DocType")[0]["label"], "Contrée (doctype)"
			)

	def test_search_matches_and_sorts_on_the_contextual_translation(self):
		from frappe.desk.search import filter_translated, relevance_sorter

		with self._patched():
			self.assertEqual(filter_translated([("Country",)], "contrée", False, "DocType"), [("Country",)])
			self.assertEqual(
				relevance_sorter(("Country",), "contrée", False, "DocType"), (False, "Contrée (doctype)")
			)

	def test_search_widget_finds_a_translated_doctype_by_its_contextual_name(self):
		from frappe.desk.search import search_widget

		with self._patched():
			results = [row[0] for row in search_widget(doctype="DocType", txt="contrée", page_length=20)]
		self.assertIn("Country", results)

	def test_report_export_translates_links_with_the_target_doctype_context(self):
		from frappe.desk.reportview import get_field_info

		info = {f["fieldname"]: f for f in get_field_info(["`tabUser`.`gender`", "`tabUser`.`name`"], "User")}
		self.assertEqual(info["gender"].get("translation_context"), "Gender")
		self.assertEqual(info["name"].get("translation_context"), "User")

	def test_desk_call_sites_pass_the_doctype_context(self):
		js_root = Path(frappe.get_app_path("frappe", "public", "js", "frappe"))
		expected = {
			"form/controls/link.js": "__(value, null, this.get_options())",
			"form/formatters.js": "__(link_title || value, null, doctype)",
			"list/list_view.js": "__(value_display, null, df.options)",
		}
		missing = [
			path
			for path, call in expected.items()
			if call not in (js_root / path).read_text(encoding="utf-8")
		]
		self.assertFalse(missing, f"@dokos: these files translate DocType names without context: {missing}")
