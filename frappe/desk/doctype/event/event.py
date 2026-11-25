# Copyright (c) 2021, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE
import datetime
import json
from datetime import date
from typing import TYPE_CHECKING, Any

from pypika.terms import ExistsCriterion

import frappe
import frappe.share
from frappe import _
from frappe.desk.calendar import process_recurring_events
from frappe.desk.doctype.notification_settings.notification_settings import (
	is_email_enabled_for_feature,
)
from frappe.desk.recurrence import (
	INSTANCE_ID_FORMAT,
	add_excluded_occurrence,
	find_occurrence_id,
	parse_excluded_occurrences,
	to_instance_id,
)
from frappe.integrations.doctype.google_calendar.google_calendar_sync import (
	GoogleCalendarSyncController,
)
from frappe.model import default_fields, optional_fields
from frappe.model.utils.user_settings import get_user_settings, sync_user_settings, update_user_settings
from frappe.query_builder import Criterion, Order
from frappe.query_builder.functions import Coalesce, Date, Lower  # @dokos
from frappe.rate_limiter import rate_limit  # @dokos
from frappe.utils import (
	cint,
	format_datetime,
	get_datetime,
	get_email_address,
	get_fullname,
	get_system_timezone,
	getdate,
	now_datetime,
	nowdate,
)
from frappe.utils.caching import http_cache
from frappe.utils.user import get_enabled_system_users
from frappe.website.utils import get_sidebar_items
from frappe.website.website_generator import WebsiteGenerator
from frappe.www.printview import get_html_and_style

if TYPE_CHECKING:
	from frappe.core.doctype.communication.communication import Communication
	from frappe.desk.doctype.event_participants.event_participants import EventParticipants


weekdays = [
	"monday",
	"tuesday",
	"wednesday",
	"thursday",
	"friday",
	"saturday",
	"sunday",
]
communication_mapping = {
	"": "Event",
	"Event": "Event",
	"Meeting": "Meeting",
	"Call": "Phone",
	"Sent/Received Email": "Email",
	"Other": "Other",
}

FIELD_MAP = {
	"id": "name",
	"start": "starts_on",
	"end": "ends_on",
	"allDay": "all_day",
	"title": "subject",
}

# @dokos: statuses for which an event must no longer produce a reminder. `Open`, `Confirmed`
# and `Not Confirmed` are the states a reminder is legitimately wanted for.
INACTIVE_EVENT_STATUSES = ["Cancelled", "Closed", "Completed"]


