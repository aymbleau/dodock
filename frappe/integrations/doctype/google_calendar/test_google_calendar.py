# Copyright (c) 2021, Dokos SAS and Contributors
# License: MIT. See LICENSE

import datetime
import json
from unittest.mock import MagicMock, patch

from googleapiclient.errors import HttpError

import frappe
from frappe.desk.doctype.event.event import INACTIVE_EVENT_STATUSES
from frappe.desk.recurrence import to_instance_id
from frappe.integrations.doctype.google_calendar.google_calendar import (
	classify_gcal_error,
	get_rrule_line,
	sync_events_from_google_calendar,
)
from frappe.integrations.doctype.google_calendar.google_calendar_sync import (
	GoogleCalendarSyncController,
)
from frappe.tests.utils import FrappeTestCase
from frappe.utils import get_datetime

# ---------------------------------------------------------------------------
# Sample GCal event payloads (from Google Calendar API v3 format)
# ---------------------------------------------------------------------------

_GCAL_DATETIME_EVENT = {
	"id": "gcal_test_001",
	"summary": "Team Standup",
	"description": "Daily standup",
	"status": "confirmed",
	"start": {"dateTime": "2024-01-15T10:00:00Z", "timeZone": "UTC"},
	"end": {"dateTime": "2024-01-15T11:00:00Z", "timeZone": "UTC"},
}

_GCAL_ALL_DAY_EVENT = {
	"id": "gcal_test_002",
	"summary": "Company Holiday",
	"description": None,
	"status": "confirmed",
	"start": {"date": "2024-01-15"},
	"end": {"date": "2024-01-16"},
}

_GCAL_RECURRING_EVENT = {
	"id": "gcal_test_003",
	"summary": "Weekly Sync",
	"description": "Team weekly sync",
	"status": "confirmed",
	"start": {"dateTime": "2024-01-15T09:00:00Z", "timeZone": "UTC"},
	"end": {"dateTime": "2024-01-15T10:00:00Z", "timeZone": "UTC"},
}

_RRULE = "RRULE:FREQ=WEEKLY;BYDAY=MO"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _MockDoc:
	"""Lightweight stand-in for a Frappe document in unit tests."""

	def __init__(self, **kwargs):
		self.flags = MagicMock()
		self.flags.pulled_from_google_calendar = False
		self._data = kwargs
		for k, v in kwargs.items():
			setattr(self, k, v)

	def get(self, key, default=None):
		return self._data.get(key, default)

	def db_set(self, *args, **kwargs):
		pass

	def insert(self, **kwargs):
		pass

	def save(self):
		pass

	def update(self, fields):
		self._data.update(fields)
		for k, v in fields.items():
			setattr(self, k, v)


class _MinimalGCalSync(GoogleCalendarSyncController):
	"""Concrete subclass with trivial implementations for testing the base class."""

	doctype = "Event"

	def get_frappe_doc(self, event):
		pass

	def build_frappe_doc_fields(self, account, event, recurrence):
		starts_on, ends_on = self.parse_gcal_datetimes(event)
		if not starts_on or not ends_on:
			return None
		return {
			"subject": event.get("summary") or "No Subject",
			"starts_on": starts_on,
			"ends_on": ends_on,
		}

	def build_gcal_event_body(self, doc):
		return {"summary": doc.get("subject")}

	def cancel_or_delete(self, doc):
		doc.db_set("status", "Cancelled")


def _make_http_error(status_code: int, message: str) -> HttpError:
	content = json.dumps({"error": {"message": message}}).encode()
	resp = MagicMock()
	resp.status = status_code
	return HttpError(resp=resp, content=content)


def _make_http_error_with_reason(status_code: int, reason: str) -> HttpError:
	"""Google reports rate limits and permission failures with the same status; the reason differs."""
	content = json.dumps({"error": {"message": reason, "errors": [{"reason": reason}]}}).encode()
	resp = MagicMock()
	resp.status = status_code
	return HttpError(resp=resp, content=content)


# ---------------------------------------------------------------------------
# Tests: GoogleCalendarSyncController (base class)
# ---------------------------------------------------------------------------


