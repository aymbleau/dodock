frappe.provide("frappe.search");

frappe.ui.Notifications = class Notifications {
	constructor(opts) {
		this.tabs = {};
		this.notification_settings = frappe.boot.notification_settings;
		// The desk bell opens a popover; the sidebar bell slides out a full-height
		// drawer, which is a different thing and keeps its own show/hide.
		this.as_popover = opts?.popover || false;

		this.wrapper = opts?.wrapper || $(".body-sidebar");
		this.make();
	}

	make() {
		this.wrapper.find(".sidebar-notification").removeClass("hidden");
		this.dropdown = this.as_popover
			? this.wrapper
			: this.wrapper.find(".dropdown-notifications");
		this.dropdown_list = this.as_popover
			? $(`<div class="notifications-list"></div>`)
			: this.dropdown.find(".notifications-list");

		this.render_shell();

		this.user = frappe.session.user;

		this.setup_header_actions();
		this.setup_tabs();

		if (this.as_popover) {
			this.setup_popover();
		} else {
			this.setup_dropdown_events();
		}

		// closing on navigation is wanted either way
		$(document).on("page-change", () => this.close_panel());
	}

	setup_popover() {
		this.popover = new frappe.ui.Popover({
			trigger: this.wrapper.find(".desktop-notification-icon"),
			// the same element every time, so the fetched list and the selected tab
			// survive a close/open round trip
			content: () => this.dropdown_list[0],
			css_class: "notifications-popover",
			side: "bottom",
			align: "end",
			on_open: () => this.on_open(),
		});
	}

	/** Fanned out to the views so neither of them has to know how it was opened. */
	on_open() {
		Object.keys(this.tabs).forEach((tab_name) => this.tabs[tab_name].on_open());
	}

	close_panel() {
		if (this.as_popover) {
			this.popover?.close();
		} else if (this.dropdown?.length) {
			this.dropdown.addClass("hidden");
		}
	}

	/**
	 * The panel's insides are owned here rather than copied into each host
	 * template. The sidebar drawer supplies an empty `.notifications-list` for
	 * this to fill; the desk hosts supply only a bell, and the list is built
	 * above and handed to the popover as its content.
	 */
	render_shell() {
		this.dropdown_list.html(`
			<div class="notification-list-header">
				<div class="notification-header-top">
					<div class="notification-panel-title">${__("Notifications")}</div>
					<div class="header-actions"></div>
				</div>
				<div class="header-items"></div>
			</div>
			<div class="notification-list-body">
				<div class="panel-notifications"></div>
				<div class="panel-events"></div>
			</div>
		`);

		this.header_items = this.dropdown_list.find(".header-items");
		this.header_actions = this.dropdown_list.find(".header-actions");
		this.body = this.dropdown_list.find(".notification-list-body");
		this.panel_events = this.dropdown_list.find(".panel-events");
		this.panel_notifications = this.dropdown_list.find(".panel-notifications");
	}

	setup_header_actions() {
		let add_action = ({ css_class, icon, title, on_click }) => {
			let $action = $(
				`<span class="${css_class}">${frappe.utils.icon(
					icon,
					"sm",
					"",
					"",
					"current-color",
					true
				)}</span>`
			)
				.on("click", on_click)
				.appendTo(this.header_actions);

			if (title) {
				$action
					.attr("title", title)
					.tooltip({ delay: { show: 600, hide: 100 }, trigger: "hover" });
			}
			return $action;
		};

		add_action({
			css_class: "notification-settings",
			icon: "settings",
			title: __("Notification Settings"),
			on_click: (e) => {
				e.stopImmediatePropagation();
				frappe.set_route("Form", "Notification Settings", frappe.session.user);
			},
		});

		add_action({
			css_class: "mark-all-read",
			icon: "check-check",
			title: __("Mark all as read"),
			on_click: (e) => this.mark_all_as_read(e),
		});

		add_action({
			css_class: "close-notification-dialogue",
			icon: "x",
			title: __("Close"),
			on_click: () => this.close_panel(),
		});
	}

	setup_tabs() {
		this.categories = [
			{
				label: __("All"),
				id: "notifications",
				view: NotificationsView,
				el: this.panel_notifications,
			},
			{
				label: __("Events"),
				id: "todays_events",
				view: EventsView,
				el: this.panel_events,
			},
		];

		this.categories.forEach((category) => this.make_tab_view(category));

		// es-tab-buttons owns the segmented look, the radio-group semantics and the
		// arrow-key navigation, so none of that is reimplemented here.
		frappe.ui
			.tab_buttons({
				label: __("Notification categories"),
				options: this.categories.map(({ label, id }) => ({ label, value: id })),
				value: this.categories[0].id,
				on_change: (id) => this.switch_tab(id),
			})
			.appendTo(this.header_items);

		this.switch_tab(this.categories[0].id);
	}

	switch_tab(id) {
		Object.keys(this.tabs).forEach((tab_name) => this.tabs[tab_name].hide());
		this.tabs[id].show();
	}

	make_tab_view(item) {
		let tabView = new item.view(item.el, this.dropdown, this.notification_settings);
		this.tabs[item.id] = tabView;
	}

	mark_all_as_read(e) {
		e.stopImmediatePropagation();
		this.dropdown_list.find(".unread").removeClass("unread");
		frappe.call("frappe.desk.doctype.notification_log.notification_log.mark_all_as_read");
		this.tabs.notifications?.update_count_badge(0);
	}

	// The drawer is shown by toggling `.hidden` on its container, so it has to do its
	// own outside-click dismissal. (The popover host needs none of this -- Escape,
	// outside-click, focus-out and repositioning all come from the component.)
	setup_dropdown_events() {
		const dropdown = this.dropdown;

		// not a real Bootstrap dropdown -- sidebar.js and workspace_dock.js trigger
		// this event by hand when they un-hide the drawer, and it is the open signal
		this.dropdown.on("show.bs.dropdown", () => this.on_open());

		$(document).on("click", function (e) {
			// the bell may live in the sidebar or the workspace dock; match either
			const isInsideNotificationBtn =
				$(e.target).closest(".sidebar-notification").length > 0;
			const isInsideDropdown = $(e.target).closest(".notifications-list").length > 0;
			if (!isInsideNotificationBtn && !isInsideDropdown) {
				dropdown.addClass("hidden");
			}
		});
	}
};

