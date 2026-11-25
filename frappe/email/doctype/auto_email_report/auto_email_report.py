# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE


import calendar
import datetime
import json  # @dokos
from datetime import timedelta
from email.utils import formataddr
from urllib.parse import urlencode  # @dokos

import frappe
from frappe import STANDARD_USERS, _
from frappe.desk.query_report import build_xlsx_data, get_reference_report
from frappe.email.email_body import get_formatted_html
from frappe.model.document import Document
from frappe.model.naming import append_number_if_name_exists
from frappe.utils import (
	add_to_date,
	cint,
	format_time,
	get_first_day,
	get_first_day_of_week,
	get_link_to_form,
	get_quarter_start,
	get_url_to_report,
	get_url_to_report_with_filters,  # @dokos
	get_user_display_id,
	get_year_start,
	getdate,
	global_date_format,
	now,
	now_datetime,
	today,
	validate_email_address,
)
from frappe.utils.csvutils import to_csv
from frappe.utils.pdf import get_pdf
from frappe.utils.print_utils import resolve_pdf_generator
from frappe.utils.xlsxutils import make_xlsx


class AutoEmailReport(Document):
	_DOCTYPE_NAME = "Auto Email Report"

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		data_modified_till: DF.Int
		day_of_week: DF.Literal["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
		description: DF.TextEditor | None
		dynamic_date_period: DF.Literal[
			"", "Daily", "Weekly", "Monthly", "Quarterly", "Half Yearly", "Yearly"
		]
		email_to: DF.SmallText
		enabled: DF.Check
		filter_meta: DF.Text | None
		filters: DF.Text | None
		format: DF.Literal["HTML", "XLSX", "CSV", "PDF"]
		frequency: DF.Literal["Daily", "Weekdays", "Weekly", "Monthly"]
		from_date_field: DF.Literal[None]
		no_of_rows: DF.Int
		reference_report: DF.Data | None
		report: DF.Link
		report_type: DF.ReadOnly | None
		send_if_data: DF.Check
		sender: DF.Link | None
		to_date_field: DF.Literal[None]
		use_first_day_of_period: DF.Check
		user: DF.Link
	# end: auto-generated types

	def autoname(self):
		self.name = _(self.report)
		if frappe.db.exists("Auto Email Report", self.name):
			self.name = append_number_if_name_exists("Auto Email Report", self.name)

	def validate(self):
		self.validate_user_permission()
		self.validate_report_count()
		self.validate_emails()
		self.validate_report_format()
		self.validate_mandatory_fields()

	def validate_user_permission(self):
		user = frappe.session.user
		if not self.user or self.user == user:
			return

		if self.user not in STANDARD_USERS and "System Manager" in frappe.get_roles(user):
			return

		if frappe.has_permission("User", "impersonate", user=user):
			return

		frappe.throw(
			_("{0} is not allowed to generate this report based on the permissions of {1}.").format(
				frappe.bold(get_user_display_id(user)), frappe.bold(get_user_display_id(self.user))
			),
			frappe.PermissionError,
			title=_("Not Permitted"),
		)

	@property
	def sender_email(self):
		return frappe.db.get_value("Email Account", self.sender, "email_id")

	def validate_emails(self):
		"""Cleanup list of emails"""
		if "," in self.email_to:
			self.email_to.replace(",", "\n")

		valid = []
		for email in self.email_to.split():
			if email:
				validate_email_address(email, True)
				valid.append(email)

		self.email_to = "\n".join(valid)

	def validate_report_count(self):
		count = frappe.db.count("Auto Email Report", {"user": self.user, "enabled": 1})

		max_reports_per_user = (
			cint(frappe.local.conf.max_reports_per_user)  # kept for backward compatibilty
			or cint(frappe.get_system_settings("max_auto_email_report_per_user"))
			or 20
		)

		if count > max_reports_per_user + (-1 if self.flags.in_insert else 0):
			msg = _("Only {0} emailed reports are allowed per user.").format(max_reports_per_user)
			msg += " " + _("To allow more reports update limit in System Settings.")
			frappe.throw(msg, title=_("Report limit reached"))

	def validate_report_format(self):
		"""check if user has select correct report format"""
		valid_report_formats = ["HTML", "XLSX", "CSV", "PDF"]
		if self.format not in valid_report_formats:
			frappe.throw(
				_("{0} is not a valid report format. Report format should one of the following {1}").format(
					frappe.bold(self.format), frappe.bold(", ".join(valid_report_formats))
				)
			)

	def validate_mandatory_fields(self):
		# Check if all Mandatory Report Filters are filled by the User
		filters = frappe.parse_json(self.filters) if self.filters else {}
		report = get_reference_report(frappe.get_doc("Report", self.report))
		if report.validate_filters:
			report.get_validated_filters(filters, self.user)
			return

		filter_meta = frappe.parse_json(self.filter_meta) if self.filter_meta else {}
		throw_list = [
			meta["label"]
			for meta in filter_meta
			if (meta.get("reqd") and (not meta.get("hidden"))) and not filters.get(meta["fieldname"])
		]
		if throw_list:
			frappe.throw(
				title=_("Missing Filters Required"),
				msg=_("Following Report Filters have missing values:")
				+ "<br><br><ul><li>"
				+ " <li>".join(throw_list)
				+ "</ul>",
			)

	def get_report_content(self):
		"""Return file for the report in given format."""
		report = frappe.get_doc("Report", self.report)

		self.filters = frappe.parse_json(self.filters) if self.filters else {}

		if self.report_type == "Report Builder" and self.data_modified_till:
			self.filters["modified"] = (
				">",
				now_datetime() - timedelta(hours=self.data_modified_till),
			)

		if self.report_type != "Report Builder" and self.dynamic_date_filters_set():
			self.prepare_dynamic_filters()

		columns, data = report.get_data(
			limit=self.no_of_rows or 100,
			user=self.user,
			filters=self.filters,
			as_dict=True,
			ignore_prepared_report=True,
			are_default_filters=False,
		)

		# add serial numbers
		columns.insert(0, frappe._dict(fieldname="sr", label=_("Sr"), fieldtype="Int", width="30px"))
		for i in range(len(data)):
			data[i]["sr"] = i + 1

		if len(data) == 0 and self.send_if_data:
			return None

		if self.format == "HTML":
			columns, data = make_links(columns, data)

			columns = update_field_types(columns)
			return self.get_html_table(columns, data)

		elif self.format in ("XLSX", "CSV"):
			report_data = frappe._dict(
				{
					"report_name": self.report,
					"filters": self.filters,
					"columns": columns,
					"result": data,
				}
			)
			is_excel = self.format == "XLSX"

			xlsx_data, column_widths, styles = build_xlsx_data(
				report_data, include_indentation=1, build_styles=is_excel
			)

			if is_excel:
				xlsx_file = make_xlsx(
					xlsx_data, "Auto Email Report", column_widths=column_widths, styles=styles
				)

				return xlsx_file.getvalue()

			else:
				return to_csv(xlsx_data)

		elif self.format == "PDF":
			columns, data = make_links(columns, data)
			columns = update_field_types(columns)
			options = {"shrink-to-fit": True}

			if len(columns) > 8:
				options["orientation"] = "landscape"
			html = get_formatted_html(subject=self.name, message=self.get_html_table(columns, data))
			return get_pdf(html, options, pdf_generator=resolve_pdf_generator())

		else:
			frappe.throw(_("Invalid Output Format"))

	def get_html_table(self, columns=None, data=None):
		date_time = global_date_format(now()) + " " + format_time(now())
		report_doctype = frappe.db.get_value("Report", self.report, "ref_doctype")

		return frappe.render_template(
			"frappe/templates/emails/auto_email_report.html",
			{
				"title": self.name,
				"description": self.description,
				"date_time": date_time,
				"columns": columns,
				"data": data,
				"report_url": self.get_report_url(report_doctype),  # @dokos
				"report_name": self.report,
				"edit_report_settings": get_link_to_form("Auto Email Report", self.name),
			},
		)

	# @dokos: the report link carries the filters used for the email
	def get_report_url(self, report_doctype=None):
		"""Return the URL of the report, with the filters used for this email.

		Report Builder reports open their saved view, so they keep the plain URL.
		"""
		filters = frappe.parse_json(self.filters) if self.filters else {}
		filters = {key: value for key, value in filters.items() if value not in (None, "", [])}
		if self.report_type == "Report Builder" or not filters:
			return get_url_to_report(self.report, self.report_type, report_doctype)

		# the query report parses values that start with "[" as JSON (multi-select filters)
		query_string = urlencode(
			{
				key: json.dumps(value, default=str) if isinstance(value, list | tuple) else str(value)
				for key, value in filters.items()
			}
		)
		return get_url_to_report_with_filters(self.report, query_string, self.report_type, report_doctype)

	def get_file_name(self):
		return "{}.{}".format(self.report.replace(" ", "-").replace("/", "-"), self.format.lower())

	def prepare_dynamic_filters(self):
		self.filters = frappe.parse_json(self.filters)
		# @dokos: shared with the Run Report automation action
		from_date, to_date = get_period_date_range(self.dynamic_date_period, self.use_first_day_of_period)
		self.set_date_filters(from_date, to_date)

	def set_date_filters(self, from_date, to_date):
		self.filters[self.from_date_field] = from_date
		self.filters[self.to_date_field] = to_date

	def send(self):
		if self.filter_meta and not self.filters:
			frappe.throw(_("Please set filters value in Report Filter table."))

		data = self.get_report_content()
		if not data:
			return

		attachments = None
		if self.format == "HTML":
			message = data
		else:
			message = self.get_html_table()

		if self.format != "HTML":
			attachments = [{"fname": self.get_file_name(), "fcontent": data}]

		frappe.sendmail(
			recipients=self.email_to.split(),
			sender=formataddr((self.sender, self.sender_email)) if self.sender else "",
			subject=self.name,
			message=message,
			attachments=attachments,
			reference_doctype=self.doctype,
			reference_name=self.name,
			queue_separately=True,
		)

	def dynamic_date_filters_set(self):
		return self.dynamic_date_period and self.from_date_field and self.to_date_field


@frappe.whitelist()
def download(name: str):
	"""Download report locally"""
	auto_email_report = frappe.get_doc("Auto Email Report", name)
	auto_email_report.check_permission()
	auto_email_report.validate_user_permission()
	data = auto_email_report.get_report_content()

	if not data:
		frappe.msgprint(_("No Data"))
		return

	frappe.local.response.filecontent = data
	frappe.local.response.type = "download"
	frappe.local.response.filename = auto_email_report.get_file_name()


@frappe.whitelist()
def send_now(name: str):
	"""Send Auto Email report now"""
	auto_email_report = frappe.get_doc("Auto Email Report", name)
	auto_email_report.check_permission()
	auto_email_report.validate_user_permission()
	auto_email_report.send()


def send_daily():
	"""Check reports to be sent daily"""

	enabled_reports = frappe.get_all(
		"Auto Email Report",
		filters={"enabled": 1, "frequency": ("in", ("Daily", "Weekdays", "Weekly"))},
	)

	for report in enabled_reports:
		frappe.enqueue(
			"frappe.email.doctype.auto_email_report.auto_email_report.process_auto_email_report",
			report=report,
			queue="long",
		)


def process_auto_email_report(report):
	"""Process and send the Auto Email Report based on frequency"""

	current_day = calendar.day_name[now_datetime().weekday()]

	auto_email_report = frappe.get_doc("Auto Email Report", report.name)

	# if not correct weekday, skip
	if auto_email_report.frequency == "Weekdays":
		if current_day in ("Saturday", "Sunday"):
			return
	elif auto_email_report.frequency == "Weekly":
		if auto_email_report.day_of_week != current_day:
			return
	try:
		auto_email_report.send()
	except Exception:
		auto_email_report.log_error(f"Failed to send {auto_email_report.name} Auto Email Report")


def send_monthly():
	"""Check reports to be sent monthly"""
	for report in frappe.get_docs("Auto Email Report", filters={"enabled": 1, "frequency": "Monthly"}):
		report.send()


def make_links(columns, data):
	for row in data:
		doc_name = row.get("name")
		for col in columns:
			if not row.get(col.fieldname):
				continue

			if col.fieldtype == "Link":
				if col.options and col.options != "Currency":
					row[col.fieldname] = get_link_to_form(col.options, row[col.fieldname])
			elif col.fieldtype == "Dynamic Link":
				if col.options and row.get(col.options):
					row[col.fieldname] = get_link_to_form(row[col.options], row[col.fieldname])
			elif col.fieldtype == "Currency":
				doc = None
				if doc_name and col.get("parent") and not frappe.get_meta(col.parent).istable:
					if frappe.db.exists(col.parent, doc_name):
						doc = frappe.get_doc(col.parent, doc_name)

				# Pass the Document to get the currency based on docfield option
				row[col.fieldname] = frappe.format_value(row[col.fieldname], col, doc=doc)

	return columns, data


def update_field_types(columns):
	for col in columns:
		if col.fieldtype in ("Link", "Dynamic Link", "Currency") and col.options != "Currency":
			col.fieldtype = "Data"
			col.options = ""
	return columns


DATE_FORMAT = "%Y-%m-%d"


def get_half_year_start(as_str=False):
	"""
	Returns the first day of the current half-year based on the current date.
	"""
	today_date = getdate(today())
	# @dokos: the second half-year starts on 1 July of the current year, not the next one
	result_date = datetime.date(today_date.year, 1 if today_date.month <= 6 else 7, 1)
	return result_date if not as_str else result_date.strftime(DATE_FORMAT)


# @dokos: shared with the Run Report automation action
PERIOD_OFFSETS = {
	"Daily": {"days": -1},
	"Weekly": {"weeks": -1},
	"Monthly": {"months": -1},
	"Quarterly": {"months": -3},
	"Half Yearly": {"months": -6},
	"Yearly": {"years": -1},
}


def get_period_date_range(period: str, use_first_day_of_period=False) -> tuple[str, str]:
	"""Return (from_date, to_date) of a period that ends today.

	With `use_first_day_of_period`, the range starts on the first day of the current week,
	month, etc. Else it starts one period before today. "Daily" always starts yesterday.
	"""
	to_date = today()
	if not use_first_day_of_period or period == "Daily":
		return add_to_date(to_date, **PERIOD_OFFSETS[period]), to_date

	from_date = {
		"Weekly": lambda: get_first_day_of_week(to_date, as_str=True),
		"Monthly": lambda: get_first_day(to_date, as_str=True),
		"Quarterly": lambda: get_quarter_start(to_date, as_str=True),
		"Half Yearly": lambda: get_half_year_start(as_str=True),
		"Yearly": lambda: get_year_start(to_date, as_str=True),
	}[period]()
	return from_date, to_date
