// @dokos
const { test, before, beforeEach } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const esbuild = require("esbuild");
const { parse } = require("@vue/compiler-sfc");

let Dialog;
let ListAccess;
let CandidateRow;
let customer_contact_name;
let AddMembersDialog;

// @dokos
async function load(filename) {
  const result = await esbuild.build({
    entryPoints: [path.join(__dirname, "..", filename)],
    bundle: true,
    write: false,
    platform: "node",
    format: "cjs",
    plugins: [
      {
        name: "vue-script",
        setup(build) {
          build.onLoad({ filter: /\.vue$/ }, async ({ path: filename }) => ({
            contents: parse(await fs.readFile(filename, "utf8")).descriptor
              .script.content,
            loader: "js",
            resolveDir: path.dirname(filename),
          }));
        },
      },
    ],
  });
  const module = { exports: {} };
  new Function("module", "exports", "require", result.outputFiles[0].text)(
    module,
    module.exports,
    require
  );
  return module.exports.default;
}

before(async () => {
  global.frappe = { provide() {}, email_group_dialog: {} };
  Dialog = await load("Dialog.vue");
  ListAccess = await load("list_access.js");
  CandidateRow = await load("CandidateRow.vue");
  customer_contact_name = await load("customer_contact_name.js");
  AddMembersDialog = await load("add_members_dialog.js");
});

// @dokos
test("customer group selection includes descendants only when requested", async () => {
  const calls = [];
  frappe.xcall = async (method, args) => { calls.push(args); return ["Customer 1"]; };
  const dialog = new AddMembersDialog({ email_group: "List", customer_source: { reference_doctype: "Customer" } });
  dialog.tab = "group";
  const all = await dialog.get_selection({ source_group: "Retail", include_children: true });
  const exact = await dialog.get_selection({ source_group: "Retail", include_children: false });
  assert.deepEqual(all.filters, [["Customer", "customer_group", "descendants of (inclusive)", "Retail"]]);
  assert.deepEqual(exact.filters, [["Customer", "customer_group", "=", "Retail"]]);
  assert.deepEqual(calls.map((call) => call.email_group), ["List", "List"]);
});

// @dokos
test("customer group changes schedule only the latest preview", async () => {
  const dialog = new AddMembersDialog({ email_group: "List" });
  let group = "Retail";
  let runs = 0;
  dialog.tab = "group";
  dialog.dialog = {
    get_value: () => group,
    footer: { show() {} },
    get_primary_btn: () => ({ removeClass() {} }),
  };
  dialog.run = () => { runs++; };
  dialog.source_changed();
  dialog.source_changed();
  await new Promise((resolve) => setTimeout(resolve, 300));
  assert.equal(runs, 1);
  dialog.source_changed();
  group = "";
  dialog.source_changed();
  await new Promise((resolve) => setTimeout(resolve, 300));
  assert.equal(runs, 1);
});

// @dokos
test("mailing list selection keeps the source list for the preview", async () => {
  let argumentsSent;
  frappe.xcall = async (method, args) => { argumentsSent = args; return ["Member 1"]; };
  const dialog = new AddMembersDialog({ email_group: "Destination" });
  dialog.tab = "mailing_list";
  const selection = await dialog.get_selection({ source_email_group: "Source" });
  assert.deepEqual(selection, { doctype: "Email Group Member", names: ["Member 1"], source_email_group: "Source" });
  assert.equal(argumentsSent.source_email_group, "Source");
});

// @dokos
test("contact email filters use clear labels only in the mailing list context", () => {
  global.__ = (message) => message;
  const dialog = new AddMembersDialog({ email_group: "List" });
  assert.deepEqual(dialog.filter_field_option("Contact", { doctype: "Contact Email", fieldname: "is_primary" }), {
    label: "Primary email address", selected_label: "Primary email address",
  });
  assert.deepEqual(dialog.filter_field_option("Customer", { doctype: "Contact Email", fieldname: "is_primary" }), {});
});

// @dokos
test("filter changes invalidate the preview without handling every click", () => {
  const events = [];
  let options;
  const wrapper = {
    off(name) { events.push(["off", name]); return this; },
    empty() { return this; },
    on(...args) { events.push(["on", ...args]); return this; },
    find() { return { hide() {} }; },
  };
  frappe.model.with_doctype = (_doctype, callback) => callback();
  frappe.ui = { FilterGroup: class { constructor(args) { options = args; this.wrapper = wrapper; } } };
  const dialog = new AddMembersDialog({ email_group: "List" });
  dialog.dialog = {
    get_value: () => "Contact",
    fields_dict: { filters: { $wrapper: wrapper } },
    footer: { show() {} },
    get_primary_btn: () => ({ removeClass() {} }),
  };
  dialog.render_filters();
  assert.equal(typeof options.on_change, "function");
  const version = dialog.version;
  options.on_change();
  assert.equal(dialog.version, version + 1);
  assert.ok(events.some((event) => event[0] === "on" && event[2] === ".add-filter, .remove-filter, .clear-filters"));
  assert.ok(events.some((event) => event[0] === "off" && event[1] === ".emailGroupFilters"));
});