frappe.ui.notifications = {
	get_notification_config() {
		return frappe.xcall("frappe.desk.notifications.get_notification_info").then((r) => {
			frappe.ui.notifications.config = r;
			return r;
		});
	},

	show_open_count_list(doctype) {
		if (!frappe.ui.notifications.config) {
			this.get_notification_config().then(() => {
				this.route_to_list_with_filters(doctype);
			});
		} else {
			this.route_to_list_with_filters(doctype);
		}
	},

	route_to_list_with_filters(doctype) {
		let filters = frappe.ui.notifications.config["conditions"][doctype];
		if (filters && $.isPlainObject(filters)) {
			if (!frappe.route_options) {
				frappe.route_options = {};
			}
			$.extend(frappe.route_options, filters);
		}
		frappe.set_route("List", doctype);
	},
};

// Both panels fill the same amount of the body, so their empty and loading
// states are built from one place and given the same min-height.
const NULL_STATE_CLASS = "min-h-80";

function get_null_state_html(icon, title, description) {
	return frappe.ui.empty_state.html({
		icon,
		title,
		description,
		css_class: NULL_STATE_CLASS,
	});
}

function get_loading_state_html() {
	return `<div class="flex items-center justify-center ${NULL_STATE_CLASS}">
		<span class="es-spinner" aria-label="${__("Loading")}"></span>
	</div>`;
}

class BaseNotificationsView {
	constructor(wrapper, parent, settings) {
		// wrapper, max_length
		this.wrapper = wrapper;
		this.parent = parent;
		this.settings = settings;
		this.max_length = 20;
		this.container = $(`<div></div>`).appendTo(this.wrapper);
		this.make();
	}

	show() {
		this.container.show();
	}

	hide() {
		this.container.hide();
	}

	/** Called every time the panel opens, whichever host it lives in. */
	on_open() {}
}

