from unittest.mock import patch

import frappe
from frappe.boot import load_desktop_data
from frappe.desk.desk_views import DeskViews
from frappe.desk.doctype.dashboard.dashboard import get_permitted_cards
from frappe.desk.doctype.note.note import _get_unseen_notes, get_unseen_notes, mark_as_seen
from frappe.desk.doctype.sidebar.test_sidebar import developer_mode
from frappe.tests import IntegrationTestCase
from frappe.utils import get_user_by_email
from frappe.utils.logging import get_log_db


class TestBootData(IntegrationTestCase):
	def tearDown(self) -> None:
		# @dokos: Revert to initial user
		frappe.set_user("Administrator")

	def test_get_unseen_notes(self):
		frappe.db.delete("Note")
		frappe.db.delete("Note Seen By")
		note = frappe.get_doc(
			{
				"doctype": "Note",
				"title": "Test Note",
				"notify_on_login": 1,
				"content": "Test Note 1",
				"public": 1,
			}
		)
		note.insert()

		frappe.set_user(get_user_by_email("test@example.com"))
		_get_unseen_notes()
		unseen_notes = [d.title for d in get_unseen_notes()]
		self.assertListEqual(unseen_notes, ["Test Note"])

		mark_as_seen(note.name)
		unseen_notes = [d.title for d in get_unseen_notes()]
		self.assertListEqual(unseen_notes, [])

	def test_get_json_request_apps_includes_frappe(self):
		from frappe.boot import get_json_request_apps

		# frappe opts into native JSON request bodies via `use_json_request_body` in hooks.py
		apps = get_json_request_apps()
		self.assertIsInstance(apps, list)
		self.assertIn("frappe", apps)

	def test_setup_wizard_url_exposed_until_setup_complete(self):
		from unittest.mock import patch

		from frappe.boot import get_bootinfo

		frappe.set_user("Administrator")
		with (
			patch.object(frappe, "is_setup_complete", return_value=False),
			patch("frappe.boot.get_setup_wizard_url", return_value="/suite/setup") as resolve,
		):
			bootinfo = get_bootinfo()

		resolve.assert_called_once()
		self.assertEqual(bootinfo.setup_wizard_url, "/suite/setup")

	def _home_page_with_stale_wizard_default(self, setup_complete):
		from frappe.boot import add_home_page

		frappe.set_user("Administrator")
		previous = frappe.db.get_default("desktop:home_page")
		self.addCleanup(frappe.db.set_default, "desktop:home_page", previous)
		frappe.db.set_default("desktop:home_page", "setup-wizard")

		bootinfo = frappe._dict()
		with patch.object(frappe, "is_setup_complete", return_value=setup_complete):
			add_home_page(bootinfo, [])

		return bootinfo["home_page"]

	def test_home_page_is_the_setup_wizard_until_setup_completes(self):
		"""@dokos: counterpart to the boot guard — an unset-up site must still land on the wizard."""
		self.assertEqual(self._home_page_with_stale_wizard_default(setup_complete=False), "setup-wizard")

	def test_home_page_leaves_the_setup_wizard_once_setup_is_complete(self):
		"""@dokos: setup completed outside the desk wizard (programmatically, or via an app's own
		flow) never clears the `desktop:home_page` default, so it stays on "setup-wizard".

		Booting the desk to that page makes setup_wizard.js redirect to /desk because setup *is*
		complete, which reloads the desk, which boots to the wizard again — /desk request-storms
		on a splash that never renders.
		"""
		self.assertEqual(self._home_page_with_stale_wizard_default(setup_complete=True), "desktop")

	def test_empty_allowed_views_are_served_from_cache(self):
		from unittest.mock import patch

		# An empty allowed-set is a valid result and must be a cache hit; otherwise the
		# sidebar rebuilds it once per workspace on every desk/login load.
		frappe.set_user("Administrator")
		user = frappe.session.user
		frappe.cache.delete_value("has_role:Report", user=user)

		with patch.object(DeskViews, "_build_user_pages_or_reports", return_value={}) as build:
			self.assertEqual(DeskViews.get_allowed_reports(cache=True), {})
			self.assertEqual(build.call_count, 1)

			# fresh request: process-local cache cleared, redis cache stays warm
			frappe.local.cache.clear()

			self.assertEqual(DeskViews.get_allowed_reports(cache=True), {})
			self.assertEqual(build.call_count, 1)

	def test_disabled_reports_are_not_allowed(self):
		frappe.set_user("Administrator")

		# role wiring decides which branch of the allowed-reports query a report comes from
		with_custom_role = self._make_report("Test Disabled Custom Role Report", disabled=1)
		frappe.get_doc(
			{
				"doctype": "Custom Role",
				"report": with_custom_role,
				"ref_doctype": "ToDo",
				"roles": [{"role": "System Manager"}],
			}
		).insert()

		without_roles = self._make_report("Test Disabled Roleless Report", disabled=1)
		frappe.db.delete("Has Role", {"parent": without_roles, "parenttype": "Report"})

		enabled = self._make_report("Test Enabled Report")

		allowed_reports = DeskViews.get_allowed_reports()
		self.assertNotIn(with_custom_role, allowed_reports)
		self.assertNotIn(without_roles, allowed_reports)
		self.assertIn(enabled, allowed_reports)

	def test_report_on_a_missing_doctype_is_skipped_quietly(self):
		frappe.set_user("Administrator")
		orphan = self._make_report("Test Orphan Report")
		enabled = self._make_report("Test Report Beside Orphan")
		for report in (orphan, enabled):
			frappe.db.delete("Has Role", {"parent": report, "parenttype": "Report"})
		# stands in for a report whose DocType was deleted
		frappe.db.set_value("Report", orphan, "ref_doctype", "Test Uninstalled DocType")

		frappe.set_user(get_user_by_email("test@example.com"))
		frappe.clear_messages()
		error_logs = get_log_db().count("Error Log")

		allowed_reports = DeskViews.get_allowed_reports()

		self.assertNotIn(orphan, allowed_reports)
		self.assertIn(enabled, allowed_reports)
		self.assertEqual(frappe.get_message_log(), [])
		self.assertEqual(get_log_db().count("Error Log"), error_logs)

	def _make_report(self, report_name, disabled=0):
		return (
			frappe.get_doc(
				{
					"doctype": "Report",
					"ref_doctype": "ToDo",
					"report_name": report_name,
					"report_type": "Report Builder",
					"is_standard": "No",
					"disabled": disabled,
				}
			)
			.insert()
			.name
		)


