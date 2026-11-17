import frappe


# @dokos
def execute():
	"""Remove the Custom Field that duplicates the standard ``import_sources_display`` field."""
	frappe.db.delete("Custom Field", {"dt": "Email Group", "fieldname": "import_sources_display"})
	frappe.clear_cache(doctype="Email Group")
