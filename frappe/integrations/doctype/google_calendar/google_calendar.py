# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE


import json
from datetime import timedelta
from typing import TYPE_CHECKING
from urllib.parse import quote

import requests

import frappe
from frappe import _, _lt
from frappe.integrations.google_oauth import GoogleOAuth
from frappe.model.document import Document
from frappe.utils import (
	convert_utc_to_system_timezone,
	get_datetime,
	get_email_address,
	get_request_site_address,
	get_system_timezone,
)
from frappe.utils.password import set_encrypted_password

if TYPE_CHECKING:
	from googleapiclient.errors import HttpError

	from frappe.desk.doctype.event.event import Event

SCOPES = "https://www.googleapis.com/auth/calendar"


allow_google_calendar_label = _lt("Allow Google Calendar Access")


class GoogleCalendar(Document):
	_DOCTYPE_NAME = "Google Calendar"

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		authorization_code: DF.Password | None
		calendar_name: DF.Data
		enable: DF.Check
		google_calendar_id: DF.Data | None
		next_sync_token: DF.Password | None
		pull_from_google_calendar: DF.Check
		sync_as_public: DF.Check
		push_to_google_calendar: DF.Check
		reference_document: DF.Literal[None]
		refresh_token: DF.Data | None
		user: DF.Link | None
	# end: auto-generated types

	def validate(self):
		google_settings = frappe.get_cached_doc("Google Settings")
		if not google_settings.enable:
			frappe.throw(_("Enable Google API in Google Settings."))

		if (not google_settings.client_id and not frappe.conf.google_client_id) or (
			not google_settings.client_secret and not frappe.conf.google_client_secret
		):
			frappe.throw(_("Enter Client Id and Client Secret in Google Settings."))

		return google_settings

	def get_access_token(self):
		google_settings = self.validate()

		if not self.refresh_token:
			raise frappe.ValidationError(
				_("Click on {0} to generate Refresh Token.").format(frappe.bold(allow_google_calendar_label))
			)

		# @dokos: syncing runs every ~4 minutes while a Google access token is valid for
		# roughly an hour - without caching, every sync for every calendar refreshes the
		# token from scratch, which doesn't scale to hundreds of enabled calendars.
		cache_key = f"google_calendar_access_token:{self.name}"
		if cached_token := frappe.cache.get_value(cache_key):
			return cached_token

		data = {
			"client_id": google_settings.client_id or frappe.conf.google_client_id,
			"client_secret": google_settings.get_password(fieldname="client_secret", raise_exception=False)
			or frappe.conf.google_client_secret,
			"refresh_token": self.refresh_token,
			"grant_type": "refresh_token",
			"scope": SCOPES,
		}

		try:
			r = requests.post(GoogleOAuth.OAUTH_URL, data=data).json()
		except (requests.exceptions.HTTPError, ValueError):
			frappe.throw(
				_(
					"Something went wrong during the token generation. Click on {0} to generate a new one."
				).format(frappe.bold(allow_google_calendar_label))
			)

		access_token = r.get("access_token")
		expires_in = r.get("expires_in")
		if access_token and expires_in:
			# refresh a little early so a cached token is never handed out already-expired
			frappe.cache.set_value(cache_key, access_token, expires_in_sec=max(int(expires_in) - 60, 60))

		return access_token


@frappe.whitelist()
def get_reference_options():
	return [x for x in frappe.get_hooks("gcalendar_integrations")]


