# Copyright (c) 2021, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE

from datetime import date

import frappe
from frappe import _
from frappe.query_builder import functions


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
	start: date,
	end: date,
	field_map: str | dict,
	filters: str | list | dict | None = None,
	fields: str | list[str] | None = None,
	order_by: str | None = None,
):
	field_map = frappe._dict(frappe.parse_json(field_map))
	fields = frappe.parse_json(fields)

	doc_meta = frappe.get_meta(doctype)
	for d in doc_meta.fields:
		if d.fieldtype == "Color":
			field_map.update({"color": d.fieldname})

	filters = frappe.parse_json(filters) or []

	if not fields:
		fields = [field_map.start, field_map.end, field_map.title, "name"]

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
	return frappe.get_list(doctype, fields=fields, filters=filters, order_by=order_by)
