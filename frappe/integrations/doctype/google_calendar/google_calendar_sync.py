# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE

import json
from typing import TYPE_CHECKING

from googleapiclient.errors import HttpError

import frappe
from frappe import _
from frappe.integrations.doctype.google_calendar.google_calendar import (
	PAUSED_AUTHORIZATION_STATUSES,
	classify_gcal_error,
	format_date_according_to_google_calendar,
	get_google_calendar_object,
	get_timezone_naive_datetime,
	is_authorization_error,
	mark_disconnected,
)
from frappe.utils import get_datetime

if TYPE_CHECKING:
	from frappe.model.document import Document


class GoogleCalendarSyncController:
	"""
	Base class for two-way Google Calendar sync.

	Subclass this in your app and implement the four abstract methods.
	The base class owns all shared logic: datetime parsing, push guards,
	error handling, and realtime notifications.

	Minimal subclass example
	------------------------
	class MyDocGCalSync(GoogleCalendarSyncController):
	    doctype = "My DocType"

	    def get_frappe_doc(self, event):
	        name = frappe.db.exists(self.doctype, {"google_calendar_event_id": event.get("id")})
	        return frappe.get_doc(self.doctype, name) if name else None

	    def build_frappe_doc_fields(self, account, event, recurrence):
	        starts_on, ends_on = self.parse_gcal_datetimes(event)
	        if not starts_on or not ends_on:
	            frappe.log_error(title=f"GCal - missing datetime on {event.get('id')}")
	            return None
	        return {"title": event.get("summary"), "starts_on": starts_on, ...}

	    def build_gcal_event_body(self, doc):
	        return {"summary": doc.title, "description": doc.notes, "recurrence": [...]}

	    def cancel_or_delete(self, doc):
	        doc.db_set("status", "Cancelled")

	Hook registration (hooks.py)
	-----------------------------
	gcalendar_integrations = {
	    "My DocType": {
	        "pull_insert": ["myapp.path.to.sync_module.pull_insert"],
	        "pull_update": ["myapp.path.to.sync_module.pull_update"],
	        "pull_delete":  ["myapp.path.to.sync_module.pull_delete"],
	    }
	}
	"""

	#: Set to the DocType name in the subclass.
	doctype: str = ""

	# ------------------------------------------------------------------
	# Abstract interface — subclass must implement
	# ------------------------------------------------------------------

	def get_frappe_doc(self, event: dict) -> "Document | None":
		"""Return the existing Frappe doc for the given GCal event, or None."""
		raise NotImplementedError

	def build_frappe_doc_fields(
		self, account: "Document", event: dict, recurrence: "str | None"
	) -> "dict | None":
		"""
		Map a GCal event to Frappe doc fields.
		Return None to skip the event (e.g. after logging a parse error).
		"""
		raise NotImplementedError

	def build_gcal_event_body(self, doc: "Document") -> dict:
		"""
		Build the GCal event body dict (summary, description, recurrence …).
		Date/time fields are added automatically by the base class.
		"""
		raise NotImplementedError

	def cancel_or_delete(self, doc: "Document") -> None:
		"""
		Handle a cancelled GCal event. Cancel or delete the Frappe doc
		according to the DocType's own rules (links, children, status, …).
		"""
		raise NotImplementedError

	# ------------------------------------------------------------------
	# Override hooks — subclass may override for custom behaviour
	# ------------------------------------------------------------------

	def should_push(self, doc: "Document") -> bool:
		"""
		Return True if this doc should be pushed to Google Calendar.
		Override to add extra conditions; call super().should_push(doc)
		to keep the standard guards.
		"""
		if getattr(doc.flags, "pulled_from_google_calendar", False):
			return False
		if not doc.get("sync_with_google_calendar"):
			return False
		return can_push_to(doc.get("google_calendar"))

	def cancel_occurrence(self, account: "Document", event: dict) -> None:
		"""
		Handle a single cancelled occurrence of a recurring series.

		Google delivers these as their own item, with a compound id
		(``<masterId>_<utcStamp>``) that matches no stored document — only the master is
		stored. ``event["recurringEventId"]`` points at the master and
		``event["originalStartTime"]`` at the occurrence.

		Default: no-op, so a DocType that does not model recurrence is unaffected.
		"""

	def _after_pull_insert(self, doc: "Document", google_event: dict) -> None:
		"""Called after a new Frappe doc is inserted from a GCal pull. Override for extra setup."""

	def _after_pull_update(self, doc: "Document", google_event: dict) -> None:
		"""Called after an existing Frappe doc is saved from a GCal pull. Override for extra steps."""

	def _get_extra_push_params(self) -> dict:
		"""Extra keyword arguments forwarded to GCal events().insert() and events().update().
		Override to add e.g. sendUpdates='all'."""
		return {}

	def _apply_gcal_status(self, gcal_event: dict, doc: "Document") -> None:
		"""Set the status field on the outgoing GCal event dict.
		Override for DocType-specific cancelled/closed logic."""
		gcal_event["status"] = "cancelled" if doc.get("status") == "Cancelled" else "confirmed"

	# ------------------------------------------------------------------
	# Shared utilities
	# ------------------------------------------------------------------

	@staticmethod
	def parse_gcal_datetimes(event: dict) -> "tuple[str | None, str | None]":
		"""
		Extract (starts_on, ends_on) from a GCal event dict.
		Returns (None, None) on a malformed event.
		"""
		start = event.get("start") or {}
		end = event.get("end") or {}

		starts_on = get_datetime(start["date"]) if start.get("date") else get_timezone_naive_datetime(start)
		ends_on = get_datetime(end["date"]) if end.get("date") else get_timezone_naive_datetime(end)

		if not starts_on or not ends_on:
			return None, None

		return starts_on, ends_on

	@staticmethod
	def parse_gcal_original_start(event: dict):
		"""
		Extract the original start of a cancelled recurring occurrence.

		Returns a system-timezone-naive datetime — the same transform used when
		``starts_on`` was written on pull, so the two are directly comparable.
		"""
		original = event.get("originalStartTime") or event.get("start") or {}

		if original.get("date"):
			return get_datetime(original["date"])

		value = get_timezone_naive_datetime(original)
		return get_datetime(value) if value else None

	# ------------------------------------------------------------------
	# Pull: GCal → Frappe
	# ------------------------------------------------------------------

	def pull_insert(self, account: "Document", event: dict, recurrence: "str | None" = None) -> None:
		"""Create a new Frappe doc from a confirmed GCal event."""
		fields = self.build_frappe_doc_fields(account, event, recurrence)
		if not fields:
			return
		doc = frappe.new_doc(self.doctype)
		doc.update(fields)
		# @dokos: attribute the document to the calendar's linked user, not to whoever
		# is running the sync job. This runs in a background job (frappe.session.user
		# is "Administrator" there), so every doc pulled from every user's calendar
		# would otherwise end up owned by Administrator instead of that user - see
		# frappe/frappe@addf682a upstream. A subclass can still override by returning
		# its own "owner" from build_frappe_doc_fields().
		if account.user and not fields.get("owner"):
			doc.owner = account.user
		doc.flags.pulled_from_google_calendar = True
		doc.insert(ignore_permissions=True)
		self._after_pull_insert(doc, event)

	def pull_update(self, account: "Document", event: dict, recurrence: "str | None" = None) -> None:
		"""Update an existing Frappe doc from a modified GCal event."""
		existing = self.get_frappe_doc(event)
		if not existing:
			return
		fields = self.build_frappe_doc_fields(account, event, recurrence)
		if not fields:
			return
		if not self._has_changes(existing, fields):
			return
		existing.update(fields)
		existing.flags.pulled_from_google_calendar = True
		existing.save()
		self._after_pull_update(existing, event)

	def pull_delete(self, account: "Document", event: dict) -> None:
		"""Cancel or delete the Frappe doc when a GCal event is cancelled."""
		existing = self.get_frappe_doc(event)
		if not existing:
			# A cancelled *occurrence* of a recurring series arrives with a compound id
			# ("<masterId>_<originalStart>") that matches no stored document — only the master
			# is stored. Hand it to the DocType so the occurrence can be excluded.
			if event.get("recurringEventId"):
				self.cancel_occurrence(account, event)
			return
		existing.flags.pulled_from_google_calendar = True
		self.cancel_or_delete(existing)

	# ------------------------------------------------------------------
	# Reconciliation: repair documents whose GCal tombstone was never applied
	# ------------------------------------------------------------------

	#: Opt-in. Reconciliation spends one API call per candidate, so a DocType must declare
	#: both that it wants the sweep and (via get_reconcile_extra_filters) how to narrow it.
	reconcile_enabled: bool = False

	#: Documents re-checked against Google per calendar per run.
	reconcile_batch_size: int = 500

	def get_reconcile_extra_filters(self) -> dict:
		"""
		DocType-specific "still active" filters.

		The base class has no idea what this DocType's status field is called, so subclasses
		declare it here. Narrow filters are what keeps the API cost down.
		"""
		return {}

	def get_reconcile_candidates(self, account: "Document", limit: int) -> list[str]:
		"""Names of documents that should still exist in Google Calendar."""
		filters = {
			"google_calendar": account.name,
			"google_calendar_event_id": ("is", "set"),
			"sync_with_google_calendar": 1,
		}
		filters.update(self.get_reconcile_extra_filters())

		return frappe.get_all(self.doctype, filters=filters, order_by="name asc", limit=limit, pluck="name")

	def reconcile(self, account: "Document") -> dict:
		"""
		Re-check stored documents against Google and cancel the ones Google no longer has.

		The incremental pull can lose a deletion for good (a tombstone consumed while the
		sync token advanced), leaving a document alive and still generating reminders. This
		is the only thing that repairs such an orphan. @dokos
		"""
		if not self.reconcile_enabled:
			return {"checked": 0, "cancelled": 0, "skipped": True}

		try:
			google_calendar, account = get_google_calendar_object(account.name)
		except Exception as err:
			if not is_authorization_error(err):
				raise
			mark_disconnected(account, "Disconnected", str(err))
			return {"checked": 0, "cancelled": 0, "skipped": True}

		names = self.get_reconcile_candidates(account, self.reconcile_batch_size)

		if len(names) == self.reconcile_batch_size:
			frappe.log_error(
				title=_("Google Calendar - Reconciliation batch full for {0}").format(account.name),
				message=_("Only the first {0} documents were checked this run.").format(len(names)),
			)

		checked = cancelled = 0
		for name in names:
			doc = frappe.get_doc(self.doctype, name)
			try:
				google_event = (
					google_calendar.events()
					.get(calendarId=account.google_calendar_id, eventId=doc.google_calendar_event_id)
					.execute()
				)
			except HttpError as err:
				outcome = classify_gcal_error(err)
				if outcome == "gone":
					self._reconcile_cancel(doc)
					cancelled += 1
					continue
				if outcome == "backoff":
					frappe.log_error(
						title=_("Google Calendar - Reconciliation backed off for {0}").format(account.name)
					)
					break
				raise

			checked += 1
			if google_event.get("status") == "cancelled":
				self._reconcile_cancel(doc)
				cancelled += 1

		return {"checked": checked, "cancelled": cancelled}

	def _reconcile_cancel(self, doc: "Document") -> None:
		# Google is the source of truth here; never bounce the cancellation back to it.
		doc.flags.pulled_from_google_calendar = True
		self.cancel_or_delete(doc)

	# ------------------------------------------------------------------
	# Push: Frappe → GCal
	# ------------------------------------------------------------------

	def push_insert(self, doc: "Document") -> None:
		"""Insert a new GCal event for the given Frappe doc."""
		if not self.should_push(doc):
			return

		if not (connection := self._connect(doc)):
			return
		google_calendar, account = connection
		body = self._build_full_event_body(doc)

		extra = self._get_extra_push_params()
		try:
			result = (
				google_calendar.events()
				.insert(calendarId=doc.google_calendar_id, body=body, **extra)
				.execute()
			)
			doc.db_set("google_calendar_event_id", result.get("id"), update_modified=False)
			self._notify_synced()
		except HttpError as err:
			self._raise_push_error(err, doc, account)

	def push_update(self, doc: "Document") -> None:
		"""Update the GCal event for a modified Frappe doc."""
		if not self.should_push(doc):
			return

		if doc.get("modified") == doc.get("creation"):
			# On_update fires on insert too; skip to avoid duplicate push with push_insert.
			return

		if not doc.get("google_calendar_event_id"):
			# sync_with_google_calendar was enabled after creation — insert instead.
			self.push_insert(doc)
			return

		if not (connection := self._connect(doc)):
			return
		google_calendar, account = connection
		extra = self._get_extra_push_params()

		try:
			event = (
				google_calendar.events()
				.get(calendarId=doc.google_calendar_id, eventId=doc.google_calendar_event_id)
				.execute()
			)
			event.update(self._build_full_event_body(doc))
			self._apply_gcal_status(event, doc)
			google_calendar.events().update(
				calendarId=doc.google_calendar_id,
				eventId=doc.google_calendar_event_id,
				body=event,
				**extra,
			).execute()
			self._notify_synced()
		except HttpError as err:
			self._raise_push_error(err, doc, account)

	def push_delete(self, doc: "Document") -> None:
		"""Cancel the GCal event when the Frappe doc is deleted or cancelled."""
		if not doc.get("google_calendar_event_id"):
			return
		if getattr(doc.flags, "pulled_from_google_calendar", False):
			return
		if not doc.get("sync_with_google_calendar"):
			return
		if not can_push_to(doc.get("google_calendar")):
			return

		try:
			google_calendar, _account = get_google_calendar_object(doc.google_calendar)
			event = (
				google_calendar.events()
				.get(calendarId=doc.google_calendar_id, eventId=doc.google_calendar_event_id)
				.execute()
			)
			event["status"] = "cancelled"
			google_calendar.events().update(
				calendarId=doc.google_calendar_id,
				eventId=doc.google_calendar_event_id,
				body=event,
			).execute()
		except HttpError as err:
			frappe.msgprint(f"{_('Google Error')}: {json.loads(err.content)['error']['message']}")
		except Exception as err:
			if not is_authorization_error(err):
				raise
			# @dokos: an expired or revoked authorization must never block the deletion of the document
			self._mark_disconnected(doc, err)
			frappe.msgprint(
				_(
					"The Google Calendar authorization is no longer valid. The event was not cancelled in Google Calendar: reconnect Google Calendar and remove it manually."
				),
				indicator="orange",
			)

	# ------------------------------------------------------------------
	# Private helpers
	# ------------------------------------------------------------------

	def _connect(self, doc: "Document"):
		"""Return the Google service and account, or None when Google refused the authorization.

		@dokos: a lost authorization pauses the calendar instead of blocking the save of the document.
		"""
		try:
			return get_google_calendar_object(doc.google_calendar)
		except Exception as err:
			if not is_authorization_error(err):
				raise
			self._mark_disconnected(doc, err)
			frappe.msgprint(
				_(
					"The Google Calendar authorization is no longer valid. {0} was saved but not synced with Google Calendar."
				).format(doc.name),
				indicator="orange",
			)

	@staticmethod
	def _mark_disconnected(doc: "Document", err: Exception) -> None:
		account = frappe.get_doc("Google Calendar", doc.google_calendar)
		mark_disconnected(account, "Disconnected", str(err))

	def _build_full_event_body(self, doc: "Document") -> dict:
		body = self.build_gcal_event_body(doc)
		body.update(
			format_date_according_to_google_calendar(
				doc.get("all_day", 0),
				get_datetime(doc.starts_on),
				get_datetime(doc.ends_on),
			)
		)
		return body

	@staticmethod
	def _has_changes(doc: "Document", new_fields: dict) -> bool:
		return any(str(doc.get(f)) != str(v) for f, v in new_fields.items())

	@staticmethod
	def _notify_synced() -> None:
		frappe.publish_realtime(
			"event_synced",
			{"message": _("Event Synced with Google Calendar.")},
			user=frappe.session.user,
		)

	@staticmethod
	def _raise_push_error(err: HttpError, doc: "Document", account: "Document") -> None:
		frappe.msgprint(f"{_('Google Error')}: {json.loads(err.content)['error']['message']}")
		frappe.throw(
			_("Google Calendar - Could not sync Event {0} in Google Calendar {1}, error code {2}.").format(
				doc.name, account.name, err.resp.status
			)
		)


def can_push_to(google_calendar: str | None) -> bool:
	"""Whether documents of this calendar are pushed: never while it is paused. @dokos"""
	if not google_calendar:
		return False

	calendar = frappe.db.get_value(
		"Google Calendar",
		google_calendar,
		["push_to_google_calendar", "authorization_status"],
		as_dict=True,
	)
	return bool(
		calendar
		and calendar.push_to_google_calendar
		and calendar.authorization_status not in PAUSED_AUTHORIZATION_STATUSES
	)
