// Copyright (c) 2026, Dokos SAS and contributors
// License: MIT. See LICENSE

import "./index";

const CHECK_METHOD =
	"frappe.email.doctype.email_group.email_group_resolver.check_doctype_eligibility";
const LISTS_METHOD =
	"frappe.email.doctype.email_group.email_group_resolver.get_document_memberships";

// @dokos
function first_email_field(doctype) {
	try {
		const meta = frappe.get_meta(doctype);
		const field = (meta.fields || []).find((f) => f.options === "Email");
		return field ? field.fieldname : null;
	} catch {
		return null;
	}
}

// @dokos
function render_card(frm, data) {
	const sidebar = frm.sidebar && frm.sidebar.sidebar;
	if (!sidebar || !sidebar.length) {
		return;
	}
	sidebar.find(".email-group-lists").remove();

	const lists = data.lists || [];
	const card = $(`
		<div class="sidebar-section email-group-lists border-bottom">
			<div class="d-flex justify-content-between align-items-center mb-2">
				<span class="form-sidebar-items">
					<span class="form-sidebar-label">
						${frappe.utils.icon("mail", "sm")}
						<span class="ellipsis" title="${frappe.utils.escape_html(
							__("You can add the Contact linked to {0} to a Mailing List", [frm.doctype]),
						)}">${__("Mailing lists")}</span>
					</span>
				</span>
				${frappe.ui.button.html({
					icon: "plus",
					variant: "ghost",
					title: __("Add to a mailing list"),
					css_class: "email-group-add",
				})}
			</div>
			<div class="email-group-lists-rows"></div>
		</div>
	`);
	card.find(".email-group-add").on("click", () => open_dialog(frm));

	const rows = card.find(".email-group-lists-rows");
	if (!lists.length) {
		rows.append(`<div class="text-muted small">${__("No subscriptions")}</div>`);
	}
	for (const list of lists) {
		const row = $(`<div class="ml-3 py-1"></div>`);
		row.append(
			`<div class="text-truncate font-weight-normal">${frappe.utils.escape_html(
				list.email_group,
			)}</div>`,
		);
		const badges = $(`<div></div>`);
		if (frm.doctype === "Contact") {
			for (const entry of list.entries) {
				const active = entry.status === "Active" && !entry.unsubscribed;
				badges.append(
					` <span class="es-badge" data-theme="${active ? "green" : "amber"}">${
						active ? __("Subscribed") : __("Unsubscribed")
					}</span>`,
				);
			}
			badges.append(
				` <span class="es-badge">${frappe.utils.escape_html(list.type || "")}</span>`,
			);
		} else {
			badges.append(` <span class="es-badge">${list.active_count}</span>`);
		}
		row.append(badges);
		rows.append(row);
	}

	const total = lists.reduce((sum, list) => sum + list.entries.length, 0);
	const see_all = $(`<a class="small">${__("See all ({0})", [total])}</a>`);
	see_all.on("click", () => {
		frappe.set_route("List", "Email Group Member", { canonical_email: ["in", data.emails] });
	});
	card.append(see_all);

	const anchor = sidebar.find(".form-shared");
	if (anchor.length) {
		anchor.after(card);
	} else {
		sidebar.append(card);
	}
}

// @dokos
function open_dialog(frm) {
	return Promise.resolve(
		frappe.email_group_dialog.show({
			doctype: frm.doctype,
			docname: frm.docname,
			on_added: () => setup_form_access(frm),
		}),
	).catch(() => {});
}

// @dokos
function setup_form_access(frm) {
	if (!frm || frm.doc.__islocal || !frm.sidebar) {
		return;
	}
	const { doctype, docname } = frm;
	frappe
		.xcall(CHECK_METHOD, { doctype, docname })
		.then((eligibility) => {
			if (!eligibility || !eligibility.eligible) {
				frm.sidebar.sidebar.find(".email-group-lists").remove();
				return;
			}
			frm.add_custom_button(
				__("Add to a mailing list"),
				() => open_dialog(frm),
				__("Actions"),
			);
			frappe
				.xcall(LISTS_METHOD, {
					doctype,
					name: docname,
					generic_email_field: first_email_field(doctype),
				})
				.then((data) => render_card(frm, data || { emails: [], lists: [] }))
				.catch((error) => {
					// Membership card is progressive enhancement; a failed lookup
					// must not block the form, so just remove the stale card.
					frm.sidebar.sidebar.find(".email-group-lists").remove();
				});
		})
		.catch((error) => {
			// Eligibility probe failed (e.g. offline); leave the form untouched.
		});
}

// @dokos
$(document).on("form-refresh", (event, frm) => {
	setup_form_access(frm);
});
