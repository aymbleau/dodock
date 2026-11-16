// @dokos
import { test } from "node:test";
import assert from "node:assert/strict";
import { sourceSyncMessage, syncLogMessage } from "../sync_messages.mjs";

// @dokos
const translate = (text, values = []) => text.replace(/\{(\d+)\}/g, (_, index) => values[index]);

// @dokos
test("describes disabled sources, including older log entries", () => {
	assert.equal(sourceSyncMessage({ status: "Succeeded", origins_removed: 1 }, translate), "Disabled source: 1 origin removed.");
	assert.equal(sourceSyncMessage({ status: "Succeeded", origins_removed: 0 }, translate), "Disabled source: 0 origins removed.");
});

// @dokos
test("shows the source error or summary without mistaking success for failure", () => {
	assert.equal(sourceSyncMessage({ status: "Failed", error: "No permission" }, translate), "No permission");
	assert.equal(sourceSyncMessage({ status: "Succeeded", summary: "2 added" }, translate), "2 added");
	assert.equal(sourceSyncMessage({ status: "Succeeded" }, translate), "Synchronization completed.");
	assert.equal(sourceSyncMessage({ status: "Failed" }, translate), "Synchronization failed. See the error log for technical details.");
});

// @dokos
test("distinguishes configuration and interruption from unexpected failures", () => {
	assert.equal(syncLogMessage({ status: "Failed", error_details: "trace" }, { configuration_error: "Configure a source" }, translate), "Configure a source");
	assert.equal(syncLogMessage({ status: "Interrupted", error_details: "Another synchronization is already running." }, {}, translate), "Another synchronization is already running.");
	assert.equal(syncLogMessage({ status: "Failed", error_details: "Traceback (most recent call last)" }, {}, translate), "Synchronization failed. See the error log for technical details.");
	assert.equal(syncLogMessage({ status: "Cancelled" }, {}, translate), "Synchronization was cancelled.");
});
