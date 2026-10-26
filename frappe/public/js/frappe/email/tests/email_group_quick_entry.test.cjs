// @dokos
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

// @dokos
function loadQuickEntryForm() {
  class QuickEntryForm {
    set_meta_and_mandatory_fields() {
      this.docfields = this.metaFields.filter(
        (df) =>
          (df.reqd || df.allow_in_quick_entry) &&
          !df.read_only &&
          !df.is_virtual &&
          df.fieldtype !== "Tab Break"
      );
    }

    update_doc(data) {
      Object.assign(this.doc, data);
      return this.doc;
    }

    refresh_dependency() {
      this.base_dependency_refreshes =
        (this.base_dependency_refreshes || 0) + 1;
    }
  }

  class FilterGroup {
    constructor(options) {
      this.options = options;
      this.wrapper = { find: () => ({ hide() {} }), empty() {} };
    }

    get_filters() {
      return [["User", "name", "=", "user@example.com"]];
    }

    add_filters_to_filter_group(filters) {
      this.filters = filters;
    }
  }

  const frappe = {
    ui: { form: { QuickEntryForm }, FilterGroup },
    model: { with_doctype: (_doctype, callback) => callback() },
  };
  const source = fs.readFileSync(
    "frappe/public/js/frappe/email/email_group_quick_entry.js",
    "utf8"
  );
  vm.runInNewContext(source, { frappe });
  return frappe.ui.form.EmailGroupQuickEntryForm;
}

// @dokos
test("dynamic quick entry exposes source filters and clears them for static lists", () => {
  const EmailGroupQuickEntryForm = loadQuickEntryForm();
  const form = new EmailGroupQuickEntryForm();
  form.metaFields = [
    { fieldname: "membership_mode", options: "Static\nDynamic", reqd: 1 },
    { fieldname: "import_doctype", hidden: 1, depends_on: "auto_update" },
    { fieldname: "auto_update" },
    { fieldname: "import_filters_display", depends_on: "auto_update" },
  ];
  form.meta = { fields: form.metaFields };
  form.set_meta_and_mandatory_fields();

  for (const fieldname of [
    "import_doctype",
    "auto_update",
    "import_filters_display",
  ]) {
    const field = form.docfields.find((df) => df.fieldname === fieldname);
    assert.ok(field);
    assert.equal(field.hidden, fieldname !== "import_doctype");
    assert.equal(field.depends_on, null);
  }
  assert.equal(form.metaFields[1].hidden, 1);
  assert.equal(form.metaFields[1].depends_on, "auto_update");

  form.fields_dict = {
    membership_mode: { get_value: () => form.mode },
    import_doctype: {
      get_value: () => form.doctype,
      df: { hidden_due_to_dependency: true },
      $wrapper: { toggleClass: () => {} },
      toggle: (show) => (form.import_doctype_visible = show),
    },
    auto_update: {
      df: { hidden_due_to_dependency: true },
      $wrapper: { toggleClass: () => {} },
      toggle: (show) => (form.auto_update_visible = show),
    },
    import_filters_display: {
      df: { hidden_due_to_dependency: true },
      $wrapper: { toggleClass: () => {}, empty() {} },
      toggle: (show) => (form.filters_visible = show),
    },
  };
  form.mode = "Static";
  form.doctype = "User";
  form.doc = { import_filters: "[]" };
  form.update_source_field_visibility();
  form.update_filter_widget();
  assert.equal(form.import_doctype_visible, false);
  assert.equal(form.auto_update_visible, false);
  assert.equal(form.filters_visible, false);
  assert.equal(
    form.fields_dict.import_doctype.df.hidden_due_to_dependency,
    false
  );
  assert.equal(form.fields_dict.auto_update.df.hidden_due_to_dependency, false);

  form.mode = "Dynamic";
  form.update_source_field_visibility();
  form.update_filter_widget();
  assert.equal(form.import_doctype_visible, true);
  assert.equal(form.auto_update_visible, true);
  assert.equal(form.filters_visible, true);

  form.doc = {
    membership_mode: "Dynamic",
    import_doctype: "User",
    auto_update: 1,
  };
  assert.equal(form.update_doc({}).import_doctype, "User");
  assert.equal(form.doc.auto_update, 1);
  assert.equal(
    form.doc.import_filters,
    JSON.stringify([["User", "name", "=", "user@example.com"]])
  );

  form.doc.membership_mode = "Static";
  assert.equal(form.update_doc({}).import_doctype, null);
  assert.equal(form.doc.auto_update, 0);
});

// @dokos
test("source visibility is reapplied after dependency refresh", () => {
  const EmailGroupQuickEntryForm = loadQuickEntryForm();
  const form = new EmailGroupQuickEntryForm();
  form.fields_dict = { membership_mode: {} };
  form.update_source_field_visibility = () => {
    form.source_visibility_refreshes =
      (form.source_visibility_refreshes || 0) + 1;
  };
  form.update_filter_widget = () => {
    form.filter_widget_refreshes = (form.filter_widget_refreshes || 0) + 1;
  };

  form.refresh_dependency();

  assert.equal(form.base_dependency_refreshes, 1);
  assert.equal(form.source_visibility_refreshes, 1);
  assert.equal(form.filter_widget_refreshes, 1);
});
