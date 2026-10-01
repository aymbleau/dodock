// Copyright (c) 2026, Dokos SAS and contributors
// License: MIT. See LICENSE

import { createApp } from "vue";
import "./access";
import EmailGroupDialog from "./Dialog.vue";

frappe.provide("frappe.email_group_dialog");

class DialogOpener {
	show({ doctype, docname, on_added } = {}) {
		if (!doctype || !docname) {
			frappe.msgprint(__("A document is required to add people to a distribution list."));
			return;
		}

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
						if (vm && dialog.get_value("email_group")) {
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
			docname,
			get_list_name: () => dialog.get_value("email_group"),
			on_added: (result) => {
				if (on_added) {
					on_added(result);
				}
			},
			on_close: () => dialog.hide(),
		});
		const vm = app.mount(area);
		dialog.show();
	}
}

frappe.email_group_dialog = new DialogOpener();
