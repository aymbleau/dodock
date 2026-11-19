// Copyright (c) 2026, Dokos SAS and contributors
// License: MIT. See LICENSE

import { createApp } from "vue";

// @dokos
export default class AddMembersDialog {
	constructor({
		email_group,
		list_title,
		member_count,
		customer_source,
		extra_sources = [],
		component,
		create_contact,
		on_added,
		initial_tab
	}) {
		Object.assign(this, {
			email_group,
			list_title,
			member_count,
			customer_source,
			extra_sources,
			component,
			create_contact,
			on_added
		});
		this.tab = initial_tab || (customer_source ? "group" : "filter");
		this.version = 0;
	}

	show() {
		this.dialog = new frappe.ui.Dialog({
			title: __("Add members", null, "Email Group"),
			size: "large",
			fields: [
				{ fieldname: "tabs", fieldtype: "HTML" },
				{
					fieldname: "source_group",
					label: __("Customer Group"),
					fieldtype: "Link",
					options: this.customer_source?.doctype,
					only_select: 1,
					change: () => this.source_changed()
				},
				{
					fieldname: "include_children",
					label: __("Include child groups", null, "Email Group"),
					fieldtype: "Check",
					default: 1,
					change: () => this.source_changed()
				},
				{
					fieldname: "source_doctype",
					label: __("Document Type"),
					fieldtype: "Link",
					options: "DocType",
					only_select: 1,
					get_query: () => ({
						query:
							"frappe.email.doctype.email_group.email_group_resolver.search_eligible_doctypes"
					}),
					change: () => this.render_filters()
				},
				{ fieldname: "filters", fieldtype: "HTML" },
				{
					fieldname: "source_email_group",
					label: __("Source mailing list"),
					fieldtype: "Link",
					options: "Email Group",
					only_select: 1,
					get_query: () => ({ filters: { name: ["!=", this.email_group] } }),
					change: () => this.invalidate()
				},
				{
					fieldname: "keep_updated",
					label: __("Keep this mailing list up to date automatically"),
					fieldtype: "Check",
					change: () => this.source_changed()
				},
				{ fieldname: "email_list", label: __("Email Addresses"), fieldtype: "Text" },
				{
					fieldname: "legal_basis",
					label: __("Legal Basis"),
					fieldtype: "Select",
					options: "\nConsent (Opt-In)\nLegitimate Interest\nContractual Necessity",
					description: __("Leave blank to use the mailing list's default legal basis.")
				},
				{ fieldname: "preview", fieldtype: "HTML" }
			],
			primary_action_label: __("Preview"),
			primary_action: () => this.run()
		});
		this.dialog.$wrapper.addClass("email-group-add-dialog");
		const subtitle = document.createElement("div");
		subtitle.className = "email-group-add-dialog__subtitle";
		subtitle.textContent = `${this.list_title || this.email_group} · ${__("{0} active members", [this.member_count || 0])}`;
		this.dialog.$wrapper.find(".modal-title")[0].append(subtitle);
		this.dialog.onhide = () => {
			this.version++;
			clearTimeout(this.preview_timer);
			this.clear_preview();
		};
		this.render_tabs();
		this.select_tab(this.tab);
		this.dialog.show();
		return this.dialog;
	}

	render_tabs() {
		const container = this.dialog.fields_dict.tabs.$wrapper[0];
		const group = document.createElement("div");
		group.className = "email-group-add-tabs";
		group.setAttribute("role", "group");
		group.setAttribute("aria-label", __("Add members", null, "Email Group"));
		for (const [key, label, disabled] of [
			["group", __("Customer Group"), !this.customer_source],
			["filter", __("Filter"), false],
			["csv", __("CSV File"), true],
			["manual", __("Enter addresses", null, "Email Group"), false],
			["mailing_list", __("Mailing List"), false],
			...this.extra_sources.map(source => [`source:${source.key}`, __(source.label), false])
		]) {
			const button = document.createElement("button");
			button.type = "button";
			button.className = "es-button";
			button.textContent = label;
			button.dataset.tab = key;
			button.disabled = disabled;
			if (key === "csv") button.title = __("Coming soon");
			button.addEventListener("click", () => this.select_tab(key));
			group.append(button);
		}
		container.append(group);
	}

