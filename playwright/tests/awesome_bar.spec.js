import { test, expect, use_shared_page } from "../support";

const TITLE = ".navbar-breadcrumbs:visible li:last-child";

async function search_awesomebar(page, text) {
	const search = page.locator("#navbar-search");
	await search.pressSequentially(text);
	await expect(
		page
			.locator(".awesomplete", { has: search })
			.getByRole("listbox")
			.locator("li", { hasText: `Search for ${text}` })
	).toBeVisible();
	return search;
}

async function awesomebar(page, text) {
	const search = await search_awesomebar(page, text);
	// @dokos: no ArrowDown, the calculator entry is the top result again, the
	// "Search for ..." entry having been pushed to the bottom of the dropdown.
	await search.press("Enter");
}

test.describe("Awesome Bar", () => {
	const shared = use_shared_page({
		teardown: async ({ page, desk }) => {
			await page.goto("/desk/todo");
			await desk.clear_filters();
		},
	});

	test.beforeAll(async () => {
		const { page, desk } = shared;
		await page.goto("/desk/todo");
		await desk.clear_filters();
		await page.goto("/desk/web-page");
		await desk.clear_filters();
		await page.goto("/desk/build");
		await desk.ready();
	});

	test.beforeEach(async () => {
		const { page } = shared;
		// @dokos: the store is cached in the page, so clearing storage alone would leak pins.
		await page.evaluate(() => {
			Object.keys(localStorage)
				.filter((key) => /awesomebar_selections/.test(key))
				.forEach((key) => localStorage.removeItem(key));
			frappe.search.memory.cache = null;
		});
		await page.keyboard.press("Escape");
		await expect(page.locator(".modal:visible")).toHaveCount(0);
		await shared.desk.open_search();
		await expect(page.locator("#navbar-search")).toBeFocused();
		await page.locator("#navbar-search").press("ControlOrMeta+a");
	});

	test.afterEach(async () => {
		const { page } = shared;
		// Escape only closes a dialog that has finished opening
		await page.waitForFunction(
			() => !frappe.msg_dialog?.is_visible || frappe.msg_dialog.display
		);
		await page.keyboard.press("Escape");
		await expect(page.locator(".modal:visible")).toHaveCount(0);
	});

	test("opens awesome bar on click", async () => {
		await expect(shared.page.locator("#navbar-search")).toBeVisible();
	});

	test("navigates to doctype list", async () => {
		const { page } = shared;
		const search = await search_awesomebar(page, "todo");
		await expect(
			page.locator(".awesomplete", { has: search }).getByRole("listbox")
		).toBeVisible();
		await search.press("Enter");
		await expect(page.locator(TITLE)).toContainText("To Do");
		await expect(page).toHaveURL((url) => /\/todo$/.test(url.pathname));
	});

	test("navigates to another doctype, filter not bleeding", async () => {
		const { page } = shared;
		const search = await search_awesomebar(page, "web page");
		await search.press("Enter");
		await expect(page.locator(TITLE)).toContainText("Web Page");
		await expect(page).toHaveURL((url) => url.search === "");
	});

	test("navigates to new form", async () => {
		const { page } = shared;
		const search = await search_awesomebar(page, "new web page");
		await search.press("Enter");
		await expect(page.locator(TITLE)).toHaveText("New Web Page");
	});

	// @dokos: frecency ranking of the awesome bar results
	test("lets frecency win a near-tie and marks the result it moved up", async () => {
		const result = await shared.page.evaluate(() => {
			const awesome_bar = frappe.app.awesome_bar;
			const options = awesome_bar.build_options("todo");
			// On a bare site, every result for a short query is a near-tie.
			const runner_up = options.find(
				(option) => option.route && option.value !== options[0].value
			);

			const original_scores = frappe.search.frecency.scores;
			frappe.search.frecency.scores = {
				[frappe.search.frecency.route_key(runner_up.route)]: 1000,
			};

			try {
				// Awesomplete sorts by `index`, not array order.
				const reranked = awesome_bar.build_options("todo");
				const boosted = reranked.find((option) => option.value === runner_up.value);
				return {
					index: boosted.index,
					max_index: Math.max(...reranked.map((o) => o.index)),
					boosted_by_history: boosted.boosted_by_history,
					pinned_for_query: boosted.pinned_for_query,
					label: boosted.label,
				};
			} finally {
				frappe.search.frecency.scores = original_scores;
			}
		});

		expect(result.index).toBe(result.max_index);
		expect(result.boosted_by_history).toBe(true);
		expect(result.pinned_for_query).toBeUndefined();
		expect(result.label).toContain("icon-history");
	});

	test("never pushes a better match below a worse one", async () => {
		const result = await shared.page.evaluate(() => {
			// Built by hand: on a bare site, every result for a short query is a near-tie.
			const best = { value: "ToDo List", index: 190, route: ["List", "ToDo"] };
			const weak = { value: "Note List", index: 60, route: ["List", "Note"] };

			const original_scores = frappe.search.frecency.scores;
			frappe.search.frecency.scores = {
				[frappe.search.frecency.route_key(weak.route)]: 1000,
			};

			try {
				frappe.search.frecency.rerank([best, weak]);
				return {
					best_index: best.index,
					weak_index: weak.index,
					weak_boosted: weak.boosted_by_history,
				};
			} finally {
				frappe.search.frecency.scores = original_scores;
			}
		});

		expect(result.weak_index).toBeLessThan(result.best_index);
		expect(result.weak_boosted).not.toBe(true);
	});

	// @dokos: accent-insensitive search ranks the exact spelling first
	test("ranks an exact match above an accented one, and counts length once", async () => {
		const scores = await shared.page.evaluate(() => {
			const score = (query, label) => frappe.search.utils.fuzzy_search(query, label);
			return {
				exact: score("eleve", "eleve"),
				accented: score("eleve", "élève"),
				short_label: score("ecriture de", "Écriture de stock"),
				long_label: score("ecriture de", "Écriture de journal"),
			};
		});

		expect(scores.exact).toBeGreaterThan(scores.accented);
		expect(scores.short_label - scores.long_label).toBe(2);
	});

	// @dokos: the awesome bar pins what you keep picking for a search
	test("pins the result picked for a query, and unlearns it when contradicted", async () => {
		const result = await shared.page.evaluate(() => {
			const awesome_bar = frappe.app.awesome_bar;
			const runner_up = awesome_bar.build_options("todo")[1].value;

			frappe.search.memory.record("todo", runner_up);
			const pinned = awesome_bar.build_options("todo")[0];
			const snapshot = {
				runner_up,
				pinned_value: pinned.value,
				pinned_for_query: pinned.pinned_for_query,
				pinned_label: pinned.label,
			};

			frappe.search.memory.record("todo", "something else");
			snapshot.top_after_contradiction = awesome_bar.build_options("todo")[0].value;
			return snapshot;
		});

		expect(result.pinned_value).toBe(result.runner_up);
		expect(result.pinned_for_query).toBe(true);
		expect(result.pinned_label).toContain("icon-pin");
		expect(result.top_after_contradiction).not.toBe(result.runner_up);
	});

	test("forgets a pin that has gone unused", async () => {
		const result = await shared.page.evaluate(() => {
			const awesome_bar = frappe.app.awesome_bar;
			const runner_up = awesome_bar.build_options("todo")[1].value;

			frappe.search.memory.record("todo", runner_up);

			const memory = frappe.search.memory.load();
			memory["q:todo"].last_used = Date.now() - 10 * 24 * 60 * 60 * 1000;
			localStorage.setItem(frappe.search.memory.storage_key(), JSON.stringify(memory));

			return {
				runner_up,
				recalled: frappe.search.memory.recall("todo"),
				top: awesome_bar.build_options("todo")[0].value,
			};
		});

		expect(result.recalled).toBeNull();
		expect(result.top).not.toBe(result.runner_up);
	});

	test("keeps a trusted shorter prefix when the longer one is still undecided", async () => {
		const result = await shared.page.evaluate(() => {
			const awesome_bar = frappe.app.awesome_bar;
			const remembered = awesome_bar.build_options("todo")[1].value;

			// "tod" becomes a settled habit
			frappe.search.memory.record("tod", remembered);
			frappe.search.memory.record("tod", remembered);
			frappe.search.memory.record("tod", remembered);
			// "todo" is stored but contested, so it has nothing to say yet
			frappe.search.memory.record("todo", remembered);
			frappe.search.memory.record("todo", remembered);
			frappe.search.memory.record("todo", "something else");

			return {
				remembered,
				recalled: frappe.search.memory.recall("todo"),
				top: awesome_bar.build_options("todo")[0].value,
			};
		});

		expect(result.recalled).toBe(result.remembered);
		expect(result.top).toBe(result.remembered);
	});

	// @dokos: singles are now recorded, so they reach the frequent list
	test("labels a single by its doctype rather than as a Form", async () => {
		const label = await shared.page.evaluate(() =>
			frappe.utils.get_route_label("Form/System Settings/System Settings")
		);
		expect(label).toContain("System Settings");
		expect(label).not.toBe("Form");
	});

	// @dokos: the awesome bar pins what you keep picking for a search
	test("keeps a remembered pick out of the way once it stops matching", async () => {
		const values = await shared.page.evaluate(() => {
			frappe.search.memory.record("todo", "ToDo List");
			return frappe.app.awesome_bar.build_options("web page").map((option) => option.value);
		});
		expect(values).not.toContain("ToDo List");
	});

	test("calculates math expressions", async () => {
		const { page, desk } = shared;
		await awesomebar(page, "55 + 32");
		await expect(desk.get_open_dialog().locator(".modal-title")).toContainText("Result");
		await expect(desk.get_open_dialog().locator(".msgprint")).toContainText("55 + 32 = 87");
	});

	test("support number formats in math expressions", async () => {
		const { page, desk } = shared;
		await page.evaluate(() => {
			frappe.boot.sysdefaults.number_format = "#,###.##";
		});
		await awesomebar(page, "1,250.2 + 1,250.2");
		await expect(desk.get_open_dialog().locator(".modal-title")).toContainText("Result");
		await expect(desk.get_open_dialog().locator(".msgprint")).toContainText(
			"1,250.2 + 1,250.2 = 2,500.4"
		);
		await desk.hide_dialog();

		await shared.desk.open_search();
		await page.evaluate(() => {
			frappe.boot.sysdefaults.number_format = "#.###,##";
		});
		await awesomebar(page, "1.500,2 + 1.500,2");
		await expect(desk.get_open_dialog().locator(".modal-title")).toContainText("Result");
		await expect(desk.get_open_dialog().locator(".msgprint")).toContainText(
			"1.500,2 + 1.500,2 = 3.000,4"
		);
	});

	// @dokos: a doctype several workspace sidebars reach is listed once, and its row pins no
	// sidebar (search_utils used to push one row per sidebar, each with its own route_options)
	test("lists a doctype once however many sidebars reach it", async () => {
		const { page } = shared;
		await search_awesomebar(page, "todo");
		await expect
			.poll(() =>
				page.evaluate(() =>
					$("#navbar-search")
						.closest(".awesomplete")
						.find("ul li")
						.toArray()
						.map((result) => $(result).data("item.autocomplete"))
						.filter((item) => item?.value === "ToDo List")
						.map((item) => item.route_options ?? null)
				)
			)
			.toEqual([null]);
	});
});

