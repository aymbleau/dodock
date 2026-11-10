# Copyright (c) 2026, Dokos SAS and Contributors
# License: MIT. See LICENSE
"""@dokos: scheduled notifications (not linked to a document) and AI-generated messages."""

from unittest.mock import patch

import frappe
from frappe.email.doctype.notification import ai
from frappe.email.doctype.notification.notification import (
	send_scheduled_notification,
	trigger_scheduled_notifications,
)
from frappe.email.doctype.notification.notification_data import rows_to_markdown
from frappe.tests import IntegrationTestCase

NOTIFICATION_NAME = "_Test Scheduled Digest"
RECIPIENT = "digest@example.com"
RUN_AS = "test2@example.com"


def stub_generator(notification, prompt, data, context):
	return f"**Summary**\n\n{prompt}\n\n{data}"


def failing_generator(notification, prompt, data, context):
	raise Exception("model unavailable")


class ScheduledNotificationTestCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.conf.mute_notifications = 0
		frappe.delete_doc_if_exists("Notification", NOTIFICATION_NAME)
		frappe.db.delete("Email Queue")
		self.own_todo = frappe.get_doc(
			{"doctype": "ToDo", "description": "_Test digest own todo", "allocated_to": RUN_AS}
		).insert()
		self.other_todo = frappe.get_doc(
			{"doctype": "ToDo", "description": "_Test digest hidden todo", "allocated_to": "Administrator"}
		).insert()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.delete_doc_if_exists("Notification", NOTIFICATION_NAME)
		for todo in (self.own_todo, self.other_todo):
			frappe.delete_doc_if_exists("ToDo", todo.name)

	def make_notification(self, **kwargs):
		values = {
			"doctype": "Notification",
			"name": NOTIFICATION_NAME,
			"subject": NOTIFICATION_NAME,
			"channel": "Email",
			"event": "Scheduled",
			"schedule_frequency": "Weekly",
			"schedule_day_of_week": "Monday",
			"schedule_time": "08:00:00",
			"run_as": RUN_AS,
			"message_type": "HTML",
			"message": "{% for row in data.todos.rows %}<p>{{ row.description }}</p>{% endfor %}",
			"recipients": [{"cc": RECIPIENT}],
			"data_sources": [
				{
					"label": "Todos",
					"source_type": "Query",
					"reference_doctype": "ToDo",
					"fields": "name, description",
					"filters": '{"description": ["like", "_Test digest%"]}',
				}
			],
		}
		values.update(kwargs)
		return frappe.get_doc(values).insert()

	def get_sent_message(self):
		messages = frappe.get_all("Email Queue", pluck="message")
		return messages[0] if messages else None