class TestDeskViewModules(IntegrationTestCase):
	"""`module` on the Page, Report and Dashboard rows DeskViews ships.

	A DocType's module comes from its meta; nothing else has one client-side, which is why a Report,
	Page or Dashboard could never resolve to the sidebar it belongs to. The column rides along on
	queries that already run -- but `has_role` is assembled by THREE separate dict writes (custom
	role, standard role, no role), so a column added to the select alone reaches none of them. Each
	pass is asserted below through the report it is the only one to answer.
	"""

	def setUp(self):
		frappe.set_user("Administrator")

	def _report(self, name, roles=None):
		doc = frappe.get_doc(
			{
				"doctype": "Report",
				"report_name": name,
				"ref_doctype": "ToDo",
				"report_type": "Report Builder",
				"is_standard": "No",
				"module": "Desk",
				"roles": [{"role": role} for role in (roles or [])],
			}
		)
		doc.insert(ignore_if_duplicate=True)
		return doc

	def test_reports_carry_their_module_through_every_pass(self):
		no_role = self._report("Test Module Report No Role")
		standard_role = self._report("Test Module Report Standard Role", roles=["System Manager"])
		custom_role = self._report("Test Module Report Custom Role")
		frappe.get_doc(
			{
				"doctype": "Custom Role",
				"report": custom_role.name,
				"roles": [{"role": "System Manager"}],
			}
		).insert(ignore_if_duplicate=True)

		rows = DeskViews._build_user_pages_or_reports("Report", frappe.session.user)

		# each report is reachable by exactly one of the three passes: the custom-role one is
		# claimed by the first write, the role-bearing one is excluded from the no-role query, and
		# the bare one is only ever found there
		for report in (no_role, standard_role, custom_role):
			self.assertEqual(rows[report.name]["module"], "Desk", msg=report.name)

	def test_pages_carry_their_module(self):
		# `Page.validate` refuses *any* new page outside developer mode, `standard: No`
		# included, and the test site does not have it on. Nothing is written to disk: the
		# export is gated on `standard == "Yes"`.
		with developer_mode():
			page = frappe.get_doc(
				{
					"doctype": "Page",
					"page_name": "test-module-page",
					"title": "Test Module Page",
					"module": "Desk",
					"standard": "No",
				}
			)
			page.insert(ignore_if_duplicate=True)

		rows = DeskViews._build_user_pages_or_reports("Page", frappe.session.user)
		self.assertEqual(rows[page.name]["module"], "Desk")

	def test_dashboards_carry_their_module(self):
		from unittest.mock import patch

		chart = frappe.get_doc(
			{
				"doctype": "Dashboard Chart",
				"chart_name": "Test Module Chart",
				"chart_type": "Group By",
				"document_type": "ToDo",
				"group_by_based_on": "status",
				"filters_json": "[]",
				"is_standard": 0,
			}
		)
		chart.insert(ignore_if_duplicate=True)
		dashboard = frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": "Test Module Dashboard",
				"module": "Desk",
				"charts": [{"chart": chart.name}],
			}
		)
		dashboard.insert(ignore_if_duplicate=True)

		# the permission gate is get_permitted_charts/cards, which this test is not about
		with patch("frappe.desk.doctype.dashboard.dashboard.get_permitted_charts", return_value=["chart"]):
			rows = DeskViews.get_allowed_dashboards()

		row = next(d for d in rows if d["name"] == dashboard.name)
		self.assertEqual(row["module"], "Desk")