class TestGoogleCalendarSyncControllerBase(FrappeTestCase):
	def setUp(self):
		self.sync = _MinimalGCalSync()

	# --- parse_gcal_datetimes ---

	def test_parse_gcal_datetimes_datetime_format(self):
		starts_on, ends_on = self.sync.parse_gcal_datetimes(_GCAL_DATETIME_EVENT)
		self.assertIsNotNone(starts_on)
		self.assertIsNotNone(ends_on)

	def test_parse_gcal_datetimes_date_only_format(self):
		starts_on, ends_on = self.sync.parse_gcal_datetimes(_GCAL_ALL_DAY_EVENT)
		self.assertIsNotNone(starts_on)
		self.assertIsNotNone(ends_on)

	def test_parse_gcal_datetimes_missing_start_key_returns_none(self):
		event = {"end": {"dateTime": "2024-01-15T11:00:00Z"}}
		starts_on, ends_on = self.sync.parse_gcal_datetimes(event)
		self.assertIsNone(starts_on)
		self.assertIsNone(ends_on)

	def test_parse_gcal_datetimes_empty_start_object_returns_none(self):
		event = {"start": {}, "end": {"dateTime": "2024-01-15T11:00:00Z"}}
		starts_on, ends_on = self.sync.parse_gcal_datetimes(event)
		self.assertIsNone(starts_on)
		self.assertIsNone(ends_on)

	def test_parse_gcal_datetimes_empty_end_object_returns_none(self):
		event = {"start": {"dateTime": "2024-01-15T10:00:00Z"}, "end": {}}
		starts_on, ends_on = self.sync.parse_gcal_datetimes(event)
		self.assertIsNone(starts_on)
		self.assertIsNone(ends_on)

	def test_parse_gcal_datetimes_preserves_date_precision(self):
		starts_on, ends_on = self.sync.parse_gcal_datetimes(_GCAL_ALL_DAY_EVENT)
		from frappe.utils import getdate

		self.assertEqual(getdate(starts_on).isoformat(), "2024-01-15")
		self.assertEqual(getdate(ends_on).isoformat(), "2024-01-16")

	# --- _has_changes ---

	def test_has_changes_detects_changed_field(self):
		doc = _MockDoc(subject="Old", starts_on="2024-01-15 10:00:00")
		self.assertTrue(self.sync._has_changes(doc, {"subject": "New", "starts_on": "2024-01-15 10:00:00"}))

	def test_has_changes_returns_false_when_identical(self):
		doc = _MockDoc(subject="Same", starts_on="2024-01-15 10:00:00")
		self.assertFalse(self.sync._has_changes(doc, {"subject": "Same", "starts_on": "2024-01-15 10:00:00"}))

	def test_has_changes_uses_string_comparison(self):
		"""Integer 1 and string '1' should compare equal (both stringify to '1')."""
		doc = _MockDoc(all_day=1)
		self.assertFalse(self.sync._has_changes(doc, {"all_day": "1"}))

	def test_has_changes_detects_none_vs_value(self):
		doc = _MockDoc(google_calendar_event_id=None)
		self.assertTrue(self.sync._has_changes(doc, {"google_calendar_event_id": "evt_001"}))

	# --- should_push ---

	def test_should_push_blocked_when_pulled_from_google_calendar(self):
		doc = _MockDoc(sync_with_google_calendar=1, google_calendar="test-cal")
		doc.flags.pulled_from_google_calendar = True
		self.assertFalse(self.sync.should_push(doc))

	def test_should_push_blocked_when_sync_disabled(self):
		doc = _MockDoc(sync_with_google_calendar=0, google_calendar="test-cal")
		doc.flags.pulled_from_google_calendar = False
		self.assertFalse(self.sync.should_push(doc))

	def test_should_push_blocked_when_sync_field_missing(self):
		doc = _MockDoc(google_calendar="test-cal")
		doc.flags.pulled_from_google_calendar = False
		self.assertFalse(self.sync.should_push(doc))

	@patch("frappe.integrations.doctype.google_calendar.google_calendar_sync.can_push_to")
	def test_should_push_blocked_when_calendar_has_no_push_enabled(self, mock_exists):
		mock_exists.return_value = False
		doc = _MockDoc(sync_with_google_calendar=1, google_calendar="test-cal")
		doc.flags.pulled_from_google_calendar = False
		self.assertFalse(self.sync.should_push(doc))

	@patch("frappe.integrations.doctype.google_calendar.google_calendar_sync.can_push_to")
	def test_should_push_returns_true_for_valid_doc(self, mock_exists):
		mock_exists.return_value = True
		doc = _MockDoc(sync_with_google_calendar=1, google_calendar="test-cal")
		doc.flags.pulled_from_google_calendar = False
		self.assertTrue(self.sync.should_push(doc))

	# --- _apply_gcal_status ---

	def test_apply_gcal_status_sets_cancelled(self):
		event_body = {}
		doc = _MockDoc(status="Cancelled")
		self.sync._apply_gcal_status(event_body, doc)
		self.assertEqual(event_body["status"], "cancelled")

	def test_apply_gcal_status_sets_confirmed_for_open(self):
		event_body = {}
		doc = _MockDoc(status="Open")
		self.sync._apply_gcal_status(event_body, doc)
		self.assertEqual(event_body["status"], "confirmed")

	def test_apply_gcal_status_sets_confirmed_for_confirmed(self):
		event_body = {}
		doc = _MockDoc(status="Confirmed")
		self.sync._apply_gcal_status(event_body, doc)
		self.assertEqual(event_body["status"], "confirmed")

	# --- pull_insert ---

	@patch("frappe.integrations.doctype.google_calendar.google_calendar_sync.frappe")
	def test_pull_insert_creates_and_inserts_new_doc(self, mock_frappe):
		mock_doc = _MockDoc(subject="Standup")
		mock_frappe.new_doc.return_value = mock_doc
		account = _MockDoc(name="test-account", google_calendar_id="cal@example.com", user="user@example.com")

		with patch.object(self.sync, "build_frappe_doc_fields", return_value={"subject": "Standup"}):
			with patch.object(self.sync, "_after_pull_insert") as mock_after:
				self.sync.pull_insert(account, _GCAL_DATETIME_EVENT)
				mock_frappe.new_doc.assert_called_once_with(self.sync.doctype)
				self.assertTrue(mock_doc.flags.pulled_from_google_calendar)
				self.assertEqual(mock_doc.owner, "user@example.com")
				mock_after.assert_called_once_with(mock_doc, _GCAL_DATETIME_EVENT)

	@patch("frappe.integrations.doctype.google_calendar.google_calendar_sync.frappe")
	def test_pull_insert_skips_when_fields_returns_none(self, mock_frappe):
		account = _MockDoc(name="test-account")
		with patch.object(self.sync, "build_frappe_doc_fields", return_value=None):
			self.sync.pull_insert(account, _GCAL_DATETIME_EVENT)
			mock_frappe.new_doc.assert_not_called()

	@patch("frappe.integrations.doctype.google_calendar.google_calendar_sync.frappe")
	def test_pull_insert_passes_recurrence_to_builder(self, mock_frappe):
		mock_doc = _MockDoc(subject="Weekly")
		mock_frappe.new_doc.return_value = mock_doc
		account = _MockDoc(name="test-account", google_calendar_id="cal@example.com", user="user@example.com")

		with patch.object(self.sync, "build_frappe_doc_fields") as mock_build:
			mock_build.return_value = {"subject": "Weekly"}
			self.sync.pull_insert(account, _GCAL_RECURRING_EVENT, recurrence=_RRULE)
			mock_build.assert_called_once_with(account, _GCAL_RECURRING_EVENT, _RRULE)

	# --- pull_update ---

	def test_pull_update_skips_when_no_existing_doc(self):
		account = _MockDoc(name="test-account")
		with patch.object(self.sync, "get_frappe_doc", return_value=None):
			with patch.object(self.sync, "build_frappe_doc_fields") as mock_build:
				self.sync.pull_update(account, _GCAL_DATETIME_EVENT)
				mock_build.assert_not_called()

	def test_pull_update_skips_when_no_changes(self):
		account = _MockDoc(name="test-account")
		existing = _MockDoc(subject="Same")
		saved = []
		existing.save = lambda: saved.append(True)
		with patch.object(self.sync, "get_frappe_doc", return_value=existing):
			with patch.object(self.sync, "build_frappe_doc_fields", return_value={"subject": "Same"}):
				with patch.object(self.sync, "_has_changes", return_value=False):
					self.sync.pull_update(account, _GCAL_DATETIME_EVENT)
					self.assertFalse(saved)

	def test_pull_update_updates_doc_and_saves(self):
		account = _MockDoc(name="test-account")
		existing = _MockDoc(subject="Old Title", starts_on="2024-01-15 10:00:00")
		new_fields = {"subject": "New Title", "starts_on": "2024-01-15 10:00:00"}
		saved = []
		existing.save = lambda: saved.append(True)
		with patch.object(self.sync, "get_frappe_doc", return_value=existing):
			with patch.object(self.sync, "build_frappe_doc_fields", return_value=new_fields):
				with patch.object(self.sync, "_has_changes", return_value=True):
					with patch.object(self.sync, "_after_pull_update") as mock_after:
						self.sync.pull_update(account, _GCAL_DATETIME_EVENT)
						self.assertTrue(existing.flags.pulled_from_google_calendar)
						self.assertEqual(existing.subject, "New Title")
						self.assertTrue(saved)
						mock_after.assert_called_once_with(existing, _GCAL_DATETIME_EVENT)

	def test_pull_update_skips_when_build_fields_returns_none(self):
		account = _MockDoc(name="test-account")
		existing = _MockDoc(subject="Old")
		saved = []
		existing.save = lambda: saved.append(True)
		with patch.object(self.sync, "get_frappe_doc", return_value=existing):
			with patch.object(self.sync, "build_frappe_doc_fields", return_value=None):
				self.sync.pull_update(account, _GCAL_DATETIME_EVENT)
				self.assertFalse(saved)

	# --- pull_delete ---

	def test_pull_delete_skips_when_no_existing_doc(self):
		account = _MockDoc(name="test-account")
		with patch.object(self.sync, "get_frappe_doc", return_value=None):
			with patch.object(self.sync, "cancel_or_delete") as mock_cancel:
				self.sync.pull_delete(account, {"id": "nonexistent"})
				mock_cancel.assert_not_called()

	def test_pull_delete_sets_flag_and_calls_cancel_or_delete(self):
		account = _MockDoc(name="test-account")
		existing = _MockDoc(status="Confirmed", name="EVT-0001")
		with patch.object(self.sync, "get_frappe_doc", return_value=existing):
			with patch.object(self.sync, "cancel_or_delete") as mock_cancel:
				self.sync.pull_delete(account, {"id": "gcal_test_001"})
				self.assertTrue(existing.flags.pulled_from_google_calendar)
				mock_cancel.assert_called_once_with(existing)

	# --- push_delete ---

	def test_push_delete_skips_when_no_google_calendar_event_id(self):
		doc = _MockDoc(google_calendar_event_id=None, sync_with_google_calendar=1, google_calendar="cal")
		with patch(
			"frappe.integrations.doctype.google_calendar.google_calendar_sync.get_google_calendar_object"
		) as mock_get_cal:
			self.sync.push_delete(doc)
			mock_get_cal.assert_not_called()

	def test_push_delete_skips_when_pulled_from_google_calendar(self):
		doc = _MockDoc(google_calendar_event_id="evt_001", sync_with_google_calendar=1, google_calendar="cal")
		doc.flags.pulled_from_google_calendar = True
		with patch(
			"frappe.integrations.doctype.google_calendar.google_calendar_sync.get_google_calendar_object"
		) as mock_get_cal:
			self.sync.push_delete(doc)
			mock_get_cal.assert_not_called()

	def test_push_delete_skips_when_sync_disabled(self):
		doc = _MockDoc(google_calendar_event_id="evt_001", sync_with_google_calendar=0, google_calendar="cal")
		with patch(
			"frappe.integrations.doctype.google_calendar.google_calendar_sync.get_google_calendar_object"
		) as mock_get_cal:
			self.sync.push_delete(doc)
			mock_get_cal.assert_not_called()

	@patch("frappe.integrations.doctype.google_calendar.google_calendar_sync.can_push_to")
	@patch("frappe.integrations.doctype.google_calendar.google_calendar_sync.get_google_calendar_object")
	def test_push_delete_cancels_event_in_google_calendar(self, mock_get_cal, mock_exists):
		mock_exists.return_value = True
		mock_gcal = MagicMock()
		mock_get_cal.return_value = (mock_gcal, MagicMock())
		mock_gcal.events.return_value.get.return_value.execute.return_value = {
			"status": "confirmed",
			"id": "evt_001",
		}

		doc = _MockDoc(
			google_calendar_event_id="evt_001",
			sync_with_google_calendar=1,
			google_calendar="test-cal",
			google_calendar_id="cal@example.com",
		)
		self.sync.push_delete(doc)
		mock_gcal.events.return_value.update.assert_called_once()

	@patch("frappe.integrations.doctype.google_calendar.google_calendar_sync.frappe.msgprint")
	@patch.object(GoogleCalendarSyncController, "_mark_disconnected")
	@patch("frappe.integrations.doctype.google_calendar.google_calendar_sync.can_push_to", return_value=True)
	@patch("frappe.integrations.doctype.google_calendar.google_calendar_sync.get_google_calendar_object")
	def test_push_delete_survives_expired_authorization(self, mock_get_cal, mock_exists, mock_log, mock_msg):
		# @dokos: RefreshError (invalid_grant) pauses the calendar, it is not raised
		from google.auth.exceptions import RefreshError

		mock_get_cal.side_effect = RefreshError("invalid_grant: Bad Request")
		doc = _MockDoc(
			google_calendar_event_id="evt_001",
			sync_with_google_calendar=1,
			google_calendar="test-cal",
			google_calendar_id="cal@example.com",
		)
		self.sync.push_delete(doc)
		mock_log.assert_called_once()
		mock_msg.assert_called_once()

	@patch("frappe.integrations.doctype.google_calendar.google_calendar_sync.can_push_to")
	@patch("frappe.integrations.doctype.google_calendar.google_calendar_sync.get_google_calendar_object")
	def test_push_delete_skips_when_calendar_has_no_push_enabled(self, mock_get_cal, mock_exists):
		mock_exists.return_value = False
		doc = _MockDoc(
			google_calendar_event_id="evt_001",
			sync_with_google_calendar=1,
			google_calendar="test-cal",
			google_calendar_id="cal@example.com",
		)
		self.sync.push_delete(doc)
		mock_get_cal.assert_not_called()


