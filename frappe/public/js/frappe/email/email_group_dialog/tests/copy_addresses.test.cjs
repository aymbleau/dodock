// @dokos
const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs/promises");
const path = require("node:path");
const esbuild = require("esbuild");
const { parse } = require("@vue/compiler-sfc");
const translate = (message, values = []) =>
  message.replace(/\{(\d+)\}/g, (_, index) => values[index] ?? "");

let CopyAddressesDialog;

// @dokos
test("write to list sends an omitted, empty, or partial selection distinctly", async () => {
  const result = await esbuild.build({
    entryPoints: [path.join(__dirname, "../../email_group_copy_addresses/dialog.js")],
    bundle: true,
    write: false,
    platform: "node",
    format: "cjs",
    external: ["vue", "*.vue"],
  });
  const calls = [];
  const alerts = [];
  const composers = [];
  global.__ = translate;
  global.frappe = {
    provide() {},
    email_group_copy_addresses: {},
    xcall: async (_, args) => {
      calls.push(args);
      return { emails: args.selected_emails === "" ? [] : ["one@example.com"] };
    },
    show_alert: (alert) => alerts.push(alert.message),
    views: { CommunicationComposer: class { constructor(options) { composers.push(options); } } },
  };
  new Function("module", "exports", "require", result.outputFiles[0].text)(
    { exports: {} }, {}, (name) => name === "vue" ? {} : { default: {} },
  );
  const write = frappe.email_group_copy_addresses.write_to_list;
  const frm = { doc: { name: "List", preferred_email_account: "Mail Account" } };
  await write(frm);
  await write(frm, []);
  await write(frm, ["one@example.com", "two@example.com"]);
  assert.equal(Object.hasOwn(calls[0], "selected_emails"), false);
  assert.equal(calls[1].selected_emails, "");
  assert.equal(calls[2].selected_emails, "one@example.com, two@example.com");
  assert.deepEqual(alerts, ["No email addresses selected"]);
  assert.deepEqual(composers[0].bcc, ["one@example.com"]);
  assert.equal(composers[0].preferred_email_account, "Mail Account");
});

