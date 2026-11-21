# Copyright (c) 2023, Frappe Technologies Pvt. Ltd. and Contributors
# MIT License. See license.txt

import frappe
from frappe.core.doctype.user.user import desk_properties


def execute():
	roles = {role.name: role for role in frappe.get_all("Role", fields=["*"])}
	# @dokos: only the checkboxes a Role carries. `dock_mode` is a Select that exists on User only,
	# and copying a role's missing value as 1 into it made every user unsaveable.
	role_checks = {df.fieldname for df in frappe.get_meta("Role").fields if df.fieldtype == "Check"}
	keys = [key for key in desk_properties if key in role_checks]

	for user in frappe.get_list("User"):
		user_desk_settings = {}
		for role_name in frappe.get_roles(username=user.name):
			if role := roles.get(role_name):
				for key in keys:  # @dokos
					if role.get(key) is None:
						role[key] = 1
					user_desk_settings[key] = user_desk_settings.get(key) or role.get(key)

		frappe.db.set_value("User", user.name, user_desk_settings)
