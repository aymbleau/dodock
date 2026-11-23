# Copyright (c) 2026, Dokos SAS and Contributors
# License: MIT. See LICENSE

import frappe


def execute():
	"""Give every existing Google Calendar the authorization status its refresh token implies."""
	google_calendar = frappe.qb.DocType("Google Calendar")
	has_token = (google_calendar.refresh_token.isnotnull()) & (google_calendar.refresh_token != "")

	(
		frappe.qb.update(google_calendar)
		.set(google_calendar.authorization_status, "Connected")
		.where(has_token)
		.where(google_calendar.authorization_status.isnull() | (google_calendar.authorization_status == ""))
	).run()
	(
		frappe.qb.update(google_calendar)
		.set(google_calendar.authorization_status, "Not authorized")
		.where(~has_token)
		.where(google_calendar.authorization_status.isnull() | (google_calendar.authorization_status == ""))
	).run()