class Event(WebsiteGenerator):
	_DOCTYPE_NAME = "Event"

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.core.doctype.dynamic_link.dynamic_link import DynamicLink
		from frappe.desk.doctype.event_notifications.event_notifications import EventNotifications
		from frappe.desk.doctype.event_participants.event_participants import EventParticipants
		from frappe.types import DF

		all_day: DF.Check
		attending: DF.Literal["", "Yes", "No", "Maybe"]
		color: DF.Color | None
		description: DF.TextEditor | None
		display_public_files: DF.Check
		ends_on: DF.Datetime | None
		event_category: DF.Literal["Event", "Meeting", "Call", "Sent/Received Email", "Other"]
		event_participants: DF.TableMultiSelect[EventParticipants]
		event_type: DF.Literal["Private", "Public"]
		excluded_occurrences: DF.SmallText | None
		google_calendar: DF.Link | None
		google_calendar_event_id: DF.SmallText | None
		google_calendar_id: DF.Data | None
		image: DF.AttachImage | None
		links: DF.Table[DynamicLink]
		location: DF.Data | None
		notifications: DF.Table[EventNotifications]
		portal_print_format: DF.Link | None
		published: DF.Check
		reference_docname: DF.DynamicLink | None
		reference_doctype: DF.Link | None
		repeat_this_event: DF.Check
		repeat_till: DF.Date | None
		role: DF.Link | None
		route: DF.Data | None
		rrule: DF.SmallText | None
		rrule_group: DF.Link | None
		send_reminder: DF.Check
		sender: DF.Data | None
		starts_on: DF.Datetime
		status: DF.Literal["Confirmed", "Not Confirmed", "Open", "Closed", "Completed", "Cancelled"]
		subject: DF.SmallText
		sync_with_google_calendar: DF.Check
		visible_for: DF.Literal["All", "Role"]
	# end: auto-generated types

	def validate(self):
		if not self.starts_on:
			self.starts_on = now_datetime()

		# if start == end this scenario doesn't make sense i.e. it starts and ends at the same second!
		self.ends_on = None if self.starts_on == self.ends_on else self.ends_on

		if self.starts_on and self.ends_on:
			self.validate_from_to_dates("starts_on", "ends_on")

		if (
			self.rrule
			and "DAILY" in self.rrule
			and self.ends_on
			and getdate(self.starts_on) != getdate(self.ends_on)
		):
			frappe.throw(_("Daily Events should finish on the Same Day."))

		if self.sync_with_google_calendar and not self.google_calendar:
			frappe.throw(_("Select Google Calendar to which event should be synced."))

		if self.is_website_published():
			from frappe.core.doctype.file.utils import extract_images_from_doc

			# Extract images first before the standard image extraction to ensure they are public.
			extract_images_from_doc(self, "description", is_private=False)

		self.set_route()

	def autoname(self):
		return

	def get_feed(self):
		return self.subject

	def set_route(self):
		if not self.route:
			self.route = f"events/{self.name}-{self.scrub(self.subject)[:30]}"
		self.route = self.route.lstrip("/")
		if len(self.route) >= 140:
			self.route = self.route[:130] + "-" + frappe.generate_hash(length=8)

	def before_save(self):
		if self.google_calendar and not self.google_calendar_id:
			self.google_calendar_id = frappe.db.get_value(
				"Google Calendar", self.google_calendar, "google_calendar_id"
			)

		if isinstance(self.rrule, list) and self.rrule > 1:
			self.rrule = self.rrule[0]

		self.make_participants_unique()

	def on_update(self):
		self.sync_communication()

	def after_insert(self):
		if self.google_calendar:
			calendar = frappe.db.get_value(
				"Google Calendar", self.google_calendar, ["reference_document", "user"], as_dict=True
			)
			if calendar.reference_document == "Event" and calendar.user != self.owner:
				self.db_set("owner", calendar.user)

	def on_trash(self):
		communications = frappe.get_all(
			"Communication", dict(reference_doctype=self.doctype, reference_name=self.name)
		)
		for communication in communications:
			frappe.delete_doc("Communication", communication, force=True)

		self.remove_event_from_user_settings()

	def sync_communication(self):
		if not self.event_participants:
			return

		for participant in self.event_participants:
			if communications := frappe.get_docs(
				"Communication",
				filters=[
					["Communication", "reference_doctype", "=", self.doctype],
					["Communication", "reference_name", "=", self.name],
					["Communication Link", "link_doctype", "=", "Contact"],
					["Communication Link", "link_name", "=", participant.contact],
				],
				distinct=True,
			):
				for communication in communications:
					self.update_communication(self.event_participants, communication)
			else:
				meta = frappe.get_meta("Contact")
				if hasattr(meta, "allow_events_in_timeline") and meta.allow_events_in_timeline == 1:
					self.create_communication(self.event_participants)  # @dokos

	def create_communication(self, participants: "EventParticipants"):
		communication = frappe.new_doc("Communication")
		self.update_communication(participants, communication)  # @dokos
		self.communication = communication.name

	def update_communication(self, participants: "EventParticipants", communication: "Communication"):
		communication.communication_medium = "Event"
		communication.subject = self.subject
		communication.content = self.description if self.description else self.subject
		communication.communication_date = self.starts_on
		communication.sender = (
			self.owner if self.owner in frappe.STANDARD_USERS else get_email_address(self.owner)
		)
		communication.sender_full_name = get_fullname(self.owner)
		communication.reference_doctype = self.doctype
		communication.reference_name = self.name
		communication.communication_medium = (
			communication_mapping.get(self.event_category) if self.event_category else ""
		)
		communication.not_added_to_reference_timeline = 1
		communication.status = "Linked"

		current_links = set()
		for link in communication.timeline_links:
			current_links.add((link.link_doctype, link.link_name))

		future_links = set()
		for participant in participants:
			future_links.add(("Contact", participant.contact))
			contact = frappe.get_doc("Contact", participant.contact)
			for link in contact.links or []:
				if link.link_doctype and link.link_name:
					meta = frappe.get_meta(link.link_doctype)
					if hasattr(meta, "allow_events_in_timeline") and meta.allow_events_in_timeline == 1:
						future_links.add((link.link_doctype, link.link_name))

		added_links = future_links.difference(current_links)  # only in future
		removed_links = current_links.difference(future_links)  # only in current

		for link_doctype, link_name in added_links:
			communication.add_link(link_doctype, link_name)

		for link_doctype, link_name in removed_links:
			communication.remove_link(link_doctype, link_name)

		from frappe.utils import validate_email_address

		if validate_email_address(communication.sender):
			communication.save(ignore_permissions=True)

	def add_participant(self, contact):
		"""Add a single participant to event participants
		Args:
		        contact (string): Contact name
		"""
		return self.append(
			"event_participants",
			{
				"contact": contact,
			},
		)

	def add_participants(self, participants):
		"""Add participant entry
		Args:
		        participants ([Array]): Array of contact names
		"""
		for participant in participants:
			self.add_participant(participant)

	def remove_participant(self, participant):
		participant_list = []
		for event_participant in self.event_participants:
			if event_participant != participant:
				participant_list.append(event_participant)

		self.event_participants = participant_list

	def make_participants_unique(self):
		seen_contacts = set()
		kept_participants = []

		for event_participant in self.event_participants or []:
			contact = event_participant.contact
			if contact not in seen_contacts:
				kept_participants.append(event_participant)
			seen_contacts.add(contact)

		self.event_participants = kept_participants

	def add_reference(self, reference_doctype, reference_name):
		self.append(
			"links",
			{"link_doctype": reference_doctype, "link_name": reference_name},
		)

	def get_context(self, context):
		is_guest = frappe.session.user == "Guest"

		context.no_cache = 1
		context.sidebar_items = get_sidebar_items(context.website_sidebar)
		context.show_sidebar = not is_guest
		context.show_close_button = not is_guest

		content = f'<p class="card-text">{self.description or ""}</p>'
		event_style = ""
		if self.portal_print_format:
			print_format_content = self.print_format_content()
			content = print_format_content.get("html")
			event_style = print_format_content.get("style")

		context.content = content
		context.event_style = event_style

		context.attachments = (
			frappe.get_all(
				"File",
				fields=["name", "file_name", "file_url"],
				filters={
					"attached_to_name": self.name,
					"attached_to_doctype": "Event",
					"is_private": 0,
				},
			)
			if self.display_public_files
			else []
		)

		context.parents = [{"route": "events", "title": _("Upcoming Events")}]

	def has_website_permission(self, ptype, user, verbose=False):
		if not cint(self.published):
			self.show_permission_error()

		if self.visible_for != "All":
			if user == "Guest":
				self.show_permission_error()
			elif self.visible_for == "Role" and self.role not in frappe.get_roles(user):
				self.show_permission_error()

		return True

	def print_format_content(self):
		frappe.flags.ignore_print_permissions = True
		return get_html_and_style(doc=self.doctype, name=self.name, print_format=self.portal_print_format)

	def show_permission_error(self):
		frappe.throw(_("This event is not publicly available"), frappe.PermissionError)

	def remove_event_from_user_settings(self):
		user_settings = get_user_settings("Event", for_update=True)
		if user_settings:
			user_settings = json.loads(user_settings)

			if "notifications" in user_settings:
				notifications = user_settings.get("notifications")
				completedEvents = notifications.get("completedEvents", [])
				if self.name in completedEvents:
					completedEvents.remove(self.name)
					notifications["completedEvents"] = completedEvents
				updated_notifications = notifications
				user_settings["notifications"] = updated_notifications

			update_user_settings("Event", json.dumps(user_settings), for_update=True)
			sync_user_settings()


