// Copyright (c) 2016, Frappe Technologies and contributors
// For license information, please see license.txt

frappe.ui.form.on("Contact", {
	setup(frm) {
		frm._links_table = new frappe.ui.dynamic_links_cards({ frm: frm });
		frm._emails_table = new EmailsTable({ frm: frm });
		frm._phones_table = new PhonesTable({ frm: frm });
		frm._email_groups_table = new EmailGroupsTable({ frm: frm });
	},
	onload(frm) {
		frm.email_field = "email_id";
	},
	refresh: function (frm) {
		if (frm.doc.__islocal) {
			const last_doc = frappe.contacts.get_last_doc(frm);
			if (
				frappe.dynamic_link &&
				frappe.dynamic_link.doc &&
				frappe.dynamic_link.doc.name == last_doc.docname
			) {
				frm.set_value("links", "");
				frm.add_child("links", {
					link_doctype: frappe.dynamic_link.doctype,
					link_name: frappe.dynamic_link.doc[frappe.dynamic_link.fieldname],
				});
			}
		}

		if (
			!frm.doc.user &&
			!frm.is_new() &&
			frm.perm[0].write &&
			frappe.boot.user.can_create.includes("User")
		) {
			frm.add_custom_button(__("Invite as User"), function () {
				return frappe.call({
					method: "frappe.contacts.doctype.contact.contact.invite_user",
					args: {
						contact: frm.doc.name,
					},
					callback: function (r) {
						frm.set_value("user", r.message);
					},
				});
			});
		}
		frm.set_query("link_doctype", "links", function () {
			return {
				query: "frappe.contacts.address_and_contact.filter_dynamic_link_doctypes",
				filters: {
					fieldtype: "HTML",
					fieldname: "contact_html",
				},
			};
		});
		frm.refresh_field("links");

		let numbers = frm.doc.phone_nos;
		if (numbers && numbers.length && frappe.phone_call.handler) {
			frm.add_custom_button(__("Call"), () => {
				numbers = frm.doc.phone_nos
					.sort((prev, next) => next.is_primary_mobile_no - prev.is_primary_mobile_no)
					.map((d) => d.phone);
				frappe.phone_call.handler(numbers);
			});
		}

		if (frm.doc.links && frm.doc.links.length > 0) {
			const filtered_links = frm.doc.links.filter(
				(link) => link.link_doctype && link.link_name
			);

			if (filtered_links.length > 0) {
				frappe.call({
					method: "frappe.contacts.doctype.contact.contact.address_query",
					args: { links: filtered_links },
					callback: function (r) {
						if (r && r.message) {
							frm.set_query("address", function () {
								return {
									filters: {
										name: ["in", r.message],
									},
								};
							});
						}
					},
				});
			}

			for (const link of filtered_links) {
				frm.add_custom_button(
					__("{0}: {1}", [__(link.link_doctype), __(link.link_name)]),
					function () {
						frappe.set_route("Form", link.link_doctype, link.link_name);
					},
					__("Links")
				);
			}
		}

		if (!frm.is_dirty()) {
			frm.page.add_menu_item(__("Download vCard"), function () {
				window.open(
					`/api/method/frappe.contacts.doctype.contact.contact.download_vcard?contact=${encodeURIComponent(
						frm.doc.name
					)}`,
					"_blank"
				);
			});
		}

		frm._links_table?.trigger();
		frm._emails_table?.trigger();
		frm._phones_table?.trigger();
		frm._email_groups_table?.trigger();
	},
	validate: function (frm) {
		// clear linked customer / supplier / sales partner on saving...
		if (frm.doc.links) {
			frm.doc.links.forEach(function (d) {
				frappe.model.remove_from_locals(d.link_doctype, d.link_name);
			});
		}
	},
	after_save: function (frm) {
		if (frm.is_dirty()) {
			return;
		}

		frappe.run_serially([
			() => frappe.timeout(1),
			() => {
				const last_doc = frappe.contacts.get_last_doc(frm);
				if (
					frappe.dynamic_link &&
					frappe.dynamic_link.doc &&
					frappe.dynamic_link.doc.name == last_doc.docname
				) {
					for (let i in frm.doc.links) {
						let link = frm.doc.links[i];
						if (
							last_doc.doctype == link.link_doctype &&
							last_doc.docname == link.link_name
						) {
							frappe.set_route("Form", last_doc.doctype, last_doc.docname);
						}
					}
				}
			},
		]);
	},
	sync_with_google_contacts: function (frm) {
		if (frm.doc.sync_with_google_contacts) {
			frappe.db.get_value(
				"Google Contacts",
				{ email_id: frappe.session.user },
				"name",
				(r) => {
					if (r && r.name) {
						frm.set_value("google_contacts", r.name);
					}
				}
			);
		}
	},
});