class NotificationsView extends BaseNotificationsView {
	make() {
		this.notifications_icon = this.parent.find(".notifications-icon");
		this.notifications_icon
			.attr("title", __("Notifications"))
			.tooltip({ delay: { show: 600, hide: 100 }, trigger: "hover" });

		this.setup_notification_listeners();

		this.dropdown_items = [];
		this.notifications_fetched = false;
		this.unread_count = frappe.boot.notification_unread_count || 0;

		this.update_count_badge(this.unread_count);
	}

	update_dropdown() {
		this.get_notifications_list(1).then((r) => {
			if (!r.message) return;
			let new_item = r.message.notification_logs[0];
			frappe.update_user_info(r.message.user_info);
			this.dropdown_items.unshift(new_item);
			if (this.dropdown_items.length > this.max_length) {
				this.container.find(".recent-notification").last().remove();
				this.dropdown_items.pop();
			}

			this.insert_into_dropdown();
		});
	}

	change_activity_status() {
		if (this.container.find(".activity-status")) {
			this.container.find(".activity-status").replaceWith(
				`<a class="recent-item text-center text-muted"
					href="/desk/List/Notification Log">
					<div class="full-log-btn">${__("View Full Log")}</div>
				</a>`
			);
		}
	}

	insert_into_dropdown() {
		let new_item = this.dropdown_items[0];
		let new_item_html = this.get_dropdown_item_html(new_item);
		$(new_item_html).prependTo(this.container);
		this.change_activity_status();
	}

	get_dropdown_item_html(notification_log) {
		let doc_link = this.get_item_link(notification_log);

		let read_class = notification_log.read ? "" : "unread";
		// Title/Description are the canonical fields; fall back to the legacy subject/content.
		let message = notification_log.title || notification_log.subject || "";

		let title = message.match(/<b class="subject-title">(.*?)<\/b>/);
		message = title
			? message.replace(title[1], frappe.ellipsis(strip_html(title[1]), 100))
			: message;

		let timestamp = frappe.datetime.comment_when(notification_log.creation);
		let message_html = `<div class="message">
			<div>${message}</div>
			<div class="notification-timestamp text-muted">
				${timestamp}
			</div>
		</div>`;

		let user = notification_log.from_user;
		let user_avatar = frappe.avatar(user, "avatar-medium user-avatar");

		// Unread is indicated but not individually dismissible -- the only way to
		// clear it is "Mark all as read" in the header.
		let item_html = $(`<a class="recent-item notification-item ${read_class}"
				href="${doc_link}"
				data-name="${notification_log.name}"
			>
				<div class="notification-body">
					${user_avatar}
					${message_html}
				</div>
			</a>`);

		item_html.on("click", () => {
			this.notifications_icon.trigger("click");
		});

		return item_html;
	}

	render_notifications_dropdown() {
		if (this.settings && !this.settings.enabled) {
			this.container.html(`<li class="recent-item notification-item">
				<span class="text-muted">
					${__("Notifications Disabled")}
				</span></li>`);
		} else {
			if (this.dropdown_items.length) {
				this.container.empty();
				this.dropdown_items.forEach((notification_log) => {
					this.container.append(this.get_dropdown_item_html(notification_log));
				});
				this.container.append(`<a class="list-footer"
					href="/desk/List/Notification Log">
						<div class="full-log-btn">${__("See all Activity")}</div>
					</a>`);
			} else {
				this.container.html(
					get_null_state_html(
						"bell",
						__("No New Notifications"),
						__("You have no new notifications")
					)
				);
			}
		}
	}

	get_notifications_list(limit) {
		return frappe.call({
			method: "frappe.desk.doctype.notification_log.notification_log.get_notification_logs",
			args: { limit: limit },
			type: "GET",
			cache: true,
		});
	}

