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


class TestDokosReportPrintDefaultsPort(FrappeTestCase):
	"""The frappe#45229 port (!13074, print defaults on standard reports) was resolved with
	``-Xtheirs`` against an intermediate upstream revision. It dropped two lines that the final
	upstream PR keeps:

	- ``FRAMEWORK_FILTER_KEYS`` in report.py, still read by ``get_validated_filters()``:
	  every run of a report with "Validate Filters" set raised ``NameError``.
	- ``snapshot_report`` in ``import_file.ignore_values["Report"]`` (``# @dokos``, 4161fe78675):
	  a migrate reset the site's snapshot switch on every standard report.
	"""

	def test_validated_filters_keep_framework_keys(self):
		from frappe.core.doctype.report.report import Report

		report = frappe._dict(filters=[])
		validated = Report.get_validated_filters(
			report, {"translate_data": 1, "prepared_report_name": "x"}, "Administrator"
		)
		self.assertEqual(validated, {"translate_data": 1, "prepared_report_name": "x"})

	def test_migrate_keeps_site_snapshot_switch(self):
		from frappe.modules.import_file import ignore_values

		self.assertIn(
			"snapshot_report",
			ignore_values["Report"],
			"@dokos: a migrate must not reset the snapshot switch the site set on a standard report.",
		)
		self.assertIn("site_print_defaults", ignore_values["Report"])


class TestDokosAutoEmailReportUrlFilters(FrappeTestCase):
	"""@dokos: an Auto Email Report links to its report with the email's filters.

	``AutoEmailReport.get_report_url`` builds the link with ``get_url_to_report_with_filters``,
	imported from ``frappe.utils``. The frappe#48330 port (!13632, -Xtheirs) replaced that
	import with upstream's ``get_user_display_id`` while the call stayed: a ``NameError`` on
	every report email with filters. ``test_report_url_has_filters`` in the upstream test
	file covers it too, but goes with the file.
	"""

	def test_report_url_carries_filters(self):
		report = frappe.new_doc("Auto Email Report")
		report.report = "Permitted Documents For User"
		report.report_type = "Script Report"
		report.filters = frappe.as_json({"user": "Administrator", "doctype": "DocType"})

		url = report.get_report_url()

		self.assertIn("/desk/query-report/Permitted%20Documents%20For%20User?", url)
		self.assertIn("user=Administrator", url)
