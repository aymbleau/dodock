import frappe


def execute():
	"""Set print_format_builder=1 for Print Formats whose format_data is a JSON array
	but were not flagged as builder formats (standard formats migrated from old builder)."""

	formats = frappe.get_all(
		"Print Format",
		filters={
			"format_data": ["is", "set"],
			"print_format_builder": 0,
			"print_format_builder_beta": 0,
			"custom_format": 0,
		},
		fields=["name", "format_data"],
	)

	for f in formats:
		if f.format_data and f.format_data.strip().startswith("["):
			frappe.db.set_value("Print Format", f.name, "print_format_builder", 1)
