# Copyright (c) 2026, Dokos SAS and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


# @dokos
class EmailGroupSyncLog(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		background_task_id: DF.Data | None
		details: DF.LongText | None
		email_group: DF.Link
		ended_at: DF.Datetime | None
		entries: DF.Int
		errors: DF.Int
		error_details: DF.LongText | None
		exclusions: DF.Int
		exits: DF.Int
		retry_of: DF.Link | None
		scheduled_for: DF.Date | None
		started_at: DF.Datetime | None
		status: DF.Literal["Queued", "Running", "Succeeded", "Failed", "Interrupted", "Cancelled"]
		trigger: DF.Literal["Manual", "Scheduled", "Retry"]

	# end: auto-generated types


# @dokos
def has_permission(doc, ptype="read", user=None):
	if user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return True
	permission = "write" if ptype in ("create", "write", "delete", "submit", "cancel") else "read"
	return bool(frappe.has_permission("Email Group", permission, doc=doc.email_group, user=user))


# @dokos
def get_permission_query_conditions(user=None):
	if user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return ""
	groups = frappe.get_list("Email Group", pluck="name", limit=0)
	if not groups:
		return "`tabEmail Group Sync Log`.`name` = ''"
	return "`tabEmail Group Sync Log`.`email_group` in ({})".format(
		", ".join(frappe.db.escape(group) for group in groups)
	)
