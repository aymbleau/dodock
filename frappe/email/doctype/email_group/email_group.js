// Copyright (c) 2016, Frappe Technologies and contributors
// For license information, please see license.txt

frappe.ui.form.on("Email Group", {
	// @dokos
	onload(frm) {
		return set_default_daily_update(frm);
	},

	// @dokos
	membership_mode(frm) {
		render_email_group_choices(frm);
		if (!frm.is_new()) {
			setup_email_group_sidebar(frm);
			update_dynamic_sources_button(frm);
		}
		return set_default_daily_update(frm);
	},

	// @dokos
	email_group_type(frm) {
		render_email_group_choices(frm);
		if (!frm.is_new()) setup_email_group_sidebar(frm);
	},

	// @dokos
	default_legal_basis(frm) {
		if (!frm.is_new()) setup_email_group_sidebar(frm);
	},

	// @dokos
	auto_update(frm) {
		render_email_group_choices(frm);
	},

	// @dokos
	daily_sync_time(frm) {
		render_email_group_choices(frm);
	},

	// @dokos
	validate(frm) {
		if (frm.is_new() && frm.doc.membership_mode !== "Dynamic" && frm.doc.auto_update) {
			frm._daily_update_before_static_save = frm.doc.auto_update;
			return frm.set_value("auto_update", 0);
		}
	},

	refresh: function (frm) {
		// @dokos
		frm.fields_dict.auto_update_section.df.depends_on = "eval:doc.membership_mode === 'Dynamic'";
		frm.layout.refresh_dependency();
		const types = ["Service", "Marketing"];
		const def_legal_basis = [
			"Consent (Opt-In)",
			"Legitimate Interest",
			"Contractual Necessity",
		];

		if (frm.doc.email_group_type === "Legacy") {
			types.push("Legacy");
			def_legal_basis.push("Legacy - Undocumented");
		}

		frm.set_df_property("email_group_type", "options", types.join("\n"));
		frm.set_df_property("default_legal_basis", "options", def_legal_basis.join("\n"));
		// @dokos
		render_email_group_choices(frm);

		if (!frm.is_new()) {
			// @dokos
			setup_email_group_dashboard(frm, frm.fields_dict.member_dashboard.$wrapper);
			setup_email_group_sources(frm);
			// @dokos
			setup_email_group_synchronization_rules(frm);
			setup_email_group_sidebar(frm);
			setup_email_group_title_badges(frm);
			frm.add_custom_button(__("Add Members", null, "Email Group"), () => open_add_members_dialog(frm));
			frm._email_group_sources_ready = setup_email_group_add_from_sources(frm);
			frm.add_custom_button(
				__("Copy Addresses"),
				() => open_copy_addresses_dialog(frm),
				__("Action"),
			);
			// @dokos
			update_dynamic_sources_button(frm);
			// @dokos
			frm.add_custom_button(
				__("Preview Dynamic Sources"),
				() => open_dynamic_sources_preview(frm),
				__("Action"),
			);

			// @dokos
			if (frm.doc.membership_mode === "Dynamic" && frm.perm[0]?.write) {
				frm.add_custom_button(
					__("Synchronize Now"),
					function () {
						if (frm.is_dirty()) {
							frappe.msgprint(__("Save the mailing list before synchronizing.", null, "Email Group"));
							return;
						}
						frm.fields_dict.synchronization_dashboard.tab.set_active();
						if (frm._email_group_run_sync) frm._email_group_run_sync();
						else frappe.msgprint(__("Synchronization controls are still loading. Please try again."));
					},
				);
			}
			frm.add_custom_button(__("Write to List"), () => write_to_list(frm));
		} else {
			frm._email_group_dashboard_mount_id = (frm._email_group_dashboard_mount_id || 0) + 1;
			frm._email_group_member_app?.unmount();
			frm._email_group_member_app = null;
			frm._email_group_sync_dashboard?.app.unmount();
			frm._email_group_sync_dashboard = null;
			frm._email_group_run_sync = null;
			frm._email_group_sources_app?.unmount();
			frm._email_group_sources_app = null;
		}

		// @dokos
		if (frm.doc.auto_update) {
			frm.set_df_property(
				"auto_update",
				"description",
				__("Daily synchronization runs at {0} in the site time zone.", [
					frm.doc.daily_sync_time || "06:00",
				]),
			);
			// @dokos
			frm.set_intro(__("Auto-update is enabled for configured dynamic sources."), "blue");
		}

		frm.trigger("preview_welcome_url");
	},

	welcome_url(frm) {
		frm.trigger("preview_welcome_url");
	},

	add_query_parameters: function (frm) {
		frm.trigger("preview_welcome_url");
	},

	preview_welcome_url: function (frm) {
		if (frm.doc.add_query_parameters && frm.doc.welcome_url) {
			frm.call("preview_welcome_url", { email: "mail@example.org" }).then((r) => {
				frm.set_df_property(
					"add_query_parameters",
					"description",
					`${__("Preview:")} ${r.message}`,
				);
			});
		} else {
			frm.set_df_property("add_query_parameters", "description", "");
		}
	},
});

// @dokos
function update_dynamic_sources_button(frm) {
	const label = __("Manage Dynamic Sources");
	const group = __("Action");
	if (frm.doc.membership_mode !== "Dynamic") {
		if (frm.custom_buttons?.[label]) frm.remove_custom_button(label, group);
		return;
	}
	if (!frm.custom_buttons?.[label]) {
		frm.add_custom_button(
			label,
			() => frappe.set_route("List", "Email Group Source", { email_group: frm.doc.name }),
			group,
		);
	}
}