# ---------------------------------------------------------------------------
# Tests: EventGCalSync
# ---------------------------------------------------------------------------


class TestEventGCalSync(FrappeTestCase):
	def setUp(self):
		from frappe.desk.doctype.event.event import EventGCalSync

		self.sync = EventGCalSync()
		self.account = _MockDoc(
			name="My GCal Account",
			google_calendar_id="primary@example.com",
			sync_as_public=True,
		)

	# --- build_frappe_doc_fields ---

	def test_build_frappe_doc_fields_maps_standard_event_fields(self):
		with patch.object(
			self.sync, "parse_gcal_datetimes", return_value=("2024-01-15 10:00:00", "2024-01-15 11:00:00")
		):
			fields = self.sync.build_frappe_doc_fields(self.account, _GCAL_DATETIME_EVENT, None)

		self.assertIsNotNone(fields)
		self.assertEqual(fields["subject"], "Team Standup")
		self.assertEqual(fields["description"], "Daily standup")
		self.assertEqual(fields["google_calendar_event_id"], "gcal_test_001")
		self.assertEqual(fields["google_calendar"], "My GCal Account")
		self.assertEqual(fields["google_calendar_id"], "primary@example.com")
		self.assertEqual(fields["sync_with_google_calendar"], 1)
		self.assertEqual(fields["starts_on"], "2024-01-15 10:00:00")
		self.assertEqual(fields["ends_on"], "2024-01-15 11:00:00")

	def test_build_frappe_doc_fields_sets_public_event_type_from_account(self):
		with patch.object(
			self.sync, "parse_gcal_datetimes", return_value=("2024-01-15 10:00:00", "2024-01-15 11:00:00")
		):
			fields = self.sync.build_frappe_doc_fields(self.account, _GCAL_DATETIME_EVENT, None)
		self.assertEqual(fields["event_type"], "Public")

	def test_build_frappe_doc_fields_sets_private_event_type_from_account(self):
		private_account = _MockDoc(
			name="Private Cal", google_calendar_id="private@example.com", sync_as_public=False
		)
		with patch.object(
			self.sync, "parse_gcal_datetimes", return_value=("2024-01-15 10:00:00", "2024-01-15 11:00:00")
		):
			fields = self.sync.build_frappe_doc_fields(private_account, _GCAL_DATETIME_EVENT, None)
		self.assertEqual(fields["event_type"], "Private")

	def test_build_frappe_doc_fields_sets_all_day_flag_for_date_only_events(self):
		with patch.object(
			self.sync, "parse_gcal_datetimes", return_value=("2024-01-15 00:00:00", "2024-01-16 00:00:00")
		):
			fields = self.sync.build_frappe_doc_fields(self.account, _GCAL_ALL_DAY_EVENT, None)
		self.assertEqual(fields["all_day"], 1)

	def test_build_frappe_doc_fields_sets_timed_event_all_day_to_zero(self):
		with patch.object(
			self.sync, "parse_gcal_datetimes", return_value=("2024-01-15 10:00:00", "2024-01-15 11:00:00")
		):
			fields = self.sync.build_frappe_doc_fields(self.account, _GCAL_DATETIME_EVENT, None)
		self.assertEqual(fields["all_day"], 0)

	def test_build_frappe_doc_fields_defaults_summary_to_no_subject(self):
		event = {**_GCAL_DATETIME_EVENT, "summary": None}
		with patch.object(
			self.sync, "parse_gcal_datetimes", return_value=("2024-01-15 10:00:00", "2024-01-15 11:00:00")
		):
			fields = self.sync.build_frappe_doc_fields(self.account, event, None)
		self.assertEqual(fields["subject"], "No Subject")

	def test_build_frappe_doc_fields_returns_none_when_datetimes_missing(self):
		with patch.object(self.sync, "parse_gcal_datetimes", return_value=(None, None)):
			with patch("frappe.log_error"):
				fields = self.sync.build_frappe_doc_fields(self.account, _GCAL_DATETIME_EVENT, None)
		self.assertIsNone(fields)

	def test_build_frappe_doc_fields_maps_recurrence_rule(self):
		with patch.object(
			self.sync, "parse_gcal_datetimes", return_value=("2024-01-15 09:00:00", "2024-01-15 10:00:00")
		):
			fields = self.sync.build_frappe_doc_fields(self.account, _GCAL_RECURRING_EVENT, _RRULE)
		self.assertEqual(fields["rrule"], _RRULE)
		self.assertEqual(fields["repeat_this_event"], 1)

	def test_build_frappe_doc_fields_no_recurrence_sets_repeat_false(self):
		with patch.object(
			self.sync, "parse_gcal_datetimes", return_value=("2024-01-15 10:00:00", "2024-01-15 11:00:00")
		):
			fields = self.sync.build_frappe_doc_fields(self.account, _GCAL_DATETIME_EVENT, None)
		self.assertEqual(fields["repeat_this_event"], 0)
		self.assertIsNone(fields["rrule"])

	# --- build_gcal_event_body ---

	def test_build_gcal_event_body_maps_subject_and_description(self):
		doc = _MockDoc(subject="Meeting", description="Agenda", rrule=None)
		body = self.sync.build_gcal_event_body(doc)
		self.assertEqual(body["summary"], "Meeting")
		self.assertEqual(body["description"], "Agenda")

	def test_build_gcal_event_body_sets_recurrence_from_rrule(self):
		doc = _MockDoc(subject="Weekly", description=None, rrule=_RRULE)
		body = self.sync.build_gcal_event_body(doc)
		self.assertEqual(body["recurrence"], [_RRULE])

	def test_build_gcal_event_body_sets_recurrence_none_without_rrule(self):
		doc = _MockDoc(subject="One-off", description=None, rrule=None)
		body = self.sync.build_gcal_event_body(doc)
		self.assertIsNone(body["recurrence"])

	# --- get_frappe_doc ---

	@patch.object(frappe, "get_doc")
	@patch.object(frappe.db, "exists")
	def test_get_frappe_doc_returns_doc_when_event_id_matches(self, mock_exists, mock_get_doc):
		mock_exists.return_value = "EVT-0001"
		mock_get_doc.return_value = _MockDoc(name="EVT-0001", subject="Found")
		result = self.sync.get_frappe_doc({"id": "gcal_test_001"})
		self.assertIsNotNone(result)
		mock_exists.assert_called_once_with("Event", {"google_calendar_event_id": "gcal_test_001"})

	@patch.object(frappe.db, "exists")
	def test_get_frappe_doc_returns_none_when_not_found(self, mock_exists):
		mock_exists.return_value = None
		result = self.sync.get_frappe_doc({"id": "nonexistent"})
		self.assertIsNone(result)

	# --- cancel_or_delete ---

	@patch.object(frappe, "get_doc")
	@patch.object(frappe.db, "set_value")
	def test_cancel_or_delete_sets_cancelled_and_creates_comment(self, mock_set_value, mock_get_doc):
		mock_comment = MagicMock()
		mock_get_doc.return_value = mock_comment
		doc = _MockDoc(name="EVT-0001")
		self.sync.cancel_or_delete(doc)
		mock_set_value.assert_called_once_with(
			"Event", "EVT-0001", {"send_reminder": 0, "status": "Cancelled"}
		)
		mock_comment.insert.assert_called_once()

	# --- _apply_gcal_status (EventGCalSync override) ---

	def test_event_apply_gcal_status_sets_cancelled_for_closed_event(self):
		event_body = {"status": "confirmed"}
		doc = _MockDoc(status="Closed", event_type="Public")
		self.sync._apply_gcal_status(event_body, doc)
		self.assertEqual(event_body["status"], "cancelled")

	def test_event_apply_gcal_status_preserves_existing_status_for_open_event(self):
		event_body = {"status": "confirmed"}
		doc = _MockDoc(status="Open", event_type="Public")
		self.sync._apply_gcal_status(event_body, doc)
		# The EventGCalSync override only sets cancelled; existing status is preserved.
		self.assertEqual(event_body["status"], "confirmed")

	def test_event_apply_gcal_status_preserves_existing_status_for_confirmed_event(self):
		event_body = {"status": "tentative"}
		doc = _MockDoc(status="Confirmed", event_type="Private")
		self.sync._apply_gcal_status(event_body, doc)
		self.assertEqual(event_body["status"], "tentative")

	# --- build_gcal_event_body ---

	def test_build_gcal_event_body_splits_multiline_recurrence(self):
		doc = _MockDoc(subject="S", description=None, rrule="RRULE:FREQ=WEEKLY\nEXDATE:20260803T183000")
		self.assertEqual(
			self.sync.build_gcal_event_body(doc)["recurrence"],
			["RRULE:FREQ=WEEKLY", "EXDATE:20260803T183000"],
		)

	def test_build_gcal_event_body_recurrence_is_none_without_rrule(self):
		doc = _MockDoc(subject="S", description=None, rrule=None)
		self.assertIsNone(self.sync.build_gcal_event_body(doc)["recurrence"])

	# --- get_reconcile_extra_filters ---

	def test_get_reconcile_extra_filters_only_targets_remindable_events(self):
		filters = self.sync.get_reconcile_extra_filters()
		self.assertEqual(filters["send_reminder"], 1)
		self.assertEqual(filters["status"], ("not in", INACTIVE_EVENT_STATUSES))

	def test_event_opts_into_reconciliation(self):
		self.assertTrue(self.sync.reconcile_enabled)

	def test_reconciliation_is_opt_in_for_other_doctypes(self):
		"""A DocType that has not narrowed its candidate set must not be swept."""
		sync = _MinimalGCalSync()
		self.assertFalse(sync.reconcile_enabled)
		self.assertTrue(sync.reconcile(_MockDoc(name="Cal"))["skipped"])


