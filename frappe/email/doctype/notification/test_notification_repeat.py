# Copyright (c) 2026, Dokos SAS and Contributors
# License: MIT. See LICENSE
"""@dokos: recurring "Days After" notifications (repeat every N days, weeks or months)."""

import frappe
from frappe.email.doctype.notification.notification import get_occurrence_index
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate

NOTIFICATION_NAME = "_Test Repeated ToDo Reminder"


class TestNotificationOccurrenceIndex(IntegrationTestCase):
	def test_daily_and_weekly(self):
		self.assertEqual(get_occurrence_index("2026-01-10", "2026-01-10", 3, "Day"), 0)
		self.assertEqual(get_occurrence_index("2026-01-10", "2026-01-16", 3, "Day"), 2)
		self.assertIsNone(get_occurrence_index("2026-01-10", "2026-01-11", 3, "Day"))
		self.assertIsNone(get_occurrence_index("2026-01-10", "2026-01-09", 1, "Day"))
		self.assertEqual(get_occurrence_index("2026-01-10", "2026-01-24", 1, "Week"), 2)
		self.assertIsNone(get_occurrence_index("2026-01-10", "2026-01-24", 3, "Week"))

	def test_monthly_clamps_to_month_end(self):
		self.assertEqual(get_occurrence_index("2026-01-31", "2026-02-28", 1, "Month"), 1)
		self.assertEqual(get_occurrence_index("2026-01-31", "2026-03-31", 1, "Month"), 2)
		self.assertIsNone(get_occurrence_index("2026-01-31", "2026-03-28", 1, "Month"))
		self.assertEqual(get_occurrence_index("2026-01-15", "2026-07-15", 3, "Month"), 2)
		self.assertIsNone(get_occurrence_index("2026-01-15", "2026-02-15", 3, "Month"))


class TestRepeatedNotification(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.delete_doc_if_exists("Notification", NOTIFICATION_NAME)
		self.notification = frappe.get_doc(
			{
				"doctype": "Notification",
				"name": NOTIFICATION_NAME,
				"subject": NOTIFICATION_NAME,
				"document_type": "ToDo",
				"event": "Days After",
				"date_changed": "date",
				"days_in_advance": 2,
				"repeat": 1,
				"repeat_every": 3,
				"repeat_unit": "Day",
				"condition": 'doc.status == "Open"',
				"message": "Reminder",
				"recipients": [{"cc": "repeat@example.com"}],
			}
		).insert()
		self.start = getdate("2026-03-02")
		self.todo = frappe.get_doc(
			{"doctype": "ToDo", "description": "_Test repeated notification", "date": self.start}
		).insert()

	def tearDown(self):
		frappe.delete_doc_if_exists("Notification", NOTIFICATION_NAME)
		frappe.delete_doc_if_exists("ToDo", self.todo.name)

	def sending_days(self, days=20):
		"""Offsets from the ToDo date on which the ToDo is due for a sending."""
		found = []
		for offset in range(-1, days):
			with self.freeze_time(add_days(self.start, offset)):
				docs = self.notification.get_documents_for_today()
			if self.todo.name in [d.name for d in docs]:
				found.append(offset)
		return found

	def test_repeats_until_condition_is_false(self):
		self.assertEqual(self.sending_days(), [2, 5, 8, 11, 14, 17])

		self.todo.db_set("status", "Closed")
		self.assertEqual(self.sending_days(), [])

	def test_max_occurrences(self):
		self.notification.db_set("max_occurrences", 3)
		self.assertEqual(self.sending_days(), [2, 5, 8])

	def test_stop_after_days(self):
		self.notification.db_set("stop_after_days", 9)
		self.assertEqual(self.sending_days(), [2, 5, 8, 11])

	def test_without_repeat_sends_once(self):
		self.notification.db_set("repeat", 0)
		self.assertEqual(self.sending_days(), [2])

	def test_repeat_is_cleared_for_other_events(self):
		self.notification.event = "Days Before"
		self.notification.save()
		self.assertFalse(self.notification.repeat)

	def test_repeat_every_must_be_positive(self):
		self.notification.repeat_every = 0
		self.assertRaises(frappe.ValidationError, self.notification.save)
