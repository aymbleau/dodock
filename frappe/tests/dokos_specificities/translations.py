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
from frappe.tests.utils import FrappeTestCase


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
