// Copyright (c) 2016, Frappe Technologies and contributors
// For license information, please see license.txt

frappe.ui.form.on("Email Group", {
	refresh: function (frm) {
		const types = ["Service", "Marketing"];
		const def_legal_basis = [
			"Consent (Opt-In)",
			"Legitimate Interest",
			"Contractual Necessity",
		];

		if (frm.doc.email_group_type === "Legacy") {
			types.push("Legacy");
			def_legal_basis.push("Legacy - Undocumented");
		}

		frm.set_df_property("email_group_type", "options", types.join("\n"));
		frm.set_df_property("default_legal_basis", "options", def_legal_basis.join("\n"));

		if (!frm.is_new()) {
			frm.add_custom_button(
				__("Custom Filter"),
				function () {
					open_add_from_dialog(frm);
				},
				__("Add From")
			);
			frm.add_custom_button(
				__("Mailing List"),
				() => open_add_from_mailing_list_dialog(frm),
				__("Add From")
			);

			frm.add_custom_button(
				__("Add Subscribers"),
				function () {
					frappe.prompt(
						{
							fieldtype: "Text",
							label: __("Email Addresses"),
							fieldname: "email_list",
							reqd: 1,
						},
						function (data) {
							frappe.call({
								method: "frappe.email.doctype.email_group.email_group.add_subscribers",
								args: {
									name: frm.doc.name,
									email_list: data.email_list,
								},
								callback: function (r) {
									frm.set_value("total_subscribers", r.message);
								},
							});
						},
						__("Add Subscribers"),
						__("Add")
					);
				},
				__("Action")
			);

			if (frm.doc.import_doctype) {
				frm.add_custom_button(
					__("Run Import Now"),
					function () {
						frappe.call({
							method: "frappe.email.doctype.email_group.email_group.run_import_now",
							args: { name: frm.doc.name },
							callback: function (r) {
								frappe.show_alert({
									message: __("{0} emails imported/updated", [r.message]),
									indicator: "green",
								});
								frm.reload_doc();
							},
						});
					},
					__("Action")
				);
			}
		}

		if (frm.doc.auto_update && frm.doc.import_doctype) {
			frm.set_intro(
				__("Auto-update is enabled: members are re-imported daily from {0}.", [
					__(frm.doc.import_doctype),
				]),
				"blue"
			);
		}

		frm.trigger("render_filter_widget");
		frm.trigger("preview_welcome_url");
	},

	import_doctype(frm) {
		// Clear stale filters from the previous doctype before re-rendering
		if (frm._filter_group_doctype && frm._filter_group_doctype !== frm.doc.import_doctype) {
			frm.set_value("import_filters", "[]");
		}
		frm.trigger("render_filter_widget");
	},

	auto_update(frm) {
		frm.trigger("render_filter_widget");
	},

	render_filter_widget(frm) {
		if (!frm.doc.auto_update || !frm.doc.import_doctype) {
			if (frm._filter_group) {
				frm._filter_group.wrapper.empty();
				delete frm._filter_group;
				delete frm._filter_group_doctype;
			}
			return;
		}

		// Skip re-render if the same doctype is already rendered
		if (frm._filter_group && frm._filter_group_doctype === frm.doc.import_doctype) {
			return;
		}

		const $wrap = frm.fields_dict.import_filters_display.$wrapper;
		$wrap.empty();

		frm._filter_group_doctype = frm.doc.import_doctype;
		frm._filter_group = new frappe.ui.FilterGroup({
			parent: $wrap,
			doctype: frm.doc.import_doctype,
			on_change: () => {
				frm.set_value("import_filters", JSON.stringify(frm._filter_group.get_filters()));
			},
		});

		frm._filter_group.wrapper.find(".apply-filters").hide();

		frappe.model.with_doctype(frm.doc.import_doctype, () => {
			const saved = JSON.parse(frm.doc.import_filters || "[]");
			frm._filter_group.add_filters_to_filter_group(saved);
		});
	},

	welcome_url(frm) {
		frm.trigger("preview_welcome_url");
	},

	add_query_parameters: function (frm) {
		frm.trigger("preview_welcome_url");
	},

	preview_welcome_url: function (frm) {
		if (frm.doc.add_query_parameters && frm.doc.welcome_url) {
			frm.call("preview_welcome_url", { email: "mail@example.org" }).then((r) => {
				frm.set_df_property(
					"add_query_parameters",
					"description",
					`${__("Preview:")} ${r.message}`
				);
			});
		} else {
			frm.set_df_property("add_query_parameters", "description", "");
		}
	},
});