// @dokos
function render_email_group_choices(frm) {
	const dynamic_description = frm.doc.membership_mode !== "Dynamic"
		? __("Updated from configured sources.", null, "Email Group")
		: frm.doc.auto_update
			? __("Updated daily at {0} in the site time zone.", [
				frappe.datetime.str_to_user(frm.doc.daily_sync_time || "06:00:00", true),
			], "Email Group")
			: __("Updated manually from configured sources.", null, "Email Group");
	const groups = [
		{
			field: "email_group_type",
			container: "list_type_choices",
			legend: __("List Nature", null, "Email Group"),
			description: __("Determines whether messages include an unsubscribe link.", null, "Email Group"),
			choices: [
				[
					"Marketing",
					__("Marketing Communication", null, "Email Group"),
					__("An unsubscribe link is added to each message.", null, "Email Group")
				],
				["Service", __("Service Information", null, "Email Group"), __("Messages necessary for the service.", null, "Email Group")]
			]
		},
		{
			field: "membership_mode",
			container: "membership_mode_choices",
			legend: __("Update"),
			description: __("Sources and criteria for members.", null, "Email Group"),
			choices: [
				["Static", __("Static"), __("Changed only by manual additions and removals.", null, "Email Group")],
				["Dynamic", __("Dynamic"), dynamic_description]
			]
		}
	];

	for (const group of groups) {
		const control = frm.fields_dict[group.field];
		const container = frm.fields_dict[group.container]?.$wrapper?.[0];
		if (!control || !container) continue;
		const natureLocked = group.field === "email_group_type" && frm.doc.__onload?.nature_locked;
		const showNative =
			group.field === "email_group_type" && frm.doc.email_group_type === "Legacy";
		control.$wrapper[0].classList.toggle("email-group-native-choice-hidden", !showNative);
		if (group.field === "email_group_type") frm.set_df_property(group.field, "read_only", Boolean(natureLocked));
		container.replaceChildren();
		if (showNative) {
			if (natureLocked) {
				const explanation = document.createElement("p");
				explanation.className = "text-muted";
				explanation.textContent = __("The list nature is locked because the list has been used for an email.", null, "Email Group");
				container.append(explanation);
			}
			continue;
		}

		const fieldset = document.createElement("fieldset");
		fieldset.className = "email-group-choices";
		const legend = document.createElement("legend");
		legend.textContent = group.legend;
		const description = document.createElement("p");
		description.className = "text-muted";
		description.textContent = natureLocked
			? __("The list nature is locked because the list has been used for an email.", null, "Email Group")
			: group.description;
		const choices = document.createElement("div");
		choices.className = "email-group-choices__options";
		for (const [value, label, detail] of group.choices) {
			const card = document.createElement("label");
			card.className = "email-group-choices__option";
			const input = document.createElement("input");
			input.type = "radio";
			input.name = `email-group-${group.field}`;
			input.value = value;
			input.checked = frm.doc[group.field] === value;
			input.disabled = control.get_status() !== "Write";
			input.addEventListener("change", () => {
				frm.set_value(group.field, value).then(() => {
					container.querySelector(`input[value="${value}"]`)?.focus();
				});
			});
			const text = document.createElement("span");
			const title = document.createElement("strong");
			title.textContent = label;
			const hint = document.createElement("span");
			hint.className = "text-muted";
			hint.textContent = detail;
			text.append(title, hint);
			card.append(input, text);
			choices.append(card);
		}
		fieldset.append(legend, description, choices);
		container.append(fieldset);
	}
}

// @dokos
function set_default_daily_update(frm) {
	if (!frm.is_new() || frm.doc.membership_mode !== "Dynamic") return;
	if (frm._daily_update_before_static_save !== undefined) {
		const choice = frm._daily_update_before_static_save;
		delete frm._daily_update_before_static_save;
		return frm.set_value("auto_update", choice);
	}
	if (frm._daily_update_initialized) return;
	frm._daily_update_initialized = true;
	return frm.set_value("auto_update", 1);
}

// @dokos
async function setup_email_group_dashboard(frm, container) {
	clearTimeout(frm._email_group_sync_timer);
	frm._email_group_run_sync = null;
	const docname = frm.doc.name;
	const dashboard = container[0];
	// @dokos
	if (frm._email_group_member_filters?.popover) {
		frm._email_group_member_filters.popover.opts.on_close = null;
		frm._email_group_member_filters.popover.destroy();
	}
	frm._email_group_member_filters = null;
	frm._email_group_member_app?.unmount();
	frm._email_group_member_app = null;
	frm._email_group_sync_dashboard?.app.unmount();
	frm._email_group_sync_dashboard = null;
	const mountId = (frm._email_group_dashboard_mount_id || 0) + 1;
	frm._email_group_dashboard_mount_id = mountId;
	try {
		await frappe.require("email_group_dashboard.bundle.js");
	} catch (error) {
		frappe.show_alert({
			message: __("Could not load mailing list dashboard.", null, "Email Group"),
			indicator: "red",
		});
		return;
	}
	if (
		frm._email_group_dashboard_mount_id !== mountId ||
		!document.body.contains(dashboard) ||
		frm.doc.name !== docname
	)
		return;
	frm._email_group_member_app = frappe.email_group_dashboard.mount(container[0], {
		hasCustomerGroup: Boolean(frm.__email_group_has_customer_group),
		// @dokos
		canWrite: Boolean(frm.perm[0]?.write),
	});
	frappe.email_group_dashboard.setup(frm, container, {
		openAddFromDialog: () => open_add_members_dialog(frm, "filter"),
		// @dokos
		openManualAdd: () => open_add_members_dialog(frm, "manual"),
		openCsvImportDialog: () => open_csv_import_dialog(frm),
		openAddFromSource: (source) => source.key === "customer_group" ? open_add_members_dialog(frm, "group") : open_add_from_source_dialog(frm, source),
	});
}

// @dokos
async function setup_email_group_add_from_sources(frm) {
	frm.__email_group_add_from_sources = [];
	frm.__email_group_has_customer_group = false;
	try {
		const sources = await frappe.xcall(
			"frappe.email.doctype.email_group.email_group_resolver.get_add_from_sources",
			{ email_group: frm.doc.name },
		);
		for (const source of sources || []) {
			const key = source.key || source.label.toLowerCase().replace(/[^a-z0-9]+/g, "_");
			const registered = { ...source, key };
			frm.__email_group_add_from_sources.push(registered);
			if (key === "customer_group") {
				frm.__email_group_has_customer_group = true;
				frm.fields_dict.member_dashboard.$wrapper
					.find('[data-empty-source="customer-group"]')
					.prop("hidden", false);
			}
		}
	} catch (error) {
		frm.__email_group_add_from_sources = [];
	}
}

// @dokos
async function open_add_members_dialog(frm, initial_tab) {
	await frm._email_group_sources_ready;
	return frappe.email_group_dialog.open_for_list({
		email_group: frm.doc.name,
		list_title: frm.doc.title || frm.doc.name,
		member_count: frm.doc.total_subscribers || 0,
		customer_source: frm.__email_group_add_from_sources?.find((source) => source.key === "customer_group"),
		extra_sources: frm.__email_group_add_from_sources?.filter((source) => source.key !== "customer_group") || [],
		initial_tab,
		on_added: () => frm.reload_doc(),
	});
}

