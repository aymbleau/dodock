// Copyright (c) 2026, Dokos SAS and contributors
// For license information, please see license.txt

// @dokos
frappe.ui.form.on("Email Group Source", {
	source_doctype(frm) {
		frm.clear_table("contact_fields");
		frm.set_value("generic_email_field", "");
	},
});