// @dokos
function open_add_from_dialog(frm) {
	let filter_group;
	let filter_doctype;
	const dialog = new frappe.ui.Dialog({
		title: __("Add from a custom filter"),
		fields: [
			{
				fieldname: "source_doctype",
				label: __("Document Type"),
				fieldtype: "Link",
				options: "DocType",
				reqd: 1,
				change: () => render_filter_group(),
			},
			{
				fieldname: "filters",
				label: __("Filters"),
				fieldtype: "HTML",
			},
			{
				fieldname: "keep_updated",
				label: __("Keep this mailing list up to date automatically"),
				fieldtype: "Check",
			},
		],
		primary_action_label: __("Preview"),
		primary_action: async (values) => {
			const eligibility = await frappe.xcall(
				"frappe.email.doctype.email_group.email_group_resolver.check_doctype_eligibility",
				{ doctype: values.source_doctype }
			);
			if (!eligibility.eligible) {
				frappe.msgprint(__("This document type cannot provide mailing list recipients."));
				return;
			}
			const filters = filter_group?.get_filters() || [];
			const rows = await frappe.xcall("frappe.client.get_list", {
				doctype: values.source_doctype,
				fields: ["name"],
				filters,
				limit_page_length: 500,
			});
			if (!rows.length) {
				frappe.msgprint(__("No document matches these filters."));
				return;
			}
			dialog.hide();
			frappe.email_group_dialog.show({
				doctype: values.source_doctype,
				docnames: rows.map((row) => row.name),
				email_group: frm.doc.name,
				selection_read_only: Boolean(values.keep_updated),
				on_added: async () => {
					if (values.keep_updated) {
						await frappe.xcall("frappe.client.set_value", {
							doctype: "Email Group",
							name: frm.doc.name,
							fieldname: {
								import_doctype: values.source_doctype,
								import_filters: JSON.stringify(filters),
								auto_update: 1,
								membership_mode: "Dynamic",
							},
						});
					}
					frm.reload_doc();
				},
			});
		},
	});

	function render_filter_group() {
		const doctype = dialog.get_value("source_doctype");
		if (!doctype || doctype === filter_doctype) return;
		filter_doctype = doctype;
		const $wrapper = dialog.fields_dict.filters.$wrapper.empty();
		filter_group = new frappe.ui.FilterGroup({
			parent: $wrapper,
			doctype,
		});
		filter_group.wrapper.find(".apply-filters").hide();
	}

	dialog.show();
}

// @dokos
function open_add_from_mailing_list_dialog(frm) {
	frappe.prompt(
		[
			{
				fieldname: "source_email_group",
				label: __("Source mailing list"),
				fieldtype: "Link",
				options: "Email Group",
				reqd: 1,
				get_query: () => ({ filters: { name: ["!=", frm.doc.name] } }),
			},
		],
		async ({ source_email_group }) => {
			const rows = await frappe.xcall("frappe.client.get_list", {
				doctype: "Email Group Member",
				fields: ["name"],
				filters: {
					email_group: source_email_group,
					membership_status: "Active",
					unsubscribed: 0,
				},
				limit_page_length: 500,
			});
			if (!rows.length) {
				frappe.msgprint(__("The source mailing list has no active members."));
				return;
			}
			frappe.email_group_dialog.show({
				doctype: "Email Group Member",
				docnames: rows.map((row) => row.name),
				email_group: frm.doc.name,
				source_email_group,
				on_added: () => frm.reload_doc(),
			});
		},
		__("Add from a mailing list"),
		__("Preview")
	);
}
