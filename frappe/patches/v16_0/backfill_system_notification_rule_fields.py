import frappe


def execute():
	"""Backfill subject and notification_type on System Notification rules."""
	frappe.reload_doctype("Notification")

	notification = frappe.qb.DocType("Notification")

	def _empty(col):
		return col.isnull() | (col == "")

	is_system_notification = notification.channel == "System Notification"

	if frappe.db.has_column("Notification", "notification_title"):
		# @dokos: also cover rules that merely tick `send_system_notification` on another
		# channel. dokos's channel is "External Collaboration Tool", not upstream's "Slack",
		# and the field-layout commit that introduced `notification_title` hid `subject`
		# behind `in_list(['Email', 'Slack'], doc.channel)` — so an External Collaboration
		# Tool rule with `send_system_notification` has an EMPTY subject and its headline
		# lives only in `notification_title`. Upstream's channel-only backfill would drop it.
		frappe.qb.update(notification).set(notification.subject, notification.notification_title).where(
			(is_system_notification | (notification.send_system_notification == 1))
			& _empty(notification.subject)
			& ~_empty(notification.notification_title)
		).run()

	frappe.qb.update(notification).set(notification.notification_type, "Alert").where(
		is_system_notification & _empty(notification.notification_type)
	).run()
