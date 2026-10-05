// @dokos
const assert = require("node:assert/strict");
const test = require("node:test");
const translate = (message, values = []) =>
	message.replace(/\{(\d+)\}/g, (_, index) => values[index] ?? "");

// @dokos
test("copy-address preview uses the selected separator and reports hidden addresses", async () => {
	const { build_copy_address_preview } = await import(
		new URL("../../email_group_copy_addresses/utils.mjs", `file://${__filename}`)
	);
	const emails = Array.from({ length: 10 }, (_, index) => `person${index}@example.com`);

	assert.equal(
		build_copy_address_preview(emails, ";", translate),
		"person0@example.com; person1@example.com; person2@example.com; person3@example.com; person4@example.com; person5@example.com; person6@example.com; person7@example.com; … and 2 others",
	);
});

// @dokos
test("copy-address CSV has one Email column and one address per row", async () => {
	const { build_copy_address_csv } = await import(
		new URL("../../email_group_copy_addresses/utils.mjs", `file://${__filename}`)
	);
	assert.deepEqual(
		JSON.parse(
			JSON.stringify(build_copy_address_csv(["one@example.com", "two@example.com"], translate)),
		),
		[["Email"], ["one@example.com"], ["two@example.com"]],
	);
});
