frappe.ui.SidebarHeader = class SidebarHeader {
	constructor(sidebar, workspace_title) {
		this.sidebar = sidebar;
		this.sidebar_wrapper = $(this.sidebar.wrapper.find(".body-sidebar"));
		this.drop_down_expanded = false;
		this.workspace_title = workspace_title;

		this.make();
		this.setup_app_switcher();
		// this.create_app_data_map(); // @dokos
		//this.populate_apps_menu(); // @dokos
		this.set_hover();
		this.populate_apps_menu();
		this.setup_select_app();
	}

	make() {
		this.desktop_icon = this.get_desktop_icon();
		this.wrapper = $(
			frappe.render_template("sidebar_header", {
				workspace_title: this.workspace_title,
				icon: frappe.utils.icon(this.desktop_icon.icon, "lg"),
			})
		).prependTo(this.sidebar_wrapper);
		this.app_switcher_dropdown = $(".app-switcher-dropdown");
	}
	get_desktop_icon() {
		return frappe.boot.desktop_icons.filter((f) => f.label == this.workspace_title)[0];
	}
	setup_app_switcher() {
		if (this._setup) return; // @dokos
		this._setup = true; // @dokos

		this.app_switcher_menu = $(".app-switcher-menu");
		$(".app-switcher-dropdown").on("click", (e) => {
			this.toggle_app_menu();
			e.stopImmediatePropagation();
		});
	}
	toggle_app_menu() {
		this.toggle_active();
		this.app_switcher_menu.toggleClass("hidden");
	}
	create_app_data_map() {
		frappe.boot.app_data_map = {};
		frappe.boot.workspace_sidebar_app_map = {};
		for (var app of frappe.boot.app_data) {
			frappe.boot.app_data_map[app.app_name] = app;
			app.modules.map((module) => {
				frappe.boot.workspace_sidebar_app_map[frappe.router.slug(module)] = app.app_name;
			}); // @dokos
			if (app.workspaces?.length && app.display) {
				// @dokos
				this.add_app_item(app);
			}
		}
	}
	populate_apps_menu() {
		this.add_desktop();
		this.add_edit_sidebar();
		this.add_website_select();
		this.add_settings_select();
	}

	add_app_item(app) {
		$(`<div class="app-item" data-app-name="${app.app_name}"
			data-app-route="${app.app_route}">
			<a>
				<div class="sidebar-item-icon">
					${
						app.app_logo_icon
							? frappe.utils.icon(app.app_logo_icon)
							: `<img
							class="app-logo"
							src="${app.app_logo_url}"
							alt="${__("App Logo")}"
						>`
					}
				</div>
				<span class="app-item-title">${app.app_title}</span>
			</a>
		</div>`).appendTo(this.app_switcher_menu);
	}

	add_private_app() {
		let private_pages = frappe.boot.sidebar_pages.pages.filter((p) => !p.public); // @dokos
		if (private_pages.length === 0) return;

		const app = {
			app_name: "private",
			app_title: __("My Workspaces"),
			app_route: "/app/private",
			app_logo_url: "/assets/frappe/images/frappe-framework-logo.svg",
			workspaces: private_pages,
		};

		frappe.boot.app_data_map["private"] = app;
		$(`<div class="divider"></div>`).prependTo(this.app_switcher_menu);
		$(`<div class="app-item" data-app-name="${app.app_name}"
			data-app-route="${app.app_route}">
			<a>
				<div class="sidebar-item-icon">
					<img
						class="app-logo"
						src="${app.app_logo_url}"
						alt="${__("App Logo")}"
					>
				</div>
				<span class="app-item-title">${app.app_title}</span>
			</a>
		</div>`).prependTo(this.app_switcher_menu);
	}

	setup_select_app() {
		this.app_switcher_menu.on("click", ".app-item", (e) => {
			// @dokos
			let item = $(e.currentTarget); // @dokos
			let route = item.attr("data-app-route");
			this.app_switcher_menu.toggleClass("hidden");
			this.toggle_active();

			if (item.attr("data-app-name") == "desktop") {
				frappe.set_route("desktop");
				return;
			}
			if (item.attr("data-app-name") == "settings") {
				frappe.quick_edit("Workspace Settings");
				return;
			}
			if (item.attr("data-app-name") == "edit-sidebar") {
				frappe.set_route("Form", "Workspace Sidebar", this.workspace_title);
				return;
			}
			if (route.startsWith("/app/private")) {
				this.set_current_app("private");
				let ws = Object.values(frappe.workspace_map).find((ws) => ws.public === 0);
				route += "/" + frappe.router.slug(ws.name); // @dokos
				frappe.set_route(route);
			} else if (route.startsWith("/app")) {
				frappe.set_route(route);
				this.set_current_app(item.attr("data-app-name"));
			} else {
				// new page
				window.open(route);
			}
		});
	}
	// refactor them into one single function
	add_website_select() {
		this.add_app_item(
			{
				app_name: "website",
				app_title: __("Website"),
				app_route: "/",
				app_logo_url: "/assets/frappe/images/web.svg",
			},
			this.app_switcher_menu
		);
	}

	add_settings_select() {
		$(`<div class="divider"></div>`).appendTo(this.app_switcher_menu);
		this.add_app_item({
			app_name: "settings",
			app_title: __("Settings"),
			app_logo_url: "/assets/frappe/images/settings-gear.svg",
		});
	}
	add_edit_sidebar() {
		if (frappe.boot.workspaces.has_create_access) {
			this.add_app_item({
				app_name: "edit-sidebar",
				app_title: __("Edit Sidebar"),
				app_logo_icon: "edit",
			});
		}
	}
	add_desktop() {
		this.add_app_item({
			app_name: "desktop",
			app_title: __("Desktop"),
			app_logo_icon: "layout-grid",
		});
	}
	set_current_app(app) {
		if (!app) {
			console.warn("set_current_app: app not defined");
			return;
		}

		let app_data =
			frappe.boot.app_data_map[app] ||
			frappe.boot.app_data_map["frappe"] ||
			frappe.boot.app_data_map[Object.keys(frappe.boot.app_data_map)[0]] ||
			{}; // @dokos

		this.sidebar_wrapper
			.find(".app-switcher-dropdown .sidebar-item-icon img")
			.attr("src", app_data?.app_logo_url);
		this.sidebar_wrapper
			.find(".app-switcher-dropdown .sidebar-item-label")
			.html(app_data.app_title);

		frappe.frappe_toolbar.set_app_logo(app_data?.app_logo_url);

		if (frappe.current_app === app) return;
		frappe.current_app = app;

		// re-render the sidebar
		frappe.app.sidebar.make_sidebar();
	}

	set_hover() {
		const me = this;

		this.app_switcher_dropdown.on("mouseover", function () {
			if ($(this).hasClass("active-sidebar")) return;
			$(this).addClass("hover");

			if (!me.sidebar.sidebar_expanded) {
				$(this).removeClass("hover");
			}
		});

		this.app_switcher_dropdown.on("mouseleave", function () {
			$(this).removeClass("hover");
		});
	}

	toggle_active() {
		this.toggle_dropdown();
		this.app_switcher_dropdown.toggleClass("active-sidebar");
		if (!this.sidebar.sidebar_expanded) {
			this.app_switcher_dropdown.removeClass("active-sidebar");
		}
	}
	toggle_dropdown() {
		if (this.drop_down_expanded) {
			this.drop_down_expanded = false;
		} else {
			this.drop_down_expanded = true;
		}
	}
};
