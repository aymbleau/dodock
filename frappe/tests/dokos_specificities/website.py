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


class TestDokosWebSearchPhraseMatch(FrappeTestCase):
	"""@dokos: ``global_search.web_search()`` quotes each ``&``-separated search term so the
	MariaDB full-text query is a phrase (``+"foo bar"*``) — every word must match, in order —
	instead of upstream's ``+foo bar*``, which only requires the first word. The line was
	untagged (it survived from the 2019 upstream update ff06b2c641 that upstream later
	dropped). The SQLite search port (#42984) renamed the loop variable to ``search_text``,
	leaving ``text = f'"{text}"'`` behind as dead code — Mode B, silent: the query still runs,
	it just matches far more pages. The SQL is captured at ``frappe.db.multisql`` so the guard
	does not depend on the runner's database or on its full-text index.
	"""

	def _queries(self, text):
		from unittest.mock import patch

		import frappe
		from frappe.utils import global_search

		with patch.object(frappe.db, "multisql", return_value=[]) as multisql:
			global_search.web_search(text)
		return [call.args[0] for call in multisql.call_args_list]

	def test_mariadb_query_is_a_phrase(self):
		(queries,) = self._queries("dokos framework")
		self.assertIn("""AGAINST ('+\\"dokos framework\\"*' IN BOOLEAN MODE)""", queries["mariadb"])

	def test_each_ampersand_term_is_quoted_on_its_own(self):
		queries = self._queries("dokos framework&web site")
		self.assertIn('\\"dokos framework\\"', queries[0]["mariadb"])
		self.assertIn('\\"web site\\"', queries[1]["mariadb"])
		self.assertNotIn("dokos", queries[1]["mariadb"])


class TestDokosDropdownItemsNavbarLogin(FrappeTestCase):
	"""@dokos: ``templates/includes/navbar/dropdown_items.html`` keeps the Bootstrap 4 tail
	dodock gave it in d3274e5e61 ("Bootstrap 4 migration"): the right-hand ``navbar-nav``
	list ends with ``navbar_login.html`` (``nav-item`` / ``nav-link`` markup), no
	``<li class="divider">``, and ``navbar_right_extension`` wrapped in ``only_static``.
	The navbar-search removal port (#43328) resolved its conflict by taking upstream's
	whole tail, swapping in the Bootstrap 3 ``dropdown_login.html`` and a stray divider —
	Mode B, silent: the template still renders, just with markup the dokos navbar CSS does
	not style. Upstream only meant to drop the ``navbar_search.html`` include.
	"""

	def _render(self):
		import frappe

		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")
		return frappe.render_template(
			"templates/includes/navbar/dropdown_items.html",
			{"top_bar_items": [], "post_login": [], "hide_login": 0, "only_static": 0},
		)

	def test_login_uses_bootstrap4_navbar_markup(self):
		html = self._render()
		self.assertIn('class="nav-link btn-login-area"', html)
		self.assertNotIn('<li class="btn-login-area">', html)

	def test_no_divider_in_navbar_list(self):
		self.assertNotIn('class="divider"', self._render())


class TestDokosUpdatePopupGitlabLinks(FrappeTestCase):
	"""@dokos: the "new releases" popup links to the GitLab releases of the Dokos apps
	(``gitlab.com/<org>/<app>/-/releases/v<version>``). The port of #48344 (!13610) took
	upstream's github.com/releases/tag link with -Xtheirs; restored.
	"""

	def test_release_link_points_to_gitlab(self):
		import json
		from unittest.mock import patch

		import frappe
		from frappe.utils.change_log import show_update_popup

		info = {
			"major": [],
			"minor": [
				{
					"current_version": "5.0.0",
					"available_version": "5.1.0",
					"org_name": "dokos",
					"app_name": "dodock",
					"repo_name": "dodock",
					"title": "Dodock",
					"security_issues": [],
				}
			],
			"patch": [],
		}
		frappe.cache.set_value("changelog-update-info", json.dumps(info))
		frappe.cache.sadd("changelog-update-user-set", frappe.session.user)
		try:
			with patch("frappe.msgprint") as msgprint:
				show_update_popup()
		finally:
			frappe.cache.delete_value("changelog-update-info")
			frappe.cache.srem("changelog-update-user-set", frappe.session.user)

		message = msgprint.call_args.args[0]
		self.assertIn("https://gitlab.com/dokos/dodock/-/releases/v5.1.0", message)
		self.assertNotIn("github.com/dokos/dodock/releases/tag", message)
