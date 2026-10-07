// @dokos
// Regression guard for the Dodock-specific `link_filters` feature (eval: support added in
// 2f5c3d2ca7). `ControlLink.parse_filters()` returns a LIST of [fieldname, operator, value]
// triples — NOT a dict — so that operators survive. A port that object-spreads that list into
// `args.filters` silently turns it into `{"0": [...], "1": [...]}`, and search.py then filters
// on a column literally named "0". These tests assert the shape that actually reaches the server.
import { test, expect } from "../support";

test.describe("Control Link - link_filters (@dokos)", () => {
	test.beforeEach(async ({ page, desk }) => {
		await page.goto("/desk/website");
		await desk.ready();
	});

	// Builds a dialog with a Link field and returns the `filters` of get_search_args("") for
	// each `doc` in `docs` (one read per doc, in order, on the same field). `query_filters`
	// stands in for a get_query, which cannot cross the page boundary as a function.
	function search_filters(page, { link_filters, query_filters, docs = [null] }) {
		return page.evaluate(
			({ link_filters, query_filters, docs }) => {
				const df = {
					label: "Select ToDo",
					fieldname: "link",
					fieldtype: "Link",
					options: "ToDo",
					link_filters,
				};
				if (query_filters !== undefined) {
					df.get_query = () => ({ filters: query_filters });
				}
				const dialog = new frappe.ui.Dialog({ title: "Link Filters", fields: [df] });
				dialog.show();
				const field = dialog.get_field("link");
				const results = docs.map((doc) => {
					// `parse_filters()` reads `this.doc`; dialog controls capture it at creation time.
					if (doc) field.doc = doc;
					return field.get_search_args("").filters;
				});
				dialog.hide();
				return results;
			},
			{ link_filters, query_filters, docs }
		);
	}

	test("sends link_filters as list-form triples, not an index-keyed object", async ({
		page,
	}) => {
		const [filters] = await search_filters(page, {
			link_filters: '[["ToDo","status","=","Open"]]',
		});

		// The bug: `{ ...args.filters, ...parse_filters(...) }` yields {"0": [...]}.
		// Array.isArray is what refutes it — the spread result is a plain object.
		expect(Array.isArray(filters), "filters must stay list-form").toBe(true);
		expect(filters).toEqual([["status", "=", "Open"]]);
	});

	test("preserves operators from link_filters", async ({ page }) => {
		const [filters] = await search_filters(page, {
			link_filters: '[["ToDo","status","!=","Cancelled"]]',
		});
		expect(filters).toEqual([["status", "!=", "Cancelled"]]);
	});

	test("does not clobber list-form filters coming from get_query", async ({ page }) => {
		const [filters] = await search_filters(page, {
			link_filters: '[["ToDo","priority","=","High"]]',
			query_filters: [["status", "=", "Open"]],
		});

		// The bug: object-spreading both lists collapses them onto the same "0" key, so the
		// get_query filter is silently dropped entirely.
		expect(filters).toContainEqual(["status", "=", "Open"]);
		expect(filters).toContainEqual(["priority", "=", "High"]);
	});

	test("overrides same-doctype list filters but keeps other-doctype ones (ft-pr-43035)", async ({
		page,
	}) => {
		const [filters] = await search_filters(page, {
			link_filters: '[["ToDo","status","=","Closed"]]',
			query_filters: [
				["ToDo", "status", "=", "Open"],
				["Communication", "status", "=", "Open"],
			],
		});

		// The bug: the port called `Object.keys()` on the triples list, so it appended
		// ["0", "status", "=", "Closed"] and never replaced the ToDo status filter.
		expect(filters).toEqual([
			["Communication", "status", "=", "Open"],
			["status", "=", "Closed"],
		]);
	});

	test("merges into dict-form filters from get_query without losing keys", async ({ page }) => {
		const [filters] = await search_filters(page, {
			link_filters: '[["ToDo","priority","=","High"]]',
			query_filters: { status: "Open" },
		});

		expect(filters).toEqual({ status: "Open", priority: "High" });
		expect(filters).not.toHaveProperty("0");
	});

	test("re-evaluates eval: values on every search", async ({ page }) => {
		// The old implementation froze the parsed filters into `this.get_query` once, so a
		// later doc change was never picked up.
		const [first, second] = await search_filters(page, {
			link_filters: '[["ToDo","priority","=","eval:doc.priority"]]',
			docs: [{ priority: "High" }, { priority: "Low" }],
		});
		expect(first).toEqual([["priority", "=", "High"]]);
		expect(second).toEqual([["priority", "=", "Low"]]);
	});

	test("accepts link_filters already given as an array", async ({ page }) => {
		// The bug: an unconditional JSON.parse() throws on an array and the catch-all returned
		// {}, silently dropping every filter.
		const [filters] = await search_filters(page, {
			link_filters: [["ToDo", "status", "=", "Open"]],
		});
		expect(filters).toEqual([["status", "=", "Open"]]);
	});

	test("ignores malformed link_filters without breaking the search", async ({ page }) => {
		const [filters] = await search_filters(page, {
			link_filters: "{not json",
			query_filters: { status: "Open" },
		});
		expect(filters).toEqual({ status: "Open" });
	});
});
