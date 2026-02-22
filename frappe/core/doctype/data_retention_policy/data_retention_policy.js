// Copyright (c) 2026, Dokos SAS and contributors
// For license information, please see license.txt

frappe.ui.form.on("Data Retention Policy", {
	refresh(frm) {
		frm.trigger("render_filters_table");
	},

	doc_type(frm) {
		frm.set_value("exclusions", "[]");
		frm.trigger("render_filters_table");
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
	},
});