// @dokos
function open_add_from_source_dialog(frm, source) {
	const dialog = new frappe.ui.Dialog({
		title: __("Add from {0}", [__(source.label)]),
		fields: [
			{
				fieldname: "source_group",
				label: __(source.label),
				fieldtype: "Link",
				options: source.doctype,
				reqd: 1,
			},
			...(source.include_children
				? [
						{
							fieldname: "include_children",
							label: __("Include child groups"),
							fieldtype: "Check",
							default: 1,
						},
					]
				: []),
			{
				fieldname: "selection_mode",
				label: __("People to subscribe"),
				fieldtype: "Select",
				options: "Primary Contact\nAll Contacts",
				default: "Primary Contact",
				description: __("Primary Contact selects one contact per document: the primary contact if available, otherwise the first contact found. All Contacts selects every contact found."),
			},
		],
		primary_action_label: __("Preview"),
		primary_action: async (values) => {
			dialog.get_primary_btn().prop("disabled", true);
			try {
				const result = await frappe.xcall(source.method, {
					group: values.source_group,
					include_children: Boolean(values.include_children),
				});
				const docnames = result.docnames || [];
				if (!docnames.length) {
					frappe.msgprint(__("No customers match this group."));
					return;
				}
				dialog.hide();
				frappe.email_group_dialog.show({
					doctype: source.reference_doctype,
					docnames,
					email_group: frm.doc.name,
					selection_mode: values.selection_mode,
					preselect_admissible: true,
					on_added: () => frm.reload_doc(),
				});
			} catch (error) {
				frappe.show_alert({
					message: error.message || __("Unable to load this group.", null, "Email Group"),
					indicator: "red",
				});
			} finally {
				dialog.get_primary_btn().prop("disabled", false);
			}
		},
	});
	dialog.show();
}

// @dokos
function setup_email_group_title_badges(frm) {
	const titleArea = frm.page.$title_area;
	titleArea.find(".email-group-title-badges").remove();
	const badges = $(`
		<div class="email-group-title-badges">
			<span class="es-badge" data-size="sm" data-theme="blue"><span class="es-badge__label">${frappe.utils.escape_html(__(frm.doc.email_group_type || "", null, "Email Group"))}</span></span>
			<span class="es-badge" data-size="sm"><span class="es-badge__label">${frappe.utils.escape_html(__(frm.doc.membership_mode || "Static"))}</span></span>
		</div>
	`);
	titleArea.find(".es-breadcrumbs").after(badges);
}

// @dokos
function setup_email_group_sidebar(frm) {
	const sidebar = frm.sidebar?.sidebar;
	const assignments = sidebar?.find(".form-assignments");
	if (!assignments?.length) return;
	frm._email_group_preview_tooltip?.destroy();
	frm._email_group_preview_tooltip = null;
	sidebar.find(".email-group-sidebar-settings, .email-group-sidebar-preview").remove();
	frm._email_group_invalidate_preview = null;
	frm._email_group_update_preview_sync = null;
	setup_email_group_sidebar_settings(frm, assignments[0]);
	if (frm.doc.membership_mode !== "Dynamic") return;
	const container = document.createElement("div");
	container.className = "sidebar-section email-group-sidebar-preview border-bottom";
	assignments[0].before(container);
	setup_email_group_preview(frm, container);
}

// @dokos
function setup_email_group_sidebar_settings(frm, before) {
	const container = document.createElement("section");
	container.className = "sidebar-section email-group-sidebar-settings border-bottom";
	const heading = document.createElement("h3");
	heading.textContent = __("Mailing list settings", null, "Email Group");
	container.append(heading);

	const listType = frm.doc.email_group_type === "Service"
		? __("Service Information", null, "Email Group")
		: __(frm.doc.email_group_type || "", null, "Email Group");
	const details = [
		[__("Type", null, "Email Group"), listType],
		[__("Legal basis", null, "Email Group"), __(frm.doc.default_legal_basis || "", null, "Email Group")],
		[__("Update", null, "Email Group"), __(frm.doc.membership_mode || "", null, "Email Group")],
	];
	const list = document.createElement("dl");
	for (const [label, value] of details) {
		const term = document.createElement("dt");
		const description = document.createElement("dd");
		term.textContent = label;
		description.textContent = value || "—";
		list.append(term, description);
	}
	container.append(list);

	const settings = document.createElement("button");
	settings.type = "button";
	settings.className = "email-group-sidebar-settings__link";
	settings.textContent = __("View settings", null, "Email Group");
	settings.addEventListener("click", () => frm.fields_dict.title.tab.set_active());
	container.append(settings);
	if (frm.doc.owner && frm.doc.creation) {
		const created = document.createElement("p");
		created.className = "email-group-sidebar-settings__created";
		created.textContent = __("Created by {0}, {1}", [
			frappe.user.full_name(frm.doc.owner),
			frappe.datetime.prettyDate(frm.doc.creation),
		], "Email Group");
		container.append(created);
	}
	before.before(container);
}

// @dokos
function prompt_add_subscribers(frm) {
	frappe.prompt(
		[
			{ fieldtype: "Text", label: __("Email Addresses"), fieldname: "email_list", reqd: 1 },
			{
				fieldtype: "Select",
				label: __("Legal Basis"),
				fieldname: "legal_basis",
				options: "\nConsent (Opt-In)\nLegitimate Interest\nContractual Necessity",
				description: __("Leave blank to use the mailing list's default legal basis."),
			},
		],
		(values) =>
			frappe.call({
				method: "frappe.email.doctype.email_group.email_group.add_subscribers",
				args: { name: frm.doc.name, email_list: values.email_list, legal_basis: values.legal_basis },
				callback: () => frm.reload_doc(),
			}),
		__("Add Subscribers"),
		__("Add"),
	);
}

// @dokos
async function open_copy_addresses_dialog(frm) {
	await frappe.require("email_group_copy_addresses.bundle.js");
	frappe.email_group_copy_addresses.open(frm);
}

