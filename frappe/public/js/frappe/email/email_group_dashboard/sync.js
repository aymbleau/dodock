// @dokos
export async function startEmailGroupSync(frm, state, refreshHistory) {
	if (state.active || state.starting || !state.canWrite) return;

	state.active = true;
	state.starting = true;
	state.activity = __("Starting synchronization…");
	try {
		const result = await frappe.xcall(
			"frappe.email.doctype.email_group.email_group.synchronize_email_group_now",
			{ email_group: frm.doc.name },
		);
		if (result.queued) {
			frappe.show_alert({ message: __("Synchronization queued."), indicator: "blue" });
		} else if (result.log_name) {
			frappe.show_alert({
				message: __("A synchronization is already queued or running."),
				indicator: "orange",
			});
		} else {
			frappe.show_alert({
				message: __("Synchronization is temporarily unavailable. Please try again."),
				indicator: "orange",
			});
		}
		state.starting = false;
		await refreshHistory();
	} catch (error) {
		state.active = false;
		state.starting = false;
		state.activity = "";
		frappe.show_alert({
			message: __("Could not start synchronization", null, "Email Group") + ": " +
				frappe.utils.escape_html(error?.message || __("Please try again.", null, "Email Group")),
			indicator: "red",
		});
	}
}
