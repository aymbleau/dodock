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
	const parts = [__(
		"{0} documents analyzed, {1} unique candidate addresses, {2} addresses selected, {3} addresses added, {4} selected addresses not added",
		[summary.documents ?? fallback.documents ?? 0, summary.candidates ?? fallback.candidates ?? 0,
			summary.selected ?? fallback.selected ?? 0, summary.added ?? 0, summary.not_added ?? 0]
	)];
	if (summary.no_permission) parts.push(__("{0} documents not permitted", [summary.no_permission]));
	if (summary.excluded) parts.push(__("{0} excluded addresses", [summary.excluded]));
	if (summary.no_contact) parts.push(__("{0} without a contact", [summary.no_contact]));
	if (summary.no_email) parts.push(__("{0} without an email address", [summary.no_email]));
	frappe.ui.toast({
		message: __("Mailing list update"),
		description: parts.join(" · "),
		type: summary.not_added ? "warning" : "success",
		duration: 25000,
	});
}

// @dokos
async function track(job, on_result) {
	if (active.has(job.job_id)) return;
	active.add(job.job_id);
	let last_status = "queued";
	try {
		while (true) {
			await new Promise((resolve) => setTimeout(resolve, 3000));
			const response = await frappe.xcall(STATUS_METHOD, { email_group: job.email_group, job_id: job.job_id });
			if (response.status === "started" && response.status !== last_status) {
				frappe.show_alert({ message: __("Adding addresses in the background."), indicator: "blue" });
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
				write_jobs(read_jobs().filter((item) => item.job_id !== job.job_id));
				frappe.msgprint({ message: __("The background add failed or its result is no longer available. Check the list before trying again."), indicator: "red" });
				return;
			}
		}
	} catch {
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
