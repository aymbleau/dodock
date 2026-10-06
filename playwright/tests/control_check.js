// Guards the read-only ("static") rendering of a Check field, which is produced by
// frappe.form.formatters.Check and shown in grid static columns, list-view columns,
// report cells and read-only form fields.
//
// Two regressions have blanked it out before:
//   1. dropping the `checked` attribute from the formatter, which removed the only
//      selector (`input[type=checkbox]:disabled:checked`) specific enough to beat
//      the theme-wide `.dodock input[type=checkbox]` background-color;
//   2. `.dodock input[type=checkbox]` overriding `background-color` for every state,
//      leaving a white check icon on a near-white plate with no border.
// Either one makes a ticked read-only checkbox render as nothing at all.
context("Control Check", () => {
	before(() => {
		cy.login();
		cy.visit("/desk/website");
	});

	beforeEach(() => {
		cy.window()
			.its("frappe")
			.then((frappe) => {
				Cypress.$("#check-probe").remove();
				Cypress.$("body").append(
					`<div id="check-probe">
						<input type="checkbox" class="resting">
						${frappe.format(1, { fieldtype: "Check" })}
						${frappe.format("0", { fieldtype: "Check" })}
					</div>`
				);
			});
	});

	after(() => {
		Cypress.$("#check-probe").remove();
	});

	function computed($el) {
		const el = $el[0];
		return el.ownerDocument.defaultView.getComputedStyle(el);
	}

	it("marks a static checked checkbox as checked", () => {
		cy.get("#check-probe input.disabled-selected")
			.should("have.length", 1)
			.and("be.checked")
			.and("be.disabled");
	});

	it("does not treat the string '0' as checked", () => {
		cy.get("#check-probe input.disabled-deselected")
			.should("have.length", 1)
			.and("not.be.checked");
	});

	it("paints a static checked checkbox visibly", () => {
		cy.get("#check-probe input.resting").then(($resting) => {
			const resting_bg = computed($resting).backgroundColor;

			cy.get("#check-probe input.disabled-selected").then(($checked) => {
				const style = computed($checked);

				// the check icon must be painted…
				expect(style.backgroundImage).to.not.equal("none");
				// …on a plate that contrasts with it, not on the resting fill —
				// a white check on the resting near-white background is invisible
				expect(style.backgroundColor).to.not.equal(resting_bg);
			});
		});
	});
});
