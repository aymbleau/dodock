frappe.desktop_utils = {};
frappe.desktop_grids = [];
frappe.desktop_icons_objects = [];
frappe.new_icons = [];
$.extend(frappe.desktop_utils, {
	modal: null,
	modal_stack: [],
	create_desktop_modal: function (icon, icon_title, icons_data, grid) {
		if (!this.modal) {
			this.modal = new DesktopModal(icon);
		}
		this.modal_stack.push(icon);
		return this.modal;
	},
	close_desktop_modal: function () {
		if (this.modal) {
			this.modal.hide();
		}
	},
});

const DEFAULT_MENU_ITEM_ORDER = 50;

frappe.pages["desktop"].on_page_load = function (wrapper) {
	var page = frappe.ui.make_app_page({
		parent: wrapper,
		title: "Desktop",
		single_column: true,
		hide_sidebar: true,
		hide_dock: true,
	});

	// Desktop Settings -> Desktop Page picks which grid renders here. `Desktop Icons` is the
	// arrangeable icon grid; it's ~1200 lines in its own bundle (Page.load_assets only serves
	// one <page_name>.js), so load it lazily. Construct and update inside the callback --
	// on_page_show fires before this resolves on first load, so it can't do the initial render.
	if (frappe.boot.desktop_page === "Desktop Icons") {
		frappe.require("desktop_icons.bundle.js").then(() => {
			frappe.pages["desktop"].desktop_page = new frappe.ui.DesktopIconsPage(page);
			frappe.pages["desktop"].desktop_page.update();
		});
		return;
	}

	frappe.pages["desktop"].desktop_page = new DesktopPage(page);
};

frappe.pages["desktop"].on_page_show = function (wrapper) {
	// optional-chained: the lazy Desktop Icons bundle may not have resolved yet
	frappe.pages["desktop"].desktop_page?.update();
};

class DesktopPage {
	constructor(page) {
		this.page = page;
		this.desktop_menu_items = [];
		// Set up the awesomebar + Ctrl+K shortcut only once for the lifetime of the
		// desktop page. `make()` re-renders on every `on_page_show`, but the click
		// handler is delegated on `document` and the search modal is reused, so
		// re-running setup would stack another modal + handler and open duplicate
		// dialogs on Ctrl+K. Keep this flag out of `make()` so it survives navigation.
		this.awesomebar_setup = false;
		// An app's title is cut to one line with an ellipsis; name it in full on hover, but only
		// when it was actually cut. Delegated on the page body, which outlives every re-render in
		// `make()`, so this is set up once.
		frappe.ui.Tooltip.delegate(this.page.body, ".icon-title", {
			only_on_overflow: true,
			side: "bottom",
			delay: 150,
		});
	}
	update() {
		this.make();
	}
	make() {
		this.page.page_head.hide();
		$(this.page.body).empty();
		$(frappe.render_template("desktop")).appendTo(this.page.body);
		this.render();
	}
	render() {
		this.wrapper = this.page.body.find(".desktop-container");
		this.render_app_icons();
		this.setup();
	}
	render_app_icons() {
		// the apps screen is powered entirely by the `add_to_apps_screen` hook,
		// surfaced as `frappe.boot.app_data`; show one icon per opted-in app.
		// Order by the hook's `sequence_id` (lower first); Dodock declares 1000 so it
		// always trails. Ties keep installed-apps order since sort() is stable.
		// The destination is the landing ladder: the route the app declares, then its first
		// visible rail entry, then its first navigable module (see app_landing_route).
		//
		// An app that resolves to none of the three keeps its icon. It used to be filtered out,
		// which was tolerable while every app's rail was every module it owned. Now that a rail
		// is exactly the record an app ships, a dock-less app would have had no rail and no icon,
		// so no way in at all. The icon leads to the desk's root, which is somewhere rather than
		// nowhere.
		const apps = (frappe.boot.app_data || [])
			.filter((app) => app.on_apps_screen)
			.map((app) => ({
				...app,
				route: frappe.app.sidebar?.app_landing_route(app) || app.app_route || "/desk",
			}))
			.sort((a, b) => (a.sequence_id ?? 100) - (b.sequence_id ?? 100));

		const $container = $(`<div class="icons-container"></div>`).appendTo(this.wrapper);
		const columns = frappe.is_mobile() ? 3 : null;
		const $grid = $(
			`<div class="icons" style="display: grid;${
				columns ? ` grid-template-columns: repeat(${columns}, 1fr);` : ""
			}"></div>`
		).appendTo($container);

		apps.forEach((app) => {
			const icon_data = {
				label: app.app_title,
				logo_url: app.app_logo_url,
				// A route into the desk for an app whose own UI isn't the desk, declared as
				// `desk_route` on its `add_to_apps_screen` hook. Empty for a desk-native app,
				// which renders no subtitle.
				desk_route: app.desk_route,
			};
			this.add_icon($grid, icon_data, app.route);
		});
	}
	add_icon($grid, icon_data, route) {
		const $icon = $(frappe.render_template("desktop_icon", { icon: icon_data }));
		// The tile is a <div> so the "Open in Desk" subtitle can be its own link; the logo and
		// the title are the two anchors that lead to the app itself.
		const $app_links = $icon.find(".icon-link, .icon-title");
		if (route.startsWith("http")) {
			$app_links.attr("target", "_blank");
		}
		$app_links.attr("href", route);
		$grid.append($icon);
	}
	setup() {
		$(document).trigger("desktop_screen", { desktop: this });
		this.setup_avatar();
		this.setup_notifications();
		this.setup_cloud_settings();
		this.setup_navbar();
		this.setup_awesomebar();
		this.handle_route_change();
	}

