// Copyright (c) 2026, Dokos SAS and contributors
// License: MIT. See LICENSE

import { startEmailGroupSync } from "./sync.js";
// @dokos
import { setupMemberFilters } from "./member_filters.js";
// @dokos
import { pageBounds } from "./pagination.mjs";
// @dokos
import { formatFilterSnapshot } from "./filter_format.mjs";
import { sourceSyncMessage, syncLogMessage } from "./sync_messages.mjs";

export function setupEmailGroupDashboard(frm, container, actions) {
	// @dokos
	const emailGroupName = frm.doc.name;
	const escape = value => frappe.utils.escape_html(String(value || ""));
	const root = container.find(".email-group-dashboard");
	frm.fields_dict.sends_dashboard.$wrapper.html("<div data-newsletters></div>");

	const syncField = frm.fields_dict.synchronization_dashboard;
	const syncDashboard = frappe.email_group_dashboard.mountSync(
		syncField.$wrapper[0],
		{
			refresh: refreshSyncHistory,
			run: runSync,
			viewLog: viewSyncLog,
			retryLog: retrySyncLog,
			cancelLog: cancelSyncLog
		},
		Boolean(frm.perm[0]?.write)
	);
	frm._email_group_sync_dashboard = syncDashboard;
	const syncState = syncDashboard.state;
	frm._email_group_run_sync = runSync;
	let query = {
		category: "All",
		search: "",
		legal_basis: "",
		legal_basis_source: "",
		dashboard_filters: [],
		relationship: "",
		page_length: 20,
		start: 0
	};
	let total = 0;
	let loading = false;
	let requestId = 0;
	const selectedMembers = new Set();

	// @dokos
	const pageSizes = new frappe.ui.TabButtons({
		label: __("Page Size"),
		options: [20, 50, 100, 500].map(value => ({ label: String(value), value })),
		value: query.page_length,
		on_change: value => {
			query.page_length = value;
			query.start = 0;
			loadMembers();
		},
	});
	root.find("[data-page-size]").append(pageSizes.$el);

	// @dokos
	frm._email_group_member_filters = setupMemberFilters(root.find("[data-member-filter-group]"), filters => {
		query.dashboard_filters = filters.map(([, field, operator, value]) => [field, operator, value]);
		query.start = 0;
		selectedMembers.clear();
		loadMembers();
	});

	// @dokos
	const formatDateTime = value => (value ? frappe.datetime.str_to_user(value) : __("—"));
	// @dokos
	const formatOriginDate = value => moment.tz(value, frappe.defaultDatetimeFormat, frappe.boot.time_zone.system)
		.tz(frappe.boot.time_zone.user)
		.locale(frappe.boot.lang)
		.format("D MMM YYYY");
	// @dokos
	root.on("click.emailGroupDashboard", "[data-open-active-members]", () => {
		frappe.set_route("List", "Email Group Member", {
			email_group: frm.doc.name,
			membership_status: "Active",
			unsubscribed: 0,
			mailbox_not_found: 0
		});
	});
	// @dokos
	root.on("click.emailGroupDashboard", "[data-open-sync-tab]", () => {
		frm.fields_dict.synchronization_dashboard.tab.set_active();
	});
	// @dokos
	root.on("click.emailGroupDashboard", "[data-open-error-members]", () => {
		root.find('[data-category="Error"]').trigger("click");
	});

	// @dokos
	function renderMembers(members) {
		const rows = members.map(member => {
			// @dokos
			const chevron = `<span class="email-group-dashboard__source-chevron" aria-hidden="true">${frappe.utils.icon(
				"chevron-right",
				"sm"
			)}</span>`;
			const linked = member.sources.find(source => source.reference_name);
			const linkedLabel =
				linked?.reference_doctype === "Contact"
					? member.contact_label
					: linked?.reference_doctype === "User"
					? member.user_label
					: linked?.reference_name;
			const linkedText = linked
				? `<a href="/desk/${escape(
						frappe.router.slug(linked.reference_doctype)
				  )}/${encodeURIComponent(linked.reference_name)}">${escape(
						linkedLabel || linked.reference_name
				  )}</a><small>${escape(__(linked.reference_doctype))}</small>`
				: member.contact_label || member.user_label
				? `<span>${escape(member.contact_label || member.user_label)}</span><small>${
						member.contact_label ? __("Contact") : __("User")
				  }</small>`
				: escape("—");
			// @dokos
			const sourceTheme = {
				Dynamic: "violet",
				Filter: "blue",
				Generic: "gray",
				Import: "cyan",
				Manual: "blue",
				Legacy: "amber",
				Synchronized: "violet"
			};
			// @dokos
			const sourceDetails = member.sources
				.map(source => {
					// @dokos
					const sourceStatus = source.active
						? __("Active origin")
						: __("Inactive origin");
					const displayOrigin =
						["Manual", "Generic"].includes(source.origin_type) &&
						source.filter_snapshot
							? "Filter"
							: source.origin_type;
					// @dokos
					const originLabel =
						displayOrigin === "Filter"
							? __("Filter")
							: __(displayOrigin, null, "Email Group Member Source");
					const label = source.active
						? originLabel
						: __("{0} (inactive)", [originLabel]);
					const sourceLink = source.source
						? `<a href="/desk/${escape(
								frappe.router.slug("Email Group Source")
						  )}/${encodeURIComponent(source.source)}">${escape(source.source)}</a>`
						: "";
					// @dokos
					const formattedFilters = source.filter_snapshot
						? formatFilterSnapshot(
								source.filter_snapshot,
								source.reference_doctype,
								__,
								(doctype, field) => {
									const meta = frappe.get_meta(doctype);
									return meta?.fields?.find(item => item.fieldname === field);
								}
						  )
						: null;
					// @dokos
					const filterDetails = source.filter_snapshot
						? `<details class="email-group-dashboard__criteria-details"><summary>${escape(
								__("Filter criteria")
						  )}${chevron}</summary>${
								formattedFilters === null
									? `<pre>${escape(source.filter_snapshot)}</pre>`
									: formattedFilters.length
									? `<ul class="email-group-dashboard__filter-criteria">${formattedFilters
											.map(filter => `<li>${escape(filter)}</li>`)
											.join("")}</ul>`
									: `<small>${escape(__("No filters"))}</small>`
						  }</details>`
						: source.origin_type === "Legacy"
						? `<small>${escape(__("Historical origin details unavailable"))}</small>`
						: "";
					// @dokos
					const content = `<div class="email-group-dashboard__source">${
						sourceLink ? `<span>${sourceLink}</span>` : ""
					}${source.started_by ? `<small>${escape(source.started_by)}</small>` : ""}<small>${escape(sourceStatus)}</small>${
						source.import_filename
							? `<small>${escape(__("File"))}: ${escape(
									source.import_filename
							  )}</small>`
							: ""
					}${filterDetails}</div>`;
					// @dokos
					return `<details class="email-group-dashboard__origin-details"><summary><span class="email-group-dashboard__origin-label"><span class="email-group-dashboard__origin-heading"><span class="es-badge" data-size="sm"${
						sourceTheme[displayOrigin] ? ` data-theme="${sourceTheme[displayOrigin]}"` : ""
					}><span class="es-badge__label">${escape(label)}</span></span>${chevron}</span>${
						source.started_on ? `<small>${escape(formatOriginDate(source.started_on))}</small>` : ""
					}</span></summary>${content}</details>`;
				})
				.join("");
			// @dokos
			const sources = sourceDetails
				? `<div class="email-group-dashboard__origins">${sourceDetails}</div>`
				: "—";
			const memberLabel =
				member.contact_label ||
				member.member_label ||
				member.user_label ||
				(member.generic ? member.email : "");
			const initials =
				memberLabel
					.split(/\s+/)
					.filter(Boolean)
					.slice(0, 2)
					.map(part => Array.from(part)[0])
					.join("") || Array.from(member.email || "?")[0];
			const avatarImage = member.contact_image || member.user_image;
			const avatarContent = avatarImage
				? `<img src="${escape(avatarImage)}" alt="${escape(initials)}" loading="lazy">`
				: `<span class="es-avatar__fallback">${escape(initials)}</span>`;
			const avatar = `<span class="es-avatar" data-size="md" data-theme="blue">${avatarContent}</span>`;

			// @dokos
			const unsubscribedBadge = `<span class="es-badge" data-size="sm" data-theme="amber"><span class="es-badge__label">${__(
				"Unsubscribed"
			)}</span></span>`;
			// @dokos
			const status = member.unsubscribed
				? member.unsubscribed_on
					? `<details class="email-group-dashboard__disclosure"><summary>${unsubscribedBadge}${chevron}</summary><small>${escape(
							formatDateTime(member.unsubscribed_on)
					  )}</small></details>`
					: unsubscribedBadge
				: member.mailbox_not_found
				? `<span class="es-badge" data-size="sm" data-theme="red"><span class="es-badge__label">${__(
						"Mailbox Not Found"
				  )}</span></span>`
				: member.membership_status === "Active"
				? `<span class="es-badge" data-size="sm" data-theme="green"><span class="es-badge__label">${__(
						"Active"
				  )}</span></span>`
				: `<span class="es-badge" data-size="sm"><span class="es-badge__label">${__(
						"Inactive"
				  )}</span></span>`;

			// @dokos
			const legalBasis = `<details class="email-group-dashboard__disclosure email-group-dashboard__legal-basis"><summary><span>${escape(
				member.legal_basis ? __(member.legal_basis, null, "Email Group") : "—"
			)}</span>${chevron}<span class="sr-only">${escape(
				__("Show legal basis details")
			)}</span></summary><small>${escape(
				member.legal_basis_source ? __(member.legal_basis_source) : "—"
			)} · ${escape(formatDateTime(member.legal_basis_recorded_on))}</small></details>`;

			return `<tr><td><input type="checkbox" data-select-member="${escape(
				member.name
			)}" aria-label="${__("Select {0}", [escape(member.email)])}" ${
				selectedMembers.has(member.name) ? "checked" : ""
			}></td><td><div class="email-group-dashboard__member">${avatar}<div><a class="email-group-dashboard__member-link" href="/desk/email-group-member/${encodeURIComponent(
				member.name
			)}" title="${__("View member details and history")}">${
				memberLabel
					? `<div class="email-group-dashboard__member-name">${escape(
							memberLabel
					  )}</div>`
					: ""
			}<div class="email-group-dashboard__email">${escape(
				member.generic && memberLabel === member.email ? __("Generic Address") : member.email
			)}</div></a></div></div>${
				member.generic
					? `<span class="es-badge" data-size="sm" data-theme="violet"><span class="es-badge__label">${__(
							"Generic",
							null,
							"Email Group Member Source"
					  )}</span></span>`
					: ""
			}</td><td>${linkedText}</td><td>${sources ||
				"—"}</td><td>${status}${legalBasis}${
				member.unsubscribed && member.mailbox_not_found
					? `<small>${__("Mailbox Not Found")}</small>`
					: ""
			}</td><td>${
				frm.perm[0]?.write
					? `<details class="email-group-dashboard__member-actions-menu"><summary aria-label="${__(
							"Actions for {0}",
							[escape(member.email)]
					  )}">···</summary><div>${
							member.mailbox_not_found
								? `<button type="button" data-reset-mailbox="${escape(
										member.name
								  )}">${__("Re-enable address")}</button>`
								: ""
					  }<button type="button" data-withdraw-member="${escape(member.name)}">${__(
							"Remove from list"
					  )}</button><button type="button" data-unsubscribe-member="${escape(
							member.name
					  )}">${__("Unsubscribe")}</button></div></details>`
					: ""
			}</td></tr>`;
		});
		const tbody = root.find("[data-members]");
		tbody.html(
				rows.length
					? rows.join("")
					: `<tr><td colspan="6" class="text-muted text-center">${__(
							"No members found"
					  )}</td></tr>`
			);
		tbody.find("img").on("error.emailGroupDashboard", function() {
			$(this).remove();
		});
		updateSelectionSummary();
	}

	// @dokos
	function updateSelectionSummary() {
		root.find("[data-selected-count]").text(selectedMembers.size);
		root.find("[data-selection-summary]").prop("hidden", selectedMembers.size === 0);
		// @dokos
		root.find("[data-bulk-toggle], [data-bulk-remove], [data-bulk-unsubscribe]").prop(
			"disabled",
			selectedMembers.size === 0 || !frm.perm[0]?.write
		);
		if (!selectedMembers.size || !frm.perm[0]?.write) {
			root.find("[data-bulk-options]").prop("hidden", true);
			root.find("[data-bulk-toggle]").attr("aria-expanded", "false");
		}
		const visible = root.find("[data-select-member]");
		const checkedCount = visible.filter(":checked").length;
		root.find("[data-select-all]")
			.prop("checked", visible.length > 0 && checkedCount === visible.length)
			.prop("indeterminate", checkedCount > 0 && checkedCount < visible.length);
	}

	// @dokos
	function renderAuxiliary(data) {
		const sources = data.sources || [];
		const latest = sources.find(source => source.last_sync_at);
		root.find('[data-count="active"]').text(data.counts.active);
		root.find('[data-count="unsubscribed"]').text(data.counts.unsubscribed);
		root.find('[data-count="error"]').text(data.counts.error);
		root.find('[data-count="generic"]').text(data.counts.generic);
		root.find('[data-count="all"]').text(data.counts.all);
		root.find('[data-count="failed-sources"]').text(data.failed_sources);
		root.find("[data-last-sync]").text(
			data.synchronization?.started_at
				? formatDateTime(data.synchronization.started_at)
				: latest
				? formatDateTime(latest.last_sync_at)
				: __("Not synchronized")
		);
		root.find("[data-last-sync-summary]").text(
			data.synchronization?.name
				? __("{0} entries · {1} errors", [
						data.synchronization.entries || 0,
						data.synchronization.errors || 0
				  ])
				: __("Open synchronization history")
		);
		syncState.failures = data.failed_sources
			? __("{0} source(s) failed during their last synchronization.", [data.failed_sources])
			: __("No source synchronization failures.");
		syncState.sources = sources;
		refreshSyncHistory();
		const newsletters = data.newsletters || [];
		frm.fields_dict.sends_dashboard.tab.toggle(data.newsletters_available);
		frm.fields_dict.sends_dashboard.$wrapper.find("[data-newsletters]").html(
			newsletters.length
				? `
			<div class="email-group-dashboard__table-wrap"><table class="table email-group-dashboard__table"><thead><tr><th>${__(
				"Newsletter"
			)}</th><th>${__("Status")}</th><th>${__(
						"Last Modified"
				  )}</th></tr></thead><tbody>${newsletters
						.map(
							newsletter =>
								`<tr><td><a href="/desk/newsletter/${encodeURIComponent(
									newsletter.name
								)}">${escape(
									newsletter.title || newsletter.name
								)}</a></td><td>${escape(
									newsletter.status || "—"
								)}</td><td>${escape(
									formatDateTime(newsletter.modified)
								)}</td></tr>`
						)
						.join("")}</tbody></table></div>
		`
				: `<p class="text-muted">${__("No linked newsletters")}</p>`
		);
	}

	// @dokos
	function refreshSyncHistory() {
		syncState.loading = true;
		syncState.error = "";
		return frappe
			.xcall("frappe.email.doctype.email_group.email_group.get_email_group_sync_logs", {
				email_group: frm.doc.name
			})
			.then(rows => {
				syncState.runs = rows;
				// @dokos
				if (frm.doc.name === emailGroupName) {
					frm._email_group_latest_sync = { name: emailGroupName, log: rows[0] || null };
					frm._email_group_update_preview_sync?.(rows[0] || null);
				}
				const wasActive = syncState.active;
				syncState.active = rows.some(row => ["Queued", "Running"].includes(row.status));
				if (!syncState.starting) {
					syncState.activity = rows.some(row => row.status === "Running")
						? __("Synchronization in progress")
						: syncState.active
						? __("Synchronization queued")
						: "";
				}
				syncState.loading = false;
				if (wasActive && !syncState.active) loadMembers();
				clearTimeout(frm._email_group_sync_timer);
				if (syncState.active && document.body.contains(syncField.$wrapper[0])) {
					frm._email_group_sync_timer = setTimeout(refreshSyncHistory, 5000);
				}
			})
			.catch(error => {
				syncState.loading = false;
				syncState.active = false;
				if (!syncState.starting) syncState.activity = "";
				syncState.error = error.message || __("Could not load synchronization history.");
			});
	}

	// @dokos
	function runSync() {
		return startEmailGroupSync(frm, syncState, refreshSyncHistory);
	}

	// @dokos
	async function viewSyncLog(logName) {
		const log = await frappe.xcall(
			"frappe.email.doctype.email_group.email_group.get_email_group_sync_log",
			{ log_name: logName }
		);
		let details = {};
		try {
			details = JSON.parse(log.details || "{}");
		} catch (error) {
			details = {};
		}
		const reasons = {
			invalid_email: __("Invalid email address"),
			missing_email: __("No email address was found"),
			missing_document: __("The selected record is no longer available"),
			missing_reference: __("The selected record is invalid"),
			missing_generic_email_field: __("No readable email field was found"),
			no_permission: __("Not permitted"),
			validation_failed: __("Email validation failed")
		};
		const sources = (details.sources || [])
			.map(source => {
				const errors = (source.resolution_errors || [])
					.map(error => {
						const name = escape(error.reference_name);
						const url = `/desk/${encodeURIComponent(
							frappe.router.slug(error.reference_doctype)
						)}/${encodeURIComponent(error.reference_name)}`;
						const record =
							error.reason === "no_permission"
								? name
								: `<a href="${escape(url)}">${name}</a>`;
						return `<li>${escape(__(error.reference_doctype))} · ${record} · ${escape(
							reasons[error.reason] || __("Unable to resolve this record")
						)}</li>`;
					})
					.join("");
				return `<div class="mb-3"><strong>${escape(source.source)}</strong><p>${escape(
					sourceSyncMessage(source, __)
				)}</p>${errors ? `<ul>${errors}</ul>` : ""}</div>`;
			})
			.join("");
		const logMessage = syncLogMessage(log, details, __);
		const errors = logMessage ? `<p>${escape(logMessage)}</p>` : "";
		frappe.msgprint({
			title: __("Synchronization Log"),
			wide: true,
			message: `${sources || `<p>${__("No source details available.")}</p>`}${errors}`
		});
	}

	// @dokos
	async function retrySyncLog(logName) {
		try {
			await frappe.xcall(
				"frappe.email.doctype.email_group.email_group.retry_email_group_sync",
				{ log_name: logName }
			);
			refreshSyncHistory();
		} catch (error) {
			frappe.show_alert({ message: error.message || __("Could not retry synchronization.", null, "Email Group"), indicator: "red" });
		}
	}

	// @dokos
	async function cancelSyncLog(logName) {
		clearTimeout(frm._email_group_sync_timer);
		try {
			await frappe.xcall(
				"frappe.email.doctype.email_group.email_group.cancel_email_group_sync",
				{ log_name: logName }
			);
			await refreshSyncHistory();
		} catch (error) {
			frappe.show_alert({ message: error.message || __("Could not cancel synchronization.", null, "Email Group"), indicator: "red" });
		}
	}
	refreshSyncHistory();

	// @dokos
	async function loadMembers() {
		loading = true;
		const currentRequest = ++requestId;
		const start = query.start;
		root.find("[data-previous-page], [data-next-page]").prop("disabled", true);
		try {
			const data = await frappe.xcall(
				"frappe.email.doctype.email_group.email_group.get_dashboard_data",
				{
					email_group: frm.doc.name,
					category: query.category,
					search: query.search,
					legal_basis: query.legal_basis,
					legal_basis_source: query.legal_basis_source,
					dashboard_filters: JSON.stringify(query.dashboard_filters),
					relationship: query.relationship,
					start,
					page_length: query.page_length
				}
			);
			// @dokos
			const filterDoctypes = [
				...new Set(
					data.members.flatMap(member =>
						member.sources
							.filter(source => source.filter_snapshot && source.reference_doctype)
							.map(source => source.reference_doctype)
					)
				)
			];
			await Promise.allSettled(
				filterDoctypes
					.filter(doctype => !frappe.get_meta(doctype))
					.map(doctype => frappe.model.with_doctype(doctype))
			);
			if (currentRequest !== requestId) return;
			total = data.total;
			const page = pageBounds(start, query.page_length, total);
			if (page.start !== start) {
				query.start = page.start;
				return loadMembers();
			}
			renderMembers(data.members);
			renderAuxiliary(data);
			root.attr("data-empty", data.counts.all === 0 ? "true" : "false");
			root.find("[data-empty-add-from]").prop("hidden", data.counts.all !== 0);
			root.find("[data-result-count]").text(__("Showing {0}–{1} of {2}", [page.first, page.last, total], "Email Group"));
			root.find("[data-previous-page]").prop("disabled", !page.hasPrevious);
			root.find("[data-next-page]").prop("disabled", !page.hasNext);
		} catch (error) {
			if (currentRequest !== requestId) return;
			root.find("[data-members]").html(
				`<tr><td colspan="6" class="text-danger text-center">${__(
					"Could not load mailing list data"
				)}</td></tr>`
			);
			root.find("[data-previous-page]").prop("disabled", start === 0);
			root.find("[data-next-page]").prop("disabled", true);
			frappe.show_alert({
				message: error.message || __("Could not load mailing list data"),
				indicator: "red"
			});
		} finally {
			if (currentRequest === requestId) loading = false;
		}
	}

	// @dokos
	root.on(
		"click.emailGroupDashboard",
		".email-group-dashboard__filter[data-category]",
		function() {
			query.category = $(this).data("category");
			query.start = 0;
			selectedMembers.clear();
			root.attr("data-category", query.category);
			root.find(".email-group-dashboard__filter").removeClass("is-active").attr("aria-pressed", "false");
			$(this).addClass("is-active").attr("aria-pressed", "true");
			loadMembers();
		}
	);

	// @dokos
	root.on(
		"input.emailGroupDashboard",
		"[data-search]",
		frappe.utils.debounce(() => {
			query.search = root.find("[data-search]").val();
			query.start = 0;
			selectedMembers.clear();
			loadMembers();
		}, 250)
	);

	// @dokos
	root.on("click.emailGroupDashboard", "[data-previous-page]", () => {
		if (loading || query.start === 0) return;
		query.start = Math.max(0, query.start - query.page_length);
		loadMembers();
	});

	// @dokos
	root.on("click.emailGroupDashboard", "[data-next-page]", () => {
		if (loading || query.start + query.page_length >= total) return;
		query.start += query.page_length;
		loadMembers();
	});

	// @dokos
	root.on("click.emailGroupDashboard", '[data-empty-source="filter"]', () =>
		actions.openAddFromDialog()
	);

	// @dokos
	root.on("click.emailGroupDashboard", '[data-empty-source="manual"]', () =>
		actions.openManualAdd()
	);

	// @dokos
	root.on("click.emailGroupDashboard", '[data-empty-source="csv"]', () =>
		actions.openCsvImportDialog()
	);

	// @dokos
	root.on("click.emailGroupDashboard", '[data-empty-source="customer-group"]', () => {
		const source = frm.__email_group_add_from_sources?.find(
			item => item.key === "customer_group"
		);
		if (source) actions.openAddFromSource(source);
	});


	// @dokos
	root.on("change.emailGroupDashboard", "[data-select-member]", function() {
		const name = $(this).data("select-member");
		if (this.checked) selectedMembers.add(name);
		else selectedMembers.delete(name);
		updateSelectionSummary();
	});

	// @dokos
	root.on("change.emailGroupDashboard", "[data-select-all]", function() {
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
	root.on("click.emailGroupDashboard", "[data-reset-mailbox]", function() {
		const member_name = $(this).data("reset-mailbox");
		frappe.confirm(__("Re-enable this address for mailing list emails?"), async () => {
			try {
				await frappe.xcall(
					"frappe.email.doctype.email_group.email_group.reset_mailbox_error",
					{
						email_group: frm.doc.name,
						member_name
					}
				);
				loadMembers();
			} catch (error) {
				frappe.show_alert({ message: error.message || __("Could not re-enable this address.", null, "Email Group"), indicator: "red" });
			}
		});
	});

	// @dokos
	root.on("click.emailGroupDashboard", "[data-withdraw-member]", function() {
		const member_name = $(this).data("withdraw-member");
		frappe.confirm(__("Remove this member from the mailing list?"), async () => {
			try {
				await frappe.xcall(
					"frappe.email.doctype.email_group.email_group.remove_email_group_members",
					{
						email_group: frm.doc.name,
						member_names: [member_name],
						action: "remove"
					}
				);
				selectedMembers.delete(member_name);
				loadMembers();
			} catch (error) {
				frappe.show_alert({ message: error.message || __("Could not remove this member.", null, "Email Group"), indicator: "red" });
			}
		});
	});

	// @dokos
	root.on("click.emailGroupDashboard", "[data-bulk-toggle]", () => {
		if (!selectedMembers.size || !frm.perm[0]?.write) return;
		const options = root.find("[data-bulk-options]");
		const open = options.prop("hidden");
		options.prop("hidden", !open);
		root.find("[data-bulk-toggle]").attr("aria-expanded", String(open));
	});

	// @dokos
	root.on("click.emailGroupDashboard", "[data-bulk-remove], [data-bulk-unsubscribe]", function() {
		if (!selectedMembers.size || !frm.perm[0]?.write) return;
		root.find("[data-bulk-options]").prop("hidden", true);
		root.find("[data-bulk-toggle]").attr("aria-expanded", "false").trigger("focus");
		const action = this.hasAttribute("data-bulk-remove") ? "remove" : "unsubscribe";
		confirmMemberAction([...selectedMembers], action);
	});

	// @dokos
	root.on("click.emailGroupDashboard", "[data-unsubscribe-member]", function() {
		if (!frm.perm[0]?.write) return;
		confirmMemberAction([$(this).data("unsubscribe-member")], "unsubscribe");
	});

	// @dokos
	function confirmMemberAction(memberNames, action) {
		const perform = async (reason, dialog) => {
			try {
				const result = await frappe.xcall(
					"frappe.email.doctype.email_group.email_group.remove_email_group_members",
					{ email_group: frm.doc.name, member_names: memberNames, action, reason }
				);
				frappe.show_alert({
					message: action === "remove"
						? __("{0} member(s) removed from this mailing list.", [result.removed], "Email Group")
						: __("{0} member(s) unsubscribed from this mailing list.", [result.removed], "Email Group"),
					indicator: "green"
				});
				memberNames.forEach(name => selectedMembers.delete(name));
				loadMembers();
				dialog?.hide();
			} catch (error) {
				frappe.show_alert({ message: error.message || __("Could not update selected members.", null, "Email Group"), indicator: "red" });
			}
		};

		if (action === "unsubscribe" && frm.doc.email_group_type === "Service") {
			const dialog = new frappe.ui.Dialog({
				title: __("Unsubscribe members from this mailing list"),
				fields: [{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason for unsubscription"), reqd: 1 }],
				primary_action_label: __("Unsubscribe members"),
				primary_action: values => {
					const reason = values.reason?.trim();
					if (!reason) {
						frappe.msgprint(__("Please provide a reason for unsubscribing these members."));
						return;
					}
					return perform(reason, dialog);
				}
			});
			dialog.show();
			return;
		}

		const message = action === "remove"
			? __("Remove {0} selected member(s) from this mailing list?", [memberNames.length], "Email Group")
			: __("Unsubscribe {0} selected member(s) from this mailing list?", [memberNames.length]);
		frappe.confirm(message, () => perform());
	}

	// @dokos
	loadMembers();
}
