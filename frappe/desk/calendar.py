# Copyright (c) 2021, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE

from datetime import date

import frappe
from frappe import _
from frappe.query_builder import functions
from frappe.utils import formatdate, get_datetime, get_weekdays, getdate

RRULE_FREQUENCIES = {
	"RRULE:FREQ=DAILY": "Daily",
	"RRULE:FREQ=WEEKLY": "Weekly",
	"RRULE:FREQ=MONTHLY": "Monthly",
	"RRULE:FREQ=YEARLY": "Yearly",
}

RRULE_DAYS = {
	"MO": "monday",
	"TU": "tuesday",
	"WE": "wednesday",
	"TH": "thursday",
	"FR": "friday",
	"SA": "saturday",
	"SU": "sunday",
}

FRAMEWORK_FREQUENCIES = {v: f"{k};" for k, v in RRULE_FREQUENCIES.items()}
FRAMEWORK_DAYS = {v: k for k, v in RRULE_DAYS.items()}


@frappe.whitelist()
def update_event(args: str | dict, field_map: str | dict):
	"""Updates Event (called via calendar) based on passed `field_map`"""
	args = frappe._dict(frappe.parse_json(args))
	field_map = frappe._dict(frappe.parse_json(field_map))

	# @dokos: FullCalendar / PlanningView posts tz-aware ISO datetimes on drag; normalize to
	# naive datetimes (Frappe stores Datetime fields naive) so the reschedule doesn't shift by
	# the client's UTC offset. The JSON-body port (#40237) collapsed this to raw string values.
	start = get_datetime(args[field_map.start])
	if start:
		start = start.replace(tzinfo=None)

	end = get_datetime(args.get(field_map.end))
	if end:
		end = end.replace(tzinfo=None)

	resourceId = field_map.get("resourceId")
	# @dokos: PlanningView treats `_assign` as a calendar resource, so dragging an event
	# onto a user's resource row reassigns the underlying ToDo (introduced in bf774a1b8f).
	# The upstream JSON-body refactor (#40237) rewrote update_event and dropped the whole
	# resourceId branch; without it, drag-to-reassign (_assign) and drag-between-resource-
	# rows (generic resourceId set below) silently stop persisting. Re-tagged so the next
	# refactor doesn't simplify it away again (already lost once in #39974, restored in 744381df8e).
	if resourceId == "_assign" and resourceId in args:
		from frappe.desk.form.assign_to import add, remove

		resourceValue = args.get(resourceId)

		# Remove all the old ToDo
		todos = frappe.get_all(
			"ToDo",
			pluck="allocated_to",
			filters={
				"reference_type": args.doctype,
				"reference_name": args.name,
				"status": "Open",
			},
		)
		for assign_to in todos:
			remove(args.doctype, args.name, assign_to=assign_to)

		# Create a ToDo for the selected user
		if resourceValue:
			add(
				{
					"doctype": args.doctype,
					"name": args.name,
					"date": frappe.utils.getdate(start),
					"assign_to": [resourceValue],
				}
			)

	w = frappe.get_doc(args.doctype, args.name, for_update=True)  # @dokos: lock the row before reschedule

	w.set(field_map.start, start)
	w.set(field_map.end, end)

	if resourceId:  # @dokos: persist resource change when dragging between resource rows
		w.set(resourceId, args.get(resourceId))

	w.save()


def get_event_conditions(doctype, filters=None):
	"""Return SQL conditions with user permissions and filters for event queries."""
	from frappe.desk.reportview import get_filters_cond

	if not frappe.has_permission(doctype):
		frappe.throw(_("Not Permitted"), frappe.PermissionError)

	return get_filters_cond(doctype, filters, [], with_match_conditions=True)


