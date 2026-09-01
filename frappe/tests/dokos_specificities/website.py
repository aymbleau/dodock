# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — website / knowledge base.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import inspect

from frappe.tests.utils import FrappeTestCase


class TestDokosHelpArticleSidebarTitle(FrappeTestCase):
	"""@dokos: the knowledge base sidebar shows the category name alone, without the
	upstream ``(<help_articles count>)`` suffix (origin 22e1ad8082, 2020). The
	postgres-quoting port (#42290) took upstream's ``get_sidebar_items()`` SQL hunk
	verbatim, which reintroduced ``concat(category_name, ' (', help_articles, ')') as
	title`` — Mode B, silent: the query still runs, it just ships a title dokos removed
	on purpose. Guarded as a source-text check since the value only differs inside a raw
	SQL string with no discriminable Python-level seam.
	"""

	def test_sidebar_title_has_no_article_count_suffix(self):
		from frappe.website.doctype.help_article import help_article as module

		source = inspect.getsource(module.get_sidebar_items)
		self.assertIn(
			"category_name as title",
			source,
			"get_sidebar_items() must select the bare category_name as the sidebar title — "
			"dokos deliberately dropped the upstream '(<count>)' suffix (origin 22e1ad8082).",
		)
		self.assertNotIn(
			"concat(category_name",
			source,
			"get_sidebar_items() must not reintroduce upstream's "
			"concat(category_name, ' (', help_articles, ')') title.",
		)
