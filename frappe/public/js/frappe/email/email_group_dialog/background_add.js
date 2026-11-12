// Copyright (c) 2026, Dokos SAS and contributors
// License: MIT. See LICENSE

const STORAGE_KEY = "email_group_background_adds";
const STATUS_METHOD = "frappe.email.doctype.email_group.email_group_resolver.get_candidate_selection_job";
const active = new Set();

// @dokos
function read_jobs() {
	try {
		const jobs = JSON.parse(sessionStorage.getItem(STORAGE_KEY) || "[]");
		return Array.isArray(jobs) ? jobs : [];
	} catch {
		return [];
	}
}

// @dokos
function write_jobs(jobs) {
	try {
		sessionStorage.setItem(STORAGE_KEY, JSON.stringify(jobs));
	} catch {
		frappe.show_alert({ message: __("The task cannot be resumed after reloading this page."), indicator: "orange" });
	}
}

// @dokos
function show_result(result, fallback = {}) {
	if (result.filter_changed) {
		frappe.msgprint(__("The matching documents have changed. Preview the filter again."));
		return;
	}
	const summary = result.summary || {};
	const parts = [
		__("Documents analyzed: {0}", [summary.documents ?? fallback.documents ?? 0]),
		__("Unique addresses found: {0}", [summary.candidates ?? fallback.candidates ?? 0]),
		__("Addresses selected: {0}", [summary.selected ?? fallback.selected ?? 0]),
		__("Addresses added: {0}", [summary.added ?? 0]),
		__("Addresses not added: {0}", [summary.not_added ?? 0]),
	];
	if (summary.no_permission) parts.push(__("Documents not permitted: {0}", [summary.no_permission]));
	if (summary.excluded) parts.push(__("Excluded addresses: {0}", [summary.excluded]));
	if (summary.no_contact) parts.push(__("Without a contact: {0}", [summary.no_contact]));
	if (summary.no_email) parts.push(__("Without an email address: {0}", [summary.no_email]));
	const toast = frappe.ui.toast({
		message: __("Mailing list update"),
		description: parts.join("\n"),
		type: summary.not_added ? "warning" : "success",
		duration: 25000,
	});
	toast.$el.find(".es-toast__description").css("white-space", "pre-line");
}

// @dokos
async function track(job, on_result) {
	if (active.has(job.job_id)) return;
	active.add(job.job_id);
	let last_status = "queued";
	let progress_toast;
	const update_progress = (status, progress, result) => {
		if (job.dismissed) return;
		let description = __("Waiting for a background worker.");
		let type = "info";
		let value = 0;
		if (status === "started") {
			description = __("Checking the selected documents.");
			if (progress?.phase === "adding") {
				const total = Math.max(0, Number(progress.total) || 0);
				const processed = Math.min(total, Math.max(0, Number(progress.processed) || 0));
				value = total ? (processed / total) * 100 : 0;
				description = __("{0} of {1} eligible addresses processed; waiting for final confirmation.", [processed, total]);
			}
		} else if (status === "finished") {
			description = __("Processing finished. See the result notification.");
			value = 100;
			type = result?.summary?.not_added ? "warning" : "success";
		} else if (status === "uncertain") {
			description = __("The result is uncertain and the task may still be running. Check the list before trying again.");
			type = "warning";
		} else if (status === "filter_changed") {
			description = __("The matching documents have changed. Preview the filter again.");
			type = "warning";
		} else if (status === "failed") {
			description = __("The task failed or its result is unavailable. Check the list before trying again.");
			type = "error";
		}
		const options = { message: __("Adding to {0}", [job.email_group]), description, type, duration: 0 };
		if (progress_toast) progress_toast.update(options);
		else progress_toast = frappe.ui.toast(options);
		const bar = new frappe.ui.Progress({ value, label: __("Address processing") });
		if (status !== "finished" && progress?.phase !== "adding") {
			bar.track.removeAttribute("aria-valuenow");
		}
		progress_toast.$el.find(".es-toast__content").append(bar.$el);
		progress_toast.$el.find(".es-toast__close").on("click", () => {
			job.dismissed = true;
			write_jobs(read_jobs().map((item) => item.job_id === job.job_id ? { ...item, dismissed: true } : item));
		});
	};
	update_progress("queued");
	try {
		while (true) {
			await new Promise((resolve) => setTimeout(resolve, 3000));
			const response = await frappe.xcall(STATUS_METHOD, { email_group: job.email_group, job_id: job.job_id });
			if (response.status === "finished" && response.result && !response.result.filter_changed) {
				if (!job.dismissed) progress_toast?.dismiss();
			} else {
				update_progress(response.result?.filter_changed ? "filter_changed" : response.status, response.progress, response.result);
			}
			if (response.status === "uncertain" && response.status !== last_status) {
				frappe.msgprint({
					message: __("The background task's result is uncertain and it may still be running. Check the list before trying again."),
					indicator: "orange",
				});
			}
			last_status = response.status;
			if (response.status === "finished" && response.result) {
				write_jobs(read_jobs().filter((item) => item.job_id !== job.job_id));
				(on_result || show_result)(response.result);
				return;
			}
			if (["failed", "unavailable", "finished"].includes(response.status)) {
				update_progress("failed");
				write_jobs(read_jobs().filter((item) => item.job_id !== job.job_id));
				frappe.msgprint({ message: __("The background add failed or its result is no longer available. Check the list before trying again."), indicator: "red" });
				return;
			}
		}
	} catch {
		update_progress("uncertain");
		frappe.msgprint({ message: __("Unable to check the background add. Reload this page to retry the status check."), indicator: "red" });
	} finally {
		active.delete(job.job_id);
	}
}

// @dokos
frappe.email_group_background_add = {
	show_result,
	start(email_group, job_id, on_result) {
		const job = { email_group, job_id, user: frappe.session.user };
		write_jobs([...read_jobs().filter((item) => item.job_id !== job_id), job]);
		track(job, on_result);
	},
	resume() {
		for (const job of read_jobs()) {
			if (job.user === frappe.session.user && job.job_id && job.email_group) track(job);
		}
	},
};

// @dokos
$(document).on("app_ready", () => frappe.email_group_background_add.resume());