@frappe.whitelist()
def authorize_access(g_calendar: str, reauthorize: bool = False):
	"""
	If no Authorization code get it from Google and then request for Refresh Token.
	Google Calendar Name is set to flags to set_value after Authorization Code is obtained.
	"""
	google_calendar = frappe.get_doc("Google Calendar", g_calendar)
	google_calendar.check_permission("write")

	google_settings = frappe.get_cached_doc("Google Settings")

	redirect_uri = (
		f"{get_request_site_address(full_address=True)}"
		f"?cmd={google_callback.__module__}.{google_callback.__qualname__}"
	)

	if not google_calendar.authorization_code or reauthorize:
		frappe.cache.hset("google_calendar", "google_calendar", google_calendar.name)
		return get_authentication_url(
			client_id=google_settings.client_id or frappe.conf.google_client_id,
			redirect_uri=redirect_uri,
		)

	data = {
		"code": google_calendar.get_password(fieldname="authorization_code", raise_exception=False),
		"client_id": google_settings.client_id,
		"client_secret": google_settings.get_password(fieldname="client_secret", raise_exception=False),
		"redirect_uri": redirect_uri,
		"grant_type": "authorization_code",
	}

	try:
		r = requests.post(GoogleOAuth.OAUTH_URL, data=data).json()
	except Exception as e:
		frappe.throw(e)

	if "refresh_token" in r:
		frappe.db.set_value("Google Calendar", google_calendar.name, "refresh_token", r["refresh_token"])
		frappe.db.commit()

	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = google_calendar.get_url()

	frappe.msgprint(_("Google Calendar has been configured."), indicator="green")


def get_authentication_url(client_id=None, redirect_uri=None):
	return {
		"url": "https://accounts.google.com/o/oauth2/v2/auth?access_type=offline&response_type=code&prompt=consent&client_id={}&include_granted_scopes=true&scope={}&redirect_uri={}".format(
			client_id, SCOPES, redirect_uri
		)
	}


@frappe.whitelist()
def google_callback(code: str | None = None):
	"""
	Authorization code is sent to callback as per the API configuration
	"""
	google_calendar = frappe.cache.hget("google_calendar", "google_calendar")
	frappe.db.set_value("Google Calendar", google_calendar, "authorization_code", code)
	frappe.db.commit()

	authorize_access(google_calendar)


@frappe.whitelist()
def sync(g_calendar: str | None = None):
	filters = {"enable": 1, "pull_from_google_calendar": 1}
	user_messages = []

	if g_calendar:
		filters.update({"name": g_calendar})

	for g in frappe.get_list("Google Calendar", filters=filters, pluck="name"):
		user_messages.append(sync_events_from_google_calendar(g))

	return user_messages


def enqueue_calendar_sync():
	"""Scheduled entry point ("all" bucket, every ~4 minutes).

	@dokos: syncing every enabled calendar serially in one job means one job occupies
	one worker for the combined duration of every calendar, and (since nothing here
	catches per-calendar exceptions) one calendar failing aborts every calendar queued
	behind it for that run. Fan out one job per calendar instead, so hundreds of
	calendars sync in true parallel across the worker pool and a failure in one job
	can't affect any other. `sync()` itself stays synchronous - it's also the
	whitelisted method the "Sync Calendar" button calls directly for one calendar and
	expects a message back from.
	"""
	filters = {"enable": 1, "pull_from_google_calendar": 1}
	for g in frappe.get_list("Google Calendar", filters=filters, pluck="name"):
		frappe.enqueue(
			"frappe.integrations.doctype.google_calendar.google_calendar.sync_events_from_google_calendar",
			queue="long",
			g_calendar=g,
			enqueue_after_commit=True,
		)


def get_google_calendar_object(g_calendar):
	"""Return an object of Google Calendar along with Google Calendar doc."""
	import google.oauth2.credentials
	from googleapiclient.discovery import build

	google_settings = frappe.get_cached_doc("Google Settings")
	account: GoogleCalendar = frappe.get_doc("Google Calendar", g_calendar)

	credentials = google.oauth2.credentials.Credentials(
		token=account.get_access_token(),
		refresh_token=account.get_password(fieldname="refresh_token", raise_exception=False),
		token_uri=GoogleOAuth.OAUTH_URL,
		client_id=google_settings.client_id,
		client_secret=google_settings.get_password(fieldname="client_secret", raise_exception=False),
		scopes=[SCOPES],
	)

	google_calendar = build(
		serviceName="calendar", version="v3", credentials=credentials, static_discovery=False
	)

	account.reload()
	if not account.google_calendar_id:
		# @dokos: only hit the API to create/verify the calendar when we don't already
		# have an id. A live GET here on every sync run (every ~4 minutes, for every
		# enabled calendar) is a near-always-successful round trip that doesn't scale
		# to hundreds of calendars - if the calendar really was deleted upstream,
		# events().list() below surfaces that on its own.
		check_google_calendar(account, google_calendar)

	return google_calendar, account.reload()