@frappe.whitelist()
def get_events(
	doctype: str,
	start: str | date,
	end: str | date,
	field_map: str | dict,
	filters: str | list | dict | None = None,
	fields: str | list[str] | None = None,
	order_by: str | None = None,
):
	start, end = getdate(start), get_datetime(end)

	field_map = frappe._dict(frappe.parse_json(field_map))
	fields = frappe.parse_json(fields)

	doc_meta = frappe.get_meta(doctype)
	for d in doc_meta.fields:
		if d.fieldtype == "Color":
			field_map.update({"color": d.fieldname})

	filters = frappe.parse_json(filters) or []

	if not fields:
		fields = [field_map.start, field_map.end, field_map.title]

	# @dokos: callers that request preview fields still need the event name
	fields.append("name")

	for f in field_map.values():
		if f in frappe.model.default_fields or doc_meta.has_field(f):
			fields.append(f)

	valid_columns = doc_meta.get_valid_columns()
	for key in ("start", "end"):
		if field_map.get(key) not in valid_columns:
			frappe.throw(_("{0} is not a valid field of {1}").format(field_map.get(key), doctype))

	dt = frappe.qb.DocType(doctype)
	start_field = functions.IfNull(dt[field_map.start], dt[field_map.end])
	end_field = functions.IfNull(dt[field_map.end], dt[field_map.start])

	recurring_filters = list(filters)

	filters += [[doctype, start_field, "<=", end], [doctype, end_field, ">=", start]]

	if doc_meta.has_field("repeat_this_event"):
		filters.append([doctype, "repeat_this_event", "!=", 1])

	fields = list({field for field in fields if field})
	events = frappe.get_list(doctype, fields=fields, filters=filters, order_by=order_by)

	if doc_meta.has_field("repeat_this_event") and doc_meta.has_field("repeat_till"):
		recurring_filters += [
			[doctype, "repeat_this_event", "!=", 0],
			[doctype, functions.IfNull(dt.repeat_till, "3000-01-01 00:00:00"), ">=", start],
		]
		# @dokos: occurrences cancelled upstream (e.g. deleted in Google Calendar) must not be
		# rendered either. The field is optional, so only doctypes that declare it are affected.
		excluded_field = "excluded_occurrences" if doc_meta.has_field("excluded_occurrences") else None
		recurring_fields = list({*fields, excluded_field} - {None})
		# @dokos: the fork expands recurring events server-side and appends the generated
		# occurrences to `events`, so the caller's ordering has to be applied to this query too.
		# The two lists are still concatenated rather than merge-sorted, so occurrences sort
		# after the non-recurring events — ordering holds within each group.
		recurring_events = frappe.get_list(
			doctype, fields=recurring_fields, filters=recurring_filters, order_by=order_by
		)

		if recurring_events:
			for recurring_event in recurring_events:
				recurring_event["doctype"] = doctype
				events.extend(
					process_recurring_events(
						recurring_event,
						start,
						end,
						field_map.start,
						field_map.end,
						field_map.rrule,
						excluded_field,
					)
				)

	return events


def process_recurring_events(
	event, start, end, starts_on_field, ends_on_field, rrule_field, excluded_field=None
):
	from frappe.desk.recurrence import generate_recurrence_instances

	return generate_recurrence_instances(
		event, start, end, starts_on_field, ends_on_field, rrule_field, excluded_field
	)


# Keep for legacy
def get_rrule(doc):
	"""
	Transforms the following object into a RRULE:
	{
	        "starts_on",
	        "ends_on",
	        "all_day",
	        "repeat_this_event",
	        "repeat_on",
	        "repeat_till",
	        "sunday",
	        "monday",
	        "tuesday",
	        "wednesday",
	        "thursday",
	        "friday",
	        "saturday"
	}
	"""
	rrule = get_rrule_frequency(doc.get("repeat_on")) or ""
	weekdays = get_weekdays()

	if doc.get("repeat_on") == "Weekly":
		byday = [FRAMEWORK_DAYS.get(day.lower()) for day in weekdays if doc.get(day.lower())]
		rrule += "BYDAY={};".format(",".join(byday))

	elif doc.get("repeat_on") == "Monthly":
		week_number = str(get_week_number(get_datetime(doc.get("starts_on"))))
		week_day = weekdays[get_datetime(doc.get("starts_on")).weekday()].lower()
		rrule += "BYDAY=" + week_number + FRAMEWORK_DAYS.get(week_day) + ";"

	if doc.get("interval"):
		rrule += "INTERVAL={};".format(doc.get("interval"))

	if doc.get("repeat_till"):
		rrule += "UNTIL={}".format(formatdate(doc.get("repeat_till"), "YYYYMMdd"))

	if rrule and rrule.endswith(";"):
		rrule = rrule[:-1]

	return rrule


def get_rrule_frequency(repeat_on):
	"""
	Frequency can be one of the following: YEARLY, MONTHLY, WEEKLY, DAILY, HOURLY, MINUTELY, SECONDLY
	"""
	return FRAMEWORK_FREQUENCIES.get(repeat_on)


