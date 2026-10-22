import frappe


# @dokos
def execute():
	options = "Queued\nRunning\nSucceeded\nFailed\nInterrupted\nCancelled"
	setter = frappe.db.exists(
		"Property Setter",
		{
			"doc_type": "Email Group Sync Log",
			"field_name": "status",
			"property": "options",
		},
	)
	if setter:
		frappe.db.set_value("Property Setter", setter, "value", options)
		frappe.clear_cache(doctype="Email Group Sync Log")
		return

	frappe.make_property_setter(
		{
			"doctype": "Email Group Sync Log",
			"fieldname": "status",
			"property": "options",
			"value": options,
			"property_type": "Text",
		}
	)
