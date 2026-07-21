import frappe
from frappe.boot import load_desktop_data
from frappe.desk.desk_views import DeskViews
from frappe.desk.doctype.note.note import _get_unseen_notes, get_unseen_notes, mark_as_seen
from frappe.tests import IntegrationTestCase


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

		frappe.set_user("test@example.com")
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

		# Create a ToDo custom report with test user
		frappe.set_user("test@example.com")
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

	def test_all_apps_screen_entries_are_surfaced(self):
		"""@dokos: an app may register several add_to_apps_screen entries; upstream reads apps[0]."""
		import inspect

		source = inspect.getsource(load_desktop_data)
		self.assertIn(
			"for app_info in apps or [{}]:",
			source,
			"@dokos: load_desktop_data() must iterate every add_to_apps_screen entry, not just "
			"apps[0] — the `or [{}]` fallback is what keeps hook-less apps in app_data.",
		)