frappe.ui.form.on("Dynamic Link", {
	link_name: function (frm, cdt, cdn) {
		var child = locals[cdt][cdn];
		if (child.link_name) {
			frappe.model.with_doctype(child.link_doctype, function () {
				var title_field = frappe.get_meta(child.link_doctype).title_field || "name";
				frappe.model.get_value(
					child.link_doctype,
					child.link_name,
					title_field,
					function (r) {
						frappe.model.set_value(cdt, cdn, "link_title", r[title_field]);
					}
				);
			});
		}
	},
});

class EmailsTable {
	// @dokos
	constructor({ frm }) {
		this.frm = frm;
		this._wrapper = null;
		this.hideStandardTable();
	}

	trigger() {
		this.renderTable();
	}

	get wrapper() {
		return (this._wrapper ??= this.makeWrapper());
	}

	makeWrapper() {
		const fieldWrapper = this.frm?.fields_dict.email_ids_html?.wrapper;
		if (fieldWrapper) return fieldWrapper;

		const stdTable = this.frm?.fields_dict.email_ids?.wrapper;
		if (stdTable) {
			const div = document.createElement("div");
			stdTable.before(div);
			return div;
		}
	}

	hideStandardTable() {
		if (this.frm?.fields_dict.email_ids) {
			this.frm.fields_dict.email_ids.wrapper.style.display = "none";
		}
	}

	async renderTable() {
		if (!this.wrapper) return;
		this.wrapper.innerHTML = "";

		const container = document.createElement("div");
		container.classList.add("frappe-control", "mb-4");

		const header = document.createElement("div");
		header.className = "d-flex justify-content-between align-items-center mb-3";
		header.innerHTML = `
			<h5 class="m-0">${__("Emails")}</h5>
			<button class="btn btn-sm btn-primary">
				${frappe.utils.icon("add", "md")}
			</button>
		`;
		header.querySelector("button").addEventListener("click", () => {
			this.addNewRow();
		});

		container.append(header);

		const row = document.createElement("div");
		row.className = "row";
		container.append(row);

		const emails = this.frm.doc.email_ids || [];
		for (const email of emails) {
			row.append(new EmailCard(email, this).render());
		}

		this.wrapper.append(container);
	}

	addNewRow() {
		frappe.prompt(
			[
				{
					fieldname: "email_id",
					label: __("Email ID"),
					fieldtype: "Data",
					options: "Email",
					reqd: 1,
				},
				{ fieldname: "is_primary", label: __("Is Primary"), fieldtype: "Check" },
			],
			(values) => {
				this.frm.add_child("email_ids", values);
				this.frm.refresh_field("email_ids");
				this.trigger();
			},
			__("Add a new email"),
			__("Save")
		);
	}

	updateRow(row) {
		frappe.prompt(
			[
				{
					fieldname: "email_id",
					label: __("Email ID"),
					fieldtype: "Data",
					options: "Email",
					reqd: 1,
					default: row.email_id,
				},
				{
					fieldname: "is_primary",
					label: __("Is Primary"),
					fieldtype: "Check",
					default: row.is_primary,
				},
			],
			(values) => {
				Object.keys(values).forEach((key) => {
					frappe.model.set_value(row.doctype, row.name, key, values[key]);
				});
				this.frm.refresh_field("email_ids");
				this.trigger();
			},
			__("Update this email"),
			__("Save")
		);
	}

	deleteRow(row) {
		frappe.model.clear_doc(row.doctype, row.name);
		this.frm.refresh_field("email_ids");
		this.trigger();
		this.frm.dirty();
	}
}

class EmailCard {
	// @dokos
	constructor(email, tableInstance) {
		this.email = email;
		this.tableInstance = tableInstance;
	}

	render() {
		const col = document.createElement("div");
		col.className = "col-12 col-md-6 col-lg-4 mb-3";

		const badge = this.email.is_primary
			? `<span class="badge badge-success">${__("Primary")}</span>`
			: "";

		col.innerHTML = `
			<div class="frappe-card position-relative h-100">
				<button class="btn btn-sm position-absolute" style="top:5px; right:5px;">
					${frappe.utils.icon("delete", "md")}
				</button>
				<div class="card-body d-flex p-3" style="cursor: pointer;">
					<span class="mr-3">${frappe.utils.icon("mail", "md")}</span>
					<div style="min-width:0;">
						<div class="font-weight-bold text-dark text-truncate">${frappe.utils.escape_html(
							this.email.email_id
						)}</div>
						${badge}
					</div>
				</div>
			</div>
		`;

		col.querySelector("button").addEventListener("click", () => {
			this.tableInstance.deleteRow(this.email);
		});

		col.querySelector(".card-body").addEventListener("click", () => {
			this.tableInstance.updateRow(this.email);
		});

		return col;
	}
}

