# @dokos
"""Move the repeating "Days After" Notifications to Automation Flows.

The `repeat` fields of Notification are replaced by the repeat rule of a Date Based flow.
Each repeating Notification gets a flow with the same date, offset, rule and condition, which
triggers it, and the Notification event becomes "Automation" so that it is not sent twice.
The columns are read directly: they are no longer in the DocType.
"""

import frappe

FREQUENCIES = {"Day": "DAILY", "Week": "WEEKLY", "Month": "MONTHLY"}


def execute():
	if not frappe.db.has_column("Notification", "repeat"):
		return

	notifications = frappe.db.get_all(
		"Notification",
		filters={"repeat": 1, "event": "Days After"},
		fields=[
			"name",
			"enabled",
			"document_type",
			"date_changed",
			"days_in_advance",
			"condition_type",
			"condition",
			"filters",
			"repeat_every",
			"repeat_unit",
			"max_occurrences",
		],
	)
	for notification in notifications:
		make_flow(notification)
		frappe.db.set_value(
			"Notification", notification.name, {"event": "Automation", "repeat": 0}, update_modified=False
		)


def make_flow(notification):
	flow = frappe.new_doc("Automation Flow")
	flow.update(
		{
			"title": notification.name,
			"enabled": notification.enabled,
			"document_type": notification.document_type,
			"trigger_type": "Date Based",
			"date_field": notification.date_changed,
			"date_offset": notification.days_in_advance,
			"date_direction": "After",
			"rrule": get_rrule(notification),
			"run_as": "Automation User",
		}
	)
	if notification.condition_type == "Filters" and notification.filters:
		flow.filters = notification.filters
	elif notification.condition:
		flow.condition = notification.condition

	flow.append(
		"actions",
		{"action_type": "TriggerNotification", "params": frappe.as_json({"notification": notification.name})},
	)
	flow.flags.ignore_permissions = True
	flow.insert()


def get_rrule(notification) -> str:
	rrule = (
		f"FREQ={FREQUENCIES.get(notification.repeat_unit, 'DAILY')};INTERVAL={notification.repeat_every or 1}"
	)
	if notification.max_occurrences:
		rrule += f";COUNT={notification.max_occurrences}"
	return rrule
