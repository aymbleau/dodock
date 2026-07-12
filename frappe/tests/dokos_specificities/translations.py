# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — the two ``@dokos`` customizations inside ``frappe.utils.translations._()``.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosTranslationLanguageDetection(FrappeTestCase):
	"""@dokos: ``_()`` resolves the language from the session user when ``frappe.local.lang`` is unset.

	Upstream falls back to a bare ``lang or "en"``; the fork detects the request's language via
	``get_user_lang()`` whenever a session exists. That branch needs ``get_user_lang`` in scope, and
	the upstream refactor that moved ``_()`` out of ``__init__.py`` (#33283) narrowed the function's
	import to ``get_all_translations`` alone while leaving the ``@dokos`` call site in place — so the
	branch raised ``NameError`` instead of detecting anything. Restored the import + re-tagged.
	"""

	def test_lang_is_detected_from_session_user_when_unset(self):
		self.assertTrue(
			hasattr(frappe.local, "session"),
			"precondition: the @dokos branch only detects a language when a session exists",
		)

		original_lang = frappe.local.lang
		self.addCleanup(setattr, frappe.local, "lang", original_lang)
		delattr(frappe.local, "lang")

		# get_user_lang is patched on the module, so it is picked up through _()'s function-local
		# import (and through set_user_lang, if a background job happens to be in scope).
		with (
			patch("frappe.translate.get_user_lang", return_value="de"),
			patch("frappe.translate.get_all_translations", return_value={}),
		):
			frappe._("Home")

		self.assertEqual(frappe.local.lang, "de")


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