// @dokos
async function setup_email_group_sources(frm) {
	const $wrapper = frm.fields_dict.import_sources_display.$wrapper;
	frm._email_group_sources_app?.unmount();
	frm._email_group_sources_app = null;
	const docname = frm.doc.name;
	const mountId = frm._email_group_dashboard_mount_id;
	try {
		await frappe.require("email_group_dashboard.bundle.js");
	} catch {
		return;
	}
	if (
		frm.is_new() ||
		frm.doc.name !== docname ||
		frm._email_group_dashboard_mount_id !== mountId ||
		!document.body.contains($wrapper[0])
	)
		return;
	frm._email_group_sources_app = frappe.email_group_dashboard.mountSources($wrapper[0], {
		emailGroup: docname,
		responsibleUser: frm.doc.owner,
		// @dokos
		isDynamic: frm.doc.membership_mode === "Dynamic",
		canAdd: frm.perm[0]?.write && frappe.model.can_create("Email Group Source"),
		canEdit: Boolean(frm.perm[0]?.write && frappe.model.can_write("Email Group Source")),
		// @dokos
		onChanged: () => frm._email_group_invalidate_preview?.(),
	});
}

// @dokos
function setup_email_group_synchronization_rules(frm) {
	const container = frm.fields_dict.synchronization_rules_display?.$wrapper?.[0];
	if (!container) return;
	container.replaceChildren();

	const section = document.createElement("section");
	section.className = "email-group-sync-rules";
	const heading = document.createElement("h3");
	heading.textContent = __("Synchronization Rules", null, "Email Group");
	const list = document.createElement("ul");
	for (const rule of [
		__("When a record no longer matches a source, its origin from that source is removed.", null, "Email Group"),
		__("Eligible members with another active origin, including a manual addition, remain subscribed.", null, "Email Group"),
		__("Unsubscribed people are not resubscribed by synchronization.", null, "Email Group"),
	]) {
		const item = document.createElement("li");
		const icon = document.createElement("span");
		icon.setAttribute("aria-hidden", "true");
		icon.innerHTML = frappe.utils.icon("arrow-right", "xs");
		item.append(icon, document.createTextNode(rule));
		list.append(item);
	}
	section.append(heading, list);
	container.append(section);
}

// @dokos
function setup_email_group_preview(frm, container) {
	let request_id = 0;
	const preview = document.createElement("section");
	preview.className = "email-group-preview";
	const header = document.createElement("div");
	header.className = "email-group-preview__header";
	const heading = document.createElement("h3");
	heading.textContent = __("Preview");
	const help = document.createElement("button");
	help.type = "button";
	help.className = "email-group-preview__help";
	help.setAttribute("aria-label", __("Preview information", null, "Email Group"));
	help.innerHTML = frappe.utils.icon("info", "xs");
	const help_text = () => [
		__("Calculate a preview using the saved sources and criteria.", null, "Email Group"),
		__("Categories can overlap. Recalculate after changing sources or criteria.", null, "Email Group"),
		...(frm.doc.auto_update ? [__("Sync results might differ from preview.", null, "Email Group")] : []),
	].join("\n\n");
	const tooltip = frappe.ui.tooltip(help, { text: help_text(), text_align: "start" }).data("es-tooltip");
	frm._email_group_preview_tooltip = tooltip;
	help.addEventListener("click", () => tooltip.show());
	header.append(heading, help);
	const result = document.createElement("div");
	result.setAttribute("aria-live", "polite");
	const sync_status = document.createElement("p");
	sync_status.className = "email-group-preview__sync text-muted";
	frm._email_group_update_preview_sync = (log) => {
		if (!log) {
			sync_status.textContent = __("Not synchronized");
			return;
		}
		const status = __(log.status || "", null, "Email Group Sync Log");
		const date = log.ended_at || log.started_at;
		sync_status.textContent = date
			? __("Last synchronization: {0} · {1}", [frappe.datetime.str_to_user(date), status], "Email Group")
			: __("Last synchronization: {0}", [status], "Email Group");
	};
	if (frm._email_group_latest_sync?.name === frm.doc.name) {
		frm._email_group_update_preview_sync(frm._email_group_latest_sync.log);
	}
	const calculate = document.createElement("button");
	calculate.type = "button";
	calculate.className = "btn btn-default btn-sm";
	calculate.textContent = __("Calculate Preview", null, "Email Group");
	const details = document.createElement("button");
	details.type = "button";
	details.className = "btn btn-default btn-sm d-none";
	details.textContent = __("View Recipients", null, "Email Group");
	details.addEventListener("click", () => open_dynamic_sources_preview(frm));
	const actions = document.createElement("div");
	actions.className = "email-group-preview__actions";
	actions.append(calculate, details);
	frm._email_group_invalidate_preview = () => {
		request_id++;
		preview.classList.remove("is-calculated");
		if (result.textContent) {
			result.textContent = __("Sources changed. Calculate the preview again.", null, "Email Group");
		}
		details.classList.add("d-none");
		calculate.disabled = false;
	};
	calculate.addEventListener("click", async () => {
		const current_request = ++request_id;
		tooltip.set_text(help_text());
		preview.classList.remove("is-calculated");
		calculate.disabled = true;
		details.classList.add("d-none");
		result.textContent = __("Calculating…", null, "Email Group");
		try {
			const response = await frappe.xcall(
				"frappe.email.doctype.email_group_source.email_group_source.preview_sources",
				{ email_group: frm.doc.name, page_length: 1 },
			);
			if (!preview.isConnected || current_request !== request_id) return;
			result.replaceChildren();
			const counts = response.counts;
			const projection = response.projection;
			if (projection) {
				const total = document.createElement("p");
				total.className = "email-group-preview__projection";
				const total_value = document.createElement("strong");
				total_value.textContent = projection.total;
				const total_label = document.createElement("span");
				total_label.textContent = __("Members after synchronization", null, "Email Group");
				total.append(total_value, document.createTextNode(" "), total_label);
				result.append(total);
				preview.classList.add("is-calculated");
			} else {
				const warning = document.createElement("p");
				warning.textContent = __("The projected total is unavailable. Check the sources and permissions.", null, "Email Group");
				result.append(warning);
			}
			const list = document.createElement("dl");
			for (const [label, value, tone] of [
				...(projection ? [
					[__("Current"), projection.current],
					[__("Entries"), `+${projection.entries}`, "retained"],
					[__("Exits"), `−${projection.exits}`, "excluded"],
				] : []),
				[__("Manual additions retained"), counts.manual_retained, "retained"],
				[__("Excluded"), counts.excluded, "excluded"],
				[__("No Contact"), counts.no_contact],
				[__("Errors"), counts.errors, "error"],
			]) {
				const term = document.createElement("dt");
				term.textContent = label;
				const number = document.createElement("dd");
				number.textContent = value;
				if (tone && (tone !== "error" || value > 0)) {
					number.classList.add(`email-group-preview__count--${tone}`);
				}
				list.append(term, number);
			}
			result.append(list);
			const note = document.createElement("p");
			note.className = "text-muted";
			note.textContent = __("Calculated at {0}", [
				frappe.datetime.str_to_user(frappe.datetime.now_datetime()),
			], "Email Group");
			result.append(note);
			details.classList.remove("d-none");
		} catch (error) {
			if (preview.isConnected && current_request === request_id) {
				preview.classList.remove("is-calculated");
				result.textContent = __("Unable to calculate the preview. Try again.", null, "Email Group");
			}
		} finally {
			if (current_request === request_id) calculate.disabled = false;
		}
	});
	preview.append(header);
	if (frm.perm[0]?.write) preview.append(result, actions);
	preview.append(sync_status);
	container.append(preview);
}

