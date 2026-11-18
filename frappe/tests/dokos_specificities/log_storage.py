# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — dokos code reading the SQLite log database.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils.logging import get_log_db, log_table


class TestDokosLogReadersUseTheLogDatabase(FrappeTestCase):
	"""Dokos-only readers of log DocTypes must query the log database, not ``frappe.db``.

	#43000 (ft-pr-43000) moved Route History, Activity Log, Error Log, Access Log and Web Page
	View into a SQLite log database and rewrote upstream's readers. Two dokos-only readers kept
	building their queries on ``frappe.qb`` and so read the site database, which no longer gets
	these rows: the frecency ranking behind ``frequently_visited_links`` (boot) and the User
	Connections report. Both compiled and returned nothing.
	"""

	def setUp(self):
		self.marker = f"_dokos-guard-{frappe.generate_hash(length=8)}"
		self.addCleanup(self._remove_own_rows)

	def _remove_own_rows(self):
		db = get_log_db()
		for doctype, field in (("Route History", "route"), ("Activity Log", "subject")):
			log_table(doctype)
			db.delete(doctype, {field: self.marker})
		db.commit()

	def test_frecency_scores_visits_from_the_log_database(self):
		from frappe.desk.doctype.route_history.route_history import daily_visits

		frappe.get_doc({"doctype": "Route History", "route": self.marker, "user": "Administrator"}).insert(
			ignore_permissions=True
		)

		self.assertIn(self.marker, [visit.route for visit in daily_visits("Administrator")])

	def test_user_connections_counts_logins_from_the_log_database(self):
		from frappe.core.report.user_connections.user_connections import get_data

		def system_user_logins_today():
			rows, _user_types = get_data(frappe._dict(from_date=frappe.utils.nowdate()))
			return sum(row.get("system_user", 0) for row in rows)

		before = system_user_logins_today()
		frappe.get_doc(
			{
				"doctype": "Activity Log",
				"subject": self.marker,
				"user": "Administrator",
				"operation": "Login",
				"status": "Success",
				"communication_date": frappe.utils.now_datetime(),
			}
		).insert(ignore_permissions=True)

		self.assertEqual(system_user_logins_today(), before + 1)


class TestDokosWebsiteAnalyticsLabels(FrappeTestCase):
	"""Website Analytics keeps dokos's translated, formatted chart labels.

	Upstream builds the x-axis from raw dates and untranslated dataset names; dokos formats each
	label with ``global_date_format`` and wraps the dataset and summary names in ``_()``. The
	#43000 port took upstream's import block and dropped ``_`` and ``global_date_format`` while
	the code still used them -> NameError on every report run.
	"""

	def test_chart_labels_are_formatted_and_translated(self):
		from frappe.utils import global_date_format
		from frappe.website.report.website_analytics.website_analytics import WebsiteAnalytics

		report = WebsiteAnalytics({"from_date": "2026-01-01", "to_date": "2026-01-02"})
		chart = report.prepare_chart_data([])
		report.chart_data = []

		self.assertEqual(chart["data"]["labels"][0], global_date_format(frappe.utils.getdate("2026-01-01")))
		self.assertEqual(chart["data"]["datasets"][0]["name"], frappe._("Total Views"))
		self.assertEqual(report.get_report_summary()[0]["label"], frappe._("Total Page Views"))