def get_list_context(context=None):
	context.update(
		{
			"title": _("All Events"),
			"no_cache": 1,
			"no_breadcrumbs": True,
			"show_sidebar": frappe.session.user != "Guest",
			"get_list": get_events_list,
			"row_template": "desk/doctype/event/templates/event_row.html",
			"header_action": frappe.render_template(
				"desk/doctype/event/templates/event_list_action.html", {}
			),
			"base_scripts": ["events-portal.bundle.js", "controls.bundle.js"],
		}
	)


def get_events_list(doctype, txt, filters, limit_start, limit_page_length=20, order_by="starts_on"):
	events = get_prepared_events(
		"1900-01-01",
		"9999-01-01",
		limit_start,
		limit_page_length,
		merge_recurrences=True,
	)
	# First, split the events into past and future
	past_events = []
	future_events = []
	for event in events:
		if event.get("event_status") == "past":
			past_events.append(event)
		else:
			future_events.append(event)

	# Then, sort the past events in descending order
	past_events = sorted(past_events, key=lambda x: x["starts_on"], reverse=True)

	# And the future events in ascending order
	future_events = sorted(future_events, key=lambda x: x["starts_on"])

	# Finally, return the past events first, then the future events
	if not past_events:
		return future_events

	title_past = frappe._dict(list_split=True, title=_("Past Events"))
	return [*future_events, title_past, *past_events]


