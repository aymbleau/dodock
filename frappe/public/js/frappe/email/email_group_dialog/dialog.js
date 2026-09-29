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
