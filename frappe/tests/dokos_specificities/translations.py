# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guard — the ``@dokos`` context separator inside ``frappe.utils.translations._()``.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
from pathlib import Path
from typing import ClassVar
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase, whitelist_for_tests


class TestDokosTranslationContextKey(FrappeTestCase):
	"""@dokos: contextual translations are keyed ``message:::context``, not upstream's ``message:context``.

	``:::`` is the fork-wide separator — it is what ``translate.py`` writes when it loads the
	``.po``/``.mo`` catalogs and builds the message dict, and what ``translate.js`` looks up on the
	client. A port that "simplifies" ``_()`` back to upstream's single colon silently misses every
	contextual entry and falls back to the context-free translation (or the source string).
	"""

	def test_context_lookup_uses_the_triple_colon_separator(self):
		translations = {"Home:::Menu": "Accueil (menu)", "Home": "Domicile"}

		with patch("frappe.translate.get_all_translations", return_value=translations):
			self.assertEqual(frappe._("Home", lang="fr", context="Menu"), "Accueil (menu)")
			# without a context, the plain entry still wins
			self.assertEqual(frappe._("Home", lang="fr"), "Domicile")


class TestDokosJsExtendTranslations(FrappeTestCase):
	"""@dokos: web pages inline their translations through the ``js_extend_translations`` jinja global.

	Upstream frappe bootstraps ``frappe._messages`` on the website by *fetching*
	``frappe.translate.get_boot_translations`` from the browser. Dodock renders the catalog
	straight into the page instead, via ``{{ js_extend_translations(...) }}`` in
	``frappe/templates/base.html`` and ``web_form/templates/web_list.html``. The jinja global
	backing those call sites lives in ``frappe/utils/jinja_globals.py`` and has **no upstream
	counterpart**, so any port that rewrites that module from the upstream file deletes it while
	the templates keep calling it — Mode A: imports fine, then every website page render blows up
	with a jinja ``UndefinedError``.
	"""

	def _render(self, source, **context):
		from frappe.utils.jinja import get_jenv

		return get_jenv().from_string(source).render(**context)

	def test_the_template_call_sites_still_resolve(self):
		# the exact expression base.html / web_list.html use — an UndefinedError here means the
		# jinja global was dropped from frappe.utils.jinja_globals.
		out = self._render(
			"{{ js_extend_translations(translated_messages, web_translations) }}",
			translated_messages={"Home": "Accueil"},
			web_translations='{"Save":"Enregistrer"}',
		)
		self.assertEqual(
			out,
			'frappe._messages = Object.assign(frappe._messages || {}, {"Home":"Accueil"}, '
			'{"Save":"Enregistrer"});',
		)

	def test_non_ascii_translations_are_not_escaped(self):
		# ensure_ascii=False: French/Arabic catalogs must stay readable in the rendered page
		out = self._render("{{ js_extend_translations(m) }}", m={"Home": "Accueil créé"})
		self.assertIn("Accueil créé", out)

	def test_closing_script_tag_is_neutralised(self):
		# the output is rendered *inside* a <script> tag; a translation containing "</script"
		# would otherwise close it early.
		out = self._render("{{ js_extend_translations(m) }}", m={"x": "</SCRIPT>"})
		# the substitution is case-insensitive and rewrites to the lowercase escaped form
		self.assertNotIn("</", out)
		self.assertIn("<\\/script", out)

	def test_rejects_arguments_that_are_neither_dict_nor_str(self):
		from frappe.utils.jinja_globals import js_extend_translations

		with self.assertRaises(TypeError):
			js_extend_translations(["not", "supported"])


class TestDokosTranslatedDoctypeFlag(FrappeTestCase):
	"""@dokos: every DocType the fork translates must keep ``translated_doctype: 1``.

	``translated_doctype`` is a fork-only DocType flag. ``frappe.translate.get_translated_doctypes``
	collects the DocTypes carrying it into ``bootinfo.translated_doctypes``, and the ``# @dokos``
	branch in ``frappe/client.py`` uses that list to translate Link/search results. Upstream has
	no such flag, so it is pure collateral in any port that rewrites DocType JSON from upstream's
	copy — and DocType JSON carries no ``@dokos`` marker, so a marker grep never sees it go.

	This has now happened twice. The select-grant port dropped it from Dashboard Chart Source and
	Web Template, and a guard was written naming exactly those two files. The icon/documentation
	port (#43092, dokos/dodock!11110) then dropped it from Page and Dashboard Chart — files the
	per-file guard did not name — and passed. Hence the manifest: the guard must cover every
	DocType that carries the flag, not only the ones a previous port already broke.

	When a DocType is legitimately added to (or removed from) the translated set, update this
	list in the same commit.
	"""

	TRANSLATED_DOCTYPE_FIXTURES: ClassVar[tuple[str, ...]] = (
		"contacts/doctype/gender/gender.json",
		"core/doctype/doctype/doctype.json",
		"core/doctype/page/page.json",
		"core/doctype/report/report.json",
		"core/doctype/role/role.json",
		"core/doctype/role_profile/role_profile.json",
		"core/doctype/user_type/user_type.json",
		"desk/doctype/dashboard_chart/dashboard_chart.json",
		"desk/doctype/dashboard_chart_source/dashboard_chart_source.json",
		"desk/doctype/number_card/number_card.json",
		"desk/doctype/workspace/workspace.json",
		"geo/doctype/country/country.json",
		"printing/doctype/print_style/print_style.json",
		"website/doctype/web_form/web_form.json",
		"website/doctype/web_page/web_page.json",
		"website/doctype/web_template/web_template.json",
		"website/doctype/website_theme/website_theme.json",
		"workflow/doctype/workflow_state/workflow_state.json",
	)

	def test_every_translated_doctype_keeps_the_flag(self):
		app_path = Path(frappe.get_app_path("frappe"))
		dropped = []
		for relative_path in self.TRANSLATED_DOCTYPE_FIXTURES:
			fixture = json.loads((app_path / relative_path).read_text(encoding="utf-8"))
			if not fixture.get("translated_doctype"):
				dropped.append(relative_path)

		self.assertFalse(
			dropped,
			f"@dokos: these DocTypes lost `translated_doctype`: {dropped}. Their names are "
			"translated per-language through bootinfo.translated_doctypes and the '# @dokos' "
			"branch in frappe/client.py; without the flag Link fields and search results fall "
			"back to the untranslated English name. Upstream has no such flag, so a port that "
			"rewrites DocType JSON from upstream's copy drops it silently.",
		)

	def test_flagged_doctypes_are_reported_by_get_translated_doctypes(self):
		# The manifest above is a file-level check; this asserts the flag still reaches the
		# consumer, so a port that keeps the JSON but breaks the query is caught too.
		from frappe.translate import get_translated_doctypes

		translated = set(get_translated_doctypes())
		for doctype in ("Page", "Dashboard Chart", "Report", "Workspace"):
			self.assertIn(
				doctype,
				translated,
				f"@dokos: '{doctype}' is no longer reported by get_translated_doctypes(), so "
				"it never reaches bootinfo.translated_doctypes.",
			)


