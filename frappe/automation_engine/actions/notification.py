# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE
"""@dokos: send an existing Notification from an Automation Flow.

The flow decides when (a repeat rule, a schedule, a field change…) and the Notification
decides what and to whom (channels, recipients, attachments, print format). Its template can
read `automation.payload` (for example `automation.payload.occurrence` for a repeated reminder)
and `automation.steps`.
"""

from typing import ClassVar

import frappe
from frappe import _
from frappe.automation_engine.actions.base import AutomationAction, AutomationParamError


class TriggerNotification(AutomationAction):
	action_type = "TriggerNotification"
	label = "Trigger Notification"
	description = "Send a Notification for the document."
	# The Notification can send SMS and webhooks, which a rollback cannot undo.
	transactional = False
	params_schema: ClassVar[list] = [
		{
			"fieldname": "notification",
			"label": "Notification",
			"fieldtype": "Link",
			"options": "Notification",
			"reqd": 1,
			"link_filters": {"enabled": 1},
		},
	]

	def validate(self, params, doctype):
		document_type = frappe.db.get_value("Notification", params.get("notification"), "document_type")
		if not document_type:
			raise AutomationParamError(_("Unknown Notification"), fieldname="notification")
		if doctype and document_type != doctype:
			raise AutomationParamError(
				_("The Notification {0} is for {1}, not {2}").format(
					params["notification"], document_type, doctype
				),
				fieldname="notification",
			)

	def execute(self, doc, params, context):
		from frappe.email.doctype.notification.notification import evaluate_alert

		notification = frappe.get_doc("Notification", params["notification"])
		if not notification.enabled:
			return _("Notification {0} is disabled").format(notification.name)

		automation = {"payload": context.get("payload") or {}, "steps": context.get("steps") or {}}
		# "Automation" and not the Notification's own event: a Value Change check has no
		# previous version of the document here.
		evaluate_alert(doc, notification, "Automation", extra_context={"automation": automation})
		return _("Notification {0} triggered").format(notification.name)
