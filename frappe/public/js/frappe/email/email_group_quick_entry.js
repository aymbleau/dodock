frappe.ui.form.EmailGroupQuickEntryForm = class extends frappe.ui.form.QuickEntryForm {
	render_dialog() {
		super.render_dialog();

		const options = {
			email_group_type: "Service\nMarketing",
			default_legal_basis: "Consent (Opt-In)\nLegitimate Interest\nContractual Necessity",
		};

		for (const [fieldname, values] of Object.entries(options)) {
			const field = this.fields_dict[fieldname];
			field.df.options = values;
			field.set_options();
		}
	}
};
