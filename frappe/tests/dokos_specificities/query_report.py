# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — Query report execution.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import re
from pathlib import Path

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


class TestDokosCustomExportFileName(FrappeTestCase):
	"""``_export_query`` must honour a caller-supplied ``form_params.file_name``.

	The fork lets a caller name the exported file itself (origins a6a5f040d2d "Option to
	provide a custom filename in report export", 95a6267f151 "keep option to set a custom
	file name"), falling back to the translated report name — which is what upstream passes
	to ``provide_binary_file`` directly. The override reaches both exits: the direct
	download (``provide_binary_file``) and the background export, whose return value
	``run_export_query_job`` hands to ``send_report_email`` as the attached File's name.

	Upstream #42864 ("drop filter values from export file name") deleted the
	``include_filters`` suffix block that sat immediately above the ``# @dokos`` binding, and
	the port's conflict resolution swallowed the binding with it while leaving both consumers
	in place -> ``NameError: name 'file_name' is not defined`` on *every* query-report export.
	"""

	def _run_export(self, **form_params):
		from frappe.desk import query_report

		def fake_run(*args, **kwargs):
			return {
				"result": [["x"]],
				"columns": [{"label": "A", "fieldname": "a", "fieldtype": "Data", "width": 100}],
			}

		original = query_report.run
		query_report.run = fake_run
		try:
			params = frappe._dict(
				{"report_name": "ToDo", "file_format_type": "CSV", "include_indentation": 0} | form_params
			)
			return query_report._export_query(params, {}, populate_response=False)
		finally:
			query_report.run = original

	def test_custom_file_name_overrides_report_name(self):
		file_name, _extension, _content = self._run_export(file_name="Custom Export Name")

		self.assertEqual(
			file_name,
			"Custom Export Name",
			"@dokos: _export_query must name the export from form_params.file_name when the "
			"caller supplies one; dropping the binding also breaks the emailed background export.",
		)

	def test_falls_back_to_translated_report_name(self):
		file_name, _extension, _content = self._run_export()

		self.assertEqual(
			file_name,
			frappe._("ToDo"),
			"@dokos: without form_params.file_name the export falls back to the *translated* "
			"report name, matching what upstream passes to provide_binary_file.",
		)


class TestDokosQueryReportTabulatorImport(FrappeTestCase):
	"""query_report.js must import ``TabulatorDataTable`` while it instantiates it.

	The fork can render a query report grid with Tabulator instead of frappe-datatable
	("Use tabulator" on the Report, origin 8b015554a29): ``render_datatable()`` calls
	``new TabulatorDataTable(...)``, a fork-only class from ``views/reports/tabulator.js``.
	Upstream #43534 ("show prepared report errors in the report view") added a
	``const ONE_MINUTE`` on the line of the ``// @dokos`` import, and the port's conflict
	resolution replaced the import with it. The call site stayed, so every Tabulator report
	threw ``ReferenceError: TabulatorDataTable is not defined`` at render.
	"""

	def _source(self):
		js = Path(frappe.get_app_path("frappe")) / "public/js/frappe/views/reports/query_report.js"
		return js.read_text(encoding="utf-8")

	def test_tabulator_import_present_while_used(self):
		source = self._source()
		if "new TabulatorDataTable(" not in source:
			return

		self.assertTrue(
			re.search(r'^import TabulatorDataTable from "\S+/tabulator"; // @dokos$', source, re.MULTILINE),
			"@dokos: query_report.js instantiates TabulatorDataTable but no longer imports it "
			"(or the import lost its @dokos marker); Tabulator reports throw a ReferenceError.",
		)
