import { test, expect } from "../support";
// @dokos: the normal Contact email grid is hidden on Dodock.
import doctype_with_child_table from "../fixtures/doctype_with_child_table";
import child_table_doctype from "../fixtures/child_table_doctype";
import child_table_doctype_1 from "../fixtures/child_table_doctype_1";

test.describe("Grid paste", () => {
	// @dokos: exercise native paste in an editable Data column of a visible grid.
	test.beforeAll(async ({ admin }) => {
		await admin.insert_doc("DocType", child_table_doctype, true);
		await admin.insert_doc("DocType", child_table_doctype_1, true);
		await admin.insert_doc("DocType", doctype_with_child_table, true);
	});

	test("pasting several rows fills them and cancels the native paste", async ({
		page,
		desk,
	}) => {
		// @dokos: use the same standard grid fixture as the other grid specs.
		await desk.new_form(doctype_with_child_table.name);
		const table = page.locator('.frappe-control[data-fieldname="child_table_1"]');
		await table.locator(".grid-add-row").click();
		const cell = table.locator('.grid-body [data-fieldname="data"]').first(); // @dokos
		await cell.click();
		const input = cell.locator("input");
		await expect(input).toBeFocused();

		const prevented = await input.evaluate((el) => {
			const clipboardData = new DataTransfer();
			clipboardData.setData("text/plain", "a@example.com\n\nc@example.com\n");
			const event = new ClipboardEvent("paste", {
				clipboardData,
				bubbles: true,
				cancelable: true,
			});
			el.dispatchEvent(event);
			return event.defaultPrevented;
		});

		expect(prevented).toBe(true);
		await expect
			.poll(
				() => page.evaluate(() => cur_frm.doc.child_table_1.map((row) => row.data || "")) // @dokos
			)
			.toEqual(["a@example.com", "", "c@example.com"]);
	});
});