	setup_cloud_settings() {
		const $button = $(".desktop-cloud-settings");
		const settings = frappe.boot.cloud_settings;
		// The bundle is hosted by pilot; without its URL there's nothing to open.
		if (!settings?.enabled || !settings.bundle?.js) {
			$button.addClass("hidden");
			return;
		}

		$button.removeClass("hidden");

		// Warm the cache on hover so the first click feels instant.
		$button.off("mouseenter.cloud-settings").on("mouseenter.cloud-settings", () => {
			this.prefetch_cloud_settings_bundle(settings.bundle);
		});
	}
	setup_context_menu() {
		const me = this;
		let menu_items = [
			{
				label: "Edit Layout",
				icon: "edit",
				condition: function () {
					return !me.edit_mode;
				},
				onClick: function () {
					frappe.new_desktop_icons = JSON.parse(JSON.stringify(frappe.desktop_icons));
					me.start_editing_layout();
				},
			},
			{
				label: "Reset Layout",
				icon: "rotate-ccw",
				onClick: function () {
					reset_to_default();
					me.update();
				},
			},
		];
		frappe.ui.create_menu({
			parent: this.wrapper,
			menu_items: menu_items,
			right_click: true,
		});
	}

	prefetch_cloud_settings_bundle(bundle) {
		if (this._cloud_settings_prefetched) return;
		this._cloud_settings_prefetched = true;
		if (!bundle.js) return;
		const link = document.createElement("link");
		link.rel = "prefetch";
		link.href = bundle.js;
		document.head.appendChild(link);
	}

	async open_cloud_settings(settings) {
		try {
			await this.load_cloud_settings_bundle(settings.bundle);
		} catch (error) {
			// Pilot may be unreachable or the origin blocked; let the user retry.
			console.error("Cloud settings bundle failed to load", error); // eslint-disable-line no-console
			frappe.show_alert({
				message: __("Couldn't open Cloud settings. Please try again."),
				indicator: "red",
			});
			return;
		}
		// A 200 that never registers show() must not stick: clear the promise and
		// bust the URL so the next click cannot reuse the API-less HTTP response.
		if (typeof frappe.cloudSettings?.show !== "function") {
			this.invalidate_cloud_settings_bundle();
			frappe.show_alert({
				message: __("Couldn't open Cloud settings. Please try again."),
				indicator: "red",
			});
			return;
		}
		frappe.cloudSettings.show(settings);
	}

	invalidate_cloud_settings_bundle() {
		this._cloud_settings_loaded = null;
		this._cloud_settings_cache_bust = Date.now();
		// Drop any partial global left by an API-less evaluation so a retry can
		// re-register cleanly.
		delete frappe.cloudSettings;
		document
			.querySelectorAll("script[data-cloud-settings-bundle]")
			.forEach((el) => el.remove());
	}

	cloud_settings_bundle_url(bundle) {
		const base = bundle.js;
		if (!this._cloud_settings_cache_bust) return base;
		const sep = base.includes("?") ? "&" : "?";
		return `${base}${sep}_=${this._cloud_settings_cache_bust}`;
	}

	// Load pilot's cross-origin bundle once. It's a classic-script IIFE, so no CORS
	// is involved, and it carries its own styles (the dialog renders in a shadow
	// root), so there is no stylesheet to link. A failed load rejects and clears
	// the cache so a later click can retry.
	load_cloud_settings_bundle(bundle) {
		if (this._cloud_settings_loaded) return this._cloud_settings_loaded;

		const src = this.cloud_settings_bundle_url(bundle);
		this._cloud_settings_loaded = new Promise((resolve, reject) => {
			const script = document.createElement("script");
			script.src = src;
			script.dataset.cloudSettingsBundle = "1";
			script.onload = resolve;
			script.onerror = () => reject(new Error(`Failed to load ${src}`));
			document.head.appendChild(script);
		}).catch((error) => {
			this._cloud_settings_loaded = null;
			throw error;
		});
		return this._cloud_settings_loaded;
	}

