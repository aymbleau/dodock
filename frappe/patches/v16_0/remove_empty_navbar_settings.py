import frappe


def execute():
	navbar_settings = frappe.get_single("Navbar Settings")
	settings_dropdown = navbar_settings.get("settings_dropdown")
	if not settings_dropdown:
		return

	items_to_keep = []
	for item in settings_dropdown:
		if item.get("item_label"):
			items_to_keep.append(item.as_dict())

	if len(items_to_keep) != len(settings_dropdown):
		navbar_settings.set("settings_dropdown", items_to_keep)
		navbar_settings.save()