// @dokos
test("repeated document changes do not rebuild or replace the active filter group", () => {
  const callbacks = [];
  const groups = [];
  const wrapper = {
    off() {
      return this;
    },
    empty() {
      return this;
    },
    on() {
      return this;
    },
    find() {
      return { hide() {} };
    },
  };
  frappe.model.with_doctype = (doctype, callback) =>
    callbacks.push({ doctype, callback });
  frappe.ui = {
    FilterGroup: class {
      constructor(args) {
        groups.push(args.doctype);
        this.wrapper = wrapper;
      }
    },
  };
  let doctype = "Contact";
  const dialog = new AddMembersDialog({ email_group: "List" });
  dialog.dialog = {
    get_value: () => doctype,
    fields_dict: { filters: { $wrapper: wrapper } },
    footer: { show() {} },
    get_primary_btn: () => ({ removeClass() {} }),
  };
  dialog.render_filters();
  dialog.render_filters();
  assert.equal(callbacks.length, 1);
  doctype = "Customer";
  dialog.render_filters();
  doctype = "Contact";
  dialog.render_filters();
  callbacks[0].callback();
  callbacks[1].callback();
  callbacks[2].callback();
  assert.deepEqual(groups, ["Contact"]);
  dialog.render_filters();
  assert.equal(callbacks.length, 3);
});

// @dokos
test("selecting a tab updates fields through the dialog API", () => {
  global.__ = (message) => message;
  const fields = {};
  const dialog = new AddMembersDialog({ email_group: "List" });
  dialog.dialog = {
    footer: { show() {} },
    fields_dict: { tabs: { $wrapper: [{ querySelectorAll: () => [] }] } },
    get_primary_btn: () => ({ removeClass() {} }),
    set_df_property: (field, property, value) => { fields[field] = { property, value }; },
    set_primary_action() {},
  };
  dialog.select_tab("filter");
  assert.deepEqual(fields.source_doctype, { property: "hidden", value: 0 });
  assert.deepEqual(fields.email_list, { property: "hidden", value: 1 });
});

// @dokos
test("preview counts distinct addresses and separates exclusions", () => {
  const candidates = [
    { status: "admissible", canonical_email: "person@example.com" },
    { status: "admissible", canonical_email: "person@example.com" },
    { status: "admissible", canonical_email: "info@example.com", is_fallback: true },
    { status: "duplicate", reason: "already_member", canonical_email: "member@example.com" },
    { status: "excluded", reason: "email_group", canonical_email: "optout@example.com" },
    { status: "no_email", reference_doctype: "Customer", reference_name: "C1" },
  ];
  assert.deepEqual(Dialog.computed.preview_counts.call({ candidates }), {
    contacts: 1,
    generic: 1,
    members: 1,
    unsubscribed: 1,
    no_email: 1,
  });
});

// @dokos
test("row status reflects selection, generic addresses, and exclusions", () => {
  global.__ = (message) => message;
  const vm = {
    checkedEmails: ["one@example.com"],
    badge: CandidateRow.methods.badge,
    generic_choice: CandidateRow.methods.generic_choice,
  };
  const row = { status: "admissible", canonical_email: "one@example.com" };
  assert.equal(CandidateRow.methods.row_status.call(vm, row), "Will be added");
  assert.equal(CandidateRow.methods.row_status.call(vm, { ...row, is_fallback: true }), "Generic address");
  assert.equal(CandidateRow.methods.row_status.call(vm, { ...row, canonical_email: "other@example.com" }), "Not selected");
  assert.equal(CandidateRow.methods.row_status.call(vm, { ...row, status: "excluded", reason: "email_group", is_fallback: true }), "Unsubscribed from this list");
});

// @dokos
test("missing email status offers completion only for an accessible target", () => {
  global.__ = (message) => message;
  const vm = { show_complete: CandidateRow.methods.show_complete };
  const email = { status: "no_email", can_complete: true, completion_target: { doctype: "Contact", name: "Contact 1" } };
  assert.equal(CandidateRow.methods.row_status.call(vm, email), "Complete the record");
  assert.equal(CandidateRow.methods.row_status.call(vm, { ...email, can_complete: false }), "No email address");
  assert.equal(CandidateRow.methods.row_status.call(vm, { ...email, completion_target: null }), "No email address");
});

