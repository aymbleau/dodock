import "./sidebar_item";
import "./dock";

// A module's icon. The dock row wins over the Sidebar's `header_icon`, so the header matches the tile.
frappe.get_module_icon = function (module) {
	if (!module) return null;
	const rows = (frappe.boot.app_data || []).flatMap((app) => [
		...((frappe.boot.dock || {})[app.app_name] || []),
		...(app.dock || []),
	]);
	const row = rows.find((r) => r.link_type === "Sidebar" && r.link_to === module && r.icon);
	return row?.icon || frappe.boot.module_sidebars?.[module]?.header_icon || null;
};

// Route prefixes that name an entity of another kind. `dashboard-view` is itself a Page, so it is
// checked before page_info.
const ENTITY_VIEW_ROUTES = {
	"query-report": "Report",
	"dashboard-view": "Dashboard",
};

// Also named by the router, the workspace view and the arrangement editor; it matches
// `workspace.PRIVATE_MODULE` on the server.
frappe.provide("frappe.ui");
frappe.ui.PRIVATE_SHELL = "Private";

// How strongly an item's href claims `path` (0 means not at all). An item also claims the URLs
// under it, a workspace only its own. Matching filters beat length, and a longer href beats a
// shorter one.
function route_claim(raw_href, link_type, path, params) {
	const [href_path, query] = (raw_href || "").split("?");
	const href = strip_trailing_slash(decodeURIComponent(href_path.split("#")[0]));

	// A root href strips to "", which would claim every page.
	if (!href) return 0;

	const exact = path === href;
	const under = path.startsWith(href + "/");
	if (!exact && !(under && link_type !== "Workspace")) return 0;

	let filtered = false;
	if (query) {
		for (const [key, value] of new URLSearchParams(query)) {
			if (String(params[key]) !== String(value)) return 0;
		}
		filtered = true;
	}

	return (filtered ? 1e6 : 0) + href.length * 2 + (exact ? 1 : 0);
}

function strip_trailing_slash(path) {
	return path.replace(/\/$/, "");
}