def check_google_calendar(account: GoogleCalendar, google_calendar):
	"""
	Checks if Google Calendar is present with the specified name.
	If not, creates one.
	"""
	from googleapiclient.errors import HttpError

	if account.google_calendar_id:
		try:
			return google_calendar.calendars().get(calendarId=account.google_calendar_id).execute()
		except HttpError as err:
			frappe.throw(
				_("Google Calendar - Could not find Calendar for {0}, error code {1}.").format(
					account.name, err.resp.status
				)
			)

	# If no Calendar ID create a new Calendar
	calendar = {
		"summary": account.calendar_name,
		"timeZone": frappe.get_system_settings("time_zone"),
	}
	try:
		created_calendar = google_calendar.calendars().insert(body=calendar).execute()
	except HttpError as err:
		frappe.msgprint(f"{_('Google Error')}: {json.loads(err.content)['error']['message']}")
		frappe.throw(
			_("Google Calendar - Could not create Calendar for {0}, error code {1}.").format(
				account.name, err.resp.status
			)
		)
	account.db_set("google_calendar_id", created_calendar.get("id"))
	frappe.db.commit()


def sync_events_from_google_calendar(g_calendar, method=None, page_length=500):
	"""
	Syncs Events from Google Calendar in Framework Calendar.
	Google Calendar returns nextSyncToken when all the events in Google Calendar are fetched.
	nextSyncToken is returned at the very last page
	https://developers.google.com/calendar/v3/sync
	"""
	from googleapiclient.errors import HttpError

	google_calendar, account = get_google_calendar_object(g_calendar)

	if not account.pull_from_google_calendar:
		return

	sync_token = account.get_password(fieldname="next_sync_token", raise_exception=False) or None
	events = frappe._dict()
	results = []
	pending_sync_token = None
	while True:
		try:
			# API Response listed at EOF
			events = (
				google_calendar.events()
				.list(
					calendarId=account.google_calendar_id,
					maxResults=page_length,
					singleEvents=False,
					showDeleted=True,
					syncToken=sync_token,
					pageToken=events.get("nextPageToken"),
				)
				.execute()
			)
		except HttpError as err:
			msg = _(
				"Google Calendar - Could not fetch event from Google Calendar, error code {0}: {1}"
			).format(err.resp.status, json.loads(err.content).get("error", {}).get("message"))

			if err.resp.status == 410:
				sync_token = None
				# @dokos: next_sync_token is a Password field, and get_password() returns the
				# doctype column whenever it holds a value - which is where the success path
				# below puts the token, via db_set. Clearing __Auth alone leaves that stale
				# token readable, so the reset never takes and the calendar 410s on every
				# run forever, pulling nothing.
				account.db_set("next_sync_token", None)
				set_encrypted_password("Google Calendar", account.name, "", "next_sync_token")
				frappe.db.commit()
				msg += " " + _("Sync token was invalid and has been reset. Retry syncing.")
				frappe.msgprint(msg, title="Invalid Sync Token", indicator="blue")
				break
			elif classify_gcal_error(err) == "backoff":
				# @dokos: rate limits and Google-side hiccups become common once hundreds of
				# calendars are polling concurrently - come back on the next scheduled tick
				# instead of throwing, which would also abort every other calendar still
				# queued behind this one in the same sync() dispatch.
				frappe.log_error(
					title=_("Google Calendar - Temporary error for {0}, will retry next run").format(
						account.name
					),
					message=msg,
				)
				return _("Google Calendar sync postponed - temporary error: {0}").format(msg)
			else:
				frappe.throw(msg)

		results.extend(event for event in events.get("items", []))
		if not events.get("nextPageToken"):
			pending_sync_token = events.get("nextSyncToken")
			break

	# @dokos: the sync token must only be advanced once every event in the batch has been
	# applied. Persisting it up front means a single swallowed failure below loses the
	# delta for good — Google never resends it, so a deletion tombstone would be dropped
	# and the local document stays alive forever.
	failed = 0

	for idx, event in enumerate(results):
		frappe.publish_realtime(
			"import_google_calendar",
			{"progress": idx + 1, "total": len(results)},
			user=frappe.session.user,
		)

		# Roll back only the failing event: on Postgres a failed statement poisons the whole
		# transaction, so without a savepoint every later event would fail too. @dokos
		savepoint = f"gcal_sync_{idx}"
		frappe.db.savepoint(savepoint)

		try:
			# If Google Calendar Event if confirmed, then create an Event
			if event.get("status") == "confirmed":
				recurrence = get_rrule_line(event)

				if not frappe.db.exists(
					account.reference_document, {"google_calendar_event_id": event.get("id")}
				):
					call_calendar_hook(
						"pull_insert", **{"account": account, "event": event, "recurrence": recurrence}
					)
				elif (get_datetime(event.get("updated")) - get_datetime(event.get("created"))) < timedelta(
					seconds=2
				):
					continue
				else:
					call_calendar_hook(
						"pull_update", **{"account": account, "event": event, "recurrence": recurrence}
					)
			elif event.get("status") == "cancelled":
				call_calendar_hook("pull_delete", **{"account": account, "event": event})
		except Exception:
			frappe.db.rollback(save_point=savepoint)
			failed += 1
			frappe.log_error(
				title=_("Google Calendar - Failed to process event {0}").format(event.get("id")),
			)

	if pending_sync_token and not failed:
		account.db_set("next_sync_token", pending_sync_token)

	if failed:
		return _("{0} Google Calendar Events synced, {1} failed and will be retried.").format(
			len(results) - failed, failed
		)
	elif not results:
		return _("No Google Calendar Event to sync.")
	elif len(results) == 1:
		return _("1 Google Calendar Event synced.")
	else:
		return _("{0} Google Calendar Events synced.").format(len(results))