// @dokos
async function load_dialog() {
  const result = await esbuild.build({
    entryPoints: [
      path.join(__dirname, "../../email_group_copy_addresses/Dialog.vue"),
    ],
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
    require,
  );
  return module.exports.default;
}

// @dokos
function create_dialog(overrides = {}) {
  const events = [];
  const vm = {
    ...CopyAddressesDialog.data(),
    emailGroup: "Mailing List",
    title: "Mailing List",
    $emit: (...args) => events.push(args),
    $nextTick: (callback) => callback(),
    $refs: { manual_input: { focus() {}, select() {} } },
    ...overrides,
  };
  for (const [name, method] of Object.entries(CopyAddressesDialog.methods)) {
    vm[name] = method.bind(vm);
  }
  for (const [name, getter] of Object.entries(CopyAddressesDialog.computed)) {
    Object.defineProperty(vm, name, { get: () => getter.call(vm) });
  }
  return { vm, events };
}

// @dokos
test.before(async () => {
  CopyAddressesDialog = await load_dialog();
});

// @dokos
test("copy-address preview uses the selected separator and reports hidden addresses", async () => {
  const { build_copy_address_preview } = await import(
    new URL(
      "../../email_group_copy_addresses/utils.mjs",
      `file://${__filename}`,
    )
  );
  const emails = Array.from(
    { length: 10 },
    (_, index) => `person${index}@example.com`,
  );

  assert.equal(
    build_copy_address_preview(emails, ";", translate),
    "person0@example.com; person1@example.com; person2@example.com; person3@example.com; person4@example.com; person5@example.com; person6@example.com; person7@example.com; … and 2 others",
  );
});

// @dokos
test("copy-address CSV has one Email column and one address per row", async () => {
  const { build_copy_address_csv } = await import(
    new URL(
      "../../email_group_copy_addresses/utils.mjs",
      `file://${__filename}`,
    )
  );
  assert.deepEqual(
    JSON.parse(
      JSON.stringify(
        build_copy_address_csv(
          ["one@example.com", "two@example.com"],
          translate,
        ),
      ),
    ),
    [["Email"], ["one@example.com"], ["two@example.com"]],
  );
});

// @dokos
test("copy-address selection spans paginated rows and preserves only checked recipients", async () => {
  const { get_copy_address_page, get_selected_copy_addresses } = await import(
    new URL(
      "../../email_group_copy_addresses/utils.mjs",
      `file://${__filename}`,
    )
  );
  const emails = Array.from(
    { length: 45 },
    (_, index) => `person${index}@example.com`,
  );
  const selected = new Set(emails);
  selected.delete("person4@example.com");
  selected.delete("person24@example.com");

  assert.deepEqual(get_copy_address_page(emails, 1, 20), emails.slice(20, 40));
  assert.equal(get_selected_copy_addresses(emails, selected).length, 43);
  assert.ok(
    !get_selected_copy_addresses(emails, selected).includes(
      "person24@example.com",
    ),
  );
});

// @dokos
test("recipient group summary uses the list label and exact selected BCC count", async () => {
  const { format_recipient_group_label } = await import(
    new URL(
      "../../email_group_copy_addresses/utils.mjs",
      `file://${__filename}`,
    )
  );
  assert.equal(
    format_recipient_group_label("Maintenance Alerts", 500, translate),
    "Maintenance Alerts (500)",
  );
});

// @dokos
test("recipient edit selection keeps only the preselected eligible addresses", async () => {
  global.__ = translate;
  global.frappe = {
    get_user_settings: () => ({}),
    xcall: async () => ({
      emails: ["one@example.com", "two@example.com", "three@example.com"],
      counts: { recipients: 3 },
    }),
  };
  const { vm } = create_dialog({
    selectionMode: true,
    initialSelection: ["two@example.com", "removed@example.com"],
  });

  await vm.load_data(true);
  assert.deepEqual(vm.selected_addresses(), ["two@example.com"]);
  vm.toggle_email("three@example.com", true);
  assert.deepEqual(vm.selected_addresses(), ["two@example.com", "three@example.com"]);
});

// @dokos
test("inactive members are shown as permanently excluded", async () => {
  const source = await fs.readFile(
    path.join(__dirname, "../../email_group_copy_addresses/Dialog.vue"),
    "utf8",
  );
  assert.match(source, /Exclude inactive people/);
  assert.match(source, /counts\.inactive/);
});

// @dokos
test("separator preference is loaded and saved for the user", () => {
  const saved = [];
  global.__ = translate;
  global.frappe = {
    get_user_settings: () => ({ separator: "semicolon" }),
    model: {
      user_settings: {
        save: (...args) => saved.push(args),
      },
    },
  };
  const { vm, events } = create_dialog();

  assert.equal(vm.separator, ";");
  vm.set_separator(",");
  assert.deepEqual(saved, [
    ["Email Group", "copy_addresses", { separator: "comma" }],
  ]);
  assert.deepEqual(events, [["separator", ","]]);
});

// @dokos
test("clipboard denial leaves all addresses available for manual copying", async () => {
  global.__ = translate;
  global.window = { isSecureContext: true };
  global.navigator = {
    clipboard: { writeText: async () => Promise.reject(new Error("denied")) },
  };
  let focused = false;
  let selected = false;
  global.document = {
    createElement: () => ({ value: "", focus() {}, select() {}, remove() {} }),
    body: { appendChild() {} },
    execCommand: () => false,
  };
  global.frappe = {
    get_user_settings: () => ({}),
    xcall: async () => ({
      emails: ["one@example.com", "two@example.com"],
      counts: { recipients: 2 },
    }),
    show_alert() {},
  };
  const { vm, events } = create_dialog({
    $refs: {
      manual_input: {
        focus() {
          focused = true;
        },
        select() {
          selected = true;
        },
      },
    },
  });

  await vm.copy_addresses();
  assert.equal(vm.manual_copy, "one@example.com, two@example.com");
  assert.equal(focused, true);
  assert.equal(selected, true);
  assert.equal(
    events.some(([name]) => name === "close"),
    false,
  );
});

// @dokos
test("unsubscribe link is retrieved from the server and copied to the clipboard", async () => {
  global.__ = translate;
  global.window = { isSecureContext: true };
  const copied = [];
  Object.defineProperty(global, "navigator", {
    configurable: true,
    value: { clipboard: { writeText: async (value) => copied.push(value) } },
  });
  global.frappe = {
    get_user_settings: () => ({}),
    xcall: async (method, args) => {
      assert.equal(
        method,
        "frappe.email.queue.get_mailing_list_preference_url"
      );
      assert.deepEqual(args, { email_group: "Mailing List" });
      return "https://example.com/unsubscribe/signed";
    },
    show_alert() {},
  };
  const { vm } = create_dialog();

  await vm.copy_unsubscribe_link();

  assert.deepEqual(copied, ["https://example.com/unsubscribe/signed"]);
  assert.equal(vm.manual_unsubscribe_link, "");
});

// @dokos
test("unsubscribe link remains available for manual copying when clipboard is denied", async () => {
  global.__ = translate;
  global.window = { isSecureContext: true };
  Object.defineProperty(global, "navigator", {
    configurable: true,
    value: {
      clipboard: { writeText: async () => Promise.reject(new Error("denied")) },
    },
  });
  global.document = {
    createElement: () => ({ value: "", focus() {}, select() {}, remove() {} }),
    body: { appendChild() {} },
    execCommand: () => false,
  };
  global.frappe = {
    get_user_settings: () => ({}),
    xcall: async () => "https://example.com/unsubscribe/signed",
    show_alert() {},
  };
  let focused = false;
  let selected = false;
  const { vm } = create_dialog({
    $refs: {
      manual_unsubscribe_input: {
        focus() {
          focused = true;
        },
        select() {
          selected = true;
        },
      },
    },
  });

  await vm.copy_unsubscribe_link();

  assert.equal(
    vm.manual_unsubscribe_link,
    "https://example.com/unsubscribe/signed"
  );
  assert.equal(focused, true);
  assert.equal(selected, true);
});

// @dokos
test("CSV export downloads the current complete eligible address set", async () => {
  global.__ = translate;
  const downloads = [];
  global.frappe = {
    get_user_settings: () => ({}),
    xcall: async () => ({
      emails: ["one@example.com", "two@example.com"],
      counts: { recipients: 2 },
    }),
    tools: { downloadify: (...args) => downloads.push(args) },
    scrub: (value) => value.toLowerCase().replaceAll(" ", "-"),
  };
  const { vm } = create_dialog();

  await vm.export_csv();
  assert.deepEqual(downloads, [
    [
      [["Email"], ["one@example.com"], ["two@example.com"]],
      null,
      "mailing-list",
    ],
  ]);
});