class TestScheduledNotification(ScheduledNotificationTestCase):
	def test_schedule_cron(self):
		notification = self.make_notification()
		self.assertEqual(notification.get_schedule_cron(), "0 8 * * 1")

		notification.schedule_frequency = "Monthly"
		notification.schedule_day_of_month = 5
		notification.schedule_time = "17:30:00"
		self.assertEqual(notification.get_schedule_cron(), "30 17 5 * *")

		notification.schedule_frequency = "Daily"
		self.assertEqual(notification.get_schedule_cron(), "30 17 * * *")

	def test_schedule_is_due_once_per_period(self):
		notification = self.make_notification()
		notification.schedule_last_run = "2026-11-02 08:00:00"  # a Monday
		self.assertFalse(notification.is_schedule_due("2026-11-09 07:59:00"))
		self.assertTrue(notification.is_schedule_due("2026-11-09 08:00:00"))

	def test_trigger_marks_last_run_and_sends(self):
		notification = self.make_notification()
		notification.db_set("schedule_last_run", "2020-01-01 00:00:00")
		with patch("frappe.enqueue") as enqueue:
			trigger_scheduled_notifications()
		self.assertTrue(enqueue.called)
		self.assertNotEqual(
			str(frappe.db.get_value("Notification", NOTIFICATION_NAME, "schedule_last_run")),
			"2020-01-01 00:00:00",
		)

		with patch("frappe.enqueue") as enqueue:
			trigger_scheduled_notifications()
		self.assertFalse(enqueue.called)

	def test_validation(self):
		self.assertRaises(frappe.ValidationError, self.make_notification, run_as="Administrator")
		self.assertRaises(
			frappe.ValidationError,
			self.make_notification,
			schedule_frequency="Monthly",
			schedule_day_of_month=30,
		)
		self.assertRaises(
			frappe.ValidationError,
			self.make_notification,
			schedule_frequency="Cron",
			cron_format="not a cron",
		)
		self.assertRaises(
			frappe.ValidationError,
			self.make_notification,
			data_sources=[
				{"label": "Todos", "source_type": "Query", "reference_doctype": "ToDo"},
				{"label": "todos", "source_type": "Query", "reference_doctype": "ToDo"},
			],
		)

	def test_only_system_managers_choose_another_user(self):
		with patch("frappe.get_roles", return_value=["Desk User"]):
			self.assertRaises(frappe.PermissionError, self.make_notification)
			frappe.set_user(RUN_AS)
			try:
				notification = frappe.get_doc(
					{
						"doctype": "Notification",
						"event": "Scheduled",
						"run_as": RUN_AS,
						"schedule_frequency": "Daily",
					}
				)
				notification.validate_schedule()
			finally:
				frappe.set_user("Administrator")

	def test_template_message_uses_run_as_permissions(self):
		self.make_notification()
		send_scheduled_notification(NOTIFICATION_NAME)

		message = self.get_sent_message()
		self.assertIn("_Test digest own todo", message)
		self.assertNotIn("_Test digest hidden todo", message)
		self.assertEqual(frappe.session.user, "Administrator")

	def test_report_data_source(self):
		report_source = [{"label": "ToDo Report", "source_type": "Report", "report": "ToDo"}]
		self.make_notification(
			run_as="test@example.com",
			message="{{ data.todo_report.rows | length }} rows",
			data_sources=report_source,
		)
		send_scheduled_notification(NOTIFICATION_NAME)
		self.assertIn("rows", self.get_sent_message())

	def test_report_without_permission_is_not_sent(self):
		self.make_notification(
			data_sources=[{"label": "ToDo Report", "source_type": "Report", "report": "ToDo"}]
		)
		send_scheduled_notification(NOTIFICATION_NAME)
		self.assertIsNone(self.get_sent_message())
		self.assertEqual(frappe.session.user, "Administrator")

	def test_condition_can_skip_sending(self):
		self.make_notification(condition="len(data.todos.rows) > 100")
		send_scheduled_notification(NOTIFICATION_NAME)
		self.assertIsNone(self.get_sent_message())

	def test_markdown_table_escapes_cells(self):
		columns = [frappe._dict(fieldname="a", label="A", fieldtype="Data")]
		table = rows_to_markdown(columns, [{"a": "x | y\nz"}])
		self.assertIn("x \\| y z", table)


class TestAINotificationMessage(ScheduledNotificationTestCase):
	def make_ai_notification(self, generator=stub_generator, **kwargs):
		values = {
			"message_source": "AI Generated",
			"ai_prompt": "Summarise the todos of {{ alert.run_as }}",
		}
		values.update(kwargs)
		self.enterContext(
			patch(
				"frappe.email.doctype.notification.notification.is_ai_generator_available", return_value=True
			)
		)
		self.enterContext(patch.object(ai, "get_ai_generator", return_value=generator))
		return self.make_notification(**values)

	def test_ai_message_is_sent(self):
		self.make_ai_notification()
		send_scheduled_notification(NOTIFICATION_NAME)

		message = self.get_sent_message()
		self.assertIn("<strong>Summary</strong>", message)
		self.assertIn(f"Summarise the todos of {RUN_AS}", message)
		self.assertIn("_Test digest own todo", message)
		self.assertNotIn("_Test digest hidden todo", message)

	def test_ai_failure_skips_sending(self):
		self.make_ai_notification(generator=failing_generator)
		send_scheduled_notification(NOTIFICATION_NAME)
		self.assertIsNone(self.get_sent_message())

	def test_ai_failure_falls_back_to_template(self):
		self.make_ai_notification(generator=failing_generator, ai_fallback="Send Template Message")
		send_scheduled_notification(NOTIFICATION_NAME)
		self.assertIn("_Test digest own todo", self.get_sent_message())

	def test_ai_needs_a_generator(self):
		self.assertRaises(
			frappe.ValidationError, self.make_notification, message_source="AI Generated", ai_prompt="x"
		)

	def test_ai_message_for_a_document(self):
		notification = self.make_ai_notification(
			event="Save",
			document_type="ToDo",
			data_sources=[],
			run_as=None,
			schedule_frequency=None,
		)
		notification.send(self.own_todo)
		message = self.get_sent_message()
		self.assertIn("<strong>Summary</strong>", message)
		self.assertIn("_Test digest own todo", message)
