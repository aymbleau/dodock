import { test, expect } from "../support";
import doctype_with_child_table from "../fixtures/doctype_with_child_table";
import child_table_doctype from "../fixtures/child_table_doctype";
import child_table_doctype_1 from "../fixtures/child_table_doctype_1";

const get_table = (page, fieldname = "child_table_1") =>
	page.locator(`.frappe-control[data-fieldname="${fieldname}"]`);

// @dokos: hosted on the "Doctype With Child Table" fixture rather than Contact: Dodock's
// Contact form replaces the standard email_ids/phone_nos grids with custom widgets
// and hides the originals (hideStandardTable() in contacts/doctype/contact/contact.js),
// so a grid there is display:none and nothing in it is clickable. These tests are
// about the generic grid control, so they need a doctype that still renders one —
// the same fixture grid_search.spec.js uses.
test.describe("Grid", () => {
	test.beforeAll(async ({ admin }) => {
		await admin.insert_doc("DocType", child_table_doctype, true);
		await admin.insert_doc("DocType", child_table_doctype_1, true);
		await admin.insert_doc("DocType", doctype_with_child_table, true);
		await admin.call("frappe.tests.ui_test_helpers.insert_doctype_with_child_table_record", {
			name: doctype_with_child_table.name,
		});
	});

	test.beforeEach(async ({ page }) => {
		await page.goto("/desk/doctype-with-child-table/Test Grid Search");
		await page.waitForFunction(
			() =>
				window.cur_frm &&
				cur_frm.doc.name === "Test Grid Search" &&
				cur_frm.get_field("child_table_1")
		);
	});

	const enable_bulk_edit = (page, enabled = true) =>
		page.evaluate((enabled) => {
			const grid = cur_frm.get_field("child_table_1").grid;
			grid.meta.allow_bulk_edit = enabled;
			grid.refresh_edit_rows_button();
		}, enabled);

	test("update docfield property using update_docfield_property", async ({ page }) => {
		const table = get_table(page);
		const table_form = page.locator(".grid-row-open");
		await page.evaluate(() =>
			cur_frm
				.get_field("child_table_1")
				.grid.update_docfield_property("check", "hidden", true)
		);

		for (const idx of [1, 2]) {
			await table.locator(`[data-idx="${idx}"] .btn-open-row`).click();
			await expect(
				table_form.locator('.frappe-control[data-fieldname="check"]')
			).toBeHidden();
			await table_form.locator(".grid-footer-toolbar").click();
		}
	});

	test("update docfield property using toggle_display", async ({ page }) => {
		const table = get_table(page);
		const table_form = page.locator(".grid-row-open");
		await page.evaluate(() =>
			cur_frm.get_field("child_table_1").grid.toggle_display("check", false)
		);

		for (const idx of [1, 2]) {
			await table.locator(`[data-idx="${idx}"] .btn-open-row`).click();
			await expect(
				table_form.locator('.frappe-control[data-fieldname="check"]')
			).toBeHidden();
			await table_form.locator(".grid-footer-toolbar").click();
		}
	});

	test("update docfield property using toggle_enable", async ({ page }) => {
		const table = get_table(page);
		const table_form = page.locator(".grid-row-open");
		await page.evaluate(() =>
			cur_frm.get_field("child_table_1").grid.toggle_enable("data", false)
		);

		for (const idx of [1, 2]) {
			await table.locator(`[data-idx="${idx}"] .btn-open-row`).click();
			await expect(
				table_form.locator('.frappe-control[data-fieldname="data"] .control-value')
			).toHaveClass(/(^|\s)like-disabled-input(\s|$)/);
			await table_form.locator(".grid-footer-toolbar").click();
		}
	});

	test("update docfield property using toggle_reqd", async ({ page, desk }) => {
		const table = get_table(page);
		const table_form = page.locator(".grid-row-open");
		// @dokos: `data` is not mandatory on this fixture (Contact Phone's `phone` was), so
		// make it mandatory first — otherwise "no error after clearing" would hold
		// trivially and prove nothing.
		await page.evaluate(() => {
			const grid = cur_frm.get_field("child_table_1").grid;
			grid.toggle_reqd("data", true);
			grid.toggle_reqd("data", false);
		});

		for (const idx of [1, 2]) {
			await table.locator(`[data-idx="${idx}"] .btn-open-row`).click();
			await expect(table_form).toBeVisible();
			const data_field = desk.get_field("data");
			await data_field.focus();
			await data_field.clear();
			await data_field.blur();
			await expect
				.poll(() =>
					page.evaluate((idx) => cur_frm.doc.child_table_1[idx - 1].data || "", idx)
				)
				.toBe("");
			await expect(data_field).not.toHaveClass(/(^|\s)has-error(\s|$)/);
			await table_form.locator(".grid-footer-toolbar").click();
		}
	});

	test("shows edit button only when child table allow_bulk_edit is enabled", async ({
		page,
	}) => {
		const table = get_table(page);

		await enable_bulk_edit(page, false);

		await table.locator('.grid-row[data-idx="1"] .grid-row-check').click();
		await expect(table.locator(".grid-edit-rows")).toHaveClass(/(^|\s)hidden(\s|$)/);

		await enable_bulk_edit(page, true);

		await expect(table.locator(".grid-edit-rows")).not.toHaveClass(/(^|\s)hidden(\s|$)/);
	});

	test("bulk edit updates only selected child rows", async ({ page }) => {
		const updated_data = `bulk-${Date.now().toString().slice(-6)}`;
		const table = get_table(page);

		await enable_bulk_edit(page);
		const { row_count, data_field_label, second_row_data_before } = await page.evaluate(() => {
			const grid = cur_frm.get_field("child_table_1").grid;
			const data_df = grid.docfields.find((df) => df.fieldname === "data");
			return {
				row_count: cur_frm.doc.child_table_1.length,
				data_field_label: data_df && data_df.label,
				second_row_data_before: cur_frm.doc.child_table_1[1].data || "",
			};
		});
		expect(row_count).toBeGreaterThan(1);
		expect(data_field_label).toBeTruthy();

		await table.locator('.grid-row[data-idx="1"] .grid-row-check').click();
		await table.locator(".grid-edit-rows").click();
		await page.waitForFunction(() => window.cur_dialog);

		await page.evaluate(
			async ([data_field_label, updated_data]) => {
				await cur_dialog.set_value("field", data_field_label);
				await cur_dialog.set_value("value", updated_data);
				cur_dialog.get_primary_btn().click();
			},
			[data_field_label, updated_data]
		);

		await expect
			.poll(() => page.evaluate(() => cur_frm.doc.child_table_1[0].data))
			.toBe(updated_data);
		expect(await page.evaluate(() => cur_frm.doc.child_table_1[1].data || "")).toBe(
			second_row_data_before
		);
	});

	test("shows bulk edit fields on submitted documents for allow-on-submit columns", async ({
		page,
	}) => {
		const table = get_table(page);

		await page.evaluate(() => {
			const grid = cur_frm.get_field("child_table_1").grid;
			grid.meta.allow_bulk_edit = true;
			grid.refresh_edit_rows_button();

			const data_df = grid.docfields.find((df) => df.fieldname === "data");
			data_df.allow_on_submit = 1;
			cur_frm.doc.docstatus = 1;
		});

		await table.locator('.grid-row[data-idx="1"] .grid-row-check').click();
		await table.locator(".grid-edit-rows").click();

		const dialog = page.locator(".modal-dialog:visible");
		await expect(dialog.locator('.frappe-control[data-fieldname="field"]')).toBeVisible();
		await expect(dialog.locator('.frappe-control[data-fieldname="value"]')).toBeVisible();
	});

	test("hides add-row and add-multiple-rows buttons when rows are selected", async ({
		page,
	}) => {
		const table = get_table(page);
		const row_check = table.locator('.grid-row[data-idx="1"] .grid-row-check');

		await row_check.click();

		await expect(table.locator(".grid-add-row")).toHaveClass(/(^|\s)hidden(\s|$)/);
		await expect(table.locator(".grid-add-multiple-rows")).toHaveClass(/(^|\s)hidden(\s|$)/);

		await row_check.click();

		await expect(table.locator(".grid-add-row")).not.toHaveClass(/(^|\s)hidden(\s|$)/);
	});
});