	get_item_link(notification_doc) {
		if (notification_doc.link) {
			return notification_doc.link;
		}
		const link_doctype = notification_doc.document_type
			? notification_doc.document_type
			: "Notification Log";
		const link_docname = notification_doc.document_name
			? notification_doc.document_name
			: notification_doc.name;
		const form_link = frappe.utils.get_form_link(link_doctype, link_docname);
		// the timeline renders each entry with `id="<doctype>-<name>"`, so the
		// source record anchors the link to the exact spot in the document
		if (notification_doc.source_doctype && notification_doc.source_name) {
			const anchor = `${frappe.scrub(notification_doc.source_doctype)}-${
				notification_doc.source_name
			}`;
			return `${form_link}#${anchor}`;
		}
		return form_link;
	}

	update_count_badge(count) {
		this.unread_count = count;
		// the unread count is the only unread affordance any bell gets -- update it wherever a bell
		// lives (sidebar, workspace dock, desktop navbar). Re-queried each call so it also covers
		// bells created after this view (the dock).
		const $count = $(".notification-count");
		if (!$count.length) return;

		if (count > 0) {
			$count
				.text(count > 99 ? "99+" : count)
				.attr("aria-label", __("{0} unread notifications", [count]))
				.removeClass("hidden");
		} else {
			$count.removeAttr("aria-label").addClass("hidden");
		}
	}

	toggle_seen(flag) {
		frappe.call(
			"frappe.desk.doctype.notification_settings.notification_settings.set_seen_value",
			{
				value: cint(flag),
				user: frappe.session.user,
			}
		);
	}

	setup_notification_listeners() {
		// REDESIGN-TODO: toggle icon indicator
		frappe.realtime.on("notification", () => {
			this.settings.seen = 0;
			this.update_count_badge(this.unread_count + 1);
			this.update_dropdown();
		});

		frappe.realtime.on("indicator_hide", () => {
			this.settings.seen = 1;
		});
	}

	on_open() {
		if (!this.notifications_fetched) {
			this.container.html(get_loading_state_html());
			this.get_notifications_list(this.max_length).then((r) => {
				if (r.message && r.message.notification_logs) {
					this.dropdown_items = r.message.notification_logs;
					frappe.update_user_info(r.message.user_info);
				} else {
					this.dropdown_items = [];
				}
				this.render_notifications_dropdown();
				this.notifications_fetched = true;
			});
		}

		this.toggle_seen(true);
		// opening the panel counts as seeing what's in it -- let the other sessions know
		if (this.settings?.seen == 0) {
			this.settings.seen = 1;
			frappe.call(
				"frappe.desk.doctype.notification_log.notification_log.trigger_indicator_hide"
			);
		}
	}
}

class EventsView extends BaseNotificationsView {
	make() {
		this.events_fetched = false;
		// @dokos: the Events tab is not hardwired to the Event doctype. Notification
		// Settings carries a per-user "Default displayed calendar" (`default_calendar`,
		// populated from the `calendars` hook via get_calendar_options), and every
		// calendar declares its own fetch endpoint + field map in <doctype>_calendar.js.
		// Upstream frappe only ever reads `Event`, so a re-port of the panel silently
		// hardcodes frappe.desk.doctype.event.event.get_events and leaves the setting
		// (and every non-Event dokos calendar) orphaned.
		// Guarded by TestDokosNotificationDefaultCalendar.
		this.calendar = this.settings?.default_calendar || "Event";
	}

	/**
	 * @dokos: resolve the selected calendar's `get_events_method` / `field_map` from its
	 * `<doctype>_calendar.js`. Cached — the meta fetch is async, so on_open() awaits it.
	 */
	get_calendar_options() {
		this.calendar_options ??= new Promise((resolve) => {
			frappe.model.with_doctype(this.calendar, () => {
				const meta = frappe.get_meta(this.calendar);
				// eval, like calendar.js does: __calendar_js is the app's own
				// <doctype>_calendar.js shipped by the server as meta, not user input.
				const options = (meta.__calendar_js ? eval(meta.__calendar_js) : null) || {};
				resolve({
					events_method: options.get_events_method || "frappe.desk.calendar.get_events",
					field_map: options.field_map || {},
				});
			});
		});
		return this.calendar_options;
	}

