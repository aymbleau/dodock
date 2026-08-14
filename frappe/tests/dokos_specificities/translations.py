# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guard — the ``@dokos`` context separator inside ``frappe.utils.translations._()``.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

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
