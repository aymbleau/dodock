// Copyright (c) 2026, Dokos SAS and contributors
// License: MIT. See LICENSE

import { createApp } from "vue";
import EmailGroupDialog from "./Dialog.vue";

frappe.provide("frappe.email_group_dialog");

// @dokos
class DialogOpener {
	show({ doctype, docname, docnames, on_added } = {}) {
		const names = [...new Set(docnames ?? (docname ? [docname] : []))];
		if (!doctype || !names.length) {
			frappe.msgprint(__("A document is required to add people to a distribution list."));
			return;
		}

		let vm;
		const dialog = new frappe.ui.Dialog({
			title: __("Add to a distribution list"),
			fields: [
				{
					fieldname: "email_group",
					label: __("Distribution list"),
					fieldtype: "Link",
					options: "Email Group",
					reqd: 1,
					change: () => {
						if (vm) {
							vm.load_preview(dialog.get_value("email_group"));
						}
					},
				},
				{
					fieldname: "candidates_area",
					fieldtype: "HTML",
				},
			],
		});
		dialog.no_primary_action = true;

		const area = dialog.fields_dict.candidates_area.$wrapper[0];
		const app = createApp(EmailGroupDialog, {
			doctype,
			docnames: names,
			can_create_list: frappe.model.can_create("Email Group"),
			on_create_list: () => open_create_list(dialog),
			on_added: (result) => {
				if (on_added) {
					on_added(result);
				}
			},
			on_close: () => dialog.hide(),
			on_submitting: (busy) => dialog.set_df_property("email_group", "read_only", busy),
		});
		app.config.globalProperties.__ = window.__;
		app.config.globalProperties.frappe = window.frappe;
		try {
			vm = app.mount(area);
		} catch (error) {
			app.unmount();
			frappe.msgprint({
				message: __("Unable to open the distribution list dialog. Please try again."),
				indicator: "red",
			});
			throw error;
		}
		dialog.onhide = () => app.unmount();
		dialog.show();
		return dialog;
	}
}

frappe.email_group_dialog = new DialogOpener();

// @dokos
function open_create_list(parent_dialog) {
	const create_dialog = new frappe.ui.Dialog({
		title: __("Create a distribution list"),
		fields: [
			{
				fieldname: "title",
				label: __("Name"),
				fieldtype: "Data",
				reqd: 1,
			},
			{
				fieldname: "email_group_type",
				label: __("Type"),
				fieldtype: "Link",
				options: "Email Group Type",
				reqd: 1,
			},
			{
				fieldname: "default_legal_basis",
				label: __("Legal basis"),
				fieldtype: "Link",
				options: "Email Legal Basis",
				reqd: 1,
			},
		],
		primary_action_label: __("Create"),
		primary_action(values) {
			create_dialog.hide();
			frappe.db
				.insert({
					doctype: "Email Group",
					title: values.title,
					email_group_type: values.email_group_type,
					default_legal_basis: values.default_legal_basis,
				})
				.then((doc) => {
					parent_dialog.set_value("email_group", doc.name);
				})
				.catch(() => {
					frappe.msgprint({
						message: __("Unable to create the distribution list. Please try again."),
						indicator: "red",
					});
				});
		},
	});
	create_dialog.show();
}

// Copyright (c) 2026, Dokos SAS and contributors
// License: MIT. See LICENSE

import { createApp } from "vue";
import EmailGroupDialog from "./Dialog.vue";

frappe.provide("frappe.email_group_dialog");

// @dokos
class DialogOpener {
	show({ doctype, docname, docnames, on_added } = {}) {
		const names = [...new Set(docnames ?? (docname ? [docname] : []))];
		if (!doctype || !names.length) {
			frappe.msgprint(__("A document is required to add people to a distribution list."));
			return;
		}

		let vm;
		const dialog = new frappe.ui.Dialog({
			title: __("Add to a distribution list"),
			fields: [
				{
					fieldname: "email_group",
					label: __("Distribution list"),
					fieldtype: "Link",
					options: "Email Group",
					reqd: 1,
					change: () => {
						if (vm) {
							vm.load_preview(dialog.get_value("email_group"));
						}
					},
				},
				{
					fieldname: "candidates_area",
					fieldtype: "HTML",
				},
			],
		});
		dialog.no_primary_action = true;

		const area = dialog.fields_dict.candidates_area.$wrapper[0];
		const app = createApp(EmailGroupDialog, {
			doctype,
			docnames: names,
			on_added: (result) => {
				if (on_added) {
					on_added(result);
				}
			},
			on_close: () => dialog.hide(),
			on_submitting: (busy) => dialog.set_df_property("email_group", "read_only", busy),
		});
		vm = app.mount(area);
		dialog.onhide = () => app.unmount();
		dialog.show();
		return dialog;
	}
}

frappe.email_group_dialog = new DialogOpener();