	setup_cloud_settings() {
		const $button = $(".desktop-cloud-settings");
		const settings = frappe.boot.cloud_settings;
		// The bundle is hosted by pilot; without its URL there's nothing to open.
		if (!settings?.enabled || !settings.bundle?.js) {
			$button.addClass("hidden");
			return;
		}

		$button.removeClass("hidden");

		// Warm the cache on hover so the first click feels instant.
		$button.off("mouseenter.cloud-settings").on("mouseenter.cloud-settings", () => {
			this.prefetch_cloud_settings_bundle(settings.bundle);
		});

		$button.off("click.cloud-settings").on("click.cloud-settings", () => {
			this.open_cloud_settings(settings);
		});
	}

	prefetch_cloud_settings_bundle(bundle) {
		if (this._cloud_settings_prefetched) return;
		this._cloud_settings_prefetched = true;
		if (!bundle.js) return;
		const link = document.createElement("link");
		link.rel = "prefetch";
		link.href = bundle.js;
		document.head.appendChild(link);
	}

	async open_cloud_settings(settings) {
		try {
			await this.load_cloud_settings_bundle(settings.bundle);
		} catch (error) {
			// Pilot may be unreachable or the origin blocked; let the user retry.
			console.error("Cloud settings bundle failed to load", error); // eslint-disable-line no-console
			frappe.show_alert({
				message: __("Couldn't open Cloud settings. Please try again."),
				indicator: "red",
			});
			return;
		}
		// A 200 that never registers show() must not stick: clear the promise and
		// bust the URL so the next click cannot reuse the API-less HTTP response.
		if (typeof frappe.cloudSettings?.show !== "function") {
			this.invalidate_cloud_settings_bundle();
			frappe.show_alert({
				message: __("Couldn't open Cloud settings. Please try again."),
				indicator: "red",
			});
			return;
		}
		frappe.cloudSettings.show(settings);
	}

	invalidate_cloud_settings_bundle() {
		this._cloud_settings_loaded = null;
		this._cloud_settings_cache_bust = Date.now();
		// Drop any partial global left by an API-less evaluation so a retry can
		// re-register cleanly.
		delete frappe.cloudSettings;
		document
			.querySelectorAll("script[data-cloud-settings-bundle]")
			.forEach((el) => el.remove());
	}

	cloud_settings_bundle_url(bundle) {
		const base = bundle.js;
		if (!this._cloud_settings_cache_bust) return base;
		const sep = base.includes("?") ? "&" : "?";
		return `${base}${sep}_=${this._cloud_settings_cache_bust}`;
	}

	// Load pilot's cross-origin bundle once. It's a classic-script IIFE, so no CORS
	// is involved, and it carries its own styles (the dialog renders in a shadow
	// root), so there is no stylesheet to link. A failed load rejects and clears
	// the cache so a later click can retry.
	load_cloud_settings_bundle(bundle) {
		if (this._cloud_settings_loaded) return this._cloud_settings_loaded;

		const src = this.cloud_settings_bundle_url(bundle);
		this._cloud_settings_loaded = new Promise((resolve, reject) => {
			const script = document.createElement("script");
			script.src = src;
			script.dataset.cloudSettingsBundle = "1";
			script.onload = resolve;
			script.onerror = () => reject(new Error(`Failed to load ${src}`));
			document.head.appendChild(script);
		}).catch((error) => {
			this._cloud_settings_loaded = null;
			throw error;
		});
		return this._cloud_settings_loaded;
	}

