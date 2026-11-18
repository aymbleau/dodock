# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE
"""@dokos: repeat a Date Based trigger with an RRULE.

The document's date, shifted by the flow's offset, is the start (DTSTART) of the rule:
"7 days after the due date, then every 7 days, 4 times" is `FREQ=DAILY;INTERVAL=7;COUNT=4`
on a flow set to 7 days After `due_date`.
"""

from datetime import date, datetime, time, timedelta

from dateutil.rrule import rrulestr

import frappe
from frappe import _
from frappe.utils import getdate

FREQUENCY_DAYS = {"DAILY": 1, "WEEKLY": 7, "MONTHLY": 31, "YEARLY": 366}


def validate_repeat_rule(rrule: str) -> str:
	"""Return the rule without its `RRULE:` prefix, or raise when it cannot repeat a date."""
	rrule = rrule.strip().removeprefix("RRULE:")
	try:
		rrulestr(rrule, dtstart=datetime.combine(date.today(), time.min), ignoretz=True)
	except (ValueError, TypeError) as e:
		frappe.throw(_("Invalid repeat rule {0}: {1}").format(rrule, e))
	if get_rule_parts(rrule).get("FREQ") not in FREQUENCY_DAYS:
		frappe.throw(_("A repeat rule must be daily, weekly, monthly or yearly"))
	return rrule


def is_bounded(rrule: str) -> bool:
	parts = get_rule_parts(rrule)
	return "COUNT" in parts or "UNTIL" in parts


def get_rule_parts(rrule: str) -> dict[str, str]:
	parts = {}
	for part in rrule.removeprefix("RRULE:").split(";"):
		key, _sep, value = part.partition("=")
		parts[key.strip().upper()] = value.strip()
	return parts


def has_ended(rrule: str, today: date) -> bool:
	until = get_rule_parts(rrule).get("UNTIL")
	return bool(until) and getdate(until[:8]) < today


def get_earliest_start(rrule: str, today: date) -> date | None:
	"""The oldest start that can still have an occurrence today, or None when any start can.

	A rule with a COUNT ends at most COUNT x INTERVAL periods after its start; the longest
	period length is used, plus a margin for BYDAY / BYMONTHDAY shifts.
	"""
	parts = get_rule_parts(rrule)
	if "COUNT" not in parts:
		return None
	interval = int(parts.get("INTERVAL") or 1)
	span = int(parts["COUNT"]) * interval * FREQUENCY_DAYS[parts["FREQ"]]
	return today - timedelta(days=span + 31)


def get_occurrence_index(rrule: str, start: date, day: date) -> int | None:
	"""The number of the occurrence that falls on `day` (0 for the first one), or None."""
	if day < start:
		return None
	rule = rrulestr(rrule, dtstart=datetime.combine(start, time.min), ignoretz=True, cache=False)
	target = datetime.combine(day, time.min)
	occurrences = rule.between(datetime.combine(start, time.min), target, inc=True)
	if occurrences and occurrences[-1] == target:
		return len(occurrences) - 1
	return None
