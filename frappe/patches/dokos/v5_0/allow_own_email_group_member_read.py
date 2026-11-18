# @dokos
import frappe


# @dokos
def execute():
	if not frappe.db.exists(
		"Custom DocPerm", {"parent": "Email Group Member", "role": "All", "permlevel": 0}
	):
		frappe.permissions.add_permission("Email Group Member", "All", ptype="read")
