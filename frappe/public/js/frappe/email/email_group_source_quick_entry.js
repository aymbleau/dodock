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
		// @dokos
		const source_index = this.docfields.findIndex((field) => field.fieldname === "source_doctype");
		this.docfields.splice(source_index + 1, 0, {
			fieldname: "source_filter_selector",
			fieldtype: "HTML",
			label: __("Filters"),
		});
	}

	// @dokos
	attach_doc_and_docfields(refresh) {
		super.attach_doc_and_docfields(refresh);
		const source_field = this.fields_dict.source_doctype;
		if (source_field) {
			source_field.get_query = () => ({
				query: "frappe.email.doctype.email_group.email_group_resolver.search_eligible_doctypes",
			});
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
		this.render_source_filters();
	}

	// @dokos
	render_source_filters() {
		const doctype = this.doc.source_doctype;
		const wrapper = this.fields_dict.source_filter_selector.$wrapper.empty();
		this.source_filter_group = null;
		this.source_filter_doctype = doctype;
		if (!doctype) return;
		this.get_primary_btn().prop("disabled", true);
		frappe.model.with_doctype(doctype, () => {
			if (this.source_filter_doctype !== doctype) return;
			this.source_filter_group = new frappe.ui.FilterGroup({ parent: wrapper, doctype });
			this.source_filter_group.wrapper.find(".apply-filters").hide();
			if (!this.source_filters_initialized && this.doc.filters) {
				try {
					const saved = JSON.parse(this.doc.filters);
					const filters = Array.isArray(saved)
						? saved.map((filter) => filter.length === 3 ? [doctype, ...filter] : filter)
						: Object.entries(saved).map(([field, value]) => [doctype, field, ...(Array.isArray(value) ? value : ["=", value])]);
					this.source_filter_group.add_filters_to_filter_group(filters);
				} catch {
					frappe.show_alert({ message: __("The saved filters could not be loaded.", null, "Email Group Source"), indicator: "red" });
					return;
				}
			}
			this.source_filters_initialized = true;
			this.get_primary_btn().prop("disabled", false);
		});
	}

	// @dokos
	get_values(...args) {
		const values = super.get_values(...args);
		if (values && this.source_filter_group) {
			values.filters = JSON.stringify(this.source_filter_group.get_filters());
		}
		return values;
	}

	// @dokos
	open_form_if_not_list() {
		if (cur_frm?.doctype === "Email Group" && cur_frm.docname === this.doc.email_group) {
			return cur_frm.reload_doc();
		}
		return frappe.set_route("Form", "Email Group", this.doc.email_group);
	}

	// @dokos
	async update_source_defaults() {
		const doctype = this.doc.source_doctype;
		if (doctype !== this.source_filter_doctype) this.render_source_filters();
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
