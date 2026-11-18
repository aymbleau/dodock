frappe.listview_settings["Event"] = {
	add_fields: ["starts_on", "ends_on"],
	onload: function (listview) {
		// @dokos: past events are closed every night, so a forced "Open" filter hid all history.
		// Hide only cancelled events, and only when the user has no saved filters for this view,
		// so a filter the user chose is kept.
		if (listview.view_user_settings?.filters?.length) return;

		frappe.route_options = {
			status: ["!=", "Cancelled"],
		};
	},
};
