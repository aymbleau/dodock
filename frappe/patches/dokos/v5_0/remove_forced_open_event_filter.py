import json

import frappe


def execute():
	"""Remove the "Status = Open" filter that the Event list and calendar forced on every user.

	The list view saved that filter in each user's settings. It now hides past events, which
	are closed every night, and a saved filter stops the new default from being applied.
	"""
	user_settings = frappe.qb.Table("__UserSettings")
	rows = (
		frappe.qb.from_(user_settings)
		.select(user_settings.user, user_settings.data)
		.where(user_settings.doctype == "Event")
		.run(as_dict=True)
	)

	for row in rows:
		data = remove_open_status_filter(row.data)
		if data is None:
			continue

		frappe.qb.update(user_settings).set(user_settings.data, data).where(
			(user_settings.user == row.user) & (user_settings.doctype == "Event")
		).run()
		# The cache is written back to the table every hour, so drop the stale copy
		frappe.cache.hdel("_user_settings", f"Event::{row.user}")


def remove_open_status_filter(raw: str | None) -> str | None:
	"""Return the settings without the forced filter, or None when nothing changed."""
	try:
		settings = json.loads(raw or "{}")
	except ValueError:
		return None

	if not isinstance(settings, dict):
		return None

	changed = False
	for view_settings in settings.values():
		filters = view_settings.get("filters") if isinstance(view_settings, dict) else None
		if not isinstance(filters, list):
			continue

		kept = [f for f in filters if not is_forced_open_filter(f)]
		if len(kept) != len(filters):
			view_settings["filters"] = kept
			changed = True

	return json.dumps(settings) if changed else None


def is_forced_open_filter(row) -> bool:
	return isinstance(row, list) and len(row) >= 4 and list(row[:4]) == ["Event", "status", "=", "Open"]