class TestAllowedDashboards(IntegrationTestCase):
	"""`get_allowed_dashboards` reads the child tables, not a document per dashboard."""

	def dashboard(self, **kwargs):
		return frappe.get_doc(doctype="Dashboard", dashboard_name=frappe.generate_hash(), **kwargs).insert()

	def allowed(self):
		return {d["name"] for d in DeskViews.get_allowed_dashboards()}

	def test_a_dashboard_holding_neither_charts_nor_cards_is_allowed(self):
		frappe.set_user("Administrator")
		self.assertIn(self.dashboard().name, self.allowed())

	def test_a_dashboard_whose_charts_are_all_out_of_reach_is_not_allowed(self):
		frappe.set_user("Administrator")
		chart = frappe.get_doc(
			doctype="Dashboard Chart",
			chart_name=frappe.generate_hash(),
			chart_type="Count",
			document_type="ToDo",
			based_on="creation",
			filters_json="[]",
		).insert()
		empty = self.dashboard()
		filled = self.dashboard(charts=[{"chart": chart.name}])

		with patch("frappe.desk.doctype.dashboard.dashboard.get_permitted_charts", return_value=[]):
			allowed = self.allowed()

		self.assertIn(empty.name, allowed)
		self.assertNotIn(filled.name, allowed)

	def test_a_user_who_cannot_read_dashboards_has_none(self):
		with patch("frappe.get_list", side_effect=frappe.PermissionError):
			self.assertEqual(DeskViews.get_allowed_dashboards(), [])

	def test_a_missing_number_card_is_skipped_quietly(self):
		frappe.set_user("Administrator")
		card = frappe.get_doc(
			doctype="Number Card",
			label=frappe.generate_hash(),
			type="Document Type",
			document_type="ToDo",
			function="Count",
		).insert()
		dashboard = self.dashboard(cards=[{"card": card.name}])
		frappe.db.delete("Number Card", card.name)

		frappe.set_user(get_user_by_email("test@example.com"))
		frappe.clear_messages()

		self.assertEqual(get_permitted_cards(dashboard.name), [])
		self.assertEqual(frappe.get_message_log(), [])


