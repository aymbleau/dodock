import { test, expect } from "../support";
import doctype_with_child_table from "../fixtures/doctype_with_child_table";
import doctype_with_link_and_child_table from "../fixtures/doctype_with_link_and_child_table";
import child_table_doctype from "../fixtures/child_table_doctype";
import child_table_doctype_1 from "../fixtures/child_table_doctype_1";
import doctype_to_link from "../fixtures/doctype_to_link";

const doctype_to_link_name = doctype_to_link.name;
const child_table_doctype_name = child_table_doctype.name;
const doctype_with_link_name = doctype_with_link_and_child_table.name;

test.describe("Dashboard links", () => {
	test.beforeAll(async ({ admin, test_user_id }) => {
		await admin.insert_doc("DocType", child_table_doctype, true);
		await admin.insert_doc("DocType", child_table_doctype_1, true);
		await admin.insert_doc("DocType", doctype_with_child_table, true);
		await admin.insert_doc("DocType", doctype_with_link_and_child_table, true);
		await admin.insert_doc("DocType", doctype_to_link, true);
		await admin.call("frappe.tests.ui_test_helpers.update_child_table", {
			name: child_table_doctype_name,
		});
		await admin.call("frappe.tests.ui_test_helpers.add_link_field_and_dashboard_link", {
			name: doctype_with_link_name,
		});

		const stale_contacts = await admin.get_list(
			"Contact",
			["name"],
			[
				["first_name", "=", "Dashboard Contact"], // @dokos
				["user", "=", test_user_id],
			]
		);
		for (const contact of stale_contacts.data) {
			await admin.remove_doc("Contact", contact.name, true);
		}
		await admin.remove_doc(doctype_to_link_name, "Test Linking", true);
		await admin.remove_doc(doctype_to_link_name, "Test Parent Linking", true);
	});

	test.beforeEach(async ({ desk }) => {
		await desk.login("Administrator");
	});

	test("Adding a new contact, checking for the counter on the dashboard and deleting the created contact", async ({
		api,
		page,
		desk,
		test_user_id,
	}) => {
		const contact_link = page.locator('.page-container:visible [data-doctype="Contact"]');

		await page.goto("/desk/contact");
		await desk.clear_filters();

		await page.goto(`/desk/user/${test_user_id}`);

		await desk.select_form_tab("Connections");
		await expect(contact_link.filter({ hasText: "Contact" }).first()).toBeVisible();

		// @dokos: the card's label opens existing contacts; its Add button creates one.
		const add_contact = page.getByRole("button", { name: "Add Contact", exact: true });
		await expect(add_contact).toBeVisible();
		await add_contact.click();
		// @dokos: the background User form also has a Save button.
		const quick_entry = page.getByRole("dialog");
		await quick_entry
			.locator('[data-doctype="Contact"][data-fieldname="first_name"]')
			.fill("Dashboard Contact"); // @dokos
		const saved = page.waitForResponse(
			(res) =>
				res.request().method() === "POST" && res.url().includes("/api/v2/document/Contact")
		);
		await quick_entry.getByRole("button", { name: "Save", exact: true }).click(); // @dokos
		const response = await saved; // @dokos
		expect(response.status()).toBe(200);
		const { data: contact } = await response.json(); // @dokos
		await page.goto(`/desk/user/${test_user_id}`);

		await desk.select_form_tab("Connections");
		await expect(
			page.locator('.connection-card[data-doctype="Contact"] .count:visible')
		).toContainText("2");
		// @dokos: the card's badge opens the contacts linked to this user.
		await page.locator('.document-link-badge[data-doctype="Contact"] .badge-link').click();
		const row = page.locator(".list-row-container:visible").filter({
			has: page.locator(`.list-row-checkbox[data-name="${contact.name}"]`),
		});
		await expect(row).toContainText("Dashboard Contact");
		await row.locator(".list-row-checkbox").click();
		await desk.click_action_button("Delete");
		// @dokos: the list also contains a Delete button behind the confirmation.
		const confirm = page.getByRole("dialog").filter({
			hasText: "Delete 1 item permanently?",
		});
		const [deleted] = await Promise.all([
			page.waitForResponse((res) =>
				res.url().includes("/api/method/frappe.desk.reportview.delete_items")
			),
			confirm.getByRole("button", { name: "Delete", exact: true }).click(),
		]);
		expect(deleted.status()).toBe(200);
		expect((await deleted.json()).message).toEqual([]);
		// @dokos: verify deletion without relying on the filtered list re-rendering.
		const remaining = await api.get_list("Contact", ["name"], [["name", "=", contact.name]]);
		expect(remaining.data).toEqual([]);

		await page.goto(`/desk/user/${test_user_id}`); // @dokos
		await desk.select_form_tab("Connections");
		await expect(
			page.locator('.connection-card[data-doctype="Contact"] .count:visible')
		).toHaveText("1");
	});

	test("Report link in dashboard", async ({ page, desk, test_user_id }) => {
		await page.goto(`/desk/user/${test_user_id}`);
		await desk.select_form_tab("Connections");
		// Dodock renders connections as cards (form_links.html); `.document-link`
		// survives only for report links, see report_links.html.
		await expect(
			page.locator('.connection-card[data-doctype="Contact"]').getByText("Contact").first()
		).toBeVisible();
		await page.evaluate(() => {
			cur_frm.dashboard.data.reports = [
				{
					label: "Reports",
					items: ["Website Analytics"],
				},
			];
			cur_frm.dashboard.render_report_links();
		});
		await page
			.locator('.document-link[data-report="Website Analytics"]')
			.getByText("Website Analytics")
			.first()
			.click();
	});

	test("check if child table is populated with linked field on creation from dashboard link", async ({
		page,
		desk,
	}) => {
		await desk.new_form(doctype_to_link_name);
		await desk.fill_field("title", "Test Linking");
		await expect.poll(() => page.evaluate(() => cur_frm.doc.title)).toBe("Test Linking");
		await page.getByRole("button", { name: "Save", exact: true }).click();

		await page.locator('.btn-new[data-doctype="Doctype With Child Table"]').click();
		await expect(
			page.locator(
				'.frappe-control[data-fieldname="child_table"] .rows .data-row .col[data-fieldname="doctype_to_link"]'
			)
		).toContainText("Test Linking");
	});

	test("check if child table is left empty when the link field is on the parent", async ({
		page,
		desk,
	}) => {
		await desk.new_form(doctype_to_link_name);
		await desk.fill_field("title", "Test Parent Linking");
		await expect
			.poll(() => page.evaluate(() => cur_frm.doc.title))
			.toBe("Test Parent Linking");
		await page.getByRole("button", { name: "Save", exact: true }).click();

		await page.locator(`.btn-new[data-doctype="${doctype_with_link_name}"]`).click();

		await expect
			.poll(() =>
				page.evaluate(() => {
					const doc = cur_frm.doc;
					const child_row = doc.child_table?.[0];
					return {
						doctype: doc.doctype,
						doctype_to_link: doc.doctype_to_link,
						has_child_row: Boolean(child_row),
						child_row_is_linked: child_row?.doctype_to_link === "Test Parent Linking",
					};
				})
			)
			.toEqual({
				doctype: doctype_with_link_name,
				doctype_to_link: "Test Parent Linking",
				has_child_row: true,
				child_row_is_linked: false,
			});
	});
});
