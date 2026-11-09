// @dokos
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

// @dokos
function setup() {
	class QuickEntryForm {
		set_meta_and_mandatory_fields() {
			this.docfields = this.meta.fields.filter((field) => field.reqd);
		}
		get_value(name) { return this.values[name]; }
		async set_value(name, value) {
			await Promise.resolve();
			this.values[name] = value;
		}
		set_df_property(name, property, value) { this.options = value; }
		attach_doc_and_docfields() {
			this.fields_dict.source_doctype.df = { fieldname: "source_doctype" };
		}
	}
	const metadata = {
		User: JSON.parse(fs.readFileSync("frappe/core/doctype/user/user.json", "utf8")),
		Contact: JSON.parse(fs.readFileSync("frappe/contacts/doctype/contact/contact.json", "utf8")),
		Multiple: { fields: [
			{ fieldname: "phone", fieldtype: "Data", options: "Phone" },
			{ fieldname: "email", fieldtype: "Data", options: "Email" },
			{ fieldname: "other_email", fieldtype: "Data", options: "Email" },
		] },
		Empty: { fields: [] },
	};
	const frappe = {
		ui: { form: { QuickEntryForm } },
		model: { with_doctype: (doctype, callback) => callback() },
		get_meta: (doctype) => metadata[doctype],
	};
	const source = fs.readFileSync("frappe/public/js/frappe/email/email_group_source_quick_entry.js", "utf8");
	vm.runInNewContext(source, { frappe });
	const form = new frappe.ui.form.EmailGroupSourceQuickEntryForm();
	form.meta = { fields: [
		{ fieldname: "source_doctype", reqd: 1 },
		{ fieldname: "selection_mode", reqd: 1 },
		{ fieldname: "generic_email_field" },
	] };
	form.values = {};
	form.doc = {};
	form.fields_dict = { source_doctype: { df: {} } };
	form.set_meta_and_mandatory_fields();
	form.attach_doc_and_docfields(true);
	return form;
}

// @dokos
test("quick entry defaults a compatible field and preserves a user choice", async () => {
	const form = setup();
	assert.ok(form.docfields.some((field) => field.fieldname === "generic_email_field"));
	form.doc.source_doctype = "Multiple";
	await form.update_email_fields(true);
	await Promise.resolve();
	assert.equal(form.values.generic_email_field, "email");
	form.values.generic_email_field = "other_email";
	await form.update_email_fields(false);
	assert.equal(form.values.generic_email_field, "other_email");
	form.values.generic_email_field = "";
	await form.update_email_fields(false);
	assert.equal(form.values.generic_email_field, "");
	form.doc.source_doctype = "Empty";
	await form.update_email_fields(true);
	assert.equal(form.values.generic_email_field, "");
});

// @dokos
test("quick entry finds email fields using the saved link value", async () => {
	const form = setup();
	const source_field = form.fields_dict.source_doctype;
	for (const [doctype, expected] of [["User", "email"], ["Contact", "email_id"]]) {
		form.doc.source_doctype = doctype;
		form.values.source_doctype = "stale displayed label";
		await source_field.df.change();
		await Promise.resolve();
		assert.ok(form.options.includes(expected));
		assert.equal(form.values.generic_email_field, expected);
	}
});

// @dokos
test("the change handler survives a layout refresh replacing the field definition", async () => {
	const form = setup();
	form.attach_doc_and_docfields(true);
	assert.equal(typeof form.fields_dict.source_doctype.df.change, "function");
	form.doc.source_doctype = "User";
	await form.fields_dict.source_doctype.df.change();
	await Promise.resolve();
	assert.equal(form.values.generic_email_field, "email");
});