class PhonesTable {
	// @dokos
	constructor({ frm }) {
		this.frm = frm;
		this._wrapper = null;
		this.hideStandardTable();
	}

	trigger() {
		this.renderTable();
	}

	get wrapper() {
		return (this._wrapper ??= this.makeWrapper());
	}

	makeWrapper() {
		const fieldWrapper = this.frm?.fields_dict.phone_nos_html?.wrapper;
		if (fieldWrapper) return fieldWrapper;

		const stdTable = this.frm?.fields_dict.phone_nos?.wrapper;
		if (stdTable) {
			const div = document.createElement("div");
			stdTable.before(div);
			return div;
		}
	}

	hideStandardTable() {
		if (this.frm?.fields_dict.phone_nos) {
			this.frm.fields_dict.phone_nos.wrapper.style.display = "none";
		}
	}

	async renderTable() {
		if (!this.wrapper) return;
		this.wrapper.innerHTML = "";

		const container = document.createElement("div");
		container.classList.add("frappe-control", "mb-4");

		const header = document.createElement("div");
		header.className = "d-flex justify-content-between align-items-center mb-3";
		header.innerHTML = `
			<h5 class="m-0">${__("Phones")}</h5>
			<button class="btn btn-sm btn-primary">
				${frappe.utils.icon("add", "md")}
			</button>
		`;
		header.querySelector("button").addEventListener("click", () => {
			this.addNewRow();
		});

		container.append(header);

		const row = document.createElement("div");
		row.className = "row";
		container.append(row);

		const phones = this.frm.doc.phone_nos || [];
		for (const phone of phones) {
			row.append(new PhoneCard(phone, this).render());
		}

		this.wrapper.append(container);
	}

	addNewRow() {
		frappe.prompt(
			[
				{
					fieldname: "phone",
					label: __("Phone"),
					fieldtype: "Data",
					options: "Phone",
					reqd: 1,
				},
				{
					fieldname: "is_primary_phone",
					label: __("Is Primary Phone"),
					fieldtype: "Check",
				},
				{
					fieldname: "is_primary_mobile_no",
					label: __("Is Primary Mobile"),
					fieldtype: "Check",
				},
			],
			(values) => {
				this.frm.add_child("phone_nos", values);
				this.frm.refresh_field("phone_nos");
				this.trigger();
			},
			__("Add a new phone number"),
			__("Save")
		);
	}

	updateRow(row) {
		frappe.prompt(
			[
				{
					fieldname: "phone",
					label: __("Phone"),
					fieldtype: "Data",
					options: "Phone",
					reqd: 1,
					default: row.phone,
				},
				{
					fieldname: "is_primary_phone",
					label: __("Is Primary Phone"),
					fieldtype: "Check",
					default: row.is_primary_phone,
				},
				{
					fieldname: "is_primary_mobile_no",
					label: __("Is Primary Mobile"),
					fieldtype: "Check",
					default: row.is_primary_mobile_no,
				},
			],
			(values) => {
				Object.keys(values).forEach((key) => {
					frappe.model.set_value(row.doctype, row.name, key, values[key]);
				});
				this.frm.refresh_field("phone_nos");
				this.trigger();
			},
			__("Update this phone number"),
			__("Save")
		);
	}

	deleteRow(row) {
		frappe.model.clear_doc(row.doctype, row.name);
		this.frm.refresh_field("phone_nos");
		this.trigger();
		this.frm.dirty();
	}
}

class PhoneCard {
	// @dokos
	constructor(phone, tableInstance) {
		this.phone = phone;
		this.tableInstance = tableInstance;
	}

	render() {
		const col = document.createElement("div");
		col.className = "col-12 col-md-6 col-lg-4 mb-3";

		const badges = [];
		if (this.phone.is_primary_phone) {
			badges.push(`<span class="badge badge-primary">${__("Primary Phone")}</span>`);
		}
		if (this.phone.is_primary_mobile_no) {
			badges.push(`<span class="badge badge-info">${__("Primary Mobile")}</span>`);
		}

		col.innerHTML = `
			<div class="frappe-card position-relative">
				<button class="btn btn-sm position-absolute" style="top:5px; right:5px;">
					${frappe.utils.icon("delete", "md")}
				</button>
				<div class="card-body d-flex p-3" style="cursor: pointer;">
					<span class="mr-3">${frappe.utils.icon("call", "md")}</span>
					<div style="min-width:0;">
						<div class="font-weight-bold text-dark text-truncate">${frappe.utils.escape_html(
							this.phone.phone
						)}</div>
						${badges.join(" ")}
					</div>
				</div>
			</div>
		`;

		col.querySelector("button").addEventListener("click", () => {
			this.tableInstance.deleteRow(this.phone);
		});

		col.querySelector(".card-body").addEventListener("click", () => {
			this.tableInstance.updateRow(this.phone);
		});

		return col;
	}
}

