# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Report view / List dashboards.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

from pathlib import Path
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

		for retry in (2, 3):
			frappe.get_doc(
				doctype="Email Queue",
				status="Not Sent",
				reference_name="list-dashboard-card-test",
				retry=retry,
			).insert(ignore_permissions=True)

		results = get_list_dashboard_data(
			doctype="Email Queue",
			group_by="status",
			filters=[["Email Queue", "reference_name", "=", "list-dashboard-card-test"]],
			cards=[{"field": "status", "value": "Not Sent", "aggregate_field": "retry"}],
		)
		self.assertEqual(
			(results["Not Sent"]["count"], results["Not Sent"].get("total")),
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


class TestDokosStandardReportColumns(FrappeTestCase):
	"""Report.build_standard_report_columns must build every column of a saved Report Builder report.

	The fork keeps its own body for this method (origin 6130e29b5fa, repaired in 20e3625c4f7):
	one `field` variable, three branches — a DocField, an aggregate column, a standard field
	labelled through `meta.get_label`. Upstream's body differs (a `column` variable and a
	`get_default_df` branch), so every upstream change to the aggregate branch conflicts here.

	Porting #44219 (several group-by fields / aggregates, MR !11668) resolved the conflict by
	keeping the fork's `elif fieldname == DEFAULT_AGGREGATE_FIELDNAME:` branch — which calls
	`get_group_by_column_field(group_by_args, ...)`, both names deleted by the same port — and
	pasting upstream's `column = ...` branch under a loop that appends `field`. Result: NameError
	on any grouped report, UnboundLocalError on any report with a standard field (`name`,
	`creation`, ...) — i.e. Auto Email Report and every saved report run through `get_data`.
	"""

	def _columns(self, fieldnames):
		from frappe.core.doctype.report.report import get_group_by_field
		from frappe.desk.reportview import get_aggregate_fieldname

		aggregates = [
			{"aggregate_function": "count"},
			{"aggregate_function": "sum", "aggregate_on": "`tabUser`.`simultaneous_sessions`"},
		]
		aggregate_fields = {
			get_aggregate_fieldname(i): get_group_by_field(aggregate, get_aggregate_fieldname(i))
			for i, aggregate in enumerate(aggregates)
		}

		return frappe.new_doc("Report").build_standard_report_columns(
			[[fieldname, "User"] for fieldname in fieldnames], aggregate_fields, "`tabUser`.`user_type`"
		)

	def test_standard_field_column_is_built(self):
		columns = self._columns(["name", "user_type"])

		self.assertEqual([c.fieldname for c in columns], ["name", "user_type"])
		self.assertEqual(
			columns[0].label,
			frappe.get_meta("User").get_label("name"),
			"@dokos: a standard field (no DocField) is labelled through meta.get_label",
		)

	def test_every_aggregate_column_is_built(self):
		columns = self._columns(["user_type", "_aggregate_column", "_aggregate_column_1"])

		self.assertEqual(
			[(c.fieldname, c.fieldtype) for c in columns[1:]],
			[("_aggregate_column", "Int"), ("_aggregate_column_1", "Int")],
			"@dokos: each aggregate alias (`_aggregate_column`, `_aggregate_column_1`, ...) must "
			"resolve to its own field info, not only the first one",
		)


class TestDokosGroupByButton(FrappeTestCase):
	"""The report view "Group By" button keeps the fork's size and its translated plain-text label.

	Two untagged fork tweaks in frappe/public/js/frappe/ui/group_by/group_by.js, both replaced by
	upstream's lines when #44219 (MR !11668) rewrote the file:

	* `btn-xs` (origin 51b0942b5b9): the fork moves the selector into `.filter-section`, next to
	  the `btn-xs` filter buttons; upstream's `btn-sm` makes it taller than its neighbours.
	* the label is `__("Grouped by {0}")` set with `.text()` and reused as the tooltip (origin
	  0dc707950a9). Upstream's msgid embeds markup ("Grouped by <span ...>{0}</b>") and adds a
	  "Results are Grouped by {0}" title; frappe/locale/fr.po carries neither, so a French desk
	  falls back to English on the one button that says what the report is grouped by.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		app_path = Path(frappe.get_app_path("frappe"))
		cls.source = (app_path / "public/js/frappe/ui/group_by/group_by.js").read_text(encoding="utf-8")
		cls.fr_po = (app_path / "locale/fr.po").read_text(encoding="utf-8")

	def test_button_label_uses_the_translated_msgid(self):
		self.assertIn('__("Grouped by {0}", [', self.source)
		self.assertIn('msgid "Grouped by {0}"', self.fr_po)
		self.assertIn('.find(".button-label").text(button_label)', self.source)
		for upstream_only in ('__("Grouped by <span', '__("Results are Grouped by'):
			self.assertNotIn(
				upstream_only,
				self.source,
				"@dokos: upstream's msgid has no entry in fr.po; keep the fork's plain-text label",
			)

	def test_buttons_match_the_filter_section_size(self):
		self.assertIn('find(".page-form .filter-section").prepend(', self.source)
		self.assertRegex(self.source, r'class="btn btn-default btn-xs group-by-button')
		self.assertNotRegex(
			self.source,
			r"btn-sm group-by-(x-)?button",
			"@dokos: the group-by buttons sit beside the `btn-xs` filter buttons",
		)


class TestDokosGroupByCountTrackingFields(FrappeTestCase):
	"""`get_group_by_count` accepts the fork's tracking columns (_submitted, _submitted_by, _printed).

	frappe/desk/listview.py checks the group-by field against `get_tracking_fields(meta)` (origin
	73d22d13439). The assignee group-by port #48281 (MR !13579) resolved its import conflict to
	upstream's line and dropped `get_tracking_fields` from the import, while the check stayed:
	NameError on every sidebar group-by count whose field is not a regular docfield.
	"""

	def test_listview_imports_get_tracking_fields(self):
		from frappe.desk import listview
		from frappe.model import get_tracking_fields

		self.assertIs(getattr(listview, "get_tracking_fields", None), get_tracking_fields)

	def test_tracking_field_on_a_doctype_without_it_is_refused_not_a_name_error(self):
		from frappe.desk.listview import get_group_by_count

		# ToDo is not submittable: `_submitted_by` reaches the tracking-field check and is refused.
		with self.assertRaises(ValueError):
			get_group_by_count("ToDo", [], "_submitted_by")
