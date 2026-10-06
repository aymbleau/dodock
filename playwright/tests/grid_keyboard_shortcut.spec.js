import { test, expect } from "../support";
import doctype_with_child_table from "../fixtures/doctype_with_child_table";
import child_table_doctype from "../fixtures/child_table_doctype";
import child_table_doctype_1 from "../fixtures/child_table_doctype_1";

// @dokos: not Contact — Dodock hides the standard email_ids/phone_nos grids on that form
// (hideStandardTable() in contacts/doctype/contact/contact.js), so the grid is
// display:none and its cells cannot be focused or typed into.

async function add_new_row_in_grid(page, shortcut_keys) {
	const table = page.locator('.frappe-control[data-fieldname="child_table_1"]');
	const cell = table.locator('.grid-body [data-fieldname="data"]').first();
	await cell.click();
	await expect(cell.locator("input")).toBeFocused();
	await page.keyboard.press(shortcut_keys);
}

test.describe("Grid Keyboard Shortcut", () => {
	const total_count = 0;
	let child_row_name = null;

	test.beforeAll(async ({ admin }) => {
		await admin.insert_doc("DocType", child_table_doctype, true);
		await admin.insert_doc("DocType", child_table_doctype_1, true);
		await admin.insert_doc("DocType", doctype_with_child_table, true);
	});

	test.beforeEach(async ({ page, desk }) => {
		await desk.new_form(doctype_with_child_table.name);
		const table = page.locator('.frappe-control[data-fieldname="child_table_1"]');
		await table.locator(".grid-add-row").click();
		// as new names uses hash instead of numbers get row's data-name dynamically.
		child_row_name = await table
			.locator(".grid-body .grid-row")
			.first()
			.getAttribute("data-name");
	});

	test("Insert new row at the end", async ({ page }) => {
		await add_new_row_in_grid(page, "Control+Shift+ArrowDown");
		await expect(page.locator(`[data-name="${child_row_name}"]`).first()).toHaveAttribute(
			"data-idx",
			`${total_count + 1}`
		);
	});

	test("Insert new row at the top", async ({ page }) => {
		await add_new_row_in_grid(page, "Control+Shift+ArrowUp");
		await expect(page.locator(`[data-name="${child_row_name}"]`).first()).toHaveAttribute(
			"data-idx",
			"2"
		);
	});

	test("Insert new row below", async ({ page }) => {
		await add_new_row_in_grid(page, "Control+ArrowDown");
		await expect(page.locator(`[data-name^="${child_row_name}"]`).first()).toHaveAttribute(
			"data-idx",
			"1"
		);
	});

	test("Insert new row above", async ({ page }) => {
		await add_new_row_in_grid(page, "Control+ArrowUp");
		await expect(page.locator(`[data-name^="${child_row_name}"]`).first()).toHaveAttribute(
			"data-idx",
			"2"
		);
	});
});
