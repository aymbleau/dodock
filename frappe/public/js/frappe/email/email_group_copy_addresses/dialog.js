// @dokos
import { createApp } from "vue";
import CopyAddressesDialog from "./Dialog.vue";

frappe.provide("frappe.email_group_copy_addresses");

// @dokos
frappe.email_group_copy_addresses.open = (frm, options = {}) => {
	const dialog = new frappe.ui.Dialog({
		// @dokos
		title: options.composer ? __("Edit Message Recipients") : __("Copy Addresses"),
		size: "large",
		fields: [{ fieldname: "copy_addresses_content", fieldtype: "HTML" }],
		// @dokos
		primary_action_label: options.composer
			? __("Update Recipients")
			: __("Copy {0} addresses", [0]),
		primary_action: () =>
			options.composer
				? frappe.email_group_copy_addresses.write_to_list(
						frm,
						vm?.selected_addresses(),
						dialog,
						options.composer
				  )
				: vm?.copy_addresses(),
		secondary_action_label: __("Close"),
	});
	dialog.$wrapper.addClass("email-group-copy-addresses-modal");
	dialog.disable_primary_action();
	const area = dialog.fields_dict.copy_addresses_content.$wrapper[0];
	let vm;
	const app = createApp(CopyAddressesDialog, {
		emailGroup: frm.doc.name,
		title: frm.doc.title || frm.doc.name,
		// @dokos
		selectionMode: Boolean(options.composer),
		initialSelection: options.composer?.dialog.get_value("bcc") || [],
		hasNewsletters: Boolean(
			frm.fields_dict.sends_dashboard?.tab && !frm.fields_dict.sends_dashboard.tab.hidden
		),
		isMarketing: frm.doc.email_group_type === "Marketing",
		onClose: () => dialog.hide(),
		// @dokos
		onWrite: () =>
			frappe.email_group_copy_addresses.write_to_list(
				frm,
				vm?.selected_addresses(),
				dialog,
				options.composer
			),
		onNewsletters: () => {
			frm.fields_dict.sends_dashboard.tab.set_active();
			dialog.hide();
		},
		onState: ({ ready, recipients }) => {
			if (ready) dialog.enable_primary_action();
			else dialog.disable_primary_action();
			// @dokos
			dialog.set_btn_label(
				dialog.get_primary_btn(),
				options.composer ? __("Update Recipients") : __("Copy {0} addresses", [recipients])
			);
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
frappe.email_group_copy_addresses.write_to_list = async (
	frm,
	emails = null,
	dialog = null,
	existing_composer = null
) => {
	try {
		const args = { email_group: frm.doc.name, for_sending: true };
		if (emails !== null) {
			args.selected_emails = emails.join(", ");
		}
		const response = await frappe.xcall(
			"frappe.email.doctype.email_group.email_group.get_copy_addresses_data",
			args
		);
		const addresses = response.emails;
		if (!addresses.length) {
			frappe.show_alert({
				message:
					emails !== null && !emails.length
						? __("No email addresses selected")
						: __("No eligible email addresses"),
				indicator: "orange",
			});
			return;
		}
		// @dokos
		if (existing_composer) {
			await existing_composer.dialog.set_value("bcc", addresses);
			dialog?.hide();
			return existing_composer;
		}
		dialog?.hide();
		// @dokos
		const composer = new frappe.views.CommunicationComposer({
			doc: frm.doc,
			bcc: addresses,
			preferred_email_account: frm.doc.preferred_email_account,
			// @dokos
			recipient_group: {
				label: frm.doc.title || frm.doc.name,
				on_edit: () => frappe.email_group_copy_addresses.open(frm, { composer }),
			},
		});
		return composer;
	} catch (error) {
		frappe.show_alert({
			message: (typeof error === "string" ? error : error?.message) ||
				__("Could not load eligible email addresses.", null, "Email Group"),
			indicator: "red"
		});
	}
};