// @dokos
test("customer names prefill contact fields without inventing a company person's name", () => {
  assert.deepEqual(
    customer_contact_name({
      customer_type: "Individual",
      customer_name: "James Maverick",
    }),
    {
      first_name: "James",
      last_name: "Maverick",
    }
  );
  assert.deepEqual(
    customer_contact_name({
      customer_type: "Individual",
      customer_name: "  Jean Pierre  Martin ",
    }),
    {
      first_name: "Jean Pierre",
      last_name: "Martin",
    }
  );
  assert.deepEqual(
    customer_contact_name({
      customer_type: "Individual",
      customer_name: "James",
    }),
    {
      first_name: "James",
      last_name: "",
    }
  );
  assert.deepEqual(
    customer_contact_name({
      first_name: "Marie",
      last_name: "Dupont",
      customer_name: "Other Name",
    }),
    {
      first_name: "Marie",
      last_name: "Dupont",
    }
  );
  assert.deepEqual(
    customer_contact_name({
      customer_type: "Company",
      customer_name: "Example SA",
    }),
    {
      first_name: "",
      last_name: "",
    }
  );
  assert.deepEqual(customer_contact_name(null), {
    first_name: "",
    last_name: "",
  });
});

beforeEach(() => {
  global.__ = (text, values = []) =>
    text.replace(/\{(\d+)\}/g, (_, i) => values[i]);
  global.frappe = {
    boot: { desk_settings: { bulk_actions: true } },
    model: { can_write: () => true },
    db: {
      get_doc: async (_, name) => ({
        name,
        email_group_type: name,
        membership_mode: "Static",
        total_subscribers: 0,
      }),
    },
    email_group_dialog: {},
    email_group_background_add: { show_result() {} },
  };
});

// @dokos
function component(overrides = {}) {
  const vm = {
    ...Dialog.data(),
    doctype: "Contact",
    docnames: ["One", "Two"],
    on_close() {},
    on_added: null,
    on_submitting: null,
    on_create_list: null,
    on_create_contact: null,
    on_complete_contact: null,
    can_create_contact: false,
    can_create_list: false,
    ...overrides,
  };
  for (const [name, method] of Object.entries(Dialog.methods))
    vm[name] = method.bind(vm);
  for (const [name, getter] of Object.entries(Dialog.computed))
    Object.defineProperty(vm, name, { get: () => getter.call(vm) });
  return vm;
}

// @dokos
function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => {
    resolve = yes;
    reject = no;
  });
  return { promise, resolve, reject };
}

// @dokos
function candidate(name, status = "admissible", reason = null) {
  return {
    reference_doctype: "Contact",
    reference_name: name,
    canonical_email: "shared@example.com",
    email: "shared@example.com",
    status,
    reason,
  };
}

// @dokos
test("generic fallback choice is sent to preview and addition", async () => {
  const calls = [];
  frappe.xcall = async (method, args) => {
    calls.push({ method, args });
    return method.endsWith("preview_candidates")
      ? { results: [candidate("One")] }
      : { summary: { added: 1 } };
  };
  const vm = component({ allow_generic_fallback: false, preselect_admissible: true });
  await vm.load_preview("List");
  await vm.submit();
  assert.equal(calls[0].args.allow_generic_fallback, 0);
  assert.equal(calls[1].args.allow_generic_fallback, 0);
});

// @dokos
test("changed filter keeps the dialog open and asks for a new preview", async () => {
  let message;
  let closed = false;
  let added = false;
  let submittedContext;
  frappe.show_alert = (value) => {
    message = value.message;
  };
  frappe.xcall = async (method, args) => {
    if (method.endsWith("preview_candidates"))
      return { results: [candidate("One")] };
    submittedContext = args.filter_context;
    return { filter_changed: true };
  };
  const filter_context = {
    doctype: "Contact",
    filters: { first_name: "Example" },
  };
  const vm = component({
    filter_context,
    preselect_admissible: true,
    on_close: () => {
      closed = true;
    },
    on_added: () => {
      added = true;
    },
  });
  await vm.load_preview("List");
  await vm.submit();
  assert.deepEqual(submittedContext, filter_context);
  assert.match(message, /preview the filter again/i);
  assert.equal(closed, false);
  assert.equal(added, false);
});

// @dokos
test("partial addition reports both added and not added addresses", async () => {
  let result;
  frappe.email_group_background_add = {
    show_result: (value) => {
      result = value;
    },
  };
  frappe.xcall = async (method) =>
    method.endsWith("preview_candidates")
      ? { results: [candidate("One")] }
      : { summary: { documents: 2, candidates: 2, added: 1, not_added: 1 } };
  const vm = component({ preselect_admissible: true });
  await vm.load_preview("List");
  await vm.submit();
  assert.equal(result.summary.added, 1);
  assert.equal(result.summary.not_added, 1);
});

