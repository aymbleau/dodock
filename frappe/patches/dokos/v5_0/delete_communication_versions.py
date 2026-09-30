import frappe


def execute():
	# Communication no longer tracks changes: its versions only duplicated email bodies
	while names := frappe.get_all(
		"Version", filters={"ref_doctype": "Communication"}, pluck="name", limit=10_000
	):
		frappe.db.delete("Version", {"name": ("in", names)})
		frappe.db.commit()  # nosemgrep
