# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Report view / List dashboards.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosListDashboardData(FrappeTestCase):
	"""frappe.desk.reportview.get_list_dashboard_data must stay whitelisted and working.

	`get_list_dashboard_data` is the server endpoint of the dokos "List dashboards" feature
	(origin 98ed93ecf0): it powers frappe/public/js/frappe/ui/list_dashboard.js and is called
	by *string method name* from several ERPNext list views (sales_invoice / purchase_invoice /
	payment_entry / sales_order / quotation `_list.js`) via
	`frappe.call({method: "frappe.desk.reportview.get_list_dashboard_data", ...})`.

	The upstream JSON-request-body port #40237 (commit 79816368e2) deleted this whole function.
	Because the callers reference it by string, nothing failed at import time — but every one of
	those list views would raise "Method not found" at runtime the moment a user opens it.
	"""

	def test_endpoint_exists_and_is_whitelisted(self):
		fn = getattr(frappe.get_module("frappe.desk.reportview"), "get_list_dashboard_data", None)
		self.assertIsNotNone(
			fn,
			"@dokos: frappe.desk.reportview.get_list_dashboard_data was removed; the dokos List "
			"dashboards feature and ERPNext list views call it by string name and break at runtime.",
		)
		self.assertIn(
			fn,
			frappe.whitelisted,
			"@dokos: get_list_dashboard_data must stay @frappe.whitelist()'d — it is invoked via "
			"frappe.call by string from list_dashboard.js / ERPNext *_list.js.",
		)

	def test_returns_grouped_aggregates(self):
		from frappe.desk.reportview import get_list_dashboard_data

		# group ToDo (always available) by status: exercises the real get_all/group_by path.
		results = get_list_dashboard_data(doctype="ToDo", group_by="status")
		self.assertIsInstance(
			results,
			dict,
			"@dokos: get_list_dashboard_data must return a {group_value: {count, ...}} mapping "
			"consumed by list_dashboard.js.",
		)
