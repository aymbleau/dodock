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
		]);
		this.docfields = this.docfields.filter((field) => !legacy_fields.has(field.fieldname));
		if (!this.docfields.some((field) => field.fieldname === "membership_mode")) {
			const mode = this.meta.fields.find((field) => field.fieldname === "membership_mode");
			if (mode) this.docfields.push({ ...mode, hidden: 0, depends_on: null });
		}
		// @dokos
		const auto_update = this.meta.fields.find((field) => field.fieldname === "auto_update");
		if (auto_update) {
			this.docfields = this.docfields.filter((field) => field.fieldname !== "auto_update");
			this.docfields.push({
				...auto_update,
				hidden: 0,
				depends_on: "eval:doc.membership_mode === 'Dynamic'",
			});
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
		// @dokos
		const mode = this.fields_dict.membership_mode;
		const previous_change = mode.df.change;
		mode.df.change = (...args) => {
			previous_change?.(...args);
			this.update_daily_update_visibility();
			return this.set_default_daily_update();
		};
		this.update_daily_update_visibility();
		this.set_default_daily_update();
	}

	// @dokos
	update_daily_update_visibility() {
		const hidden = this.get_value("membership_mode") === "Dynamic" ? 0 : 1;
		this.set_df_property("auto_update", "hidden", hidden);
		this.refresh_dependency();
	}

	// @dokos
	set_default_daily_update() {
		if (this.get_value("membership_mode") !== "Dynamic" || this._daily_update_initialized) return;
		this._daily_update_initialized = true;
		return this.set_value("auto_update", 1);
	}

	// @dokos
	get_values(...args) {
		const values = super.get_values(...args);
		if (values && this.get_value("membership_mode") !== "Dynamic") values.auto_update = 0;
		return values;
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
			await frappe.model.with_doctype("Email Group Source");
			const meta = frappe.get_meta("Email Group Source");
			const fields = meta.fields.filter(
				(field) =>
					(field.reqd || field.allow_in_quick_entry) &&
					!field.read_only &&
					!field.is_virtual &&
					field.fieldtype !== "Tab Break",
			);
			if (
				!meta.quick_entry ||
				!fields.length ||
				fields.some((field) => field.fieldtype === "Table") ||
				frappe.create_routes?.["Email Group Source"]
			) {
				frappe.msgprint(__("The mailing list was created, but its source could not be opened."));
				return;
			}
			await frappe.new_doc(
				"Email Group Source",
				{ email_group: this.doc.name, responsible_user: this.doc.owner },
				(source_dialog) => {
					if (source_dialog instanceof frappe.ui.form.QuickEntryForm) {
						source_dialog.after_insert = () => {};
						source_dialog.skip_redirect_on_error = true;
					}
				},
			);
		} catch (error) {
			frappe.msgprint(__("The mailing list was created, but its source could not be opened."));
		}
	}
};
