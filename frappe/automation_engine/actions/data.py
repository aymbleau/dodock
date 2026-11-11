# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE
"""@dokos: actions that read data, so that later steps can send it or summarise it.

A step's output is available to the next steps as `context.steps.<step key>` (and
`steps.<step key>` in Jinja): for example `{{ steps.sales.html }}` in a Send Notification message.
"""

from typing import ClassVar

import frappe
from frappe import _
from frappe.automation_engine.actions.base import AutomationAction, AutomationParamError, render_value
from frappe.utils import cint, flt, get_url_to_report

PERIODS = ("Daily", "Weekly", "Monthly", "Quarterly", "Half Yearly", "Yearly")
DEFAULT_ROW_LIMIT = 100
MAX_ROW_LIMIT = 500
REPORT_FUNCTIONS = {
	"Sum": sum,
	"Average": lambda values: sum(values) / len(values) if values else 0,
	"Minimum": lambda values: min(values, default=0),
	"Maximum": lambda values: max(values, default=0),
}


def render_filters(value, doc, context, fieldname="filters"):
	"""Parse a JSON filters param and render the Jinja in each of its values."""
	if not value:
		return {}
	filters = (
		value if isinstance(value, dict | list) else frappe.parse_json(render_value(value, doc, context))
	)
	if isinstance(filters, dict):
		return {key: render_value(item, doc, context) for key, item in filters.items()}
	if isinstance(filters, list):
		return filters
	raise AutomationParamError(_("Filters must be a JSON object or list"), fieldname=fieldname)


def get_permitted_report(name):
	"""Report.get_data() checks no permission and a script report reads the database directly,
	so the flow's execution user goes through the same checks as the report view."""
	from frappe.desk.query_report import get_report_doc

	get_report_doc(name)
	return frappe.get_doc("Report", name)


class RunReport(AutomationAction):
	action_type = "RunReport"
	label = "Run Report"
	description = "Run a report and give its rows to the next steps."
	requires_document = False
	output_schema: ClassVar[dict] = {
		"columns": {"type": "list"},
		"rows": {"type": "list"},
		"count": {"type": "int"},
		"from_date": {"type": "date"},
		"to_date": {"type": "date"},
		"html": {"type": "html"},
		"report_url": {"type": "url"},
	}
	params_schema: ClassVar[list] = [
		{"fieldname": "report", "label": "Report", "fieldtype": "Link", "options": "Report", "reqd": 1},
		{"fieldname": "filters", "label": "Filters", "fieldtype": "JSON", "templatable": 1},
		{
			"fieldname": "dynamic_date_period",
			"label": "Period",
			"fieldtype": "Select",
			"options": "\n" + "\n".join(PERIODS),
		},
		{
			"fieldname": "use_first_day_of_period",
			"label": "From the first day of the period",
			"fieldtype": "Check",
		},
		{"fieldname": "from_date_field", "label": "From Date Filter", "fieldtype": "Data"},
		{"fieldname": "to_date_field", "label": "To Date Filter", "fieldtype": "Data"},
		{"fieldname": "row_limit", "label": "Row Limit", "fieldtype": "Int"},
	]

	def validate(self, params, doctype):
		if not params.get("report") or not frappe.db.exists("Report", params["report"]):
			raise AutomationParamError(_("Unknown Report"), fieldname="report")
		if params.get("dynamic_date_period") and params["dynamic_date_period"] not in PERIODS:
			raise AutomationParamError(_("Unknown period"), fieldname="dynamic_date_period")
		if cint(params.get("row_limit")) > MAX_ROW_LIMIT:
			raise AutomationParamError(
				_("A step can read {0} rows at most").format(MAX_ROW_LIMIT), fieldname="row_limit"
			)

	def execute(self, doc, params, context):
		from frappe.email.doctype.auto_email_report.auto_email_report import get_period_date_range

		report = get_permitted_report(params["report"])
		filters = render_filters(params.get("filters"), doc, context)
		from_date = to_date = None
		if params.get("dynamic_date_period"):
			from_date, to_date = get_period_date_range(
				params["dynamic_date_period"], params.get("use_first_day_of_period")
			)
			filters[params.get("from_date_field") or "from_date"] = from_date
			filters[params.get("to_date_field") or "to_date"] = to_date

		limit = cint(params.get("row_limit")) or DEFAULT_ROW_LIMIT
		columns, rows = report.get_data(
			filters=filters,
			limit=limit,
			user=frappe.session.user,
			as_dict=True,
			ignore_prepared_report=True,
			are_default_filters=False,
		)
		columns = [frappe._dict(column) for column in columns or [] if isinstance(column, dict)]
		# Script reports ignore the limit.
		rows = [row for row in rows or [] if isinstance(row, dict)][:limit]
		report_url = get_url_to_report(report.name, report.report_type, report.ref_doctype)
		return {
			"detail": _("{0}: {1} rows").format(report.name, len(rows)),
			"columns": [
				{key: column.get(key) for key in ("fieldname", "label", "fieldtype", "options")}
				for column in columns
			],
			"rows": frappe.parse_json(frappe.as_json(rows)),
			"count": len(rows),
			"from_date": from_date,
			"to_date": to_date,
			"html": get_report_html(report.name, columns, rows, report_url),
			"report_url": report_url,
		}


