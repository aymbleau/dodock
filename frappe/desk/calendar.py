# Copyright (c) 2021, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE


import json
from datetime import date, datetime

import frappe
from frappe import _
from frappe.query_builder import functions
from frappe.utils import get_datetime, getdate


@frappe.whitelist()
def update_event(args: str, field_map: str):
	"""Updates Event (called via calendar) based on passed `field_map`"""
	args = frappe._dict(json.loads(args))
	field_map = frappe._dict(json.loads(field_map))

	start = get_datetime(args[field_map.start])
	if isinstance(start, datetime):
		start = start.replace(tzinfo=None)

	end = get_datetime(args.get(field_map.end))
	if isinstance(end, datetime):
		end = end.replace(tzinfo=None)

	resourceId = field_map.get("resourceId")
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

	w = frappe.get_doc(args.doctype, args.name, for_update=True)

	w.set(field_map.start, start)
	w.set(field_map.end, end)

	if resourceId:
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
	field_map: str,
	filters: str | None = None,
	fields: str | list[str] | None = None,
	order_by: str | None = None,
):
	start, end = getdate(start), get_datetime(end)

	field_map = frappe._dict(json.loads(field_map))
	fields = frappe.parse_json(fields)

	doc_meta = frappe.get_meta(doctype)
	for d in doc_meta.fields:
		if d.fieldtype == "Color":
			field_map.update({"color": d.fieldname})

	filters = json.loads(filters) if filters else []

	if not fields:
		fields = [field_map.start, field_map.end, field_map.title]

	# @dokos: callers that request preview fields still need the event name
	fields.append("name")

	for f in field_map.values():
		if f in frappe.model.default_fields or doc_meta.has_field(f):
			fields.append(f)

	dt = frappe.qb.DocType(doctype)
	start_field = functions.IfNull(dt[field_map.start], dt[field_map.end])
	end_field = functions.IfNull(dt[field_map.end], dt[field_map.start])

	recurring_filters = list(filters)

	filters += [[doctype, start_field, "<=", end], [doctype, end_field, ">=", start]]

	if doc_meta.has_field("repeat_this_event"):
		filters.append([doctype, "repeat_this_event", "!=", 1])

	fields = list({field for field in fields if field})
	return frappe.get_list(doctype, fields=fields, filters=filters, order_by=order_by)
