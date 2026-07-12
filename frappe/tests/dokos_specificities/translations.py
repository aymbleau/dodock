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
