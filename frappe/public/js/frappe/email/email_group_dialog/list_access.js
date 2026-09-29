// Copyright (c) 2026, Dokos SAS and contributors
// License: MIT. See LICENSE

import "./index";

const CHECK_METHOD =
	"frappe.email.doctype.email_group.email_group_resolver.check_doctype_eligibility";

// @dokos
export default class EmailGroupListAccess {
	constructor(listview) {
		this.listview = listview;
		this.version = 0;
		this.listview.page.wrapper.on("hide.email-group-access", () => this.clear());
	}

	clear() {
		this.version++;
		clearTimeout(this.timer);
		this.item?.closest("li").hide();
		const header = this.listview.$checkbox_actions?.find(".list-header-meta");
		if (header?.find(".email-group-selection-summary").length) {
			header.text(__("{0} items selected", [this.listview.get_checked_items(true).length]));
		}
	}

	update() {
		this.clear();
		const names = this.listview.get_checked_items(true);
		if (!names.length || !frappe.boot.desk_settings?.bulk_actions) return;
		if (!frappe.model.can_write("Email Group")) return;
		const version = this.version;
		this.timer = setTimeout(() => this.load(names, version), 250);
	}

	async load(names, version) {
		try {
			const result = await frappe.xcall(CHECK_METHOD, {
				doctype: this.listview.doctype,
				docnames: names,
			});
			if (version !== this.version || !result.eligible || !result.summary) return;
			this.render_summary(result.summary);
			if (!this.item || !this.item[0].isConnected) {
				this.item = this.listview.page.add_actions_menu_item(
					__("Add to a distribution list"),
					() => this.open(),
					true,
				);
				const entry = this.item.closest("li");
				entry.data("menu_icon", "mail");
				const deletion = this.listview.page.actions
					.find(".menu-item-label")
					.filter((_, el) => $(el).text() === __("Delete"))
					.closest("li");
				if (deletion.length) entry.insertBefore(deletion);
			}
			this.item
				.closest("li")
				.data("menu_description", __("From {0} selected documents", [names.length]))
				.show();
		} catch (error) {
			// Selection changed or navigation occurred while loading; stale
			// responses must stay silent and only reset the pending state.
			if (version === this.version) this.clear();
		}
	}

	render_summary(summary) {
		const parts = [__("{0} documents selected", [summary.documents])];
		if (["Contact", "User"].includes(this.listview.doctype)) {
			parts.push(__("{0} with an email address", [summary.with_email]));
			parts.push(__("{0} without an email address", [summary.no_email]));
		} else {
			parts.push(__("{0} primary contacts", [summary.contacts]));
			if (summary.with_email) {
				parts.push(__("{0} record addresses", [summary.with_email]));
			}
			parts.push(__("{0} without a contact", [summary.no_contact]));
		}
		if (summary.no_permission) parts.push(__("{0} not permitted", [summary.no_permission]));
		if (summary.missing) parts.push(__("{0} unavailable", [summary.missing]));
		this.listview.$checkbox_actions
			.find(".list-header-meta")
			.empty()
			.append(
				$("<span class='email-group-selection-summary'></span>").text(parts.join(" · ")),
			);
	}

	open() {
		const docnames = this.listview.get_checked_items(true).slice();
		if (!docnames.length) return;
		return Promise.resolve(
			frappe.email_group_dialog.show({
				doctype: this.listview.doctype,
				docnames,
				on_added: () => this.update(),
			}),
		).catch(() => {});
	}
}