def get_week_number(dt):
	"""
	Returns the week number of the month for the specified date.
	https://stackoverflow.com/questions/3806473/python-week-number-of-the-month/16804556
	"""
	from math import ceil

	first_day = dt.replace(day=1)

	dom = dt.day
	adjusted_dom = dom + first_day.weekday()

	return ceil(adjusted_dom / 7.0)


@frappe.whitelist()
def get_resource_ids(doctype: str, resource: str, filters: str | list | None = None):
	if not doctype or not resource:
		return []

	if filters:
		filters = frappe.parse_json(filters)
	else:
		filters = []

	# Parse the given resource string to find the field and optional child_field.
	# e.g. "name", "employee", "assigned_to.employee"
	splits = resource.split(".")
	if len(splits) == 1:
		fieldname, child_field = resource, resource
	elif len(splits) == 2:
		fieldname, child_field = splits
	else:
		raise ValueError("resource")

	field = frappe.get_meta(doctype).get_field(fieldname)
	base_doctype = doctype
	rsrc_doctype = doctype

	if resource == "_assign":
		todo = frappe.qb.DocType("ToDo")
		user = frappe.qb.DocType("User")
		query = (
			frappe.qb.from_(todo)
			.join(user)
			.on(user.name == todo.allocated_to)
			.where(todo.allocated_to.isnotnull())
			.where(todo.reference_type == base_doctype)
			.select(todo.allocated_to.as_("id"), user.full_name.as_("title"))
			.distinct()
		)
		query = _exclude_inactive_resources(query, todo.allocated_to, "User")  # @dokos

		for filter in filters:
			if filter[0] == doctype and filter[1] == "_assign":
				query = query.where(todo.allocated_to.like(filter[3]))

		return query.run(as_dict=True)

	if field.fieldtype == "Select":
		return [{"id": option, "title": _(option) or _("No value")} for option in field.options.split("\n")]

	if field.fieldtype == "Link":
		rsrc_doctype = field.options

	if field.fieldtype == "Table" or field.fieldtype == "Table MultiSelect":
		dt_table = frappe.get_meta(field.options)
		base_doctype = field.options
		rsrc_doctype = dt_table.get_field(child_field).options

	B = frappe.qb.DocType(base_doctype)
	qb_id = B[child_field].as_("id")
	query = frappe.qb.get_query(
		B, filters=filters, fields=[child_field]
	)  # Allows correct distinction of rows
	query = query.select(qb_id).distinct()

	if rsrc_doctype:
		title_field = frappe.get_meta(rsrc_doctype).get_title_field()
		R = frappe.qb.DocType(rsrc_doctype)
		query = query.from_(R).select(R[title_field].as_("title")).where(R.name == qb_id).distinct()
		if field.fieldtype in ("Link", "Table", "Table MultiSelect"):  # @dokos
			query = _exclude_inactive_resources(query, R.name, rsrc_doctype)  # @dokos

	return query.run(as_dict=True)


# @dokos: planning rows skip disabled records and those excluded by the `active_record_filters` hook
def _exclude_inactive_resources(query, resource_column, doctype: str):
	"""Apps declare active records in hooks: `active_record_filters = {"Employee": [["Employee", "status", "=", "Active"]]}`."""
	meta = frappe.get_meta(doctype)
	filters = list(frappe.get_hooks("active_record_filters", {}).get(doctype, []))
	if meta.get("fields", {"fieldname": "enabled", "fieldtype": "Check"}):
		filters.append([doctype, "enabled", "=", 1])
	if meta.get("fields", {"fieldname": "disabled", "fieldtype": "Check"}):
		filters.append([doctype, "disabled", "!=", 1])

	if not filters:
		return query

	return query.where(resource_column.isin(frappe.qb.get_query(doctype, filters=filters, fields=["name"])))


@frappe.whitelist()
def get_resources_for_doctype(doctype: str):
	meta = frappe.get_meta(doctype)

	excluded_fields = ["amended_from"]

	select_and_link_fields = [
		{"id": f.fieldname, "title": f.label}
		for f in meta.fields
		if f.fieldtype in ["Select", "Link"] and not f.hidden and f.fieldname not in excluded_fields
	]

	select_and_link_fields.insert(0, {"id": "_assign", "title": "Assigned To"})

	return select_and_link_fields