	setup_notifications() {
		this.notifications = new frappe.ui.Notifications({
			wrapper: $(".desktop-notifications"),
			popover: true,
		});
	}
	setup_avatar() {
		$(".desktop-avatar").html(frappe.avatar(frappe.session.user, "avatar-medium"));
		let is_dark = document.documentElement.getAttribute("data-theme") === "dark";
		let menu_items = [
			{
				icon: "pencil",
				label: "Edit Profile",
				url: `/desk/user/${frappe.session.user}`,
				order: 10,
			},
			{
				icon: is_dark ? "sun" : "moon",
				label: "Toggle Theme",
				onclick: function () {
					new frappe.ui.ThemeSwitcher().show();
				},
				order: 20,
			},
			{
				icon: "info",
				label: "About",
				onclick: function () {
					return frappe.ui.toolbar.show_about();
				},
				order: 30,
			},
			{
				icon: "life-buoy",
				label: "Frappe Support",
				onclick: function () {
					window.open("https://support.frappe.io/help", "_blank");
				},
			},
			{
				icon: "rotate-ccw",
				label: "Reset Desktop Layout",
				onClick: function () {
					reset_to_default();
					window.location.reload();
				},
			},
		];
		// sort() is stable, so items sharing an `order` keep the order they were added in.
		menu_items = [...menu_items, ...this.desktop_menu_items].sort(
			(a, b) => (a.order ?? DEFAULT_MENU_ITEM_ORDER) - (b.order ?? DEFAULT_MENU_ITEM_ORDER)
		);
		// Logout is appended after sorting so it stays last whatever `order` apps pass in.
		menu_items.push({
			icon: "log-out",
			label: "Logout",
			onClick: function () {
				frappe.app.logout();
			},
		});
		frappe.ui.create_menu({
			parent: $(".desktop-avatar"),
			menu_items: menu_items,
			// If it's RTL, we want it to open on the right (false);
			// if it's LTR, we want it to open on the left (true).
			open_on_left: !frappe.utils.is_rtl(),
		});
	}
	// `item.order` is optional; lower sorts higher up the menu. Built-ins occupy
	// 10-40, so omitting it drops the item below them (see DEFAULT_MENU_ITEM_ORDER).
	// Logout is always last and can't be displaced.
	add_menu_item(item) {
		if (this.desktop_menu_items.find((i) => i.label === item.label)) return;
		this.desktop_menu_items.push(item);
	}
	setup_navbar() {
		$(".sticky-top > .navbar").hide();
	}
	setup_awesomebar() {
		if (!frappe.is_mobile()) {
			$(".search-widget-shortcut").html("Ctrl+K");
			if (frappe.utils.is_mac()) {
				$(".search-widget-shortcut").html("⌘K");
			}
		}
		if (this.awesomebar_setup) return;
		this.awesomebar_setup = true;

		if (frappe.boot.desk_settings.search_bar) {
			let awesome_bar = new frappe.search.AwesomeBar();
			awesome_bar.setup(".desktop-search-wrapper #desktop-navbar-modal-search");

			frappe.ui.keys.add_shortcut({
				shortcut: "ctrl+k",
				action: function (e) {
					$(".desktop-search-wrapper #desktop-navbar-modal-search").click();
					e.preventDefault();
					return false;
				},
				description: __("Toggle Awesomebar"),
				ignore_inputs: true,
			});
		}
	}
	handle_route_change() {
		// setup() runs on every render, but one listener is enough
		if (this.route_change_bound) return;
		this.route_change_bound = true;
		const me = this;
		frappe.router.on("change", function () {
			if (frappe.get_route()[0] == "desktop" || frappe.get_route()[0] == "") {
				me.setup_navbar();
			} else {
				$(".navbar").show();
			}
		});
	}
}

