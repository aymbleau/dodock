import { test, expect } from "../support";

const list_view = "/desk/todo";

const test_queries = [
	"?status=Open",
	`?date=%5B"Between"%2C%5B"2022-06-01"%2C"2022-06-30"%5D%5D`,
	`?date=%5B">"%2C"2022-06-01"%5D`,
	`?name=%5B"like"%2C"%2542%25"%5D`,
	`?status=%5B"not%20in"%2C%5B"Open"%2C"Closed"%5D%5D`,
	`?status=%5B%22%21%3D%22%2C%22Closed%22%5D&status=%5B%22%21%3D%22%2C%22Cancelled%22%5D`,
];

test.describe("SPA Routing", () => {
	test.afterEach(async ({ desk }) => {
		await desk.clear_filters();
	});

	test("should apply filter on list view from route", async ({ page }) => {
		for (const query of test_queries) {
			await page.goto(`${list_view}${query}`);
			await expect(page.getByTitle("To Do", { exact: true }).first()).toBeAttached();

			// A round trip: URL with params -> parsed filters -> new URL.
			const expected = new URLSearchParams(query);
			await expect
				.poll(() => new URLSearchParams(new URL(page.url()).search).toString())
				.toBe(expected.toString());
		}
	});
});

// @dokos: the awesome bar can only rank the destinations Route History records
test.describe("Route history", () => {
	function queued_routes(page) {
		return page.evaluate(() => (frappe.route_history_queue || []).map((visit) => visit.route));
	}

	test("records a desk Page, which is a one-segment route", async ({ page }) => {
		await page.goto("/desk/backups");
		await expect.poll(() => queued_routes(page)).toContain("backups");
	});

	test("records a single, whose Form route repeats the doctype as the document name", async ({
		page,
	}) => {
		await page.goto("/desk/system-settings");
		await expect
			.poll(() => queued_routes(page))
			.toContain("Form/System Settings/System Settings");
	});

	test("records an unsaved draft", async ({ page }) => {
		await page.goto("/desk/todo/new");
		await expect
			.poll(
				async () =>
					(
						await queued_routes(page)
					).filter((route) => route.startsWith("Form/ToDo/new-todo-")).length
			)
			.toBeGreaterThanOrEqual(1);
	});

	test("leaves saved documents out, so they cannot bury the rest", async ({ page, api }) => {
		const { name: saved_todo } = await api.insert_doc(
			"ToDo",
			{ description: "route history" },
			true
		);
		await page.goto(`/desk/todo/${saved_todo}`);
		await expect.poll(() => page.evaluate(() => window.cur_frm?.doc?.name)).toBe(saved_todo);
		// Wait for a later recorded route first: a bare negative assertion passes too early.
		await page.evaluate(() => frappe.set_route("List", "ToDo"));
		await expect.poll(() => queued_routes(page)).toContain("List/ToDo/List");
		expect(await queued_routes(page)).not.toContain(`Form/ToDo/${saved_todo}`);
	});
});
