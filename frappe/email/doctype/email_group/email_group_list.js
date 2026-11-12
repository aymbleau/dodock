// @dokos
function format_email_group_select_badge(value, df) {
	if (!value) return "";

	return frappe.ui.badge.html({
		label: __(value, null, "Email Group"),
		theme: frappe.utils.guess_colour(value),
		css_class: "filterable ellipsis",
		attrs: {
			"data-filter": `${df.fieldname},=,${value}`
		}
	});
}

// @dokos
function set_email_group_list_labels(listview) {
	const title = __("Email Group", null, "Email Group");
	listview.page_title = title;
	listview.page.set_title(title);
	frappe.utils.set_title(title);

	if (listview.can_create && !frappe.boot.read_only) {
		const page = listview.page;
		if (!page._email_group_primary_action_label_wrapper) {
			const set_primary_action = page.set_primary_action.bind(page);
			page.set_primary_action = (label, click, icon, working_label) => {
				let action_label = label;
				const is_default_list_action =
					label?.short_label === __("Add") || label?.label === __("Add");
				if (is_default_list_action) {
					action_label = {
						label: __("Create a mailing list", null, "Email Group"),
						short_label: __("Add")
					};
				}
				return set_primary_action(action_label, click, icon, working_label);
			};
			page._email_group_primary_action_label_wrapper = true;
		}

		listview.set_primary_action();
	}
}

// @dokos
frappe.listview_settings["Email Group"] = {
	// @dokos
	onload: set_email_group_list_labels,
	formatters: {
		email_group_type: format_email_group_select_badge,
		default_legal_basis: format_email_group_select_badge
	}
};
