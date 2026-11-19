// @dokos
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

// @dokos
function makeSync(request) {
	const alerts = [];
	const errors = [];
	let refreshes = 0;
	const state = { active: false, starting: false, canWrite: true, activity: "" };
	const frappe = {
		xcall: request,
		show_alert: (alert) => alerts.push(alert),
		msgprint: (error) => errors.push(error),
		utils: { escape_html: (text) => text.replaceAll("<", "&lt;") },
	};
	const source = fs.readFileSync("frappe/public/js/frappe/email/email_group_dashboard/sync.js", "utf8");
	const start = vm.runInNewContext(
		source.replace("export async function", "async function") + "; startEmailGroupSync",
		{ frappe, __: (text) => text },
	);
	const run = () => start({ doc: { name: "test-group" } }, state, async () => refreshes++);
	return { run, state, alerts, errors, getRefreshes: () => refreshes };
}

// @dokos
test("manual synchronization reports a queued task and refreshes its history", async () => {
	let calls = 0;
	const sync = makeSync(async (method, args) => {
		calls++;
		assert.match(method, /synchronize_email_group_now$/);
		assert.equal(args.email_group, "test-group");
		return { queued: true, log_name: "sync-log" };
	});
	await sync.run();
	assert.equal(calls, 1);
	assert.equal(sync.alerts[0].message, "Synchronization queued.");
	assert.equal(sync.getRefreshes(), 1);
});

// @dokos
test("an enqueue lock is not reported as an already running synchronization", async () => {
	const sync = makeSync(async () => ({ queued: false, reason: "busy" }));
	await sync.run();
	assert.match(sync.alerts[0].message, /temporarily unavailable/);
	assert.equal(sync.getRefreshes(), 1);
});

// @dokos
test("an existing synchronization is reported without claiming a new task was queued", async () => {
	const sync = makeSync(async () => ({ queued: false, log_name: "existing-log" }));
	await sync.run();
	assert.match(sync.alerts[0].message, /already queued or running/);
	assert.equal(sync.getRefreshes(), 1);
});

// @dokos
test("start failures are visible and allow another attempt", async () => {
	const sync = makeSync(async () => {
		throw new Error("<queue unavailable>");
	});
	await sync.run();
	assert.equal(sync.state.active, false);
	assert.equal(sync.state.starting, false);
	assert.equal(sync.state.activity, "");
	assert.match(sync.alerts[0].message, /&lt;queue unavailable>/);
	assert.equal(sync.getRefreshes(), 0);
});

// @dokos
test("read-only users and duplicate clicks do not start a synchronization", async () => {
	let calls = 0;
	let finish;
	const sync = makeSync(() => {
		calls++;
		return new Promise((resolve) => {
			finish = resolve;
		});
	});
	sync.state.canWrite = false;
	await sync.run();
	sync.state.canWrite = true;
	const pending = sync.run();
	sync.state.active = false;
	await sync.run();
	assert.equal(calls, 1);
	finish({ queued: true });
	await pending;
});
