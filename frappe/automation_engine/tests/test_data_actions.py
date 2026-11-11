# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE
"""@dokos: Run Report and Read Number Card actions."""

import json
from unittest.mock import patch

import frappe
from frappe.automation_engine.actions.base import AutomationParamError, get_action_registry
from frappe.automation_engine.actions.data import ReadNumberCard, RunReport
from frappe.automation_engine.dispatch import queue_trigger
from frappe.automation_engine.runner import execute_automation
from frappe.tests import IntegrationTestCase

MARKER = "_Test data action todo"


class TestDataActions(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.local.automation_actions = None
		for priority in ("High", "High", "Low"):
			frappe.get_doc({"doctype": "ToDo", "description": MARKER, "priority": priority}).insert()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.local.automation_actions = None

	def test_actions_are_registered(self):
		registry = get_action_registry()
		self.assertIn("RunReport", registry)
		self.assertIn("ReadNumberCard", registry)

	def test_run_report(self):
		# The ToDo script report lists the user's open todos and ignores the row limit.
		output = RunReport().execute(None, {"report": "ToDo", "row_limit": 2}, {})
		self.assertEqual(output["count"], 2)
		self.assertEqual(len(output["rows"]), 2)
		self.assertTrue(output["columns"])
		self.assertIn(MARKER, output["html"])
		self.assertIn("query-report/ToDo", output["report_url"])

	def test_run_report_renders_filters_and_sets_the_period(self):
		with patch("frappe.core.doctype.report.report.Report.get_data", return_value=([], [])) as get_data:
			RunReport().execute(
				None,
				{
					"report": "ToDo",
					"filters": json.dumps({"priority": "{{ payload.priority }}"}),
					"dynamic_date_period": "Monthly",
					"use_first_day_of_period": 1,
					"from_date_field": "start",
				},
				{"payload": {"priority": "High"}},
			)
		filters = get_data.call_args.kwargs["filters"]
		self.assertEqual(filters["priority"], "High")
		self.assertEqual(str(filters["start"]), str(frappe.utils.get_first_day(frappe.utils.today())))
		self.assertEqual(filters["to_date"], frappe.utils.today())

	def test_run_report_needs_report_permission(self):
		frappe.set_user("Guest")
		self.assertRaises(frappe.PermissionError, RunReport().execute, None, {"report": "ToDo"}, {})

	def test_run_report_validation(self):
		self.assertRaises(AutomationParamError, RunReport().validate, {"report": "_Unknown"}, None)
		self.assertRaises(
			AutomationParamError, RunReport().validate, {"report": "ToDo", "row_limit": 10_000}, None
		)

	def test_read_number_card(self):
		card = frappe.get_doc(
			{
				"doctype": "Number Card",
				"label": "_Test todo count",
				"type": "Document Type",
				"document_type": "ToDo",
				"function": "Count",
				"filters_json": json.dumps([["ToDo", "description", "=", MARKER]]),
			}
		).insert()
		output = ReadNumberCard().execute(
			None, {"number_card": card.name, "filters": {"priority": "High"}}, {}
		)
		self.assertEqual(output["value"], 2)
		self.assertEqual(output["formatted_value"], "2")
		self.assertEqual(output["label"], "_Test todo count")

	def test_flow_sends_a_report(self):
		flow = frappe.get_doc(
			{
				"doctype": "Automation Flow",
				"title": "_Test weekly todos",
				"trigger_type": "Manual",
				"enabled": 1,
				"actions": [
					{
						"action_type": "RunReport",
						"step_key": "todos",
						"params": json.dumps({"report": "ToDo"}),
					},
					{
						"action_type": "SendNotification",
						"params": json.dumps(
							{
								"channel": "Email",
								"recipients": ["digest@example.com"],
								"subject": "{{ steps.todos.count }} todos",
								"message": "{{ steps.todos.html }}",
							}
						),
					},
				],
			}
		).insert()
		frappe.db.delete("Email Queue")
		queue_trigger(flow.name, None, None, payload={"trigger_type": "Manual"})
		row = frappe.get_all("Automation Trigger Queue", filters={"automation": flow.name}, pluck="name")[0]
		execute_automation(row)

		run = frappe.get_last_doc("Automation Run", filters={"automation": flow.name})
		self.assertEqual(run.status, "Success", run.error_summary)
		count = run.get("steps")[0].get("output") or "{}"
		message = frappe.get_all("Email Queue", pluck="message")[0]
		self.assertIn(f"Subject: {json.loads(count)['count']} todos", message)
		self.assertIn(MARKER, message)