# ---------------------------------------------------------------------------
# Tests: cancelled recurring occurrences (@dokos)
# ---------------------------------------------------------------------------


_GCAL_CANCELLED_OCCURRENCE = {
	"id": "gcal_test_003_20260803T163000Z",
	"status": "cancelled",
	"recurringEventId": "gcal_test_003",
	"originalStartTime": {"dateTime": "2026-08-03T18:30:00+02:00", "timeZone": "Europe/Paris"},
}


class TestGoogleCalendarCancelledOccurrence(FrappeTestCase):
	def setUp(self):
		from frappe.desk.doctype.event.event import EventGCalSync

		self.sync = EventGCalSync()
		self.account = _MockDoc(name="My GCal Account", google_calendar_id="primary@example.com")

	# --- routing ---

	def test_pull_delete_routes_cancelled_occurrence_to_cancel_occurrence(self):
		with patch.object(self.sync, "get_frappe_doc", return_value=None):
			with patch.object(self.sync, "cancel_occurrence") as mock_occurrence:
				with patch.object(self.sync, "cancel_or_delete") as mock_cancel:
					self.sync.pull_delete(self.account, _GCAL_CANCELLED_OCCURRENCE)

		mock_occurrence.assert_called_once_with(self.account, _GCAL_CANCELLED_OCCURRENCE)
		mock_cancel.assert_not_called()

	def test_pull_delete_ignores_unknown_event_without_recurring_parent(self):
		with patch.object(self.sync, "get_frappe_doc", return_value=None):
			with patch.object(self.sync, "cancel_occurrence") as mock_occurrence:
				self.sync.pull_delete(self.account, {"id": "nonexistent", "status": "cancelled"})

		mock_occurrence.assert_not_called()

	def test_pull_delete_still_cancels_a_known_event(self):
		existing = _MockDoc(name="EVT-0001", status="Open")
		with patch.object(self.sync, "get_frappe_doc", return_value=existing):
			with patch.object(self.sync, "cancel_or_delete") as mock_cancel:
				self.sync.pull_delete(self.account, _GCAL_CANCELLED_OCCURRENCE)

		mock_cancel.assert_called_once_with(existing)

	# --- parse_gcal_original_start ---

	def test_parse_gcal_original_start_handles_datetime(self):
		parsed = self.sync.parse_gcal_original_start(_GCAL_CANCELLED_OCCURRENCE)
		self.assertIsNotNone(parsed)

	def test_parse_gcal_original_start_handles_all_day(self):
		parsed = self.sync.parse_gcal_original_start({"originalStartTime": {"date": "2026-08-03"}})
		self.assertEqual(get_datetime(parsed), get_datetime("2026-08-03 00:00:00"))

	def test_parse_gcal_original_start_returns_none_when_absent(self):
		self.assertIsNone(self.sync.parse_gcal_original_start({"id": "x"}))

	# --- cancel_occurrence ---

	def _unbounded_master(self, excluded=None):
		"""A weekly master whose grid lands exactly on the cancelled occurrence.

		The occurrence start is derived through the same timezone conversion the pull uses,
		so the fixture stays correct whatever the site timezone is.
		"""
		occurrence_start = self.sync.parse_gcal_original_start(_GCAL_CANCELLED_OCCURRENCE)
		series_start = occurrence_start - datetime.timedelta(days=28)
		return (
			_MockDoc(
				name="EVT-MASTER",
				starts_on=series_start,
				ends_on=series_start + datetime.timedelta(hours=1),
				rrule="RRULE:FREQ=WEEKLY",
				rrule_group=None,
				excluded_occurrences=excluded,
			),
			to_instance_id(occurrence_start),
		)

	def test_cancel_occurrence_excludes_instance_on_unbounded_master(self):
		master, expected_id = self._unbounded_master()
		written = {}
		master.db_set = lambda field, value, **kw: written.update({field: value})

		with patch.object(self.sync, "get_frappe_doc", return_value=master):
			with patch.object(self.sync, "_log_info"):
				self.sync.cancel_occurrence(self.account, _GCAL_CANCELLED_OCCURRENCE)

		self.assertEqual(written.get("excluded_occurrences"), expected_id)

	def test_cancel_occurrence_is_idempotent(self):
		master, expected_id = self._unbounded_master()
		master.excluded_occurrences = expected_id
		master._data["excluded_occurrences"] = expected_id
		master.db_set = MagicMock()

		with patch.object(self.sync, "get_frappe_doc", return_value=master):
			with patch.object(self.sync, "_log_info") as mock_log:
				self.sync.cancel_occurrence(self.account, _GCAL_CANCELLED_OCCURRENCE)

		master.db_set.assert_not_called()
		mock_log.assert_not_called()

	def test_cancel_occurrence_falls_back_when_the_grid_does_not_match(self):
		"""A master whose rule never lands near the occurrence still records an exclusion."""
		master, _expected_id = self._unbounded_master()
		master.starts_on = get_datetime(master.starts_on) + datetime.timedelta(days=3)
		master._data["starts_on"] = master.starts_on
		written = {}
		master.db_set = lambda field, value, **kw: written.update({field: value})

		with patch.object(self.sync, "get_frappe_doc", return_value=master):
			with patch.object(self.sync, "_log_info"):
				self.sync.cancel_occurrence(self.account, _GCAL_CANCELLED_OCCURRENCE)

		self.assertTrue(written.get("excluded_occurrences"))

	def test_cancel_occurrence_cancels_sibling_of_materialized_series(self):
		master = _MockDoc(
			name="EVT-MASTER",
			starts_on="2026-07-06 18:30:00",
			ends_on="2026-07-06 19:30:00",
			rrule=None,
			rrule_group="RG-0001",
			excluded_occurrences=None,
		)
		sibling = _MockDoc(name="EVT-SIBLING", status="Open")

		with patch.object(self.sync, "get_frappe_doc", return_value=master):
			with patch.object(self.sync, "_find_materialized_occurrence", return_value=sibling):
				with patch.object(self.sync, "cancel_or_delete") as mock_cancel:
					self.sync.cancel_occurrence(self.account, _GCAL_CANCELLED_OCCURRENCE)

		mock_cancel.assert_called_once_with(sibling)
		self.assertTrue(sibling.flags.pulled_from_google_calendar)

	def test_cancel_occurrence_skips_when_master_is_unknown(self):
		with patch.object(self.sync, "get_frappe_doc", return_value=None):
			with patch.object(self.sync, "cancel_or_delete") as mock_cancel:
				self.sync.cancel_occurrence(self.account, _GCAL_CANCELLED_OCCURRENCE)

		mock_cancel.assert_not_called()


