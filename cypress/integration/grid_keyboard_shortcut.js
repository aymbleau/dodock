import doctype_with_child_table from "../fixtures/doctype_with_child_table";
import child_table_doctype from "../fixtures/child_table_doctype";
import child_table_doctype_1 from "../fixtures/child_table_doctype_1";

// Not Contact: Dodock hides the standard email_ids/phone_nos grids on that form
// (hideStandardTable() in contacts/doctype/contact/contact.js), so the grid is
// display:none and its cells cannot be focused or typed into.
context("Grid Keyboard Shortcut", () => {
	let total_count = 0;
	let child_row_name = null;
	before(() => {
		cy.login();
		cy.visit("/desk/website");
		cy.insert_doc("DocType", child_table_doctype, true);
		cy.insert_doc("DocType", child_table_doctype_1, true);
		cy.insert_doc("DocType", doctype_with_child_table, true);
	});
	beforeEach(() => {
		cy.reload();
		cy.new_form(doctype_with_child_table.name);
		cy.get('.frappe-control[data-fieldname="child_table_1"]').find(".grid-add-row").click();
		// as new names uses hash instead of numbers get row's data-name dynamically.
		cy.get('.frappe-control[data-fieldname="child_table_1"]')
			.find(".grid-body .grid-row")
			.should(($row) => {
				child_row_name = $row.attr("data-name");
			});
	});
	it("Insert new row at the end", () => {
		cy.add_new_row_in_grid(
			"{ctrl}{shift}{downarrow}",
			(cy, total_count) => {
				cy.get(`[data-name="${child_row_name}"]`).should(
					"have.attr",
					"data-idx",
					`${total_count + 1}`
				);
			},
			total_count
		);
	});
	it("Insert new row at the top", () => {
		cy.add_new_row_in_grid("{ctrl}{shift}{uparrow}", (cy) => {
			cy.get(`[data-name="${child_row_name}"]`).should("have.attr", "data-idx", "2");
		});
	});
	it("Insert new row below", () => {
		cy.add_new_row_in_grid("{ctrl}{downarrow}", (cy) => {
			cy.get(`[data-name^="${child_row_name}"]`).should("have.attr", "data-idx", "1");
		});
	});
	it("Insert new row above", () => {
		cy.add_new_row_in_grid("{ctrl}{uparrow}", (cy) => {
			cy.get(`[data-name^="${child_row_name}"]`).should("have.attr", "data-idx", "2");
		});
	});
});

Cypress.Commands.add("add_new_row_in_grid", (shortcut_keys, callbackFn, total_count) => {
	cy.get('.frappe-control[data-fieldname="child_table_1"]').as("table");
	cy.get("@table").find('.grid-body [data-fieldname="data"]').first().click();
	cy.get("@table").find('.grid-body [data-fieldname="data"]').first().type(shortcut_keys);

	callbackFn(cy, total_count);
});
