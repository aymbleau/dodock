// @dokos
frappe.ui.form.EmailGroupQuickEntryForm = class extends frappe.ui.form.QuickEntryForm {
	// @dokos
	set_meta_and_mandatory_fields() {
		super.set_meta_and_mandatory_fields();
		this.docfields = this.docfields.map((field) => ({ ...field }));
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
		const list_name = this.docfields.find((field) => field.fieldname === "title");
		if (list_name) list_name.label = "List name";
		const list_type = this.docfields.find((field) => field.fieldname === "email_group_type");
		if (list_type) list_type.hidden = 1;
		const legal_basis = this.docfields.find((field) => field.fieldname === "default_legal_basis");
		if (legal_basis) {
			legal_basis.label = "Legal basis";
			legal_basis.description = "Suggested based on the list type; editable. Tracked for each member.";
			legal_basis.show_description_on_click = 0;
		}
		const membership_mode = this.docfields.find((field) => field.fieldname === "membership_mode");
		if (membership_mode) membership_mode.hidden = 1;

		const route_options = frappe.route_options || {};
		if (this.doc?.__islocal) {
			if (!Object.hasOwn(route_options, "email_group_type")) this.doc.email_group_type = "Marketing";
			if (!Object.hasOwn(route_options, "default_legal_basis")) {
				this.doc.default_legal_basis =
					this.get_legal_basis_for_type(this.doc.email_group_type) || "Consent (Opt-In)";
			}
			if (!Object.hasOwn(route_options, "membership_mode")) this.doc.membership_mode = "Static";
		}

		const type_index = this.docfields.findIndex((field) => field.fieldname === "email_group_type");
		if (type_index >= 0) {
			this.docfields.splice(type_index, 0, {
				fieldname: "email_group_type_choices",
				fieldtype: "HTML",
				label: "",
			});
		}
		const mode_index = this.docfields.findIndex((field) => field.fieldname === "membership_mode");
		if (mode_index >= 0) {
			this.docfields.splice(mode_index, 0, {
				fieldname: "membership_mode_choices",
				fieldtype: "HTML",
				label: "",
			});
		}
	}

	// @dokos
	get_title() {
		return __("New mailing list");
	}

	// @dokos
	render_dialog() {
		super.render_dialog();
		this.$wrapper?.get?.(0)?.classList.add("email-group-quick-entry");
		this.modal_body?.get?.(0)?.classList.add("email-group-quick-entry");
		const list_name = this.fields_dict.title;
		if (list_name) {
			list_name.df.label = "List name";
			list_name.set_label?.("List name");
		}
		const legal_basis = this.fields_dict.default_legal_basis;
		if (legal_basis) {
			legal_basis.df.label = "Legal basis";
			legal_basis.df.description = "Suggested based on the list type; editable. Tracked for each member.";
			legal_basis.df.show_description_on_click = 0;
			legal_basis.set_label?.("Legal basis");
			legal_basis.set_description?.(legal_basis.df.description);
			const info_icon = legal_basis.$wrapper?.get?.(0)?.querySelector(".help");
			if (info_icon) info_icon.hidden = true;
		}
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
		for (const fieldname of ["email_group_type", "membership_mode"]) {
			this.fields_dict[fieldname]?.$wrapper?.get?.(0)?.classList.add("email-group-hidden-control");
		}
		const list_type_value = this.doc?.email_group_type || this.get_value("email_group_type");
		if (list_type_value) {
			this.fields_dict.email_group_type?.set_input?.(list_type_value);
			this.doc.email_group_type = list_type_value;
		}
		const membership_mode_value = this.doc?.membership_mode || this.get_value("membership_mode");
		if (membership_mode_value) {
			this.fields_dict.membership_mode?.set_input?.(membership_mode_value);
			this.doc.membership_mode = membership_mode_value;
		}
		// @dokos
		const mode = this.fields_dict.membership_mode;
		const previous_change = mode.df.change;
		mode.df.change = (...args) => {
			previous_change?.(...args);
			this.update_daily_update_visibility();
			return this.set_default_daily_update();
		};
		this.fields_dict.auto_update?.$wrapper?.get?.(0)?.classList.add("email-group-hidden-control");
		this.render_choice_cards("email_group_type", "email_group_type_choices", "Type", [
			{
				value: "Marketing",
				label: "Commercial communication",
				description:
					"Newsletters, invitations, and announcements. Every email includes an unsubscribe link.",
			},
			{
				value: "Service",
				label: "Service information",
				description: "Maintenance, contract updates, and billing. No unsubscribe link is included.",
			},
		]);
		this.render_choice_cards(
			"membership_mode",
			"membership_mode_choices",
			"Update mode",
			[
				{
					value: "Static",
					label: "Static",
					description: "Changes only when you add or remove members.",
				},
				{
					value: "Dynamic",
					label: "Dynamic",
					description: "Recalculated once a day using your criteria.",
				},
			],
			"Can be changed in list settings."
		);
		const route_options = frappe.route_options || {};
		if (this.doc?.__islocal && !Object.hasOwn(route_options, "default_legal_basis")) {
			this.update_default_legal_basis(list_type_value);
		}
		this.update_daily_update_visibility();
		this.set_default_daily_update();
		this.set_secondary_action?.(() => this.hide());
		this.set_secondary_action_label?.(__("Cancel"));
		const secondary_button = this.get_secondary_btn?.()?.get?.(0);
		if (secondary_button) {
			secondary_button.setAttribute("data-variant", "outline");
			secondary_button.classList.add("mailing-list-secondary-action");
		}
		const primary_button = this.get_primary_btn?.();
		if (primary_button) {
			this.set_btn_label(primary_button, __("Create list"));
			primary_button.get(0)?.classList.add("mailing-list-primary-action");
		}
	}

	// @dokos
	render_choice_cards(fieldname, html_fieldname, group_label, choices, helper_text) {
		const field = this.fields_dict[html_fieldname];
		const container = field?.$wrapper?.get?.(0);
		if (!container) return;

		const fieldset = document.createElement("fieldset");
		fieldset.className = `mailing-list-choice-group mailing-list-choice-group--${fieldname.replaceAll("_", "-")}`;
		const legend = document.createElement("legend");
		legend.className = "mailing-list-choice-group__label";
		legend.textContent = __(group_label);
		fieldset.append(legend);

		const choices_grid = document.createElement("div");
		choices_grid.className = "mailing-list-choice-grid";
		for (const [index, choice] of choices.entries()) {
			const choice_label = document.createElement("label");
			choice_label.className = "mailing-list-choice";
			const radio = document.createElement("input");
			radio.type = "radio";
			radio.name = `${fieldname}_choice`;
			radio.value = choice.value;
			radio.checked = this.get_value(fieldname) === choice.value;
			choice_label.classList.toggle("is-selected", radio.checked);

			const content = document.createElement("span");
			content.className = "mailing-list-choice__content";
			const title = document.createElement("span");
			title.className = "mailing-list-choice__title";
			title.id = `${fieldname}_choice_${index}_title`;
			title.textContent = __(choice.label);
			const description = document.createElement("span");
			description.className = "mailing-list-choice__description";
			description.id = `${fieldname}_choice_${index}_description`;
			description.textContent = __(choice.description);
			radio.setAttribute("aria-labelledby", title.id);
			radio.setAttribute("aria-describedby", description.id);
			content.append(title, description);
			choice_label.append(radio, content);
			choices_grid.append(choice_label);

			radio.addEventListener("change", () => {
				if (!radio.checked) return;
				for (const option of choices_grid.querySelectorAll(".mailing-list-choice")) {
					option.classList.toggle("is-selected", option.contains(radio));
				}
				const value_update = this.set_value(fieldname, choice.value);
				if (fieldname === "email_group_type") {
					Promise.resolve(value_update).then(() => this.update_default_legal_basis(choice.value));
				}
			});
		}
		fieldset.append(choices_grid);
		container.replaceChildren(fieldset);

		if (helper_text) {
			const helper = document.createElement("p");
			helper.className = "mailing-list-choice-group__help";
			helper.textContent = __(helper_text);
			container.append(helper);
		}
	}

	// @dokos
	get_legal_basis_for_type(list_type) {
		return {
			Service: "Contractual Necessity",
			Marketing: "Consent (Opt-In)",
		}[list_type];
	}

	// @dokos
	update_default_legal_basis(list_type = this.get_value("email_group_type")) {
		const legal_basis = this.get_legal_basis_for_type(list_type);
		if (!legal_basis) return;
		this.fields_dict.default_legal_basis?.set_input?.(legal_basis);
		if (this.doc) this.doc.default_legal_basis = legal_basis;
		return this.set_value("default_legal_basis", legal_basis);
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
		if (values) {
			for (const fieldname of ["email_group_type", "membership_mode"]) {
				const choices = this.fields_dict[`${fieldname}_choices`]?.$wrapper?.get?.(0);
				const selected = choices?.querySelector(`input[name="${fieldname}_choice"]:checked`)?.value;
				if (selected) values[fieldname] = selected;
			}
			if (values.membership_mode !== "Dynamic") values.auto_update = 0;
		}
		return values;
	}

	// @dokos
	open_form_if_not_list() {
		return frappe.set_route("Form", "Email Group", this.doc.name);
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
			await frappe.set_route("Form", "Email Group", this.doc.name);
			await new Promise((resolve) => setTimeout(resolve, 0));
			if (!frappe.model.can_create("Email Group Source")) {
				frappe.show_alert({ message: __("The mailing list was created. You do not have permission to add a source.", null, "Email Group"), indicator: "orange" });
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
				frappe.show_alert({ message: __("The mailing list was created, but its source could not be opened.", null, "Email Group"), indicator: "orange" });
				return;
			}
			await frappe.new_doc(
				"Email Group Source",
				{ email_group: this.doc.name, responsible_user: this.doc.owner },
				(source_dialog) => {
					if (source_dialog instanceof frappe.ui.form.QuickEntryForm) {
						source_dialog.after_insert = () => source_dialog.open_form_if_not_list();
						source_dialog.skip_redirect_on_error = true;
					}
				},
			);
		} catch (error) {
			frappe.show_alert({ message: __("The mailing list was created, but its source could not be opened.", null, "Email Group"), indicator: "orange" });
		}
	}
};