def insert_event_to_calendar(account, event, recurrence=None):
	"""
	Inserts event in Frappe Calendar during Sync
	"""
	calendar_event = {
		"doctype": "Event",
		"subject": event.get("summary") or "No Title",
		"description": event.get("description"),
		"google_calendar_event": 1,
		"google_calendar": account.name,
		"google_calendar_id": account.google_calendar_id,
		"google_calendar_event_id": event.get("id"),
		"google_meet_link": event.get("hangoutLink"),
		"pulled_from_google_calendar": 1,
		"event_type": "Public" if account.sync_as_public else "Private",
	} | google_calendar_to_repeat_on(recurrence=recurrence, start=event.get("start"), end=event.get("end"))

	e: Event = frappe.get_doc(calendar_event)
	update_participants_in_event(calendar_event=e, google_event=event)
	e.insert(ignore_permissions=True)
	e.db_set("owner", account.user, update_modified=False)


def update_participants_in_event(calendar_event: "Event", google_event: dict):
	google_event_participants = [
		attendee["email"] for attendee in google_event.get("attendees", []) if not attendee.get("self")
	]
	in_system_participants = frappe.get_all(
		"User",
		filters={
			"email": ("in", [email.lower() for email in google_event_participants]),
			"name": ("not in", frappe.STANDARD_USERS),
		},
		pluck="name",
	)

	existing_calendar_participants = [
		participant.reference_docname
		for participant in calendar_event.event_participants
		if participant.reference_doctype == "User"
	]

	for participant in in_system_participants:
		if participant not in existing_calendar_participants:
			calendar_event.add_participant("User", participant)

	# Add a Guest user to indicate participants not in the system
	if len(in_system_participants) < len(google_event_participants):
		calendar_event.add_participant("User", "Guest")