// @dokos
test("queued addition starts tracking without reporting success", async () => {
  let tracked;
  let closed = false;
  let added = false;
  frappe.show_alert = () => {};
  frappe.xcall = async (method) =>
    method.endsWith("preview_candidates")
      ? { results: [candidate("One")] }
      : { queued: true, job_id: "email_group_add_test" };
  const vm = component({
    preselect_admissible: true,
    on_close: () => {
      closed = true;
    },
    on_added: () => {
      added = true;
    },
  });
  vm.track_add_job = (group, job) => {
    tracked = { group, job };
  };
  await vm.load_preview("List");
  await vm.submit();
  assert.deepEqual(tracked, { group: "List", job: "email_group_add_test" });
  assert.equal(closed, true);
  assert.equal(added, false);
});

// @dokos
test("interrupted addition shows an error and keeps the dialog open", async () => {
  let message;
  let closed = false;
  frappe.show_alert = (value) => {
    message = value;
  };
  frappe.xcall = async (method) => {
    if (method.endsWith("preview_candidates"))
      return { results: [candidate("One")] };
    throw new Error("Simulated interruption");
  };
  const vm = component({
    preselect_admissible: true,
    on_close: () => {
      closed = true;
    },
  });
  await vm.load_preview("List");
  await vm.submit();
  assert.match(message.message, /Unable to add/);
  assert.equal(closed, false);
});

test("shared addresses have distinct rows and a single selectable address", async () => {
  frappe.xcall = async () => ({
    results: [
      candidate("One"),
      candidate("Two", "duplicate", "duplicate_in_batch"),
    ],
  });
  const vm = component();
  await vm.load_preview("First list");
  assert.equal(vm.candidate_count, 1);
  assert.notEqual(vm.candidates[0].row_key, vm.candidates[1].row_key);
  vm.toggle(vm.candidates[0]);
  assert.equal(vm.is_checked(vm.candidates[1]), false);
  assert.equal(vm.selectable_checked.length, 1);
  assert.match(vm.exclusion_summary, /1 already included/);
});

test("exclusion summary reports unique addresses and creating a list delegates", async () => {
  frappe.xcall = async () => ({
    results: [
      {
        ...candidate("One", "excluded", "email_group"),
        full_name: "Aline Petit",
        email: "aline.petit@example.com",
        canonical_email: "aline.petit@example.com",
      },
    ],
  });
  const vm = component();
  await vm.load_preview("First list");
  assert.match(vm.exclusion_summary, /1 excluded/);
  assert.equal(vm.display_name(vm.candidates[0]), "Aline Petit");
  let created = 0;
  const creator = component({
    can_create_list: true,
    on_create_list: () => {
      created++;
    },
  });
  creator.create_list();
  assert.equal(created, 1);
});

test("a dynamic preview selects every admissible address without allowing individual changes", async () => {
  frappe.xcall = async () => ({
    results: [candidate("One"), candidate("Two")],
  });
  const vm = component({ selection_read_only: true });
  await vm.load_preview("First list");
  assert.deepEqual(vm.checked, ["shared@example.com"]);
  vm.toggle(vm.candidates[0]);
  assert.deepEqual(vm.checked, ["shared@example.com"]);
});

test("exclusive generic choices require one admissible fallback and contact permission", async () => {
  const fallback = {
    ...candidate("Source"),
    reference_doctype: "Contact",
    reference_name: "Source",
    email: "shared-box@example.com",
    canonical_email: "shared-box@example.com",
    is_fallback: true,
  };
  frappe.xcall = async () => ({ results: [fallback] });
  const vm = component({ can_create_contact: true, docnames: ["Source"] });
  await vm.load_preview("First list");
  assert.equal(vm.generic_rows[0].show_exclusive_generic_choice, true);
  assert.deepEqual(vm.checked, ["shared-box@example.com"]);

  vm.set_generic_choice({ email: vm.generic_rows[0], choice: "contact" });
  assert.deepEqual(vm.checked, []);
  assert.deepEqual(vm.selectable_checked, ["shared-box@example.com"]);
  vm.set_generic_choice({ email: vm.generic_rows[0], choice: "generic" });
  assert.deepEqual(vm.checked, ["shared-box@example.com"]);

  for (const results of [
    [
      fallback,
      {
        ...candidate("Source"),
        reference_doctype: "Contact",
        reference_name: "Source",
      },
    ],
    [
      fallback,
      {
        ...fallback,
        email: "other@example.com",
        canonical_email: "other@example.com",
      },
    ],
    [{ ...fallback, status: "excluded" }],
  ]) {
    frappe.xcall = async () => ({ results });
    await vm.load_preview("First list");
    assert.equal(vm.generic_rows[0].show_exclusive_generic_choice, false);
  }

  frappe.xcall = async () => ({ results: [fallback] });
  const no_permission = component({
    can_create_contact: false,
    docnames: ["Source"],
  });
  await no_permission.load_preview("First list");
  assert.equal(
    no_permission.generic_rows[0].show_exclusive_generic_choice,
    false
  );
  const mailing_list = component({
    can_create_contact: true,
    source_email_group: "Source list",
    docnames: ["Source"],
  });
  await mailing_list.load_preview("First list");
	assert.equal(mailing_list.generic_rows[0].show_exclusive_generic_choice, true);
});

