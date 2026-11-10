// @dokos
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

// @dokos
function setup() {
	const events = [];
	class QuickEntryForm {
		set_meta_and_mandatory_fields() {
			this.docfields = this.meta.fields.filter((field) => field.reqd || field.allow_in_quick_entry);
		}
		process_after_insert(response) {
			events.push(["base", response.message.name]);
		}
	}
	const frappe = {
		ui: { form: { QuickEntryForm, update_calling_link: async (doc) => events.push(["link", doc.name]) } },
		model: {
			clear_doc: (doctype, name) => events.push(["clear", doctype, name]),
			can_create: () => true,
			with_doctype: async () => {},
		},
		get_meta: () => ({ quick_entry: 1, fields: [{ fieldname: "email_group", fieldtype: "Link", reqd: 1 }] }),
		new_doc: async (doctype, options, init) => {
			frappe.source_dialog = new QuickEntryForm();
			init(frappe.source_dialog);
			events.push(["source", doctype, options.email_group, options.responsible_user]);
		},
		msgprint: (message) => events.push(["message", message]),
	};
	const source = fs.readFileSync("frappe/public/js/frappe/email/email_group_quick_entry.js", "utf8");
	vm.runInNewContext(source, { frappe, __: (value) => value, setTimeout });
	const form = new frappe.ui.form.EmailGroupQuickEntryForm();
	form.doc = { doctype: "Email Group", name: "new-list" };
	return { form, frappe, events };
}

// @dokos
test("quick entry exposes list mode without legacy import fields", () => {
	const { form } = setup();
	form.meta = { fields: [
		{ fieldname: "title", reqd: 1 },
		{ fieldname: "membership_mode" },
		{ fieldname: "import_doctype", allow_in_quick_entry: 1 },
		{ fieldname: "import_filters_display", allow_in_quick_entry: 1 },
		{ fieldname: "auto_update", allow_in_quick_entry: 1 },
	] };
	form.set_meta_and_mandatory_fields();
	assert.equal(form.docfields.map((field) => field.fieldname).join(","), "title,membership_mode");
});

// @dokos
test("dynamic list opens a source after notifying the caller", async () => {
	const { form, frappe, events } = setup();
	form.after_insert = async (doc) => events.push(["callback", doc.name]);
	await form.process_after_insert({ message: { name: "saved-list", owner: "owner@example.com", membership_mode: "Dynamic" } });
	assert.equal(events.map((event) => event[0]).join(","), "clear,callback,source");
	assert.equal(events[2][1], "Email Group Source");
	assert.equal(events[2][2], "saved-list");
	assert.equal(events[2][3], "owner@example.com");
	assert.equal(typeof frappe.source_dialog.after_insert, "function");
	assert.equal(frappe.source_dialog.skip_redirect_on_error, true);
});

// @dokos
test("linked creation updates the calling field before opening a source", async () => {
	const { form, frappe, events } = setup();
	frappe._from_link = {};
	await form.process_after_insert({ message: { name: "saved-list", membership_mode: "Dynamic" } });
	assert.equal(events.map((event) => event[0]).join(","), "clear,link,source");
	assert.equal(typeof frappe.source_dialog.after_insert, "function");
});

// @dokos
test("saving the source does not open its form", async () => {
	for (const linked of [false, true]) {
		const { form, frappe } = setup();
		if (linked) frappe._from_link = {};
		await form.process_after_insert({ message: { name: "saved-list", membership_mode: "Dynamic" } });
		const source_dialog = frappe.source_dialog;
		let redirects = 0;
		const framework = {
			provide() {},
			ui: { Dialog: class {}, form: {} },
			model: { clear_doc() {} },
		};
		vm.runInNewContext(fs.readFileSync("frappe/public/js/frappe/form/quick_entry.js", "utf8"), {
			frappe: framework,
		});
		source_dialog.doc = { doctype: "Email Group Source", name: "new-source" };
		source_dialog.dialog = { doc: { doctype: "Email Group Source", name: "saved-source" } };
		source_dialog.open_form_if_not_list = () => redirects++;
		framework.ui.form.QuickEntryForm.prototype.process_after_insert.call(source_dialog, {
			message: source_dialog.dialog.doc,
		});
		assert.equal(redirects, 0);
		framework.call = (options) => {
			options.error();
			options.always();
		};
		source_dialog.update_doc = () => {};
		source_dialog.open_doc = () => redirects++;
		source_dialog.dialog.working = true;
		framework.ui.form.QuickEntryForm.prototype.insert.call(source_dialog, {});
		assert.equal(redirects, 0);
		assert.equal(source_dialog.dialog.working, false);
	}
});

// @dokos
test("unavailable source quick entry leaves the current page in place", async () => {
	for (const meta of [
		{ quick_entry: 0, fields: [] },
		{ quick_entry: 1, fields: [{ fieldtype: "Table", reqd: 1 }] },
	]) {
		const { form, frappe, events } = setup();
		frappe.get_meta = () => meta;
		await form.process_after_insert({ message: { name: "saved-list", membership_mode: "Dynamic" } });
		assert.equal(events.some((event) => event[0] === "source"), false);
		assert.match(events.find((event) => event[0] === "message")[1], /could not be opened/);
	}
	const { form, frappe, events } = setup();
	frappe.create_routes = { "Email Group Source": "custom-route" };
	await form.process_after_insert({ message: { name: "saved-list", membership_mode: "Dynamic" } });
	assert.equal(events.some((event) => event[0] === "source"), false);
	assert.match(events.find((event) => event[0] === "message")[1], /could not be opened/);
});

// @dokos
test("static lists retain the standard creation flow", async () => {
	const { form, events } = setup();
	await form.process_after_insert({ message: { name: "static-list", membership_mode: "Static" } });
	assert.equal(events.length, 1);
	assert.equal(events[0][0], "base");
});

// @dokos
test("missing source permission leaves the saved list and shows a message", async () => {
	const { form, frappe, events } = setup();
	frappe.model.can_create = () => false;
	await form.process_after_insert({ message: { name: "saved-list", membership_mode: "Dynamic" } });
	assert.equal(form.doc.name, "saved-list");
	assert.equal(events.some((event) => event[0] === "source"), false);
	assert.match(events.find((event) => event[0] === "message")[1], /permission/);
});