@frappe.whitelist()
def update_attending_status(event_name: str, attendee: str, status: str):
	event_doc = frappe.get_doc("Event", event_name)
	caller = frappe.session.user
	caller_email = get_email_address(caller)
	is_caller = attendee in (caller, caller_email)

	if not is_caller:
		if event_doc.owner != caller and not frappe.has_permission("Event", "write", event_name):
			frappe.throw(
				_("You are not allowed to update attendance for another user."), frappe.PermissionError
			)

	if is_caller and event_doc.owner == caller:
		frappe.db.set_value("Event", event_name, "attending", status)
		return

	user = caller if is_caller else attendee
	user_email = get_email_address(user) or user
	for participant in event_doc.event_participants:
		if _is_participant(participant, user, user_email):
			frappe.db.set_value("Event Participants", participant.name, "attending", status)
			return

	frappe.throw(_("Attendee not found in this event."))


# @dokos: Event Participants link a mandatory Contact, not a User (upstream's
# reference_doctype/reference_docname don't exist here). The Contact's `user` stands in for
# upstream's User reference; querying the upstream columns fails with an unknown column.
def _is_participant(participant, user: str, user_email: str) -> bool:
	"""Whether the Event Participants row has the user's email or links the user's Contact.

	`user` can also be an email that isn't a user's.
	"""
	if participant.email and participant.email.lower() == user_email.lower():
		return True

	return bool(
		participant.contact and frappe.db.get_value("Contact", participant.contact, "user") == user
	)  # @dokos


def _participant_criterion(event_participants, user: str) -> Criterion:  # @dokos
	"""Query builder version of `_is_participant` for an Event Participants table."""
	contact = frappe.qb.DocType("Contact")
	criterion = event_participants.contact.isin(
		frappe.qb.from_(contact).select(contact.name).where(contact.user == user)
	)
	if user_email := get_email_address(user):
		criterion |= Lower(event_participants.email) == user_email.lower()

	return criterion


def _participant_condition(user: str) -> str:  # @dokos
	"""SQL version of `_is_participant` for the `ep` alias of Event Participants."""
	condition = f"ep.contact in (select c.name from `tabContact` c where c.user={frappe.db.escape(user)})"
	if user_email := get_email_address(user):
		condition += f" or lower(ep.email)={frappe.db.escape(user_email.lower())}"

	return f"({condition})"


def get_permission_query_conditions(user):
	if not user:
		user = frappe.session.user
	query = f"""(`tabEvent`.`event_type`='Public' or `tabEvent`.`owner`={frappe.db.escape(user)})"""
	if shared_events := frappe.share.get_shared("Event", user=user):
		query += f" or `tabEvent`.`name` in ({', '.join([frappe.db.escape(e) for e in shared_events])})"

	query += f" or exists (select 'x' from `tabEvent Participants` ep where ep.parent=`tabEvent`.name and {_participant_condition(user)})"

	return query


def has_permission(doc, ptype=None, user=None):
	if doc.event_type == "Public" or doc.owner == user:
		return True

	user_email = get_email_address(user) or user
	for participant in doc.event_participants:
		if _is_participant(participant, user, user_email):
			if ptype in ["write", "create", "delete"]:
				return False
			return True

	return False