# ---------------------------------------------------------------------------
# Tests: sync token durability and error classification (@dokos)
# ---------------------------------------------------------------------------


class TestGoogleCalendarErrorClassification(FrappeTestCase):
	def test_404_and_410_are_definitive(self):
		self.assertEqual(classify_gcal_error(_make_http_error(404, "Not Found")), "gone")
		self.assertEqual(classify_gcal_error(_make_http_error(410, "Gone")), "gone")

	def test_rate_limited_403_is_not_a_deletion(self):
		err = _make_http_error_with_reason(403, "rateLimitExceeded")
		self.assertEqual(classify_gcal_error(err), "backoff")

	def test_forbidden_403_is_fatal(self):
		err = _make_http_error_with_reason(403, "forbidden")
		self.assertEqual(classify_gcal_error(err), "fatal")

	def test_429_and_5xx_back_off(self):
		self.assertEqual(classify_gcal_error(_make_http_error(429, "Too Many")), "backoff")
		self.assertEqual(classify_gcal_error(_make_http_error(503, "Unavailable")), "backoff")


class TestGoogleCalendarRecurrenceLines(FrappeTestCase):
	def test_get_rrule_line_returns_the_rrule(self):
		event = {"id": "e1", "recurrence": ["RRULE:FREQ=WEEKLY;BYDAY=MO"]}
		self.assertEqual(get_rrule_line(event), "RRULE:FREQ=WEEKLY;BYDAY=MO")

	def test_get_rrule_line_picks_rrule_even_when_not_first(self):
		event = {"id": "e1", "recurrence": ["EXDATE:20260803T163000Z", "RRULE:FREQ=WEEKLY"]}
		with patch.object(frappe, "log_error"):
			self.assertEqual(get_rrule_line(event), "RRULE:FREQ=WEEKLY")

	def test_get_rrule_line_logs_dropped_lines(self):
		event = {"id": "e1", "recurrence": ["RRULE:FREQ=WEEKLY", "EXDATE:20260803T163000Z"]}
		with patch.object(frappe, "log_error") as mock_log:
			get_rrule_line(event)
		mock_log.assert_called_once()

	def test_get_rrule_line_returns_none_without_recurrence(self):
		with patch.object(frappe, "log_error") as mock_log:
			self.assertIsNone(get_rrule_line({"id": "e1"}))
		mock_log.assert_not_called()


