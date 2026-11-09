// @dokos
frappe.email_group_source_email_fields = function (doctype, callback) {
	if (!doctype) {
		callback([]);
		return;
	}
	frappe.model.with_doctype(doctype, () => {
		const types = ["Data", "Small Text", "Text", "Code", "Read Only"];
		const fields = frappe.get_meta(doctype).fields
			.filter((field) => types.includes(field.fieldtype) && field.options === "Email")
			.map((field) => field.fieldname);
		callback(fields);
	});
};

// @dokos
frappe.ui.form.EmailGroupSourceQuickEntryForm = class extends frappe.ui.form.QuickEntryForm {
	// @dokos
	set_meta_and_mandatory_fields() {
		super.set_meta_and_mandatory_fields();
		const email_field = this.meta.fields.find((field) => field.fieldname === "generic_email_field");
		if (email_field && !this.docfields.some((field) => field.fieldname === email_field.fieldname)) {
			const index = this.docfields.findIndex((field) => field.fieldname === "selection_mode");
			this.docfields.splice(index + 1, 0, { ...email_field });
		}
	}

	// @dokos
	attach_doc_and_docfields(refresh) {
		super.attach_doc_and_docfields(refresh);
		const source_field = this.fields_dict.source_doctype;
		if (source_field) {
			source_field.df.change = () => this.update_source_defaults();
		}
		const discovery_field = this.fields_dict.contact_discovery;
		if (discovery_field) {
			discovery_field.df.change = () => {
				if (!this.setting_contact_discovery) this.contact_discovery_chosen = true;
			};
		}
		for (const field of this.fields_list) {
			if (!field.df?.description || !field.label_area || !frappe.ui.tooltip) continue;
			const description = __(field.df.description, null, field.df.parent);
			if (!field._source_help_tooltip) {
				field.label_area.setAttribute("tabindex", "0");
				field._source_help_tooltip = frappe.ui.tooltip(field.label_area, {
					text: description,
					text_align: "start",
				}).data("es-tooltip");
			} else {
				field._source_help_tooltip.set_text(description);
			}
			field.$wrapper.find(".help-box").attr("hidden", "hidden");
		}
	}

	// @dokos
	render_dialog() {
		super.render_dialog();
		this.update_email_fields(false);
	}

	// @dokos
	async update_source_defaults() {
		const doctype = this.doc.source_doctype;
		const current = this.get_value("contact_discovery");
		if (doctype && !this.contact_discovery_chosen && (!current || current === "None" || current === this.suggested_contact_discovery)) {
			this.suggested_contact_discovery = doctype === "Contact" ? "Contact" : "Dynamic Link";
			this.setting_contact_discovery = true;
			try {
				await this.set_value("contact_discovery", this.suggested_contact_discovery);
			} finally {
				this.setting_contact_discovery = false;
			}
		}
		await this.update_email_fields(true);
	}

	// @dokos
	async update_email_fields(doctype_changed) {
		const doctype = this.doc.source_doctype;
		const changed = doctype_changed && doctype !== this.email_field_doctype;
		const select_default = changed || this.email_field_doctype === undefined;
		this.email_field_doctype = doctype;
		if (changed) {
			await this.set_value("generic_email_field", "");
		}
		if (this.doc.source_doctype !== doctype) return;
		const current = this.get_value("generic_email_field");
		frappe.email_group_source_email_fields(doctype, (fields) => {
			if (this.doc.source_doctype !== doctype) return;
			this.set_df_property("generic_email_field", "options", ["", ...fields]);
			if (select_default && !current && !this.get_value("generic_email_field") && fields.length) {
				this.set_value("generic_email_field", fields[0]);
			}
		});
	}
};