// @dokos
function open_dynamic_sources_preview(frm) {
	const escape = (value) => frappe.utils.escape_html(String(value || ""));
	const status_labels = {
		new: __("New recipient"),
		active: __("Active member"),
		excluded: __("Excluded"),
		manual_retained: __("Manual addition retained"),
		leaving: __("Will leave", null, "Email Group"),
	};
	const reason_labels = {
		invalid_email: __("Invalid email address"),
		missing_email: __("Missing email address"),
		missing_document: __("The selected record is no longer available"),
		missing_reference: __("Missing record reference"),
		missing_generic_email_field: __("No readable email field was found"),
		no_permission: __("No permission to read this record"),
		validation_failed: __("Email validation failed"),
		all_email_groups: __("Opted out of all mailing lists"),
		contact_unsubscribed: __("Contact has unsubscribed"),
		email_group: __("Unsubscribed from this mailing list"),
		email_group_type: __("Excluded from this mailing list type"),
		global_email_unsubscribe: __("Global email unsubscribe"),
		inactive_membership: __("Inactive membership"),
		legacy_unsubscribe: __("Unsubscribed"),
		manually_removed: __("Manually removed", null, "Email Group"),
	};
	const dialog = new frappe.ui.Dialog({
		title: __("Dynamic Sources Preview"),
		fields: [
			{ fieldname: "summary", fieldtype: "HTML" },
			{ fieldname: "rows", fieldtype: "HTML" },
		],
		primary_action_label: __("Close"),
		primary_action: () => dialog.hide(),
	});
	const rows_wrapper = dialog.fields_dict.rows.$wrapper;
	let request_id = 0;

	async function load_page(start) {
		const current_request = ++request_id;
		rows_wrapper.html(`<div class="text-muted p-3 text-center">${__("Loading…")}</div>`);
		try {
			const result = await frappe.xcall(
				"frappe.email.doctype.email_group_source.email_group_source.preview_sources",
				{ email_group: frm.doc.name, start, page_length: 50 },
			);
			if (current_request !== request_id) return;
			await frappe.require("email_group_dashboard.bundle.js");
			await Promise.allSettled(
				[...new Set((result.sources || []).map((source) => source.source_doctype))]
					.map((doctype) => frappe.model.with_doctype(doctype)),
			);
			if (current_request !== request_id) return;
			const counts = result.counts;
			const projection = result.projection;
			const errors = (result.resolution_errors || []).map((error) => {
				const name = escape(error.reference_name);
				const url = `/desk/${encodeURIComponent(frappe.router.slug(error.reference_doctype))}/${encodeURIComponent(error.reference_name)}`;
				const record = error.reason === "no_permission" ? name : `<a href="${escape(url)}">${name}</a>`;
				return `<li>${escape(__(error.reference_doctype))} · ${record} · ${escape(reason_labels[error.reason] || __("Unable to resolve this record"))}</li>`;
			}).join("");
			const source_labels = new Map(
				(result.sources || []).map((source, index) => [
					source.name,
					__("Source {0}: {1}", [index + 1, __(source.source_doctype)]),
				]),
			);
			const filter_operators = {
				contains: __("contains", null, "Email Group Source"),
				"does not contain": __("does not contain", null, "Email Group Source"),
			};
			const source_rows = (result.sources || []).map((source) => {
				const filters = frappe.email_group_dashboard.formatFilterSnapshot(
					source.filters,
					source.source_doctype,
					(value) => filter_operators[value] || __(value, null, "Email Group Source"),
					(doctype, field) => frappe.get_meta(doctype)?.fields?.find((item) => item.fieldname === field),
					{ omitDoctype: true, humanizeLike: true, separator: " " },
				);
				const criteria = filters === null
					? `<div class="email-group-source-preview__raw">${escape(source.filters)}</div>`
					: filters.length
						? `<ul>${filters.map((filter) => `<li>${escape(filter)}</li>`).join("")}</ul>`
						: `<p class="text-muted">${__("No filters selected")}</p>`;
				return `<li class="email-group-source-preview__source">
					<div class="email-group-source-preview__source-heading">
						<strong>${escape(source_labels.get(source.name))}</strong>
						<span class="text-muted">${escape(__("{0} records", [source.records], "Email Group Source"))}</span>
					</div>${criteria}</li>`;
			}).join("");
			dialog.fields_dict.summary.$wrapper.html(`
				<div class="email-group-source-preview">
					<p class="text-muted small">${__("This preview does not change subscriptions. After synchronization, documents that no longer match lose their origin from that source; other active origins remain. Unsubscribed people are not resubscribed.")}</p>
					${projection ? `<p><strong>${__("{0} members after synchronization", [projection.total], "Email Group")}</strong><br>${__("Current: {0} · Entries: +{1} · Exits: −{2}", [projection.current, projection.entries, projection.exits], "Email Group")}</p>` : `<p>${__("The projected total is unavailable. Check the sources and permissions.", null, "Email Group")}</p>`}
					${projection && frm.doc.auto_update ? `<p class="text-muted small">${__("This estimate uses your permissions. Scheduled synchronization uses each source's responsible user.", null, "Email Group")}</p>` : ""}
					<h4>${__("Configured sources")} <span class="text-muted">${result.sources.length}</span></h4>
					<ul class="email-group-source-preview__sources">${source_rows || `<li class="text-muted">${__("No enabled sources")}</li>`}</ul>
					<h4>${__("Recipients", null, "Email Group Source")}</h4>
					<dl class="email-group-source-preview__counts">
						<div><dt>${__("New recipients")}</dt><dd>${counts.new}</dd></div>
						<div><dt>${__("Active members")}</dt><dd>${counts.active}</dd></div>
						<div><dt>${__("Excluded")}</dt><dd>${counts.excluded}</dd></div>
						<div><dt>${__("Manual additions retained")}</dt><dd>${counts.manual_retained}</dd></div>
					</dl>
					<p class="text-muted small">${__("No Contact")}: ${counts.no_contact} · ${__("No email")}: ${counts.no_email} · ${__("Errors")}: ${counts.errors}</p>
					${errors ? `<h5 class="mt-3">${__("Records with errors")}</h5><ul>${errors}</ul>` : ""}
				</div>
			`);
			const rows = (result.rows || [])
				.map((row) => {
					const source_names = row.sources
						.map((source) => source_labels.get(source.name) || __("Manual addition"))
						.join(", ");
					const retained = row.manual_retained
						? ` · ${__("Manual addition retained")}`
						: "";
					const change = row.change === "exit" && row.status !== "leaving"
						? ` · ${__("Will leave", null, "Email Group")}`
						: "";
					const reason = (row.reason || "")
						.split(", ")
						.map((item) => reason_labels[item] || item)
						.join(", ");
					return `<tr>
						<td>${escape(row.email)}</td>
						<td>${escape(status_labels[row.status] || row.status)}${escape(retained)}${escape(change)}</td>
						<td>${escape(source_names)}</td>
						<td>${escape(reason)}</td>
					</tr>`;
				})
				.join("");
			const page = Math.floor(result.start / result.page_length) + 1;
			const page_count = Math.max(1, Math.ceil(result.total / result.page_length));
			rows_wrapper.html(`
				${
					result.total
						? `
					<div class="table-responsive">
						<table class="table table-bordered">
							<thead><tr><th>${__("Email")}</th><th>${__("Status")}</th><th>${__("Source")}</th><th>${__("Reason")}</th></tr></thead>
							<tbody>${rows}</tbody>
						</table>
					</div>
					<div class="email-group-source-preview__pagination">
						<button type="button" class="es-button" data-source-preview-page="${Math.max(0, result.start - result.page_length)}" ${result.start === 0 ? "disabled" : ""}>${__("Previous")}</button>
						<span class="text-muted small">${__("Page {0} of {1}", [page, page_count])} · ${result.total}</span>
						<button type="button" class="es-button" data-source-preview-page="${result.start + result.page_length}" ${result.has_more ? "" : "disabled"}>${__("Next")}</button>
					</div>
				`
						: `<div class="text-muted p-3 text-center">${__("No recipients found in the configured sources.")}</div>`
				}
			`);
		} catch (error) {
			if (current_request !== request_id) return;
			rows_wrapper.html(
				`<div class="text-danger p-3" role="alert">${escape(error.message || __("Unable to preview the configured sources."))}</div>`,
			);
		}
	}

	rows_wrapper.on("click", "[data-source-preview-page]", function () {
		if (this.disabled) return;
		load_page(Number(this.dataset.sourcePreviewPage));
	});
	dialog.show();
	load_page(0);
}