test.describe("Awesome Bar page results", () => {
	const routes = (results) => results.map((r) => r.route.join("/"));

	test("leaves system pages out of page results", async ({ page, desk }) => {
		await page.goto("/desk/todo");
		await desk.ready();

		const found = await page.evaluate(() => ({
			system: frappe.search.utils.get_pages("profile"),
			regular: frappe.search.utils.get_pages("dashboard"),
		}));
		expect(routes(found.system)).not.toContain("profile");
		expect(routes(found.regular)).toContain("dashboard-view");
	});

	test("leaves visited system pages out of recent results", async ({ page, desk }) => {
		await page.goto("/desk/todo");
		await desk.ready();
		for (const route of ["profile", "dashboard-view"]) {
			await page.evaluate((route) => frappe.set_route(route), route);
			await page.waitForFunction(
				(route) => frappe.route_history.some((r) => r[0] === route),
				route
			);
		}

		const found = await page.evaluate(() => ({
			system: frappe.search.utils.get_recent_pages("profile"),
			regular: frappe.search.utils.get_recent_pages("dashboard"),
		}));
		expect(routes(found.system)).not.toContain("profile");
		expect(routes(found.regular)).toContain("dashboard-view");
	});
});

test.describe("Awesome Bar page results", () => {
	const routes = (results) => results.map((r) => r.route.join("/"));

	test("leaves system pages out of page results", async ({ page, desk }) => {
		await page.goto("/desk/todo");
		await desk.ready();

		const found = await page.evaluate(() => ({
			system: frappe.search.utils.get_pages("profile"),
			regular: frappe.search.utils.get_pages("dashboard"),
		}));
		expect(routes(found.system)).not.toContain("profile");
		expect(routes(found.regular)).toContain("dashboard-view");
	});

	test("leaves visited system pages out of recent results", async ({ page, desk }) => {
		await page.goto("/desk/todo");
		await desk.ready();
		for (const route of ["profile", "dashboard-view"]) {
			await page.evaluate((route) => frappe.set_route(route), route);
			await page.waitForFunction(
				(route) => frappe.route_history.some((r) => r[0] === route),
				route
			);
		}

		const found = await page.evaluate(() => ({
			system: frappe.search.utils.get_recent_pages("profile"),
			regular: frappe.search.utils.get_recent_pages("dashboard"),
		}));
		expect(routes(found.system)).not.toContain("profile");
		expect(routes(found.regular)).toContain("dashboard-view");
	});
});
