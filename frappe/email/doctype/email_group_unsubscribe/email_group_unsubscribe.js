// Copyright (c) 2026, Dokos SAS and contributors
// For license information, please see license.txt

// @dokos
frappe.ui.form.on("Email Group Unsubscribe", {
	scope(frm) {
		if (frm.doc.scope !== "List") {
			frm.set_value("email_group", "");
		}
		if (frm.doc.scope !== "Type") {
			frm.set_value("email_group_type", "");
		}
	},
});