// @dokos
async function write_to_list(frm) {
	await frappe.require("email_group_copy_addresses.bundle.js");
	return frappe.email_group_copy_addresses.write_to_list(frm);
}

// @dokos
function open_csv_import_dialog(frm) {
	let csvContent = "";
	let csvFilename = "";
	let previewed = false;
	let previewResult = null;
	let previewRowsLoaded = 0;
	let pendingAction = null;
	let actionInProgress = false;
	let importCompleted = false;
	const escape = (value) => frappe.utils.escape_html(String(value || ""));
	const statusLabels = {
		admissible: __("Ready to add"),
		unsubscribe: __("To unsubscribe"),
		unsubscribed: __("Unsubscribed"),
		imported: __("Imported"),
		internal_duplicate: __("Repeated in file"),
		already_member: __("Already in list"),
		duplicate: __("Already imported"),
		excluded: __("Excluded"),
		invalid: __("Needs correction"),
		error: __("Error"),
	};
	// @dokos
	const mappingFields = ["first_name", "last_name", "subscription_status", "consent_date", "consent_origin"];
	const getMapping = () => Object.fromEntries(
		mappingFields.map((field) => [field, dialog.get_value(field)?.split(":")[0]]).filter(([, value]) => value !== "" && value != null),
	);
	const renderPreviewRow = (row) => {
		const details = [
			row.reason,
			row.metadata_warning,
			row.metadata_conflicts?.length
				? __("Existing values kept: {0}", [row.metadata_conflicts.join(", ")])
				: "",
		];
		const reason = details.filter(Boolean).map((detail) => `<small>${escape(detail)}</small>`).join("");
		const label = escape(statusLabels[row.status] || row.status);
		return `<tr><td>${row.row}</td><td>${escape(row.email)}</td><td>${label}${reason}</td></tr>`;
	};
	const renderPreview = (result, imported = false) => {
		const rowsToShow = imported
			? result.rows.filter((row) => row.status !== "imported")
			: result.rows;
		const summary = Object.entries(result.counts)
			.filter(([, count]) => count)
			.map(
				([status, count]) =>
					`<span><strong>${count}</strong> ${escape(statusLabels[status] || status)}</span>`,
			)
			.join(" · ");
		const rows = rowsToShow.map(renderPreviewRow).join("");
		const totalRows = imported ? rowsToShow.length : (result.total_rows ?? rowsToShow.length);
		const usedColumns = new Set([result.email_column, ...Object.values(result.column_mapping || {})]);
		const ignoredColumns = (result.columns || []).filter((column) => !usedColumns.has(column.value));
		dialog.fields_dict.csv_preview.$wrapper.html(`
			<div class="email-group-csv-preview">
				<p>${__("Email column")}: <strong>${escape(result.email_column_label)}</strong></p>
				${!imported ? `<p>${__("Ignored columns")}: ${escape(ignoredColumns.map((column) => column.label).join(", ") || __("None"))}</p><p>${__("Unsubscribes apply only to this mailing list.")}</p>` : ""}
				<p>${summary || __("No email addresses to import.")}</p>
				${imported ? `<p>${__("Other results")}</p>` : ""}
				<p data-csv-preview-count>${__("Showing {0} of {1} rows", [rowsToShow.length, totalRows])}</p>
				<div class="email-group-dashboard__table-wrap">
					<table class="table email-group-dashboard__table">
						<thead><tr><th>${__("Row")}</th><th>${__("Email")}</th><th>${__("Result")}</th></tr></thead>
						<tbody>${rows || `<tr><td colspan="3">${__("All addresses were imported.")}</td></tr>`}</tbody>
					</table>
				</div>
				<button type="button" class="btn btn-default btn-sm" data-load-csv-preview ${
					totalRows <= result.rows.length ? "hidden" : ""
				}>${__("Load More")}</button>
			</div>
		`);
		previewRowsLoaded = rowsToShow.length;
		// @dokos
		dialog.fields_dict.csv_preview.$wrapper
			.off("click", "[data-load-csv-preview]")
			.on("click", "[data-load-csv-preview]", async (event) => {
				const button = $(event.currentTarget).prop("disabled", true);
				try {
					const page = await frappe.xcall(
						"frappe.email.doctype.email_group.email_group.preview_csv_import",
						{
							email_group: frm.doc.name,
							csv_content: csvContent,
							column_mapping: getMapping(),
							email_column:
								previewResult?.email_column ??
								dialog.get_value("email_column") ??
								null,
							start: previewRowsLoaded,
							page_length: 50,
						},
					);
					const body = dialog.fields_dict.csv_preview.$wrapper.find("tbody");
					body.append(page.rows.map(renderPreviewRow).join(""));
					previewRowsLoaded += page.rows.length;
					button
						.prop("hidden", previewRowsLoaded >= page.total_rows)
						.prop("disabled", false);
					dialog.fields_dict.csv_preview.$wrapper
						.find("[data-csv-preview-count]")
						.text(__("Showing {0} of {1} rows", [previewRowsLoaded, page.total_rows]));
				} catch (error) {
					button.prop("disabled", false);
					frappe.show_alert({
						message: error.message || __("Unable to load more CSV rows.", null, "Email Group"),
						indicator: "red",
					});
				}
			});
	};
	// @dokos
	const dialog = new frappe.ui.Dialog({
		title: __("Import from a CSV file"),
		fields: [
			{
				fieldname: "file_picker",
				fieldtype: "HTML",
			},
			{
				fieldname: "email_column",
				fieldtype: "Select",
				label: __("Email Column"),
				hidden: 1,
				change: () => {
					if (!previewed) {
						if (pendingAction) {
							const action = pendingAction;
							pendingAction = null;
							runSelectedAction(action);
						}
						return;
					}
					previewed = false;
					previewResult = null;
					dialog.fields_dict.csv_preview.$wrapper.empty();
				},
			},
			...[
				["first_name", __("First Name")],
				["last_name", __("Last Name")],
				["subscription_status", __("Subscription Status")],
				["consent_date", __("Consent Date (YYYY-MM-DD)")],
				["consent_origin", __("Consent Origin")],
			].map(([fieldname, label]) => ({
				fieldname, label, fieldtype: "Select", hidden: 1,
				description: fieldname === "subscription_status"
					? __("Accepted values: subscribed / unsubscribed, inscrit / désinscrit, active / inactive, yes / no, oui / non, 1 / 0.")
					: undefined,
				change: () => {
					previewed = false;
					previewResult = null;
					dialog.fields_dict.csv_preview.$wrapper.empty();
				},
			})),
			{
				fieldname: "csv_preview",
				fieldtype: "HTML",
			},
		],
		primary_action_label: __("Preview"),
		primary_action: () => runSelectedAction("preview"),
		secondary_action_label: __("Start import"),
		secondary_action: () => runSelectedAction("import"),
	});

	// @dokos
	async function runSelectedAction(action = pendingAction || "preview") {
		if (actionInProgress) return;
		if (!csvContent) {
			frappe.msgprint(__("Choose a CSV file first."));
			return;
		}

		if (action === "import" && !previewed) {
			frappe.msgprint(__("Preview the file before importing."));
			return;
		}
		const selectedColumn = dialog.get_value("email_column");
		if (!dialog.fields_dict.email_column.df.hidden && !selectedColumn) {
			pendingAction = action;
			frappe.msgprint(__("Choose the column that contains email addresses."));
			return;
		}

		actionInProgress = true;
		setActionButtonsDisabled(true);
		try {
			let emailColumn = previewed
				? previewResult.email_column
				: selectedColumn
					? Number.parseInt(selectedColumn, 10)
					: null;
			// v5 has no background CSV import: a direct import first resolves the email column.
			const preview =
				action === "import" && emailColumn !== null
					? null
					: await frappe.xcall(
							"frappe.email.doctype.email_group.email_group.preview_csv_import",
							{
								email_group: frm.doc.name,
								csv_content: csvContent,
								column_mapping: getMapping(),
								email_column: emailColumn,
							},
						);
			if (preview?.needs_column_selection) {
				showEmailColumnChoices(preview);
				pendingAction = action;
				return;
			}

			if (action === "import") {
				if (!("subscription_status" in getMapping())) {
					const confirmed = await new Promise((resolve) => frappe.confirm(
						__("No subscription status column is selected. Unsubscribed addresses in the file cannot be identified. Continue?"),
						() => resolve(true), () => resolve(false),
					));
					if (!confirmed) return;
				}
				emailColumn = emailColumn ?? preview.email_column;
				const result = await frappe.xcall(
					"frappe.email.doctype.email_group.email_group.add_csv_import",
					{
						email_group: frm.doc.name,
						csv_content: csvContent,
						column_mapping: getMapping(),
						confirm_missing_status: !("subscription_status" in getMapping()),
						email_column: emailColumn,
						import_filename: csvFilename,
					},
				);
				importCompleted = true;
				if (!dialog.$wrapper.is(":visible")) {
					importCompleted = false;
					frm.reload_doc();
					return;
				}
				renderPreview(result, true);
				previewed = false;
				previewResult = null;
				dialog.set_primary_action(__("Done"), () => {
					dialog.hide();
				});
				dialog.get_secondary_btn().addClass("hide");
				return;
			}

			// @dokos
			for (const field of mappingFields) {
				if (dialog.fields_dict[field].df.hidden) {
					dialog.set_df_property(field, "options", ["", ...preview.columns.map((column) => `${column.value}: ${column.label}`)].join("\n"));
					dialog.set_df_property(field, "hidden", 0);
				}
			}
			renderPreview(preview);
			previewResult = preview;
			previewed = true;
		} catch (error) {
			frappe.show_alert({
				message:
					error.message ||
					(action === "import"
						? __("Unable to import this CSV file.", null, "Email Group")
						: __("Unable to preview this CSV file.", null, "Email Group")),
				indicator: "red",
			});
		} finally {
			actionInProgress = false;
			setActionButtonsDisabled(false);
			// @dokos
			if (
				previewed &&
				!previewResult.counts.admissible &&
				!previewResult.counts.unsubscribe &&
				!previewResult.counts.already_member
			) {
				dialog.get_secondary_btn().prop("disabled", true).addClass("disabled");
			}
		}
	}

	// @dokos
	function showEmailColumnChoices(response) {
		const indexes = response.suggested_columns.length
			? response.suggested_columns
			: response.columns.map((column) => column.value);
		dialog.set_df_property(
			"email_column",
			"options",
			indexes
				.map((index) => {
					const column = response.columns[index];
					return `${index}: ${__("Column {0}", [index + 1])} — ${escape(column.label)}`;
				})
				.join("\n"),
		);
		dialog.set_df_property("email_column", "hidden", 0);
		dialog.refresh();
	}

	// @dokos
	function setActionButtonsDisabled(disabled) {
		dialog.get_primary_btn().prop("disabled", disabled).toggleClass("disabled", disabled);
		dialog.get_secondary_btn().prop("disabled", disabled).toggleClass("disabled", disabled);
	}

	// @dokos
	dialog.fields_dict.file_picker.$wrapper.html(`
		<label class="control-label">${__("CSV File")}</label>
		<input type="file" class="form-control email-group-input-file" accept=".csv,text/csv" data-csv-file>
		<p class="text-muted small">${__("Use a UTF-8 CSV file with a header row. Commas and semicolons are supported.")}</p>
	`);
	dialog.$wrapper.on("hide.bs.modal", () => {
		if (importCompleted) {
			importCompleted = false;
			frm.reload_doc();
		}
	});
	dialog.show();
	dialog.fields_dict.file_picker.$wrapper
		.find("[data-csv-file]")
		.on("change", async function () {
			const file = this.files?.[0];
			csvContent = "";
			csvFilename = "";
			previewed = false;
			previewResult = null;
			dialog.fields_dict.csv_preview.$wrapper.empty();
			for (const field of mappingFields) {
				dialog.set_value(field, "");
				dialog.set_df_property(field, "hidden", 1);
			}
			dialog.set_df_property("email_column", "hidden", 1);
			dialog.set_df_property("email_column", "options", "");
			dialog.set_value("email_column", "");
			dialog.set_primary_action(__("Preview"), dialog.primary_action);
			pendingAction = null;
			setActionButtonsDisabled(actionInProgress);
			dialog.get_secondary_btn().removeClass("hide");
			if (!file) return;
			if (!file.name.toLowerCase().endsWith(".csv")) {
				this.value = "";
				frappe.msgprint(__("Choose a CSV file."));
				return;
			}
			try {
				csvContent = await file.text();
				csvFilename = file.name;
			} catch (error) {
				this.value = "";
				frappe.msgprint(__("Unable to read this CSV file."));
			}
		});
}

