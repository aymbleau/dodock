# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Query report execution.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import frappe
from frappe.tests.utils import FrappeTestCase


class TestDokosRunCustomColumnsParsing(FrappeTestCase):
	"""frappe.desk.query_report.run() must parse a JSON-string ``custom_columns`` before use.

	``run()`` is ``@frappe.whitelist()`` with ``custom_columns: str | list | None``. Over the
	HTTP boundary the value arrives as a JSON *string* (the desk query report posts unsaved
	custom columns as JSON). The dokos ``# @dokos`` guard (origins f287559a15 / 4a97703a73)
	parses it with ``frappe.parse_json`` before handing it to ``generate_report_result``, which
	iterates it (``for custom_column in custom_columns: ... custom_column["fieldname"]``).

	If the string is not parsed, that loop walks the JSON string character by character and
	``custom_column["fieldname"]`` raises ``TypeError: string indices must be integers`` — every
	report run with unsaved custom columns crashes. The DuckDB-sync work (commit 87f2d3bbdb)
	dropped both ``# @dokos`` lines; this guard fails if a future refactor drops them again.
	"""

	def test_string_custom_columns_is_parsed_to_list(self):
		from frappe.desk import query_report

		captured = {}

		def fake_generate_report_result(report, filters, user, custom_columns, *args, **kwargs):
			captured["custom_columns"] = custom_columns
			return {"result": [], "columns": []}

		original = query_report.generate_report_result
		query_report.generate_report_result = fake_generate_report_result
		try:
			query_report.run(
				report_name="ToDo",
				custom_columns='[{"fieldname": "custom_col", "label": "Custom"}]',
			)
		finally:
			query_report.generate_report_result = original

		self.assertIsInstance(
			captured.get("custom_columns"),
			list,
			"@dokos: run() must frappe.parse_json a JSON-string custom_columns before passing it "
			"to generate_report_result; a raw string is iterated char-by-char and raises TypeError.",
		)
		self.assertEqual(
			captured["custom_columns"],
			[{"fieldname": "custom_col", "label": "Custom"}],
			"@dokos: parsed custom_columns must round-trip the posted JSON payload.",
		)