class DesktopIconGrid {
	constructor(opts) {
		$.extend(this, opts);
		this.init();
	}
	static folder_count = 0;
	init() {
		this.icons = [];
		this.icons_html = [];
		// this.page_size = {
		// 	col: opts.page_size?.col || 4,
		// 	row: opts.page_size?.row || 3,
		// 	total: function () {
		// 		return this.col * this.row;
		// 	},
		// };
		this.grids = [];
		this.prepare();
		this.make();
		frappe.desktop_grids.push(this);
	}
	add_folder() {
		DesktopIconGrid.folder_count++;
		let icon = frappe.model.get_new_doc("Desktop Icon");
		icon.icon_type = "Folder";
		icon.label = `Untitled ${DesktopIconGrid.folder_count}`;
		icon.idx = 100000;
		frappe.new_desktop_icons.push(icon);
		frappe.new_icons.push(icon);
		return icon;
	}
	prepare() {
		this.total_pages = 1;
		this.icons_data = this.icons_data.sort((a, b) => {
			if (a.idx === b.idx) {
				return a.label.localeCompare(b.label); // sort by label if idx is the same
			}
			return a.idx - b.idx; // sort by idx
		});
		this.icons_data_by_page =
			this.icons_data || this.split_data(this.icons_data, this.page_size.total());
	}
	make() {
		const me = this;
		this.icons_container = $(`<div class="icons-container"></div>`).appendTo(this.wrapper);
		if (this.compact) {
			this.icons_container.css("margin-top", "0px");
		}
		for (let i = 0; i < this.total_pages; i++) {
			let template = `<div class="icons"></div>`;

			if (this.row_size) {
				template = `<div class="icons" style="display: none; grid-template-columns: repeat(${this.row_size}, 1fr)"></div>`;
			}
			if (frappe.is_mobile()) {
				template = `<div class="icons" style="display: none; grid-template-columns: repeat(3, 1fr)"></div>`;
			}
			this.grids.push($(template).appendTo(this.icons_container));
			this.make_icons(this.icons_data_by_page, this.grids[i]);
		}
		if (!this.in_folder && this.total_pages > 1) {
			this.add_page_indicators();
			this.setup_arrows();
			this.setup_pagination();
			this.setup_swipe_gesture();
		} else {
			this.grids[0] && this.grids[0].css("display", "grid");
		}
	}
	setup_arrows() {
		if (this.in_modal) {
			const me = this;
			this.wrapper
				.parent()
				.parent()
				.parent()
				.on("shown.bs.modal", function () {
					me.add_arrows();
				});
		} else {
			this.add_arrows(this.wrapper.find(".icons"));
		}
	}
	setup_swipe_gesture() {
		const me = this;
		this.grids.forEach((grid) => {
			$(grid).on("wheel", function (event) {
				if (event.originalEvent) {
					event = event.originalEvent; // for jQuery or wrapped events
				}

				if (Math.abs(event.deltaX) > Math.abs(event.deltaY)) {
					event.preventDefault();
					if (event.deltaX > 0) {
						if (me.current_page != me.total_pages - 1) me.current_page++;
						me.change_to_page(me.current_page);
					} else {
						if (me.current_page != 0) me.current_page--;
						me.change_to_page(me.current_page);
					}
				}
			});
		});
	}
	add_arrows(element) {
		if (!element) element = this.wrapper;
		const me = this;
		let stroke_color = "black";
		let horizontal_movement = 0;
		if (this.in_modal) {
			stroke_color = "white";
			horizontal_movement = "-40px";
		}
		this.left_arrow = $(
			frappe.utils.icon("chevron-left", "lg", "", "", "left-page-arrow", "", stroke_color)
		);
		this.right_arrow = $(
			frappe.utils.icon("chevron-right", "lg", "", "", "right-page-arrow", "", stroke_color)
		);

		this.icons_container.before(this.left_arrow);
		this.icons_container.after(this.right_arrow);

		let wrapper_style = getComputedStyle(element.get(0));
		let total_height = parseInt(wrapper_style.height) - 2 * parseInt(wrapper_style.paddingTop);

		this.left_arrow.css("top", `${total_height / 2}px`);
		this.right_arrow.css("top", `${total_height / 2}px`);
		if (horizontal_movement) {
			this.left_arrow.css("left", horizontal_movement);
			this.right_arrow.css("right", horizontal_movement);
			this.left_arrow.css("position", "absolute");
			this.right_arrow.css("position", "absolute");
		}
		this.left_arrow.on("click", function () {
			if (me.current_page != 0) me.current_page--;
			me.change_to_page(me.current_page);
		});
		this.right_arrow.on("click", function () {
			if (me.current_page != me.total_pages - 1) me.current_page++;
			me.change_to_page(me.current_page);
		});
	}
	add_page_indicators(tempplate) {
		this.page_indicators = [];
		if (this.total_pages > 1) {
			this.pagination_indicator = $(`<div class='page-indicator-container'></div>`).appendTo(
				this.icons_container
			);
			for (let i = 0; i < this.total_pages; i++) {
				this.page_indicators.push(
					$("<div class='page-indicator'></div>").appendTo(this.pagination_indicator)
				);
			}
		}
	}
	setup_pagination() {
		this.current_page = this.old_index = 0;
		this.change_to_page(this.current_page);
	}
	change_to_page(index) {
		this.grids.forEach((g) => $(g).css("display", "none"));
		this.grids[index].css("display", "grid");

		if (this.page_indicators.length) {
			this.page_indicators[this.old_index].removeClass("active-page");
			this.page_indicators[this.current_page].addClass("active-page");
		}
		this.current_page = index;
		this.old_index = index;
	}

