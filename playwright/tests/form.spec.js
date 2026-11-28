import { test, expect } from "../support";
import doctype_with_child_table from "../fixtures/doctype_with_child_table";
import child_table_doctype from "../fixtures/child_table_doctype";
import child_table_doctype_1 from "../fixtures/child_table_doctype_1";
import child_table_with_email from "../fixtures/child_table_with_email";
import doctype_with_email_child_table from "../fixtures/doctype_with_email_child_table";

async function jump_to_field(page, field_label) {
	await page.keyboard.press("Escape");
	await page.keyboard.press("Control+j");

	await page.locator(".modal input[type='text']").first().focus();
	await page.keyboard.type(field_label);
	await expect(
		page.locator(".modal:visible [role='listbox'] li", { hasText: field_label }).first()
	).toBeVisible();
	await page.keyboard.press("Enter");
	await page.getByRole("button", { name: "Go", exact: true }).click();
}

test.describe("Form", () => {
	test.beforeAll(async ({ admin }) => {
		await admin.call("frappe.tests.ui_test_helpers.create_contact_records");
		// @dokos: Dodock hides Contact's standard email_ids/phone_nos grids
		// (hideStandardTable() in contacts/doctype/contact/contact.js), so the
		// child-table tests below are hosted on fixture doctypes instead.
		await admin.insert_doc("DocType", child_table_doctype, true);
		await admin.insert_doc("DocType", child_table_doctype_1, true);
		await admin.insert_doc("DocType", doctype_with_child_table, true);
		await admin.insert_doc("DocType", child_table_with_email, true);
		await admin.insert_doc("DocType", doctype_with_email_child_table, true);
		await admin.call("frappe.tests.ui_test_helpers.insert_doctype_with_child_table_record", {
			name: doctype_with_child_table.name,
		});
	});

	test("create a new form", async ({ page, desk }) => {
		await desk.new_form("ToDo");
		const description = desk.get_field("description", "Text Editor");
		await description.pressSequentially("this is a test todo");
		await expect
			.poll(() => page.evaluate(() => cur_frm.doc.description))
			.toContain("this is a test todo");
		await expect(page.locator(".page-title:visible")).toContainText("Not Saved");

		const saved = page.waitForResponse(
			(res) =>
				res.request().method() === "POST" &&
				res.url().includes("api/method/frappe.desk.form.save.savedocs")
		);
		await page.locator(".primary-action:visible").click();
		expect((await saved).status()).toBe(200);

		await desk.go_to_list("ToDo");
		await desk.clear_filters();
		await expect(page.locator(".page-head:visible").getByTitle("To Do")).toBeAttached();
		await expect(
			page.locator(".list-row", { hasText: "this is a test todo" }).first()
		).toBeVisible();
	});

	test("navigates between documents with child table list filters applied", async ({
		page,
		desk,
	}) => {
		await page.goto("/desk/contact");

		await desk.clear_filters();
		const name_filter = page.locator('.standard-filter-section [data-fieldname="name"] input');
		await name_filter.pressSequentially("Test Form Contact 3");
		await name_filter.blur();
		await desk.click_listview_row_item_with_text("Test Form Contact 3");

		await page.goto("/desk/contact");
		await desk.clear_filters();
	});

	test("validates behaviour of Data options validations in child table", async ({
		page,
		desk,
	}) => {
		await desk.new_form(doctype_with_email_child_table.name);
		await desk.fill_field("title", `Email Validation ${Date.now()}`);

		const table = page.locator('.frappe-control[data-fieldname="email_rows"]');
		await table.locator("button.grid-add-row").click();
		const row1 = table.locator('[data-idx="1"]');
		await row1.click();
		const email_input1 = row1.locator('[data-fieldname="email"] input');
		await email_input1.pressSequentially("website.in");

		await table.locator("button.grid-add-row").click();
		const row2 = table.locator('[data-idx="2"]');
		await row2.click();
		const email_input2 = row2.locator('[data-fieldname="email"] input');
		await email_input2.pressSequentially("user@email.com");

		await row1.click();
		await expect(email_input1).toHaveClass(/invalid/);

		await row2.click();
		await expect(email_input2).not.toHaveClass(/invalid/);
	});

	test("Jump to field in collapsed section", async ({ page, desk }) => {
		await desk.new_form("User");

		await jump_to_field(page, "Location");
		await expect(desk.get_field("location")).toBeFocused();
		await page.keyboard.type("Bermuda");
		await page.keyboard.press("Escape");

		await expect(desk.get_field("location")).toHaveValue("Bermuda");
	});

	test("update docfield property using set_df_property in child table", async ({ page }) => {
		await page.goto("/desk/doctype-with-child-table/Test Grid Search");

		const table = page.locator('.frappe-control[data-fieldname="child_table_1"]');
		const table_form = page.locator(".grid-row-open");
		const check_field = table_form.locator('.frappe-control[data-fieldname="check"]');
		const set_hidden = async (hidden) => {
			const cdn = await table.locator('[data-idx="1"]').getAttribute("data-name");
			await page.evaluate(
				([hidden, cdn, child_doctype]) =>
					cur_frm.set_df_property(
						"child_table_1",
						"hidden",
						hidden,
						child_doctype,
						"check",
						cdn
					),
				[hidden, cdn, child_table_doctype_1.name]
			);
		};

		await set_hidden(1);
		await table.locator('[data-idx="1"] .btn-open-row').click();
		await expect(check_field).toBeHidden();
		await table_form.locator(".grid-footer-toolbar").click();

		await table.locator('[data-idx="1"] .btn-open-row').click();
		await set_hidden(0);
		await expect(check_field).toBeVisible();
		await table_form.locator(".grid-footer-toolbar").click();
	});

	test("downloads a file without the leave prompt and keeps the warning", async ({
		page,
		desk,
	}) => {
		const dialogs = [];
		page.on("dialog", (dialog) => {
			dialogs.push(dialog.type());
			dialog.dismiss();
		});

		await page.goto("/desk/data-export");
		await desk.ready();
		await page.evaluate(() => (frappe.boot.developer_mode = 0));
		await page.evaluate(() => cur_frm.set_value("reference_doctype", "Note"));
		await expect
			.poll(() => page.evaluate(() => Object.keys(cur_frm.fields_multicheck || {}).length))
			.toBeGreaterThan(0);
		await page
			.locator('.frappe-control[data-fieldname="file_type"] select')
			.selectOption("Excel");
		await expect.poll(() => page.evaluate(() => cur_frm.is_dirty())).toBe(true);

		const download = page.waitForEvent("download");
		await page.locator(".primary-action:visible", { hasText: "Export" }).click();
		expect((await download).suggestedFilename()).toBe("Note.xlsx");
		expect(dialogs).toEqual([]);

		// a dismissed prompt aborts the navigation
		await page.goto("/desk/user").catch(() => {});
		expect(dialogs).toEqual(["beforeunload"]);
		await expect(page).toHaveURL(/\/data-export/);
	});

	test("passes the previous value to field change handlers", async ({ page, desk }) => {
		await desk.new_form("ToDo");
		const old_value = await page.evaluate(async () => {
			let old_value;
			frappe.ui.form.on(
				"ToDo",
				"priority",
				(frm, cdt, cdn, previous) => (old_value = previous)
			);
			await frappe.container.page.frm.set_value("priority", "High");
			return old_value;
		});
		expect(old_value).toBe("Medium");
	});
});
