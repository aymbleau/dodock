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
function setup_email_group_dashboard(frm, container) {
	// @dokos
	clearTimeout(frm._email_group_sync_timer);
	const escape = (value) => frappe.utils.escape_html(String(value || ""));
	container.html(`
		<div class="email-group-dashboard" data-category="All" data-start="0">
			<div class="email-group-dashboard__indicators">
				<!-- @dokos -->
				<button type="button" class="email-group-dashboard__active-members" data-open-active-members><span>${__("Active Members")}</span><strong data-count="active">—</strong><small>${__("including {0} generic addresses", ["<span data-count='generic'>—</span>"])}</small></button>
				<div><span>${__("Unsubscribed")}</span><strong data-count="unsubscribed">—</strong><small>${__("Not automatically re-subscribed")}</small></div>
				<div><span>${__("Synchronization Failures")}</span><strong data-count="failed-sources">—</strong><small>${__("Sources with a failed last run")}</small></div>
				<button type="button" class="email-group-dashboard__last-sync" data-open-sync-tab><span>${__("Last Synchronization")}</span><strong data-last-sync>${__("Not synchronized")}</strong><small data-last-sync-summary></small></button>
			</div>
			<!-- @dokos -->
			<div class="email-group-dashboard__empty-state" data-empty-add-from hidden>
				<h3>${__("Add people to your mailing list")}</h3>
				<p>${__("Choose a source to preview eligible people before adding them.")}</p>
				<div class="email-group-dashboard__source-cards">
					<button type="button" class="email-group-dashboard__source-card" data-empty-source="customer-group" hidden>
						<strong>${__("From a customer group")}</strong>
						<span>${__("Include customers and their contacts, with child groups if needed.")}</span>
						<small>${__("Recommended")}</small>
					</button>
					<button type="button" class="email-group-dashboard__source-card" data-empty-source="filter">
						<strong>${__("From a custom filter")}</strong>
						<span>${__("Choose a document type and define who to include.")}</span>
					</button>
					<!-- @dokos -->
					<button type="button" class="email-group-dashboard__source-card" data-empty-source="csv">
						<strong>${__("From a CSV file")}</strong>
						<span>${__("Preview email addresses from a CSV file.")}</span>
					</button>
				</div>
				<!-- @dokos -->
				${frappe.ui.button.html({ label: __("Add Subscribers"), icon: "user-plus", variant: "outline", disabled: !frm.perm[0]?.write, attrs: { "data-add-members": "" } })}
				<p class="text-muted small">${__("You can also add one person from a Contact, Customer, or Supplier form.")}</p>
			</div>
			<div class="email-group-dashboard__member-tools">
				<div class="email-group-dashboard__filters" role="group" aria-label="${__("Member filters")}">
					<button type="button" class="email-group-dashboard__filter is-active" data-category="All">${__("All")} <span data-count="all">—</span></button>
					<button type="button" class="email-group-dashboard__filter" data-category="Active">${__("Active")} <span data-count="active">—</span></button>
					<button type="button" class="email-group-dashboard__filter" data-category="Unsubscribed">${__("Unsubscribed")} <span data-count="unsubscribed">—</span></button>
					<button type="button" class="email-group-dashboard__filter" data-category="Generic">${__("Generic")} <span data-count="generic">—</span></button>
				</div>
				<div class="email-group-dashboard__search-tools">
					<input type="search" class="form-control input-sm" data-search placeholder="${__("Search members")}" aria-label="${__("Search members")}">
					${frappe.ui.button.html({ label: __("Filter"), icon: "list-filter", variant: "outline", css_class: "email-group-dashboard__open-filters", attrs: { "data-open-member-filters": "" } })}
				</div>
				<!-- @dokos -->
				<div class="email-group-dashboard__member-actions">
					${frappe.ui.button.html({ label: __("Add Subscribers"), icon: "user-plus", variant: "outline", disabled: !frm.perm[0]?.write, attrs: { "data-add-members": "" } })}
					${frappe.ui.button.html({ label: __("Remove Selected"), icon: "user-round-minus", variant: "outline", disabled: true, attrs: { "data-remove-members": "" } })}
				</div>
			</div>
			<div class="email-group-dashboard__table-wrap">
				<table class="table email-group-dashboard__table">
					<thead><tr><th><input type="checkbox" data-select-all aria-label="${__("Select all visible members")}"></th><th>${__("Member")}</th><th>${__("Linked To")}</th><th>${__("Origin")}</th><th>${__("Status")}</th></tr></thead>
					<tbody data-members><tr><td colspan="5" class="text-muted text-center">${__("Loading…")}</td></tr></tbody>
				</table>
			</div>
			<div class="email-group-dashboard__table-footer"><span data-result-count></span><span data-selection-summary hidden><span data-selected-count>0</span> ${__("selected")} <button type="button" class="btn btn-link btn-xs" data-clear-selection>${__("Clear")}</button></span><button type="button" class="btn btn-default btn-sm" data-load-more hidden>${__("Load More")}</button></div>
			</div>
	`);
	frm.fields_dict.synchronization_dashboard.$wrapper.html(`
		<div class="email-group-dashboard__sync">
			<div class="email-group-dashboard__sync-tools">
				${frappe.ui.button.html({ label: __("Synchronize Now"), icon: "refresh-cw", variant: "solid", attrs: { "data-run-sync": "" } })}
				${frappe.ui.button.html({ label: __("Refresh"), icon: "rotate-cw", variant: "outline", attrs: { "data-refresh-sync": "" } })}
				<span class="text-muted" data-sync-status></span>
			</div>
			<div class="text-muted" data-sync-failures></div>
			<div class="email-group-dashboard__table-wrap"><table class="table email-group-dashboard__table"><thead><tr><th>${__("Source")}</th><th>${__("Status")}</th><th>${__("Last Run")}</th><th>${__("Summary / Error")}</th></tr></thead><tbody data-sync-sources></tbody></table></div>
			<h4>${__("Recent Synchronizations")}</h4>
			<div class="email-group-dashboard__table-wrap"><table class="table email-group-dashboard__table"><thead><tr><th>${__("Date")}</th><th>${__("Trigger")}</th><th>${__("Status")}</th><th>${__("Entries")}</th><th>${__("Exits")}</th><th>${__("Exclusions")}</th><th>${__("Errors")}</th><th>${__("Actions")}</th></tr></thead><tbody data-sync-runs><tr><td colspan="8" class="text-muted text-center">${__("Loading…")}</td></tr></tbody></table></div>
		</div>
	`);
	frm.fields_dict.sends_dashboard.$wrapper.html("<div data-newsletters></div>");

	const root = container.find(".email-group-dashboard");
	// @dokos
	const syncRoot = frm.fields_dict.synchronization_dashboard.$wrapper;
	let query = {
		category: "All",
		search: "",
		legal_basis: "",
		legal_basis_source: "",
		origin_type: "",
		relationship: "",
		start: 0,
	};
	let total = 0;
	let loading = false;
	let requestId = 0;
	const selectedMembers = new Set();

	// @dokos
	const formatDateTime = (value) => (value ? frappe.datetime.str_to_user(value) : __("—"));
	// @dokos
	root.on("click.emailGroupDashboard", "[data-open-active-members]", () => {
		frappe.set_route("List", "Email Group Member", {
			email_group: frm.doc.name,
			membership_status: "Active",
			unsubscribed: 0,
		});
	});
	// @dokos
	root.on("click.emailGroupDashboard", "[data-open-sync-tab]", () => {
		frm.fields_dict.synchronization_dashboard.tab.set_active();
	});

	// @dokos
	function renderMembers(members, append = false) {
		const rows = members.map((member) => {
			const linked = member.sources.find((source) => source.reference_name);
			const linkedText = linked
				? `<a href="/app/${escape(frappe.router.slug(linked.reference_doctype))}/${encodeURIComponent(linked.reference_name)}">${escape(linked.reference_name)}</a><small>${escape(__(linked.reference_doctype))}</small>`
				: member.contact_label || member.user_label
					? `<span>${escape(member.contact_label || member.user_label)}</span><small>${member.contact_label ? __("Contact") : __("User")}</small>`
					: escape("—");
			const origin = member.sources[0];
			// @dokos
			const originTheme = {
				Dynamic: "violet",
				Generic: "gray",
				Import: "cyan",
				Manual: "blue",
				Legacy: "amber",
				Synchronized: "violet",
			}[origin?.origin_type];
			const memberLabel =
				member.contact_label ||
				member.user_label ||
				(member.generic ? __("Generic Address") : "");
			const initials =
				memberLabel
					.split(/\s+/)
					.filter(Boolean)
					.slice(0, 2)
					.map((part) => Array.from(part)[0])
					.join("") || Array.from(member.email || "?")[0];
			const avatarImage = member.contact_image || member.user_image;
			const avatar = `<span class="es-avatar" data-size="md" data-theme="blue"><span class="es-avatar__fallback">${escape(initials)}</span>${avatarImage ? `<img src="${escape(avatarImage)}" alt="" loading="lazy">` : ""}</span>`;
			const status = member.unsubscribed
				? `<span class="es-badge" data-size="sm" data-theme="amber"><span class="es-badge__label">${__("Unsubscribed")}</span></span><small>${member.unsubscribed_on ? escape(formatDateTime(member.unsubscribed_on)) : ""}</small>`
				: member.membership_status === "Active"
					? `<span class="es-badge" data-size="sm" data-theme="green"><span class="es-badge__label">${__("Active")}</span></span>`
					: `<span class="es-badge" data-size="sm"><span class="es-badge__label">${__("Inactive")}</span></span>`;
			// @dokos
			return `<tr><td><input type="checkbox" data-select-member="${escape(member.name)}" aria-label="${__("Select {0}", [escape(member.email)])}" ${selectedMembers.has(member.name) ? "checked" : ""}></td><td><div class="email-group-dashboard__member">${avatar}<div><a class="email-group-dashboard__member-link" href="/app/email-group-member/${encodeURIComponent(member.name)}">${memberLabel ? `<div class="email-group-dashboard__member-name">${escape(memberLabel)}</div>` : ""}<div class="email-group-dashboard__email">${escape(member.email)}</div></a></div></div>${member.generic ? `<span class="es-badge" data-size="sm" data-theme="violet"><span class="es-badge__label">${__("Generic")}</span></span>` : ""}</td><td>${linkedText}</td><td>${origin ? `<span class="es-badge" data-size="sm"${originTheme ? ` data-theme="${originTheme}"` : ""}><span class="es-badge__label">${escape(__(origin.origin_type))}</span></span><small>${origin.started_on ? escape(formatDateTime(origin.started_on)) : "—"}</small>` : "—"}</td><td>${status}</td></tr>`;
		});
		const tbody = root.find("[data-members]");
		if (append) tbody.append(rows.join(""));
		else
			tbody.html(
				rows.length
					? rows.join("")
					: `<tr><td colspan="5" class="text-muted text-center">${__("No members found")}</td></tr>`,
			);
		tbody.find("img").on("error.emailGroupDashboard", function () {
			$(this).remove();
		});
		updateSelectionSummary();
	}

	// @dokos
	function updateSelectionSummary() {
		root.find("[data-selected-count]").text(selectedMembers.size);
		root.find("[data-selection-summary]").prop("hidden", selectedMembers.size === 0);
		// @dokos
		root.find("[data-remove-members]").prop(
			"disabled",
			selectedMembers.size === 0 || !frm.perm[0]?.write,
		);
		const visible = root.find("[data-select-member]");
		const checked = visible.length > 0 && visible.filter(":checked").length === visible.length;
		root.find("[data-select-all]").prop("checked", checked);
	}

	// @dokos
	function renderAuxiliary(data) {
		const sources = data.sources || [];
		const latest = sources.find((source) => source.last_sync_at);
		root.find('[data-count="active"]').text(data.counts.active);
		root.find('[data-count="unsubscribed"]').text(data.counts.unsubscribed);
		root.find('[data-count="generic"]').text(data.counts.generic);
		root.find('[data-count="all"]').text(data.counts.all);
		root.find('[data-count="failed-sources"]').text(data.failed_sources);
		root.find("[data-last-sync]").text(
			data.synchronization?.started_at
				? formatDateTime(data.synchronization.started_at)
				: latest
					? formatDateTime(latest.last_sync_at)
					: __("Not synchronized"),
		);
		root.find("[data-last-sync-summary]").text(
			data.synchronization?.name
				? __("{0} successful · {1} failed", [
						data.synchronization.entries || 0,
						data.synchronization.errors || 0,
					])
				: __("Open synchronization history"),
		);
		frm.fields_dict.synchronization_dashboard.$wrapper
			.find("[data-sync-failures]")
			.text(
				data.failed_sources
					? __("{0} source(s) failed during their last synchronization.", [
							data.failed_sources,
						])
					: __("No source synchronization failures."),
			);
		frm.fields_dict.synchronization_dashboard.$wrapper.find("[data-sync-sources]").html(
			sources.length
				? sources
						.map((source) => {
							const summary = [source.last_sync_summary, source.last_sync_error]
								.filter(Boolean)
								.join(" · ");
							return `<tr><td>${escape(__(source.source_doctype))}</td><td>${escape(__(source.last_sync_status || "Never Synced"))}</td><td>${escape(formatDateTime(source.last_sync_at))}</td><td>${escape(summary || "—")}</td></tr>`;
						})
						.join("")
				: `<tr><td colspan="4" class="text-muted text-center">${__("No synchronization sources")}</td></tr>`,
		);
		refreshSyncHistory();
		const newsletters = data.newsletters || [];
		frm.fields_dict.sends_dashboard.tab.toggle(data.newsletters_available);
		frm.fields_dict.sends_dashboard.$wrapper.find("[data-newsletters]").html(
			newsletters.length
				? `
			<div class="email-group-dashboard__table-wrap"><table class="table email-group-dashboard__table"><thead><tr><th>${__("Newsletter")}</th><th>${__("Status")}</th><th>${__("Last Modified")}</th></tr></thead><tbody>${newsletters.map((newsletter) => `<tr><td><a href="/app/newsletter/${encodeURIComponent(newsletter.name)}">${escape(newsletter.title || newsletter.name)}</a></td><td>${escape(newsletter.status || "—")}</td><td>${escape(formatDateTime(newsletter.modified))}</td></tr>`).join("")}</tbody></table></div>
		`
				: `<p class="text-muted">${__("No linked newsletters")}</p>`,
		);
	}

	// @dokos
	function refreshSyncHistory() {
		frappe
			.xcall("frappe.email.doctype.email_group.email_group.get_email_group_sync_logs", {
				email_group: frm.doc.name,
			})
			.then((rows) => {
				const active = rows.some((row) => ["Queued", "Running"].includes(row.status));
				syncRoot
					.find("[data-sync-status]")
					.text(active ? __("Synchronization in progress") : "");
				syncRoot.find("[data-run-sync]").prop("disabled", active);
				syncRoot
					.find("[data-sync-runs]")
					.html(
						rows.length
							? rows
									.map(
										(row) =>
											`<tr><td>${escape(formatDateTime(row.started_at))}</td><td>${escape(__(row.trigger))}</td><td>${escape(__(row.status))}</td><td>${row.entries || 0}</td><td>${row.exits || 0}</td><td>${row.exclusions || 0}</td><td>${row.errors || 0}</td><td><button type="button" class="btn btn-link btn-xs" data-view-sync-log="${escape(row.name)}">${__("View Log")}</button>${["Failed", "Interrupted"].includes(row.status) ? ` <button type="button" class="btn btn-link btn-xs" data-retry-sync-log="${escape(row.name)}">${__("Retry")}</button>` : ""}</td></tr>`,
									)
									.join("")
							: `<tr><td colspan="8" class="text-muted text-center">${__("No synchronization runs yet")}</td></tr>`,
					);
				if (active && document.body.contains(syncRoot[0])) {
					clearTimeout(frm._email_group_sync_timer);
					frm._email_group_sync_timer = setTimeout(refreshSyncHistory, 5000);
				}
			})
			.catch((error) => {
				syncRoot
					.find("[data-sync-runs]")
					.html(
						`<tr><td colspan="8" class="text-danger text-center">${escape(error.message || __("Could not load synchronization history."))}</td></tr>`,
					);
			});
	}

	// @dokos
	syncRoot
		.off("click.emailGroupSync")
		.on("click.emailGroupSync", "[data-refresh-sync]", refreshSyncHistory);
	syncRoot.on("click.emailGroupSync", "[data-run-sync]", async () => {
		const button = syncRoot.find("[data-run-sync]").prop("disabled", true);
		try {
			const result = await frappe.xcall(
				"frappe.email.doctype.email_group.email_group.synchronize_email_group_now",
				{ email_group: frm.doc.name },
			);
			if (!result.queued)
				frappe.show_alert({
					message: __("A synchronization is already queued or running."),
					indicator: "orange",
				});
			else frappe.show_alert({ message: __("Synchronization queued."), indicator: "blue" });
			refreshSyncHistory();
		} catch (error) {
			button.prop("disabled", false);
			frappe.msgprint(error.message || __("Could not start synchronization."));
		}
	});
	syncRoot.on("click.emailGroupSync", "[data-view-sync-log]", async (event) => {
		const log = await frappe.xcall(
			"frappe.email.doctype.email_group.email_group.get_email_group_sync_log",
			{ log_name: event.currentTarget.dataset.viewSyncLog },
		);
		let details = log.details || "{}";
		try {
			details = JSON.stringify(JSON.parse(details), null, 2);
		} catch (error) {
			details = log.details || "{}";
		}
		const errors = log.error_details
			? `<h5>${__("Errors")}</h5><pre>${escape(log.error_details)}</pre>`
			: "";
		frappe.msgprint({
			title: __("Synchronization Log"),
			wide: true,
			message: `<pre>${escape(details)}</pre>${errors}`,
		});
	});
	syncRoot.on("click.emailGroupSync", "[data-retry-sync-log]", async (event) => {
		try {
			await frappe.xcall(
				"frappe.email.doctype.email_group.email_group.retry_email_group_sync",
				{ log_name: event.currentTarget.dataset.retrySyncLog },
			);
			refreshSyncHistory();
		} catch (error) {
			frappe.msgprint(error.message || __("Could not retry synchronization."));
		}
	});
	refreshSyncHistory();

	// @dokos
	async function loadMembers(append = false) {
		if (append && loading) return;
		loading = true;
		const currentRequest = ++requestId;
		const start = append ? query.start : 0;
		root.find("[data-load-more]").prop("disabled", true);
		try {
			const data = await frappe.xcall(
				"frappe.email.doctype.email_group.email_group.get_dashboard_data",
				{
					email_group: frm.doc.name,
					category: query.category,
					search: query.search,
					legal_basis: query.legal_basis,
					legal_basis_source: query.legal_basis_source,
					origin_type: query.origin_type,
					relationship: query.relationship,
					start,
					page_length: 20,
				},
			);
			if (currentRequest !== requestId) return;
			total = data.total;
			query.start = start + data.members.length;
			if (!append) renderMembers(data.members);
			else renderMembers(data.members, true);
			if (!append || start === 0) renderAuxiliary(data);
			root.attr("data-empty", data.counts.all === 0 ? "true" : "false");
			root.find("[data-empty-add-from]").prop("hidden", data.counts.all !== 0);
			root.find("[data-result-count]").text(__("Showing {0} of {1}", [query.start, total]));
			root.find("[data-load-more]")
				.prop("hidden", query.start >= total)
				.prop("disabled", false);
		} catch (error) {
			if (currentRequest !== requestId) return;
			root.find("[data-members]").html(
				`<tr><td colspan="5" class="text-danger text-center">${__("Could not load mailing list data")}</td></tr>`,
			);
			root.find("[data-load-more]").prop("hidden", true);
			frappe.show_alert({
				message: error.message || __("Could not load mailing list data"),
				indicator: "red",
			});
		} finally {
			if (currentRequest === requestId) loading = false;
		}
	}

	// @dokos
	root.on(
		"click.emailGroupDashboard",
		".email-group-dashboard__filter[data-category]",
		function () {
			query.category = $(this).data("category");
			query.start = 0;
			selectedMembers.clear();
			root.attr("data-category", query.category);
			root.find(".email-group-dashboard__filter").removeClass("is-active");
			$(this).addClass("is-active");
			loadMembers(false);
		},
	);

	// @dokos
	root.on(
		"input.emailGroupDashboard",
		"[data-search]",
		frappe.utils.debounce(() => {
			query.search = root.find("[data-search]").val();
			query.start = 0;
			selectedMembers.clear();
			loadMembers(false);
		}, 250),
	);

	// @dokos
	root.on("click.emailGroupDashboard", "[data-load-more]", () => loadMembers(true));

	// @dokos
	root.on("click.emailGroupDashboard", '[data-empty-source="filter"]', () =>
		open_add_from_dialog(frm),
	);

	// @dokos
	root.on("click.emailGroupDashboard", '[data-empty-source="csv"]', () =>
		open_csv_import_dialog(frm),
	);

	// @dokos
	root.on("click.emailGroupDashboard", '[data-empty-source="customer-group"]', () => {
		const source = frm.__email_group_add_from_sources?.find(
			(item) => item.key === "customer_group",
		);
		if (source) open_add_from_source_dialog(frm, source);
	});

	// @dokos
	root.on("click.emailGroupDashboard", "[data-open-member-filters]", () => {
		const dialog = new frappe.ui.Dialog({
			title: __("Filter Members"),
			fields: [
				{
					fieldname: "legal_basis",
					fieldtype: "Select",
					label: __("Legal Basis"),
					options:
						"\nConsent (Opt-In)\nLegitimate Interest\nContractual Necessity\nLegacy - Undocumented",
				},
				{
					fieldname: "legal_basis_source",
					fieldtype: "Select",
					label: __("Legal Basis Source"),
					options: "\nList Default\nExplicit\nHistorical",
				},
				{
					fieldname: "origin_type",
					fieldtype: "Select",
					label: __("Origin"),
					options: "\nDynamic\nGeneric\nImport\nManual\nSynchronized\nLegacy",
				},
				{
					fieldname: "relationship",
					fieldtype: "Select",
					label: __("Linked To"),
					options: "\nContact\nUser\nUnlinked",
				},
			],
			primary_action_label: __("Apply"),
			primary_action(values) {
				query.legal_basis = values.legal_basis || "";
				query.legal_basis_source = values.legal_basis_source || "";
				query.origin_type = values.origin_type || "";
				query.relationship = values.relationship || "";
				query.start = 0;
				selectedMembers.clear();
				root.find("[data-open-member-filters]").toggleClass(
					"has-active-filter",
					Boolean(
						query.legal_basis ||
						query.legal_basis_source ||
						query.origin_type ||
						query.relationship,
					),
				);
				loadMembers(false);
				dialog.hide();
			},
		});
		dialog.set_values({
			legal_basis: query.legal_basis,
			legal_basis_source: query.legal_basis_source,
			origin_type: query.origin_type,
			relationship: query.relationship,
		});
		dialog.show();
	});

	// @dokos
	root.on("change.emailGroupDashboard", "[data-select-member]", function () {
		const name = $(this).data("select-member");
		if (this.checked) selectedMembers.add(name);
		else selectedMembers.delete(name);
		updateSelectionSummary();
	});

	// @dokos
	root.on("change.emailGroupDashboard", "[data-select-all]", function () {
		root.find("[data-select-member]").each((_, checkbox) => {
			checkbox.checked = this.checked;
			const name = $(checkbox).data("select-member");
			if (this.checked) selectedMembers.add(name);
			else selectedMembers.delete(name);
		});
		updateSelectionSummary();
	});

	// @dokos
	root.on("click.emailGroupDashboard", "[data-clear-selection]", () => {
		selectedMembers.clear();
		root.find("[data-select-member], [data-select-all]").prop("checked", false);
		updateSelectionSummary();
	});

	// @dokos
	root.on("click.emailGroupDashboard", "[data-add-members]", () => open_add_from_menu(frm));

	// @dokos
	root.on("click.emailGroupDashboard", "[data-remove-members]", () => {
		if (!selectedMembers.size) return;
		frappe.confirm(
			__("Remove {0} selected member(s) from this mailing list?", [selectedMembers.size]),
			async () => {
				try {
					const result = await frappe.xcall(
						"frappe.email.doctype.email_group.email_group.remove_email_group_members",
						{ email_group: frm.doc.name, member_names: [...selectedMembers] },
					);
					frappe.show_alert({
						message: __("{0} member(s) removed from this mailing list.", [
							result.removed,
						]),
						indicator: "green",
					});
					selectedMembers.clear();
					loadMembers(false);
				} catch (error) {
					frappe.msgprint(error.message || __("Could not remove selected members."));
				}
			},
		);
	});

	// @dokos
	loadMembers(false);
}

// @dokos
async function setup_email_group_add_from_sources(frm) {
	frm.__email_group_add_from_sources = [];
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
