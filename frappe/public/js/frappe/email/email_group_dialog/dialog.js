// Copyright (c) 2026, Dokos SAS and contributors
// License: MIT. See LICENSE

import { createApp } from "vue";
import EmailGroupDialog from "./Dialog.vue";
import customer_contact_name from "./customer_contact_name";
// @dokos
import AddMembersDialog from "./add_members_dialog";

frappe.provide("frappe.email_group_dialog");

// @dokos
class DialogOpener {
	open_for_list(options) {
		return new AddMembersDialog({
			...options,
			component: EmailGroupDialog,
			create_contact: open_create_contact,
		}).show();
	}

	show({
		doctype,
		docname,
		docnames,
		on_added,
		email_group,
		source_email_group,
		selection_mode,
		selection_read_only,
		preselect_admissible,
		filter_context,
		keep_updated,
		on_back,
	} = {}) {
		const names = [...new Set(docnames ?? (docname ? [docname] : []))];
		if (!doctype || !names.length) {
			frappe.msgprint(__("A document is required to add people to a mailing list."));
			return;
		}

		let vm;
		const dialog = new frappe.ui.Dialog({
			title: __("Add to a mailing list"),
			fields: [
				{
					fieldname: "email_group",
					label: __("Mailing list"),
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
		const resume = (overrides = {}) =>
			this.show({
				doctype,
				docnames: names,
				email_group: dialog.get_value("email_group"),
				source_email_group,
				selection_mode: vm?.selection_mode,
				selection_read_only,
				preselect_admissible,
				filter_context,
				keep_updated,
				on_back,
				...overrides,
			});
		const app = createApp(EmailGroupDialog, {
			doctype,
			docnames: names,
			source_email_group,
			filter_context,
			keep_updated: Boolean(keep_updated),
			can_create_list: frappe.model.can_create("Email Group"),
			can_create_contact: frappe.model.can_create("Contact"),
			selection_read_only: Boolean(selection_read_only),
			preselect_admissible: Boolean(preselect_admissible),
			on_create_list: () => open_create_list(dialog),
			on_create_contact: (row) => open_create_contact(row),
			on_complete_record: ({ target, list_name, selection_mode: mode }) => {
				dialog.hide();
				// @dokos: forms only run frappe.route_hooks.after_save — a route_options entry is
				// never called and gets serialised into the URL instead
				frappe.route_hooks.after_save = () =>
					resume({ email_group: list_name, selection_mode: mode });
				frappe.set_route("Form", target.doctype, target.name);
			},
			on_added: (result) => on_added?.(result),
			on_close: () => dialog.hide(),
			on_back: on_back
				? () => {
					dialog.hide();
					on_back();
				}
				: null,
			on_submitting: (busy) => dialog.set_df_property("email_group", "read_only", busy),
		});
		app.config.globalProperties.__ = window.__;
		app.config.globalProperties.frappe = window.frappe;
		try {
			vm = app.mount(area);
		} catch (error) {
			app.unmount();
			frappe.show_alert({
				message: __("Unable to open the mailing list dialog. Please try again.", null, "Email Group"),
				indicator: "red",
			});
			throw error;
		}
		dialog.onhide = () => app.unmount();
		dialog.show();
		if (selection_mode) vm.selection_mode = selection_mode;
		if (email_group) dialog.set_value("email_group", email_group);
		return dialog;
	}
}

frappe.email_group_dialog = new DialogOpener();

// @dokos
function open_create_list(parent_dialog) {
	const create_dialog = new frappe.ui.Dialog({
		title: __("Create a mailing list"),
		fields: [
			{
				fieldname: "title",
				label: __("Name"),
				fieldtype: "Data",
				reqd: 1,
			},
			{
				// @dokos: fixed values since Email Group Type / Email Legal Basis became Selects (dokos#721)
				fieldname: "email_group_type",
				label: __("Type"),
				fieldtype: "Select",
				context: "Email Group",
				options: "Service\nMarketing",
				default: "Marketing",
				reqd: 1,
			},
			{
				fieldname: "default_legal_basis",
				label: __("Legal basis"),
				fieldtype: "Select",
				context: "Email Group",
				options: "Consent (Opt-In)\nLegitimate Interest\nContractual Necessity",
				default: "Consent (Opt-In)",
				reqd: 1,
			},
		],
		primary_action_label: __("Create"),
		primary_action(values) {
			create_dialog.get_primary_btn().prop("disabled", true);
			frappe.db
				.insert({
					doctype: "Email Group",
					title: values.title,
					email_group_type: values.email_group_type,
					default_legal_basis: values.default_legal_basis,
				})
				.then((doc) => {
					create_dialog.hide();
					parent_dialog.set_value("email_group", doc.name);
				})
				.catch(() => {
					create_dialog.get_primary_btn().prop("disabled", false);
					frappe.show_alert({
						message: __("Unable to create the mailing list. Please try again.", null, "Email Group"),
						indicator: "red",
					});
				});
		},
	});
	create_dialog.show();
}

// @dokos
async function open_create_contact(row) {
	let customer = null;
	if (row.reference_doctype === "Customer" && row.reference_name) {
		try {
			customer = await frappe.db.get_doc("Customer", row.reference_name);
		} catch {
			frappe.show_alert({ message: __("Unable to load the customer record.", null, "Email Group"), indicator: "red" });
			return null;
		}
	}
	return new Promise((resolve) => {
		let created = false;
		frappe.ui.form
			.make_quick_entry(
				"Contact",
				(contact) => {
					created = true;
					resolve(contact.email_id || row.email || true);
				},
				null,
				{
					doctype: "Contact",
					...customer_contact_name(customer),
					contact_email: row.email || customer?.email_id || "",
					contact_mobile: customer?.mobile_no || "",
					links: [
						{
							link_doctype: row.reference_doctype,
							link_name: row.reference_name,
						},
					],
				},
				true,
			)
			.then((quick_entry) => {
				const onhide = quick_entry.onhide;
				quick_entry.onhide = () => {
					onhide?.();
					if (!created) resolve(null);
				};
			})
			.catch(() => resolve(null));
	});
}
