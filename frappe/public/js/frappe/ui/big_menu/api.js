function getWorkspaceLabel(workspaceObject) {
	let label = workspaceObject.label;
	if (workspaceObject.for_user) {
		label = label.replace("-" + workspaceObject.for_user, "");
	}
	return label;
}

/**
 * Enrich route with additional information such as: icon, color, label, href, etc.
 * @param {string} route
 */
export async function enrich_route(route) {
	const all_icons = await frappe.model.get_doctype_icons?.();
	const parsed = Array.isArray(route) ? route : await frappe.router.parse(route);
	const href = frappe.router.make_url(frappe.router.convert_from_standard_route(parsed));

	if (!parsed?.length) return;

	let label = "";
	let icon = "";
	let color = "";
	let extras = null;

	const is_workspace = parsed[0] === "Workspaces";
	if (is_workspace) {
		const workspace = frappe.router.slug(parsed[parsed.length - 1]);
		const w = frappe.workspaces[workspace];
		label = getWorkspaceLabel(w);
		icon = w.icon ?? "uil uil-chart-line";
		color = w.color;
	} else if (parsed[0] === "List") {
		const doctype = parsed[1];
		label = __(doctype);
		icon = all_icons?.[doctype] ?? "uil uil-list-ul";
	} else if (parsed[0] === "Form") {
		const doctype = parsed[1];
		const docname = parsed[2];

		// extras = { doctype, name: docname }; // popover is annoying/buggy

		const doc = frappe.get_doc(doctype, docname);
		const meta = frappe.get_meta(doctype);

		icon = all_icons?.[doctype];

		if (meta?.title_field && doc) {
			label = doc[meta.title_field];
		} else {
			label = docname;
		}

		if (meta?.translated_doctype) {
			label = __(label, null, doctype);
		}

		if (doctype === docname) {
			// single doctype
			label = __(doctype);
			icon ??= "uil uil-setting";
		} else {
			// label = __("{0}: {1}", [__(doctype), label]);
			label = __("{0} ({1})", [label, __(doctype)]);
			icon ??= "uil uil-file";
		}
	} else {
		console.warn("BigMenu: enrich_route: not yet implemented for:", parsed);
		label = parsed.join("/");
	}

	return { route, label, icon, color, href, extras };
}

/**
 * Grab frequently used workspace routes from the server and enrich them with additional information.
 */
export async function get_frequently_used_workspaces() {
	const routes = await frappe.xcall(
		"frappe.public.js.frappe.ui.big_menu.api.get_frequently_used_workspaces"
	);
	return await Promise.all(routes.map((route) => enrich_route(route)));
}

/**
 * Grab frequently used workspace routes from the server and enrich them with additional information.
 */
export async function get_frequently_used_lists() {
	const routes = await frappe.xcall(
		"frappe.public.js.frappe.ui.big_menu.api.get_frequently_used_lists"
	);
	return await Promise.all(routes.map((route) => enrich_route(route)));
}

/**
 * Grab last used documents from the server and enrich them with additional information.
 */
export async function get_last_used_docs() {
	const routes = await frappe.xcall(
		"frappe.public.js.frappe.ui.big_menu.api.get_last_used_docs"
	);
	return await Promise.all(
		routes.map((route) => {
			return enrich_route(["Form", ...route]);
		})
	);
}

/**
 * Grab related doctypes from the currently visible form/list.
 */
export async function get_related_doctype_routes(frm) {
	if (frm?.doctype !== "Sales Invoice") return [];

	const related = ["Quotation", "Sales Order", "Delivery Note", "Payment Entry"];

	const out = [];

	const all_icons = await frappe.model.get_doctype_icons?.();
	for (const dt of related) {
		const href = frappe.utils.generate_route({
			type: "doctype",
			name: dt,
			route_options: frm.dashboard.get_document_filter(dt),
		});
		out.push({
			label: __(dt),
			href,
			icon: all_icons?.[dt] ?? "uil uil-file",
		});
	}

	return out;
}
