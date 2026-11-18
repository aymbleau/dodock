# Copyright (c) 2023, Dokos SAS and contributors
# For license information, please see license.txt

from collections import defaultdict

import frappe
from frappe import _
from frappe.query_builder.functions import Count, Date
from frappe.utils import format_date
from frappe.utils.logging import get_log_db, log_table


def execute(filters=None):
	data, user_types = get_data(filters)
	return get_columns(user_types), data, None, get_chart(data, user_types)


def get_data(filters):
	# Activity Log rows live in the SQLite log database while User stays in frappe.db, so the two
	# can no longer be joined in SQL: count logins per user and day there, then fold users into
	# their user type here.
	qb, activity_log = log_table("Activity Log")

	query = (
		qb.from_(activity_log)
		.select(
			Date(activity_log.communication_date).as_("date"),
			activity_log.user,
			Count(activity_log.name).as_("connections"),
		)
		.where((activity_log.operation == "Login") & (activity_log.status == "Success"))
		.groupby(activity_log.user)
		.groupby(Date(activity_log.communication_date))
		.orderby(Date(activity_log.communication_date), order=qb.desc)
	)

	if filters.get("from_date"):
		query = query.where(Date(activity_log.communication_date) >= filters.get("from_date"))

	logins = get_log_db().sql(query, as_dict=True)
	user_type_of = dict(
		frappe.get_all(
			"User",
			filters={"name": ("in", list({login.user for login in logins}))},
			fields=["name", "user_type"],
			as_list=True,
		)
		if logins
		else []
	)

	result = defaultdict(int)
	for login in logins:
		result[(login.date, user_type_of.get(login.user))] += login.connections
	result = [{"date": d, "user_type": t, "connections": c} for (d, t), c in result.items()]

	user_types = set()
	rows_by_date = defaultdict(dict)
	output = []
	for res in result:
		rows_by_date[res.get("date")][frappe.scrub(res.get("user_type"))] = res.get("connections")
		user_types.add(res.get("user_type"))

	for d in rows_by_date:
		new_row = {
			"date": d,
		}
		new_row.update(rows_by_date[d])

		output.append(new_row)

	return output, user_types


def get_columns(user_types):
	columns = [{"fieldtype": "Data", "fieldname": "date", "label": _("Date"), "width": 150}]

	for user_type in user_types:
		columns.append(
			{"fieldtype": "Data", "fieldname": frappe.scrub(user_type), "label": _(user_type), "width": 200}
		)

	return columns


def get_chart(data, user_types):
	labels = [format_date(d.get("date")) for d in data]
	chart = {
		"data": {
			"labels": labels,
			"datasets": [],
		},
		"type": "bar",
		"colors": [
			"#00bdff",
			"#1b3bff",
			"#8F00FF",
			"#ff0011",
			"#ff7300",
			"#ffd600",
			"#00c30e",
			"#65ff00",
			"#d200ff",
			"#FF00FF",
			"#7d7d7d",
			"#5d5d5d",
		],
	}

	for user_type in user_types:
		chart["data"]["datasets"].append(
			{
				"name": _(user_type),
				"values": [d.get(frappe.scrub(user_type), 0) for d in data],
				"chartType": "bar",
			}
		)

	return chart