class TestGoogleCalendarReconcile(FrappeTestCase):
	def setUp(self):
		from frappe.desk.doctype.event.event import EventGCalSync

		self.sync = EventGCalSync()
		self.account = _MockDoc(name="My GCal Account", google_calendar_id="primary@example.com")

	def _run(self, get_side_effect):
		doc = _MockDoc(name="EVT-0001", google_calendar_event_id="gcal_test_001", status="Open")
		google_calendar = MagicMock()
		google_calendar.events.return_value.get.return_value.execute.side_effect = get_side_effect

		with patch(
			"frappe.integrations.doctype.google_calendar.google_calendar_sync.get_google_calendar_object",
			return_value=(google_calendar, self.account),
		):
			with patch.object(self.sync, "get_reconcile_candidates", return_value=["EVT-0001"]):
				with patch.object(frappe, "get_doc", return_value=doc):
					with patch.object(self.sync, "cancel_or_delete") as mock_cancel:
						result = self.sync.reconcile(self.account)

		return result, mock_cancel, doc

	def test_reconcile_cancels_when_google_no_longer_has_the_event(self):
		result, mock_cancel, doc = self._run(_make_http_error(404, "Not Found"))
		mock_cancel.assert_called_once_with(doc)
		self.assertEqual(result["cancelled"], 1)
		self.assertTrue(doc.flags.pulled_from_google_calendar)

	def test_reconcile_cancels_when_google_reports_cancelled(self):
		result, mock_cancel, doc = self._run([{"id": "gcal_test_001", "status": "cancelled"}])
		mock_cancel.assert_called_once_with(doc)
		self.assertEqual(result["cancelled"], 1)

	def test_reconcile_keeps_a_live_event(self):
		result, mock_cancel, _doc = self._run([{"id": "gcal_test_001", "status": "confirmed"}])
		mock_cancel.assert_not_called()
		self.assertEqual(result["cancelled"], 0)
		self.assertEqual(result["checked"], 1)

	def test_reconcile_never_cancels_on_rate_limit(self):
		with patch.object(frappe, "log_error"):
			result, mock_cancel, _doc = self._run(_make_http_error_with_reason(403, "rateLimitExceeded"))
		mock_cancel.assert_not_called()
		self.assertEqual(result["cancelled"], 0)

	def test_reconcile_raises_on_a_broken_integration(self):
		with self.assertRaises(HttpError):
			self._run(_make_http_error_with_reason(403, "insufficientPermissions"))


