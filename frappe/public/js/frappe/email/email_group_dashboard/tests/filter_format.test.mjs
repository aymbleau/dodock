// @dokos
import { test } from "node:test";
import assert from "node:assert/strict";
import { formatFilterSnapshot } from "../filter_format.mjs";

// @dokos
const translations = {
	Contact: "Contact",
	Gender: "Genre",
	Male: "Homme",
	"is equal to": "est égal à",
	"is in": "est dans",
};

// @dokos
const translate = (value) => translations[value] || value;
const getField = (doctype, field) =>
	doctype === "Contact" && field === "gender" ? { label: "Gender", fieldtype: "Select" } : null;

// @dokos
test("formats a four-part filter with translated metadata", () => {
	assert.deepEqual(
		formatFilterSnapshot('[["Contact","gender","=","Male"]]', "Contact", translate, getField),
		["Contact · Genre · est égal à · Homme"],
	);
});

// @dokos
test("formats three-part and object filters without translating free text", () => {
	assert.deepEqual(formatFilterSnapshot('[["name","in",["A","B"]]]', "Contact", translate, getField), [
		"Contact · name · est dans · A, B",
	]);
	assert.deepEqual(formatFilterSnapshot('{"gender":["=","Male"],"name":"Male"}', "Contact", translate, getField), [
		"Contact · Genre · est égal à · Homme",
		"Contact · name · est égal à · Male",
	]);
});

// @dokos
test("handles empty and unsupported filters without discarding their raw contents", () => {
	assert.deepEqual(formatFilterSnapshot("[]", "Contact", translate, getField), []);
	assert.equal(formatFilterSnapshot("not json", "Contact", translate, getField), null);
	assert.equal(formatFilterSnapshot('[["unknown"]]', "Contact", translate, getField), null);
});

// @dokos
test("formats contains patterns for a source without changing other wildcard patterns", () => {
	const options = { omitDoctype: true, humanizeLike: true, separator: " " };
	assert.deepEqual(formatFilterSnapshot('[ ["Contact", "name", "like", "%mary%"] ]', "Contact", translate, getField, options), [
		"name contains mary",
	]);
	assert.deepEqual(formatFilterSnapshot('[["name", "like", "%ma_ry%"]]', "Contact", translate, getField, options), [
		"name matches %ma_ry%",
	]);
	assert.deepEqual(formatFilterSnapshot('[["name", "not like", "%mary%"]]', "Contact", translate, getField, options), [
		"name does not contain mary",
	]);
	assert.deepEqual(formatFilterSnapshot("[]", "Contact", translate, getField, options), []);
});