	select_tab(tab) {
		const previous_tab = this.tab;
		this.tab = tab;
		this.invalidate();
		this.dialog.$wrapper?.attr("data-source-tab", tab);
		const source = this.extra_sources.find(item => `source:${item.key}` === tab);
		if (source) {
			this.dialog.set_value("source_group", "");
			this.dialog.set_df_property("source_group", "options", source.doctype);
			this.dialog.set_df_property("source_group", "label", __(source.label));
		} else if (tab === "group") {
			if (previous_tab?.startsWith("source:")) this.dialog.set_value("source_group", "");
			this.dialog.set_df_property("source_group", "options", this.customer_source?.doctype);
			this.dialog.set_df_property("source_group", "label", __("Customer Group"));
		}
		for (const button of this.dialog.fields_dict.tabs.$wrapper[0].querySelectorAll("button")) {
			button.setAttribute("aria-pressed", String(button.dataset.tab === tab));
			button.dataset.variant = "ghost";
		}
		for (const [field, visible] of Object.entries({
			source_group: tab === "group" || Boolean(source),
			include_children:
				tab === "group"
					? this.customer_source?.include_children
					: source?.include_children,
			source_doctype: tab === "filter",
			filters: tab === "filter",
			source_email_group: tab === "mailing_list",
			keep_updated: tab === "group" || tab === "filter",
			email_list: tab === "manual",
			legal_basis: tab === "manual"
		}))
			this.dialog.set_df_property(field, "hidden", visible ? 0 : 1);
		this.dialog.set_primary_action(tab === "manual" ? __("Add") : __("Preview"), () =>
			this.run()
		);
		if (tab === "group" && this.dialog.get_value?.("source_group")) this.schedule_group_preview();
	}

	invalidate() {
		clearTimeout(this.preview_timer);
		this.version++;
		this.clear_preview();
		this.dialog?.footer.show();
		this.dialog?.get_primary_btn().removeClass("hide");
	}

	source_changed() {
		this.invalidate();
		if (this.tab === "group" && this.dialog?.get_value("source_group")) {
			this.schedule_group_preview();
		}
	}

	schedule_group_preview() {
		clearTimeout(this.preview_timer);
		this.preview_timer = setTimeout(() => {
			if (this.tab === "group" && this.dialog?.get_value("source_group")) this.run();
		}, 250);
	}

	clear_preview() {
		if (this.vm && this.preview_tab === "group") {
			this.group_selection_mode = this.vm.selection_mode;
			this.group_allow_generic_fallback = this.vm.allow_generic_fallback;
		}
		this.app?.unmount();
		this.app = null;
		this.vm = null;
	}

	render_filters() {
		const doctype = this.dialog.get_value("source_doctype");
		if (doctype === this.filter_doctype) return;
		this.invalidate();
		this.filter_doctype = doctype;
		this.filter_version = (this.filter_version || 0) + 1;
		const version = this.filter_version;
		this.filter_group = null;
		const wrapper = this.dialog.fields_dict.filters.$wrapper;
		wrapper.off(".emailGroupFilters").empty();
		if (!doctype) return;
		frappe.model.with_doctype(doctype, () => {
			if (version !== this.filter_version) return;
			this.filter_group = new frappe.ui.FilterGroup({
				parent: wrapper,
				doctype,
				on_change: () => this.invalidate(),
				field_option: option => this.filter_field_option(doctype, option)
			});
			this.filter_group.wrapper.find(".apply-filters").hide();
			wrapper.on("change.emailGroupFilters input.emailGroupFilters", () => this.invalidate());
			wrapper.on("click.emailGroupFilters", ".add-filter, .remove-filter, .clear-filters", () => this.invalidate());
		});
	}

	filter_field_option(doctype, option) {
		if (doctype !== "Contact" || option.doctype !== "Contact Email") return {};
		const labels = {
			email_id: __("Email address", null, "Email Group"),
			is_primary: __("Primary email address", null, "Email Group")
		};
		const label = labels[option.fieldname];
		return label ? { label, selected_label: label } : {};
	}