test("creating a contact refreshes candidates and automatically subscribes it", async () => {
  const fallback = {
    ...candidate("Source"),
    reference_doctype: "Contact",
    reference_name: "Source",
    email: "shared-box@example.com",
    canonical_email: "shared-box@example.com",
    is_fallback: true,
  };
  let previews = 0;
  let addition;
  let created;
  let closed = false;
  frappe.msgprint = () => {};
  const vm = component({
    can_create_contact: true,
    docnames: ["Source"],
    on_create_contact: async (row) => {
      created = row;
      return row.email;
    },
    on_close: () => {
      closed = true;
    },
  });
  frappe.xcall = async (method, args) => {
    if (method.endsWith("preview_candidates")) {
      previews++;
      return {
        results: [
          previews === 1
            ? fallback
            : {
                ...fallback,
                is_fallback: false,
                contact: "New Contact",
                full_name: "New Contact",
              },
        ],
      };
    }
    addition = args;
    return { summary: { documents: 1, candidates: 1, added: 1, not_added: 0 } };
  };

  await vm.load_preview("First list");
  vm.set_generic_choice({ email: vm.generic_rows[0], choice: "contact" });
  await vm.submit();

  assert.equal(created.reference_name, "Source");
  assert.equal(created.email, "shared-box@example.com");
  assert.equal(previews, 2);
  assert.deepEqual(addition.selection, ["shared-box@example.com"]);
  assert.equal(closed, true);
});

test("common generic addresses are selected by default", async () => {
  frappe.xcall = async () => ({
    results: [
      {
        ...candidate("Generic"),
        email: "contact@example.com",
        canonical_email: "contact@example.com",
        is_fallback: true,
      },
      {
        ...candidate("Named"),
        email: "camille@example.com",
        canonical_email: "camille@example.com",
        is_fallback: true,
      },
    ],
  });
  const vm = component();
  await vm.load_preview("First list");
  assert.deepEqual(vm.checked, ["contact@example.com"]);
});

// @dokos
test("bulk source previews select eligible rows and keep the first six visible", async () => {
  const results = Array.from({ length: 7 }, (_, index) => ({
    ...candidate(`Contact ${index}`),
    canonical_email: `person${index}@example.com`,
    email: `person${index}@example.com`,
  }));
  frappe.xcall = async () => ({ results });
  const vm = component({
    preselect_admissible: true,
    docnames: results.map((row) => row.reference_name),
  });
  await vm.load_preview("First list");

  assert.equal(vm.selectable_checked.length, 7);
  assert.equal(vm.all_candidate_rows.length, 7);
  assert.equal(vm.visible_candidate_rows.length, 6);
  vm.show_all_rows = true;
  assert.equal(vm.visible_candidate_rows.length, 7);
});

// @dokos
test("bulk preview summary counts missing contacts and addresses", async () => {
  frappe.xcall = async () => ({
    results: [
      { ...candidate("No Contact", "no_contact"), canonical_email: null },
      { ...candidate("No Email", "no_email"), canonical_email: null },
    ],
  });
  const vm = component({ preselect_admissible: true });
  await vm.load_preview("First list");

  assert.match(vm.exclusion_summary, /1 without a contact/);
  assert.match(vm.exclusion_summary, /1 without an email address/);
});

// @dokos
test("select all toggles every admissible email and supports partial selection", async () => {
  frappe.xcall = async () => ({
    results: [
      candidate("One"),
      { ...candidate("Two"), canonical_email: "two@example.com" },
    ],
  });
  const vm = component({ preselect_admissible: true });
  await vm.load_preview("First list");
  assert.equal(vm.select_all_checked, true);
  vm.toggle(vm.candidates[0]);
  assert.equal(vm.select_all_checked, false);
  assert.equal(vm.select_all_indeterminate, true);
  vm.toggle_all(true);
  assert.deepEqual(vm.checked, ["shared@example.com", "two@example.com"]);
  assert.equal(vm.select_all_checked, true);
  vm.toggle_all(false);
  assert.deepEqual(vm.checked, []);
  assert.equal(vm.select_all_indeterminate, false);
});

