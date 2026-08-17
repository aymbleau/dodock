import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_field_if_values_exist


def execute() -> None:
	"""Re-create Event.sender as a Custom Field on sites that already use it.

	The standard `sender` field is being removed from the Event doctype (it only
	existed to satisfy the generic `email_append_to`/`sender_field` requirement).
	Sites with pre-existing data in that column keep it, re-exposed as a Custom
	Field so the email-append-to feature and any existing data keep working.
	"""
	frappe.reload_doc("desk", "doctype", "event")
	create_custom_field_if_values_exist(
		"Event",
		{
			"fieldname": "sender",
			"fieldtype": "Data",
			"label": "Sender",
			"options": "Email",
			"read_only": 1,
			"insert_after": "status",
		},
	)
