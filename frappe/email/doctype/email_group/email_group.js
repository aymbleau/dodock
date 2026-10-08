// Copyright (c) 2016, Frappe Technologies and contributors
// For license information, please see license.txt

frappe.ui.form.on("Email Group", {
	refresh: function (frm) {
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

		if (!frm.is_new()) {
			// @dokos
			setup_email_group_dashboard(frm, frm.fields_dict.member_dashboard.$wrapper);
			setup_email_group_sidebar(frm);
			setup_email_group_title_badges(frm);
			frm.add_custom_button(__("DocType"), () => open_add_from_dialog(frm), __("Add From"));
			setup_email_group_add_from_sources(frm);
			frm.add_custom_button(__("CSV"), () => open_csv_import_dialog(frm), __("Add From"));
			frm.add_custom_button(
				__("Mailing List"),
				() => open_add_from_mailing_list_dialog(frm),
				__("Add From"),
			);
			frm.add_custom_button(
				__("Enter E-Mails"),
				() => prompt_add_subscribers(frm),
				__("Add From"),
			);
			frm.add_custom_button(
				__("Copy Addresses"),
				() => open_copy_addresses_dialog(frm),
				__("Action"),
			);
			// @dokos
			frm.add_custom_button(
				__("Manage Dynamic Sources"),
				() =>
					frappe.set_route("List", "Email Group Source", { email_group: frm.doc.name }),
				__("Action"),
			);
			// @dokos
			frm.add_custom_button(
				__("Preview Dynamic Sources"),
				() => open_dynamic_sources_preview(frm),
				__("Action"),
			);

			if (frm.doc.import_doctype) {
				frm.add_custom_button(
					__("Run Import Now"),
					function () {
						frappe.call({
							method: "frappe.email.doctype.email_group.email_group.run_import_now",
							args: { name: frm.doc.name },
							callback: function (r) {
								frappe.show_alert({
									message: __("{0} emails imported/updated", [r.message]),
									indicator: "green",
								});
								frm.reload_doc();
							},
						});
					},
					__("Action"),
				);
			}
			frm.add_custom_button(__("Write to List"), () => write_to_list(frm));
		} else {
			frm._email_group_dashboard_mount_id = (frm._email_group_dashboard_mount_id || 0) + 1;
			frm._email_group_member_app?.unmount();
			frm._email_group_member_app = null;
			frm._email_group_sync_dashboard?.app.unmount();
			frm._email_group_sync_dashboard = null;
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
			frm.set_intro(
				frm.doc.import_doctype
					? __(
							"Auto-update is enabled: members are re-imported daily from {0} and configured dynamic sources.",
							[__(frm.doc.import_doctype)],
						)
					: __("Auto-update is enabled for configured dynamic sources."),
				"blue",
			);
		}

		frm.trigger("render_filter_widget");
		frm.trigger("preview_welcome_url");
	},

	import_doctype(frm) {
		// Clear stale filters from the previous doctype before re-rendering
		if (frm._filter_group_doctype && frm._filter_group_doctype !== frm.doc.import_doctype) {
			frm.set_value("import_filters", "[]");
		}
		frm.trigger("render_filter_widget");
	},

	auto_update(frm) {
		frm.trigger("render_filter_widget");
	},

	render_filter_widget(frm) {
		if (!frm.doc.auto_update || !frm.doc.import_doctype) {
			if (frm._filter_group) {
				frm._filter_group.wrapper.empty();
				delete frm._filter_group;
				delete frm._filter_group_doctype;
			}
			return;
		}

		// Skip re-render if the same doctype is already rendered
		if (frm._filter_group && frm._filter_group_doctype === frm.doc.import_doctype) {
			return;
		}

		const $wrap = frm.fields_dict.import_filters_display.$wrapper;
		$wrap.empty();

		frm._filter_group_doctype = frm.doc.import_doctype;
		frm._filter_group = new frappe.ui.FilterGroup({
			parent: $wrap,
			doctype: frm.doc.import_doctype,
			on_change: () => {
				frm.set_value("import_filters", JSON.stringify(frm._filter_group.get_filters()));
			},
		});

		frm._filter_group.wrapper.find(".apply-filters").hide();

		frappe.model.with_doctype(frm.doc.import_doctype, () => {
			const saved = JSON.parse(frm.doc.import_filters || "[]");
			frm._filter_group.add_filters_to_filter_group(saved);
		});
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
async function setup_email_group_dashboard(frm, container) {
	clearTimeout(frm._email_group_sync_timer);
	const docname = frm.doc.name;
	const dashboard = container[0];
	frm._email_group_member_app?.unmount();
	frm._email_group_member_app = null;
	frm._email_group_sync_dashboard?.app.unmount();
	frm._email_group_sync_dashboard = null;
	const mountId = (frm._email_group_dashboard_mount_id || 0) + 1;
	frm._email_group_dashboard_mount_id = mountId;
	try {
		await frappe.require("email_group_dashboard.bundle.js");
	} catch (error) {
		frappe.msgprint({ message: __("Could not load mailing list dashboard."), indicator: "red" });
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
		addButton: frappe.ui.button.html({ label: __("Add Subscribers"), icon: "user-plus", variant: "outline", disabled: !frm.perm[0]?.write, attrs: { "data-add-members": "" } }),
		filterButton: frappe.ui.button.html({ label: __("Filter"), icon: "list-filter", variant: "outline", css_class: "email-group-dashboard__open-filters", attrs: { "data-open-member-filters": "" } }),
		removeButton: frappe.ui.button.html({ label: __("Remove Selected"), icon: "user-round-minus", variant: "outline", disabled: true, attrs: { "data-remove-members": "" } }),
	});
	frappe.email_group_dashboard.setup(frm, container, {
		openAddFromDialog: () => open_add_from_dialog(frm),
		openCsvImportDialog: () => open_csv_import_dialog(frm),
		openAddFromSource: (source) => open_add_from_source_dialog(frm, source),
		openAddFromMenu: () => open_add_from_menu(frm),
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
			frm.add_custom_button(
				__(source.label),
				() => open_add_from_source_dialog(frm, registered),
				__("Add From"),
			);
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
				frappe.msgprint({
					message: error.message || __("Unable to load this group."),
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
			<span class="es-badge" data-size="sm" data-theme="blue"><span class="es-badge__label">${frappe.utils.escape_html(__(frm.doc.email_group_type || ""))}</span></span>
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
	let settings = sidebar.find(".email-group-sidebar-settings");
	if (!settings.length) {
		settings = $(
			'<div class="sidebar-section email-group-sidebar-settings border-bottom"></div>',
		);
		settings.insertBefore(assignments);
	}
	settings.html(`
		<div class="form-sidebar-items">
			<div class="form-sidebar-label">${frappe.utils.icon("mailbox")}<span class="ellipsis">${__("List Settings")}</span></div>
		</div>
		<div class="email-group-sidebar-settings__details">
			<div><span>${__("Type")}</span><strong>${frappe.utils.escape_html(__(frm.doc.email_group_type || "—"))}</strong></div>
			<div><span>${__("Mode")}</span><strong>${frappe.utils.escape_html(__(frm.doc.membership_mode || "Static"))}</strong></div>
			<div><span>${__("Legal Basis")}</span><strong>${frappe.utils.escape_html(__(frm.doc.default_legal_basis || "—"))}</strong></div>
			<div><span>${__("Update")}</span><strong>${frm.doc.auto_update ? __("Daily") : __("Manual")}</strong></div>
		</div>
		<button type="button" class="btn btn-default btn-xs" data-edit-list-settings>${__("Edit List Settings")}</button>
	`);
	settings
		.off("click.emailGroupSettings", "[data-edit-list-settings]")
		.on("click.emailGroupSettings", "[data-edit-list-settings]", () =>
			frm.fields_dict.email_group_type?.tab?.set_active(),
		);
}

// @dokos
function prompt_add_subscribers(frm) {
	frappe.prompt(
		{ fieldtype: "Text", label: __("Email Addresses"), fieldname: "email_list", reqd: 1 },
		(values) =>
			frappe.call({
				method: "frappe.email.doctype.email_group.email_group.add_subscribers",
				args: { name: frm.doc.name, email_list: values.email_list },
				callback: () => frm.reload_doc(),
			}),
		__("Add Subscribers"),
		__("Add"),
	);
}

// @dokos
function open_add_from_menu(frm) {
	const menu = frm.custom_buttons?.[__("DocType")]
		?.closest(".inner-group-button")
		.data("es_dropdown");
	if (!menu) {
		frappe.msgprint(__("The Add From menu is unavailable."));
		return;
	}
	menu.open({ focus: "first" });
}

// @dokos
async function open_copy_addresses_dialog(frm) {
	await frappe.require("email_group_copy_addresses.bundle.js");
	frappe.email_group_copy_addresses.open(frm);
}

// @dokos
function open_dynamic_sources_preview(frm) {
	const escape = (value) => frappe.utils.escape_html(String(value || ""));
	const status_labels = {
		new: __("New recipient"),
		active: __("Active member"),
		excluded: __("Excluded"),
		manual_retained: __("Manual addition retained"),
	};
	const reason_labels = {
		all_email_groups: __("Opted out of all mailing lists"),
		contact_unsubscribed: __("Contact has unsubscribed"),
		email_group: __("Unsubscribed from this mailing list"),
		email_group_type: __("Excluded from this mailing list type"),
		global_email_unsubscribe: __("Global email unsubscribe"),
		inactive_membership: __("Inactive membership"),
		legacy_unsubscribe: __("Unsubscribed"),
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
			const counts = result.counts;
			const source_labels = new Map(
				(result.sources || []).map((source, index) => [
					source.name,
					__("Source {0}: {1}", [index + 1, __(source.source_doctype)]),
				]),
			);
			const source_rows = (result.sources || [])
				.map(
					(source) =>
						`<li><strong>${escape(source_labels.get(source.name))}</strong> · ${source.records} ${__("records")}<div class="text-muted small">${escape(source.filters)}</div></li>`,
				)
				.join("");
			dialog.fields_dict.summary.$wrapper.html(`
				<div class="mb-3">
					<div class="font-weight-bold">${__("Configured sources")}: ${result.sources.length}</div>
					<ul class="text-muted small mb-2">${source_rows || `<li>${__("No enabled sources")}</li>`}</ul>
					<div class="d-flex flex-wrap">
						<span class="mr-3">${__("New recipients")}: <strong>${counts.new}</strong></span>
						<span class="mr-3">${__("Active members")}: <strong>${counts.active}</strong></span>
						<span class="mr-3">${__("Excluded")}: <strong>${counts.excluded}</strong></span>
						<span>${__("Manual additions retained")}: <strong>${counts.manual_retained}</strong></span>
					</div>
					<div class="text-muted small">${__("No Contact")}: ${counts.no_contact} · ${__("No email")}: ${counts.no_email} · ${__("Errors")}: ${counts.errors}</div>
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
					const reason = (row.reason || "")
						.split(", ")
						.map((item) => reason_labels[item] || item)
						.join(", ");
					return `<tr>
						<td>${escape(row.email)}</td>
						<td>${escape(status_labels[row.status] || row.status)}${retained}</td>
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
					<div class="d-flex justify-content-between align-items-center">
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

function open_dynamic_sources_preview(frm) {
	const escape = (value) => frappe.utils.escape_html(String(value || ""));
	const status_labels = {
		new: __("New recipient"),
		active: __("Active member"),
		excluded: __("Excluded"),
		manual_retained: __("Manual addition retained"),
	};
	const reason_labels = {
		all_email_groups: __("Opted out of all mailing lists"),
		contact_unsubscribed: __("Contact has unsubscribed"),
		email_group: __("Unsubscribed from this mailing list"),
		email_group_type: __("Excluded from this mailing list type"),
		global_email_unsubscribe: __("Global email unsubscribe"),
		inactive_membership: __("Inactive membership"),
		legacy_unsubscribe: __("Unsubscribed"),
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
			const counts = result.counts;
			const source_labels = new Map(
				(result.sources || []).map((source, index) => [
					source.name,
					__("Source {0}: {1}", [index + 1, __(source.source_doctype)]),
				]),
			);
			const source_rows = (result.sources || [])
				.map(
					(source) =>
						`<li><strong>${escape(source_labels.get(source.name))}</strong> · ${source.records} ${__("records")}<div class="text-muted small">${escape(source.filters)}</div></li>`,
				)
				.join("");
			dialog.fields_dict.summary.$wrapper.html(`
				<div class="mb-3">
					<div class="font-weight-bold">${__("Configured sources")}: ${result.sources.length}</div>
					<ul class="text-muted small mb-2">${source_rows || `<li>${__("No enabled sources")}</li>`}</ul>
					<div class="d-flex flex-wrap">
						<span class="mr-3">${__("New recipients")}: <strong>${counts.new}</strong></span>
						<span class="mr-3">${__("Active members")}: <strong>${counts.active}</strong></span>
						<span class="mr-3">${__("Excluded")}: <strong>${counts.excluded}</strong></span>
						<span>${__("Manual additions retained")}: <strong>${counts.manual_retained}</strong></span>
					</div>
					<div class="text-muted small">${__("No Contact")}: ${counts.no_contact} · ${__("No email")}: ${counts.no_email} · ${__("Errors")}: ${counts.errors}</div>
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
					const reason = (row.reason || "")
						.split(", ")
						.map((item) => reason_labels[item] || item)
						.join(", ");
					return `<tr>
						<td>${escape(row.email)}</td>
						<td>${escape(status_labels[row.status] || row.status)}${retained}</td>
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
					<div class="d-flex justify-content-between align-items-center">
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
async function write_to_list(frm, dialog = null) {
	const response = await frappe.xcall(
		"frappe.email.doctype.email_group.email_group.get_copy_addresses_data",
		{ email_group: frm.doc.name, include_generic: true },
	);
	const addresses = response.emails.join(", ");
	if (!addresses) {
		frappe.show_alert({ message: __("No eligible email addresses"), indicator: "orange" });
		return;
	}
	dialog?.hide();
	frappe.new_doc("Communication", {
		communication_type: "Communication",
		communication_medium: "Email",
		recipients: addresses,
	});
}

// @dokos
function open_csv_import_dialog(frm) {
	let csvContent = "";
	let previewed = false;
	let previewResult = null;
	let previewTaskId = null;
	let previewRowsLoaded = 0;
	const escape = (value) => frappe.utils.escape_html(String(value || ""));
	const statusLabels = {
		admissible: __("Ready to add"),
		imported: __("Imported"),
		internal_duplicate: __("Repeated in file"),
		already_member: __("Already in list"),
		duplicate: __("Already imported"),
		excluded: __("Excluded"),
		invalid: __("Invalid"),
		error: __("Error"),
	};
	const renderPreview = (result) => {
		const summary = Object.entries(result.counts)
			.filter(([, count]) => count)
			.map(
				([status, count]) =>
					`<span><strong>${count}</strong> ${escape(statusLabels[status] || status)}</span>`,
			)
			.join(" · ");
		const rows = result.rows
			.map((row) => {
				const reason = row.reason ? `<small>${escape(row.reason)}</small>` : "";
				const label = escape(statusLabels[row.status] || row.status);
				return `<tr>
					<td>${row.row}</td>
					<td>${escape(row.email)}</td>
					<td>${label}${reason}</td>
				</tr>`;
			})
			.join("");
		const totalRows = result.total_rows ?? result.rows.length;
		dialog.fields_dict.csv_preview.$wrapper.html(`
			<div class="email-group-csv-preview">
				<p>${__("Email column")}: <strong>${escape(result.email_column_label)}</strong></p>
				<p>${summary || __("No email addresses to import.")}</p>
				<p data-csv-preview-count>${__("Showing {0} of {1} rows", [result.rows.length, totalRows])}</p>
				<div class="email-group-dashboard__table-wrap">
					<table class="table email-group-dashboard__table">
						<thead><tr><th>${__("Row")}</th><th>${__("Email")}</th><th>${__("Result")}</th></tr></thead>
						<tbody>${rows}</tbody>
					</table>
				</div>
				<button type="button" class="btn btn-default btn-sm" data-load-csv-preview ${
					totalRows <= result.rows.length ? "hidden" : ""
				}>${__("Load More")}</button>
			</div>
		`);
		previewRowsLoaded = result.rows.length;
		// @dokos
		dialog.fields_dict.csv_preview.$wrapper
			.off("click", "[data-load-csv-preview]")
			.on("click", "[data-load-csv-preview]", async (event) => {
				const button = $(event.currentTarget).prop("disabled", true);
				try {
					const page = previewTaskId
						? await frappe.xcall(
								"frappe.email.doctype.email_group.email_group.get_csv_import_report",
								{
									task_id: previewTaskId,
									start: previewRowsLoaded,
									page_length: 50,
								},
							)
						: await frappe.xcall(
								"frappe.email.doctype.email_group.email_group.preview_csv_import",
								{
									email_group: frm.doc.name,
									csv_content: csvContent,
									email_column: dialog.get_value("email_column") || null,
									start: previewRowsLoaded,
									page_length: 50,
								},
							);
					const body = dialog.fields_dict.csv_preview.$wrapper.find("tbody");
					body.append(
						page.rows
							.map((row) => {
								const reason = row.reason
									? `<small>${escape(row.reason)}</small>`
									: "";
								const label = escape(statusLabels[row.status] || row.status);
								return `<tr><td>${row.row}</td><td>${escape(row.email)}</td><td>${label}${reason}</td></tr>`;
							})
							.join(""),
					);
					previewRowsLoaded += page.rows.length;
					button
						.prop("hidden", previewRowsLoaded >= page.total_rows)
						.prop("disabled", false);
					dialog.fields_dict.csv_preview.$wrapper
						.find("[data-csv-preview-count]")
						.text(__("Showing {0} of {1} rows", [previewRowsLoaded, page.total_rows]));
				} catch (error) {
					button.prop("disabled", false);
					frappe.msgprint({
						message: error.message || __("Unable to load more CSV rows."),
						indicator: "red",
					});
				}
			});
	};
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
					if (!previewed) return;
					previewed = false;
					previewResult = null;
					previewTaskId = null;
					dialog.fields_dict.csv_preview.$wrapper.empty();
					dialog.set_primary_action(__("Preview"), dialog.primary_action);
					dialog.get_primary_btn().prop("disabled", false);
				},
			},
			{
				fieldname: "csv_preview",
				fieldtype: "HTML",
			},
		],
		primary_action_label: __("Preview"),
		primary_action: async () => {
			const primaryButton = dialog.get_primary_btn();
			if (previewed) {
				primaryButton.prop("disabled", true);
				try {
					// @dokos
					const response = previewTaskId
						? await frappe.xcall(
								"frappe.email.doctype.email_group.email_group.queue_csv_import_from_preview",
								{ task_id: previewTaskId },
							)
						: await frappe.xcall(
								"frappe.email.doctype.email_group.email_group.add_csv_import",
								{
									email_group: frm.doc.name,
									csv_content: csvContent,
									email_column: previewResult.email_column,
								},
							);
					if (response.queued) {
						dialog.hide();
						frappe.show_alert({
							message: __("Import started in the background."),
							indicator: "blue",
						});
						frappe.set_route("background-task", response.task_id);
						return;
					}
					const result = response.result || response;
					renderPreview(result);
					previewed = false;
					previewResult = null;
					dialog.set_primary_action(__("Done"), () => {
						dialog.hide();
						frm.reload_doc();
					});
					primaryButton.prop("disabled", false);
				} catch (error) {
					frappe.msgprint({
						message: error.message || __("Unable to import this CSV file."),
						indicator: "red",
					});
					primaryButton.prop("disabled", false);
				}
				return;
			}

			if (!csvContent) {
				frappe.msgprint(__("Choose a CSV file first."));
				return;
			}

			const selectedColumn = dialog.get_value("email_column");
			if (!dialog.fields_dict.email_column.df.hidden && !selectedColumn) {
				frappe.msgprint(__("Choose the column that contains email addresses."));
				return;
			}

			primaryButton.prop("disabled", true);
			try {
				const response = await frappe.xcall(
					"frappe.email.doctype.email_group.email_group.queue_csv_preview",
					{
						email_group: frm.doc.name,
						csv_content: csvContent,
						email_column: selectedColumn ? Number.parseInt(selectedColumn, 10) : null,
					},
				);
				if (response.needs_column_selection) {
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
					return;
				}
				let result;
				if (response.queued) {
					previewTaskId = response.task_id;
					dialog.fields_dict.csv_preview.$wrapper.html(
						`<p>${__("Preparing CSV preview…")}</p>`,
					);
					primaryButton.text(__("Preparing preview…"));
					while (true) {
						await new Promise((resolve) => setTimeout(resolve, 1000));
						const page = await frappe.xcall(
							"frappe.email.doctype.email_group.email_group.get_csv_import_report",
							{ task_id: previewTaskId, start: 0, page_length: 50 },
						);
						if (page.status === "Failed" || page.status === "Cancelled") {
							throw new Error(__("Unable to prepare the CSV preview."));
						}
						if (page.status === "Completed") {
							result = page;
							break;
						}
					}
					result.background_threshold = response.background_threshold;
				} else {
					result = response.result;
					result.background_threshold = response.background_threshold;
				}

				renderPreview(result);
				previewResult = result;
				previewed = true;
				dialog.set_primary_action(
					result.total_rows >= result.background_threshold
						? __("Import {0} eligible addresses in background", [
								result.counts.admissible,
							])
						: __("Add {0} eligible addresses", [result.counts.admissible]),
					dialog.primary_action,
				);
				primaryButton.prop("disabled", !result.counts.admissible);
			} catch (error) {
				frappe.msgprint({
					message: error.message || __("Unable to preview this CSV file."),
					indicator: "red",
				});
			} finally {
				if (!previewed) primaryButton.prop("disabled", false);
			}
		},
	});

	dialog.fields_dict.file_picker.$wrapper.html(`
		<label class="control-label">${__("CSV File")}</label>
		<input type="file" class="form-control" accept=".csv,text/csv" data-csv-file>
		<p class="text-muted small">${__("Use a UTF-8 CSV file with a header row. Commas and semicolons are supported.")}</p>
	`);
	dialog.show();
	dialog.fields_dict.file_picker.$wrapper
		.find("[data-csv-file]")
		.on("change", async function () {
			const file = this.files?.[0];
			csvContent = "";
			previewed = false;
			previewResult = null;
			previewTaskId = null;
			dialog.fields_dict.csv_preview.$wrapper.empty();
			dialog.set_df_property("email_column", "hidden", 1);
			dialog.set_df_property("email_column", "options", "");
			dialog.set_value("email_column", "");
			dialog.set_primary_action(__("Preview"), dialog.primary_action);
			dialog.get_primary_btn().prop("disabled", false);
			if (!file) return;
			if (!file.name.toLowerCase().endsWith(".csv")) {
				this.value = "";
				frappe.msgprint(__("Choose a CSV file."));
				return;
			}
			try {
				csvContent = await file.text();
			} catch (error) {
				this.value = "";
				frappe.msgprint(__("Unable to read this CSV file."));
			}
		});
}

// @dokos
function open_csv_import_dialog(frm) {
	let csvContent = "";
	let previewed = false;
	let previewResult = null;
	let previewTaskId = null;
	let previewRowsLoaded = 0;
	const escape = (value) => frappe.utils.escape_html(String(value || ""));
	const statusLabels = {
		admissible: __("Ready to add"),
		imported: __("Imported"),
		internal_duplicate: __("Repeated in file"),
		already_member: __("Already in list"),
		duplicate: __("Already imported"),
		excluded: __("Excluded"),
		invalid: __("Invalid"),
		error: __("Error"),
	};
	const renderPreview = (result) => {
		const summary = Object.entries(result.counts)
			.filter(([, count]) => count)
			.map(
				([status, count]) =>
					`<span><strong>${count}</strong> ${escape(statusLabels[status] || status)}</span>`,
			)
			.join(" · ");
		const rows = result.rows
			.map((row) => {
				const reason = row.reason ? `<small>${escape(row.reason)}</small>` : "";
				const label = escape(statusLabels[row.status] || row.status);
				return `<tr>
					<td>${row.row}</td>
					<td>${escape(row.email)}</td>
					<td>${label}${reason}</td>
				</tr>`;
			})
			.join("");
		const totalRows = result.total_rows ?? result.rows.length;
		dialog.fields_dict.csv_preview.$wrapper.html(`
			<div class="email-group-csv-preview">
				<p>${__("Email column")}: <strong>${escape(result.email_column_label)}</strong></p>
				<p>${summary || __("No email addresses to import.")}</p>
				<p data-csv-preview-count>${__("Showing {0} of {1} rows", [result.rows.length, totalRows])}</p>
				<div class="email-group-dashboard__table-wrap">
					<table class="table email-group-dashboard__table">
						<thead><tr><th>${__("Row")}</th><th>${__("Email")}</th><th>${__("Result")}</th></tr></thead>
						<tbody>${rows}</tbody>
					</table>
				</div>
				<button type="button" class="btn btn-default btn-sm" data-load-csv-preview ${
					totalRows <= result.rows.length ? "hidden" : ""
				}>${__("Load More")}</button>
			</div>
		`);
		previewRowsLoaded = result.rows.length;
		// @dokos
		dialog.fields_dict.csv_preview.$wrapper
			.off("click", "[data-load-csv-preview]")
			.on("click", "[data-load-csv-preview]", async (event) => {
				const button = $(event.currentTarget).prop("disabled", true);
				try {
					const page = previewTaskId
						? await frappe.xcall(
								"frappe.email.doctype.email_group.email_group.get_csv_import_report",
								{
									task_id: previewTaskId,
									start: previewRowsLoaded,
									page_length: 50,
								},
							)
						: await frappe.xcall(
								"frappe.email.doctype.email_group.email_group.preview_csv_import",
								{
									email_group: frm.doc.name,
									csv_content: csvContent,
									email_column: dialog.get_value("email_column") || null,
									start: previewRowsLoaded,
									page_length: 50,
								},
							);
					const body = dialog.fields_dict.csv_preview.$wrapper.find("tbody");
					body.append(
						page.rows
							.map((row) => {
								const reason = row.reason
									? `<small>${escape(row.reason)}</small>`
									: "";
								const label = escape(statusLabels[row.status] || row.status);
								return `<tr><td>${row.row}</td><td>${escape(row.email)}</td><td>${label}${reason}</td></tr>`;
							})
							.join(""),
					);
					previewRowsLoaded += page.rows.length;
					button
						.prop("hidden", previewRowsLoaded >= page.total_rows)
						.prop("disabled", false);
					dialog.fields_dict.csv_preview.$wrapper
						.find("[data-csv-preview-count]")
						.text(__("Showing {0} of {1} rows", [previewRowsLoaded, page.total_rows]));
				} catch (error) {
					button.prop("disabled", false);
					frappe.msgprint({
						message: error.message || __("Unable to load more CSV rows."),
						indicator: "red",
					});
				}
			});
	};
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
					if (!previewed) return;
					previewed = false;
					previewResult = null;
					previewTaskId = null;
					dialog.fields_dict.csv_preview.$wrapper.empty();
					dialog.set_primary_action(__("Preview"), dialog.primary_action);
					dialog.get_primary_btn().prop("disabled", false);
				},
			},
			{
				fieldname: "csv_preview",
				fieldtype: "HTML",
			},
		],
		primary_action_label: __("Preview"),
		primary_action: async () => {
			const primaryButton = dialog.get_primary_btn();
			if (previewed) {
				primaryButton.prop("disabled", true);
				try {
					// @dokos
					const response = previewTaskId
						? await frappe.xcall(
								"frappe.email.doctype.email_group.email_group.queue_csv_import_from_preview",
								{ task_id: previewTaskId },
							)
						: await frappe.xcall(
								"frappe.email.doctype.email_group.email_group.add_csv_import",
								{
									email_group: frm.doc.name,
									csv_content: csvContent,
									email_column: previewResult.email_column,
								},
							);
					if (response.queued) {
						dialog.hide();
						frappe.show_alert({
							message: __("Import started in the background."),
							indicator: "blue",
						});
						frappe.set_route("background-task", response.task_id);
						return;
					}
					const result = response.result || response;
					renderPreview(result);
					previewed = false;
					previewResult = null;
					dialog.set_primary_action(__("Done"), () => {
						dialog.hide();
						frm.reload_doc();
					});
					primaryButton.prop("disabled", false);
				} catch (error) {
					frappe.msgprint({
						message: error.message || __("Unable to import this CSV file."),
						indicator: "red",
					});
					primaryButton.prop("disabled", false);
				}
				return;
			}

			if (!csvContent) {
				frappe.msgprint(__("Choose a CSV file first."));
				return;
			}

			const selectedColumn = dialog.get_value("email_column");
			if (!dialog.fields_dict.email_column.df.hidden && !selectedColumn) {
				frappe.msgprint(__("Choose the column that contains email addresses."));
				return;
			}

			primaryButton.prop("disabled", true);
			try {
				const response = await frappe.xcall(
					"frappe.email.doctype.email_group.email_group.queue_csv_preview",
					{
						email_group: frm.doc.name,
						csv_content: csvContent,
						email_column: selectedColumn ? Number.parseInt(selectedColumn, 10) : null,
					},
				);
				if (response.needs_column_selection) {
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
					return;
				}
				let result;
				if (response.queued) {
					previewTaskId = response.task_id;
					dialog.fields_dict.csv_preview.$wrapper.html(
						`<p>${__("Preparing CSV preview…")}</p>`,
					);
					primaryButton.text(__("Preparing preview…"));
					while (true) {
						await new Promise((resolve) => setTimeout(resolve, 1000));
						const page = await frappe.xcall(
							"frappe.email.doctype.email_group.email_group.get_csv_import_report",
							{ task_id: previewTaskId, start: 0, page_length: 50 },
						);
						if (page.status === "Failed" || page.status === "Cancelled") {
							throw new Error(__("Unable to prepare the CSV preview."));
						}
						if (page.status === "Completed") {
							result = page;
							break;
						}
					}
					result.background_threshold = response.background_threshold;
				} else {
					result = response.result;
					result.background_threshold = response.background_threshold;
				}

				renderPreview(result);
				previewResult = result;
				previewed = true;
				dialog.set_primary_action(
					result.total_rows >= result.background_threshold
						? __("Import {0} eligible addresses in background", [
								result.counts.admissible,
							])
						: __("Add {0} eligible addresses", [result.counts.admissible]),
					dialog.primary_action,
				);
				primaryButton.prop("disabled", !result.counts.admissible);
			} catch (error) {
				frappe.msgprint({
					message: error.message || __("Unable to preview this CSV file."),
					indicator: "red",
				});
			} finally {
				if (!previewed) primaryButton.prop("disabled", false);
			}
		},
	});

	dialog.fields_dict.file_picker.$wrapper.html(`
		<label class="control-label">${__("CSV File")}</label>
		<input type="file" class="form-control h-25" accept=".csv,text/csv" data-csv-file>
		<p class="text-muted small">${__("Use a UTF-8 CSV file with a header row. Commas and semicolons are supported.")}</p>
	`);
	dialog.show();
	dialog.fields_dict.file_picker.$wrapper
		.find("[data-csv-file]")
		.on("change", async function () {
			const file = this.files?.[0];
			csvContent = "";
			previewed = false;
			previewResult = null;
			previewTaskId = null;
			dialog.fields_dict.csv_preview.$wrapper.empty();
			dialog.set_df_property("email_column", "hidden", 1);
			dialog.set_df_property("email_column", "options", "");
			dialog.set_value("email_column", "");
			dialog.set_primary_action(__("Preview"), dialog.primary_action);
			dialog.get_primary_btn().prop("disabled", false);
			if (!file) return;
			if (!file.name.toLowerCase().endsWith(".csv")) {
				this.value = "";
				frappe.msgprint(__("Choose a CSV file."));
				return;
			}
			try {
				csvContent = await file.text();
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
			const rows = await frappe.xcall("frappe.client.get_list", {
				doctype: values.source_doctype,
				fields: ["name"],
				filters,
				limit_page_length: 500,
			});
			if (!rows.length) {
				frappe.msgprint(__("No document matches these filters."));
				return;
			}
			dialog.hide();
			frappe.email_group_dialog.show({
				doctype: values.source_doctype,
				docnames: rows.map((row) => row.name),
				email_group: frm.doc.name,
				selection_read_only: Boolean(values.keep_updated),
				preselect_admissible: true,
				on_added: async () => {
					if (values.keep_updated) {
						await frappe.xcall("frappe.client.set_value", {
							doctype: "Email Group",
							name: frm.doc.name,
							fieldname: {
								import_doctype: values.source_doctype,
								import_filters: JSON.stringify(filters),
								auto_update: 1,
								membership_mode: "Dynamic",
							},
						});
					}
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
		filter_group = new frappe.ui.FilterGroup({
			parent: $wrapper,
			doctype,
		});
		filter_group.wrapper.find(".apply-filters").hide();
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
			const rows = await frappe.xcall("frappe.client.get_list", {
				doctype: "Email Group Member",
				fields: ["name"],
				filters: {
					email_group: source_email_group,
					membership_status: "Active",
					unsubscribed: 0,
				},
				limit_page_length: 500,
			});
			if (!rows.length) {
				frappe.msgprint(__("The source mailing list has no active members."));
				return;
			}
			frappe.email_group_dialog.show({
				doctype: "Email Group Member",
				docnames: rows.map((row) => row.name),
				email_group: frm.doc.name,
				source_email_group,
				on_added: () => frm.reload_doc(),
			});
		},
		__("Add from a mailing list"),
		__("Preview"),
	);
}