	split_data(icons, size) {
		const result = [];

		for (let i = 0; i < icons.length; i += size) {
			result.push(icons.slice(i, i + size));
		}

		return result;
	}
	make_icons(icons_data, grid) {
		icons_data.forEach((icon) => {
			let icon_obj = new DesktopIcon(icon, this.in_folder, this);
			let icon_html = icon_obj.get_desktop_icon_html();
			this.icons.push(icon_obj);
			this.icons_html.push(icon_html);
			this.setup_actions_on_icon(icon_obj);
			grid.append(icon_html);
		});
		this.setup_tooltip();
	}
	setup_actions_on_icon(icon) {
		if (this.edit_mode) {
			icon.edit_mode = true;
		}
		if (this.is_pane) {
			icon.in_pane = true;
		}
	}
	setup_tooltip() {
		$('[data-toggle="tooltip"]').tooltip({
			placement: "bottom",
		});
	}
	remove_label_tooltip() {
		$('[data-toggle="tooltip"]').tooltip("disable");
	}
	setup_reordering(grid) {
		const me = this;
		this.hoverTarget = null;
		this.hoverTimer = null;
		if (!frappe.is_mobile()) {
			this.sortable = new Sortable($(grid).get(0), {
				swapThreshold: 0.09,
				desktop: true,
				animation: 150,
				sort: true, // keep sorting normally
				dragoverBubble: true,
				group: {
					name: this.name || "desktop",
					put: true,
					pull: true,
				},
				onAdd(evt) {
					if (Sortable.get(evt.from).option("group").name == "hidden-icons-grid") {
						let icon_name = $(evt.item).attr("data-id");
						let icon = get_desktop_icon_by_label(icon_name, {}, true);
						icon.index = evt.newIndex;
						icon.hidden = 0;
						frappe.new_desktop_icons.push(icon);
						let hidden_icons = frappe.pages.desktop.desktop_page.hidden_icons;
						let added_icon_index = hidden_icons.findIndex((d) => d.label == icon_name);
						hidden_icons.splice(added_icon_index, 1);
					}
				},
				onStart(evt) {
					frappe.desktop_utils.dragged_item = evt.item;
				},
				setData: function (/** DataTransfer */ dataTransfer, /** HTMLElement*/ dragEl) {
					let title = $(dragEl).find(".icon-title").text();
					let icon = me.icons.find((d) => {
						return d.icon_title === title;
					});
					dataTransfer.setData("text/plain", JSON.stringify(icon.icon_data)); // `dataTransfer` object of HTML5 DragEvent
				},
				onEnd: function (evt) {
					if (frappe.desktop_utils.in_folder_creation) return;
					if (evt.oldIndex !== evt.newIndex) {
						if (evt.to.parentElement == evt.from.parentElement) {
							let reordered_icons = me.sortable.toArray();
							let filters = {
								parent_icon: me.parent_icon?.icon_data.label || "" || null,
							};
							me.reorder_icons(reordered_icons, filters);
							me.parent_icon?.render_folder_thumbnail();
						} else {
							let from = $(evt.from.parentElement);
							let to = $(evt.to.parentElement);
							let title = $(evt.item).find(".icon-title").text();
							let selected_icon = get_desktop_icon_by_label(title);
							if ($(to.get(0).parentElement)) {
								me.reorder_icons(me.sortable.toArray());
								me.reorder_icons(
									frappe.pages[
										"desktop"
									].desktop_page.icon_grid.sortable.toArray()
								);
								selected_icon.idx = evt.newIndex;
								selected_icon.parent_icon = null;
							}
						}
					}
					// save_desktop();
				},
			});
		}
	}
	update_grid(icons) {
		this.wrapper.empty();
		this.init();
	}
	reorder_icons(reordered_icons, filters) {
		reordered_icons.forEach((d, idx) => {
			let icon = get_desktop_icon_by_label(d);
			if (icon) {
				icon.idx = idx;
			}
		});
		frappe.desktop_icons.sort((a, b) => a.idx - b.idx);
	}
	add_to_main_screen(title) {
		let icon = get_desktop_icon_by_label(title);
		icon.parent_icon = null;
	}
}
class DesktopIcon {
	constructor(icon, in_folder, grid_obj) {
		this.icon_data = icon;
		this.icon_title = this.icon_data.label;
		this.icon_subtitle = "";
		this.icon_type = this.icon_data.icon_type;
		this.in_folder = in_folder;
		this.icon_data.in_folder = in_folder;
		this.link_type = this.icon_data.link_type;
		this._edit_mode = false;
		this.in_pane = false;
		if (this.icon_type != "Folder" && !this.icon_data.sidebar) {
			this.icon_route = get_route(this.icon_data);
		}
		if (this.icon_data.child_icons) {
			this.child_icons = this.get_child_icons_data();
		}
		let render = this.validate_icon();
		if (render) {
			this.icon = $(
				frappe.render_template("desktop_icon", {
					icon: this.icon_data,
					in_folder: in_folder,
				})
			);
			this.icon_caption_area = $(this.icon.get(0).children[1]);
			this.parent_icon = this.icon_data.icon;
			this.setup_click();
			this.render_folder_thumbnail();
			this.grid = grid_obj;
			Object.defineProperty(this, "edit_mode", {
				get: function () {
					return this._edit_mode;
				},
				set: function (value) {
					if (value) {
						this.icon.addClass("desktop-edit-mode");
						if (this.in_folder) {
							this.icon.removeClass("desktop-edit-mode");
						}
						this.grid.remove_label_tooltip();
						this.setup_dragging();
						this.setup_edit_menu();
						this.setup_hide_button();
						this.icon.removeAttr("href");
					} else {
						this.icon.addClass("desktop-edit-mode");
						this.setup_click();
					}
					this._edit_mode = value;
				},
			});
			Object.defineProperty(this, "in_pane", {
				get: function () {
					return this._in_pane;
				},
				set: function (value) {
					this._in_pane = value;
					if (value) {
						this.icon.find(".hide-button").html(frappe.utils.icon("plus"));
						this.icon.find(".hide-button").attr("data-mode", "add");
						this.setup_hide_button();
					} else {
						this.icon.find(".hide-button").html(frappe.utils.icon("x"));
						this.icon.find(".hide-button").attr("data-mode", "hide");
					}
				},
			});
			frappe.desktop_icons_objects.push(this);
		}

		// this.child_icons = this.get_desktop_icon(this.icon_title).child_icons;
		// this.child_icons_data = this.get_child_icons_data();
	}
	setup_hide_button() {
		this.icon.find(".hide-button").on("click", function (event) {
			event.preventDefault();
			event.stopImmediatePropagation();
			let desktop_label = event.currentTarget.parentElement.dataset.id;
			let desktop_icon = get_desktop_icon_by_label(desktop_label);
			if (event.target.parentElement.dataset.mode == "hide") {
				desktop_icon.hidden = 1;
			} else {
				desktop_icon.hidden = 0;
			}
			frappe.pages["desktop"].desktop_page.update();
		});
	}
	validate_icon() {
		// validate if my workspaces are empty
		if (this.icon_data.label == "My Workspaces") {
			if (frappe.boot.workspace_sidebar_item["my workspaces"].items.length == 0)
				return false;
		}
		if (this.icon_type == "Folder") {
			if (this.icon_data.child_icons.length == 0) return false;
		}
		return true;
	}
	get_child_icons_data() {
		return this.icon_data.child_icons.sort((a, b) => a.idx - b.idx);
	}
	get_desktop_icon_html() {
		return this.icon;
	}
	setup_edit_menu() {
		const me = frappe.pages["desktop"].desktop_page;
		let icon_data = this.icon_data;
		const icon = this;
		frappe.ui.create_menu({
			parent: this.icon,
			right_click: true,
			menu_items: [
				{
					label: "Edit",
					icon: "edit",
					condition: function () {
						return icon_data.standard != 1;
					},
					onClick: function () {
						frappe.ui.form.make_quick_entry(
							"Desktop Icon",
							function (icon) {
								let old_index = frappe.new_desktop_icons.findIndex(
									(d_icon) => d_icon.label == icon.label
								);
								if (old_index !== -1) {
									frappe.new_desktop_icons.splice(old_index, 1);
								}
								frappe.new_desktop_icons.push(icon);
								frappe.new_icons.push(icon.name);
								frappe.pages["desktop"].desktop_page.update();
							},
							function (dialog) {
								dialog.set_df_property("label", "read_only", 1);
								dialog.fields.forEach((field) => {
									field.default = icon_data[field.fieldname];
								});
								dialog.script_manager.trigger("refresh");
							},
							icon_data,
							null
						);
					},
				},
				{
					label: "Create Folder",
					icon: "folder",
					onClick: function () {
						let folder = me.icon_grid.add_folder();
						add_icons_to_folder(folder.label, [icon_data.label]);
					},
				},
				{
					label: "Add To Folder",
					icon: "folder-open",
					condition: function () {
						return me.folders.length > 0;
					},
					items: me.folders.map((name) => {
						return {
							label: name,
							onClick: function () {
								add_icons_to_folder(this.label, [icon_data.label]);
							},
						};
					}),
				},
			],
		});
	}

