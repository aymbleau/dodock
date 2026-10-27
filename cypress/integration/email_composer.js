context("Email Composer", () => {
	const test_user = "test_email_composer@example.com";

	before(() => {
		cy.login();
		cy.visit("/desk/user");
		cy.insert_doc(
			"User",
			{
				email: test_user,
				first_name: "Test Email Composer",
				language: "de",
				send_welcome_email: 0,
			},
			true
		);
	});

	it("picks print language from the document, not the system language", () => {
		cy.visit(`/desk/user/${test_user}`);
		cy.window().its("cur_frm.doc.language").should("eq", "de");

		cy.window().then((win) => {
			new win.frappe.views.CommunicationComposer({ frm: win.cur_frm, doc: win.cur_frm.doc });
		});

		cy.get_open_dialog().should("be.visible");
		cy.window().its("cur_dialog").invoke("get_value", "print_language").should("eq", "de");
	});

	// @dokos: "Clear & Add Template" keeps the signature and the quoted reply
	it("keeps the signature and the quoted reply when clearing for a template", () => {
		cy.insert_doc(
			"Email Template",
			{
				name: "Test Clear Template",
				subject: "Template subject",
				response: "Template body",
			},
			true
		);
		cy.visit(`/desk/user/${test_user}`);
		cy.window().its("cur_frm.doc.name").should("eq", test_user);

		cy.window().then((win) => {
			win.frappe.boot.user.email_signature = "Composer signature";
			new win.frappe.views.CommunicationComposer({
				frm: win.cur_frm,
				doc: win.cur_frm.doc,
				is_a_reply: true,
				last_email: {
					sender: "sender@example.com",
					content: "Earlier message",
					communication_date: "2026-01-01",
				},
			});
		});

		cy.get_open_dialog().should("be.visible");
		cy.window()
			.its("cur_dialog")
			.invoke("get_value", "content")
			.should("contain", "Composer signature");
		cy.window().then((win) => {
			const content = win.cur_dialog.get_value("content");
			return win.cur_dialog.set_value("content", "<p>Typed text</p>" + content);
		});
		cy.window().then((win) =>
			win.cur_dialog.set_value("email_template", "Test Clear Template")
		);

		cy.get_open_dialog().find(".select-group-btn .dropdown-toggle").click();
		cy.get_open_dialog()
			.find(".select-group-btn .dropdown-item")
			.contains("Clear & Add Template")
			.click();
		cy.get_open_dialog().find(".select-group-btn .selected-button").click();

		cy.window()
			.its("cur_dialog")
			.invoke("get_value", "content")
			.should("contain", "Template body")
			.and("contain", "Composer signature")
			.and("contain", "Earlier message")
			.and("not.contain", "Typed text");
	});
});