def classify_gcal_error(err: "HttpError") -> str:
	"""
	Classify a Google API error as ``gone`` / ``backoff`` / ``fatal``.

	Only ``gone`` is safe to act on destructively — 404 and 410 from ``events().get()`` are
	definitive. A rate-limited 403 must never be read as "the event was deleted". @dokos
	"""
	status = err.resp.status

	if status in (404, 410):
		return "gone"

	if status == 429 or status >= 500:
		return "backoff"

	if status == 403:
		errors = json.loads(err.content).get("error", {}).get("errors") or [{}]
		reason = errors[0].get("reason", "")
		return "backoff" if reason in GCAL_TRANSIENT_403_REASONS else "fatal"

	return "fatal"


@frappe.whitelist()
def reconcile_deleted_events(g_calendar: str | None = None):
	"""Re-check synced documents against Google and cancel the ones it no longer has."""
	filters = {"enable": 1, "pull_from_google_calendar": 1}
	if g_calendar:
		filters["name"] = g_calendar

	results = {}
	for name in frappe.get_list("Google Calendar", filters=filters, pluck="name"):
		account = frappe.get_doc("Google Calendar", name)
		controller = get_calendar_controller(account.reference_document)
		if controller:
			results[name] = controller.reconcile(account)

	return results


def get_calendar_controller(reference_document: str | None):
	"""Resolve the GoogleCalendarSyncController registered for a DocType."""
	if not reference_document:
		return None

	controller_path = frappe.get_hooks("gcalendar_integrations").get(reference_document)
	if not controller_path:
		return None

	if isinstance(controller_path, list):
		controller_path = controller_path[-1]

	return frappe.get_attr(controller_path)()


def get_rrule_line(event: dict) -> str | None:
	"""
	Return the RRULE line of a Google event's recurrence array.

	Google may also send EXDATE / RDATE / EXRULE lines. Those are not stored on the
	document — cancelled occurrences are tracked per-document instead — but dropping them
	silently makes the loss undiagnosable, so log once per event. @dokos
	"""
	recurrence = event.get("recurrence") or []
	rrule = next((line for line in recurrence if line.upper().startswith("RRULE")), None)

	if extra := [line for line in recurrence if line is not rrule]:
		frappe.log_error(
			title=_("Google Calendar - Unhandled recurrence rules on event {0}").format(event.get("id")),
			message="\n".join(extra),
		)

	return rrule


def call_calendar_hook(hook, **kwargs):
	reference_document = kwargs.get("account", {}).get("reference_document")
	controller = get_calendar_controller(reference_document)
	if not controller:
		return
	method = getattr(controller, hook, None)
	if callable(method):
		method(**kwargs)


def format_date_according_to_google_calendar(all_day, starts_on, ends_on=None):
	if not ends_on:
		ends_on = starts_on + timedelta(minutes=10)

	date_format = {
		"start": {
			"dateTime": starts_on.isoformat(),
			"timeZone": get_system_timezone(),
		},
		"end": {
			"dateTime": ends_on.isoformat(),
			"timeZone": get_system_timezone(),
		},
	}

	if all_day:
		# If all_day event, Google Calendar takes date as a parameter and not dateTime
		date_format["start"].pop("dateTime")
		date_format["end"].pop("dateTime")

		date_format["start"].update({"date": starts_on.date().isoformat()})
		date_format["end"].update({"date": ends_on.date().isoformat()})

	return date_format


def get_timezone_naive_datetime(gcalendar_date_object):
	import pytz

	return [recurrence]


def get_week_number(dt: date):
	"""Return the week number of the month for the specified date.

	https://stackoverflow.com/questions/3806473/python-week-number-of-the-month/16804556
	"""
	first_day = dt.replace(day=1)

	dom = dt.day
	adjusted_dom = dom + first_day.weekday()

	return ceil(adjusted_dom / 7.0)


