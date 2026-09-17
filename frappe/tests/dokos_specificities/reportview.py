# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Report view / List dashboards.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

from unittest.mock import patch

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

	def test_card_sums_its_own_aggregate_field(self):
		from frappe.desk.reportview import get_list_dashboard_data

		for day, rate in (("2099-01-01", 2), ("2099-01-02", 3)):
			frappe.get_doc(
				doctype="Currency Exchange",
				date=day,
				from_currency="JPY",
				to_currency="CHF",
				exchange_rate=rate,
			).insert()

		results = get_list_dashboard_data(
			doctype="Currency Exchange",
			group_by="from_currency",
			filters=[["Currency Exchange", "date", ">=", "2099-01-01"]],
			cards=[{"field": "from_currency", "value": "JPY", "aggregate_field": "exchange_rate"}],
		)
		self.assertEqual(
			(results["JPY"]["count"], results["JPY"].get("total")),
			(2, 5),
			"@dokos: a card's own aggregate_field must be summed over its rows, e.g. the amount "
			"due on the invoice list's Unpaid card.",
		)


class TestDokosBulkDeleteSuccessMessage(FrappeTestCase):
	"""The bulk-delete success msgprint must stay translatable *and* translate the doctype name.

	Upstream builds it from an f-string (origin) then, in #41522, from a `{0}/{1}` template with a
	raw `doctype`. Dokos fixed the same line earlier (760e41678e) with two differences that both
	matter on a French desk:

	* `_(doctype)` — the doctype label is translated, like the progress title a few lines above
	  (`_("Deleting {0}").format(_(doctype))`); without it a French user reads
	  "0 enregistrement(s) supprimé(s) du type de document ToDo".
	* the msgid keeps the `{}` placeholders it was extracted with — `frappe/locale/fr.po` carries
	  `msgid "Deleted {} records from {} doctype"`, so switching to `{0}/{1}` orphans the entry
	  and the message falls back to English.

	Porting #41522 (commit 133e72b0b8) took upstream's line verbatim, dropping both along with the
	`# @dokos` marker — Mode B: it compiles, the delete works, only the confirmation regresses.
	"""

	def test_success_message_translates_doctype_and_keeps_msgid(self):
		from frappe.desk import reportview

		msgids = []
		messages = []

		def fake_translate(msg, *args, **kwargs):
			msgids.append(msg)
			return {"ToDo": "Tâche"}.get(msg, msg)

		# empty item list: no document is touched, the loop is skipped and delete_bulk goes
		# straight to the success branch we are guarding.
		with (
			patch.object(reportview, "_", fake_translate),
			patch.object(frappe, "msgprint", lambda msg, **kwargs: messages.append(msg)),
		):
			reportview.delete_bulk("ToDo", [])

		self.assertIn(
			"Deleted {} records from {} doctype",
			msgids,
			"@dokos: the bulk-delete success msgid must keep its `{}` placeholders — it is the "
			"msgid extracted in frappe/locale/*.po; renumbering it to {0}/{1} orphans every "
			"existing translation.",
		)
		self.assertEqual(
			messages,
			["Deleted 0 records from Tâche doctype"],
			"@dokos: the bulk-delete success message must interpolate `_(doctype)`, not the raw "
			"doctype name, so the doctype label is translated like in the progress title above.",
		)
