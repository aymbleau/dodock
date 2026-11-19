// Copyright (c) 2026, Dokos SAS and contributors
// License: MIT. See LICENSE

// @dokos
export function setupMemberFilters(container, onChange) {
	const doctype = "Email Group Member";
	const definitions = [
		["legal_basis", "Legal Basis", "Email Group", ["Consent (Opt-In)", "Legitimate Interest", "Contractual Necessity", "Legacy - Undocumented"]],
		["legal_basis_source", "Legal Basis Source", "Email Group", ["List Default", "Explicit", "Historical"]],
		["origin_type", "Origin", "Email Group Member Source", ["Dynamic", "Filter", "Generic", "Import", "Manual", "Synchronized", "Legacy"]],
		["relationship", "Linked To", "Email Group", ["Contact", "User", "Customer", "Unlinked"]],
	];
	const filterFields = definitions.map(([fieldname, label, context, values]) => ({
		parent: doctype,
		fieldname,
		fieldtype: "Select",
		label: __(label, null, context),
		options: values.map(value => ({ label: __(value, null, context), value })),
	}));
	filterFields.push({
		parent: doctype,
		fieldname: "creation",
		fieldtype: "Date",
		label: __("Registration date", null, "Email Group"),
	});

	class MemberFilter extends frappe.ui.Filter {
		hide_invalid_conditions(fieldtype, originalType) {
			const allowed = originalType === "Date"
				? ["=", "!=", ">", "<", ">=", "<=", "Between", "Timespan", "is"]
				: ["=", "!=", "like", "not like", "in", "not in", "is"];
			this.invalid_conditions = this.conditions.map(([condition]) => condition).filter(condition => !allowed.includes(condition));
		}
	}

	const { $selector, filter_button, filter_x_button } = frappe.ui.FilterGroup.make_buttons();
	container.append($selector);
	const group = new frappe.ui.FilterGroup({
		parent: container,
		doctype,
		filter_button,
		filter_x_button,
		on_change: () => onChange(group.get_filters()),
	});

	group._push_new_filter = function(doctype, fieldname, condition, value) {
		let filter;
		filter = new MemberFilter({
			parent: this.wrapper,
			parent_doctype: this.doctype,
			doctype,
			fieldname,
			condition,
			value,
			filter_fields: filterFields,
			filter_list: this,
			on_change: update => {
				if (update) this.update_filters();
				this.refresh_dynamic_link_filters();
				this.refresh_prefixes();
				if (!this.staged) this.apply_changes();
			},
			on_enter: () => this.hide_popover(),
		});
		this.filters.push(filter);
		return filter;
	};
	return group;
}
