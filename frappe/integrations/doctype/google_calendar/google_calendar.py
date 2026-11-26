# Copyright (c) 2021, Frappe Technologies and contributors
# License: MIT. See LICENSE


import json
from datetime import timedelta
from typing import TYPE_CHECKING
from urllib.parse import quote

import requests

import frappe
from frappe import _, _lt
from frappe.integrations.google_oauth import (
	GoogleOAuth,
	consume_google_oauth_state,
	create_google_oauth_state,
)
from frappe.model.document import Document
from frappe.utils import (
	convert_utc_to_system_timezone,
	get_datetime,
	get_request_site_address,
	get_system_timezone,
	now_datetime,
)
from frappe.utils.password import set_encrypted_password

if TYPE_CHECKING:
	from googleapiclient.errors import HttpError

	from frappe.desk.doctype.event.event import Event

SCOPES = "https://www.googleapis.com/auth/calendar"


allow_google_calendar_label = _lt("Allow Google Calendar Access")

#: @dokos: authorization states in which a calendar cannot sync. The scheduler skips them, so a
#: revoked token is logged once instead of on every tick, and resumes once the user reconnects.
PAUSED_AUTHORIZATION_STATUSES = ("Not authorized", "Disconnected", "Calendar not found")
#: the paused states that Google caused, as opposed to a calendar never authorized
DISCONNECTED_STATUSES = ("Disconnected", "Calendar not found")


class GoogleCalendarAuthorizationError(frappe.ValidationError):
	"""Google refused the stored authorization: it must be granted again. @dokos"""


