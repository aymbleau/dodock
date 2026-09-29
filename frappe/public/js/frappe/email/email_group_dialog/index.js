// Copyright (c) 2026, Dokos SAS and contributors
// License: MIT. See LICENSE

frappe.provide("frappe.email_group_dialog");

// @dokos
frappe.email_group_dialog.show ??= async (options = {}) => {
	const snapshot = { ...options, docnames: options.docnames?.slice() };
	await frappe.require("email_group_dialog.bundle.js");
	return frappe.email_group_dialog.show(snapshot);
};