frappe.ui.Sidebar = class Sidebar {
	constructor() {
		if (!frappe.boot.setup_complete) {
			return;
		}
		this.make_dom();
		this.all_sidebar_items = frappe.boot.module_sidebars;
		this.$items = [];
		this.fields_for_dialog = [];
		this.sidebar_items = [];
		this.$items_container = this.wrapper.find(".sidebar-items");
		this.$standard_items_sections = this.wrapper.find(".body-sidebar");
		this.$sidebar = this.wrapper.find(".body-sidebar");
		this.items = [];
		this.cards = [];
		this.setup_events();
		this.standard_items_setup = false;
	}

	load_sidebar_data() {
		try {
			this.add_standard_items();
			this.sidebar_data = frappe.boot.module_sidebars[this.current_module];
			this.sidebar_items = this.sidebar_data.items;
			this.all_sidebar_items = frappe.boot.module_sidebars;
			this.nest_section_items();
		} catch (e) {
			console.log(e);
		}
	}
	choose_app_name() {
		if (frappe.boot.app_name_style === "Default") return;

		for (const app of frappe.boot.app_data) {
			if (
				app.workspaces.includes(this.sidebar_title) ||
				(frappe.boot.workspace_sidebar_item[this.workspace_title] &&
					app.app_name == frappe.boot.workspace_sidebar_item[this.workspace_title].app)
			) {
				this.header_subtitle = app.app_title;
				frappe.current_app = app;
				this.app_logo_url = app.app_logo_url;
				return;
			} else {
				let app_name = frappe.boot.module_app[this.workspace_title];
				if (app_name) {
					let app_title = frappe.boot.app_data.find((f) => {
						return f.app_name == app_name;
					}).app_title;
					this.header_subtitle = app_title;
				} else {
					this.header_subtitle = frappe.session.user;
				}
			}
		}

		const icon = frappe.boot.desktop_icons.find((i) => i.label === this.sidebar_title);
		if (icon) {
			this.header_subtitle = icon.parent_icon;
		}

		if (this.sidebar_title == "My Workspaces") {
			this.header_subtitle = frappe.session.user;
		}
	}

	setup_promotional_banners() {
		if (
			frappe.defaults.is_enabled("disable_product_suggestion") ||
			!frappe.user.has_role("System Manager")
		)
			return;

		let module = this.all_sidebar_items?.[this.current_module]?.["module"] || "";
		if (!module) return;

		this.$promotional_banners = this.wrapper.find(".promotional-banners");
		this.$promotional_banners.empty();
		this.promotional_banners = [];
		this.get_crm_banner(module);
		this.get_helpdesk_banner(module);

		this.render_promotional_banners();
	}

	get_crm_banner(module) {
		if (module != "CRM") return;

		const icon =
			$(`<svg width="16" height="16" viewBox="0 0 28 28" fill="none" xmlns="http://www.w3.org/2000/svg">
<path d="M0 11.2C0 7.27963 0 5.31945 0.762954 3.82207C1.43407 2.50493 2.50493 1.43407 3.82207 0.762954C5.31945 0 7.27963 0 11.2 0H16.8C20.7204 0 22.6806 0 24.1779 0.762954C25.4951 1.43407 26.5659 2.50493 27.237 3.82207C28 5.31945 28 7.27963 28 11.2V16.8C28 20.7204 28 22.6806 27.237 24.1779C26.5659 25.4951 25.4951 26.5659 24.1779 27.237C22.6806 28 20.7204 28 16.8 28H11.2C7.27963 28 5.31945 28 3.82207 27.237C2.50493 26.5659 1.43407 25.4951 0.762954 24.1779C0 22.6806 0 20.7204 0 16.8V11.2Z" fill="#DB4EE0"/>
<path d="M5.02441 6.58252V9.09486H20.4627V10.9791L15.0135 16.3806V19.3201H12.9676V16.3806C12.9676 16.3806 9.78529 13.1774 8.62962 12.0469H5.03698L10.0156 17.0087C10.3045 17.2851 10.4678 17.6745 10.4678 18.0765V21.041L17.5259 21.0661V18.0765C17.5259 17.6745 17.6892 17.2851 17.9781 17.0087L22.9751 12.0343V6.58252H5.02441Z" fill="#F1FCFF"/>
</svg>
`);

		// if CRM is installed on the site, link to the route configured via add_to_apps_screen
		const installed_app = (frappe.boot.apps_data.apps || []).find((app) => app.name === "crm");
		if (installed_app && installed_app.route) {
			const title = __("Switch to CRM");
			const message = __("Open Frappe CRM");
			this.promotional_banners.push({
				title,
				message,
				link: installed_app.route,
				icon,
				is_internal: true,
			});
			return;
		}

		const title = __("Switch to Frappe CRM");
		const message = __(
			"Sales without complexity, lock-in and per-user costs. Try it for free!"
		);
		const link =
			"https://frappe.io/crm?utm_source=crm-sidebar&utm_medium=sidebar&utm_campaign=frappe-ad";

		this.promotional_banners.push({ title, message, link, icon });
	}

	get_helpdesk_banner(module) {
		if (module != "Support") return;

		const icon =
			$(`<svg width="16" height="16" viewBox="0 0 28 28" fill="none" xmlns="http://www.w3.org/2000/svg">
<path d="M0 11.2C0 7.27963 0 5.31945 0.762954 3.82207C1.43407 2.50493 2.50493 1.43407 3.82207 0.762954C5.31945 0 7.27963 0 11.2 0H16.8C20.7204 0 22.6806 0 24.1779 0.762954C25.4951 1.43407 26.5659 2.50493 27.237 3.82207C28 5.31945 28 7.27963 28 11.2V16.8C28 20.7204 28 22.6806 27.237 24.1779C26.5659 25.4951 25.4951 26.5659 24.1779 27.237C22.6806 28 20.7204 28 16.8 28H11.2C7.27963 28 5.31945 28 3.82207 27.237C2.50493 26.5659 1.43407 25.4951 0.762954 24.1779C0 22.6806 0 20.7204 0 16.8V11.2Z" fill="#7D42FB"/>
<path d="M22.7237 12.1723V6.65771H5.26367V9.17005H20.2239V11.5568C19.2189 11.8457 18.4904 12.7753 18.4904 13.8681C18.4904 14.961 19.2189 15.878 20.2239 16.1669V18.5536H7.77601V11.9964H5.26367V21.066H22.7362V15.5514L21.2414 14.4836V13.2526L22.7362 12.1849L22.7237 12.1723Z" fill="#EDF7FF"/>
</svg>
`);

		// if Helpdesk is installed on the site, link to the route configured via add_to_apps_screen
		const installed_app = (frappe.boot.apps_data.apps || []).find(
			(app) => app.name === "helpdesk"
		);
		if (installed_app && installed_app.route) {
			const title = __("Switch to Helpdesk");
			const message = __("Open Frappe Helpdesk");
			this.promotional_banners.push({
				title,
				message,
				link: installed_app.route,
				icon,
				is_internal: true,
			});
			return;
		}

		const title = __("Switch to Helpdesk");
		const message = __(
			"Support without complexity, lock-in and per-user costs. Try it for free!"
		);
		const link =
			"https://frappe.io/helpdesk?utm_source=support-sidebar&utm_medium=sidebar&utm_campaign=frappe-ad";

		this.promotional_banners.push({ title, message, link, icon });
	}

	render_promotional_banners() {
		let me = this;

		if (this.promotional_banners.length === 0) {
			this.$promotional_banners.hide();
			return;
		}

		this.$promotional_banners.show();

		this.promotional_banners.forEach((banner) => {
			const target = banner.is_internal ? "" : ` target="_blank"`;
			let banner_html = $(`
				<a class="promotional-banner px-2"${target} title="${banner.message}">
					<span class="promotional-banner-title">${banner.title}</span>
				</a>
			`);

			// Set href via .attr() rather than template interpolation: banner.link can be
			// a server-derived route (apps_data), so interpolating it risks attribute
			// breakout / javascript: injection.
			banner_html.attr("href", banner.link);
			banner_html.prepend(banner.icon);
			me.$promotional_banners.append(banner_html);
		});
	}

	remove_onboarding_wrapper() {
		this.$onboarding.empty();
		this.wrapper.find(".onboarding-sidebar").removeClass("hidden");

		if (!this.sidebar_data?.module_onboarding) {
			this.wrapper.find(".onboarding-sidebar").addClass("hidden");
		}
	}

	setup_onboarding() {
		let me = this;
		this.$onboarding = this.wrapper.find(".user-onboarding");

		if (!this.sidebar_data || !this.sidebar_data.module_onboarding) {
			this.remove_onboarding_wrapper();
			return;
		}

		let module_name = this.sidebar_data.module_onboarding;

		if (this?.onboarding_widget[module_name]) {
			return;
		}

		this.remove_onboarding_wrapper();
		if (module_name && !frappe.is_mobile()) {
			if (
				this?.onboarding_widget[module_name] &&
				this.onboarding_widget[module_name].hide_panel
			) {
				return;
			}

			return frappe
				.call({
					method: "frappe.desk.desktop.get_onboarding_data",
					args: {
						// send sorted min requirements to increase chance of cache hit
						module: module_name,
					},
					type: "GET",
				})
				.then((data) => {
					if (data.message?.length > 0) {
						let onboarding_data = data.message[0];
						me.onboarding_widget = {};
						me.onboarding_widget[module_name] = new frappe.ui.UserOnboarding({
							title: onboarding_data.title,
							steps: onboarding_data.items,
							wrapper: me.$onboarding,
							header_icon: me.sidebar_header.header_icon,
						});
					} else {
						this.wrapper.find(".onboarding-sidebar").addClass("hidden");
					}
				});
		} else {
			this.wrapper.find(".onboarding-sidebar").addClass("hidden");
		}
	}

	find_nested_items() {
		const me = this;
		let currentSection = null;
		const updated_items = [];

		this.sidebar_items.forEach((item) => {
			item.nested_items = [];

			if (item.type === "Section Break") {
				currentSection = item;
				updated_items.push(item);
			} else if (currentSection && item.child) {
				item.parent = currentSection;
				currentSection.nested_items.push(item);
			} else {
				updated_items.push(item);
			}
		});
		this.sidebar_items = updated_items;
	}
	setup(current_module) {
		$(document).trigger("sidebar_setup", { sidebar: this });
		this.current_module = current_module;

		this.load_sidebar_data();
		this.$sidebar.attr("data-title", this.current_module);
		this.refresh_header();
		this.make_sidebar();
		this.add_sidebar_cards();
		this.setup_promotional_banners();
		this.setup_onboarding();

		this.wrapper.find(".onboarding-sidebar").click(() => {
			if (this.sidebar_data?.module_onboarding) {
				delete this.onboarding_widget[this.sidebar_data.module_onboarding];
			}

			this.setup_onboarding();
		});
		this.store_last_show_sidebar_for_item();
	}
	add_card(card) {
		if (this.cards && this.cards.find((i) => i.title === card.title)) return;
		card.parent = this.wrapper.find(".body-sidebar-cards");
		delete card.styles;
		this.cards.push(card);
	}
	add_sidebar_cards() {
		this.wrapper.find(".body-sidebar-cards").html("");
		this.cards.forEach((card) => {
			let card_obj = new frappe.ui.Card(card);
			card.obj = card_obj;
		});
	}

	setup_events() {
		const me = this;
		this.setup_reload();
		frappe.router.on("change", function (router) {
			if (frappe.route_options && frappe.route_options.sidebar) {
				frappe.app.sidebar.setup(frappe.route_options.sidebar);
				frappe.route_options = null;
			} else {
				frappe.app.sidebar.set_workspace_sidebar(router);
			}
		});

		frappe.ui.keys.add_shortcut({
			shortcut: "ctrl+/",
			action: () => me.toggle_width(),
			description: __("Toggle sidebar"),
		});
	}

	// Fired on page-change / form-refresh. Handles visibility, then runs the
	// same resolver as the router so every navigation event picks a sidebar.
	// set_workspace_sidebar is idempotent, so re-running it here is a no-op
	// unless the route actually warrants a different sidebar.
	refresh() {
		if (!frappe.container.page.page) return;
		if (frappe.container.page.page.hide_sidebar) {
			this.wrapper.hide();
			return;
		}
		this.wrapper.show();
		this.set_workspace_sidebar();
	}
	toggle(hide) {
		if (hide) {
			this.wrapper.hide();
		} else {
			this.wrapper.show();
		}
		this.dock.refresh();
	}

	refresh() {
		this.apply_page_visibility();
		if (!this.page_allows_sidebar() && !this.page_allows_dock()) return;
		// Again, now that the routed doctype's meta has loaded.
		this.set_workspace_sidebar();
		this.refresh_header();
		this.refresh_dock();
	}

	// Both shells start hidden and are shown only once the page on screen allows them.

	current_page() {
		return frappe.container && frappe.container.page && frappe.container.page.page;
	}

	// Below md the panel is a drawer the navbar opens, so there `hide_sidebar` only closes it.
	page_allows_sidebar() {
		const page = this.current_page();
		if (!page) return false;
		return !page.hide_sidebar || this.panel_can_close();
	}

	// Only a drawer (below md) closes; on a desktop the panel folds instead.
	panel_can_close() {
		return frappe.is_mobile();
	}

	page_allows_dock() {
		const page = this.current_page();
		return !!page && !page.hide_dock;
	}

	// The only place that turns either shell on.
	apply_page_visibility() {
		if (!this.wrapper) return;
		const page = this.current_page();

		const allowed = this.page_allows_sidebar();
		// A drawer stays in the document for the navbar, so a page that hides the sidebar closes
		// it instead.
		if (allowed && page && page.hide_sidebar && this.sidebar_expanded) this.close();

		this.wrapper.toggle(allowed);
		this.refresh_dock();
	}

	toggle(hide) {
		if (!this.wrapper) return;
		this.wrapper.toggle(!hide);
		this.refresh_dock();
	}
	make_dom() {
		this.load_expanded_state();
		const hidden = !this.sidebar_expanded && this.hides_when_collapsed();
		this.wrapper = $(
			frappe.render_template("sidebar", {
				expanded: this.sidebar_expanded,
				avatar: frappe.avatar(frappe.session.user, "avatar-medium-2"),
				navbar_settings: frappe.boot.navbar_settings,
			})
		)
			.toggleClass("sidebar-hidden", hidden)
			// Hidden until a page allows it, so a page that hides the sidebar never flashes it.
			.hide()
			.prependTo("body");
		this.$sidebar = this.wrapper.find(".sidebar-items");

		this.wrapper.find(".body-sidebar .sidebar-resize-handle").on("click", () => {
			this.toggle_width();
		});

		this.wrapper.find(".body-sidebar .collapse-sidebar-link").on("click", () => {
			this.toggle_width();
		});

		this.wrapper.find(".overlay").on("click", () => {
			this.close();
		});
		this.wrapper.find(".sidebar-collapse-arrow").on("click", () => this.toggle_width());
		// A drawer covers the page it just opened, so close it. Rows that only toggle a group have
		// no href.
		this.wrapper.on("click", ".body-sidebar a.item-anchor[href]", () => {
			if (this.panel_can_close()) this.close();
		});
		this.setup_click_away();
		this.setup_user_menu();
	}

	setup_user_menu() {
		this.create_user_menu({
			parent: this.wrapper.find(".dropdown-navbar-user"),
			button: this.wrapper.find(".sidebar-user-button"),
		});
	}

	// The user menu, shared by the sidebar's user button and the dock's avatar.
	create_user_menu({ parent, button, side = "top", align = "start" }) {
		const me = this;
		const $btn = button;
		const $container = parent;

		new frappe.ui.Dropdown({
			trigger: $container,
			side,
			align,
			options: [
				{
					group: "",
					options: [
						{
							name: "my-space",
							label: __("My Space"),
							icon: "user",
							href: "/desk/private",
							condition: () => !!frappe.boot.desk_settings.show_my_space,
						},
						{
							name: "settings",
							label: __("Settings"),
							icon: "settings",
							onclick: function () {
								// Not in the desk bundle, so it is loaded on click.
								frappe
									.require("user_settings_dialog.bundle.js")
									.then(() => frappe.ui.show_user_settings("profile"))
									.catch((e) => {
										console.error(
											"Sidebar: failed to load user_settings_dialog.bundle.js",
											e
										);
										frappe.ui.toast({
											message: __(
												"Could not open Settings. Please refresh the page."
											),
											type: "error",
										});
									});
							},
						},
						{
							name: "workspace-selector",
							label: __("Manage Dock"),
							icon: "monitor",
							// A module in no app has no dock to arrange.
							condition: () => !!me.get_sidebar_app(),
							onclick: function () {
								// Not in the desk bundle, so it is loaded on click.
								frappe
									.require("arrangement_editor.bundle.js")
									.then(() => new frappe.ui.DockManager())
									.catch((e) => {
										console.error(
											"Sidebar: failed to load arrangement_editor.bundle.js",
											e
										);
										frappe.ui.toast({
											message: __(
												"Could not open the dock manager. Please refresh the page."
											),
											type: "error",
										});
									});
							},
						},
						{
							name: "reload",
							label: __("Reload"),
							icon: "rotate-ccw",
							onclick: function () {
								frappe.ui.toolbar.clear_cache();
							},
						},
					],
				},
				{
					group: "",
					options: [
						{
							name: "logout",
							label: __("Logout"),
							icon: "log-out",
							onclick: function () {
								frappe.app.logout();
							},
						},
					],
				},
			],
			on_open: () => $btn.addClass("user-menu-active"),
			on_close: () => $btn.removeClass("user-menu-active"),
		});
	}

	highlight_active_item() {
		if (this.find_active_item()) {
			this.active_item.addClass("active-sidebar");
			this.expand_parent_section();
		}
	}

	expand_parent_section() {
		if (!this.active_item) return;
		let active_section;
		$(".section-item").each((index, element) => {
			if (element.contains(this.active_item.get(0))) {
				active_section = element.dataset.id;
			}
		});

		if (active_section) {
			let section = this.get_item(active_section);
			if (section) {
				if (this.sidebar_expanded && section.collapsed) {
					section.open();
				}
			}
		}
	}

	get_item(name) {
		for (let item of this.items) {
			if (item.item.label === name) {
				return item;
			}
		}
	}

	// Sets `active_item` to the item with the strongest `route_claim` on the current URL.
	find_active_item() {
		const path = strip_trailing_slash(decodeURIComponent(window.location.pathname));
		const params = Object.assign(
			{},
			Object.fromEntries(new URLSearchParams(window.location.search)),
			frappe.route_options || {}
		);

		let best = null;
		let best_claim = 0;
		$(".item-anchor[href]").each(function () {
			const claim = route_claim(
				this.getAttribute("href"),
				this.dataset.linkType,
				path,
				params
			);
			if (claim > best_claim) {
				best = $(this).parent();
				best_claim = claim;
			}
		});

		// Cleared either way, so an item never stays lit on a page it does not list.
		if (this.active_item) this.active_item.removeClass("active-sidebar");
		this.active_item = best;
		return !!best;
	}

	restore_expanded_state() {
		this.load_expanded_state();
		if (this.sidebar_items.length === 0) {
			this.sidebar_expanded = true;
		}

		this.apply_expanded_state();
	}

	// A drawer starts shut; on a desktop the viewer's last choice is kept in this browser.
	load_expanded_state() {
		this.sidebar_expanded = !this.panel_can_close() && !this.saved_collapsed_state();
	}

	// Storage can be missing or refuse, and then the panel opens whole.
	saved_collapsed_state() {
		try {
			return localStorage.getItem("desk-sidebar-collapsed") === "1";
		} catch {
			return false;
		}
	}

	save_collapsed_state(collapsed) {
		if (this.panel_can_close()) return;
		try {
			localStorage.setItem("desk-sidebar-collapsed", collapsed ? "1" : "0");
		} catch {
			// nothing to keep it in; it lasts until the next reload
		}
	}

	empty() {
		if (this.wrapper.find(".sidebar-items")[0]) {
			this.wrapper.find(".sidebar-items").html("");
		}
	}
	make_sidebar() {
		this.empty();
		this.wrapper.find(".collapse-sidebar-link").removeClass("hidden");
		if (this.editor.edit_mode) {
			this.create_sidebar(this.editor.new_sidebar_items);
		} else {
			this.create_sidebar(this.workspace_sidebar_items);
		}

		// Scroll sidebar to selected page if it is not in viewport.
		this.wrapper.find(".selected").length &&
			!frappe.dom.is_element_in_viewport(this.wrapper.find(".selected")) &&
			this.wrapper.find(".selected")[0].scrollIntoView();

		this.highlight_active_item();
		this.restore_expanded_state();
	}
	create_sidebar(items) {
		this.empty();
		if (items && items.length > 0) {
			items.forEach((w) => {
				this.add_item(this.$items_container, w);
			});
		} else {
			let no_items_message = $(
				"<div class='flex' style='padding: 30px'> No Sidebar Items </div>"
			);
			this.wrapper.find(".sidebar-items").append(no_items_message);
			this.wrapper.find(".collapse-sidebar-link").addClass("hidden");
		}
	}
	// Search, notifications and background tasks, as rows in a band under the header.
	add_standard_items(items) {
		if (this.standard_items_setup) return;
		this.standard_items = [];
		this.standard_items.push({
			label: __("Search"),
			icon: "search",
			standard: true,
			type: "Button",
			// page.js opens the search modal from this class.
			class: "navbar-modal-search-mobile",
			condition: () => !!frappe.boot.desk_settings.search_bar,
		});
		this.standard_items.push({
			label: __("Notification"),
			icon: "bell",
			standard: true,
			type: "Button",
			class: "sidebar-notification hidden",
			suffix: "<span class='sidebar-notification-count hidden' aria-live='polite'></span>",
			onClick: () => {
				const $dropdown = this.wrapper.find(".dropdown-notifications");
				$dropdown.toggleClass("hidden");
				if (!$dropdown.hasClass("hidden")) {
					$dropdown.trigger("show.bs.dropdown");
				}
				if (frappe.is_mobile()) {
					this.wrapper.removeClass("expanded");
				}
			},
		});
		this.$standard_items_band = this.wrapper.find(".standard-items-band");
		this.standard_items.forEach((w) => {
			if (w.condition && !w.condition()) return;
			this.add_item(this.$standard_items_band, w);
		});
		this.setup_notifications();
		this.standard_items_setup = true;
	}
	setup_awesomebar() {
		if (frappe.boot.desk_settings.search_bar) {
			let awesome_bar = new frappe.search.AwesomeBar();
			awesome_bar.setup("#navbar-modal-search");

			frappe.search.utils.make_function_searchable(
				frappe.utils.generate_tracking_url,
				__("Generate Tracking URL")
			);
			if (frappe.model.can_read("RQ Job")) {
				frappe.search.utils.make_function_searchable(function () {
					frappe.set_route("List", "RQ Job");
				}, __("Background Jobs"));
			}
		}
	}
	setup_notifications() {
		if (frappe.boot.desk_settings.notifications && frappe.session.user !== "Guest") {
			this.notifications = new frappe.ui.Notifications();
		}
	}
	add_item(container, item) {
		this.items.push(
			this.make_sidebar_item({
				container: container,
				item: item,
			})
		);
	}
	make_sidebar_item(opts) {
		let class_name = `Type${frappe.utils.to_title_case(opts.item.type).replace(/ /g, "")}`;

		return new frappe.ui.sidebar_item[class_name](opts);
	}
	update_item(item, index) {}

	remove_item(item, index) {}

	// Close the drawer on a click anywhere but the sidebar, the dock or the page's own toggle.
	setup_click_away() {
		$(document)
			// Rebuilt on some navigations, so drop the old handler instead of stacking another.
			.off(".sidebar-click-away")
			.on("click.sidebar-click-away", (e) => {
				if (!this.sidebar_expanded || !this.panel_can_close()) return;
				// Panels mount beside the sidebar but still belong to it.
				if (
					$(e.target).closest(
						".body-sidebar, .dock, .sidebar-toggle-btn, .sidebar-panel, .sidebar-collapse-arrow"
					).length
				)
					return;
				this.close();
			});
	}

	toggle_width() {
		if (!this.sidebar_expanded) {
			this.open();
		} else {
			this.close();
		}
	}

	expand_sidebar() {
		const is_rtl = frappe.utils.is_rtl();
		if (this.sidebar_expanded) {
			this.wrapper.addClass("expanded");
			$('[data-toggle="tooltip"]').tooltip("dispose");
			this.wrapper.find(".avatar-name-email").show();
			this.wrapper.find(".onboarding-sidebar span").show();
			this.wrapper.find(".promotional-banner-title").show();
		} else {
			this.wrapper.removeClass("expanded");
			$('[data-toggle="tooltip"]').tooltip({
				boundary: "window",
				container: "body",
				trigger: "hover",
			});
			this.wrapper.find(".avatar-name-email").hide();
			this.wrapper.find(".onboarding-sidebar span").hide();
			this.wrapper.find(".promotional-banner-title").hide();
		}

		localStorage.setItem("sidebar-expanded", this.sidebar_expanded);
		const chevron_icon = this.sidebar_expanded
			? is_rtl
				? "chevron-right"
				: "chevron-left"
			: is_rtl
			? "chevron-left"
			: "chevron-right";
		this.wrapper
			.find(".body-sidebar .collapse-sidebar-link")
			.find("use")
			.attr("href", `#icon-${chevron_icon}`);
		this.sidebar_header.toggle_width(this.sidebar_expanded);
		$(document).trigger("sidebar-expand", {
			sidebar_expand: !rail,
		});
	}

	// In the rail, each row's label becomes its tooltip and accessible name.
	label_rail_rows() {
		const collapsed = !this.wrapper.hasClass("expanded");
		const arrow = this.sidebar_expanded ? __("Collapse sidebar") : __("Expand sidebar");
		this.wrapper.find(".sidebar-collapse-arrow").attr({ title: arrow, "aria-label": arrow });

		this.wrapper.find(".body-sidebar .item-anchor").each((_, anchor) => {
			const label = $(anchor).find(".sidebar-item-label").first().text().trim();
			if (collapsed && label) {
				anchor.setAttribute("title", label);
				anchor.setAttribute("aria-label", label);
			} else {
				anchor.removeAttribute("title");
				anchor.removeAttribute("aria-label");
			}
		});
	}

	close() {
		this.sidebar_expanded = false;
		this.save_collapsed_state(true);

		this.apply_expanded_state();
		if (frappe.is_mobile()) frappe.app.sidebar.prevent_scroll();
	}
	open() {
		this.sidebar_expanded = true;
		this.save_collapsed_state(false);
		this.apply_expanded_state();
		this.highlight_active_item();
	}

	set_height() {
		$(".body-sidebar").css("height", window.innerHeight + "px");
		$(".overlay").css("height", window.innerHeight + "px");
		document.body.style.overflow = "hidden";
	}

	prevent_scroll() {
		let main_section = $(".main-section");
		if (this.sidebar_expanded) {
			main_section.css("overflow", "hidden");
		} else {
			main_section.css("overflow", "");
		}
	}

	// Pick the sidebar for the route (see shell_for_route). highlight_active_item lights the row.
	set_workspace_sidebar() {
		try {
			const route = frappe.get_route();
			let target;

			if (route.length === 2 && frappe.boot.workspace_sidebar_item[route[1].toLowerCase()]) {
				// route points directly at a workspace, e.g. List/<Workspace>
				target = route[1];
			} else {
				const entity = this.entity_from_route(route);
				const module = router?.meta?.module;
				target = this.resolve_sidebar(entity, module);
			}

			// only rebuild when the target differs from the current sidebar, so
			// this stays a cheap no-op when re-run by page-change / form-refresh
			if (target && target !== this.sidebar_title) {
				frappe.app.sidebar.setup(target);
			}
		} catch (e) {
			console.error(e);
		}

		this.set_active_workspace_item();
	}

	entity_from_route(route) {
		switch (route.length) {
			case 1:
				return route[0];
			case 3:
				return route[0] === "Workspaces" && route[1] === "private" ? route[2] : route[1];
			case 2:
				// view-type routes like ["List", "Customer"] or
				// ["query-report", "Balance Sheet"] -> entity is the second element
				return route[1];
			default:
				return route[1];
		}
	}

	// Pick which workspace sidebar to show for the current route.
	// Returns a workspace title (or null). Rules are ordered by priority:
	// the first one that yields a sidebar wins.
	resolve_sidebar(entity, module) {
		let candidates = this.get_workspace_sidebars(entity);
		this.preferred_sidebars = candidates;

		const remembered = JSON.parse(localStorage.getItem("sidebar_item_map") || "{}");

		let sidebar_name = null;

		if (this.sidebar_title && candidates.includes(this.sidebar_title)) {
			// 1. current sidebar already links to this entity -> keep it
			sidebar_name = this.sidebar_title;
		} else if (remembered[entity]?.length) {
			// 2. previously remembered choice for this entity
			sidebar_name = remembered[entity][0];
		} else {
			// 3. narrow candidates to the active app
			if (module) {
				candidates = this.filter_sidebars_from_app(
					candidates,
					frappe.boot.module_app[module.toLowerCase().replace(/[ -]/g, "_")]
				);
			}

			// 4. resolve by what is left
			if (candidates.length === 1) {
				sidebar_name = candidates[0];
			} else if (candidates.length > 1) {
				sidebar_name = candidates.find((c) => c.toLowerCase() === module?.toLowerCase());
			} else if (module) {
				sidebar_name = this.resolve_module_sidebar(module);
			}
		}
		if (!sidebar_name && candidates.length > 0) {
			sidebar_name = candidates[0];
		}
		return sidebar_name;
	}
	filter_sidebars_from_app(sidebars, app) {
		let filter_sidebars = [];
		sidebars.forEach((sidebar) => {
			const config = frappe.boot.workspace_sidebar_item[sidebar.toLowerCase()];
			if (config && config.app === app && !filter_sidebars.includes(sidebar)) {
				filter_sidebars.push(sidebar);
			}
		});
		return filter_sidebars;
	}
	// Public entry point used by page/report views to switch the sidebar
	// to the one for a module. Resolution itself lives in resolve_module_sidebar.
	show_sidebar_for_module(module) {
		if (this.sidebar_title && this.preferred_sidebars.includes(this.sidebar_title)) {
			this.set_active_workspace_item();
			return;
		}
		const target = this.resolve_module_sidebar(module);
		if (target) frappe.app.sidebar.setup(target);
	}
	resolve_module_sidebar(module) {
		return frappe.boot.workspace_sidebar_item[module.toLowerCase()] ? module : null;
	}

	// A workspace row is active only on that workspace, a shell row while its shell shows, a URL
	// row never.
	is_active_entry(entry) {
		if (!entry) return false;
		if (entry.link_type === "URL") return false;
		if (entry.link_type === "Workspace") {
			const route = frappe.get_route();
			return route[0] === "Workspaces" && route[route.length - 1] === entry.link_to;
		}
		return !!entry.module && entry.module === this.current_module;
	}
	// Debug helper: call `frappe.app.sidebar.explain()` from the console.
	explain(route = frappe.get_route()) {
		const info = {
			current_sidebar: this.current_module,
			route,
			shell_in_url: frappe.router.current_shell,
			canonical: this.canonical_shell_for(route),
			resolved: this.shell_for_route(route),
		};
		info.reason = !info.resolved
			? "the route names no entity, so nothing decides a shell"
			: info.resolved === info.shell_in_url
			? `the URL names "${info.shell_in_url}" and it can show this route`
			: info.resolved === this.current_module
			? `the sidebar on screen, "${this.current_module}", can show this route`
			: `nothing held, so the route opens where it belongs: "${info.canonical}"`;

		console.info("[sidebar] why:", info);
		return info;
	}

	// The kind of entity a route names; the inverse of sidebar_item.get_route(). Names repeat
	// across kinds.
	link_type_from_route(route) {
		const view = ENTITY_VIEW_ROUTES[route[0]];
		if (view && route.length > 1) return view;
		if (route[0] && frappe.boot.page_info?.[route[0]]) return "Page";
		return "DocType";
	}

	// Whether `shell`'s sidebar links to this workspace.
	shell_lists_workspace(shell, name) {
		if (!shell || !name) return false;

		return this.get_modules_linking(name, "Workspace").includes(shell);
	}

	module_for_workspace(name) {
		if (!name) return null;
		const entry = Object.values(frappe.boot.module_sidebars || {}).find((sidebar) =>
			(sidebar.workspaces || []).includes(name)
		);
		return entry ? entry.name : null;
	}

	entity_from_route(route) {
		// Before page_info: `dashboard-view` is itself a Page and would shadow the dashboard.
		if (ENTITY_VIEW_ROUTES[route[0]] && route.length > 1) return route[1];
		if (route[0] && frappe.boot.page_info?.[route[0]]) return route[0];
		switch (route.length) {
			case 1:
				return route[0];
			case 3:
				return route[0] === "Workspaces" && route[1] === "private" ? route[2] : route[1];
			case 2:
				// For view routes such as ["List", "Customer"], the entity is the second element.
				return route[1];
			default:
				return route[1];
		}
	}

	// Every module whose sidebar links `link_to`, across apps. Pass `link_type` when a name
	// repeats across kinds.
	get_modules_linking(link_to, link_type = null) {
		let modules = [];
		Object.entries(frappe.boot.module_sidebars || {}).forEach(([module, sidebar]) => {
			const lists = (sidebar.items || []).some(
				(item) => item.link_to === link_to && (!link_type || item.link_type === link_type)
			);
			if (lists) modules.push(module);
		});

		// The owning module goes first.
		const owner = this.module_for_entity(link_to);
		if (owner && modules.includes(owner)) {
			modules = [owner, ...modules.filter((m) => m !== owner)];
		}
		return modules;
	}

	// The module that owns an entity (`bootinfo.entity_module`), or undefined.
	module_for_entity(link_to) {
		const map = frappe.boot.entity_module || {};
		return link_to ? map[link_to] : undefined;
	}
	setup_reload() {
		const me = this;
		this.item_sidebar_map = {};
		$(window).on("beforeunload", function () {
			me.store_last_show_sidebar_for_item();
		});
	}
	store_last_show_sidebar_for_item() {
		const me = this;
		if (frappe.app.sidebar.active_item) {
			let active_item = frappe.app.sidebar.active_item.parent().data("id");
			if (!me.item_sidebar_map[active_item]) {
				me.item_sidebar_map[active_item] = [];
			}
			me.item_sidebar_map[active_item].push(me.sidebar_title);
			localStorage.setItem("sidebar_item_map", JSON.stringify(me.item_sidebar_map));
		}
	}
};