// @dokos
test("candidate checkboxes bind their checked state to the selected email list", async () => {
  const filename = path.join(__dirname, "..", "CandidateRow.vue");
  const source = await fs.readFile(filename, "utf8");

  assert.match(
    source,
    /:checked="checkedEmails\.includes\(email\.canonical_email\)"/
  );
  assert.match(source, /@change="\$emit\('toggle', email\)"/);
  assert.ok(CandidateRow.props.checkedEmails);
  assert.ok(CandidateRow.props.selectionReadOnly);
});

// @dokos
test("radio choices keep native exclusive controls with button styling", async () => {
  const dialog_source = await fs.readFile(
    path.join(__dirname, "..", "Dialog.vue"),
    "utf8"
  );
  const row_source = await fs.readFile(
    path.join(__dirname, "..", "CandidateRow.vue"),
    "utf8"
  );

  assert.match(
    dialog_source,
    /type="radio"[\s\S]*?:checked="selection_mode === 'Primary Contact'"/
  );
  assert.match(dialog_source, /email-group-dialog__radio-button/);
  assert.match(
    row_source,
    /type="radio"[\s\S]*?:checked="generic_choice\(email\) === 'generic'"/
  );
  assert.match(row_source, /email-group-dialog__radio-button/);
  assert.match(row_source, /\.email-group-dialog__radio-button\.is-selected/);
});

test("completing a contact preserves the current addition context", () => {
  let context;
  const vm = component({
    on_complete_contact: (value) => {
      context = value;
    },
  });
  vm.list_name = "First list";
  vm.selection_mode = "All Contacts";
  vm.complete_record({ contact: "No Email Contact" });
  assert.deepEqual(context, {
    contact: "No Email Contact",
    list_name: "First list",
    selection_mode: "All Contacts",
  });
});

test("all contacts mode refreshes the preview with every contact address", async () => {
  const calls = [];
  frappe.xcall = async (_, args) => {
    calls.push(args);
    return {
      results:
        args.selection_mode === "All Contacts"
          ? [
              candidate("One"),
              {
                ...candidate("One"),
                email: "secondary@example.com",
                canonical_email: "secondary@example.com",
              },
            ]
          : [candidate("One")],
    };
  };
  const vm = component({ docnames: ["One"] });
  await vm.load_preview("First list");
  await vm.set_mode("All Contacts");
  assert.equal(calls.at(-1).selection_mode, "All Contacts");
  assert.deepEqual(
    vm.candidates.map((row) => row.canonical_email),
    ["shared@example.com", "secondary@example.com"]
  );
});

test("a source mailing list is kept for preview and submission", async () => {
  const calls = [];
  frappe.xcall = async (_, args) => {
    calls.push(args);
    return { results: [candidate("One")] };
  };
  const vm = component({ source_email_group: "Source list" });
  await vm.load_preview("Target list");
  assert.equal(calls[0].source_email_group, "Source list");
  vm.toggle(vm.candidates[0]);
  frappe.msgprint = () => {};
  vm.submit();
  await new Promise(setImmediate);
  assert.equal(calls.at(-1).source_email_group, "Source list");
});

test("a contact groups its addresses and labels only the primary email", () => {
  const primary = {
    ...candidate("One"),
    contact: "Contact One",
    full_name: "Contact One",
    is_primary_email: true,
    row_key: "primary",
  };
  const secondary = {
    ...candidate("One"),
    contact: "Contact One",
    full_name: "Contact One",
    email: "secondary@example.com",
    canonical_email: "secondary@example.com",
    row_key: "secondary",
  };
  const vm = component({ candidates: [primary, secondary] });
  assert.equal(vm.contact_rows.length, 1);
  assert.deepEqual(
    vm.contact_rows[0].emails.map((row) => row.canonical_email),
    ["shared@example.com", "secondary@example.com"]
  );
  assert.equal(CandidateRow.methods.badge(primary), "Primary email");
  assert.equal(CandidateRow.methods.badge(secondary), null);
});

test("a later list preview wins and submission is blocked while loading", async () => {
  const pending = {};
  frappe.xcall = (_, args) => (pending[args.email_group] = deferred()).promise;
  const vm = component();
  const first = vm.load_preview("First");
  await new Promise(setImmediate);
  const second = vm.load_preview("Second");
  await new Promise(setImmediate);
  assert.equal(vm.can_submit, false);
  pending.Second.resolve({ results: [candidate("Two")] });
  await second;
  vm.toggle(vm.candidates[0]);
  assert.equal(vm.can_submit, true);
  pending.First.resolve({ results: [candidate("One")] });
  await first;
  assert.equal(vm.candidates[0].reference_name, "Two");
  assert.equal(vm.list_info.nature, "Second");
});