def send_event_digest():
	today = getdate()

	# select only those users that have event reminder email notifications enabled
	users = [
		user
		for user in get_enabled_system_users()
		if is_email_enabled_for_feature(user.name, "enable_email_event_reminders")
	]

	for user in users:
		events = get_events(
			today,
			today,
			user.name,
			for_reminder=True,
			# @dokos: never remind about events that are no longer active. `get_events` itself
			# must keep returning them for the calendar and website views, so the filter lives
			# here rather than in the query.
			filters={"status": ["not in", INACTIVE_EVENT_STATUSES]},
		)
		if events:
			frappe.set_user_lang(user.name, user.language)

			for e in events:
				e.starts_on = format_datetime(e.starts_on, "hh:mm a")
				if e.all_day:
					e.starts_on = _("All Day")

			frappe.sendmail(
				recipients=user.email,
				subject=frappe._("Upcoming Events for Today"),
				template="upcoming_events",
				args={
					"events": events,
				},
				header=[frappe._("Events in Today's Calendar"), "blue"],
			)


@frappe.whitelist()
@http_cache(max_age=5 * 60, stale_while_revalidate=60 * 60)
def get_events(  # @dokos
	start: str | date,
	end: str | date,
	user: str | None = None,
	for_reminder: bool = False,
	filters: str | list | dict[str, Any] | None = None,
	field_map: str | dict | None = None,
	limit_start: int | None = 0,
	limit_page_length: int | None = None,
	ignore_permissions: bool = False,
) -> list[frappe._dict]:
	return _get_events(
		start,
		end,
		user=user,
		for_reminder=for_reminder,
		filters=filters,
		field_map=field_map,
		limit_start=limit_start,
		limit_page_length=limit_page_length,
		ignore_permissions=ignore_permissions,
	)


EVENT_FIELDS = (
	"name",
	"subject",
	"image",
	"status",
	"description",
	"color",
	"starts_on",
	"ends_on",
	"owner",
	"all_day",
	"event_type",
	"repeat_this_event",
	"rrule",
	"excluded_occurrences",
	"repeat_till",
)

FILTER_OPERATORS = ("=", ">", "<", ">=", "<=", "!=", "like", "not like", "in", "not in", "between", "is")


def _normalize_event_filters(filters: list | dict | None) -> list | None:
	"""Accept the dict shorthands get_filters_cond supported (`"!value"`, `[op, value]`)."""
	if not filters or not isinstance(filters, dict):
		return filters or None

	normalized = []
	for fieldname, value in filters.items():
		if isinstance(value, str) and value.startswith("!"):
			normalized.append(["Event", fieldname, "!=", value[1:]])
		elif isinstance(value, list | tuple) and value and str(value[0]).lower() in FILTER_OPERATORS:
			normalized.append(["Event", fieldname, value[0], value[1]])
		else:
			normalized.append(["Event", fieldname, "=", value])
	return normalized


