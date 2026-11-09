// Copyright (c) 2017, Frappe Technologies and contributors
// For license information, please see license.txt

// @dokos: condition to set the print heading automatically
frappe.ui.form.on("Print Heading", {
	setup(frm) {
		frm.set_query("document_type", () => ({
			query: "frappe.printing.doctype.print_heading.print_heading.get_document_types",
		}));
	},
	refresh(frm) {
		frm.trigger("set_up_filters_editor");
	},
	document_type(frm) {
		frm.set_value("filters", "");
		frm.trigger("set_up_filters_editor");
	},
	condition_type(frm) {
		if (frm.doc.condition_type === "Filters") {
			frm.set_value("condition", "");
		} else {
			frm.set_value("filters", "");
		}
		frm.trigger("set_up_filters_editor");
	},
	set_up_filters_editor(frm) {
		const parent = frm.get_field("filters_editor").$wrapper;
		parent.empty();

		if (!frm.doc.document_type || frm.doc.condition_type !== "Filters") {
			return;
		}

		const filters =
			frm.doc.filters && frm.doc.filters !== "[]" ? JSON.parse(frm.doc.filters) : [];

		frappe.model.with_doctype(frm.doc.document_type, () => {
			const filter_group = new frappe.ui.FilterGroup({
				parent: parent,
				doctype: frm.doc.document_type,
				on_change: () => {
					frm.set_value("filters", JSON.stringify(filter_group.get_filters()));
				},
			});
			filter_group.add_filters_to_filter_group(filters);
		});
	},
});