class TestPermissionQueries(IntegrationTestCase):
	@classmethod
	def setUpClass(cls) -> None:
		cls.enterClassContext(cls.enable_safe_exec())
		return super().setUpClass()

	def test_get_user_pages_or_reports_with_permission_query(self):
		# Create a ToDo custom report with admin user
		frappe.set_user("Administrator")
		frappe.get_doc(
			{
				"doctype": "Report",
				"ref_doctype": "ToDo",
				"report_name": "Test Admin Report",
				"report_type": "Report Builder",
				"is_standard": "No",
			}
		).insert()

		# Add permission query such that each user can only see their own custom reports
		frappe.get_doc(
			doctype="Server Script",
			name="test_report_permission_query",
			script_type="Permission Query",
			reference_doctype="Report",
			script="""conditions = f"(`tabReport`.is_standard = 'Yes' or `tabReport`.owner = '{frappe.session.user}')"
				""",
		).insert()
		# the rollback drops the script but not the cached map that points to it
		self.addCleanup(frappe.client_cache.delete_value, "server_script_map")

		# Create a ToDo custom report with test user
		frappe.set_user(get_user_by_email("test@example.com"))
		frappe.get_doc(
			{
				"doctype": "Report",
				"ref_doctype": "ToDo",
				"report_name": "Test User Report",
				"report_type": "Report Builder",
				"is_standard": "No",
			}
		).insert(ignore_permissions=True)

		DeskViews.get_user_pages_or_reports("Report")
		allowed_reports = frappe.cache.get_value("has_role:Report", user=frappe.session.user)

		# Test user must not see admin user's report
		self.assertNotIn("Test Admin Report", allowed_reports)
		self.assertIn("Test User Report", allowed_reports)