// The Contact `links` grid is not one Dodock hides, so this one stays on Contact.
test.describe("Grid on Contact", () => {
	test.beforeAll(async ({ admin }) => {
		await admin.call("frappe.tests.ui_test_helpers.create_contact_phone_nos_records");
	});

	test.beforeEach(async ({ page }) => {
		await page.goto("/desk/contact/Test Contact");
		await page.waitForFunction(
			() =>
				window.cur_frm && cur_frm.doc.name === "Test Contact" && cur_frm.get_field("links")
		);
	});

	test("parks the Link dropdown on the grid and puts it back when it closes", async ({
		page,
	}) => {
		const table = get_table(page, "links");
		await table.scrollIntoViewIfNeeded();
		// the drift comes from page scroll, so scroll .main-section: Desk never scrolls the window
		await expect
			.poll(() => table.evaluate((el) => el.closest(".main-section").scrollTop))
			.toBeGreaterThan(100);

		await table.locator(".grid-add-row").click();
		// the cell renders its control only once the row turns editable
		await table.locator('.grid-row[data-idx="1"] [data-fieldname="link_doctype"]').click();
		const cell = table.locator(
			'.grid-row[data-idx="1"] [data-fieldname="link_doctype"] input'
		);
		await cell.pressSequentially("User");

		// the cell clips the dropdown, so it opens parked on the grid instead
		const parked = table.locator(".grid-field > .awesomplete");
		await expect(parked.locator("ul")).toBeVisible();

		const parked_box = await parked.evaluate((el) => el.getBoundingClientRect().toJSON());
		const cell_box = await cell.evaluate((el) => el.getBoundingClientRect().toJSON());
		expect(parked_box.top - cell_box.top).toBeGreaterThanOrEqual(0);
		expect(parked_box.top - cell_box.top).toBeLessThanOrEqual(100);
		expect(Math.abs(parked_box.left - cell_box.left)).toBeLessThanOrEqual(5);

		await cell.press("Escape");

		await expect(table.locator(".grid-field > .awesomplete")).toHaveCount(0);
	});
});
