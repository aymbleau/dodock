// @dokos
frappe.ui.form.EmailGroupQuickEntryForm = class extends frappe.ui.form.QuickEntryForm {
	// @dokos
	set_meta_and_mandatory_fields() {
		super.set_meta_and_mandatory_fields();
		const legacy_fields = new Set([
			"import_doctype",
			"import_filters",
			"import_filters_display",
			"import_source",
			"import_sources_display",
			"auto_update",
		]);
		this.docfields = this.docfields.filter((field) => !legacy_fields.has(field.fieldname));
		if (!this.docfields.some((field) => field.fieldname === "membership_mode")) {
			const mode = this.meta.fields.find((field) => field.fieldname === "membership_mode");
			if (mode) this.docfields.push({ ...mode, hidden: 0, depends_on: null });
		}
	}

	// @dokos
	render_dialog() {
		super.render_dialog();
		const options = {
			email_group_type: "Service\nMarketing",
			default_legal_basis: "Consent (Opt-In)\nLegitimate Interest\nContractual Necessity",
		};
		for (const [fieldname, values] of Object.entries(options)) {
			const field = this.fields_dict[fieldname];
			// @dokos
			field.df.context = "Email Group";
			field.df.options = values;
			field.set_options();
		}
	}

	// @dokos
	async process_after_insert(response) {
		if (response.message.membership_mode !== "Dynamic") {
			super.process_after_insert(response);
			return;
		}

		frappe.model.clear_doc(this.doc.doctype, this.doc.name);
		this.doc = response.message;
		try {
			if (this.script_manager?.has_handler("after_save")) {
				await this.script_manager.trigger("after_save");
			}
			if (frappe._from_link) {
				await frappe.ui.form.update_calling_link(this.doc);
			} else if (this.after_insert) {
				await this.after_insert(this.doc);
			}
			await new Promise((resolve) => setTimeout(resolve, 0));
			if (!frappe.model.can_create("Email Group Source")) {
				frappe.msgprint(__("The mailing list was created. You do not have permission to add a source."));
				return;
			}
			await frappe.new_doc("Email Group Source", {
				email_group: this.doc.name,
				responsible_user: this.doc.owner,
			});
		} catch (error) {
			frappe.msgprint(__("The mailing list was created, but its source could not be opened."));
		}
	}
};