test("clearing the target or unmounting invalidates a pending preview", async () => {
  for (const cancel of [
    (vm) => vm.load_preview(null),
    (vm) => Dialog.beforeUnmount.call(vm),
  ]) {
    const pending = deferred();
    frappe.xcall = () => pending.promise;
    const vm = component();
    const loading = vm.load_preview("First");
    await new Promise(setImmediate);
    cancel(vm);
    pending.resolve({ results: [candidate("One")] });
    await loading;
    assert.equal(vm.candidates.length, 0);
    assert.equal(vm.can_submit, false);
  }
});

test("a failed preview can be retried", async () => {
  frappe.xcall = async () => {
    throw new Error("offline");
  };
  const vm = component();
  await vm.load_preview("First");
  assert.equal(vm.loading, false);
  assert.ok(vm.load_error);
  frappe.xcall = async () => ({ results: [candidate("One")] });
  await vm.load_preview("First");
  assert.equal(vm.load_error, null);
  assert.equal(vm.list_loaded, true);
});

// @dokos
test("large previews wait for the background result", async () => {
  const calls = [];
  frappe.xcall = async (method) => {
    calls.push(method);
    if (method.endsWith("start_candidate_preview")) return { queued: true, job_id: "job" };
    return { status: "finished", result: { results: [candidate("One")] } };
  };
  const vm = component({ docnames: Array.from({ length: 100 }, (_, i) => `Contact ${i}`) });
  await vm.load_preview("First");
  assert.equal(vm.list_loaded, true);
  assert.equal(vm.candidates.length, 1);
  assert.ok(calls.some((method) => method.endsWith("get_candidate_preview_job")));
});

test("submission sends only the snapshot and reports server counts once", async () => {
  const vm = component();
  frappe.xcall = async () => ({ results: [candidate("One")] });
  await vm.load_preview("First");
	vm.legal_basis = "Consent (Opt-In)";
  vm.toggle(vm.candidates[0]);
  const pending = deferred();
  const calls = [];
  const messages = [];
  frappe.xcall = (_, args) => {
    calls.push(args);
    return pending.promise;
  };
  frappe.email_group_background_add = {
    show_result: (result) => messages.push(result),
  };
  vm.submit();
  vm.submit();
  assert.equal(calls.length, 1);
	assert.equal(calls[0].legal_basis, "Consent (Opt-In)");
  assert.deepEqual(
    calls[0].references.map((row) => row.reference_name),
    ["One", "Two"]
  );
  pending.resolve({
    summary: {
      documents: 2,
      candidates: 1,
      added: 1,
      not_added: 0,
      no_permission: 1,
    },
  });
  await new Promise(setImmediate);
  assert.equal(messages[0].summary.documents, 2);
  assert.equal(messages[0].summary.added, 1);
  assert.equal(messages[0].summary.no_permission, 1);
});

// @dokos
function listview() {
  const state = {
    names: ["Onscreen", "Offscreen"],
    actions: [],
    header: "",
    shown: false,
  };
  const entry = {
    hide() {
      state.shown = false;
      return this;
    },
    show() {
      state.shown = true;
      return this;
    },
    data() {
      return this;
    },
  };
  const item = { 0: { isConnected: true }, closest: () => entry };
  const header = {
    find: () => ({ length: state.header ? 1 : 0 }),
    text: (text) => {
      state.header = text;
    },
    empty() {
      state.header = "";
      return this;
    },
    append(span) {
      state.header = span.value;
    },
  };
  global.$ = () => ({
    text(value) {
      this.value = value;
      return this;
    },
    insertBefore() {
      return this;
    },
    insertAfter() {
      return this;
    },
    add() {
      return this;
    },
    remove() { 
      return this; 
    },
  });
  const view = {
    doctype: "Contact",
    data: [{ name: "Onscreen" }, { name: "Unselected" }],
    get_checked_items: (names_only) => {
      assert.equal(names_only, true);
      return state.names.slice();
    },
    $checkbox_actions: { find: () => header },
    page: {
      wrapper: {
        on: (_, handler) => {
          state.hide = handler;
        },
      },
      actions: {
        find: () => ({ filter: () => ({ closest: () => ({ length: 0 }) }) }),
      },
      add_actions_menu_item: (label, action) => {
        state.actions.push({ label, action });
        return item;
      },
    },
  };
  return { state, access: new ListAccess(view) };
}

