// @dokos
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

// @dokos
function make_ui(messages, progress_toasts) {
	return {
		toast(options) {
			if (options.duration !== 0) {
				messages.push(options);
				return { $el: { find: () => ({ css() {} }) } };
			}
			const state = { options, updates: [], close: null, bars: [], dismissed: 0 };
			progress_toasts.push(state);
			return {
				// @dokos
				dismiss() { state.dismissed++; },
				update(value) { state.updates.push(value); },
				$el: { find(selector) {
					return selector === ".es-toast__close"
						? { on: (_event, callback) => { state.close = callback; } }
						: { append: (bar) => state.bars.push(bar) };
				} },
			};
		},
		Progress: class {
			constructor(options) { this.$el = options; this.track = { removeAttribute() {} }; }
		},
	};
}

// @dokos
test("reloading resumes only the current user's tasks and displays the result", async () => {
	const key = "email_group_background_adds";
	const saved = new Map([[key, JSON.stringify([
		{ user: "alice", email_group: "List", job_id: "email_group_add_one" },
		{ user: "bob", email_group: "Other", job_id: "email_group_add_two" },
	])]]);
	const calls = [];
	const messages = [];
	const progress_toasts = [];
	let ready;
	const context = {
		frappe: {
			session: { user: "alice" },
			ui: make_ui(messages, progress_toasts),
			xcall: async (_method, args) => {
				calls.push(args);
				return { status: "finished", result: { summary: { documents: 100, selected: 1, added: 1 } } };
			},
			msgprint: (message) => messages.push(message),
			show_alert() {},
		},
		sessionStorage: { getItem: (key) => saved.get(key), setItem: (key, value) => saved.set(key, value) },
		__: (text, values = []) => text.replace(/\{(\d+)\}/g, (_, i) => values[i]),
		$: () => ({ on: (_event, callback) => { ready = callback; } }),
		document: {},
		setTimeout: (callback) => callback(),
	};
	vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../background_add.js"), "utf8"), context);
	ready();
	await new Promise(setImmediate);
	assert.equal(calls.length, 1);
	assert.equal(calls[0].job_id, "email_group_add_one");
	assert.match(messages[0].description, /Documents analyzed: 100/);
	assert.equal(messages[0].duration, 25000);
	assert.equal(progress_toasts[0].options.duration, 0);
	assert.equal(progress_toasts[0].dismissed, 1);
	assert.deepEqual(JSON.parse(saved.get(key)).map((job) => job.user), ["bob"]);
});

// @dokos
test("uncertain activity warns once and continues checking until the result arrives", async () => {
	const messages = [];
	const progress_toasts = [];
	const statuses = ["uncertain", "uncertain", "finished"];
	const saved = new Map();
	const context = {
		frappe: {
			session: { user: "alice" },
			ui: make_ui(messages, progress_toasts),
			xcall: async () => ({ status: statuses.shift(), result: { summary: { added: 1 } } }),
			msgprint: (message) => messages.push(message),
			show_alert() {},
		},
		sessionStorage: { getItem: (key) => saved.get(key), setItem: (key, value) => saved.set(key, value) },
		__: (text) => text,
		$: () => ({ on() {} }),
		document: {},
		setTimeout: (callback) => callback(),
	};
	vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../background_add.js"), "utf8"), context);
	context.frappe.email_group_background_add.start("List", "email_group_add_one");
	await new Promise(setImmediate);
	assert.equal(messages.length, 2);
	assert.match(messages[0].message, /uncertain.*may still be running/);
	assert.equal(messages[1].type, "success");
	assert.equal(JSON.parse(saved.get("email_group_background_adds")).length, 0);
});

// @dokos
test("progress shows actual processed addresses and stays closed after dismissal", async () => {
	const messages = [];
	const progress_toasts = [];
	const saved = new Map();
	let release;
	let calls = 0;
	const context = {
		frappe: {
			session: { user: "alice" },
			ui: make_ui(messages, progress_toasts),
			xcall: async () => {
				calls++;
				if (calls === 1) return { status: "started", progress: { phase: "adding", processed: 5, total: 10 } };
				return new Promise((resolve) => { release = resolve; });
			},
			msgprint() {},
		},
		sessionStorage: { getItem: (key) => saved.get(key), setItem: (key, value) => saved.set(key, value) },
		__: (text, values = []) => text.replace(/\{(\d+)\}/g, (_, i) => values[i]),
		$: () => ({ on() {} }),
		document: {},
		setTimeout: (callback) => callback(),
	};
	vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../background_add.js"), "utf8"), context);
	context.frappe.email_group_background_add.start("List", "email_group_add_one");
	await new Promise(setImmediate);
	const toast = progress_toasts[0];
	assert.equal(toast.options.duration, 0);
	assert.match(toast.updates[0].description, /5 of 10 eligible addresses processed/);
	assert.equal(toast.bars.at(-1).value, 50);
	toast.close();
	assert.equal(JSON.parse(saved.get("email_group_background_adds"))[0].dismissed, true);
	release({ status: "finished", result: { summary: { added: 10, not_added: 0 } } });
	await new Promise(setImmediate);
	assert.equal(toast.updates.length, 1);
	// @dokos
	assert.equal(toast.dismissed, 0);
	assert.equal(messages[0].duration, 25000);
});

// @dokos
test("partial completion closes progress but failure leaves it visible", async () => {
	const messages = [];
	const progress_toasts = [];
	const saved = new Map();
	const responses = [
		{ status: "finished", result: { summary: { added: 1, not_added: 1 } } },
		{ status: "failed" },
	];
	const context = {
		frappe: {
			session: { user: "alice" },
			ui: make_ui(messages, progress_toasts),
			xcall: async () => responses.shift(),
			msgprint: (message) => messages.push(message),
		},
		sessionStorage: { getItem: (key) => saved.get(key), setItem: (key, value) => saved.set(key, value) },
		__: (text, values = []) => text.replace(/\{(\d+)\}/g, (_, i) => values[i]),
		$: () => ({ on() {} }),
		document: {},
		setTimeout: (callback) => callback(),
	};
	vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../background_add.js"), "utf8"), context);
	context.frappe.email_group_background_add.start("List", "email_group_add_partial");
	await new Promise(setImmediate);
	context.frappe.email_group_background_add.start("List", "email_group_add_failure");
	await new Promise(setImmediate);
	assert.equal(progress_toasts[0].dismissed, 1);
	assert.equal(messages[0].type, "warning");
	assert.equal(progress_toasts[1].dismissed, 0);
	assert.equal(progress_toasts[1].updates.at(-1).type, "error");
});

// @dokos
test("partial result uses a warning toast with the full breakdown", () => {
	let toast;
	let white_space;
	const context = {
		frappe: { ui: { toast: (options) => {
			toast = options;
			return { $el: { find: () => ({ css: (_property, value) => { white_space = value; } }) } };
		} } },
		__: (text, values = []) => text.replace(/\{(\d+)\}/g, (_, i) => values[i]),
		$: () => ({ on() {} }),
		document: {},
	};
	vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../background_add.js"), "utf8"), context);
	context.frappe.email_group_background_add.show_result({ summary: {
		documents: 500, candidates: 10, selected: 1, added: 0, not_added: 1, excluded: 1,
	} });
	assert.equal(toast.duration, 25000);
	assert.equal(toast.type, "warning");
	assert.deepEqual(toast.description.split("\n"), [
		"Documents analyzed: 500",
		"Unique addresses found: 10",
		"Addresses selected: 1",
		"Addresses added: 0",
		"Addresses not added: 1",
		"Excluded addresses: 1",
	]);
	assert.equal(white_space, "pre-line");
});
