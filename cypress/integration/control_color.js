context("Control Color", () => {
	before(() => {
		cy.login();
		cy.visit("/desk/website");
	});

	function get_dialog_with_color() {
		return cy.dialog({
			title: "Color",
			fields: [
				{
					label: "Color",
					fieldname: "color",
					fieldtype: "Color",
				},
			],
		});
	}

	// Swatches are addressed by `data-color` (see make_swatch in
	// frappe/public/js/frappe/color_picker/color_picker.js) rather than by their
	// rendered rgb(), and the values come from DEFAULT_SWATCHES in
	// frappe/public/js/frappe/form/controls/color.js. The colour-map and hue-map
	// positions the picker derives from a swatch are implementation detail; what
	// matters is the value the control ends up holding. `should` rather than
	// `then`, because the picker commits through the control's async set_value();
	// the stored value is lower-cased, hence the toUpperCase() on both sides.
	it("Verifying if the color control is selecting correct", () => {
		get_dialog_with_color().as("dialog");
		cy.findByPlaceholderText("Choose a color").click();

		cy.get('.swatch[data-color="#0E6DFE"]').click();
		cy.get("@dialog").should((dialog) => {
			expect(dialog.get_value("color").toUpperCase()).to.equal("#0E6DFE");
		});

		cy.get('.swatch[data-color="#E13321"]').click();
		cy.get("@dialog").should((dialog) => {
			expect(dialog.get_value("color").toUpperCase()).to.equal("#E13321");
		});

		// Clearing the field restores the placeholder
		cy.get(".input-with-feedback").click({ force: true });
		cy.get_field("color", "Color").type("{selectall}").clear();
		cy.get_field("color", "Color")
			.invoke("attr", "placeholder")
			.should("contain", "Choose a color");
	});
});
