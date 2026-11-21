import frappe


def execute():
	"""Reset the Dock preference of the users that `move_role_desk_settings_to_user` broke.

	That patch copied `dock_mode` like a checkbox and wrote 1 into it, so every save of such a
	user failed with "Dock cannot be 1". Pinned is the field's default, and how the desk already
	reads any value that is not Floating.
	"""
	user = frappe.qb.DocType("User")
	(
		frappe.qb.update(user)
		.set(user.dock_mode, "Pinned")
		.where(user.dock_mode.isnull() | user.dock_mode.notin(["Floating", "Pinned"]))
	).run()
