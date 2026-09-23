context("List View", () => {
	before(() => {
		cy.login();
		cy.visit("/desk/website");
		return cy
			.window()
			.its("frappe")
			.then((frappe) => {
				return frappe.xcall("frappe.tests.ui_test_helpers.setup_workflow");
			});
	});

	it("Keep checkbox checked after Refresh", { scrollBehavior: false }, () => {
		cy.go_to_list("ToDo");
		cy.clear_filters();
		cy.get(".list-header-subject .list-subject .list-check-all").click();
		cy.get("button[data-original-title='Reload List']").click();
		cy.get(".list-row-container .list-row-checkbox:checked").should("be.visible");
	});

	it("keeps a Check '= No' standard filter applied", { scrollBehavior: false }, () => {
		cy.go_to_list("Web Page");
		cy.clear_filters();
		cy.window().then((win) => {
			win.frappe.route_options = { published: ["=", 0] };
			win.frappe.set_route("List", "Web Page");
		});
		// Dodock marks the button as active and shows the applied filter count in a pill:
		// see update_filter_button() in frappe/public/js/frappe/ui/filters/filter_list.js
		cy.get(".filter-selector .filter-button").should("have.class", "has-active-filters");
		cy.get(".filter-selector .filter-button .filter-count").should("contain", "1");
		cy.window()
			.its("cur_list.filter_area")
			.then((filter_area) => {
				const has_published_no = filter_area
					.get()
					.some((f) => f[1] === "published" && String(f[3]) === "0");
				expect(has_published_no, "published = No filter applied").to.be.true;
			});
	});

	it(
		"names the applied filters in a banner, trimming past three",
		{ scrollBehavior: false },
		() => {
			cy.go_to_list("ToDo");
			cy.clear_filters();
			cy.get(".list-filter-banner").should("not.be.visible");

			cy.window().then((win) =>
				win.cur_list.filter_area.add([
					["ToDo", "status", "=", "Open"],
					["ToDo", "priority", "=", "Medium"],
					["ToDo", "description", "like", "%a%"],
					["ToDo", "reference_type", "=", "User"],
				])
			);

			// only the first three are named; the rest stay in the title so the line can't
			// run away. Popover filters lead, being the ones with no control on the page.
			cy.get(".list-filter-banner .filter-banner-text")
				.should("be.visible")
				.and("contain", "Reference Type = User")
				.and("contain", "Status = Open")
				.and("contain", "and 1 more")
				.and("not.contain", "Description")
				.and("have.attr", "title")
				.and("contain", "Description = a");

			// the button speaks for the popover only: of the four, reference_type is the
			// one with no standard control to live in
			cy.get(".filter-selector .filter-button .filter-count").should("have.text", "1");

			// the three that do land in standard controls get marked there instead
			cy.get('.standard-filter-section [data-fieldname="status"]').should(
				"have.class",
				"has-filter-value"
			);
			cy.get('.standard-filter-section [data-fieldname="description"]').should(
				"have.class",
				"has-filter-value"
			);

			cy.get(".list-filter-banner .filter-banner-clear").click();
			cy.get(".list-filter-banner").should("not.be.visible");
			cy.get(".filter-selector .filter-button").should(
				"not.have.class",
				"has-active-filters"
			);
			cy.get('.standard-filter-section [data-fieldname="status"]').should(
				"not.have.class",
				"has-filter-value"
			);
		}
	);

	it('enables "Actions" button', { scrollBehavior: false }, () => {
		const actions = [
			"Approve",
			"Reject",
			"Copy to Clipboard",
			"Export",
			"Assign To",
			"Clear Assignment",
			"Apply Assignment Rule",
			"Add Tags",
			"Print",
		];
		cy.go_to_list("ToDo");
		cy.clear_filters();
		cy.get(".list-header-subject .list-subject .list-check-all").click();
		cy.findByRole("button", { name: "Actions" }).click();
		cy.get(".dropdown-menu li:visible .dropdown-item")
			.should("have.length", 9)
			.each((el, index) => {
				cy.wrap(el).contains(actions[index]);
			})
			.then((elements) => {
				cy.intercept({
					method: "POST",
					url: "api/method/frappe.model.workflow.bulk_workflow_approval",
				}).as("bulk-approval");
				cy.wrap(elements).contains("Approve").click();
				cy.wait("@bulk-approval");
				cy.hide_dialog();
				cy.reload();
				cy.clear_filters();
				cy.get(".list-row-container:visible").should("contain", "Approved");
			});
	});

	it("Adds a button to each list view row", () => {
		// Get a ToDo with a reference name
		cy.call("frappe.client.get_value", {
			doctype: "ToDo",
			filters: {
				reference_name: ["is", "set"],
			},
			fieldname: "name",
		}).then((r) => {
			const todo_name = r.message.name;
			cy.go_to_list("ToDo");

			// Check if the 'Open' button is present in the ToDo list view
			cy.get(`.btn-default[data-name="${todo_name}"]`)
				.scrollIntoView({ inline: "center", block: "nearest" })
				.should("be.visible")
				.click();

			cy.window()
				.its("cur_frm")
				.then((frm) => {
					// Routes to the reference document
					expect(frm.doc.doctype).to.equal("ToDo");
					expect(frm.doc.name).to.not.equal(todo_name);
				});
		});
	});

	it("translates field labels in the bulk edit dialog", { scrollBehavior: false }, () => {
		const translations = {
			Route: "Routen-Pfad",
			"Web Page": "Webseite",
			"CSS Class": "CSS-Klasse",
			"Page Building Blocks": "Seitenbausteine",
		};

		cy.insert_doc(
			"Web Page",
			{ title: "Impressum", route: "impressum", content_type: "Rich Text" },
			true
		);
		cy.go_to_list("Web Page");
		cy.clear_filters();
		cy.get(".list-header-subject .list-subject .list-check-all").click();

		cy.window().then((win) => Object.assign(win.frappe._messages, translations));
		cy.click_action_button("Edit");

		cy.get_open_dialog().find('input[data-fieldname="field"]').clear().type("Routen-Pfad");
		cy.get(".awesomplete li:visible").should("contain.text", "Routen-Pfad (Webseite)");

		cy.get_open_dialog().find('input[data-fieldname="field"]').clear().type("CSS-Klasse");
		cy.get(".awesomplete li:visible").should("contain.text", "CSS-Klasse (Seitenbausteine)");

		cy.hide_dialog();
		cy.window().then((win) => {
			Object.keys(translations).forEach((key) => delete win.frappe._messages[key]);
		});
		cy.remove_doc("Web Page", "impressum");
	});

	it("flips sort order icon and title", { scrollBehavior: false }, () => {
		cy.go_to_list("ToDo");
		cy.clear_filters();

		// start from a known order, whatever the persisted list settings say
		cy.window()
			.its("cur_list.sort_selector")
			.then((sort_selector) => sort_selector.set_value(sort_selector.sort_by, "desc"));

		cy.get(".sort-selector .btn-order").as("order");
		cy.get("@order").should("have.attr", "title", "descending");
		cy.get("@order")
			.find(".sort-order use")
			.should("have.attr", "href", "#icon-sort-descending");

		cy.get("@order").click();
		cy.get("@order").should("have.attr", "data-value", "asc");
		cy.get("@order").should("have.attr", "title", "ascending");
		cy.get("@order")
			.find(".sort-order use")
			.should("have.attr", "href", "#icon-sort-ascending");
	});
});
