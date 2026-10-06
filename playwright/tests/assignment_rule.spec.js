import { test, expect } from "../support";

test.describe("Assignment Rule", () => {
	test("Custom grid buttons work", async ({ page, desk }) => {
		await desk.new_form("Assignment Rule");
		const all_days = page.getByRole("button", { name: "All Days", exact: true });
		// The custom grid button sits below the fold in a clipping container, so it
		// only counts as visible once scrolled into view.
		await all_days.scrollIntoViewIfNeeded();
		await expect(all_days).toBeVisible();
		await all_days.click();
		await expect.poll(() => page.evaluate(() => cur_frm.doc.assignment_days.length)).toBe(7);
	});
});
