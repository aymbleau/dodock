// @dokos
// Regression guard for the Dodock-specific `link_filters` feature (eval: support added in
// 2f5c3d2ca7). `ControlLink.parse_filters()` returns a LIST of [fieldname, operator, value]
// triples — NOT a dict — so that operators survive. A port that object-spreads that list into
// `args.filters` silently turns it into `{"0": [...], "1": [...]}`, and search.py then filters
// on a column literally named "0". These tests assert the shape that actually reaches the server.

context("Control Link - link_filters (@dokos)", () => {
	before(() => {
		cy.login();
		cy.visit("/desk/website");
	});

	beforeEach(() => {
		cy.visit("/desk/website");
	});

	function link_field(df_overrides = {}) {
		cy.dialog({
			title: "Link Filters",
			fields: [
				Object.assign(
					{
						label: "Select ToDo",
						fieldname: "link",
						fieldtype: "Link",
						options: "ToDo",
					},
					df_overrides
				),
			],
		});
		return cy.window().its("cur_dialog").invoke("get_field", "link");
	}

	it("sends link_filters as list-form triples, not an index-keyed object", () => {
		link_field({
			link_filters: '[["ToDo","status","=","Open"]]',
		}).then((field) => {
			const args = field.get_search_args("");

			// The bug: `{ ...args.filters, ...parse_filters(...) }` yields {"0": [...]}.
			expect(args.filters, "filters must stay list-form").to.be.an("array");
			expect(args.filters).to.deep.equal([["status", "=", "Open"]]);
			expect(args.filters).to.not.have.property("0");
		});
	});

	it("preserves operators from link_filters", () => {
		link_field({
			link_filters: '[["ToDo","status","!=","Cancelled"]]',
		}).then((field) => {
			const args = field.get_search_args("");
			expect(args.filters).to.deep.equal([["status", "!=", "Cancelled"]]);
		});
	});

	it("does not clobber list-form filters coming from get_query", () => {
		link_field({
			link_filters: '[["ToDo","priority","=","High"]]',
			get_query: () => ({ filters: [["status", "=", "Open"]] }),
		}).then((field) => {
			const args = field.get_search_args("");

			// The bug: object-spreading both lists collapses them onto the same "0" key, so the
			// get_query filter is silently dropped entirely.
			expect(args.filters).to.deep.include(["status", "=", "Open"]);
			expect(args.filters).to.deep.include(["priority", "=", "High"]);
		});
	});

	it("overrides same-doctype list filters but keeps other-doctype ones (ft-pr-43035)", () => {
		link_field({
			link_filters: '[["ToDo","status","=","Closed"]]',
			get_query: () => ({
				filters: [
					["ToDo", "status", "=", "Open"],
					["Communication", "status", "=", "Open"],
				],
			}),
		}).then((field) => {
			// The bug: the port called `Object.keys()` on the triples list, so it appended
			// ["0", "status", "=", "Closed"] and never replaced the ToDo status filter.
			expect(field.get_search_args("").filters).to.deep.equal([
				["Communication", "status", "=", "Open"],
				["status", "=", "Closed"],
			]);
		});
	});

	it("merges into dict-form filters from get_query without losing keys", () => {
		link_field({
			link_filters: '[["ToDo","priority","=","High"]]',
			get_query: () => ({ filters: { status: "Open" } }),
		}).then((field) => {
			const args = field.get_search_args("");

			expect(args.filters).to.deep.equal({ status: "Open", priority: "High" });
			expect(args.filters).to.not.have.property("0");
		});
	});

	it("re-evaluates eval: values on every search", () => {
		link_field({
			link_filters: '[["ToDo","priority","=","eval:doc.priority"]]',
		}).then((field) => {
			// `parse_filters()` reads `this.doc`; dialog controls capture it at creation time.
			field.doc = { priority: "High" };
			expect(field.get_search_args("").filters).to.deep.equal([["priority", "=", "High"]]);

			// The old implementation froze the parsed filters into `this.get_query` once, so a
			// later doc change was never picked up.
			field.doc.priority = "Low";
			expect(field.get_search_args("").filters).to.deep.equal([["priority", "=", "Low"]]);
		});
	});

	it("accepts link_filters already given as an array", () => {
		link_field({
			link_filters: [["ToDo", "status", "=", "Open"]],
		}).then((field) => {
			// The bug: an unconditional JSON.parse() throws on an array and the catch-all returned
			// {}, silently dropping every filter.
			expect(field.get_search_args("").filters).to.deep.equal([["status", "=", "Open"]]);
		});
	});

	it("ignores malformed link_filters without breaking the search", () => {
		link_field({
			link_filters: "{not json",
			get_query: () => ({ filters: { status: "Open" } }),
		}).then((field) => {
			expect(field.get_search_args("").filters).to.deep.equal({ status: "Open" });
		});
	});
});
