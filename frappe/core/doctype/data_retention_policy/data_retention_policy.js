// Copyright (c) 2026, Dokos SAS and contributors
// For license information, please see license.txt

frappe.ui.form.on("Data Retention Policy", {
	refresh(frm) {
		frm.trigger("handle_standard_policy");
		frm.trigger("render_filters_table");
		frm.trigger("show_deletion_warning");
		frm.trigger("set_custom_reference_date_options");
		frm.trigger("set_notice_recipient_field_options");
		frm.trigger("render_dashboard");
	},

	send_notice(frm) {
		frm.trigger("render_dashboard");
	},

	notice_period(frm) {
		frm.trigger("render_dashboard");
	},

	action_type(frm) {
		frm.trigger("show_deletion_warning");
		frm.trigger("render_dashboard");
	},

	data_retention_period(frm) {
		frm.trigger("render_dashboard");
	},

	reference_date(frm) {
		frm.trigger("render_dashboard");
	},

	custom_reference_date(frm) {
		frm.trigger("render_dashboard");
	},

	doc_type(frm) {
		frm.set_value("exclusions", "[]");
		frm.trigger("render_filters_table");
		frm.trigger("set_custom_reference_date_options");
		frm.trigger("set_notice_recipient_field_options");
		frm.trigger("render_dashboard");
	},

	handle_standard_policy(frm) {
		if (!frm.doc.is_standard) return;

		frm.set_intro(
			__(
				"This is a standard policy provided by the application. Only the <b>Disabled</b> field can be modified."
			),
			"blue"
		);

		const readonly_fields = [
			"doc_type",
			"module",
			"data_retention_period",
			"action_type",
			"reference_date",
			"custom_reference_date",
		];
		readonly_fields.forEach((fieldname) => {
			frm.set_df_property(fieldname, "read_only", 1);
		});
	},

	show_deletion_warning(frm) {
		if (frm.doc.is_standard) return;

		frm.set_intro(null);
		if (frm.doc.action_type === "Delete") {
			frm.set_intro(
				__(
					"Tip: Consider creating a notification a few days before the deletion to inform users that their personal data will be removed."
				),
				"blue"
			);
		}
	},

	set_custom_reference_date_options(frm) {
		if (frm.doc.doc_type) {
			frappe.model.with_doctype(frm.doc.doc_type, () => {
				let fields = frappe
					.get_meta(frm.doc.doc_type)
					.fields.filter((df) => ["Date", "Datetime"].includes(df.fieldtype))
					.map((df) => ({
						label: `${df.label} (${df.fieldname})`,
						value: df.fieldname,
					}));

				frm.set_df_property("custom_reference_date", "options", fields);
			});
		}
	},

	set_notice_recipient_field_options(frm) {
		if (!frm.doc.doc_type) return;

		frappe.model.with_doctype(frm.doc.doc_type, () => {
			const fields = frappe
				.get_meta(frm.doc.doc_type)
				.fields.filter((df) => df.fieldtype === "Data" && df.options === "Email")
				.map((df) => ({
					label: `${__(df.label)} (${df.fieldname})`,
					value: df.fieldname,
				}));

			frm.set_df_property("notice_recipient_field", "options", fields);
		});
	},

	render_dashboard(frm) {
		if (!frm.doc.doc_type || !frm.doc.data_retention_period) {
			frm.get_field("dashboard_html").$wrapper.empty();
			return;
		}

		let action = frm.doc.action_type === "Anonymize" ? __("anonymize") : __("delete");
		let period = frm.doc.data_retention_period;
		let doctype = frm.doc.doc_type;

		let reference;
		if (frm.doc.reference_date === "Document Creation") {
			reference = __("created");
		} else if (frm.doc.reference_date === "Document Last Modification") {
			reference = __("modified");
		} else {
			reference = __("based on the {0} field", [
				frm.doc.custom_reference_date || __("selected date"),
			]);
		}

		let message = __(
			"This policy will <b>{0}</b> {1} documents <b>{2}</b> more than <b>{3} days</b> ago.",
			[action, doctype, reference, period]
		);

		if (frm.doc.send_notice && frm.doc.notice_period) {
			message +=
				" " +
				__("A notice is emailed first, and the action happens <b>{0} days</b> later.", [
					frm.doc.notice_period,
				]);
		}

		frm.get_field("dashboard_html").$wrapper.html(
			`<div class="p-3 bg-light rounded text-muted mb-3" style="font-size: 1.1em;">${message}</div>`
		);
	},

	render_filters_table(frm) {
		let wrapper = $(frm.get_field("filters").wrapper).empty();
		let table = $(`<table class="table table-bordered" style="cursor:pointer; margin:0px;">
			<thead>
				<tr>
					<th style="width: 33%">${__("Field")}</th>
					<th style="width: 33%">${__("Condition")}</th>
					<th>${__("Value")}</th>
				</tr>
			</thead>
			<tbody></tbody>
		</table>`).appendTo(wrapper);

		$(`<p class="text-muted small mt-2">${__("Click table to edit exclusions")}</p>`).appendTo(
			wrapper
		);

		let filters = JSON.parse(frm.doc.exclusions || "[]");

		if (filters.length) {
			filters.forEach((filter) => {
				const filter_row = $(`<tr>
						<td>${filter[1]}</td>
						<td>${filter[2] || ""}</td>
						<td>${filter[3]}</td>
					</tr>`);

				table.find("tbody").append(filter_row);
			});
		} else {
			const filter_row = $(`<tr><td colspan="3" class="text-muted text-center">
				${__("Click to Set Exclusions")}</td></tr>`);
			table.find("tbody").append(filter_row);
		}

		if (frm.doc.docstatus == 0 && !frm.doc.is_standard) {
			table.on("click", () => {
				if (!frm.doc.doc_type) {
					frappe.msgprint(__("Please select DocType first"));
					return;
				}

				frappe.model.with_doctype(frm.doc.doc_type, () => {
					let dialog = new frappe.ui.Dialog({
						title: __("Set Exclusions"),
						fields: [
							{
								fieldtype: "HTML",
								fieldname: "filter_area",
							},
						],
						primary_action: function () {
							let filters = frm.filter_group.get_filters();
							frm.set_value("exclusions", JSON.stringify(filters));
							dialog.hide();
							frm.trigger("render_filters_table");
						},
						primary_action_label: __("Set"),
					});

					dialog.show();

					frm.filter_group = new frappe.ui.FilterGroup({
						parent: dialog.get_field("filter_area").$wrapper,
						doctype: frm.doc.doc_type,
						on_change: () => {},
					});

					if (filters && filters.length) {
						frm.filter_group.add_filters_to_filter_group(filters);
					}
				});
			});
		}
	},
});
