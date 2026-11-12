// @dokos
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

// @dokos
test("reloading resumes only the current user's tasks and displays the result", async () => {
	const key = "email_group_background_adds";
	const saved = new Map([[key, JSON.stringify([
		{ user: "alice", email_group: "List", job_id: "email_group_add_one" },
		{ user: "bob", email_group: "Other", job_id: "email_group_add_two" },
	])]]);
	const calls = [];
	const messages = [];
	let ready;
	const context = {
		frappe: {
			session: { user: "alice" },
			ui: { toast: (options) => messages.push(options) },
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
	assert.match(messages[0].description, /100 documents analyzed/);
	assert.equal(messages[0].duration, 25000);
	assert.deepEqual(JSON.parse(saved.get(key)).map((job) => job.user), ["bob"]);
});

// @dokos
test("uncertain activity warns once and continues checking until the result arrives", async () => {
	const messages = [];
	const statuses = ["uncertain", "uncertain", "finished"];
	const saved = new Map();
	const context = {
		frappe: {
			session: { user: "alice" },
			ui: { toast: (options) => messages.push(options) },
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
test("partial result uses a warning toast with the full breakdown", () => {
	let toast;
	const context = {
		frappe: { ui: { toast: (options) => { toast = options; } } },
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
	assert.match(toast.description, /500 documents analyzed.*1 addresses selected.*1 selected addresses not added.*1 excluded addresses/);
});