def _get_events(
	start: str | date,
	end: str | date,
	user: str | None = None,
	for_reminder: bool = False,
	filters: str | list | dict[str, Any] | None = None,
	field_map: str | dict | None = None,
	limit_start: int | None = 0,
	limit_page_length: int | None = None,
	ignore_permissions: bool = False,
	additional_criterion: Criterion | None = None,
) -> list[frappe._dict]:
	"""`additional_criterion` is for server-side callers only: it is deliberately not a
	parameter of the whitelisted `get_events`, which used to accept a raw SQL string."""
	start, end = getdate(start), getdate(end)

	caller = frappe.session.user
	target_user = user or caller

	if user and user != caller:
		frappe.only_for("System Manager")
	type EventLikeDict = Event | frappe._dict
	resolved_events: list[EventLikeDict] = []

	filters = _normalize_event_filters(frappe.parse_json(filters))
	if filters and not ignore_permissions:
		# Built, never run: keeps the select and filter-field permission checks that
		# get_filters_cond used to apply. Rows are scoped by the visibility clause below.
		frappe.qb.get_query("Event", filters=filters, ignore_permissions=False, db_query_compat=True)

	# @dokos: field_map lets callers (calendar/planning view, website events feed) pull
	# extra Event columns into the SELECT (route, resourceId, custom fields, ...). The upstream
	# JSON-body refactor (#40237) once dropped this and broke every get_events() call; don't
	# drop it on a future re-port (guarded by TestDokosGetEventsFieldMap). Only real Event
	# columns are accepted: the values used to be interpolated into raw SQL.
	fields = list(EVENT_FIELDS)
	if field_map:
		meta = frappe.get_meta("Event")
		for fieldname in frappe.parse_json(field_map).values():
			if (
				isinstance(fieldname, str)
				and fieldname not in fields
				and (meta.has_field(fieldname) or fieldname in default_fields or fieldname in optional_fields)
			):
				fields.append(fieldname)

	event_table = frappe.qb.DocType("Event")
	docshare = frappe.qb.DocType("DocShare")
	event_participants = frappe.qb.DocType("Event Participants")
	starts_on, ends_on = Date(event_table.starts_on), Date(event_table.ends_on)

	in_window = (
		starts_on.between(start, end)
		| ends_on.between(start, end)
		| ((starts_on <= start) & (ends_on >= end))
		| (
			(starts_on <= start)
			& (event_table.repeat_this_event == 1)
			& (Coalesce(event_table.repeat_till, "3000-01-01") > start)
		)
	)
	is_visible = (
		(event_table.event_type == "Public")
		| (event_table.owner == target_user)
		| ExistsCriterion(
			frappe.qb.from_(docshare)
			.select(docshare.name)
			.where(
				(docshare.share_doctype == "Event")
				& (docshare.share_name == event_table.name)
				& (docshare.user == target_user)
			)
		)
		| ExistsCriterion(
			frappe.qb.from_(event_participants)
			.select(event_participants.name)
			.where(
				(event_participants.parenttype == "Event")
				& (event_participants.parent == event_table.name)
				& _participant_criterion(event_participants, target_user)  # @dokos
			)
		)
	)

	query = (
		frappe.qb.get_query(
			"Event", fields=fields, filters=filters, ignore_permissions=True, db_query_compat=True
		)
		.where(in_window)
		.where(is_visible)
		.orderby(event_table.starts_on, order=Order.desc if limit_page_length else Order.asc)
	)
	if for_reminder:
		query = query.where(event_table.send_reminder == 1)
	if additional_criterion is not None:
		query = query.where(additional_criterion)
	if limit_page_length:
		query = query.limit(limit_page_length).offset(limit_start or 0)

	# a filter on Event Participants joins the child table, which repeats matching events
	event_candidates: list[EventLikeDict] = list(
		{row.name: row for row in reversed(query.run(as_dict=True))}.values()
	)[::-1]

	for event_candidate in event_candidates:
		if event_candidate.get("repeat_this_event"):
			event_start = get_datetime(start).replace(hour=0, minute=0, second=0)
			event_end = get_datetime(end).replace(hour=0, minute=0, second=0)
			if getdate(end).year < 9999:
				event_end += datetime.timedelta(days=1)

			event_candidate["doctype"] = "Event"
			recurring_events = list(
				process_recurring_events(
					event_candidate,
					event_start,
					event_end,
					"starts_on",
					"ends_on",
					"rrule",
					"excluded_occurrences",
				)
			)

			if recurring_events:
				resolved_events.extend(recurring_events)
			elif (
				event_candidate.starts_on <= event_end
				and (not event_candidate.ends_on or event_candidate.ends_on >= event_start)
				# @dokos: the expansion yielding nothing may mean "every occurrence in the
				# window was cancelled upstream". Falling back to the raw master would put
				# the cancelled occurrence straight back into the digest.
				and get_datetime(event_candidate.starts_on).strftime(INSTANCE_ID_FORMAT)
				not in parse_excluded_occurrences(event_candidate.get("excluded_occurrences"))
			):
				resolved_events.append(event_candidate)

		else:
			resolved_events.append(event_candidate)

	return sorted(resolved_events, key=lambda d: d["starts_on"])


def set_status_of_events(batch_size: int = 5000):
	"""Close Open events that are definitively over.

	A repeating event is only over once its ``repeat_till`` has passed: its ``ends_on`` is
	the end of the *first* occurrence and says nothing about the series. Events pulled from
	Google Calendar carry an ``rrule`` but no ``repeat_till`` at all, so keying on
	``ends_on`` would close every one of them on the first run. @dokos
	"""
	today = getdate(nowdate())
	events = frappe.get_list(
		"Event",
		filters={"status": "Open"},
		fields=["name", "ends_on", "repeat_till", "repeat_this_event", "rrule"],
		order_by="modified asc",
		limit=batch_size,
	)
	for event in events:
		if event.repeat_this_event or event.rrule:
			is_over = bool(event.repeat_till) and getdate(event.repeat_till) < today
		else:
			is_over = bool(event.ends_on) and getdate(event.ends_on) < today

		if is_over:
			frappe.db.set_value("Event", event.name, "status", "Closed", update_modified=False)


