// @dokos
// Guards the read-only ("static") rendering of a Check field, which is produced by
// frappe.form.formatters.Check and shown in grid static columns, list-view columns,
// report cells and read-only form fields.
//
// Two regressions have blanked it out before:
//   1. dropping the `checked` attribute from the formatter, which removed the only
//      selector (`input[type=checkbox]:disabled:checked`) specific enough to beat
//      the theme-wide `.dodock input[type=checkbox]` background-color;
//   2. `.dodock input[type=checkbox]` overriding `background-color` for every state,
//      leaving a white check icon on a near-white plate with no border.
// Either one makes a ticked read-only checkbox render as nothing at all.
import { test, expect } from "../support";

test.describe("Control Check", () => {
	test.beforeEach(async ({ page, desk }) => {
		await page.goto("/desk/website");
		await desk.ready();
		await page.evaluate(() => {
			document.getElementById("check-probe")?.remove();
			const probe = document.createElement("div");
			probe.id = "check-probe";
			probe.innerHTML = `
				<input type="checkbox" class="resting">
				${frappe.format(1, { fieldtype: "Check" })}
				${frappe.format("0", { fieldtype: "Check" })}
			`;
			document.body.appendChild(probe);
		});
	});

	test("marks a static checked checkbox as checked", async ({ page }) => {
		const checked = page.locator("#check-probe input.disabled-selected");
		await expect(checked).toHaveCount(1);
		await expect(checked).toBeChecked();
		await expect(checked).toBeDisabled();
	});

	test("does not treat the string '0' as checked", async ({ page }) => {
		const unchecked = page.locator("#check-probe input.disabled-deselected");
		await expect(unchecked).toHaveCount(1);
		await expect(unchecked).not.toBeChecked();
	});

	test("paints a static checked checkbox visibly", async ({ page }) => {
		const background = (selector) =>
			page.locator(selector).evaluate((el) => {
				const style = getComputedStyle(el);
				return { color: style.backgroundColor, image: style.backgroundImage };
			});
		const resting = await background("#check-probe input.resting");
		const checked = await background("#check-probe input.disabled-selected");

		// the check icon must be painted…
		expect(checked.image).not.toBe("none");
		// …on a plate that contrasts with it, not on the resting fill —
		// a white check on the resting near-white background is invisible
		expect(checked.color).not.toBe(resting.color);
	});
});
