# @dokos
# License: MIT. See LICENSE

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

EXTRA_TEST_RECORD_DEPENDENCIES = ["User"]


class TestReportSnapshotToggle(IntegrationTestCase):
	def test_toggle_snapshot(self):
		from frappe.core.doctype.report.report import Report

		report_name = frappe.get_all("Report", filters={"is_standard": "Yes"}, pluck="name", limit=1)[0]
		status = frappe.db.get_value("Report", report_name, "snapshot_report")
		self.addCleanup(frappe.db.set_value, "Report", report_name, "snapshot_report", status)
		self.addCleanup(frappe.set_user, "Administrator")

		def get_report():
			doc = frappe.get_doc("Report", report_name)
			doc.doctype_to_sync = []
			doc.append("doctype_to_sync", {"doc_type": "ToDo"})
			return doc

		frappe.set_user("test@example.com")
		with patch.object(Report, "get_module_method", side_effect=AttributeError):
			self.assertRaises(frappe.ValidationError, get_report().toggle_snapshot, 1)

		with patch.object(Report, "get_module_method", return_value=lambda filters: ([], [])):
			get_report().toggle_snapshot(1)
		self.assertEqual(frappe.db.get_value("Report", report_name, "snapshot_report"), 1)

		get_report().toggle_snapshot(0)
		self.assertEqual(frappe.db.get_value("Report", report_name, "snapshot_report"), 0)

		frappe.set_user("test1@example.com")
		self.assertRaises(frappe.ValidationError, get_report().toggle_snapshot, 0)
