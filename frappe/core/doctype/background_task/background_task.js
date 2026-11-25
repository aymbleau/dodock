frappe.ui.form.on("Background Task", {
	refresh(frm) {
		frm.disable_save();

		if (frm.task_update_handler) {
			frappe.realtime.off("task_update", frm.task_update_handler);
			frm.task_update_handler = null;
		}
		// @dokos
		if (
			[
				"frappe.email.doctype.email_group.email_group.process_csv_import_task",
				"frappe.email.doctype.email_group.email_group.process_csv_preview_task",
			].includes(frm.doc.method) &&
			frm.doc.result
		) {
			const is_preview = frm.doc.method.endsWith("process_csv_preview_task");
			frm.add_custom_button(
				is_preview ? __("View CSV Preview") : __("View Import Report"),
				() => open_email_group_csv_import_report(frm.doc.task_id)
			);
		}

		if (["Failed", "Cancelled"].includes(frm.doc.status)) {
			// @dokos
			if (
				frm.doc.method ===
				"frappe.email.doctype.email_group.email_group.process_csv_import_task"
			) {
				frm.add_custom_button(__("Resume Import"), () => {
					frappe.call({
						method: "frappe.email.doctype.email_group.email_group.resume_csv_import_task",
						args: { task_id: frm.doc.task_id },
						callback: () => frm.reload_doc(),
					});
				})
					.removeClass("btn-default")
					.addClass("btn-primary");
				return;
			}
			if (frm.doc.allow_user_retry) {
				frm.add_custom_button(
					__("Retry Task"),
					() => {
						frappe.call({
							method: "frappe.core.doctype.background_task.background_task.retry_task",
							args: { task_id: frm.doc.task_id },
							callback: () => {
								frm.reload_doc();
							},
						});
					},
					null,
					"primary"
				);
			}
			return;
		}

		if (!["Queued", "Running"].includes(frm.doc.status)) {
			return;
		}

		let stage_text = frm.doc.stage || "";
		if (frm.doc.status === "Queued") {
			stage_text = __("Waiting for a worker to pick up this task...");
		}
		if (stage_text) {
			frm.dashboard.set_headline(stage_text);
		}

		let progress_value = frm.doc.progress || 0;
		if (frm.doc.show_progress_bar !== 0) {
			frm.dashboard.show_progress(__("Task Progress"), progress_value);
		}

		let $bar = frm.dashboard.progress_area
			? frm.dashboard.progress_area.body.find(".progress-bar")
			: null;

		if (frm.doc.status == "Queued" || frm.doc.allow_user_cancellation) {
			frm.add_custom_button(__("Cancel Task"), () => {
				frappe.call({
					method: "frappe.core.doctype.background_task.background_task.stop_task",
					args: { task_id: frm.doc.task_id },
					callback: () => {
						frm.reload_doc();
					},
				});
			});
		}

		frappe.call({
			method: "frappe.core.doctype.background_task.background_task.get_cached_task_status",
			args: { task_id: frm.doc.task_id },
			type: "GET",
			callback: (r) => {
				if (!r.message) return;
				let cached = r.message;
				if (cached.progress !== undefined && $bar) {
					$bar.css("width", cached.progress + "%");
				}
				if (cached.stage) {
					frm.dashboard.clear_headline();
					frm.dashboard.set_headline(cached.stage);
				}
			},
		});

		frm.task_update_handler = (data) => {
			if (data.task_id !== frm.doc.task_id) return;

			if (data.progress !== undefined && $bar) {
				$bar.css("width", data.progress + "%");
			}

			if (data.stage) {
				frm.dashboard.clear_headline();
				frm.dashboard.set_headline(data.stage);
			}

			if (data.status && data.status !== frm.doc.status) {
				frappe.realtime.off("task_update", frm.task_update_handler);
				frm.task_update_handler = null;
				frm.reload_doc();
			}
		};

		frappe.realtime.on("task_update", frm.task_update_handler);
	},

	on_page_leave(frm) {
		if (frm.task_update_handler) {
			frappe.realtime.off("task_update", frm.task_update_handler);
			frm.task_update_handler = null;
		}
	},
});

// @dokos
function open_email_group_csv_import_report(task_id) {
	const dialog = new frappe.ui.Dialog({
		title: __("CSV Report"),
		fields: [{ fieldname: "report", fieldtype: "HTML" }],
		primary_action_label: __("Close"),
		primary_action: () => dialog.hide(),
	});
	const wrapper = dialog.fields_dict.report.$wrapper;
	const escape = (value) => frappe.utils.escape_html(String(value || ""));
	// @dokos
	const status_labels = {
		imported: __("Imported"),
		duplicate: __("Already imported"),
		excluded: __("Excluded"),
		invalid: __("Invalid email address"),
		internal_duplicate: __("Repeated in file"),
		already_member: __("Already in list"),
		error: __("Error"),
	};
	let start = 0;

	// @dokos
	const load_page = async (page_start) => {
		wrapper.html(`<div class="text-muted">${__("Loading…")}</div>`);
		try {
			const result = await frappe.xcall(
				"frappe.email.doctype.email_group.email_group.get_csv_import_report",
				{ task_id, start: page_start, page_length: 50 }
			);
			start = result.start;
			const summary = Object.entries(result.counts)
				.map(
					([status, count]) =>
						`<span><strong>${count}</strong> ${escape(
							status_labels[status] || __(status)
						)}</span>`
				)
				.join(" · ");
			const rows = result.rows
				.map(
					(row) => `<tr>
						<td>${row.row}</td>
						<td>${escape(row.email)}</td>
						<td>${escape(status_labels[row.status] || __(row.status))}</td>
						<td>${escape(row.reason)}</td>
					</tr>`
				)
				.join("");
			const previous = start > 0;
			const next = start + result.rows.length < result.total_rows;
			wrapper.html(`
				<p>${escape(result.status)} · ${summary}</p>
				${result.is_import ? `<p>${__("Addresses not imported")}</p>` : ""}
				<div class="email-group-dashboard__table-wrap">
					<table class="table email-group-dashboard__table">
						<thead><tr><th>${__("Row")}</th><th>${__("Email")}</th><th>${__("Result")}</th><th>${__(
				"Details"
			)}</th></tr></thead>
						<tbody>${
							rows ||
							(result.is_import
								? `<tr><td colspan="4">${__(
										"All addresses were imported."
								  )}</td></tr>`
								: "")
						}</tbody>
					</table>
				</div>
				${
					result.total_rows
						? `<p>${__("Showing {0}–{1} of {2} rows", [
								start + 1,
								start + result.rows.length,
								result.total_rows,
						  ])}</p>`
						: ""
				}
				<div class="btn-group">
					<button type="button" class="btn btn-default btn-sm" data-report-page="previous" ${
						previous ? "" : "disabled"
					}>${__("Previous")}</button>
					<button type="button" class="btn btn-default btn-sm" data-report-page="next" ${
						next ? "" : "disabled"
					}>${__("Next")}</button>
				</div>
			`);
		} catch (error) {
			wrapper.html(
				`<p class="text-danger">${escape(
					error.message || __("Unable to load the import report.")
				)}</p>`
			);
		}
	};

	wrapper.on("click", "[data-report-page]", (event) => {
		const direction = $(event.currentTarget).data("report-page");
		load_page(Math.max(0, start + (direction === "next" ? 50 : -50)));
	});
	dialog.show();
	load_page(0);
}