class TestDeskViewsDokosSpecificities(IntegrationTestCase):
	"""@dokos: guards for the desk-entity extraction (PR #39785).

	The refactor that introduced ``DeskViews`` silently dropped two dokos behaviours:
	- ``bootinfo.app_data.append(app_row)`` + the ``# @dokos`` sort in ``load_desktop_data``,
	  which left ``app_data`` permanently empty and broke the app switcher / sidebar.

	The workspace-rail port (#40829) hit the same block again: it garbled it into invalid
	Python, renamed the framework app's title to "Framework" (dokos ships it as ``app_title``,
	"Dodock") and collapsed the ``add_to_apps_screen`` loop to upstream's ``apps[0]``.

	The dock-rename port (#41106) made it three: it applied upstream's *de-indented* version of
	``load_desktop_data`` over dokos's extra ``for app_info in ...`` level, dropping
	``app_row = dict(  # @dokos)`` and leaving boot.py unparseable again. Upstream keeps this
	block one indentation level shallower than dokos does, so every port of it conflicts
	structurally — rebuild from the new base and re-apply the port's intent, don't resolve
	hunk-by-hunk.

	The unmount-from-the-rail port (#41255) made it four, identically: upstream extracted the
	block into ``get_app_data()`` and the port took upstream's indentation wholesale, so the
	body fell out of ``for app_info in ...`` (permission gate leaking, only the last hook entry
	surviving), ``app_row = dict(  # @dokos)`` was dropped and the pre-port tail
	(``bootinfo.app_data.append(app_row)`` + the sort) was left behind — unparseable again.
	The guards below therefore follow the block wherever it lives: ``_app_loop_source()``
	resolves ``get_app_data`` if present and ``load_desktop_data`` otherwise, so a future
	extraction renames nothing but the function.

	The module-sidebar port (ft-pr-41636) made it five, same shape as #41255: the "allowed"
	branch (comment, ``dock = get_app_entry_set(app_name)``, ``app_data.append(dict(...))``)
	lost one tab of indentation and fell out of ``for app_info in apps or [{}]:`` entirely, so
	every ``add_to_apps_screen`` entry after the first silently stopped getting its own row, and
	the row it did build used whichever ``app_info`` the loop happened to end on. The same
	change also carried debris from the old workspace query (a bare
	``.orderby(Workspace.sequence_id).run()`` chained onto a tuple) into ``app_title``, and
	dropped ``_has_app_screen_permission()`` -- the ``has_permission`` dispatcher -- from both
	its definition and its call site, so any callback expecting the optional ``app_info``
	argument raised ``TypeError`` on every boot. ``modules``/``workspaces``/``display`` were
	retired in the same port and replaced by one ``dock`` list -- a deliberate redesign, not a
	fifth drop, so the guards below check for ``dock`` where they used to check
	``modules``/``workspaces``.
	"""

	def tearDown(self) -> None:
		frappe.set_user("Administrator")

	def _load_desktop_data(self):
		bootinfo = frappe._dict()
		desk_views = DeskViews()
		desk_views.build_entities()
		desk_views.add_to_boot(bootinfo)
		load_desktop_data(bootinfo)
		return bootinfo

	def test_app_data_is_populated_and_sorted(self):
		"""@dokos: load_desktop_data must fill bootinfo.app_data (sorted by app_title)."""
		frappe.set_user("Administrator")

		bootinfo = self._load_desktop_data()

		self.assertTrue(bootinfo.app_data, "bootinfo.app_data must not be empty")
		app_titles = [app["app_title"] for app in bootinfo.app_data]
		# the frappe app registers itself on the apps screen via the add_to_apps_screen hook,
		# using the app_title hook ("Dodock") as its title
		frappe_app_title = frappe.get_hooks("app_title", app_name="frappe")[0]
		self.assertIn(frappe_app_title, app_titles)
		self.assertEqual(app_titles, sorted(app_titles), "app_data must be sorted by app_title")

	def test_every_installed_app_gets_an_app_data_row(self):
		"""@dokos: the workspace dock resolves an app's workspaces through app_data.

		An app must get a row even when it declares no ``add_to_apps_screen`` entry —
		``on_apps_screen`` then stays False, which is what keeps it off the apps screen.
		"""
		frappe.set_user("Administrator")

		bootinfo = self._load_desktop_data()

		app_names = {app["app_name"] for app in bootinfo.app_data}
		for app in frappe.get_installed_apps():
			self.assertIn(app, app_names, f"{app} has no bootinfo.app_data row")

	@staticmethod
	def _app_loop_source():
		"""Source of whichever function currently builds the app rows.

		Upstream keeps moving this block (it now lives in ``get_app_data()``), so resolve it by
		capability rather than by name — the dokos behaviours below are properties of the loop,
		not of the function that happens to host it.
		"""
		import inspect

		import frappe.boot

		return inspect.getsource(getattr(frappe.boot, "get_app_data", None) or load_desktop_data)

	def test_all_apps_screen_entries_are_surfaced(self):
		"""@dokos: an app may register several add_to_apps_screen entries; upstream reads apps[0]."""
		source = self._app_loop_source()
		self.assertIn(
			"for app_info in apps or [{}]:",
			source,
			"@dokos: the app-row loop must iterate every add_to_apps_screen entry, not just "
			"apps[0] — the `or [{}]` fallback is what keeps hook-less apps in app_data.",
		)

	def test_app_row_is_built_inside_the_app_info_loop(self):
		"""@dokos: the app row must be appended *inside* `for app_info in apps or [{}]`.

		Upstream has no such loop, so every port of this block arrives one indentation level
		shallower. Taking it verbatim de-indents the row out of the loop, which (a) reduces the
		fork's multi-entry support back to upstream's single entry and (b) lets an app whose
		`has_permission` callback said no fall through and get a *full* row — routes, modules
		and workspaces included — because the `continue` no longer skips past the append.
		"""
		source = self._app_loop_source()
		lines = source.splitlines()

		loop = next(i for i, line in enumerate(lines) if "for app_info in apps or [{}]:" in line)
		loop_indent = len(lines[loop]) - len(lines[loop].lstrip("\t"))

		# anchor on the *full* row (the denied-app row above it also appends, and it stays inside
		# the loop even when the port de-indents the block below the `continue`)
		row = next(i for i, line in enumerate(lines) if i > loop and "dock=dock," in line)
		append = next(i for i in range(row, loop, -1) if lines[i].strip().startswith("app_data.append("))
		append_indent = len(lines[append]) - len(lines[append].lstrip("\t"))

		self.assertGreater(
			append_indent,
			loop_indent,
			"@dokos: the app row is built outside `for app_info in apps or [{}]` — the port took "
			"upstream's shallower indentation. Only the last hook entry survives, and an app the "
			"user has no permission for still gets a full row.",
		)

	def test_denied_app_gets_no_full_row(self):
		"""@dokos: an app whose has_permission callback says no exposes no route or dock entries.

		Behavioural counterpart to the indentation guard, and the reason it matters: with the row
		built outside the loop the `continue` no longer skips the append, so the denied app gets a
		*second*, full row carrying its route and dock.
		"""
		from unittest.mock import patch

		import frappe.boot

		hooks = {
			"add_to_apps_screen": [
				{
					"name": "guarded_app",
					"title": "Guarded App",
					"has_permission": "frappe.tests.test_boot.deny_app_screen",
				}
			]
		}

		real_get_hooks = frappe.get_hooks

		def fake_get_hooks(hook=None, *args, **kwargs):
			# only the app-screen hook is faked -- the installed-app list and every other hook
			# (app_title, app_logo_url, the rail hooks, whatever the ORM reads in passing) stay
			# real, so the query path behaves exactly as it does at boot
			if hook in hooks:
				return hooks[hook]
			return real_get_hooks(hook, *args, **kwargs)

		with patch.object(frappe, "get_hooks", side_effect=fake_get_hooks):
			rows = frappe.boot.get_app_data()

		self.assertEqual(
			len(rows),
			len(frappe.get_installed_apps()),
			"@dokos: every app is denied here, so each must yield exactly one (stripped) row — a "
			"second, full row per app means the append escaped `for app_info in apps or [{}]` and "
			"the permission gate leaks.",
		)
		for row in rows:
			self.assertEqual(row["app_name"], "guarded_app")
			self.assertFalse(row["on_apps_screen"])
			self.assertEqual(row["app_route"], "")
			self.assertEqual(row["dock"], [])

	# @dokos: a desk app is on the apps screen only for a user who can open something in it
	def _apps_screen_frappe_row(self, route: str, module_sidebars: dict | None, dock=()):
		import frappe.boot

		real_get_hooks = frappe.get_hooks

		def fake_get_hooks(hook=None, *args, **kwargs):
			if hook == "add_to_apps_screen" and kwargs.get("app_name") == "frappe":
				return [{"name": "frappe", "title": "Test Desk App", "route": route}]
			return real_get_hooks(hook, *args, **kwargs)

		frappe.set_user("test@example.com")
		with (
			patch.object(frappe, "get_hooks", side_effect=fake_get_hooks),
			patch("frappe.desk.doctype.dock.dock.get_app_entry_set", return_value=list(dock)),
		):
			rows = frappe.boot.get_app_data(module_sidebars)

		return next(row for row in rows if row["app_name"] == "frappe")

	# @dokos
	def test_desk_app_the_user_can_open_nothing_of_is_off_the_apps_screen(self):
		self.assertFalse(self._apps_screen_frappe_row("/desk/test", {})["on_apps_screen"])

	# @dokos
	def test_desk_app_stays_for_a_user_who_can_open_one_of_its_sidebars(self):
		row = self._apps_screen_frappe_row("/app/test", {"Core": {"module": "Core", "app": "frappe"}})
		self.assertTrue(row["on_apps_screen"])

	# @dokos
	def test_desk_app_stays_for_a_user_who_can_open_one_of_its_dock_entries(self):
		dock = [{"link_type": "Sidebar", "link_to": "Test Docked Shell", "url": None}]
		row = self._apps_screen_frappe_row("/desk/test", {"Test Docked Shell": {"app": "other"}}, dock)
		self.assertTrue(row["on_apps_screen"])

	# @dokos
	def test_portal_app_is_left_to_its_has_permission_hook(self):
		self.assertTrue(self._apps_screen_frappe_row("/test-portal", {})["on_apps_screen"])

	def test_app_data_carries_the_dock_key(self):
		"""@dokos: every app row carries `dock` — the fork keys `modules`/`workspaces`/`display`
		were retired in ft-pr-41636, and desktop.js/the sidebar rail both read it."""
		frappe.set_user("Administrator")

		for row in self._load_desktop_data().app_data:
			self.assertIn("dock", row, f"{row['app_name']} row is missing the `dock` key")


def deny_app_screen(app_info=None):
	"""Guard fixture: an `add_to_apps_screen` has_permission callback that always refuses."""
	return False