def update_participants_in_event(calendar_event: "Event", google_event: dict):
	"""Link the Google attendees that match a Contact to the event.

	@dokos: Event Participants links a Contact through `contact` (upstream uses a dynamic
	reference). The pull calls this after the event is saved, so new rows are inserted
	directly. A crash here made the event fail, which kept the sync token from advancing.
	"""
	attendee_emails = [
		attendee["email"]
		for attendee in google_event.get("attendees", [])
		if attendee.get("email") and not attendee.get("self")
	]
	if not attendee_emails:
		return

	contacts = frappe.get_all("Contact", filters={"email_id": ("in", attendee_emails)}, pluck="name")
	existing_contacts = {participant.contact for participant in calendar_event.event_participants}

	for contact in contacts:
		if contact not in existing_contacts:
			calendar_event.add_participant(contact).db_insert()
			existing_contacts.add(contact)


class EventGCalSync(GoogleCalendarSyncController):
	doctype = "Event"
	reconcile_enabled = True

	def get_frappe_doc(self, event):
		name = frappe.db.exists("Event", {"google_calendar_event_id": event.get("id")})
		return frappe.get_doc("Event", name) if name else None

	def build_frappe_doc_fields(self, account, event, recurrence):
		starts_on, ends_on = self.parse_gcal_datetimes(event)
		if not starts_on or not ends_on:
			frappe.log_error(
				title=_("Google Calendar - Skipping event {0}: missing start or end datetime").format(
					event.get("id")
				)
			)
			return None
		start = event.get("start") or {}
		return {
			"subject": event.get("summary") or _("No Subject"),
			"description": event.get("description"),
			"sync_with_google_calendar": 1,
			"google_calendar": account.name,
			"google_calendar_id": account.google_calendar_id,
			"google_calendar_event_id": event.get("id"),
			"rrule": recurrence,
			"starts_on": starts_on,
			"ends_on": ends_on,
			"all_day": 1 if start.get("date") else 0,
			"repeat_this_event": 1 if recurrence else 0,
			"event_type": "Public" if account.sync_as_public else "Private",
		}

	def build_gcal_event_body(self, doc):
		# Google expects one array element per RFC 5545 line; splitting is defensive, as
		# `rrule` is meant to stay single-line (exclusions live in `excluded_occurrences`).
		recurrence = [line.strip() for line in (doc.rrule or "").splitlines() if line.strip()]
		return {
			"summary": doc.subject,
			"description": doc.description,
			"recurrence": recurrence or None,
		}

	def cancel_or_delete(self, doc):
		if doc.get("status") == "Cancelled" and not cint(doc.get("send_reminder")):
			# Already applied — a delta may be replayed when a previous sync run held its
			# token back, and the info comment must not pile up. @dokos
			return

		frappe.db.set_value("Event", doc.name, {"send_reminder": 0, "status": "Cancelled"})
		self._log_info(doc.name, _("Event deleted from Google Calendar."))

	def cancel_occurrence(self, account, event):
		"""Exclude a single occurrence cancelled in Google Calendar. @dokos"""
		master = self.get_frappe_doc({"id": event.get("recurringEventId")})
		if not master:
			return

		occurrence_start = self.parse_gcal_original_start(event)
		if not occurrence_start:
			frappe.log_error(
				title=_("Google Calendar - Cancelled occurrence {0} has no usable start").format(
					event.get("id")
				)
			)
			return

		if master.rrule:
			# Unbounded series: a single row expanded on the fly, so the occurrence can only
			# be suppressed by excluding it from the expansion.
			instance_id = find_occurrence_id(
				{
					"starts_on": master.starts_on,
					"ends_on": master.ends_on,
					"rrule": master.rrule,
				},
				occurrence_start,
				"starts_on",
				"ends_on",
				"rrule",
			) or to_instance_id(occurrence_start)

			excluded = add_excluded_occurrence(master.excluded_occurrences, instance_id)
			if excluded != (master.excluded_occurrences or ""):
				master.db_set("excluded_occurrences", excluded, update_modified=False)
				self._log_info(
					master.name,
					_("Occurrence of {0} deleted from Google Calendar.").format(
						format_datetime(occurrence_start)
					),
				)
			return

		# Bounded series: the occurrence is materialized as its own row (see
		# frappe.desk.recurrence.materialize_recurrence_in_document), so cancel that row.
		if sibling := self._find_materialized_occurrence(master, occurrence_start):
			sibling.flags.pulled_from_google_calendar = True
			self.cancel_or_delete(sibling)
			return

		frappe.log_error(
			title=_("Google Calendar - Could not locate occurrence {0} of {1}").format(
				occurrence_start, master.name
			)
		)

	@staticmethod
	def _find_materialized_occurrence(master, occurrence_start):
		if get_datetime(master.starts_on) == get_datetime(occurrence_start):
			return master

		if not master.rrule_group:
			return None

		name = frappe.db.exists("Event", {"rrule_group": master.rrule_group, "starts_on": occurrence_start})
		return frappe.get_doc("Event", name) if name else None

	@staticmethod
	def _log_info(event_name, content):
		frappe.get_doc(
			{
				"doctype": "Comment",
				"comment_type": "Info",
				"reference_doctype": "Event",
				"reference_name": event_name,
				"content": content,
			}
		).insert(ignore_permissions=True)

	def _after_pull_insert(self, doc, google_event):
		update_participants_in_event(calendar_event=doc, google_event=google_event)
		account_user = frappe.db.get_value("Google Calendar", doc.google_calendar, "user")
		if account_user:
			doc.db_set("owner", account_user, update_modified=False)

	def _after_pull_update(self, doc, google_event):
		update_participants_in_event(calendar_event=doc, google_event=google_event)

	def get_reconcile_extra_filters(self):
		# Only events that can still produce a reminder are worth an API call. @dokos
		return {
			"send_reminder": 1,
			"status": ("not in", INACTIVE_EVENT_STATUSES),
		}

	def _get_extra_push_params(self):
		return {"sendUpdates": "all"}

	def _apply_gcal_status(self, gcal_event, doc):
		if doc.event_type == "Cancelled" or doc.status == "Closed":
			gcal_event["status"] = "cancelled"
		# Otherwise preserve the existing GCal status