	on_open() {
		if (this.events_fetched) return;

		this.container.html(get_loading_state_html());

		this.get_calendar_options().then(({ events_method, field_map }) => {
			let today = frappe.datetime.get_today();
			// @dokos: the generic desk endpoint selects on a half-open [start, end)
			// window and returns nothing for start == end; the per-doctype methods take
			// the day itself.
			const end =
				events_method == "frappe.desk.calendar.get_events"
					? frappe.datetime.add_days(today, 1)
					: today;

			frappe
				.xcall(
					events_method,
					{
						doctype: this.calendar,
						start: today,
						end: end,
						field_map: field_map,
						user: frappe.session.user,
						filters: [],
					},
					"GET",
					{ cache: true }
				)
				.then((event_list) => {
					this.render_events_html(event_list, field_map);
					this.events_fetched = true;
				});
		});
	}

	render_events_html(event_list, field_map = {}) {
		if (!event_list.length) {
			this.container.html(
				get_null_state_html(
					"calendar",
					__("No Upcoming Events"),
					__("There are no upcoming events for you.")
				)
			);
			return;
		}

		// @dokos: an event only carries `starts_on`/`ends_on`/`subject`/`color` when it comes
		// from the Event doctype. Every other calendar names those columns itself and declares
		// them in its field_map, so the mapped name is what each read goes through first.
		let field = (event, mapped, fallback) =>
			(field_map[mapped] ? event[field_map[mapped]] : undefined) ?? event[fallback];

		let get_event_html = (event) => {
			const starts_on_value = field(event, "start", "starts_on");
			const ends_on_value = field(event, "end", "ends_on");

			let time = __("All Day");
			if (!event.all_day) {
				let start_time = frappe.datetime.get_time(starts_on_value);
				let days_diff = frappe.datetime.get_day_diff(ends_on_value, starts_on_value);
				let end_time = frappe.datetime.get_time(ends_on_value);
				if (days_diff > 1) {
					end_time = __("Rest of the day");
				}
				time = `${start_time} - ${end_time}`;
			}

			// REDESIGN-TODO: Add Participants to get_events query
			let participants = "";
			if (event.participants) {
				participants = frappe.avatar_group(event.participants, 3);
			}

			// REDESIGN-TODO: Add location to calendar field
			let location = "";
			if (event.location) {
				location = `, ${frappe.utils.escape_html(event.location)}`;
			}

			let starts_on = moment(starts_on_value);
			const color = field(event, "color", "color");
			let dot_style = color
				? ` style="background-color: ${frappe.utils.escape_html(color)}"`
				: "";
			const subject = field(event, "title", "subject") || "";

			// @dokos: route to the selected calendar's doctype, not always /desk/event
			return `<a class="recent-item event" href="/desk/${frappe.router.slug(
				this.calendar
			)}/${frappe.utils.escape_html(event.name)}">
				<div class="event-date">
					<div class="event-date-month">${starts_on.format("MMM")}</div>
					<div class="event-date-day">${starts_on.format("DD")}</div>
				</div>
				<div class="event-item">
					<div class="event-subject-row">
						<span class="event-dot"${dot_style}></span>
						<span class="event-subject">${frappe.utils.escape_html(subject)}</span>
					</div>
					<div class="event-time">${time}${location}</div>
					${participants}
				</div>
			</a>`;
		};

		let $section = $(`<div class="event-group">
			<div class="event-group-header" role="button" tabindex="0" aria-expanded="true">
				${frappe.utils.icon("chevron-down", "sm", "", "", "event-group-chevron current-color", true)}
				<span class="event-group-label">${__("Upcoming events")}</span>
				<span class="event-group-count">${event_list.length}</span>
			</div>
			<div class="event-group-items">
				${event_list.map(get_event_html).join("")}
			</div>
		</div>`);

		let toggle_group = () => {
			let collapsed = $section.toggleClass("collapsed").hasClass("collapsed");
			$section.find(".event-group-header").attr("aria-expanded", !collapsed);
		};

		$section.find(".event-group-header").on("click", toggle_group);
		$section.find(".event-group-header").on("keydown", (e) => {
			if (e.key === "Enter" || e.key === " ") {
				e.preventDefault();
				toggle_group();
			}
		});

		this.container.empty().append($section);
	}
}
