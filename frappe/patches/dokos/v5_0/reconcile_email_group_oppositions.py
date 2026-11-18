# @dokos
import frappe


# @dokos
def execute():
	frappe.db.set_value(
		"Email Group Member",
		{"unsubscribed": 1, "membership_status": "Active"},
		"membership_status",
		"Inactive",
		update_modified=False,
	)
	for opposition in frappe.get_all(
		"Email Group Unsubscribe",
		filters={"status": "Active"},
		fields=["canonical_email", "scope", "email_group", "email_group_type"],
	):
		if not opposition.canonical_email:
			continue
		filters = {"canonical_email": opposition.canonical_email}
		if opposition.scope == "List":
			if not opposition.email_group:
				continue
			filters["email_group"] = opposition.email_group
		elif opposition.scope == "Type":
			if not opposition.email_group_type:
				continue
			groups = frappe.get_all(
				"Email Group", filters={"email_group_type": opposition.email_group_type}, pluck="name"
			)
			if not groups:
				continue
			filters["email_group"] = ["in", groups]
		elif opposition.scope != "All Email Groups":
			continue
		frappe.db.set_value(
			"Email Group Member",
			filters,
			{"unsubscribed": 1, "membership_status": "Inactive"},
			update_modified=False,
		)
