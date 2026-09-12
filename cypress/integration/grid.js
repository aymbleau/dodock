import doctype_with_child_table from "../fixtures/doctype_with_child_table";
import child_table_doctype from "../fixtures/child_table_doctype";
import child_table_doctype_1 from "../fixtures/child_table_doctype_1";

// Hosted on the "Doctype With Child Table" fixture rather than Contact: Dodock's
// Contact form replaces the standard email_ids/phone_nos grids with custom widgets
// and hides the originals (hideStandardTable() in contacts/doctype/contact/contact.js),
// so a grid there is display:none and nothing in it is clickable. These tests are
// about the generic grid control, so they need a doctype that still renders one —
// the same fixture grid_search.js uses.
context("Grid", () => {
	beforeEach(() => {
		cy.login();
		cy.visit("/desk/website");
	});
	before(() => {
		cy.login();
		cy.visit("/desk/website");
		cy.insert_doc("DocType", child_table_doctype, true);
		cy.insert_doc("DocType", child_table_doctype_1, true);
		cy.insert_doc("DocType", doctype_with_child_table, true);
		return cy
			.window()
			.its("frappe")
			.then((frappe) => {
				return frappe.xcall(
					"frappe.tests.ui_test_helpers.insert_doctype_with_child_table_record",
					{ name: doctype_with_child_table.name }
				);
			});
	});
	it("update docfield property using update_docfield_property", () => {
		cy.visit("/desk/doctype-with-child-table/Test Grid Search");
		cy.window()
			.its("cur_frm")
			.then((frm) => {
				cy.get('.frappe-control[data-fieldname="child_table_1"]').as("table");
				let field = frm.get_field("child_table_1");
				field.grid.update_docfield_property("check", "hidden", true);

				cy.get("@table").find('[data-idx="1"] .btn-open-row').click();
				cy.get(".grid-row-open").as("table-form");
				cy.get("@table-form")
					.find('.frappe-control[data-fieldname="check"]')
					.should("be.hidden");
				cy.get("@table-form").find(".grid-footer-toolbar").click();

				cy.get("@table").find('[data-idx="2"] .btn-open-row').click();
				cy.get(".grid-row-open").as("table-form");
				cy.get("@table-form")
					.find('.frappe-control[data-fieldname="check"]')
					.should("be.hidden");
				cy.get("@table-form").find(".grid-footer-toolbar").click();
			});
	});
	it("update docfield property using toggle_display", () => {
		cy.visit("/desk/doctype-with-child-table/Test Grid Search");
		cy.window()
			.its("cur_frm")
			.then((frm) => {
				cy.get('.frappe-control[data-fieldname="child_table_1"]').as("table");
				let field = frm.get_field("child_table_1");
				field.grid.toggle_display("check", false);

				cy.get("@table").find('[data-idx="1"] .btn-open-row').click();
				cy.get(".grid-row-open").as("table-form");
				cy.get("@table-form")
					.find('.frappe-control[data-fieldname="check"]')
					.should("be.hidden");
				cy.get("@table-form").find(".grid-footer-toolbar").click();

				cy.get("@table").find('[data-idx="2"] .btn-open-row').click();
				cy.get(".grid-row-open").as("table-form");
				cy.get("@table-form")
					.find('.frappe-control[data-fieldname="check"]')
					.should("be.hidden");
				cy.get("@table-form").find(".grid-footer-toolbar").click();
			});
	});
	it("update docfield property using toggle_enable", () => {
		cy.visit("/desk/doctype-with-child-table/Test Grid Search");
		cy.window()
			.its("cur_frm")
			.then((frm) => {
				cy.get('.frappe-control[data-fieldname="child_table_1"]').as("table");
				let field = frm.get_field("child_table_1");
				field.grid.toggle_enable("data", false);

				cy.get("@table").find('[data-idx="1"] .btn-open-row').click();
				cy.get(".grid-row-open").as("table-form");
				cy.get("@table-form")
					.find('.frappe-control[data-fieldname="data"] .control-value')
					.should("have.class", "like-disabled-input");
				cy.get("@table-form").find(".grid-footer-toolbar").click();

				cy.get("@table").find('[data-idx="2"] .btn-open-row').click();
				cy.get(".grid-row-open").as("table-form");
				cy.get("@table-form")
					.find('.frappe-control[data-fieldname="data"] .control-value')
					.should("have.class", "like-disabled-input");
				cy.get("@table-form").find(".grid-footer-toolbar").click();
			});
	});
	it("update docfield property using toggle_reqd", () => {
		cy.visit("/desk/doctype-with-child-table/Test Grid Search");
		cy.window()
			.its("cur_frm")
			.then((frm) => {
				cy.get('.frappe-control[data-fieldname="child_table_1"]').as("table");
				let field = frm.get_field("child_table_1");
				// `data` is not mandatory on this fixture (Contact Phone's `phone`
				// was), so make it mandatory first — otherwise "no error after
				// clearing" would hold trivially and prove nothing.
				field.grid.toggle_reqd("data", true);
				field.grid.toggle_reqd("data", false);

				cy.get("@table").find('[data-idx="1"] .btn-open-row').click();
				cy.get(".grid-row-open").as("table-form");
				cy.get_field("data").as("data-field");
				cy.get("@data-field").focus().clear().wait(500).blur();
				cy.get("@data-field").should("not.have.class", "has-error");
				cy.get("@table-form").find(".grid-footer-toolbar").click();

				cy.get("@table").find('[data-idx="2"] .btn-open-row').click();
				cy.get(".grid-row-open").as("table-form");
				cy.get_field("data").as("data-field");
				cy.get("@data-field").focus().clear().wait(500).blur();
				cy.get("@data-field").should("not.have.class", "has-error");
				cy.get("@table-form").find(".grid-footer-toolbar").click();
			});
	});

	it("shows edit button only when child table allow_bulk_edit is enabled", () => {
		cy.visit("/desk/doctype-with-child-table/Test Grid Search");
		cy.get('.frappe-control[data-fieldname="child_table_1"]').as("table");

		cy.window()
			.its("cur_frm")
			.then((frm) => {
				const grid = frm.get_field("child_table_1").grid;
				grid.meta.allow_bulk_edit = false;
				grid.refresh_edit_rows_button();
			});

		cy.get("@table").find('.grid-row[data-idx="1"] .grid-row-check').click({ force: true });
		cy.get("@table").find(".grid-edit-rows").should("have.class", "hidden");

		cy.window()
			.its("cur_frm")
			.then((frm) => {
				const grid = frm.get_field("child_table_1").grid;
				grid.meta.allow_bulk_edit = true;
				grid.refresh_edit_rows_button();
			});

		cy.get("@table").find(".grid-edit-rows").should("not.have.class", "hidden");
	});

	it("bulk edit updates only selected child rows", () => {
		const updated_data = `bulk-${Date.now().toString().slice(-6)}`;

		cy.visit("/desk/doctype-with-child-table/Test Grid Search");
		cy.get('.frappe-control[data-fieldname="child_table_1"]').as("table");

		cy.window()
			.its("cur_frm")
			.then((frm) => {
				const grid = frm.get_field("child_table_1").grid;
				grid.meta.allow_bulk_edit = true;
				grid.refresh_edit_rows_button();

				expect(frm.doc.child_table_1.length).to.be.greaterThan(1);
				const data_df = grid.docfields.find((df) => df.fieldname === "data");
				expect(data_df).to.exist;
				cy.wrap(data_df.label).as("dataFieldLabel");
				cy.wrap(frm.doc.child_table_1[1].data || "").as("secondRowDataBefore");
			});

		cy.get("@table").find('.grid-row[data-idx="1"] .grid-row-check').click({ force: true });
		cy.get("@table").find(".grid-edit-rows").click({ force: true });

		cy.window()
			.its("cur_dialog")
			.then((dialog) => {
				cy.get("@dataFieldLabel").then((dataFieldLabel) => {
					return dialog
						.set_value("field", dataFieldLabel)
						.then(() => dialog.set_value("value", updated_data))
						.then(() => {
							dialog.get_primary_btn().click();
						});
				});
			});

		cy.window().its("cur_frm.doc.child_table_1.0.data").should("eq", updated_data);
		cy.window()
			.its("cur_frm")
			.then((frm) => {
				cy.get("@secondRowDataBefore").then((secondRowDataBefore) => {
					expect(frm.doc.child_table_1[1].data || "").to.equal(secondRowDataBefore);
				});
			});
	});

	it("shows bulk edit fields on submitted documents for allow-on-submit columns", () => {
		cy.visit("/desk/doctype-with-child-table/Test Grid Search");
		cy.get('.frappe-control[data-fieldname="child_table_1"]').as("table");

		cy.window()
			.its("cur_frm")
			.then((frm) => {
				const grid = frm.get_field("child_table_1").grid;
				grid.meta.allow_bulk_edit = true;
				grid.refresh_edit_rows_button();

				const data_df = grid.docfields.find((df) => df.fieldname === "data");
				data_df.allow_on_submit = 1;
				frm.doc.docstatus = 1;
			});

		cy.get("@table").find('.grid-row[data-idx="1"] .grid-row-check').click({ force: true });
		cy.get("@table").find(".grid-edit-rows").click({ force: true });

		cy.get(".modal-dialog:visible").find('[data-fieldname="field"]').should("be.visible");
		cy.get(".modal-dialog:visible").find('[data-fieldname="value"]').should("be.visible");
	});

	it("hides add-row and add-multiple-rows buttons when rows are selected", () => {
		cy.visit("/desk/doctype-with-child-table/Test Grid Search");
		cy.get('.frappe-control[data-fieldname="child_table_1"]').as("table");

		cy.get("@table").find('.grid-row[data-idx="1"] .grid-row-check').click({ force: true });

		cy.get("@table").find(".grid-add-row").should("have.class", "hidden");
		cy.get("@table").find(".grid-add-multiple-rows").should("have.class", "hidden");

		cy.get("@table").find('.grid-row[data-idx="1"] .grid-row-check').click({ force: true });

		cy.get("@table").find(".grid-add-row").should("not.have.class", "hidden");
	});

	it("parks the Link dropdown on the grid and puts it back when it closes", () => {
		cy.visit("/desk/contact/Test Contact");
		cy.get('.frappe-control[data-fieldname="links"]').as("table");
		cy.get("@table").scrollIntoView();
		// the drift this guards against is the page scroll, so there has to be some;
		// Desk scrolls .main-section, not the window, so window.scrollY stays 0
		cy.get("@table").closest(".main-section").its("0.scrollTop").should("be.greaterThan", 100);

		cy.get("@table").find(".grid-add-row").click();
		// the cell renders its control only once the row turns editable
		cy.get("@table").find('.grid-row[data-idx="1"] [data-fieldname="link_doctype"]').click();
		cy.get("@table")
			.find('.grid-row[data-idx="1"] [data-fieldname="link_doctype"] input')
			.as("cell")
			.type("User");

		// the cell clips the dropdown, so it opens parked on the grid instead
		cy.get("@table").find(".grid-field > .awesomplete").as("parked");
		cy.get("@parked").find("ul").should("be.visible");

		// parked, but still under the cell it belongs to
		cy.get("@parked").then(($parked) => {
			cy.get("@cell").then(($cell) => {
				const parked = $parked[0].getBoundingClientRect();
				const cell = $cell[0].getBoundingClientRect();
				expect(parked.top - cell.top).to.be.within(0, 100);
				expect(parked.left).to.be.closeTo(cell.left, 5);
			});
		});

		cy.get("@cell").type("{esc}");

		// closing puts it home again, leaving no empty wrapper behind
		cy.get("@table").find(".grid-field > .awesomplete").should("not.exist");
	});
});
