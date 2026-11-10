# Copyright (c) 2026, Dokos SAS and Contributors
# License: MIT. See LICENSE
"""@dokos: data sources of scheduled notifications, and their text form for an AI model."""

import frappe
from frappe.email.report_data import get_period_date_range, run_report

DATE_RANGES = {
	"Last Day": ("Daily", False),
	"Last Week": ("Weekly", False),
	"Last Month": ("Monthly", False),
	"Last Quarter": ("Quarterly", False),
	"Last Year": ("Yearly", False),
	"Current Week": ("Weekly", True),
	"Current Month": ("Monthly", True),
	"Current Quarter": ("Quarterly", True),
	"Current Year": ("Yearly", True),
}
DEFAULT_ROW_LIMIT = 50
MAX_AI_INPUT_LENGTH = 60_000


def get_data_key(label: str) -> str:
	return frappe.scrub(label)


def collect_data(notification) -> frappe._dict:
	"""Read every data source of the notification as the current user.

	Return {key: {"label", "columns", "rows", "from_date", "to_date"}}, where each column is
	a dict with fieldname, label and fieldtype, and each row a dict.
	"""
	data = frappe._dict()
	for source in notification.data_sources:
		from_date, to_date = get_source_date_range(source)
		if source.source_type == "Report":
			columns, rows = get_report_data(source, from_date, to_date)
		else:
			columns, rows = get_query_data(source, from_date, to_date)

		data[get_data_key(source.label)] = frappe._dict(
			label=source.label, columns=columns, rows=rows, from_date=from_date, to_date=to_date
		)
	return data


def get_source_date_range(source) -> tuple[str | None, str | None]:
	if not source.date_range:
		return None, None
	period, start_of_period = DATE_RANGES[source.date_range]
	return get_period_date_range(period, start_of_period=start_of_period)


def get_report_data(source, from_date, to_date):
	filters = frappe.parse_json(source.filters) if source.filters else {}
	if from_date:
		filters[source.from_date_filter or "from_date"] = from_date
		filters[source.to_date_filter or "to_date"] = to_date

	columns, rows = run_report(
		source.report, filters=filters, user=frappe.session.user, limit=get_row_limit(source)
	)
	from frappe.desk.query_report import get_column_as_dict

	columns = [get_column_as_dict(column) for column in columns or []]
	return columns, [row for row in rows or [] if isinstance(row, dict)]


def get_query_data(source, from_date, to_date):
	filters = frappe.parse_json(source.filters) if source.filters else []
	if isinstance(filters, dict):
		filters = [
			[key, "=", value] if not isinstance(value, list | tuple) else [key, *value]
			for key, value in filters.items()
		]
	if from_date:
		filters.append([source.date_field, "between", [from_date, to_date]])

	rows = frappe.get_list(
		source.reference_doctype,
		fields=parse_fields(source.fields),
		filters=filters,
		group_by=source.group_by or None,
		order_by=source.order_by or None,
		limit=get_row_limit(source),
	)
	return get_query_columns(source.reference_doctype, rows), rows


def parse_fields(fields: str | None) -> list:
	if not fields or not fields.strip():
		return ["name"]
	if fields.strip().startswith("["):
		return frappe.parse_json(fields)
	return [field.strip() for field in fields.split(",") if field.strip()]


def get_query_columns(doctype: str, rows: list[dict]) -> list[dict]:
	if not rows:
		return []
	meta = frappe.get_meta(doctype)
	columns = []
	for fieldname in rows[0]:
		df = meta.get_field(fieldname)
		columns.append(
			frappe._dict(
				fieldname=fieldname,
				label=df.label if df else meta.get_label(fieldname),
				fieldtype=df.fieldtype if df else "Data",
				options=df.options if df else None,
			)
		)
	return columns


def get_row_limit(source) -> int:
	return frappe.utils.cint(source.row_limit) or DEFAULT_ROW_LIMIT


def data_to_markdown(data: dict) -> str:
	"""Data sources as Markdown tables, for an AI model."""
	parts = []
	for item in data.values():
		title = f"## {item.label}"
		if item.from_date:
			title += f" ({item.from_date} → {item.to_date})"
		parts.append(title)
		parts.append(rows_to_markdown(item.columns, item.rows) if item.rows else "_No data_")
	return truncate("\n\n".join(parts))


def doc_to_markdown(doc) -> str:
	"""Fields of a document as a Markdown list, for an AI model."""
	lines = [f"## {frappe._(doc.doctype)} {doc.name}"]
	for df in doc.meta.fields:
		if (
			df.fieldtype in frappe.model.no_value_fields
			or df.hidden
			or df.fieldtype in frappe.model.table_fields
		):
			continue
		value = doc.get(df.fieldname)
		if value is None or value == "":
			continue
		lines.append(f"- {frappe._(df.label)}: {format_cell(value, df)}")
	return truncate("\n".join(lines))


def rows_to_markdown(columns: list[dict], rows: list[dict]) -> str:
	columns = [column for column in columns if column.get("fieldname")]
	header = (
		"| "
		+ " | ".join(escape_cell(frappe._(column.get("label") or column.fieldname)) for column in columns)
		+ " |"
	)
	separator = "|" + "---|" * len(columns)
	body = [
		"| "
		+ " | ".join(escape_cell(format_cell(row.get(column.fieldname), column)) for column in columns)
		+ " |"
		for row in rows
	]
	return "\n".join([header, separator, *body])


def format_cell(value, df) -> str:
	if value is None:
		return ""
	try:
		return frappe.utils.strip_html_tags(str(frappe.format_value(value, df)))
	except Exception:
		return str(value)


def escape_cell(value: str) -> str:
	return str(value).replace("|", "\\|").replace("\n", " ")


def truncate(text: str) -> str:
	if len(text) <= MAX_AI_INPUT_LENGTH:
		return text
	return text[:MAX_AI_INPUT_LENGTH] + "\n\n_(truncated)_"
