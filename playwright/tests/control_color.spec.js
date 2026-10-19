import { test, expect } from "../support";

async function click_at_offset(locator, x, y) {
	const box = await locator.boundingBox();
	await locator.dispatchEvent("click", { clientX: box.x + x, clientY: box.y + y });
}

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
		const color_map = page.locator(".color-map");
		const hue_map = page.locator(".hue-map");

		await page.getByPlaceholder("Choose a color").click();

		// @dokos: the swatches come from the Dodock palette, under a titled collection
		const swatch_section = page.locator(".color-picker .swatch-section");
		await expect(swatch_section.locator(".section-title").first()).toHaveText("SWATCHES");
		await expect(swatch_section.locator(".swatches").first().locator(".swatch")).toHaveCount(
			28
		);

		const blue = page.locator('.swatch[data-color="#0e6dfe"]');
		await blue.click();
		await expect(blue).toHaveCSS("background-color", "rgb(14, 109, 254)");
		await expect(blue).toHaveClass(/\bactive\b/);
		await expect(color_map).toHaveCSS("color", "rgb(14, 109, 254)");
		await expect(hue_map).toHaveCSS("color", "rgb(0, 102, 255)");
		expect(await get_color()).toBe("#0E6DFE");

		await page.locator('.swatch[data-color="#940015"]').click();
		await expect(blue).not.toHaveClass(/\bactive\b/);
		await expect(color_map).toHaveCSS("color", "rgb(148, 0, 21)");
		await expect(hue_map).toHaveCSS("color", "rgb(255, 0, 38)");
		expect(await get_color()).toBe("#940015");

		// start the map / hue drags from a known colour
		await dialog.evaluate((d) => d.set_value("color", "#ce2c2c"));
		await expect(color_map).toHaveCSS("color", "rgb(206, 44, 44)");
		await expect(hue_map).toHaveCSS("color", "rgb(255, 0, 0)");

		await click_at_offset(color_map.locator("> .color-selector"), 65, 87);
		await expect(color_map).toHaveCSS("color", "rgb(61, 0, 0)");
		expect(await get_color()).toBe("#3d0000");

		await click_at_offset(hue_map.locator("> .hue-selector"), 35, -1);
		await expect(color_map).toHaveCSS("color", "rgb(61, 46, 0)");
		await expect(hue_map).toHaveCSS("color", "rgb(255, 191, 0)");
		await click_at_offset(color_map.locator("> .color-selector"), 55, 12);
		await expect(color_map).toHaveCSS("color", "rgb(54, 40, 0)");
		expect(await get_color()).toBe("#362800");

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
