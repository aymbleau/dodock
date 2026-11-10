# Copyright (c) 2026, Dokos SAS and Contributors
# License: MIT. See LICENSE
"""@dokos: report and query data for automatic emails (Auto Email Report, scheduled Notifications)."""

import datetime

import frappe
from frappe.utils import (
	add_to_date,
	get_first_day,
	get_first_day_of_week,
	get_quarter_start,
	get_year_start,
	getdate,
	today,
)

PERIOD_OFFSETS = {
	"Daily": {"days": -1},
	"Weekly": {"weeks": -1},
	"Monthly": {"months": -1},
	"Quarterly": {"months": -3},
	"Half Yearly": {"months": -6},
	"Yearly": {"years": -1},
}


def get_half_year_start(date=None) -> datetime.date:
	date = getdate(date or today())
	return datetime.date(date.year, 1 if date.month <= 6 else 7, 1)


def get_period_date_range(period: str, start_of_period: bool = False) -> tuple[str, str]:
	"""Return (from_date, to_date) of a period ending today.

	With `start_of_period`, the range starts on the first day of the current period (week,
	month…), else it starts one period before today. "Daily" always covers yesterday and today.
	"""
	to_date = today()
	if not start_of_period or period == "Daily":
		return str(getdate(add_to_date(to_date, **PERIOD_OFFSETS[period]))), to_date

	from_date = {
		"Weekly": get_first_day_of_week,
		"Monthly": get_first_day,
		"Quarterly": get_quarter_start,
		"Half Yearly": get_half_year_start,
		"Yearly": get_year_start,
	}[period](to_date)
	return str(getdate(from_date)), to_date


def run_report(report: str, filters: dict | None = None, user: str | None = None, limit: int = 100):
	"""Run a report as `user` and return (columns, rows), rows as dicts."""
	return frappe.get_doc("Report", report).get_data(
		limit=limit,
		user=user,
		filters=filters or {},
		as_dict=True,
		ignore_prepared_report=True,
		are_default_filters=False,
	)
