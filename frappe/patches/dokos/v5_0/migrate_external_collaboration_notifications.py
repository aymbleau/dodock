import frappe
from frappe.model.utils.rename_field import (
	rename_field,
	update_property_setters,
	update_reports,
	update_user_settings,
	update_users_report_view_settings,
)


def execute():
	"""@dokos: move dokos webhook notifications to upstream's "Webhook" channel.

	The fork stored the target in Notification.incoming_webhook_url, used the channel
	"External Collaboration Tool" and the webhook flag add_document_link. Upstream PR #44113
	uses notification_webhook_url, "Webhook" and show_document_link.
	"""
	if frappe.db.has_column("Notification Webhook URL", "add_document_link"):
		rename_field("Notification Webhook URL", "add_document_link", "show_document_link")

	if frappe.db.has_column("Notification", "incoming_webhook_url"):
		migrate_notification_links()

	frappe.db.set_value(
		"Notification",
		{"channel": "External Collaboration Tool"},
		"channel",
		"Webhook",
		update_modified=False,
	)
	frappe.clear_cache(doctype="Notification")


def migrate_notification_links():
	"""Copy the old targets without overwriting an already migrated notification."""
	Notification = frappe.qb.DocType("Notification")
	(
		frappe.qb.update(Notification)
		.set(Notification.notification_webhook_url, Notification.incoming_webhook_url)
		.where(Notification.incoming_webhook_url.isnotnull() & (Notification.incoming_webhook_url != ""))
		.where(Notification.notification_webhook_url.isnull() | (Notification.notification_webhook_url == ""))
	).run()

	for update in (
		update_reports,
		update_users_report_view_settings,
		update_property_setters,
		update_user_settings,
	):
		update("Notification", "incoming_webhook_url", "notification_webhook_url")