class GoogleCalendar(Document):
	_DOCTYPE_NAME = "Google Calendar"

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		authorization_code: DF.Password | None
		authorization_error: DF.SmallText | None
		authorization_failed_on: DF.Datetime | None
		authorization_status: DF.Literal[
			"", "Not authorized", "Connected", "Disconnected", "Calendar not found"
		]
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

	def before_save(self):
		# @dokos: the refresh token is written by the OAuth callback with db.set_value, so a save
		# only has to keep the status consistent with a missing token.
		if not self.refresh_token:
			self.authorization_status = "Not authorized"
		elif not self.authorization_status:
			self.authorization_status = "Connected"

	def get_access_token(self):
		google_settings = self.validate()

		if not self.refresh_token:
			raise GoogleCalendarAuthorizationError(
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

		if r.get("error") == "invalid_grant":
			# @dokos: the refresh token was revoked or has expired. Returning None here made
			# google-auth retry the refresh itself and fail later with a bare RefreshError.
			raise GoogleCalendarAuthorizationError(
				f"{r.get('error')}: {r.get('error_description') or ''}".strip(": ")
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


def get_redirect_uri() -> str:
	return (
		f"{get_request_site_address(full_address=True)}"
		f"/api/method/{google_callback.__module__}.{google_callback.__qualname__}"
	)


def can_manage_authorization(google_calendar: "GoogleCalendar", user: str | None = None) -> bool:
	"""Whether `user` may reconnect or disable this calendar: the same right as editing it. @dokos"""
	return bool(frappe.has_permission("Google Calendar", "write", doc=google_calendar, user=user))


def check_can_manage_authorization(google_calendar: "GoogleCalendar") -> None:
	if not can_manage_authorization(google_calendar):
		frappe.throw(
			_("You are not allowed to change the authorization of Google Calendar {0}.").format(
				frappe.bold(google_calendar.name)
			),
			frappe.PermissionError,
		)


@frappe.whitelist()
def authorize_access(g_calendar: str, reauthorize: bool = False, redirect_to: str | None = None):
	"""
	If no Authorization code get it from Google and then request for Refresh Token.

	@dokos: the calendar name travels in a single-use OAuth state, so authorizations that run at
	the same time never reach the wrong calendar.
	"""
	google_calendar: GoogleCalendar = frappe.get_doc("Google Calendar", g_calendar)
	check_can_manage_authorization(google_calendar)

	if not google_calendar.authorization_code or reauthorize:
		google_settings = frappe.get_cached_doc("Google Settings")
		state = create_google_oauth_state(
			{
				"google_calendar": google_calendar.name,
				"user": frappe.session.user,
				"redirect_to": redirect_to,
			}
		)
		return get_authentication_url(
			client_id=google_settings.client_id or frappe.conf.google_client_id,
			redirect_uri=get_redirect_uri(),
			state=state,
		)

	exchange_authorization_code(
		google_calendar,
		google_calendar.get_password(fieldname="authorization_code", raise_exception=False),
	)
	redirect_after_authorization(google_calendar.get_url())


@frappe.whitelist()
def reconnect(g_calendar: str, redirect_to: str | None = None):
	"""Return the Google consent URL that grants the authorization again. @dokos"""
	return authorize_access(g_calendar, reauthorize=True, redirect_to=redirect_to)


@frappe.whitelist(methods=["POST"])
def disable_calendar(g_calendar: str):
	"""Stop syncing this calendar: the quick action of the disconnection banner. @dokos"""
	google_calendar: GoogleCalendar = frappe.get_doc("Google Calendar", g_calendar)
	check_can_manage_authorization(google_calendar)

	google_calendar.enable = 0
	google_calendar.save()
	publish_authorization_change(google_calendar, "google_calendar_reconnected")


def get_authentication_url(client_id=None, redirect_uri=None, state=None):
	url = "https://accounts.google.com/o/oauth2/v2/auth?access_type=offline&response_type=code&prompt=consent&client_id={}&include_granted_scopes=true&scope={}&redirect_uri={}".format(
		client_id, SCOPES, redirect_uri
	)
	if state:
		url += f"&state={quote(state)}"

	return {"url": url}


@frappe.whitelist()
def google_callback(code: str | None = None, state: str | None = None):
	"""
	Authorization code is sent to callback as per the API configuration
	"""
	# @dokos: the calendar used to be read from one global cache key, shared by every
	# authorization in progress on the site.
	oauth_state = consume_google_oauth_state(state)
	if not oauth_state or oauth_state.get("user") != frappe.session.user:
		frappe.throw(_("This Google authorization link has expired. Start the authorization again."))

	google_calendar: GoogleCalendar = frappe.get_doc("Google Calendar", oauth_state["google_calendar"])
	check_can_manage_authorization(google_calendar)
	exchange_authorization_code(google_calendar, code)
	redirect_after_authorization(oauth_state.get("redirect_to") or google_calendar.get_url())


def exchange_authorization_code(google_calendar: "GoogleCalendar", code: str | None) -> None:
	"""Trade the authorization code for a refresh token and mark the calendar as connected."""
	google_settings = frappe.get_cached_doc("Google Settings")
	data = {
		"code": code,
		"client_id": google_settings.client_id or frappe.conf.google_client_id,
		"client_secret": google_settings.get_password(fieldname="client_secret", raise_exception=False)
		or frappe.conf.google_client_secret,
		"redirect_uri": get_redirect_uri(),
		"grant_type": "authorization_code",
	}

	try:
		r = requests.post(GoogleOAuth.OAUTH_URL, data=data).json()
	except Exception as e:
		frappe.throw(e)

	if "refresh_token" not in r:
		frappe.throw(
			_("Google did not return an authorization for {0}: {1}").format(
				google_calendar.name, r.get("error_description") or r.get("error") or ""
			)
		)

	set_encrypted_password("Google Calendar", google_calendar.name, code or "", "authorization_code")
	frappe.db.set_value("Google Calendar", google_calendar.name, "refresh_token", r["refresh_token"])
	mark_connected(google_calendar)
	frappe.db.commit()


def redirect_after_authorization(location: str) -> None:
	# Only paths on this site: the target comes from the browser, through the OAuth state.
	if not location.startswith("/") or location.startswith("//"):
		location = "/desk"

	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = location
	frappe.msgprint(_("Google Calendar has been configured."), indicator="green")


def mark_connected(google_calendar: "GoogleCalendar", keep_calendar_id: bool = False) -> None:
	"""Clear the failure state once Google granted the authorization again. @dokos"""
	values = {
		"authorization_status": "Connected",
		"authorization_failed_on": None,
		"authorization_error": None,
	}
	if google_calendar.authorization_status == "Calendar not found" and not keep_calendar_id:
		# check_google_calendar() creates the calendar again on the next sync
		values["google_calendar_id"] = None

	google_calendar.db_set(values, update_modified=False)
	frappe.cache.delete_value(f"google_calendar_access_token:{google_calendar.name}")
	publish_authorization_change(google_calendar, "google_calendar_reconnected")


def mark_disconnected(google_calendar: "GoogleCalendar", status: str, reason: str) -> None:
	"""Pause a calendar that Google refuses and tell its user. Does nothing if it is already paused.

	@dokos: one Error Log per disconnection, instead of one per scheduler tick.
	"""
	if google_calendar.authorization_status == status:
		return

	google_calendar.db_set(
		{
			"authorization_status": status,
			"authorization_failed_on": now_datetime(),
			"authorization_error": (reason or "")[:500],
		},
		update_modified=False,
	)
	frappe.cache.delete_value(f"google_calendar_access_token:{google_calendar.name}")
	frappe.log_error(
		title=_("Google Calendar - {0} is disconnected").format(google_calendar.name),
		message=reason,
		reference_doctype="Google Calendar",
		reference_name=google_calendar.name,
	)
	publish_authorization_change(google_calendar, "google_calendar_disconnected")


def publish_authorization_change(google_calendar: "GoogleCalendar", event: str) -> None:
	if google_calendar.user:
		frappe.publish_realtime(
			event, {"name": google_calendar.name}, user=google_calendar.user, after_commit=True
		)


def is_authorization_error(exc: Exception) -> bool:
	from google.auth.exceptions import RefreshError

	return isinstance(exc, GoogleCalendarAuthorizationError | RefreshError)


def get_disconnected_message(google_calendar: "GoogleCalendar") -> str:
	return _("Google Calendar {0} is disconnected. Reconnect it to sync its events again.").format(
		google_calendar.name
	)


def get_syncable_calendars(g_calendar: str | None = None) -> list[str]:
	"""Enabled pull calendars, without the paused ones unless one is asked for by name. @dokos"""
	filters = {"enable": 1, "pull_from_google_calendar": 1}
	if g_calendar:
		filters["name"] = g_calendar
		return frappe.get_list("Google Calendar", filters=filters, pluck="name")

	calendars = frappe.get_list("Google Calendar", filters=filters, fields=["name", "authorization_status"])
	return [c.name for c in calendars if c.authorization_status not in PAUSED_AUTHORIZATION_STATUSES]


def get_disconnected_calendars_for_boot(bootinfo) -> None:
	"""Boot the current user's paused calendars, for the desk banner. @dokos"""
	if frappe.session.user != "Guest":
		bootinfo.disconnected_google_calendars = get_my_disconnected_calendars()


@frappe.whitelist()
def get_my_disconnected_calendars() -> list[dict]:
	"""The current user's paused calendars, and whether they may reconnect or disable each. @dokos"""
	calendars = frappe.get_all(
		"Google Calendar",
		filters={
			"user": frappe.session.user,
			"enable": 1,
			"authorization_status": ("in", DISCONNECTED_STATUSES),
		},
		fields=["name", "calendar_name", "authorization_status", "authorization_failed_on"],
	)
	for calendar in calendars:
		# Reconnect and Disable are only offered to a user who may edit the calendar
		calendar.can_manage = can_manage_authorization(frappe.get_doc("Google Calendar", calendar.name))

	return calendars


def notify_disconnected_calendars() -> None:
	"""Daily digest of the paused calendars, for the System Managers. @dokos"""
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
	from frappe.utils.user import get_system_managers

	calendars = frappe.get_all(
		"Google Calendar",
		filters={"enable": 1, "authorization_status": ("in", DISCONNECTED_STATUSES)},
		fields=["name", "user", "authorization_failed_on"],
		order_by="authorization_failed_on asc",
	)
	if not calendars:
		return

	lines = "".join(
		f"<li>{frappe.utils.escape_html(c.name)} ({frappe.utils.escape_html(c.user or '-')}), "
		f"{_('since {0}').format(frappe.utils.format_datetime(c.authorization_failed_on))}</li>"
		for c in calendars[:10]
	)
	if len(calendars) > 10:
		lines += f"<li>{_('and {0} more').format(len(calendars) - 10)}</li>"

	enqueue_create_notification(
		get_system_managers(only_name=True),
		{
			"document_type": "Google Calendar",
			"subject": _("{0} Google Calendars are disconnected").format(len(calendars))
			if len(calendars) > 1
			else _("1 Google Calendar is disconnected"),
			"email_content": f"<ul>{lines}</ul>",
			"link": "/desk/google-calendar?authorization_status=Disconnected",
			"from_user": "Administrator",
		},
	)


@frappe.whitelist()
def sync(g_calendar: str | None = None):
	user_messages = []

	for g in get_syncable_calendars(g_calendar):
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
	for g in get_syncable_calendars():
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

	try:
		google_calendar, account = get_google_calendar_object(g_calendar)
	except Exception as e:
		if not is_authorization_error(e):
			raise
		account = frappe.get_doc("Google Calendar", g_calendar)
		mark_disconnected(account, "Disconnected", str(e))
		return get_disconnected_message(account)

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
		except Exception as err:
			if is_authorization_error(err):
				# @dokos: google-auth refreshes an expired access token on its own during the
				# call, so a revoked authorization can also surface here.
				mark_disconnected(account, "Disconnected", str(err))
				return get_disconnected_message(account)
			if not isinstance(err, HttpError):
				raise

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
			elif err.resp.status == 404:
				# @dokos: the calendar was deleted in Google, or the account lost access to it
				mark_disconnected(account, "Calendar not found", msg)
				return get_disconnected_message(account)
			else:
				frappe.throw(msg)

		results.extend(event for event in events.get("items", []))
		if not events.get("nextPageToken"):
			pending_sync_token = events.get("nextSyncToken")
			break

	if account.authorization_status in DISCONNECTED_STATUSES:
		# @dokos: a manual sync of a paused calendar just reached Google again
		mark_connected(account, keep_calendar_id=True)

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


#: Google 403 reasons that mean "come back later" rather than "this integration is broken".
GCAL_TRANSIENT_403_REASONS = {
	"rateLimitExceeded",
	"userRateLimitExceeded",
	"quotaExceeded",
	"dailyLimitExceeded",
	"backendError",
}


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
	results = {}
	for name in get_syncable_calendars(g_calendar):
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

	if not gcalendar_date_object.get("dateTime"):
		return None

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


# @dokos: Event push helpers under the names upstream Frappe defines here. The fork moved them
# to EventGCalSync (frappe.desk.doctype.event.event); apps written for Frappe (e.g. LMS) still
# import them from this module, and a failed import aborts the whole migration.
def insert_event_in_google_calendar(doc, method=None):
	from frappe.desk.doctype.event.event import insert_event_in_google_calendar as push

	push(doc, method)


def update_event_in_google_calendar(doc, method=None):
	from frappe.desk.doctype.event.event import update_event_in_google_calendar as push

	push(doc, method)


def delete_event_from_google_calendar(doc, method=None):
	from frappe.desk.doctype.event.event import delete_event_in_google_calendar as push

	push(doc, method)