	async run() {
		const values = this.dialog.get_values();
		if (!values) return;
		const version = ++this.version;
		this.dialog.get_primary_btn().prop("disabled", true);
		try {
			if (this.tab === "manual") {
				if (!values.email_list?.trim())
					return frappe.msgprint(__("Enter email addresses."));
				await frappe.xcall(
					"frappe.email.doctype.email_group.email_group.add_subscribers",
					{
						name: this.email_group,
						email_list: values.email_list,
						legal_basis: values.legal_basis
					}
				);
				this.dialog.hide();
				this.on_added?.();
				return;
			}
			const selection = await this.get_selection(values);
			if (version !== this.version) return;
			if (!selection) return;
			if (!selection.names.length)
				return frappe.msgprint(__("No document matches these filters."));
			this.show_preview(
				selection,
				["group", "filter"].includes(this.tab) && Boolean(values.keep_updated)
			);
		} catch (error) {
			frappe.show_alert({
				message: error.message || __("Unable to load the candidates.", null, "Email Group"),
				indicator: "red"
			});
		} finally {
			this.dialog.get_primary_btn().prop("disabled", false);
		}
	}

	async get_selection(values) {
		let doctype, filters;
		if (this.tab === "mailing_list") {
			if (!values.source_email_group) {
				frappe.msgprint(__("Select a source mailing list."));
				return null;
			}
			doctype = "Email Group Member";
			const names = await frappe.xcall(
				"frappe.email.doctype.email_group.email_group_resolver.get_matching_document_names",
				{
					email_group: this.email_group,
					doctype,
					source_email_group: values.source_email_group
				}
			);
			return { doctype, names, source_email_group: values.source_email_group };
		}
		const source = this.extra_sources.find(item => `source:${item.key}` === this.tab);
		if (source) {
			if (!values.source_group) {
				frappe.msgprint(__("Select a source."));
				return null;
			}
			const result = await frappe.xcall(source.method, {
				group: values.source_group,
				include_children: Boolean(values.include_children)
			});
			return { doctype: source.reference_doctype, names: result.docnames || [] };
		}
		if (this.tab === "group") {
			if (!values.source_group) {
				frappe.msgprint(__("Select a customer group."));
				return null;
			}
			doctype = this.customer_source.reference_doctype;
			filters = [
				[
					doctype,
					"customer_group",
					values.include_children ? "descendants of (inclusive)" : "=",
					values.source_group
				]
			];
		} else {
			doctype = values.source_doctype;
			if (!doctype) {
				frappe.msgprint(__("Select a document type."));
				return null;
			}
			filters = this.filter_group?.get_filters() || [];
		}
		const names = await frappe.xcall(
			"frappe.email.doctype.email_group.email_group_resolver.get_matching_document_names",
			{ email_group: this.email_group, doctype, filters }
		);
		return { doctype, filters, names };
	}

	show_preview({ doctype, filters, names, source_email_group }, keep_updated) {
		this.clear_preview();
		this.app = createApp(this.component, {
			embedded: true,
			show_generic_fallback: this.tab === "group",
			doctype,
			docnames: names,
			filter_context: filters ? { doctype, filters } : null,
			source_email_group,
			keep_updated,
			selection_read_only: keep_updated,
			preselect_admissible: true,
			can_create_contact: frappe.model.can_create("Contact"),
			on_create_contact: this.create_contact,
			on_complete_record: ({ target }) => {
				this.dialog.hide();
				frappe.set_route("Form", target.doctype, target.name);
			},
			on_added: () => this.on_added?.(),
			on_close: () => this.dialog.hide()
		});
		this.app.config.globalProperties.__ = window.__;
		this.app.config.globalProperties.frappe = window.frappe;
		const vm = this.app.mount(this.dialog.fields_dict.preview.$wrapper[0]);
		this.vm = vm;
		this.preview_tab = this.tab;
		if (this.tab === "group") {
			if (this.group_selection_mode) vm.selection_mode = this.group_selection_mode;
			if (this.group_allow_generic_fallback !== undefined) vm.allow_generic_fallback = this.group_allow_generic_fallback;
		}
		this.dialog.footer.hide();
		vm.load_preview(this.email_group);
	}
}
