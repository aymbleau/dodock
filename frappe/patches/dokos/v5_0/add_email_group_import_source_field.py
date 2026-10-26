import frappe
from frappe import _


# @dokos
def execute():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_field

	frappe.make_property_setter(
		{
			"doctype": "Email Group",
			"doctype_or_field": "DocField",
			"fieldname": "import_doctype",
			"property": "hidden",
			"value": 1,
			"property_type": "Check",
		}
	)
	# @dokos
	for fieldname in (
		"membership_mode",
		"import_doctype",
		"auto_update",
		"import_filters_display",
	):
		frappe.make_property_setter(
			{
				"doctype": "Email Group",
				"doctype_or_field": "DocField",
				"fieldname": fieldname,
				"property": "allow_in_quick_entry",
				"value": 1,
				"property_type": "Check",
			}
		)
	create_custom_field(
		"Email Group",
		{
			"fieldname": "import_source",
			"fieldtype": "Data",
			"label": _("Import Source ID"),
			"hidden": 1,
			"no_copy": 1,
			"insert_after": "import_filters",
		},
	)
	create_custom_field(
		"Email Group",
		{
			"fieldname": "import_sources_display",
			"fieldtype": "HTML",
			"label": _("Import DocType"),
			"insert_after": "import_doctype",
		},
	)
	frappe.db.set_value(
		"Custom Field",
		{"dt": "Email Group", "fieldname": "import_sources_display"},
		{"label": _("Import DocType"), "insert_after": "import_doctype"},
		update_modified=False,
	)
	frappe.clear_cache(doctype="Email Group")
