# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE
"""@dokos: Trigger Notification action, and the move of repeating Notifications to flows."""

import json
from unittest.mock import patch

import frappe
from frappe.automation_engine.actions.base import AutomationParamError
from frappe.automation_engine.actions.notification import TriggerNotification
from frappe.automation_engine.runner import execute_automation
from frappe.automation_engine.scheduler import process_date_based
from frappe.tests import IntegrationTestCase

NOTIFICATION = "_Test automation reminder"
RECIPIENT = "reminder@example.com"


def make_notification(**kwargs):
	return frappe.get_doc(
		{
			"doctype": "Notification",
			"name": NOTIFICATION,
			"subject": "Reminder {{ automation.payload.occurrence }}",
			"document_type": "ToDo",
			"event": "Automation",
			"channel": "Email",
			"message": "Reminder for {{ doc.description }}",
			"recipients": [{"cc": RECIPIENT}],
			**kwargs,
		}
	).insert()


class TestTriggerNotification(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.local.automation_actions = None
		self.enterContext(patch.dict(frappe.conf, {"mute_notifications": 0}))
		frappe.db.delete("Email Queue")
		self.todo = frappe.get_doc(
			{"doctype": "ToDo", "description": "_Test pay the invoice", "date": frappe.utils.today()}
		).insert()

	def tearDown(self):
		frappe.db.rollback()
		frappe.local.automation_actions = None

	def subjects(self):
		return [
			message.split("Subject: ")[1].split("\r\n")[0]
			for message in frappe.get_all("Email Queue", pluck="message")
		]

	def test_sends_the_notification_with_the_flow_payload(self):
		make_notification()
		TriggerNotification().execute(
			self.todo, {"notification": NOTIFICATION}, {"payload": {"occurrence": 2}}
		)
		self.assertEqual(self.subjects(), ["Reminder 2"])

	def test_respects_the_notification_condition(self):
		make_notification(condition="doc.status == 'Closed'")
		TriggerNotification().execute(self.todo, {"notification": NOTIFICATION}, {})
		self.assertEqual(self.subjects(), [])

	def test_notification_must_target_the_flow_doctype(self):
		make_notification()
		action = TriggerNotification()
		action.validate({"notification": NOTIFICATION}, "ToDo")
		self.assertRaises(AutomationParamError, action.validate, {"notification": NOTIFICATION}, "Note")
		self.assertRaises(AutomationParamError, action.validate, {"notification": "_Unknown"}, "ToDo")

	def test_repeated_reminder(self):
		"""Every 7 days after the date, 3 times: the third reminder is due 14 days after the date."""
		make_notification()
		self.todo.db_set("date", frappe.utils.add_days(frappe.utils.today(), -14))
		flow = frappe.get_doc(
			{
				"doctype": "Automation Flow",
				"title": "_Test repeated reminder",
				"document_type": "ToDo",
				"trigger_type": "Date Based",
				"date_field": "date",
				"date_offset": 0,
				"date_direction": "After",
				"rrule": "FREQ=WEEKLY;COUNT=3",
				"filters": json.dumps([["ToDo", "name", "=", self.todo.name]]),
				"enabled": 1,
				"actions": [
					{
						"action_type": "TriggerNotification",
						"params": json.dumps({"notification": NOTIFICATION}),
					}
				],
			}
		).insert()
		process_date_based()
		for row in frappe.get_all(
			"Automation Trigger Queue", filters={"automation": flow.name}, pluck="name"
		):
			execute_automation(row)
		self.assertEqual(self.subjects(), ["Reminder 2"])

	def test_patch_moves_repeating_notifications_to_flows(self):
		from frappe.patches.dokos.v5_0.move_repeating_notifications_to_automation_flows import execute

		if not frappe.db.has_column("Notification", "repeat"):
			self.skipTest("the site has no repeat columns to migrate")

		make_notification(
			event="Days After", date_changed="date", days_in_advance=3, condition="doc.status == 'Open'"
		)
		frappe.db.set_value(
			"Notification",
			NOTIFICATION,
			{"repeat": 1, "repeat_every": 2, "repeat_unit": "Week", "max_occurrences": 4},
		)
		execute()

		self.assertEqual(frappe.db.get_value("Notification", NOTIFICATION, "event"), "Automation")
		flow = frappe.get_last_doc("Automation Flow", filters={"title": NOTIFICATION})
		self.assertEqual(flow.rrule, "FREQ=WEEKLY;INTERVAL=2;COUNT=4")
		self.assertEqual((flow.date_field, flow.date_offset, flow.date_direction), ("date", 3, "After"))
		self.assertEqual(flow.condition, "doc.status == 'Open'")
		self.assertEqual(json.loads(flow.actions[0].params), {"notification": NOTIFICATION})
