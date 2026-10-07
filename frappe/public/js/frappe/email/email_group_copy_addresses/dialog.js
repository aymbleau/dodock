// @dokos
import { createApp } from "vue";
import CopyAddressesDialog from "./Dialog.vue";

frappe.provide("frappe.email_group_copy_addresses");

// @dokos
frappe.email_group_copy_addresses.open = (frm) => {
	const dialog = new frappe.ui.Dialog({
		title: __("Copy Addresses"),
		size: "large",
		fields: [{ fieldname: "copy_addresses_content", fieldtype: "HTML" }],
		primary_action_label: __("Copy {0} addresses", [0]),
		primary_action: () => vm?.copy_addresses(),
		secondary_action_label: __("Close"),
	});
	dialog.$wrapper.addClass("email-group-copy-addresses-modal");
	dialog.disable_primary_action();
	const area = dialog.fields_dict.copy_addresses_content.$wrapper[0];
	let vm;
	const app = createApp(CopyAddressesDialog, {
		emailGroup: frm.doc.name,
		title: frm.doc.title || frm.doc.name,
		hasNewsletters: Boolean(
			frm.fields_dict.sends_dashboard?.tab && !frm.fields_dict.sends_dashboard.tab.hidden
		),
		onClose: () => dialog.hide(),
		// @dokos
		onWrite: () =>
			frappe.email_group_copy_addresses.write_to_list(frm, vm?.selected_addresses(), dialog),
		onNewsletters: () => {
			frm.fields_dict.sends_dashboard.tab.set_active();
			dialog.hide();
		},
		onState: ({ ready, recipients }) => {
			if (ready) dialog.enable_primary_action();
			else dialog.disable_primary_action();
			dialog.set_btn_label(dialog.get_primary_btn(), __("Copy {0} addresses", [recipients]));
			exportButton?.prop("disabled", !ready);
		},
	});
	app.config.globalProperties.__ = window.__;
	app.config.globalProperties.frappe = window.frappe;
	vm = app.mount(area);
	dialog.add_custom_action(__("Export as CSV"), () => vm?.export_csv());
	const exportButton = dialog.custom_actions.children().last();
	exportButton.prop("disabled", true);
	dialog.onhide = () => app.unmount();
	dialog.show();
	return dialog;
};

// @dokos
frappe.email_group_copy_addresses.write_to_list = async (frm, emails = null, dialog = null) => {
	try {
		const response = await frappe.xcall(
			"frappe.email.doctype.email_group.email_group.get_copy_addresses_data",
			{ email_group: frm.doc.name, selected_emails: emails, for_sending: true }
		);
		const addresses = response.emails;
		if (!addresses.length) {
			frappe.show_alert({ message: __("No eligible email addresses"), indicator: "orange" });
			return;
		}
		dialog?.hide();
		return new frappe.views.CommunicationComposer({ doc: frm.doc, bcc: addresses });
	} catch (error) {
		frappe.msgprint(error.message || __("Could not load eligible email addresses."));
	}
};