_gcal_sync = EventGCalSync()


def insert_event_in_google_calendar(doc, method=None):
	_gcal_sync.push_insert(doc)


def update_event_in_google_calendar(doc, method=None):
	_gcal_sync.push_update(doc)


def delete_event_in_google_calendar(doc, method=None):
	_gcal_sync.push_delete(doc)


@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])  # nosemgrep: guest-whitelisted-method  # @dokos
@rate_limit(limit=60, seconds=60)  # @dokos
def get_prepared_events(
	start: str | datetime.date,
	end: str | datetime.date,
	limit_start: int | None = None,
	limit_page_length: int | None = None,
	merge_recurrences: bool = False,
) -> list[frappe._dict]:
	event_table = frappe.qb.DocType("Event")
	roles = frappe.get_roles(frappe.session.user)
	events = _get_events(
		start,
		end,
		filters={"published": 1},
		additional_criterion=(event_table.visible_for == "All")
		| ((event_table.visible_for == "Role") & event_table.role.isin(roles or [""])),
		field_map={
			"route": "route",
			"published": "published",
			"image": "image",
			"visible_for": "visible_for",
			"role": "role",
		},
		limit_start=limit_start,
		limit_page_length=limit_page_length,
		ignore_permissions=True,
	)

	result = []
	for event in events:
		for field in FIELD_MAP:
			event.update({field: event.get(FIELD_MAP[field])})

		event.event_status = "past" if getdate(event.ends_on) < getdate() else "upcoming"

		if (
			merge_recurrences
			and event.get("repeat_this_event")
			and any(r["name"] == event.get("name") for r in result)
		):
			existing_event = next(r for r in result if r["name"] == event.get("name"))
			if "recurrences" in existing_event:
				existing_event["recurrences"].append(event)
			else:
				existing_event["recurrences"] = [event]
		else:
			result.append(frappe._dict(event))

	return reversed(result)
