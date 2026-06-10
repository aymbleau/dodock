frappe.ui.SidebarHeader = class SidebarHeader {
	constructor(sidebar) {
		this.sidebar = sidebar;
		this.sidebar_wrapper = $(".body-sidebar");
		this.drop_down_expanded = false;
		this.title = this.sidebar.sidebar_title;
		const me = this;
		this.sibling_workspaces = this.fetch_related_icons();
		this.dropdown_items = [
			{
				name: "desktop",
				label: __("Desktop"),
				icon: "home",
				onClick: function (el) {
					frappe.set_route("/desk");
				},
			},
			{
				name: "workspaces",
				label: "Workspaces",
				icon: "wallpaper",
				condition: function () {
					return me.sibling_workspaces && me.sibling_workspaces.length > 0;
				},
				items: this.sibling_workspaces,
			},
			{
				name: "website",
				label: __("Website"),
				icon: "web",
				onClick: function () {
					window.open(window.location.origin);
				},
			},
			{
				is_divider: true,
			},
			{
				name: "edit-sidebar",
				label: __("Edit Sidebar"),
				icon: "edit",
				condition: function () {
					return frappe.boot.developer_mode;
				},
				onClick: function () {
					me.sidebar.editor.toggle();
				},
			},
			{
				is_divider: true,
				condition: function () {
					return frappe.boot.developer_mode;
				},
			},
			{ group: "", options: this.system_items() },
		];
		if (frappe.boot.desk_settings.notifications) {
			let is_dark = frappe.ui.get_current_theme() === "dark";
			this.dropdown_items.push(
				{
					name: "display",
					label: "Display",
					icon: "monitor",
					items: this.get_display_siblings(is_dark),
				},
				{
					label: "Session Defaults",
					action: "frappe.ui.toolbar.setup_session_defaults()",
					is_standard: 1,
					condition: function () {
						return frappe.boot.session_defaults.length != 0;
					},
					icon: "sliders-horizontal",
				},
				{
					label: "Reload",
					action: "frappe.ui.toolbar.clear_cache()",
					is_standard: 1,
					icon: "rotate-ccw",
					shortcut: "Shift+Ctrl+R",
				},
				{
					name: "help",
					label: "Help",
					icon: "info",
					items: this.get_help_siblings(),
				},
				{
					is_divider: true,
				},
				{
					name: "logout",
					label: "Logout",
					icon: "logout",
					onClick: function () {
						return frappe.app.logout();
					},
				}
			);
		}
		this.add_navbar_items();
		this.make();
		this.setup_app_switcher();
		this.populate_dropdown_menu();
		this.setup_select_options();
	}
	add_navbar_items() {
		frappe.boot.navbar_settings.settings_dropdown.forEach((item) => {
			item.label = item.item_label;
			this.dropdown_items.push(item);
		});
	}
	fetch_related_icons() {
		let sibling_workspaces = [];
		let workspaces_not_to_show = ["My Workspaces"];
		if (frappe.current_app) {
			let desktop_icons = [...frappe.boot.desktop_icons];
			desktop_icons.splice(
				desktop_icons.indexOf(frappe.utils.get_desktop_icon_by_label(this.title)),
				1
			);
			let { folder_map, sibling_icons } = this.build_folder_map(desktop_icons);
			sibling_icons.forEach((icon) => {
				if (folder_map[icon.parent_icon]) return;
				if (!workspaces_not_to_show.includes(icon.label)) {
					let item = {
						name: icon.label.toLowerCase(),
						label: icon.label,
						url: frappe.utils.get_route_for_icon(icon),
					};
					if (icon.icon_type == "Folder") {
						let nested_items = folder_map[item.label];
						nested_items.forEach((item) => {
							this.get_icon_for_menu_item(item, item);
						});
						item.items = nested_items;
					}
					if (
						frappe.utils.get_desktop_icon(icon.label, frappe.boot.desktop_icon_style)
					) {
						item.icon_url = frappe.utils.get_desktop_icon(
							icon.label,
							frappe.boot.desktop_icon_style
						);
					} else {
						item.icon_html = frappe.utils.desktop_icon(icon.label, "gray", "sm");
					}
					sibling_workspaces.push(item);
				}
				return row;
			});
	}

	// The switcher, present only where there is no rail to do the switching.
	//
	// Rows name the axis, not the current location: "Modules", not "Stock". A row naming where
	// you are reads as a status line, and a menu row is something you press.
	switcher_items() {
		const sidebar = this.sidebar;
		// The rail switches on a docked app -- it is a hover at the window's edge away -- so the
		// menu carries no switcher there. The one row it keeps is the way out to the apps screen,
		// which is what the rail's header was a link to before the menu moved onto it.
		//
		// Only where something can hover, though. On a touch screen wide enough for a dock there
		// is nothing to push into the edge with, and without this the dock would be drawn and
		// unreachable and the switcher gone with it. Read on every open, as all these rows are,
		// so plugging in a trackpad is picked up without a reload.
		if (sidebar.dock_enabled() && frappe.ui.Dock.pointer_can_reveal()) {
			return [this.all_apps_item()];
		}

		const items = [];
		const modules = sidebar.navigable_app_modules(sidebar.get_sidebar_app());

		// Absent when the app has one module, following the rail's own refusal to draw a rail of
		// one: an item permanently active with no alternatives is a switcher that cannot switch.
		// Helpdesk, Insights, Drive, Wiki and Newsletter each ship exactly one module, so for most
		// dock-less apps this switcher is an app switcher.
		if (modules.length > 1) {
			items.push({
				name: "switch-module",
				label: __("Modules"),
				icon: "layout-grid",
				submenu: modules.map((shell) => ({
					name: `module-${shell}`,
					label: __(frappe.boot.module_sidebars[shell]?.label || shell),
					icon: frappe.get_module_icon(shell),
					onclick: () => sidebar.open_module(shell),
				})),
			});
		}

		items.push({
			name: "switch-app",
			label: __("Apps"),
			icon: "layout-dashboard",
			// Every app on the desktop screen, docked ones included. Excluding them would strand
			// a user on a dock-less app with no route to ERPNext. Two sections, so the way out to
			// the apps screen sits under a rule of the panel's own drawing.
			submenu: [
				{
					group: "",
					options: (frappe.boot.app_data || [])
						.filter((app) => app.on_apps_screen)
						.sort((a, b) => (a.sequence_id ?? 100) - (b.sequence_id ?? 100))
						.map((app) => ({
							name: `app-${app.app_name}`,
							label: __(app.app_title || app.app_name),
							// An app's mark is its own logo, which no icon name stands in for.
							image: Array.isArray(app.app_logo_url)
								? app.app_logo_url[0]
								: app.app_logo_url,
							onclick: () => {
								const route = sidebar.app_landing_route(app) || "/desk";
								route.startsWith("http")
									? window.open(route, "_blank")
									: frappe.set_route(route);
							},
						})),
				},
				{
					group: "",
					options: [this.all_apps_item()],
				},
			],
		});

		return items;
	}

	// The apps screen, which is where both shells' headers have always pointed.
	all_apps_item() {
		return {
			name: "all-apps",
			label: __("All apps"),
			icon: "grid-2x2",
			href: "/desk",
		};
	}

	// Put the menu on the panel's header. It is the header's own job and it keeps it: the rail is
	// an overlay a hover away (see dock.js), and pressing the mark at the top of the sidebar opens
	// what concerns the sidebar under it, the way it always has.
	//
	// The rail hangs a second copy on its own header (see Dock.setup_header_menu). The two used to
	// be one menu with the trigger moved between them, because both headers were on screen at once
	// and one menu with a trigger on each offered the same rows twice, one directly above the
	// other. The rail covers the panel now rather than standing beside it, so only ever one of the
	// two is in front of you.
	setup_menu() {
		if (this.menu) return;
		this.menu = this.attach_menu(this.wrapper);
	}

		navbar_settings.help_dropdown.forEach((element) => {
			if (element.hidden) return;
			if (element.condition && !frappe.utils.eval(element.condition)) return;
			let dropdown_children = {
				name: element.name,
				label: element.item_label,
			};
			if (element.action?.includes("frappe.ui.toolbar.show_shortcuts")) {
				dropdown_children.shortcut = "Shift+/";
			}
			if (element.item_type === "Route") {
				dropdown_children.url = element.route;
			}
			if (element.item_type === "Action") {
				dropdown_children.onClick = function () {
					frappe.utils.eval(element.action);
				};
			}
			help_dropdown_items.push(dropdown_children);
		});
		return menu;
	}

	// The header shows the open state while its menu is up. The rail's header is always on screen
	// and simply toggles; the panel's is only there when the panel is, and a highlight left on a
	// header that has gone would be waiting on it when it came back.
	toggle_active(wrapper, active) {
		// Either header opens from its whole row, and it is the header that shows the open state,
		// so resolve up to it: `closest` returns the header itself when that is what was passed.
		const $wrapper = $(wrapper).closest(".shell-header").length
			? $(wrapper).closest(".shell-header")
			: $(wrapper);
		$wrapper.toggleClass("active-sidebar", active);
		if ($wrapper.closest(".body-sidebar").length && !this.sidebar.sidebar_expanded) {
			$wrapper.removeClass("active-sidebar");
		}
	}
	// What goes under the header's "Help" row: the help links registered for the page you are on,
	// then the site's own help items from `Navbar Settings.help_dropdown`.
	//
	// The two are sections rather than a list with a divider row in it. The panel rules between
	// them, and drops the rule along with whichever section is empty -- so a page that carries
	// links on a site that carries none no longer ends the menu in a rule, which the divider row
	// had to be trimmed by hand to avoid.
	get_help_siblings() {
		const site_items = (frappe.boot.navbar_settings?.help_dropdown || [])
			.filter((element) => !element.hidden)
			.filter((element) => !element.action?.includes("frappe.ui.toolbar.show_shortcuts"))
			.filter((element) => !element.condition || frappe.utils.eval(element.condition))
			.map((element) => {
				const row = { name: element.name, label: __(element.item_label) };
				if (element.item_type === "Route") {
					Object.assign(row, this.link_fields(element.route));
				}
				if (element.item_type === "Action") {
					row.onclick = () => frappe.utils.eval(element.action);
				}
				return row;
			});

		return [
			{ group: "", options: this.get_custom_help_links() },
			{ group: "", options: site_items },
		];
	}

	get_display_siblings(is_dark) {
		const sidebar = this.sidebar;
		return [
			{
				name: "toggle-theme",
				label: __("Toggle Theme"),
				icon: is_dark ? "sun" : "moon",
				shortcut: "Shift+Ctrl+G",
				onClick: function () {
					new frappe.ui.ThemeSwitcher().show();
				},
			},
			{
				name: "toggle-full-width",
				label: __("Toggle Full Width"),
				icon: "maximize",
				onClick: function () {
					frappe.ui.toolbar.toggle_full_width();
				},
			},
			{
				name: "toggle-sidebar",
				label: __("Toggle Sidebar"),
				icon: "panel-right-open",
				shortcut: "Ctrl+/",
				onClick: function () {
					sidebar.toggle_width();
				},
			},
		];
	}

	get_custom_help_links() {
		let route = frappe.get_route_str();
		let breadcrumbs = route.split("/");

		let links = [];
		for (let i = 0; i < breadcrumbs.length; i++) {
			let r = route.split("/", i + 1);
			let key = r.join("/");
			let help_links = frappe.help.help_links[key] || [];
			links = $.merge(links, help_links);
		}
		// Registered links are `{ label, url }` pairs, and every one of them points outside the
		// site, at the docs.
		return links.map((link) => ({
			label: __(link.label),
			...this.link_fields(link.url),
		}));
	}

	make() {
		$(".sidebar-header").remove();
		this.title = this.get_display_title();
		this.set_header_icon();
		$(
			frappe.render_template("sidebar_header", {
				workspace_title: this.title,
				header_icon: this.get_header_logo(),
			})
		).prependTo(this.sidebar_wrapper);
		this.wrapper = $(".sidebar-header");
		this.$header_title = this.wrapper.find(".header-title");
		this.$header_logo = this.wrapper.find(".header-logo");
		this.$drop_icon = this.wrapper.find(".drop-icon");
		this.toggle_width(this.sidebar.sidebar_expanded);
	}
	// The header names the module whose sidebar is on screen, because the sidebar belongs to a
	// module. It used to show the owning app's title and fall back to the module only when there
	// was no app, which meant every module in an app shared one header: "Frappe Framework"
	// whether you were in Core, Website or Integrations.
	//
	// The app is still identifiable from the logo and the dock, so the header names the module.
	// `label` is the Sidebar's title, which an app or a customization may override, falling back
	// to the module name.
	get_display_title() {
		return (
			this.sidebar.sidebar_data?.label ||
			this.sidebar.current_module ||
			this.sidebar.get_sidebar_app()?.app_title
		);
	}

	setup_app_switcher() {
		frappe.ui.create_menu({
			parent: this.wrapper,
			menu_items: this.dropdown_items,
			onShow: this.toggle_active,
			onHide: this.toggle_active,
			onItemClick: this.toggle_active,
		});
	}

	populate_dropdown_menu() {
		const me = this;
		this.dropdown_items.forEach((d) => {
			me.add_app_item(d);
		});
	}

	add_app_item(item) {
		$(`<div class="dropdown-menu-item" data-name="${item.name}"
			data-app-route="${item.route}">
			<a ${item.href ? `href="${item.href}"` : ""}>
				<div class="sidebar-item-icon">
					${
						item.icon
							? frappe.utils.icon(item.icon)
							: `<img
							class="logo"
							src="${item.icon_url}"
						>`
					}
				</div>
				<span class="menu-item-title">${item.label}</span>
				${
					item.shortcut
						? `<span class="menu-item-shortcut">${frappe.ui.keys.get_shortcut_label(
								item.shortcut
						  )}</span>`
						: ""
				}
			</a>
		</div>`).appendTo(this.dropdown_menu);
	}

	setup_select_options() {
		this.dropdown_menu.find(".dropdown-menu-item").on("click", (e) => {
			let item = $(e.delegateTarget);
			let name = item.attr("data-name");
			let current_item = this.dropdown_items.find((f) => f.name == name);
			this.dropdown_menu.toggleClass("hidden");
			this.toggle_active();
			current_item.onClick(item);
		});
	}

	// The mark the header draws.
	//
	// On a docked app the rail carries the app's logo one column to the left, so the header is
	// free to mark the module its title names, and two logos side by side would say the same
	// thing twice.
	//
	// A dock-less app has no rail, so nothing on screen says which app you are in -- the header
	// title names the module, and the title bar names the page. There the header takes the mark
	// the rail would have carried, which is the app's own logo. The module keeps the title, so
	// between the two the header still says both.
	//
	// `header_icon` is left alone either way: it stays the module's icon, whichever mark the header
	// shows.
	get_header_logo() {
		if (this.sidebar.dock_enabled()) return this.header_icon;
		const app = frappe.utils.app_logo(this.sidebar.get_sidebar_app());
		return app ? app.icon : this.header_icon;
	}

	setup_hover() {
		$(".sidebar-header").on("mouseover", function (event) {
			if ($(this).parent().hasClass("active-sidebar")) return;
			$(this).addClass("hover");
		});

		$(".sidebar-header").on("mouseleave", function () {
			$(this).removeClass("hover");
		});
	}

	// Bind or drop the header's hover, following whether the panel is on screen. The padding this
	// used to set from here is the stylesheet's now: it was there to pull the title flush while the
	// collapsed sidebar was a narrow strip, and a collapsed sidebar has not been on screen at all
	// since the rail took that job.
	toggle_width(expand) {
		if (!expand) {
			$(this.wrapper[0]).off("mouseleave");
			$(this.wrapper[0]).off("mouseover");
		} else {
			this.setup_hover();
		}
	}
};