def get_report_html(title, columns, rows, report_url):
	"""The table of an Auto Email Report, without its settings link."""
	from frappe.email.doctype.auto_email_report.auto_email_report import make_links, update_field_types
	from frappe.utils import format_time, global_date_format, now

	columns, rows = make_links(columns, [frappe._dict(row) for row in rows])
	return frappe.render_template(
		"frappe/templates/emails/auto_email_report.html",
		{
			"title": _(title),
			"date_time": f"{global_date_format(now())} {format_time(now())}",
			"columns": update_field_types(columns),
			"data": rows,
			"report_url": report_url,
			"report_name": _(title),
		},
	)


class ReadNumberCard(AutomationAction):
	action_type = "ReadNumberCard"
	label = "Read Number Card"
	description = "Read the value of a number card."
	requires_document = False
	output_schema: ClassVar[dict] = {
		"label": {"type": "str"},
		"value": {"type": "float"},
		"formatted_value": {"type": "str"},
	}
	params_schema: ClassVar[list] = [
		{
			"fieldname": "number_card",
			"label": "Number Card",
			"fieldtype": "Link",
			"options": "Number Card",
			"reqd": 1,
		},
		# Replaces the card's dynamic filters, which are browser expressions.
		{"fieldname": "filters", "label": "Extra Filters", "fieldtype": "JSON", "templatable": 1},
	]

	def validate(self, params, doctype):
		card_type = frappe.db.get_value("Number Card", params.get("number_card"), "type")
		if not card_type:
			raise AutomationParamError(_("Unknown Number Card"), fieldname="number_card")
		if card_type == "Custom":
			raise AutomationParamError(
				_("Custom number cards cannot be read by a flow"), fieldname="number_card"
			)

	def execute(self, doc, params, context):
		card = frappe.get_doc("Number Card", params["number_card"])
		card.check_permission("read")
		extra = render_filters(params.get("filters"), doc, context)
		if card.type == "Report":
			value, df = self.report_value(card, extra)
		else:
			value, df = self.doctype_value(card, extra)
		formatted = frappe.format_value(value, df) if df else str(value)
		label = _(card.label)
		return {
			"detail": f"{label}: {formatted}",
			"label": label,
			"value": value,
			"formatted_value": formatted,
		}

	def doctype_value(self, card, extra):
		from frappe.desk.doctype.number_card.number_card import get_result

		filters = frappe.parse_json(card.filters_json or "[]")
		filters += [
			[card.document_type, key, *value]
			if isinstance(value, list)
			else [card.document_type, key, "=", value]
			for key, value in (extra.items() if isinstance(extra, dict) else [])
		]
		if isinstance(extra, list):
			filters += extra
		value = get_result(card.as_dict(), filters)
		df = None
		if card.function != "Count" and card.aggregate_function_based_on:
			df = frappe.get_meta(card.document_type).get_field(card.aggregate_function_based_on)
		return value, df

	def report_value(self, card, extra):
		report = get_permitted_report(card.report_name)
		filters = {
			**frappe.parse_json(card.filters_json or "{}"),
			**(extra if isinstance(extra, dict) else {}),
		}
		columns, rows = report.get_data(
			filters=filters,
			user=frappe.session.user,
			as_dict=True,
			ignore_prepared_report=True,
			are_default_filters=False,
		)
		values = [flt(row.get(card.report_field)) for row in rows or [] if isinstance(row, dict)]
		value = REPORT_FUNCTIONS[card.report_function or "Sum"](values)
		df = next(
			(
				frappe._dict(column)
				for column in columns or []
				if isinstance(column, dict) and column.get("fieldname") == card.report_field
			),
			None,
		)
		return value, df


DATA_ACTIONS = [RunReport, ReadNumberCard]
