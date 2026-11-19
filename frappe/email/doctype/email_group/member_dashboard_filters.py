# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

from datetime import date

import frappe
from frappe import _
from frappe.utils import get_timespan_date_range, getdate


# @dokos
class MemberDashboardFilters:
	TEXT_FIELDS = {"legal_basis", "legal_basis_source", "origin_type", "relationship"}
	TEXT_OPERATORS = {"=", "!=", "like", "not like", "in", "not in", "is"}
	DATE_OPERATORS = {"=", "!=", ">", "<", ">=", "<=", "Between", "Timespan", "is"}

	def __init__(self, filters):
		self.filters = []
		if not isinstance(filters, list) or len(filters) > 50:
			self.invalid()
		for item in filters:
			if not isinstance(item, (list, tuple)) or len(item) != 3:
				self.invalid()
			field, operator, value = item
			if not isinstance(field, str) or not isinstance(operator, str):
				self.invalid()
			if field in self.TEXT_FIELDS and operator in self.TEXT_OPERATORS:
				self.filters.append((field, operator, self.text_value(operator, value)))
			elif field == "creation" and operator in self.DATE_OPERATORS:
				self.filters.append((field, operator, self.date_value(operator, value)))
			else:
				self.invalid()

	def text_value(self, operator, value):
		if operator in {"in", "not in"}:
			if not isinstance(value, list) or not value or len(value) > 50 or not all(isinstance(v, str) for v in value):
				self.invalid()
			return {v.casefold() for v in value}
		if not isinstance(value, str) or not value or (operator == "is" and value not in {"set", "not set"}):
			self.invalid()
		return value.casefold().strip("%") if operator in {"like", "not like"} else value.casefold()

	def date_value(self, operator, value):
		if operator == "is":
			if value not in ("set", "not set"):
				self.invalid()
			return value
		if operator == "Timespan":
			if not isinstance(value, str):
				self.invalid()
			span = get_timespan_date_range(value)
			if not span:
				self.invalid()
			return tuple(getdate(day) for day in span)
		values = value if operator == "Between" else [value]
		if not isinstance(values, list) or len(values) != (2 if operator == "Between" else 1):
			self.invalid()
		try:
			dates = [date.fromisoformat(day) for day in values if isinstance(day, str)]
		except ValueError:
			self.invalid()
		if len(dates) != len(values) or (operator == "Between" and dates[0] > dates[1]):
			self.invalid()
		return dates if operator == "Between" else dates[0]

	def matches(self, row):
		return all(self.matches_filter(row, field, operator, value) for field, operator, value in self.filters)

	def matches_filter(self, row, field, operator, value):
		if field == "creation":
			return self.matches_date(row.get("creation"), operator, value)
		values = self.origin_values(row) if field == "origin_type" else [row.get(field)]
		if operator == "is":
			return bool(any(values)) == (value == "set")
		context = "Email Group Member Source" if field == "origin_type" else "Email Group"
		if operator in {"like", "not like"}:
			found = any(value in (item or "").casefold() or value in _(item or "", context=context).casefold() for item in values)
		elif operator in {"in", "not in"}:
			found = any((item or "").casefold() in value for item in values)
		else:
			found = any((item or "").casefold() == value for item in values)
		return not found if operator in {"!=", "not like", "not in"} else found

	def origin_values(self, row):
		return [
			"Filter" if source["origin_type"] in ("Manual", "Generic") and source["filter_snapshot"] else source["origin_type"]
			for source in row["sources"]
		]

	def matches_date(self, value, operator, expected):
		if operator == "is":
			return bool(value) == (expected == "set")
		if not value:
			return False
		actual = getdate(value)
		if operator in {"Between", "Timespan"}:
			return expected[0] <= actual <= expected[1]
		return {"=": actual == expected, "!=": actual != expected, ">": actual > expected,
			"<": actual < expected, ">=": actual >= expected, "<=": actual <= expected}[operator]

	def invalid(self):
		frappe.throw(_("Invalid member filters.", context="Email Group"))