	setup_click() {
		const me = this;
		if (this.child_icons?.length && (this.icon_type == "App" || this.icon_type == "Folder")) {
			$(this.icon).on("click", (event) => {
				event.preventDefault();
				let modal = frappe.desktop_utils.create_desktop_modal(me);
				modal.setup(me.icon_title, me.child_icons, 4);
				let $title = modal.modal.find(".modal-title");
				let title = new InlineEditor($title, this.icon_data.label, function (
					old_value,
					new_value
				) {
					let icon = get_desktop_icon_by_label(old_value);
					let folder_icons = frappe.desktop_utils.get_folder_icons(old_value);
					if (icon) {
						icon.label = new_value;
					}
					add_icons_to_folder(new_value, folder_icons);

					frappe.pages["desktop"].desktop_page.update();
				});
				modal.show();
			});
			if (this.icon_type == "App") {
				let content = `${this.child_icons.length} Workspaces`;
				$($(this.icon_caption_area).children()[1]).html(__(content));
			}
		} else {
			if (this.icon_route && this.icon_route.startsWith("http")) {
				this.icon.attr("target", "_blank");
			}
			if (this.icon_route) {
				this.icon.attr("href", this.icon_route);
			} else {
				this.icon.on("click", function (event) {
					frappe.msgprint(
						__(
							"Icon is not correctly configured please check the workspace sidebar to it"
						)
					);
				});
			}
		}
	}

	render_folder_thumbnail() {
		if (this.icon_type == "Folder") {
			if (!this.folder_wrapper) this.folder_wrapper = this.icon.find(".icon-container");
			this.folder_wrapper.html("");
			this.folder_grid = new DesktopIconGrid({
				wrapper: this.folder_wrapper,
				icons_data: this.child_icons,
				in_folder: true,
				in_modal: false,
				no_dragging: true,
			});
			if (this.icon_type == "App") {
				this.folder_wrapper.addClass("folder-icon");
			}
		}
	}

	setup_dragging() {
		if (!frappe.pages["desktop"].desktop_page.edit_mode) return;
		this.icon.on("drag", (event) => {
			const mouse_x = event.clientX;
			const mouse_y = event.clientY;
			if (frappe.desktop_utils.modal) {
				let modal = frappe.desktop_utils.modal.modal
					.find(".modal-content")
					.get(0)
					.getBoundingClientRect();
				if (
					mouse_x > modal.right ||
					mouse_x < modal.left ||
					mouse_y > modal.bottom ||
					mouse_y < modal.top
				) {
					frappe.desktop_utils.close_desktop_modal();
				}
			}
		});
	}
}