class EmailGroupsTable {
	// @dokos: fork-only "Email Groups" card on the Contact form (origin dokos/dodock!9146);
	// backed by get_email_groups_for_contact / add_to_email_group / remove_from_email_group.
	constructor({ frm }) {
		this.frm = frm;
	}

	trigger() {
		this.renderTable();
	}

	get wrapper() {
		return this.frm.fields_dict.email_groups_html?.wrapper;
	}

	async renderTable() {
		if (!this.wrapper) return;
		this.wrapper.innerHTML = "";

		if (this.frm.is_new()) {
			this.wrapper.innerHTML = `<div class="text-muted p-3 text-center">
				${__("Save the contact first to manage email group memberships.")}
			</div>`;
			return;
		}

		const container = document.createElement("div");
		container.classList.add("frappe-control", "mb-4");

		const header = document.createElement("div");
		header.className = "d-flex justify-content-between align-items-center mb-3";
		header.innerHTML = `
			<h5 class="m-0">${__("Email Groups")}</h5>
			<button class="btn btn-sm btn-primary">
				${frappe.utils.icon("add", "md")}
			</button>
		`;
		header.querySelector("button").addEventListener("click", () => {
			this.addToGroup();
		});

		container.append(header);

		const row = document.createElement("div");
		row.className = "row";
		container.append(row);

		const response = await frappe.call({
			method: "frappe.contacts.doctype.contact.contact.get_email_groups_for_contact",
			args: { contact: this.frm.doc.name },
		});

		const memberships = response.message || [];
		if (memberships.length === 0) {
			row.innerHTML = `<div class="text-muted p-3 w-100 text-center">
				${__("Not subscribed to any email groups")}
			</div>`;
		} else {
			for (const membership of memberships) {
				row.append(new EmailGroupCard(membership, this).render());
			}
		}

		this.wrapper.append(container);
	}

	addToGroup() {
		const emails = (this.frm.doc.email_ids || [])
			.map((d) => (d.email_id || "").trim())
			.filter(Boolean);
		if (emails.length === 0) {
			frappe.msgprint(__("Please add an email address to this contact first."));
			return;
		}

		frappe.prompt(
			[
				{
					fieldname: "email_group",
					label: __("Email Group"),
					fieldtype: "Link",
					options: "Email Group",
					reqd: 1,
				},
				{
					fieldname: "email",
					label: __("Email Address"),
					fieldtype: "Select",
					options: emails,
					default: emails[0],
					reqd: 1,
				},
			],
			(values) => {
				frappe.call({
					method: "frappe.contacts.doctype.contact.contact.add_to_email_group",
					args: {
						contact: this.frm.doc.name,
						email_group: values.email_group,
						email: values.email,
					},
					callback: () => this.trigger(),
				});
			},
			__("Add to Email Group"),
			__("Add")
		);
	}

	removeFromGroup(member_name) {
		frappe.confirm(
			__("Are you sure you want to remove this contact from the email group?"),
			() => {
				frappe.call({
					method: "frappe.contacts.doctype.contact.contact.remove_from_email_group",
					args: {
						member_name: member_name,
						contact: this.frm.doc.name,
					},
					callback: () => this.trigger(),
				});
			}
		);
	}
}

class EmailGroupCard {
	// @dokos
	constructor(membership, tableInstance) {
		this.membership = membership;
		this.tableInstance = tableInstance;
	}

	render() {
		const col = document.createElement("div");
		col.className = "col-12 col-md-6 col-lg-4 mb-3";

		const badge_class = this.membership.unsubscribed ? "badge-danger" : "badge-success";
		const badge_label = this.membership.unsubscribed ? __("Unsubscribed") : __("Subscribed");

		col.innerHTML = `
			<div class="frappe-card position-relative h-100">
				<button class="btn btn-sm position-absolute" style="top:5px; right:5px;">
					${frappe.utils.icon("delete", "md")}
				</button>
				<div class="card-body d-flex p-3">
					<span class="mr-3">${frappe.utils.icon("mail", "md")}</span>
					<div style="min-width:0;">
						<div class="font-weight-bold text-dark text-truncate email-group-name" style="cursor: pointer;">
							${frappe.utils.escape_html(this.membership.email_group)}
						</div>
						<div class="text-muted text-truncate small">${frappe.utils.escape_html(
							this.membership.email
						)}</div>
						<span class="badge ${badge_class}">${badge_label}</span>
					</div>
				</div>
			</div>
		`;

		col.querySelector("button").addEventListener("click", () => {
			this.tableInstance.removeFromGroup(this.membership.name);
		});

		col.querySelector(".email-group-name").addEventListener("click", () => {
			frappe.set_route("Form", "Email Group", this.membership.email_group);
		});

		return col;
	}
}