def get_recurrence_parameters(recurrence: str) -> RecurrenceParameters:
	recurrence = recurrence.split(";")
	frequency, until, byday = None, None, []

	for token in recurrence:
		if "RRULE:FREQ" in token:
			frequency = token

		elif "UNTIL" in token:
			_until = token.replace("UNTIL=", "").rstrip("Z")
			fmt = "%Y%m%dT%H%M%S" if "T" in _until else "%Y%m%d"
			until = datetime.strptime(_until, fmt)

		elif "BYDAY" in token:
			byday = token.split("=", 1)[1].split(",")

	return frequency, until, byday


def get_conference_data(doc):
	return {
		"createRequest": {"requestId": doc.name, "conferenceSolutionKey": {"type": "hangoutsMeet"}},
		"notes": doc.description,
	}


def get_attendees(doc):
	"""Return a list of dicts with attendee emails, if available in event_participants table."""
	attendees, email_not_found = [], []
	owner = get_email_address(frappe.db.get_value("Google Calendar", doc.google_calendar, "user"))

	for participant in doc.event_participants:
		p_email = participant.get("email")
		if p_email and p_email != owner:
			attendees.append({"email": p_email})
		else:
			email_not_found.append({"dt": participant.reference_doctype, "dn": participant.reference_docname})

	if email_not_found:
		frappe.msgprint(
			_("Contact / email not found. Did not add attendee for -<br>{0}").format(
				"<br>".join(f"{d.get('dt')} {d.get('dn')}" for d in email_not_found)
			),
			alert=True,
			indicator="yellow",
		)

	if aware_dt := get_datetime(gcalendar_date_object.get("dateTime")):
		naive_dt = aware_dt.astimezone(pytz.utc).replace(tzinfo=None)
		local_dt = convert_utc_to_system_timezone(naive_dt)
		return local_dt.strftime("%Y-%m-%d %H:%M:%S")


"""API Response
	{
		'kind': 'calendar#events',
		'etag': '"etag"',
		'summary': 'Test Calendar',
		'updated': '2019-07-25T06:09:34.681Z',
		'timeZone': 'Asia/Kolkata',
		'accessRole': 'owner',
		'defaultReminders': [],
		'nextSyncToken': 'token',
		'items': [
			{
				'kind': 'calendar#event',
				'etag': '"etag"',
				'id': 'id',
				'status': 'confirmed' or 'cancelled',
				'htmlLink': 'link',
				'created': '2019-07-25T06:08:21.000Z',
				'updated': '2019-07-25T06:09:34.681Z',
				'summary': 'asdf',
				'creator': {
					'email': 'email'
				},
				'organizer': {
					'email': 'email',
					'displayName': 'Test Calendar',
					'self': True
				},
				'start': {
					'dateTime': '2019-07-27T12:00:00+05:30', (if all day event the its 'date' instead of 'dateTime')
					'timeZone': 'Asia/Kolkata'
				},
				'end': {
					'dateTime': '2019-07-27T13:00:00+05:30', (if all day event the its 'date' instead of 'dateTime')
					'timeZone': 'Asia/Kolkata'
				},
				'recurrence': *recurrence,
				'iCalUID': 'uid',
				'sequence': 1,
				'reminders': {
					'useDefault': True
				}
			}
		]
	}
	*recurrence
		- Daily Event: ['RRULE:FREQ=DAILY']
		- Weekly Event: ['RRULE:FREQ=WEEKLY;BYDAY=MO,TU,TH']
		- Monthly Event: ['RRULE:FREQ=MONTHLY;BYDAY=4TH']
			- BYDAY: -2, -1, 1, 2, 3, 4 with weekdays (-2 edge case for April 2017 had 6 weeks in a month)
		- Yearly Event: ['RRULE:FREQ=YEARLY;']
		- Custom Event: ['RRULE:FREQ=WEEKLY;WKST=SU;UNTIL=20191028;BYDAY=MO,WE']"""
