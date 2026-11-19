// Copyright (c) 2026, Dokos SAS and contributors
// License: MIT. See LICENSE

import assert from "node:assert/strict";
import test from "node:test";
import { pageBounds } from "../pagination.mjs";

// @dokos
test("reports empty, first, middle and last pages", () => {
	assert.deepEqual(pageBounds(0, 20, 0), { start: 0, first: 0, last: 0, hasPrevious: false, hasNext: false });
	assert.deepEqual(pageBounds(0, 20, 45), { start: 0, first: 1, last: 20, hasPrevious: false, hasNext: true });
	assert.deepEqual(pageBounds(20, 20, 45), { start: 20, first: 21, last: 40, hasPrevious: true, hasNext: true });
	assert.deepEqual(pageBounds(40, 20, 45), { start: 40, first: 41, last: 45, hasPrevious: true, hasNext: false });
});

// @dokos
test("returns to the final page when results shrink", () => {
	assert.equal(pageBounds(40, 20, 25).start, 20);
	assert.equal(pageBounds(40, 20, 0).start, 0);
	assert.equal(pageBounds(-20, 20, 25).start, 0);
});
