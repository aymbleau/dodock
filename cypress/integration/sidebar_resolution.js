// Which sidebar a route shows, on the client.
//
// Most of what used to be tested here is gone, not because it stopped mattering but because it
// moved: `bootinfo.canonical_shell` says where each entity opens, worked out once per user on the
// server, and `frappe/desk/doctype/sidebar/test_sidebar.py` is where that order is tested now. A
// six-step ladder that re-resolved itself once a doctype's meta arrived used to live in the desk;
// what is left is two questions.
//
// `shell_can_show` asks whether a named shell may show a route. `shell_for_route` asks which shell
// to name, and answers with the first of three that can: the URL's, the one on screen, or where
// the entity opens on its own.
//
// Every case is synthetic. Nothing here depends on which app is installed, and the payloads
// reproduce shapes measured on a site with erpnext and hrms.
context("Sidebar resolution", () => {
	before(() => {
		cy.login();
		cy.visit("/desk/todo");
	});

	// An entity's home is decided against this payload; `items` usually only needs `link_to`, so a
	// link is written as one. A link written as an object is passed through as the item itself,
	// which is how a case states `link_type` and `route`.
	//
	// A shell maps to its links, or to `{ links, computed, app }` when the test needs to say the
	// sidebar was built from the module's contents rather than shipped by an app, or which app
	// owns it. These shells are all named after their module, which is the ordinary case: the
	// payload is keyed by shell identity and every entry carries both its own `name` and the
	// module it belongs to.
	//
	// `app` is left undefined unless a test sets it, so every case that says nothing about apps
	// resolves as it did before app boundaries were a step: a shell with no app crosses no
	// boundary.
	const payload = (sidebars) =>
		Object.fromEntries(
			Object.entries(sidebars).map(([shell, value]) => {
				const { links = [], app } = Array.isArray(value) ? { links: value } : value;
				return [
					shell,
					{
						name: shell,
						module: shell,
						app,
						computed,
						items: links.map((link) =>
							typeof link === "string" ? { link_to: link } : link
						),
					},
				];
			})
		);

	// Ask a question against a synthetic world, then put the real one back so the desk this spec
	// is running in survives.
	function ask(
		{ sidebars, canonical = {}, rail_hosts = {}, url_shell = null, on_screen = null },
		question
	) {
		cy.window().then((win) => {
			const frappe = win.frappe;
			const real = {
				module_sidebars: frappe.boot.module_sidebars,
				canonical_shell: frappe.boot.canonical_shell,
				app_rail_host: frappe.boot.app_rail_host,
				current_shell: frappe.router.current_shell,
			};

			frappe.boot.module_sidebars = payload(sidebars);
			frappe.boot.canonical_shell = { DocType: canonical };
			frappe.boot.app_rail_host = rail_hosts;
			frappe.router.current_shell = url_shell;

			// Neither question touches instance state beyond `current_module`, so this needs no
			// constructed sidebar.
			const sidebar = Object.create(win.frappe.ui.Sidebar.prototype);
			sidebar.current_module = on_screen;

			let answer;
			try {
				answer = question(sidebar);
			} finally {
				frappe.boot.module_sidebars = real.module_sidebars;
				frappe.boot.canonical_shell = real.canonical_shell;
				frappe.boot.app_rail_host = real.app_rail_host;
				frappe.router.current_shell = real.current_shell;
			}
			return answer;
		});
	}

	const can_show = (world, shell, route, expected) =>
		ask(world, (sidebar) => {
			expect(sidebar.shell_can_show(shell, route)).to.equal(expected);
		});

	it("gives the entity back to its own module when the claim is dropped", () => {
		resolve(contested, (resolved) => {
			expect(resolved.sidebar).to.equal("Setup");
			expect(resolved.provisional).to.be.false;
		});
	});

	it("does not keep a sidebar that does not link the entity", () => {
		resolve(
			{
				sidebars: { Website: ["Web Page"], "HR Setup": ["Employee"], Setup: ["Company"] },
				metas: { Employee: { module: "Setup" } },
				entity_module: { Employee: "HR Setup" },
				persisted: "Website",
				route: ["List", "Employee"],
			},
			(resolved) => {
				expect(resolved.sidebar).to.equal("HR Setup");
			}
		);
	});

	// `General Ledger` is a Report, so its module comes from frappe.boot.allowed_reports and never
	// from a meta. Stubbing get_meta for it, as this case originally did, describes a world the desk
	// cannot produce, and the answer was really coming from step 4. With the report map fed
	// correctly, step 3 decides it and the answer is final rather than provisional.
	it("keeps the entity's module ahead of a foreign sidebar when it does list the entity", () => {
		resolve(
			{
				sidebars: { Accounts: ["General Ledger"], Expenses: ["General Ledger"] },
				reports: { "General Ledger": { module: "Accounts" } },
				route: ["query-report", "General Ledger"],
			},
			(resolved) => {
				expect(resolved.sidebar).to.equal("Accounts");
				expect(resolved.provisional).to.be.false;
			}
		);
	});

	// The case this path exists for: 107 of the Reports, Pages and Dashboards on a site with
	// erpnext and hrms installed are linked in no sidebar at all. Before their module was readable
	// they had no home rather than a bad one, and fell through to whichever sidebar sorted first.
	it("sends a report that no sidebar links to its own module", () => {
		resolve(
			{
				sidebars: { Accounts: ["General Ledger"], Stock: [] },
				reports: { "Stock Balance": { module: "Stock" } },
				route: ["query-report", "Stock Balance"],
			},
			(resolved) => {
				expect(resolved.sidebar).to.equal("Stock");
				expect(resolved.provisional).to.be.false;
			}
		);
	});

	it("sends a page that no sidebar links to its own module", () => {
		resolve(
			{
				sidebars: { Setup: ["Company"], Website: [] },
				pages: { "my-page": { module: "Website" } },
				route: ["my-page"],
			},
			(resolved) => {
				expect(resolved.sidebar).to.equal("Website");
				expect(resolved.provisional).to.be.false;
			}
		);
	});

	// One page, several destinations. Insights ships the page `insights-dashboard` and every
	// module's sidebar links it with a `route` naming that module's dashboard, so `link_to` alone
	// reads nine routes as one entity owned by Insights, and each of them landed in the Insights
	// sidebar.
	const shared_page = {
		sidebars: {
			Insights: [{ link_to: "insights-dashboard", link_type: "Page" }],
			Payroll: [{ link_to: "insights-dashboard", link_type: "Page", route: "payroll" }],
			Selling: [{ link_to: "insights-dashboard", link_type: "Page", route: "selling" }],
		},
		pages: { "insights-dashboard": { module: "Insights" } },
	};

	it("sends a shared page to the sidebar whose item names the route", () => {
		resolve({ ...shared_page, route: ["insights-dashboard", "payroll"] }, (resolved) => {
			expect(resolved.sidebar).to.equal("Payroll");
			expect(resolved.provisional).to.be.false;
		});
	});

	it("moves off a sidebar whose item on that page names another route", () => {
		resolve(
			{ ...shared_page, route: ["insights-dashboard", "payroll"], persisted: "Selling" },
			(resolved) => {
				expect(resolved.sidebar).to.equal("Payroll");
			}
		);
	});

	// The item with no route of its own names the page and every route under it, so it is the one
	// that answers where no item names more of the route. Longest match wins.
	it("leaves a route no item names to the item that names the page", () => {
		resolve({ ...shared_page, route: ["insights-dashboard", "hiring"] }, (resolved) => {
			expect(resolved.sidebar).to.equal("Insights");
		});
	});

	it("leaves the page itself to the module that owns it", () => {
		resolve({ ...shared_page, route: ["insights-dashboard"] }, (resolved) => {
			expect(resolved.sidebar).to.equal("Insights");
		});
	});

	// `route_options` on a doctype item is a filter, one list view narrowed rather than a second
	// destination, so it is no part of what the item links and the item links the doctype whatever
	// the route asks for.
	it("keeps a sidebar whose item filters the doctype the route names", () => {
		resolve(
			{
				sidebars: {
					Support: [
						{
							link_to: "ToDo",
							link_type: "DocType",
							route_options: '{"status": "Open"}',
						},
					],
					Desk: ["ToDo"],
				},
				metas: { ToDo: { module: "Desk" } },
				persisted: "Support",
				route: ["List", "ToDo"],
			},
			(resolved) => {
				expect(resolved.sidebar).to.equal("Support");
			}
		);
	});

	// The demotion is the rule non-doctypes could never reach before: a module that cannot show the
	// entity yields to a sidebar that links it. `BOM Search` is the shipped example, defined in
	// Stock and listed only by Manufacturing.
	it("demotes a report's own module when that module does not list it", () => {
		resolve(
			{
				sidebars: { Stock: ["Item"], Manufacturing: ["BOM Search"] },
				reports: { "BOM Search": { module: "Stock" } },
				route: ["query-report", "BOM Search"],
			},
			(resolved) => {
				expect(resolved.sidebar).to.equal("Manufacturing");
				expect(resolved.provisional).to.be.false;
			}
		);
	});

	// Entity names are not unique across kinds, so the module lookup is selected by the route rather
	// than probed. `Attendance` is real, an hrms Dashboard in "Shift and Attendance" and an hrms
	// DocType in "HR", but hrms-only, so it is staged here. `dashboard-view` sits in page_info
	// because it is a Page, which is the shadowing entity_from_route avoids. Without it, every
	// dashboard route resolved as the page rather than as the dashboard.
	const attendance_world = {
		sidebars: { HR: ["Attendance"], "Shift and Attendance": ["Attendance"] },
		metas: { Attendance: { module: "HR" } },
		dashboards: [{ name: "Attendance", module: "Shift and Attendance" }],
		pages: { "dashboard-view": { module: "Core" } },
	};

	it("resolves a doctype and a dashboard of the same name to different modules", () => {
		resolve({ ...attendance_world, route: ["List", "Attendance"] }, (resolved) => {
			expect(resolved.sidebar).to.equal("HR");
		});
		resolve({ ...attendance_world, route: ["dashboard-view", "Attendance"] }, (resolved) => {
			expect(resolved.sidebar).to.equal("Shift and Attendance");
		});
	});

	// Step 3b: a standalone doctype is linked by nothing, so a plain membership test would drop it
	// into the sticky/first-available fallbacks instead of its own module.
	it("falls back to the entity's own module when no sidebar links the entity at all", () => {
		resolve(
			{
				sidebars: { Setup: ["Company"], "Custom Module": [] },
				metas: { "My Custom Doctype": { module: "Custom Module" } },
				persisted: "Setup",
				route: ["List", "My Custom Doctype"],
			},
			(resolved) => {
				expect(resolved.sidebar).to.equal("Custom Module");
				expect(resolved.provisional).to.be.false;
			}
		);
	});

	// The first pass of a cold load runs before the routed doctype's meta arrives, so the answer is
	// marked provisional and set_workspace_sidebar re-resolves it. Without the flag the module would
	// never get a look in.
	it("marks a link-only answer provisional while the meta is unread", () => {
		resolve(
			{
				sidebars: { Setup: ["Company"], "HR Setup": ["Employee"] },
				metas: {},
				route: ["List", "Employee"],
			},
			(resolved) => {
				expect(resolved.sidebar).to.equal("HR Setup");
				expect(resolved.provisional).to.be.true;
			}
		);
	});

	// The one thing hrms's shipped flag does change. Without it `Employee` is a step-4 answer, and
	// step 4 is provisional while the meta is unread, so a cold deep link resolves twice and lands in
	// HR Setup both times. With it the first pass is final: same shell, one pass. Step 2 reads boot
	// data only, so it never has to wait for a meta.
	it("answers finally on the first pass when the entity is claimed, meta or no meta", () => {
		resolve(
			{
				sidebars: { Setup: ["Company"], "HR Setup": ["Employee"] },
				metas: {},
				entity_module: { Employee: "HR Setup" },
				route: ["List", "Employee"],
			},
			(resolved) => {
				expect(resolved.sidebar).to.equal("HR Setup");
				expect(resolved.provisional).to.be.false;
			}
		);
	});

	// A code-only module ships no navigation, so it is absent from the payload and its entities used
	// to dead-end. `User`, `System Settings` and `permission-manager` are all `Core`, and all three
	// open in erpnext's `Setup` on every erpnext site, because erpnext curated a link and frappe's
	// side of the split was unstated. The heir map states it, and membership picks within it.
	//
	// The heir order below is frappe's own, and it is read twice: it breaks ties among heirs that
	// both list the entity, and it names the home for an entity none of them lists.
	const code_only_world = {
		sidebars: {
			Build: ["Module Def", "Translation", "Client Script"],
			Data: ["Data Import"],
			Email: ["Communication"],
			Setup: [
				"User",
				"System Settings",
				{ link_to: "permission-manager", link_type: "Page" },
				"Deleted Document",
				"Company",
			],
			System: ["System Settings", "Module Def", "Translation", "Log Settings"],
			Users: ["User", { link_to: "permission-manager", link_type: "Page" }, "Role"],
		},
		metas: {
			User: { module: "Core" },
			"System Settings": { module: "Core" },
			"Module Def": { module: "Core" },
			"Prepared Report": { module: "Core" },
			"Deleted Document": { module: "Core" },
		},
		pages: { "permission-manager": { module: "Core" } },
		heirs: {
			Core: ["System", "Build", "Data", "Users", "Email"],
			Custom: ["Build"],
			Desk: ["Build"],
		},
	};

	// The three that move on a real site. The step matters as much as the answer: an heir that lists
	// the entity has to win at step 3, because step 4 is where erpnext's Setup was taking them.
	[
		[["List", "User"], "Users"],
		[["List", "System Settings"], "System"],
		[["permission-manager"], "Users"],
	].forEach(([route, expected]) => {
		it(`sends ${route.join("/")} to the heir that lists it (${expected}), at step 3`, () => {
			resolve({ ...code_only_world, route }, (resolved) => {
				expect(resolved.sidebar).to.equal(expected);
				expect(resolved.reason).to.contain("and it lists the entity");
				expect(resolved.provisional).to.be.false;
			});
		});
	});

	// Both System and Build list `Module Def`, so the declaration order decides, which is why the
	// hook is a list and appending to it is a decision rather than a transcription.
	it("breaks a tie between two listing heirs by declaration order", () => {
		resolve({ ...code_only_world, route: ["List", "Module Def"] }, (resolved) => {
			expect(resolved.sidebar).to.equal("System");
			expect(resolved.reason).to.contain("and it lists the entity");
		});
	});

	// The roughly 40 internals nothing links anywhere. They used to land on the sticky or on
	// whatever sidebar sorted first. The first declared heir is the same last principled answer 3b
	// already gives a standalone doctype.
	it("sends a code-only entity that nothing links to the first heir, via 3b", () => {
		resolve(
			{ ...code_only_world, persisted: "Setup", route: ["List", "Prepared Report"] },
			(resolved) => {
				expect(resolved.sidebar).to.equal("System");
				expect(resolved.reason).to.contain("no sidebar links the entity at all");
			}
		);
	});

	// The payload is permission-filtered, so the first heir means the first heir this user has. Two
	// users can correctly land in different shells for the same entity, because ownership is per
	// user.
	it("skips an heir this user cannot see and takes the next", () => {
		const { System, ...without_system } = code_only_world.sidebars;
		resolve(
			{
				...code_only_world,
				sidebars: without_system,
				persisted: "Setup",
				route: ["List", "Prepared Report"],
			},
			(resolved) => {
				expect(resolved.sidebar).to.equal("Build");
				expect(resolved.reason).to.contain("no sidebar links the entity at all");
			}
		);
	});

	// The heirs get no exception from the map's rule. A sidebar that can show the entity beats a
	// shell that only inherited the module, so step 4 still runs before 3b. No shipped row
	// exercises this today, which is why it is asserted here rather than measured.
	it("lets a foreign link beat the default heir", () => {
		resolve({ ...code_only_world, route: ["List", "Deleted Document"] }, (resolved) => {
			expect(resolved.sidebar).to.equal("Setup");
			expect(resolved.reason).to.contain("is not listed by its own module's sidebar");
		});
	});

	// cold_entry_needs_recheck is broader than step 3's gate on purpose: it fires whenever the
	// module became readable, including when that module cannot show the entity, which is the case
	// the second pass exists for.
	it("fires the second pass for an entity its own module does not list", () => {
		cy.window().then((win) => {
			const frappe = win.frappe;
			const real_get_meta = frappe.get_meta;
			const real_sidebars = frappe.boot.module_sidebars;

			frappe.boot.module_sidebars = payload({ Setup: [], "HR Setup": ["Employee"] });
			frappe.get_meta = (name) => (name === "Employee" ? { module: "Setup" } : null);

			const sidebar = Object.create(win.frappe.ui.Sidebar.prototype);
			sidebar.pending_cold_entry = "List/Employee";
			try {
				expect(sidebar.cold_entry_needs_recheck(["List", "Employee"], "Employee")).to.be
					.true;
			} finally {
				frappe.get_meta = real_get_meta;
				frappe.boot.module_sidebars = real_sidebars;
			}
		});
	});

	// One order of steps, however you arrived. There used to be two: navigating jumped straight to
	// the first sidebar linking the entity, so the same document opened in different shells
	// depending on whether you clicked through to it or pasted its URL.
	context("navigating and arriving cold agree", () => {
		// HR lists Employee and owns it; Setup merely links it. Whoever is asking, HR wins.
		const world = {
			sidebars: { Stock: ["Item"], Selling: ["Customer"] },
			canonical: { Item: "Stock", Customer: "Selling" },
		};

		it("lets a shell show what it lists", () => {
			can_show(world, "Selling", ["List", "Customer"], true);
		});

		it("refuses a shell this user does not have", () => {
			can_show(world, "Not A Shell", ["List", "Item"], false);
		});

		it("refuses a route that names no entity", () => {
			can_show(world, "Stock", [], false);
		});
	});

	context("the shell on screen holds inside its app, and only inside it", () => {
		// The shape measured on a site with erpnext and hrms. Accounts is where you are; Job
		// Applicant belongs to HR, which hrms owns.
		const cross_app = {
			sidebars: {
				Accounts: { links: ["Journal Entry", "Sales Order"], app: "erpnext" },
				HR: { links: ["Job Applicant"], app: "hrms" },
			},
			canonical: {
				"Journal Entry": "Accounts",
				"Sales Order": "Accounts",
				"Job Applicant": "HR",
			},
		};

		it("keeps the shell for a route inside the same app", () => {
			can_show(cross_app, "Accounts", ["List", "Sales Order"], true);
		});

		it("gives up the shell for a route that belongs to another app", () => {
			can_show(cross_app, "Accounts", ["List", "Job Applicant"], false);
		});

		it("keeps a cross-app entity the shell curates a link to", () => {
			// Why the boundary is not simply "the entity's app wins": a sidebar that lists a
			// foreign entity has said it belongs here, and that outranks where it was authored.
			const curated = {
				...cross_app,
				sidebars: {
					...cross_app.sidebars,
					Accounts: {
						links: ["Journal Entry", "Sales Order", "Job Applicant"],
						app: "erpnext",
					},
				},
			};

			can_show(curated, "Accounts", ["List", "Job Applicant"], true);
		});

		it("keeps the shell when a companion app mounts on the same rail", () => {
			// india_payroll has no rail of its own; its entries live on hrms's. Both sides resolve
			// through the host, so there is no boundary to cross.
			const companion = {
				sidebars: {
					HR: { links: ["Job Applicant"], app: "hrms" },
					"India Payroll": { links: ["Salary Slip"], app: "india_payroll" },
				},
				canonical: { "Job Applicant": "HR", "Salary Slip": "India Payroll" },
				rail_hosts: { india_payroll: "hrms" },
			};

			can_show(companion, "HR", ["List", "Salary Slip"], true);
		});

		it("keeps the shell when the entity belongs to no app", () => {
			// A shell an app never placed answers null for its app, and null is never equal to
			// one, so an unplaced module neither holds a shell nor moves one.
			const unplaced = {
				sidebars: {
					Accounts: { links: ["Journal Entry"], app: "erpnext" },
					Widgets: { links: ["Widget"] },
				},
				canonical: { "Journal Entry": "Accounts", Widget: "Widgets" },
			};

			can_show(unplaced, "Accounts", ["List", "Widget"], true);
		});
	});

	context("which shell a URL should name", () => {
		// Stock lists Item and Selling does not, and both are erpnext's, so either may show it.
		const world = {
			sidebars: {
				Stock: { links: ["Item"], app: "erpnext" },
				Selling: { links: ["Customer"], app: "erpnext" },
				HR: { links: ["Job Applicant"], app: "hrms" },
			},
			canonical: { Item: "Stock", Customer: "Selling", "Job Applicant": "HR" },
		};
		const route = ["List", "Item"];

		it("takes the shell the URL names", () => {
			// It has to outrank the sidebar on screen, or going back to a URL naming one shell
			// while standing in another would rewrite the entry it just returned to.
			ask({ ...world, url_shell: "Selling", on_screen: "HR" }, (sidebar) => {
				expect(sidebar.shell_for_route(route)).to.equal("Selling");
			});
		});

		it("falls to the shell on screen when the URL names none", () => {
			ask({ ...world, url_shell: null, on_screen: "Selling" }, (sidebar) => {
				expect(sidebar.shell_for_route(route)).to.equal("Selling");
			});
		});

		it("ignores a URL naming a shell that cannot show the route", () => {
			ask({ ...world, url_shell: "HR", on_screen: null }, (sidebar) => {
				expect(sidebar.shell_for_route(route)).to.equal("Stock");
			});
		});

		it("ignores a shell on screen that cannot show the route", () => {
			ask({ ...world, url_shell: null, on_screen: "HR" }, (sidebar) => {
				expect(sidebar.shell_for_route(route)).to.equal("Stock");
			});
		});

		it("falls to where the entity opens when nothing holds", () => {
			ask({ ...world, url_shell: null, on_screen: null }, (sidebar) => {
				expect(sidebar.shell_for_route(route)).to.equal("Stock");
			});
		});
	});

	// `default_shell` used to work the landing shell out here, from the user's own default
	// workspace. It does not any more: the server decides, with the same map it builds the rest
	// of the payload from (`home_shell` in sidebar.py, tested in test_sidebar.py), and sends the
	// answer down as `boot.home_shell`. What is left on this side is that the desk reads it.
	context("the route that names nothing", () => {
		it("lands on the home shell the server worked out", () => {
			cy.window().then((win) => {
				const sidebar = win.frappe.app.sidebar;
				const real = win.frappe.boot.home_shell;
				// Neither the home the server sent nor the first shell, which is the fallback
				// below. A shell that is either of those would be returned by a `default_shell`
				// that ignored `home_shell` entirely, and this would pass without asking
				// anything.
				const shells = Object.keys(win.frappe.boot.module_sidebars);
				const other = shells.find((shell) => shell !== real && shell !== shells[0]);

				expect(other, "no third shell here, so this test proves nothing").to.be.a(
					"string"
				);

				try {
					win.frappe.boot.home_shell = other;
					expect(sidebar.default_shell()).to.equal(other);
				} finally {
					win.frappe.boot.home_shell = real;
				}
			});
		});

		it("falls to the first shell on a boot that carries no home", () => {
			// Only for a desk loaded before the server began sending one. Every boot since has a
			// home shell, so this is the last resort and not the rule -- and the first shell is
			// the same for everyone, so two people who hit it land together.
			cy.window().then((win) => {
				const sidebar = win.frappe.app.sidebar;
				const real = win.frappe.boot.home_shell;

				try {
					win.frappe.boot.home_shell = null;
					expect(sidebar.default_shell()).to.equal(
						Object.keys(win.frappe.boot.module_sidebars)[0]
					);
				} finally {
					win.frappe.boot.home_shell = real;
				}
			});
		});
	});
});
