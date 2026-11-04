// Copyright (c) 2026, Dokos SAS and contributors
// For license information, please see license.txt

// @dokos
frappe.ui.form.on("Email Group Source", {
	// @dokos
	refresh(frm) {
		if (frm.perm[0]?.write || frm.is_new()) {
			frm.add_custom_button(__("Configure Filters"), () => open_source_filter_dialog(frm));
		}
		set_email_field_options(frm);
	},

	// @dokos
	async email_group(frm) {
		const group = frm.doc.email_group;
		if (!frm.is_new() || !group || frm.doc.responsible_user) return;
		const result = await frappe.db.get_value("Email Group", group, "owner");
		if (frm.doc.email_group === group && !frm.doc.responsible_user && result.message?.owner) {
			frm.set_value("responsible_user", result.message.owner);
		}
	},

	// @dokos
	async source_doctype(frm) {
		const doctype = frm.doc.source_doctype;
		frm.clear_table("contact_fields");
		await frm.set_value("generic_email_field", "");
		if (frm.doc.source_doctype !== doctype) return;
		await frm.set_value("filters", "[]");
		if (frm.doc.source_doctype !== doctype) return;
		set_email_field_options(frm, true);
	},
});

// @dokos
function set_email_field_options(frm, select_default = false) {
	const doctype = frm.doc.source_doctype;
	if (!doctype) {
		frm.set_df_property("generic_email_field", "options", [""]);
		return;
	}
	frappe.email_group_source_email_fields(doctype, (fields) => {
		if (frm.doc.source_doctype !== doctype) return;
		frm.set_df_property("generic_email_field", "options", ["", ...fields]);
		if (select_default && !frm.doc.generic_email_field && fields.length) {
			frm.set_value("generic_email_field", fields[0]);
		}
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
			const saved_filters = JSON.parse(frm.doc.filters || "[]");
			const filters = Array.isArray(saved_filters)
				? saved_filters.map((filter) =>
						filter.length === 3 ? [frm.doc.source_doctype, ...filter] : filter,
					)
				: Object.entries(saved_filters).map(([field, value]) => [
						frm.doc.source_doctype,
						field,
						...(Array.isArray(value) ? value : ["=", value]),
					]);
			filter_group.add_filters_to_filter_group(filters);
			dialog.get_primary_btn().prop("disabled", false);
		} catch {
			frappe.msgprint(__("The saved filters could not be loaded."));
		}
	});
}