// @dokos
function open_add_from_dialog(frm) {
	let filter_group;
	let filter_doctype;
	const dialog = new frappe.ui.Dialog({
		title: __("Add from a DocType"),
		fields: [
			{
				fieldname: "source_doctype",
				label: __("Document Type"),
				fieldtype: "Link",
				options: "DocType",
				reqd: 1,
				get_query: () => ({
					query: "frappe.email.doctype.email_group.email_group_resolver.search_eligible_doctypes",
				}),
				change: () => render_filter_group(),
			},
			{
				fieldname: "filters",
				label: __("Filters"),
				fieldtype: "HTML",
			},
			{
				fieldname: "keep_updated",
				label: __("Keep this mailing list up to date automatically"),
				fieldtype: "Check",
				default: frm.doc.membership_mode === "Dynamic" ? 1 : 0,
				description: __(
					"When unchecked, this is a one-time addition and the filters are not saved for synchronization.",
				),
			},
		],
		primary_action_label: __("Preview"),
		primary_action: async (values) => {
			const eligibility = await frappe.xcall(
				"frappe.email.doctype.email_group.email_group_resolver.check_doctype_eligibility",
				{ doctype: values.source_doctype },
			);
			if (!eligibility.eligible) {
				frappe.msgprint(__("This document type cannot provide mailing list recipients."));
				return;
			}
			const filters = filter_group?.get_filters() || [];
			const names = await frappe.xcall("frappe.email.doctype.email_group.email_group_resolver.get_matching_document_names", {
				email_group: frm.doc.name,
				doctype: values.source_doctype,
				filters,
			});
			if (!names.length) {
				frappe.msgprint(__("No document matches these filters."));
				return;
			}
			dialog.hide();
			frappe.email_group_dialog.show({
				doctype: values.source_doctype,
				docnames: names,
				filter_context: { doctype: values.source_doctype, filters },
				keep_updated: Boolean(values.keep_updated),
				email_group: frm.doc.name,
				selection_read_only: Boolean(values.keep_updated),
				preselect_admissible: true,
				// @dokos
				on_back: () => dialog.show(),
				on_added: () => {
					frm.reload_doc();
				},
			});
		},
	});

	function render_filter_group() {
		const doctype = dialog.get_value("source_doctype");
		if (!doctype || doctype === filter_doctype) return;
		filter_doctype = doctype;
		const $wrapper = dialog.fields_dict.filters.$wrapper.empty();
		filter_group = null;
		frappe.model.with_doctype(doctype, () => {
			if (doctype !== filter_doctype) return;
			filter_group = new frappe.ui.FilterGroup({
				parent: $wrapper,
				doctype,
			});
			filter_group.wrapper.find(".apply-filters").hide();
		});
	}

	dialog.show();
}

// @dokos
function open_add_from_mailing_list_dialog(frm) {
	frappe.prompt(
		[
			{
				fieldname: "source_email_group",
				label: __("Source mailing list"),
				fieldtype: "Link",
				options: "Email Group",
				reqd: 1,
				get_query: () => ({ filters: { name: ["!=", frm.doc.name] } }),
			},
		],
		async ({ source_email_group }) => {
			const names = await frappe.xcall("frappe.email.doctype.email_group.email_group_resolver.get_matching_document_names", {
				email_group: frm.doc.name,
				doctype: "Email Group Member",
				source_email_group,
			});
			if (!names.length) {
				frappe.msgprint(__("The source mailing list has no active members."));
				return;
			}
			frappe.email_group_dialog.show({
				doctype: "Email Group Member",
				docnames: names,
				email_group: frm.doc.name,
				source_email_group,
				on_added: () => frm.reload_doc(),
			});
		},
		__("Add from a mailing list"),
		__("Preview"),
	);
}
