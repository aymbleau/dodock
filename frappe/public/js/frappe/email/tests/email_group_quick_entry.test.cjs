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
		// @dokos
		render_dialog() {}
		get_value(name) { return this.values[name]; }
		set_value(name, value) { this.values[name] = value; return Promise.resolve(); }
		get_values() { return { ...this.values }; }
		set_df_property(name, property, value) { this.fields_dict[name].df[property] = value; }
		refresh_dependency() {}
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
	assert.ok(form.docfields.some((field) => field.fieldname === "membership_mode"));
	assert.ok(!form.docfields.some((field) => field.fieldname === "import_doctype"));
	assert.ok(!form.docfields.some((field) => field.fieldname === "import_filters_display"));
	const auto_update = form.docfields.find((field) => field.fieldname === "auto_update");
	assert.ok(auto_update);
	assert.equal(auto_update.depends_on, "eval:doc.membership_mode === 'Dynamic'");
});

// @dokos
test("quick entry defaults daily updates only on first dynamic selection", async () => {
	const { form } = setup();
	form.values = { membership_mode: "Static", auto_update: 0 };
	form.fields_dict = {
		email_group_type: { df: {}, set_options() {} },
		default_legal_basis: { df: {}, set_options() {} },
		membership_mode: { df: {} },
		auto_update: { df: {} },
	};
	form.render_dialog();
	assert.equal(form.fields_dict.auto_update.df.hidden, 1);
	form.values.membership_mode = "Dynamic";
	await form.fields_dict.membership_mode.df.change();
	assert.equal(form.fields_dict.auto_update.df.hidden, 0);
	assert.equal(form.values.auto_update, 1);
	form.values.auto_update = 0;
	form.values.membership_mode = "Static";
	form.fields_dict.membership_mode.df.change();
	assert.equal(form.fields_dict.auto_update.df.hidden, 1);
	assert.equal(form.get_values().auto_update, 0);
	form.values.membership_mode = "Dynamic";
	form.fields_dict.membership_mode.df.change();
	assert.equal(form.fields_dict.auto_update.df.hidden, 0);
	assert.equal(form.values.auto_update, 0);
	form.values.auto_update = 1;
	form.values.membership_mode = "Static";
	assert.equal(form.get_values().auto_update, 0);

	const prefilled = setup().form;
	prefilled.values = { membership_mode: "Dynamic", auto_update: 0 };
	prefilled.fields_dict = {
		email_group_type: { df: {}, set_options() {} },
		default_legal_basis: { df: {}, set_options() {} },
		membership_mode: { df: {} },
		auto_update: { df: {} },
	};
	prefilled.render_dialog();
	assert.equal(prefilled.fields_dict.auto_update.df.hidden, 0);
	assert.equal(prefilled.values.auto_update, 1);
});

// @dokos
test("full form metadata shows daily update fields only for dynamic lists", () => {
	const meta = JSON.parse(fs.readFileSync("frappe/email/doctype/email_group/email_group.json", "utf8"));
	const auto_update = meta.fields.find((field) => field.fieldname === "auto_update");
	const sync_time = meta.fields.find((field) => field.fieldname === "daily_sync_time");
	assert.equal(auto_update.depends_on, "eval:doc.membership_mode === 'Dynamic'");
	assert.equal(sync_time.depends_on, "eval:doc.membership_mode === 'Dynamic' && doc.auto_update");
});

// @dokos
function setup_full_form(mode = "Static", is_new = true) {
	let handlers;
	const frappe = { ui: { form: { on: (_doctype, value) => { handlers = value; } } } };
	vm.runInNewContext(fs.readFileSync("frappe/email/doctype/email_group/email_group.js", "utf8"), { frappe });
	const frm = {
		doc: { membership_mode: mode, auto_update: 0 },
		is_new: () => is_new,
		set_value: async (field, value) => { frm.doc[field] = value; },
	};
	return { frm, handlers };
}

// @dokos
test("full form preserves a daily update choice when changing modes", async () => {
	const { frm, handlers } = setup_full_form();
	frm.doc.membership_mode = "Dynamic";
	await handlers.membership_mode(frm);
	assert.equal(frm.doc.auto_update, 1);
	frm.doc.auto_update = 0;
	frm.doc.membership_mode = "Static";
	await handlers.membership_mode(frm);
	frm.doc.membership_mode = "Dynamic";
	await handlers.membership_mode(frm);
	assert.equal(frm.doc.auto_update, 0);
	frm.doc.auto_update = 1;
	frm.doc.membership_mode = "Static";
	await handlers.validate(frm);
	assert.equal(frm.doc.auto_update, 0);
	frm.doc.membership_mode = "Dynamic";
	await handlers.membership_mode(frm);
	assert.equal(frm.doc.auto_update, 1);
});

// @dokos
test("full form defaults prefilled new lists but leaves saved lists unchanged", async () => {
	const prefilled = setup_full_form("Dynamic");
	await prefilled.handlers.onload(prefilled.frm);
	assert.equal(prefilled.frm.doc.auto_update, 1);
	const saved = setup_full_form("Dynamic", false);
	await saved.handlers.onload(saved.frm);
	await saved.handlers.membership_mode(saved.frm);
	assert.equal(saved.frm.doc.auto_update, 0);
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