class TestGoogleCalendarSyncToken(FrappeTestCase):
	"""Uses a real Google Calendar document: the bug this covers lives in the interaction
	between db_set, set_encrypted_password and get_password, which mocks would hide."""

	def setUp(self):
		google_settings = frappe.get_doc("Google Settings")
		google_settings.enable = 1
		google_settings.client_id = "test-client-id"
		google_settings.client_secret = "test-client-secret"
		google_settings.save()

		self.account = frappe.get_doc(
			{
				"doctype": "Google Calendar",
				"calendar_name": f"Sync Token Test {frappe.generate_hash(length=8)}",
				"reference_document": "Event",
				"google_calendar_id": "primary@example.com",
				"refresh_token": "test-refresh-token",
			}
		).insert()

	def _sync_with_google_raising(self, error: HttpError):
		google_calendar = MagicMock()
		google_calendar.events.return_value.list.return_value.execute.side_effect = error

		with patch(
			"frappe.integrations.doctype.google_calendar.google_calendar.get_google_calendar_object",
			return_value=(google_calendar, self.account),
		):
			# the 410 branch commits so the reset survives the failing job; committing here
			# would leak the test's own writes past the rollback
			with patch.object(frappe.db, "commit"):
				sync_events_from_google_calendar(self.account.name)

	def test_expired_sync_token_is_cleared_so_the_next_run_does_a_full_sync(self):
		self.account.db_set("next_sync_token", "expired-token")

		self._sync_with_google_raising(_make_http_error(410, "Sync token is no longer valid"))

		reloaded = frappe.get_doc("Google Calendar", self.account.name)
		self.assertFalse(reloaded.get_password("next_sync_token", raise_exception=False))


class TestGoogleSyncedRecurrenceIsNotMaterialized(FrappeTestCase):
	"""A bounded series synced with Google must stay one recurring Event. @dokos

	Splitting it into one Event per occurrence pushed every copy to Google as a new event.
	"""

	RRULE = "RRULE:FREQ=WEEKLY;UNTIL=20261201T000000Z;BYDAY=MO"

	def setUp(self):
		google_settings = frappe.get_doc("Google Settings")
		google_settings.enable = 1
		google_settings.client_id = "test-client-id"
		google_settings.client_secret = "test-client-secret"
		google_settings.save()

		# push disabled: should_push() returns False, so nothing reaches the Google API
		self.account = frappe.get_doc(
			{
				"doctype": "Google Calendar",
				"calendar_name": f"Recurrence Test {frappe.generate_hash(length=8)}",
				"reference_document": "Event",
				"google_calendar_id": "primary@example.com",
				"refresh_token": "test-refresh-token",
				"push_to_google_calendar": 0,
			}
		).insert()
		self.subject = f"Weekly sync {frappe.generate_hash(length=8)}"

	def _make_event(self, **extra):
		return frappe.get_doc(
			{
				"doctype": "Event",
				"subject": self.subject,
				"starts_on": "2026-11-02 11:00:00",
				"ends_on": "2026-11-02 12:00:00",
				"repeat_this_event": 1,
				"rrule": self.RRULE,
				**extra,
			}
		).insert()

	def _count(self):
		return frappe.db.count("Event", {"subject": self.subject})

	def test_unsynced_bounded_series_is_still_materialized(self):
		self._make_event()
		self.assertGreater(self._count(), 1)

	def test_synced_bounded_series_stays_one_recurring_event(self):
		event = self._make_event(sync_with_google_calendar=1, google_calendar=self.account.name)

		self.assertEqual(self._count(), 1)
		self.assertEqual(frappe.db.get_value("Event", event.name, "rrule"), self.RRULE)

	def test_pulled_bounded_series_stays_one_recurring_event(self):
		from frappe.desk.doctype.event.event import EventGCalSync

		google_event = {
			"id": f"series{frappe.generate_hash(length=10)}",
			"status": "confirmed",
			"summary": self.subject,
			"start": {"dateTime": "2026-11-02T11:00:00+01:00"},
			"end": {"dateTime": "2026-11-02T12:00:00+01:00"},
			"recurrence": [self.RRULE],
			"created": "2026-01-01T00:00:00Z",
			"updated": "2026-11-05T00:00:00Z",
		}
		sync = EventGCalSync()
		sync.pull_insert(self.account, google_event, self.RRULE)
		sync.pull_update(self.account, {**google_event, "description": "edited"}, self.RRULE)

		self.assertEqual(self._count(), 1)
		self.assertEqual(
			frappe.db.get_value("Event", {"google_calendar_event_id": google_event["id"]}, "rrule"),
			self.RRULE,
		)


GCAL_MODULE = "frappe.integrations.doctype.google_calendar.google_calendar"


