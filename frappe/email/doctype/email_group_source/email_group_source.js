// Copyright (c) 2026, Dokos SAS and contributors
// For license information, please see license.txt

// @dokos
frappe.ui.form.on("Email Group Source", {
	// @dokos
	refresh(frm) {
	frm.add_custom_button(__("Configure Filters"), () => open_source_filter_dialog(frm));
		set_email_field_options(frm);
		frm.set_df_property(
			"generic_email_field",
			"description",
			__("Optional email field used for direct email selection or when no Contact is found."),
		);
	},

	// @dokos
	source_doctype(frm) {
		frm.clear_table("contact_fields");
		frm.set_value("generic_email_field", "");
		frm.set_value("filters", "[]");
		set_email_field_options(frm);
	},
});

// @dokos
function set_email_field_options(frm) {
	const doctype = frm.doc.source_doctype;
	if (!doctype) {
		frm.set_df_property("generic_email_field", "options", [""]);
		return;
	}
	frappe.model.with_doctype(doctype, () => {
		if (frm.doc.source_doctype !== doctype) return;
		const types = ["Data", "Small Text", "Text", "Code", "Read Only"];
		const fields = frappe.get_meta(doctype).fields
			.filter((field) => types.includes(field.fieldtype) && field.options === "Email")
			.map((field) => field.fieldname);
		frm.set_df_property("generic_email_field", "options", ["", ...fields]);
	});
}

// @dokos
function open_source_filter_dialog(frm) {
	if (!frm.doc.source_doctype) {
		frappe.msgprint(__("Choose a source DocType before configuring filters."));
		return;
	}

	const dialog = new frappe.ui.Dialog({
		title: __("Configure Filters"),
		fields: [{ fieldname: "filter_group", fieldtype: "HTML" }],
		primary_action_label: __("Apply"),
		primary_action: () => {
			frm.set_value("filters", JSON.stringify(filter_group.get_filters()));
			dialog.hide();
		},
	});
	let filter_group;
	dialog.show();
	dialog.get_primary_btn().prop("disabled", true);

	frappe.model.with_doctype(frm.doc.source_doctype, () => {
		filter_group = new frappe.ui.FilterGroup({
			parent: dialog.fields_dict.filter_group.$wrapper,
			doctype: frm.doc.source_doctype,
		});
		filter_group.wrapper.find(".apply-filters").hide();
		try {
			filter_group.add_filters_to_filter_group(JSON.parse(frm.doc.filters || "[]"));
		} catch {
			frappe.msgprint(__("The saved filters could not be loaded."));
		}
		dialog.get_primary_btn().prop("disabled", false);
	});
}
