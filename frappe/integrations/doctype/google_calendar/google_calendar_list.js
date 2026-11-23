// Copyright (c) 2026, Dokos SAS and contributors
// For license information, please see license.txt

frappe.listview_settings["Google Calendar"] = {
	add_fields: ["enable", "authorization_status"],
	// @dokos: show which calendars stopped syncing
	get_indicator(doc) {
		if (!doc.enable) {
			return [__("Disabled"), "gray", "enable,=,0"];
		}

		const colors = {
			Connected: "green",
			"Not authorized": "orange",
			Disconnected: "red",
			"Calendar not found": "red",
		};
		const status = doc.authorization_status || "Not authorized";
		return [__(status), colors[status], `authorization_status,=,${status}`];
	},
};
