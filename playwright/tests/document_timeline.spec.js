import { test, expect } from "../support";

test.describe("Linked transactions", () => {
	test.beforeEach(async ({ page, desk }) => {
		await page.goto("/desk");
		await desk.ready();
		await page.waitForFunction(() => frappe.ui.document_timeline);
	});

	test("renders an empty timeline without transaction cards", async ({ page }) => {
		const response = page.waitForResponse((response) =>
			response.url().includes("frappe.utils.document_timeline.get_document_timeline")
		);
		await page.evaluate(() => {
			const wrapper = document.createElement("div");
			wrapper.innerHTML = '<div class="dodock-document-timeline"></div>';
			document.body.append(wrapper);
			new frappe.ui.document_timeline({
				frm: {
					wrapper,
					sidebar: { sidebar: wrapper },
					doc: { doctype: "ToDo", name: "playwright-empty-timeline" },
				},
				config: [],
			});
		});
		expect((await response).ok()).toBe(true);
		const timeline = page.locator(".dodock-document-timeline").last();
		await expect(timeline.locator(".timeline-title")).toBeVisible();
		await expect(timeline.locator(".timeline-item")).toHaveCount(0);
	});

	test("shows amounts excluding and including tax on a linked transaction", async ({ page }) => {
		const expected = await page.evaluate(() => {
			const entry = {
				doctype: "ToDo",
				docname: "playwright-tax-example",
				amount: 100,
				amount_with_tax: 120,
				currency: "EUR",
			};
			const wrapper = document.createElement("div");
			wrapper.id = "linked-transaction-test";
			wrapper.innerHTML = frappe.ui.document_timeline.render_card(entry);
			document.body.append(wrapper);
			return {
				net: format_currency(entry.amount, entry.currency),
				gross: format_currency(entry.amount_with_tax, entry.currency),
				net_label: __("excl. tax"),
				gross_label: __("incl. tax"),
			};
		});
		const amounts = page.locator(
			"#linked-transaction-test .dodock-timeline-card__amount > span"
		);
		await expect(amounts).toHaveCount(2);
		await expect(amounts.nth(0)).toContainText(expected.net);
		await expect(amounts.nth(0)).toContainText(expected.net_label);
		await expect(amounts.nth(1)).toContainText(expected.gross);
		await expect(amounts.nth(1)).toContainText(expected.gross_label);
	});

	test("does not show tax labels when the amounts are absent", async ({ page }) => {
		await page.evaluate(() => {
			const wrapper = document.createElement("div");
			wrapper.id = "linked-transaction-test";
			wrapper.innerHTML = frappe.ui.document_timeline.render_card({
				doctype: "ToDo",
				docname: "playwright-empty-amount",
			});
			document.body.append(wrapper);
		});
		const card = page.locator("#linked-transaction-test .dodock-timeline-card");
		await expect(card.locator(".dodock-timeline-card__amount")).toBeEmpty();
		await expect(card.locator(".dodock-timeline-card__amount-label")).toHaveCount(0);
	});
});