test("list action uses checked names including offscreen rows and freezes the selection", async () => {
  const { state, access } = listview();
  frappe.xcall = async (_, args) => {
    assert.deepEqual(args.docnames, ["Onscreen", "Offscreen"]);
    return {
      eligible: true,
      summary: { documents: 2, candidates: 1, no_contact: 0 },
    };
  };
  await access.load(state.names.slice(), access.version);
  assert.equal(state.shown, true);
  assert.match(state.header, /2 documents selected/);
  assert.match(state.header, /1 candidates eligible to mailing list/);
  let opened;
  frappe.email_group_dialog.show = (options) => {
    opened = options;
  };
  state.actions[0].action();
  state.names.push("Newly selected");
  assert.deepEqual(opened.docnames, ["Onscreen", "Offscreen"]);
});

test("deselection and navigation discard obsolete selection summaries", async () => {
  for (const clear of [
    (state, access) => {
      state.names = [];
      access.update();
    },
    (state) => state.hide(),
  ]) {
    const { state, access } = listview();
    const pending = deferred();
    frappe.xcall = () => pending.promise;
    const loading = access.load(state.names.slice(), access.version);
    clear(state, access);
    pending.resolve({
      eligible: true,
      summary: { documents: 2, candidates: 2, no_contact: 0 },
    });
    await loading;
    assert.equal(state.actions.length, 0);
    assert.equal(state.shown, false);
  }
});

test("selection changes are debounced and empty selection makes no request", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { state, access } = listview();
  const requests = [];
  frappe.xcall = async (_, args) => {
    requests.push(args.docnames);
    return { eligible: false };
  };
  access.update();
  t.mock.timers.tick(200);
  state.names = ["Other"];
  access.update();
  t.mock.timers.tick(249);
  assert.equal(requests.length, 0);
  t.mock.timers.tick(1);
  await new Promise(setImmediate);
  assert.deepEqual(requests, [["Other"]]);
  state.names = [];
  access.update();
  t.mock.timers.tick(250);
  assert.equal(requests.length, 1);
});

// @dokos
test("a large selection is previewed on a sample and added with select_all", async () => {
  let preview_args;
  let add_args;
  frappe.show_alert = () => {};
  frappe.email_group_background_add = { show_result() {} };
  frappe.xcall = async (method, args) => {
    if (method.endsWith("preview_candidates")) {
      preview_args = args;
      return {
        results: [candidate("One")],
        preview: {
          truncated: true,
          total_documents: 1503,
          sampled_documents: 200,
        },
      };
    }
    add_args = args;
    return { summary: { added: 1, not_added: 0 } };
  };
  const vm = component({});
  await vm.load_preview("List");
  assert.equal(preview_args.sample_limit, 200);
  assert.equal(vm.is_sample, true);
  assert.match(vm.sample_notice, /first 200 records/);
  assert.deepEqual(vm.checked, ["shared@example.com"]);
  vm.toggle(vm.candidates[0]);
  assert.deepEqual(vm.checked, ["shared@example.com"]);
  await vm.submit();
  assert.equal(add_args.select_all, true);
});

// @dokos
test("a small selection is not a sample and keeps its explicit selection", async () => {
  frappe.xcall = async () => ({
    results: [candidate("One")],
    preview: { truncated: false, total_documents: 1, sampled_documents: 1 },
  });
  const vm = component({});
  await vm.load_preview("List");
  assert.equal(vm.is_sample, false);
  assert.equal(vm.sample_notice, "");
});

// @dokos
test("a background sample with no eligible addresses still allows adding all records", async () => {
  let preview_args;
  let add_args;
  frappe.email_group_background_add = { show_result() {} };
  frappe.xcall = async (method, args) => {
    if (method.endsWith("start_candidate_preview")) {
      preview_args = args;
      return { queued: true, job_id: "job" };
    }
    add_args = args;
    return { summary: { added: 1, not_added: 0 } };
  };
  const vm = component({ docnames: Array.from({ length: 1503 }, (_, i) => `Contact ${i}`) });
  vm.wait_for_preview = async () => ({
    results: [],
    preview: { truncated: true, total_documents: 1503, sampled_documents: 200 },
  });
  await vm.load_preview("List");
  assert.equal(preview_args.sample_limit, 200);
  assert.equal(vm.is_sample, true);
  assert.match(vm.sample_notice, /first 200 records/);
  assert.equal(vm.can_submit, true);
  await vm.submit();
  assert.equal(add_args.select_all, true);
  assert.equal(add_args.references.length, 1503);
});

// @dokos
test("selection explanation covers samples and automatic updates without duplication", () => {
  const vm = component({ preview_info: { truncated: true }, selection_read_only: true });
  assert.match(vm.sample_notice, /first 200 records/);
  assert.match(vm.sample_notice, /turn off automatic updates/);
  vm.selection_read_only = false;
  assert.doesNotMatch(vm.sample_notice, /turn off automatic updates/);
  vm.preview_info = { truncated: false };
  assert.equal(vm.sample_notice, "");
  vm.selection_read_only = true;
  assert.match(vm.sample_notice, /selected automatically/);
});