class DesktopModal {
	constructor(icon) {
		this.parent_icon_obj = icon;
	}
	setup(icon_title, child_icons_data, grid_row_size) {
		const me = this;
		this.make_modal(icon_title);

		// Check if we're in edit mode
		const is_edit_mode = frappe.pages["desktop"].desktop_page.edit_mode;

		this.child_icon_grid = new DesktopIconGrid({
			wrapper: this.$child_icons_wrapper,
			icons_data: child_icons_data,
			row_size: grid_row_size,
			in_folder: false,
			in_modal: true,
			parent_icon: this.parent_icon_obj,
			edit_mode: is_edit_mode, // Pass edit mode state
		});

		// If in edit mode, setup reordering for the modal icons
		if (is_edit_mode) {
			this.child_icon_grid.grids.forEach((grid) => {
				this.child_icon_grid.setup_reordering(grid);
			});
		}

		this.modal.on("hidden.bs.modal", function () {
			me.modal.remove();
			frappe.desktop_utils.modal = null;
			frappe.desktop_utils.modal_stack = [];
		});
	}
	make_modal(icon_title) {
		if ($(".desktop-modal").length == 0) {
			this.modal = new frappe.get_modal(__(icon_title), "");
			this.modal.find(".modal-header").addClass("desktop-modal-heading");
			this.modal.addClass("desktop-modal");
			this.modal.find(".modal-dialog").attr("id", "desktop-modal");
			this.modal.find(".modal-body").addClass("desktop-modal-body");
			this.$child_icons_wrapper = this.modal.find(".desktop-modal-body");
			this.modal.find(".desktop-modal-heading").on("click", (e) => {
				if (!$(e.target).closest(".modal-title").length) {
					this.hide();
				}
			});
		} else {
			this.modal.find(".modal-title").text(icon_title);
			$(this.modal.find(".modal-body")).empty();
			if (frappe.desktop_utils.modal_stack.length == 1) {
				this.title_section.find(".icon").remove();
			} else {
				this.add_back_button();
			}
		}
	}
	add_back_button() {
		const me = this;
		this.title_section = this.modal.find(".title-section").find(".modal-title");
		$(this.title_section).prepend(
			frappe.utils.icon("chevron-left", "md", "", "", "", "", "white")
		);
		$(this.title_section)
			.find(".icon")
			.on("click", function () {
				const [prev] = frappe.desktop_utils.modal_stack.splice(-1, 1);
				let icon =
					frappe.desktop_utils.modal_stack[frappe.desktop_utils.modal_stack.length - 1];
				if (icon) {
					me.setup(icon.icon_title, icon.child_icons, 4);
					me.show();
				}
			});
	}
	show() {
		this.modal.modal("show");
	}
	hide() {
		this.modal.modal("hide");
	}
}

class IconsPane {
	constructor() {
		this.wrapper = $($(".desktop-container .icons-container").get(0));
	}
	show() {
		this.wrapper.removeClass("hidden");
		if (this.grid) {
			this.grid.icons_data = frappe.pages.desktop.desktop_page.hidden_icons;
			this.grid.update_grid();
			return;
		}
		this.wrapper.append(
			`<span style='margin-top: 10px; margin-bottom: 20px'>${__("Removed Icons")}</span>`
		);
		this.grid = new DesktopIconGrid({
			name: "hidden-icons-grid",
			wrapper: this.wrapper,
			icons_data: frappe.pages.desktop.desktop_page.hidden_icons,
			row_size: 6,
			edit_mode: true,
			compact: true,
			is_pane: true,
		});
		this.setup();
	}
	hide() {
		this.wrapper.addClass("hidden");
	}
	setup() {
		this.setup_close_button();
	}
	setup_close_button() {
		const me = this;
		this.wrapper.find(".close-button").on("click", function () {
			me.hide();
		});
	}
}

class InlineEditor {
	constructor(container, initialValue = "", onRename = () => {}) {
		this.container = container;
		this.initialValue = initialValue;
		this.onRename = onRename;

		this.render();
		this.bindEvents();
	}

	render() {
		this.container.html(`
			<div class="title-widget">
				<div class="title-input-label">
					<span>${__(this.initialValue)}</span>
				</div>
				<div class="title-input-wrapper">
					<input class="title-input">
				</div>
			</div>
		`);

		this.input = this.container.find(".title-input");
		this.label = this.container.find(".title-input-label");
	}

	bindEvents() {
		this.container.on("click", () => {
			if (frappe.pages["desktop"].desktop_page.edit_mode) {
				this.label.css("visibility", "hidden");
				this.input.focus().select();
			}
		});

		this.input.on("keydown", (event) => {
			if (event.key === "Enter") {
				const newValue = this.input.val().trim();
				this.input.css("display", "none");
				this.label.css("visibility", "visible");
				this.label.find("span").text(newValue);

				this.onRename(this.initialValue, newValue, this);
			}
		});

		this.input.on("blur", () => {
			this.label.css("visibility", "visible");
		});
	}
}
