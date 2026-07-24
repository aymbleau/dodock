context("Assignment Rule", () => {
	before(() => {
		cy.login();
	});

	it("Custom grid buttons work", () => {
		cy.new_form("Assignment Rule");
		// The custom grid button sits below the fold in a clipping container, so it
		// only counts as visible once scrolled into view.
		cy.findByRole("button", { name: "All Days" })
			.scrollIntoView()
			.should("be.visible")
			.click();
		cy.wait(2000);
		cy.window()
			.its("cur_frm")
			.then((frm) => {
				expect(frm.doc.assignment_days.length).to.equal(7);
			});
	});
});