class TestGoogleCalendarAuthorization(FrappeTestCase):
	"""@dokos: a calendar that Google refuses is paused and shown to its user, not retried forever."""

	def setUp(self):
		google_settings = frappe.get_doc("Google Settings")
		google_settings.enable = 1
		google_settings.client_id = "test-client-id"
		google_settings.client_secret = "test-client-secret"
		google_settings.save()

		self.account = self._make_calendar()
		self.user = self._make_user()

		# the redirect URI is built from the HTTP request, which tests do not have
		redirect_uri = patch(f"{GCAL_MODULE}.get_redirect_uri", return_value="https://example.com/callback")
		redirect_uri.start()
		self.addCleanup(redirect_uri.stop)

	def tearDown(self):
		frappe.set_user("Administrator")

	def _make_calendar(self, **values):
		return frappe.get_doc(
			{
				"doctype": "Google Calendar",
				"calendar_name": f"Authorization Test {frappe.generate_hash(length=8)}",
				"reference_document": "Event",
				"google_calendar_id": "primary@example.com",
				"refresh_token": "test-refresh-token",
				**values,
			}
		).insert()

	def _make_user(self):
		email = f"gcal-{frappe.generate_hash(length=8)}@example.com"
		return frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Calendar",
				"user_type": "System User",
				"send_welcome_email": 0,
				"roles": [{"role": "Blogger"}],
			}
		).insert(ignore_permissions=True)

	def _sync_with_token_response(self, response: dict):
		with patch(f"{GCAL_MODULE}.requests.post") as mock_post, patch.object(frappe.db, "commit"):
			mock_post.return_value.json.return_value = response
			return sync_events_from_google_calendar(self.account.name)

	def test_new_calendar_without_token_is_not_authorized(self):
		account = self._make_calendar(refresh_token=None)
		self.assertEqual(account.authorization_status, "Not authorized")
		self.assertEqual(self.account.authorization_status, "Connected")

	def test_revoked_token_pauses_the_calendar_and_logs_once(self):
		from frappe.integrations.doctype.google_calendar.google_calendar import get_syncable_calendars

		revoked = {"error": "invalid_grant", "error_description": "Token has been expired or revoked."}
		with patch.object(frappe, "log_error") as mock_log:
			message = self._sync_with_token_response(revoked)
			self._sync_with_token_response(revoked)

		mock_log.assert_called_once()
		self.assertEqual(mock_log.call_args.kwargs["reference_name"], self.account.name)

		self.account.reload()
		self.assertEqual(self.account.authorization_status, "Disconnected")
		self.assertIn("invalid_grant", self.account.authorization_error)
		self.assertTrue(self.account.authorization_failed_on)
		self.assertIn(self.account.name, message)
		self.assertNotIn(self.account.name, get_syncable_calendars())
		self.assertIn(self.account.name, get_syncable_calendars(self.account.name))

	def test_refresh_error_during_the_pull_pauses_the_calendar(self):
		from google.auth.exceptions import RefreshError

		google_calendar = MagicMock()
		google_calendar.events.return_value.list.return_value.execute.side_effect = RefreshError(
			"invalid_grant: Bad Request"
		)
		with patch(f"{GCAL_MODULE}.get_google_calendar_object", return_value=(google_calendar, self.account)):
			sync_events_from_google_calendar(self.account.name)

		self.assertEqual(self.account.reload().authorization_status, "Disconnected")

	def test_missing_calendar_in_google_is_reported(self):
		google_calendar = MagicMock()
		google_calendar.events.return_value.list.return_value.execute.side_effect = _make_http_error(
			404, "Not Found"
		)
		with patch(f"{GCAL_MODULE}.get_google_calendar_object", return_value=(google_calendar, self.account)):
			sync_events_from_google_calendar(self.account.name)

		self.assertEqual(self.account.reload().authorization_status, "Calendar not found")

	def test_a_user_without_write_permission_cannot_reconnect_or_disable(self):
		from frappe.integrations.doctype.google_calendar.google_calendar import (
			disable_calendar,
			get_disconnected_calendars_for_boot,
			mark_disconnected,
			reconnect,
		)

		self.account.db_set("user", self.user.name)
		mark_disconnected(self.account, "Disconnected", "invalid_grant")

		frappe.set_user(self.user.name)
		bootinfo = frappe._dict()
		get_disconnected_calendars_for_boot(bootinfo)
		self.assertEqual([c.name for c in bootinfo.disconnected_google_calendars], [self.account.name])
		self.assertFalse(bootinfo.disconnected_google_calendars[0].can_manage)

		self.assertRaises(frappe.PermissionError, reconnect, self.account.name)
		self.assertRaises(frappe.PermissionError, disable_calendar, self.account.name)

	def test_owner_can_reconnect_and_disable(self):
		from frappe.integrations.doctype.google_calendar.google_calendar import (
			disable_calendar,
			get_disconnected_calendars_for_boot,
			mark_disconnected,
			reconnect,
		)

		frappe.set_user(self.user.name)
		account = frappe.get_doc(
			{
				"doctype": "Google Calendar",
				"calendar_name": f"Owned Calendar {frappe.generate_hash(length=8)}",
				"reference_document": "Event",
				"user": self.user.name,
				"refresh_token": "test-refresh-token",
			}
		).insert()
		mark_disconnected(account, "Disconnected", "invalid_grant")

		bootinfo = frappe._dict()
		get_disconnected_calendars_for_boot(bootinfo)
		self.assertTrue(bootinfo.disconnected_google_calendars[0].can_manage)
		self.assertIn("state=", reconnect(account.name)["url"])

		disable_calendar(account.name)
		self.assertEqual(account.reload().enable, 0)

	def test_callback_reconnects_the_calendar_named_in_its_state(self):
		from frappe.integrations.doctype.google_calendar.google_calendar import (
			google_callback,
			mark_disconnected,
			reconnect,
		)

		other = self._make_calendar()
		mark_disconnected(self.account, "Calendar not found", "404")
		mark_disconnected(other, "Disconnected", "invalid_grant")

		state = reconnect(self.account.name, redirect_to="/desk/event")["url"].split("state=")[1]
		reconnect(other.name)

		with patch(f"{GCAL_MODULE}.requests.post") as mock_post, patch.object(frappe.db, "commit"):
			mock_post.return_value.json.return_value = {"refresh_token": "new-refresh-token"}
			google_callback(code="auth-code", state=state)

		self.account.reload()
		self.assertEqual(self.account.authorization_status, "Connected")
		self.assertEqual(self.account.refresh_token, "new-refresh-token")
		self.assertFalse(self.account.authorization_failed_on)
		self.assertFalse(self.account.google_calendar_id)
		self.assertEqual(frappe.local.response["location"], "/desk/event")
		self.assertEqual(other.reload().authorization_status, "Disconnected")

		# a state is single use
		self.assertRaises(frappe.ValidationError, google_callback, code="auth-code", state=state)

	def test_daily_digest_lists_disconnected_calendars(self):
		from frappe.integrations.doctype.google_calendar.google_calendar import (
			mark_disconnected,
			notify_disconnected_calendars,
		)

		frappe.db.set_value("Google Calendar", {"name": ("!=", self.account.name)}, "enable", 0)
		with patch(
			"frappe.desk.doctype.notification_log.notification_log.enqueue_create_notification"
		) as mock_notify:
			notify_disconnected_calendars()
			mock_notify.assert_not_called()

			mark_disconnected(self.account, "Disconnected", "invalid_grant")
			notify_disconnected_calendars()

		mock_notify.assert_called_once()
		notification = mock_notify.call_args[0][1]
		self.assertEqual(notification["subject"], "1 Google Calendar is disconnected")
		self.assertIn(self.account.name, notification["email_content"])