class TestDokosStdFieldLabelsLazyTranslated(FrappeTestCase):
	"""@dokos: every ``frappe.model.std_fields`` label is wrapped in ``_lt()``.

	Dokos reverted upstream's removal of ``_lt`` from std_fields (7c4948ce08c) so the standard
	column labels (Tags, Liked By, Assigned To, ...) are translated in reports/exports. The
	#42927 port took upstream's context lines around the removed ``_comments`` row and turned
	four of them back into bare strings (Mode B).
	"""

	def test_all_std_field_labels_are_lazy(self):
		from frappe.model import std_fields
		from frappe.types.lazytranslatedstring import _LazyTranslate

		plain = [df["fieldname"] for df in std_fields if not isinstance(df["label"], _LazyTranslate)]
		self.assertEqual(plain, [])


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
		from frappe.desk.search import filter_translated, get_translated_relevance, relevance_sorter

		with self._patched():
			self.assertEqual(
				filter_translated([("Country",)], "contrée", lambda row: [row[0]], "DocType"), [("Country",)]
			)
			self.assertEqual(get_translated_relevance("Country", "doctype", "DocType"), 9)
			self.assertEqual(
				relevance_sorter(("Country",), "contrée", False, "DocType"), (False, "Contrée (doctype)")
			)

	def test_search_widget_finds_a_translated_doctype_by_its_contextual_name(self):
		from frappe.desk.search import search_widget

		with self._patched():
			results = [row[0] for row in search_widget(doctype="DocType", txt="contrée", page_length=20)]
		self.assertIn("Country", results)

	SEARCH_TRANSLATIONS: ClassVar[dict[str, str]] = {
		"Company": "Qxq société",
		"Company:::DocType": "Société",
		"Country": "Pays qxq",
		"Country:::DocType": "Qxq contrée",
		"Currency": "Qxq devise",
		"Currency:::DocType": "Devise qxq",
	}

	def _search_doctypes(self, **kwargs):
		from frappe.desk.search import search_widget

		with patch("frappe.translate.get_all_translations", return_value=self.SEARCH_TRANSLATIONS):
			return [row[0] for row in search_widget(doctype="DocType", txt="qxq", page_length=20, **kwargs)]

	def test_search_widget_filters_and_sorts_on_the_contextual_name(self):
		self.assertEqual(self._search_doctypes(), ["Country", "Currency"])

	def test_custom_query_search_filters_and_sorts_on_the_contextual_name(self):
		self.assertEqual(
			self._search_doctypes(
				query="frappe.tests.dokos_specificities.translations.company_country_currency"
			),
			["Country", "Currency"],
		)

	def test_report_export_translates_links_with_the_target_doctype_context(self):
		from frappe.desk.reportview import get_field_info

		info = {f["fieldname"]: f for f in get_field_info(["`tabUser`.`gender`", "`tabUser`.`name`"], "User")}
		self.assertEqual(info["gender"].get("translation_context"), "Gender")
		self.assertEqual(info["name"].get("translation_context"), "User")

	def test_report_export_plain_columns_have_no_translation_context(self):
		# @dokos: `translation_context` must be reset per column; a port that drops the
		# initializer raises UnboundLocalError on any column that is not `name` or a translated Link.
		from frappe.desk.reportview import get_field_info

		info = get_field_info(["`tabUser`.`email`"], "User")
		self.assertIsNone(info[0]["translation_context"])

	def test_dashboard_chart_group_by_labels_use_the_doctype_context(self):
		from frappe.desk.doctype.dashboard_chart.dashboard_chart import get_group_by_chart_config

		chart = frappe._dict(
			name="Users by Gender", document_type="User", group_by_based_on="gender", group_by_type="Count"
		)
		rows = [frappe._dict(name="Male", count=2)]
		translations = {"Male": "Masculin", "Male:::Gender": "Homme (genre)"}
		frappe.get_meta("User")
		frappe.get_meta("Gender")
		with (
			patch("frappe.get_list", return_value=rows),
			patch("frappe.translate.get_all_translations", return_value=translations),
		):
			config = get_group_by_chart_config(chart, [])
		self.assertEqual(config["labels"], ["Homme (genre)"])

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


@whitelist_for_tests()
@frappe.validate_and_sanitize_search_inputs
def company_country_currency(
	doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict | list | None
):
	return [("Company",), ("Country",), ("Currency",)]
