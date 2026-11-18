import { test, expect } from "../support";

test.describe("Control Color", () => {
	test("Verifying if the color control is selecting correct", async ({ page, desk }) => {
		await page.goto("/desk/website");
		await desk.ready();

		const dialog = await desk.dialog({
			title: "Color",
			fields: [
				{
					label: "Color",
					fieldname: "color",
					fieldtype: "Color",
				},
			],
		});
		const get_color = () => dialog.evaluate((d) => d.get_value("color"));

		// @dokos: Dodock's picker has its own swatches (DEFAULT_SWATCHES in
		// frappe/public/js/frappe/form/controls/color.js), addressed by `data-color` (make_swatch
		// in frappe/public/js/frappe/color_picker/color_picker.js) rather than by their rendered
		// rgb(). The colour-map and hue-map positions the picker derives from a swatch are
		// implementation detail; what matters is the value the control ends up holding. Polled,
		// because the picker commits through the control's async set_value(); the stored value
		// is lower-cased, hence the toUpperCase(). The active ring follows the selected swatch.
		await page.getByPlaceholder("Choose a color").click();

		await page.locator('.swatch[data-color="#0E6DFE"]').click();
		await expect.poll(async () => (await get_color())?.toUpperCase()).toBe("#0E6DFE");
		await expect(page.locator('.swatch[data-color="#0E6DFE"]')).toHaveClass(/active/);

		await page.locator('.swatch[data-color="#E13321"]').click();
		await expect.poll(async () => (await get_color())?.toUpperCase()).toBe("#E13321");
		await expect(page.locator('.swatch[data-color="#E13321"]')).toHaveClass(/active/);
		await expect(page.locator('.swatch[data-color="#0E6DFE"]')).not.toHaveClass(/active/);

		const input = desk.get_field("color", "Color");
		await input.click();
		await input.press("ControlOrMeta+a");
		await input.clear();
		await expect(input).toHaveAttribute("placeholder", /Choose a color/);
	});

	test("closes the picker when tabbing to the next field", async ({ page, desk }) => {
		await page.goto("/desk/website");
		await desk.ready();

		await desk.dialog({
			title: "Color",
			fields: [
				{
					label: "Color",
					fieldname: "color",
					fieldtype: "Color",
				},
				{
					label: "Title",
					fieldname: "title",
					fieldtype: "Data",
				},
			],
		});
		const popover = page.locator(".color-picker-popover");

		await page.getByPlaceholder("Choose a color").click();
		await expect(popover).toBeVisible();
		await page.keyboard.press("Tab");
		await expect(popover).toBeHidden();
	});
});
