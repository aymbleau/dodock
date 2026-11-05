// Copyright (c) 2019, Dokos SAS and Contributors
// MIT License. See license.txt
frappe.provide("frappe.desk");

frappe.ui.form.on("Event", {
	setup(frm) {
		frappe.realtime.off("event_synced");
		frappe.realtime.on("event_synced", (data) => {
			frappe.show_alert({ message: data.message, indicator: "green" });
		});

		frm.set_query("portal_print_format", function () {
			return {
				filters: {
					doc_type: frm.doctype,
				},
			};
		});
	},
	onload: function (frm) {
		frm.set_query("google_calendar", function () {
			return {
				filters: {
					user: ["in", [frappe.session.user, null]],
					reference_document: frm.doctype,
				},
			};
		});
	},
	refresh(frm) {
		frappe.RecurrenceFormHandler.refresh(frm);
	},
});

frappe.desk.eventParticipants = class eventParticipants {
	constructor(frm, doctype) {
		this.frm = frm;
		this.doctype = doctype;
		this.make();
	}

	make() {
		let me = this;

		let table = me.frm.get_field("event_participants").grid;
		new frappe.ui.form.LinkSelector({
			doctype: me.doctype,
			dynamic_link_field: "reference_doctype",
			dynamic_link_reference: me.doctype,
			fieldname: "reference_docname",
			target: table,
			txt: "",
		});
	}
};
