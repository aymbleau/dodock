// Copyright (c) 2018, Frappe Technologies Pvt. Ltd. and Contributors
// MIT License. See license.txt

import "./calendar_print";
import { EventPopupManager } from "./event_popup.js";

frappe.provide("frappe.views.calendar");

const day_map = {
	Sunday: 0,
	Monday: 1,
	Tuesday: 2,
	Wednesday: 3,
	Thursday: 4,
	Friday: 5,
	Saturday: 6,
};

frappe.views.CalendarView = class CalendarView extends frappe.views.ListView {
	static load_last_view() {
		const route = frappe.get_route();
		if (route.length === 3) {
			const doctype = route[1];
			const user_settings = frappe.get_user_settings(doctype)["Calendar"] || {};
			route.push(user_settings.last_calendar || "default");
			frappe.route_flags.replace_route = true;
			frappe.set_route(route);
			return true;
		} else {
			return false;
		}
	}

	toggle_result_area() {}

	get view_name() {
		// __("Calendar")
		return "Calendar";
	}

	setup_page() {
		this.hide_page_form = false;
		super.setup_page();
	}

	async setup_defaults() {
		await super.setup_defaults();
		this.page_title = __("{0} Calendar", [this.page_title]);
		this.calendar_settings = frappe.views.calendar[this.doctype] || {};
		this.calendar_name = frappe.get_route()[3];
	}

	before_refresh() {
		super.before_refresh();
		if (
			this.calendar_settings.filters &&
			this.calendar_settings.filters.length > 0 &&
			Array.isArray(this.calendar_settings.filters[0])
		) {
			this.filter_area.add(this.calendar_settings.filters);
		}
	}

	setup_view() {
		this.sort_selector.wrapper.hide();
		this.settings.onload && this.settings.onload(this);
	}

	get_view_settings() {
		return {};
	}

	before_render() {
		super.before_render();
		this.save_view_user_settings({
			last_calendar: this.calendar_name,
		});
	}

	render() {
		if (this.calendar) {
			this.calendar.refresh();
			return;
		}

		this.$result.css("overflow", "visible");

		this.load_lib
			.then(() => this.get_calendar_preferences())
			.then((options) => {
				this.calendar = new frappe.views.Calendar(options);
			});
	}

	render_list() {
		// noop
	}

	get_calendar_preferences() {
		const options = {
			doctype: this.doctype,
			parent: this.$result,
			page: this.page,
			list_view: this,
		};
		const calendar_name = this.calendar_name;
		const calendar_settings = frappe.views.calendar[this.doctype];

		return new Promise((resolve) => {
			// @dokos: the route segment is matched case-insensitively (origin f6c5bf4eec,
			// "fix: Default calendar view") — upstream compares the raw string, which sends
			// /view/calendar/Default back through the "not a valid Calendar" redirect.
			if (calendar_name.toLowerCase() === "default") {
				Object.assign(options, calendar_settings);
				resolve(options);
			} else {
				frappe.model.with_doc("Calendar View", calendar_name, () => {
					const doc = frappe.get_doc("Calendar View", calendar_name);
					if (!doc) {
						frappe.show_alert(
							__("{0} is not a valid Calendar. Redirecting to default Calendar.", [
								calendar_name.bold(),
							])
						);
						frappe.set_route("List", this.doctype, "Calendar", "default");
						return;
					}
					if (calendar_settings?.apply_to_custom_calendar_views) {
						options.fields = calendar_settings.fields;
						options.get_css_class = calendar_settings.get_css_class;
					}
					Object.assign(options, {
						field_map: {
							id: "name",
							start: doc.start_date_field,
							end: doc.end_date_field,
							title: doc.subject_field,
							allDay: doc.all_day_field,
							status: doc.status_field,
							color: doc.color_field,
							rrule: doc.recurrence_rule_field,
							secondary_status: doc.secondary_status_field,
						},
						secondary_status_color: doc.secondary_status.reduce(
							(obj, f) => Object.assign(obj, { [f.value]: f.color }),
							{}
						),
						calendar_defaults: {
							slots_start_time: doc.daily_minimum_time,
							slots_end_time: doc.daily_maximum_time,
							first_day: doc.first_day ? day_map[doc.first_day] : null,
							display_event_time: doc.display_event_time == 1 ? true : false,
							display_event_end: doc.display_event_end == 1 ? true : false,
						},
						event_color_style: doc.event_color_style, // @dokos
					});

					resolve(options);
				});
			}
		});
	}

	get required_libs() {
		return "calendar.bundle.js";
	}
};

// @dokos: "Background" or "Border" — the Calendar View value, else the System Settings default
frappe.views.get_event_color_style = (value) =>
	value || frappe.boot.sysdefaults?.calendar_event_color_style || "Background";

// @dokos: the "Border" style only outlines timed events; all-day events keep their
// fill, an outline alone is too faint on a whole-day bar
frappe.views.is_outlined_event = (style, d) => {
	if (style !== "Border") return false;
	// date-only boundaries render as all-day in FullCalendar even without allDay
	const date_only = (v) => /^\d{4}-\d{2}-\d{2}$/.test(v || "");
	return !(cint(d.allDay) || (date_only(d.start) && (!d.end || date_only(d.end))));
};

frappe.views.Calendar = class frappeCalendar {
	/** @type {frappe.views.CalendarView} */
	list_view = null;

	constructor(options) {
		$.extend(this, options);
		this.event_color_style = frappe.views.get_event_color_style(this.event_color_style); // @dokos
		this.fullCalendar = null;
		this.calendar_defaults =
			this.calendar_defaults && Object.keys(this.calendar_defaults)
				? this.calendar_defaults
				: {
						display_event_time: true,
						display_event_end: true,
				  };
		this.add_header();

		this.field_map = this.field_map || {
			id: "name",
			start: "start",
			end: "end",
			allDay: "all_day",
			convertToUserTz: "convert_to_user_tz",
		};
		this.color_map = {
			danger: "red",
			success: "green",
			warning: "orange",
			default: "blue",
		};
		this.get_default_options();
	}

	get_default_options() {
		return new Promise((resolve) => {
			let initialView = localStorage.getItem("cal_initialView");
			let weekends = localStorage.getItem("cal_weekends");
			let defaults = {
				initialView:
					initialView &&
					["timeGridDay", "timeGridWeek", "dayGridMonth"].includes(initialView)
						? initialView
						: "dayGridMonth",
				weekends: weekends ? weekends : true,
			};
			resolve(defaults);
		}).then((defaults) => {
			Object.assign(this.calendar_defaults, defaults);
			this.make_page();
			this.setup_options(this.calendar_defaults);
			this.make();
			this.setup_view_mode_button(this.calendar_defaults);
			this.bind();
			this.get_preview_fields();
		});
	}

	make_page() {
		const me = this;

		// add links to other calendars
		me.page.clear_user_actions();

		me.page.add_menu_item(
			__("Print"),
			() => {
				const style = document.createElement("style");
				style.append("@page { size: A4 landscape; }");
				document.head.appendChild(style);
				window.print();
				style.remove();
			},
			false,
			"Ctrl+P"
		);

		$.each(frappe.boot.calendars, function (i, doctype) {
			if (frappe.model.can_read(doctype)) {
				me.page.add_inner_button(
					__(doctype),
					function () {
						frappe.set_route("List", doctype, me.list_view.view_name);
					},
					__("Go To")
				);
			}
		});

		$(this.parent).on("show", function () {
			// (this used the FullCalendar v3 jQuery API — me.$cal.fullCalendar
			// is undefined on v6, so it threw on every page revisit)
			me.fullCalendar.refetchEvents();
			me.set_calendar_height();
		});
	}

	make() {
		this.$wrapper = this.parent;
		this.make_toolbar();
		// no horizontal padding of its own — the view container's rail is the
		// alignment edge for the toolbar, the grid and the footnote alike
		this.$cal = $("<div id='fc-calendar-wrapper' class='pt-3'>").appendTo(this.$wrapper);
		this.footnote_area = frappe.utils.set_footnote(
			this.footnote_area,
			this.$wrapper,
			__("Select or drag across time slots to create a new event.")
		);
		this.footnote_area.addClass("pb-4").css({
			"border-top": "0px",
		});
		this.fullCalendar = new frappe.FullCalendar(this.$cal[0], this.cal_options);
		this.fullCalendar.render();

		if (this.secondary_status_color) {
			this.show_secondary_status_legend(); // @dokos
		}

		this.set_calendar_height();
		$(window).on(
			"resize.fc-calendar",
			frappe.utils.debounce(() => this.set_calendar_height(), 300)
		);
	}

	// size the calendar to the space left in the scroll column, so the view
	// fits the viewport instead of growing past it (FullCalendar's default
	// aspect-ratio sizing overflows on tall months)
	set_calendar_height() {
		if (!this.$cal.is(":visible")) return;
		const main = document.querySelector(".main-section");
		if (!main) return;
		const top = this.$cal[0].getBoundingClientRect().top - main.getBoundingClientRect().top;
		const footnote_height = this.footnote_area ? this.footnote_area.outerHeight(true) : 0;
		const available = main.clientHeight - top - footnote_height;
		this.fullCalendar.setOption("height", Math.max(available, 400));
	}

	// [prev] [title ⌄ → jump-to-date picker] [next] ..... [Today] [Month|Week|Day]
	// Month/Week/Day is a radio group (you are always in exactly one);
	// Today is an action, so it's a plain button
	make_toolbar() {
		// the label is filled by the datesSet callback on first render
		this.$toolbar_title = frappe.ui.button({
			label: __("Calendar"),
			variant: "ghost",
			css_class: "text-lg-medium text-ink-gray-7",
		});
		this.date_popover = new frappe.ui.Popover({
			trigger: this.$toolbar_title,
			content: () => this.make_date_jumper(),
			css_class: "calendar-date-jumper",
		});

		this.view_button_group = new frappe.ui.TabButtons({
			label: __("Calendar View"),
			options: [
				{ label: __("Month"), value: "dayGridMonth" },
				{ label: __("Week"), value: "timeGridWeek" },
				{ label: __("Day"), value: "timeGridDay" },
			],
			value: this.cal_options.initialView,
			on_change: (value) => {
				this.fullCalendar.changeView(value);
				this.set_localStorage_option("cal_initialView", value);
			},
		});

		// @dokos: flex-wrap — the list result is a table, so a toolbar wider than a phone
		// widened the whole grid, and the overflow is hidden below the sm breakpoint
		this.$toolbar = $('<div class="flex flex-wrap items-center gap-2 pt-4"></div>').append(
			frappe.ui.button({
				icon: "chevron-left",
				variant: "ghost",
				title: __("Previous"),
				onclick: () => this.fullCalendar.prev(),
			}),
			this.$toolbar_title,
			frappe.ui.button({
				icon: "chevron-right",
				variant: "ghost",
				title: __("Next"),
				onclick: () => this.fullCalendar.next(),
			}),
			$('<div class="grow"></div>'),
			(this.today_button = frappe.ui.button({
				label: __("Today"),
				onclick: () => this.fullCalendar.today(),
			})),
			this.view_button_group.$el
		);
		this.$wrapper.append(this.$toolbar);
	}

	// inline air-datepicker (the desk-standard picker) inside the title
	// popover — picking any date jumps the calendar there in the current view
	make_date_jumper() {
		const wrapper = document.createElement("div");
		let lang = (frappe.boot.user && frappe.boot.user.language) || "en";
		if (!$.fn.datepicker.language[lang]) lang = "en";

		// match the picker to the view: month view jumps by month,
		// week/day views by day
		const month_only = this.fullCalendar.view.type === "dayGridMonth";

		let ready = false;
		$(wrapper).datepicker({
			language: lang,
			firstDay: frappe.datetime.get_first_day_of_the_week_index(),
			...(month_only ? { view: "months", minView: "months" } : {}),
			onSelect: (fd, date) => {
				if (!ready || !date) return;
				this.fullCalendar.gotoDate(date);
				this.date_popover.close();
			},
		});
		// preselect where the calendar currently is; selectDate fires
		// onSelect synchronously, so the flag keeps it from immediately
		// re-navigating and closing the popover
		$(wrapper).data("datepicker").selectDate(this.fullCalendar.getDate());
		ready = true;
		return wrapper;
	}

	setup_view_mode_button(defaults) {
		$(this.footnote_area).find(".btn-weekend").detach();
		this.footnote_area.append(
			frappe.ui.button({
				label: defaults.weekends ? __("Hide Weekends") : __("Show Weekends"),
				size: "xs",
				css_class: "btn-weekend",
			})
		);
	}

	set_localStorage_option(option, value) {
		localStorage.removeItem(option);
		localStorage.setItem(option, value);
	}

	bind() {
		const me = this;
		me.$wrapper.on("click", ".btn-weekend", function () {
			me.cal_options.weekends = !me.cal_options.weekends;
			me.fullCalendar.setOption("weekends", me.cal_options.weekends);
			me.set_localStorage_option("cal_weekends", me.cal_options.weekends);
			me.setup_view_mode_button(me.cal_options);
		});
	}

	// @dokos: dokos renders a secondary-status legend above the calendar grid
	// (Calendar View.secondary_status_field). Upstream has no such header, so
	// a port that takes upstream's calendar.js verbatim drops both methods and
	// leaves the constructor's add_header() call dangling.
	add_header() {
		// @dokos
		this.custom_header = document.createElement("div");
		this.custom_header.className = "calendar-view-header flex flex-between p-3";

		this.legendContainer = document.createElement("div");
		this.legendContainer.className = "pm-legend-container flex align-center";
		this.custom_header.appendChild(this.legendContainer);

		this.list_view.$result[0].parentNode.insertBefore(
			this.custom_header,
			this.list_view.$result[0]
		);
	}

	show_secondary_status_legend() {
		// @dokos
		if (!this.legendContainer || !this.field_map.secondary_status) return;

		frappe.model.with_doctype(this.doctype, () => {
			const meta = frappe.get_meta(this.doctype);
			const statusField = meta.fields.find(
				(f) => f.fieldname === this.field_map.secondary_status
			);

			if (!statusField) return;

			// Clear existing content to prevent duplicates on refresh
			this.legendContainer.innerHTML = "";

			// Create Label Section
			const label = document.createElement("span");
			label.className = "legend-label text-muted mr-3 text-small font-weight-bold";
			label.innerText = `${__(statusField.label)}:`;
			this.legendContainer.appendChild(label);

			// Create List Wrapper
			const statusList = document.createElement("div");
			statusList.className = "flex align-center";
			statusList.style.gap = "2px";

			// Generate Legend Items
			Object.keys(this.secondary_status_color).forEach((status) => {
				const colorClass = this.secondary_status_color[status];
				const item = document.createElement("div");
				item.className = "legend-item flex align-center";

				// Note: Use standard Dokos/Frappe indicator classes for consistency
				item.innerHTML = `
					<span class="indicator-pill ${colorClass} text-xs">
						${__(status)}
					</span>
				`;
				statusList.appendChild(item);
			});

			this.legendContainer.appendChild(statusList);
		});
	}

	get_system_datetime(date) {
		date._offset = moment(date).tz(frappe.sys_defaults.time_zone)._offset;
		return frappe.datetime.convert_to_system_tz(moment(date).locale("en"));
	}

	setup_options(defaults) {
		const me = this;

		this.cal_options = {
			locale: frappe.get_cookie("preferred_language") || frappe.boot.lang || "en",
			plugins: frappe.FullCalendar.LimitedPlugins,
			eventDisplay: "block",
			// @dokos: start first, then longest first, so multi-day and all-day events
			// stay on top of each day as in v4; the list sort order (upstream #41804,
			// used by the attendance calendar) only breaks ties
			eventOrder: ["start", "-duration", "-allDay", "_calendar_order"],
			eventOrderStrict: true,
			// @dokos: a busy month stays one screen high: each day shows the events that fit
			// its cell, then "+N more" opens the full list (as Google, Outlook and Apple do)
			views: {
				dayGridMonth: { dayMaxEvents: true },
			},
			moreLinkContent: (arg) => __("+{0} more", [arg.num]), // @dokos
			// the toolbar is ours (make_toolbar), not FullCalendar's — no
			// more stripping fc-button classes and re-adding them after every
			// re-render
			headerToolbar: false,
			datesSet: (info) => {
				// the title is an es-button now — swap only its label text
				this.$toolbar_title &&
					this.$toolbar_title.find(".es-button__label").text(info.view.title);
				if (this.today_button) {
					// no-op when the visible range already contains today
					// (activeEnd is exclusive)
					const now = new Date();
					this.today_button.prop(
						"disabled",
						info.view.activeStart <= now && now < info.view.activeEnd
					);
				}
			},
			height: "calc(100svh - 220px)",
			editable: true,
			selectable: true,
			selectMirror: true,
			forceEventDuration: true,
			displayEventTime: defaults.display_event_time,
			displayEventEnd: defaults.display_event_end,
			initialView: defaults.initialView,
			weekends: defaults.weekends,
			nowIndicator: true,
			snapDuration: "00:15:00",
			slotDuration: "00:30:00",
			events: function (parameters, callback) {
				return (
					frappe
						.xcall(
							me.get_events_method || "frappe.desk.calendar.get_events",
							me.get_args(parameters.start, parameters.end)
						)
						// @dokos: lets a doctype load related data for all events in one call
						.then((r) => me.extend_events(r || []))
						.then((r) => {
							let events = r || [];
							events = me.prepare_events(events);
							if (!defaults.slots_start_time && !defaults.slots_end_time) {
								me.set_min_max_times(events, {
									min: "10:00:00",
									max: "16:00:00",
									padHours: 1,
								});
							}
							callback(events);
						})
				);
			},
			eventClick: function (info) {
				// edit event description or delete
				const doctype =
					info.event.doctype || info.event.extendedProps.doctype || me.doctype;
				if (frappe.model.can_read(doctype)) {
					frappe.set_route("Form", doctype, info.event.id);
				}
			},
			eventDrop: function (info) {
				me.update_event(info);
				me.close_hover_card(info); // @dokos: Espresso hover card replaces the Bootstrap tooltip
			},
			eventResize: function (info) {
				me.update_event(info);
				me.close_hover_card(info); // @dokos
			},
			select: function (selectionInfo) {
				if (
					selectionInfo.view.type === "dayGridMonth" &&
					selectionInfo.end - selectionInfo.start === 86400000
				) {
					// detect single day click in month view
					return;
				}
				const event = frappe.model.get_new_doc(me.doctype);

				event[me.field_map.start] = me.get_system_datetime(selectionInfo.start);

				if (me.field_map.end) {
					event[me.field_map.end] = me.get_system_datetime(selectionInfo.end);
				}

				if (me.field_map.allDay) {
					event[me.field_map.allDay] = selectionInfo.allDay;

					if (selectionInfo.allDay) {
						const last_second = moment(selectionInfo.end).subtract(1, "seconds");
						event[me.field_map.end] = me.get_system_datetime(last_second.toDate());
					}
				}

				frappe.set_route("Form", me.doctype, event.name);
			},
			dateClick: function (info) {
				if (info.view.type === "dayGridMonth") {
					const $date_cell = $(
						"td[data-date=" + info.date.toISOString().slice(0, 10) + "]"
					);

					if ($date_cell.hasClass("date-clicked")) {
						me.fullCalendar.changeView("timeGridDay", info.date);
						me.$wrapper.find(".date-clicked").removeClass("date-clicked");

						// keep the view pill in sync with the programmatic view
						// change. Silent: double-click navigation is a jump, not a
						// choice of default view, so it isn't persisted.
						me.view_button_group.set_value("timeGridDay", { silent: true });
					}

					me.$wrapper.find(".date-clicked").removeClass("date-clicked");
					$date_cell.addClass("date-clicked");
				}
				return false;
			},
			buttonText: {
				today: __("Today"),
				month: __("Month"),
				week: __("Week"),
				day: __("Day"),
			},
			allDayContent: function () {
				return __("All Day");
			},
			eventDidMount: function (info) {
				// @dokos: upstream (#41804) adds its own `eventDidMount` to render the
				// "<time> · <field> missing" label. The fork already owns this key for the
				// tooltip + event popup, and a second key in the same object literal would
				// silently win over one of the two — so the label is folded in here instead.
				const missing_time = info.event.extendedProps._calendar_missing_time;
				if (missing_time) {
					const $time = $(info.el).find(".fc-event-time");
					// @dokos: the fork's cal_options has no `eventTimeFormat`; upstream reads
					// it straight from cal_options, which would hand FullCalendar an undefined
					// formatter. Reuse the time it already rendered with the fork's defaults.
					const time =
						$time.text() ||
						info.view.calendar.formatDate(info.event.start, {
							hour: "numeric",
							minute: "2-digit",
						});
					$time.text(`${time} · ${missing_time}`);
				}

				// @dokos: the accent bar takes the event's own color (see calendar.scss)
				const accent = info.event.extendedProps._accent_color;
				if (accent) info.el.style.setProperty("--fc-event-accent", accent);

				me.add_hover_card(info); // @dokos: Espresso hover card replaces the Bootstrap tooltip
				me.addEventPopup(info);
			},
			eventWillUnmount: function (info) {
				$(info.el).data("es-hover-card")?.destroy(); // @dokos
				me.removeEventPopup(info);
			},
			slotMinTime: defaults.slots_start_time || "06:00:00",
			slotMaxTime: defaults.slots_end_time || "22:00:00",
			firstDay: defaults.first_day ?? frappe.datetime.get_first_day_of_the_week_index(),
		};

		if (this.options) {
			$.extend(this.cal_options, this.options);
		}
	}

	get_preview_fields() {
		this.preview_fields = this.list_view.meta.fields
			.filter((f) => f.in_list_view === 1 || f.in_preview === 1)
			.reduce((prev, curr) => {
				return Object.assign(prev, { [curr.fieldname]: curr.label });
			}, {});
	}

	// @dokos: preview fields stored in the table, fetched with the events so the hover
	// card can show them. Read from the meta: events can load before get_preview_fields runs.
	get_preview_columns() {
		return this.list_view.meta.fields
			.filter((f) => f.in_list_view === 1 || f.in_preview === 1)
			.filter((f) => frappe.model.is_value_type(f) && !f.is_virtual)
			.map((f) => f.fieldname);
	}

	// @dokos: the doctype's calendar settings, also for a custom Calendar View
	get settings() {
		return frappe.views.calendar[this.doctype];
	}

	// @dokos: extra data is a nice-to-have, the events still render when loading it fails
	async extend_events(events) {
		if (!this.settings?.extend_events) return events;
		try {
			return (await this.settings.extend_events(events)) || events;
		} catch (error) {
			console.error(error);
			return events;
		}
	}

	// @dokos: event hover card (frappe.ui.hover_card), see build_hover_card
	add_hover_card(info) {
		// Registered before the card's own listener: no preview over an open event popover
		info.el.addEventListener("pointerenter", (e) => {
			if (info.el._evpPopover?.is_open) e.stopImmediatePropagation();
		});
		frappe.ui.hover_card(info.el, {
			content: () => this.build_hover_card(info),
			side: "right",
			align: "start",
			open_delay: 300,
		});
	}

	// @dokos
	close_hover_card(info) {
		$(info.el).data("es-hover-card")?.close();
	}

	/**
	 * @dokos: a doctype can replace the card with `get_hover_card(info, calendar)` in its calendar
	 * settings, and reuse `make_hover_card` and `get_preview_rows` to build it.
	 */
	build_hover_card(info) {
		const custom = this.settings?.get_hover_card?.(info, this);
		if (custom) return custom;

		const rows = this.get_preview_rows(info, Object.keys(this.preview_fields || {}));
		return this.make_hover_card(info, [
			...this.get_timed_span_rows(info), // @dokos
			...this.get_status_rows(info, rows),
			...rows,
		]);
	}

	// @dokos: a multi-day timed event is drawn in the all-day row (see prepare_events),
	// which shows no time: the card gives its start and end
	get_timed_span_rows(info) {
		const span = info.event.extendedProps._timed_span;
		if (!span) return [];
		return [
			{ label: __("Start"), value: frappe.datetime.str_to_user(span.start) },
			{ label: __("End"), value: frappe.datetime.str_to_user(span.end) },
		];
	}

	// The status dot is color-only: spell the status out, unless a preview field shows it
	get_status_rows(info, rows) {
		const status_field = this.field_map.secondary_status;
		const status_value = status_field && info.event.extendedProps[status_field];
		if (!status_value || rows.some((row) => row.value === __(String(status_value)))) {
			return [];
		}
		return [
			{
				label: __(frappe.meta.get_label(this.doctype, status_field)),
				value: __(status_value),
			},
		];
	}

	// @dokos: rows: [{ label, value }], where value is a string or a Node. Strings stay plain text.
	make_hover_card(info, rows) {
		const card = document.createElement("div");
		card.className = "calendar-hover-card";

		const title = document.createElement("div");
		title.className = "calendar-hover-card__title";
		title.textContent = info.event.title || "";

		const list = document.createElement("dl");
		list.className = "calendar-hover-card__fields";
		for (const { label, value } of rows) {
			const row = document.createElement("div");
			const term = document.createElement("dt");
			term.textContent = label;
			const content = document.createElement("dd");
			content.append(value);
			row.append(term, content);
			list.append(row);
		}

		card.append(title);
		if (rows.length) card.append(list);
		return card;
	}

	// @dokos
	get_preview_rows(info, fieldnames) {
		return fieldnames
			.filter((fieldname) => info.event.extendedProps[fieldname])
			.map((fieldname) => ({
				label: __(this.preview_fields[fieldname]),
				value: __(String(info.event.extendedProps[fieldname])),
			}));
	}

	get_args(start, end) {
		// @dokos: always send the preview columns, so the hover card can show them
		const fields = [
			...new Set(
				(this.fields || []).concat(
					this.get_preview_columns(),
					this.field_map.start,
					this.field_map.end,
					this.field_map.title,
					"name"
				)
			),
		];
		return {
			doctype: this.doctype,
			start: this.get_system_datetime(start),
			end: this.get_system_datetime(end),
			fields,
			filters: this.list_view.filter_area.get(),
			field_map: this.field_map,
			order_by: this.list_view.sort_selector?.get_sql_string(),
		};
	}

	refresh() {
		this.fullCalendar.refetchEvents();
	}

	prepare_events(events) {
		const me = this;
		return (events || []).map((d, index) => {
			d.id = d.name;
			d._calendar_order = index;
			d.editable = frappe.model.can_write(d.doctype || me.doctype);
			d.classNames = d.classNames || [];

			// do not allow submitted/cancelled events to be moved / extended
			if (d.docstatus && d.docstatus > 0) {
				d.editable = false;
			}

			$.each(me.field_map, function (target, source) {
				d[target] = d[source];
			});

			// @dokos: `no_all_day` (see bookings' Event Slot / Event Slot Booking
			// calendars) opts a calendar out of ever defaulting its events to all-day,
			// even when field_map has no `allDay` entry at all.
			if (
				typeof d.allDay === "undefined" &&
				typeof me.field_map.allDay !== "string" &&
				!me.no_all_day
			) {
				d.allDay = me.field_map.allDay;
			}

			// date-only events (Date fields, no time part) are all-day by
			// nature even when the config doesn't say so; without this the
			// exclusive-end rule below never runs and multi-day events
			// draw one day short (#25193)
			const date_only = (v) => v && !String(v).includes(" ");
			if (!d.allDay && date_only(d.start) && (!d.end || date_only(d.end))) {
				d.allDay = 1;
			}

			if (!me.field_map.convertToUserTz) d.convertToUserTz = 1;

			// convert to user tz
			if (d.convertToUserTz) {
				d.start = frappe.datetime.convert_to_user_tz(d.start);
				d.end = frappe.datetime.convert_to_user_tz(d.end);
			}

			const missing_start = !frappe.datetime.validate(d.start) && d.end;
			const missing_end = d.start && !frappe.datetime.validate(d.end);
			const uses_datetime_fields =
				(missing_start || missing_end) &&
				[me.field_map.start, me.field_map.end].some(
					(fieldname) =>
						frappe.meta.get_docfield(me.doctype, fieldname)?.fieldtype === "Datetime"
				);

			// Timed events with one missing boundary are shown at the known time.
			if (uses_datetime_fields) {
				const missing_field = missing_start ? me.field_map.start : me.field_map.end;
				if (missing_start) d.start = d.end;
				d.end = null;
				d._calendar_missing_time = __("{0} missing", [
					frappe.meta.get_label(me.doctype, missing_field),
				]);
			} else if (missing_start) {
				// show event on single day if start or end date is invalid
				d.start = frappe.datetime.add_days(d.end, -1);
			} else if (missing_end) {
				d.end = frappe.datetime.add_days(d.start, 1);
			}

			if ((d.secondary_status || d.status) && me.secondary_status_color) {
				const status_color = me.secondary_status_color[d.secondary_status || d.status];
				if (status_color) {
					// fc-status-* draws a status dot on the card (see calendar.scss)
					d.classNames.push(status_color, "fc-status", `fc-status-${status_color}`);
				}
			}

			// @dokos: the fork does the exclusive-end conversion through
			// fix_end_date_for_event_render (which round-trips via
			// get_system_datetime) instead of upstream's inline
			// `d.end = add_days(d.end, 1)` — this is the "exclusive-end rule"
			// the all-day inference above exists to reach.
			me.fix_end_date_for_event_render(d);
			me.show_multi_day_as_all_day(d); // @dokos

			// timed events get the accent bar (see calendar.scss)
			if (!d.allDay) {
				d.classNames = (d.classNames || []).concat("timed-event");
			}

			me.prepare_colors(d);

			d.title = frappe.utils.html2text(d.title);

			return d;
		});
	}

	/**
	 * @dokos: a timed event of 24 hours or more is drawn as a bar in the all-day row, as
	 * Google Calendar and Outlook do. In the week view, the time grid would draw it as a
	 * full-height column on each day, which hides the events next to it. The real times are
	 * kept in `_timed_span`: the hover card shows them and get_update_args restores them.
	 */
	show_multi_day_as_all_day(d) {
		if (d.allDay || !frappe.datetime.validate(d.start) || !frappe.datetime.validate(d.end)) {
			return;
		}
		const start = moment(d.start);
		const end = moment(d.end);
		if (end.diff(start, "hours", true) < 24) return;

		d._timed_span = { start: d.start, end: d.end };
		d.allDay = 1;
		// a resize in the all-day row would round the times to whole days
		d.durationEditable = false;
		d.start = start.format("YYYY-MM-DD");
		// FullCalendar's exclusive end, set here rather than by fix_end_date_for_event_render
		// (which runs before): that one converts to the system time zone and can move the
		// end back by a day. An event that ends at midnight does not cover the next day.
		d.end = end.clone().subtract(1, "second").add(1, "day").format("YYYY-MM-DD");
	}

	prepare_colors(d) {
		// espresso color families that have a surface-X-1 / ink-X-7 pair
		const families = [
			"red",
			"green",
			"blue",
			"orange",
			"amber",
			"yellow",
			"gray",
			"purple",
			"pink",
			"cyan",
			"teal",
			"violet",
		];
		// the color picker's swatches — saturated hexes stored on existing
		// documents; render them as their espresso family so old colored
		// events pick up the soft look instead of a solid block
		const swatch_families = {
			"#449cf0": "blue",
			"#ecad4b": "amber",
			"#29cd42": "green",
			"#761acb": "purple",
			"#cb2929": "red",
			"#ed6396": "pink",
			"#4463f0": "violet",
			"#ec864b": "orange",
			"#4f9dd9": "cyan",
			"#39e4a5": "teal",
			"#b4cd29": "yellow",
		};

		const apply_family = (name) => {
			// "dark-green" was a color in the old palette
			if (name === "dark-green") name = "green";
			if (!families.includes(name)) name = "blue";
			// tokens instead of resolved hexes, so events flip in dark mode
			// @dokos: surface-3 / ink-9 instead of surface-1 / ink-7: categories stay
			// apart at a glance and every family passes WCAG AA (4.5:1) in both themes
			d.backgroundColor = `var(--surface-${name}-3)`; // @dokos
			d.textColor = `var(--ink-${name}-9)`; // @dokos
			// @dokos: the accent bar keeps the family's full color; the text color is
			// too dark to tell families apart
			d._accent_color = `var(--ink-${name}-6)`;
		};

		// known hexes (picker swatches, old standard palette) map to a
		// family; for hand-picked hexes, synthesize a family-style pair
		// from the hex itself — a barely-tinted surface and a text color
		// pulled toward ink. Mixing with tokens keeps them dark-mode aware.
		const apply_hex = (hex) => {
			hex = hex.toLowerCase();
			const family = swatch_families[hex] || frappe.ui.color.get_color_name(hex);
			if (family) {
				apply_family(family);
			} else {
				// @dokos: a stronger tint (35% instead of 14%) and a darker text, for
				// the same reason as the family pair above
				d.backgroundColor = `color-mix(in oklab, ${hex} 35%, var(--surface-base))`; // @dokos
				d.textColor = `color-mix(in oklab, ${hex} 35%, var(--ink-gray-9))`; // @dokos
				// @dokos: the accent bar keeps the hex almost pure; the text color above is
				// mostly ink, so every hand-picked color looked black in the bar
				d._accent_color = `color-mix(in oklab, ${hex} 85%, var(--ink-gray-9))`;
			}
		};

		if (this.get_css_class) {
			let color_name = this.get_css_class(d);
			// color_map keeps the old semantic names (danger, success, ...) working
			color_name = this.color_map[color_name] || color_name || "blue";

			if (!color_name.startsWith("#")) {
				apply_family(color_name);
			} else if (frappe.ui.color.validate_hex(color_name)) {
				apply_hex(color_name);
			} else {
				apply_family("blue");
			}
		} else if (d.color && frappe.ui.color.validate_hex(d.color)) {
			apply_hex(d.color);
		} else {
			apply_family("blue");
		}

		// @dokos: outline the event instead of filling it (see calendar.scss); the ink
		// color becomes the border and stays readable as text. A tentative event is
		// outlined under either style, so it never passes for a filled one
		const is_tentative = this.is_tentative_event?.(d);
		if (is_tentative || frappe.views.is_outlined_event(this.event_color_style, d)) {
			d.borderColor = d.textColor;
			d.backgroundColor = "var(--card-bg)";
			d.classNames = (d.classNames || []).concat(
				is_tentative ? ["fc-event--outlined", "fc-event--tentative"] : "fc-event--outlined"
			);
		}

		return d;
	}

	update_event(info) {
		var me = this;
		let firstEvent = info.event;
		if (info.relatedEvents && info.relatedEvents[0]) {
			// let ok = false;
			// const dialog = new frappe.ui.Dialog();
			// me.refresh();
			const maybeFirst = info.relatedEvents[0];
			if (maybeFirst.start < firstEvent.start) {
				firstEvent = maybeFirst;
			}
		}
		frappe.model.remove_from_locals(
			firstEvent.extendedProps?.doctype || me.doctype,
			firstEvent.id
		);
		return frappe.call({
			method: me.update_event_method || "frappe.desk.calendar.update_event",
			args: me.get_update_args(firstEvent),
			callback: function (r) {
				if (r.exc) {
					frappe.show_alert(__("Unable to update event"));
					info.revert();
				} else {
					// @dokos: a multi-day timed event dropped in the time grid needs its
					// real duration back
					if (firstEvent.extendedProps?.rrule || firstEvent.extendedProps?._timed_span) {
						// Fetch some instances of the recurring event that might
						// be missing because they were out of the displayed range
						// but now should be displayed because the recurring event
						// was moved to an earlier date.
						me.refresh();
					}
				}
			},
			error: function () {
				info.revert();
			},
		});
	}

	get_update_args(event) {
		const me = this;
		let args = {
			name: event.id,
		};

		// @dokos: a multi-day timed event drawn in the all-day row keeps its times
		const span = event.extendedProps?._timed_span;
		if (span) {
			return this.get_timed_span_update_args(event, span, args);
		}

		args[this.field_map.start] = me.get_system_datetime(event.start);

		if (this.field_map.allDay) args[this.field_map.allDay] = event.allDay;

		if (this.field_map.end) {
			if (!event.end) {
				event.end = event.start.add(1, "hour");
			}

			args[this.field_map.end] = me.get_system_datetime(event.end);

			if (args[this.field_map.allDay]) {
				args[this.field_map.end] = moment(event.end).subtract(1, "seconds");
			}
		}

		args.doctype = event.doctype || this.doctype;

		return { args: args, field_map: this.field_map };
	}

	/**
	 * @dokos: moved in the all-day row, the event shifts by whole days and keeps its start
	 * time; dropped in the time grid, it starts there. Either way it keeps its duration and
	 * stays a timed event.
	 */
	get_timed_span_update_args(event, span, args) {
		const old_start = moment(span.start);
		let start = moment(event.start);
		if (event.allDay) {
			const days = start
				.clone()
				.startOf("day")
				.diff(old_start.clone().startOf("day"), "days");
			start = old_start.clone().add(days, "days");
		}
		const end = start.clone().add(moment(span.end).diff(old_start));

		args[this.field_map.start] = this.get_system_datetime(start);
		if (this.field_map.end) args[this.field_map.end] = this.get_system_datetime(end);
		if (this.field_map.allDay) args[this.field_map.allDay] = 0;
		args.doctype = event.doctype || this.doctype;

		return { args: args, field_map: this.field_map };
	}

	fix_end_date_for_event_render(event) {
		if (event.allDay) {
			// We use inclusive end dates. This workaround fixes the rendering of events
			event.end = event.end
				? this.get_system_datetime(moment(event.end).add(1, "day"))
				: null;
		}
	}

	async addEventPopup(info) {
		if (!this.eventPopupManager) {
			this.eventPopupManager = new EventPopupManager({
				doctype: this.doctype,
				container: this.$wrapper.get(0),
				// @dokos: status badge in the popover, and no hover card over it
				status_field: this.field_map.secondary_status,
				status_colors: this.secondary_status_color,
				on_open: (event_info) => this.close_hover_card(event_info),
			});
			await this.eventPopupManager.setup();
		}

		this.eventPopupManager.addEventPopup(info);
	}

	removeEventPopup(info) {
		this.eventPopupManager?.removeEventPopup(info);
	}

	set_min_max_times(events, opts = {}) {
		const minTimes = [];
		const maxTimes = [];
		for (const event of events) {
			if (!event.allDay) {
				const a = formatHms(event.start);
				const b = formatHms(event.end);
				if (a > b) {
					minTimes.push("00:00:00");
					maxTimes.push("24:00:00");
					break;
				}
				minTimes.push(a);
				maxTimes.push(b);
			}
		}

		if (opts.min) {
			minTimes.push(opts.min);
		}
		if (opts.max) {
			maxTimes.push(opts.max);
		}

		if (minTimes.length) {
			let minTime = minTimes.sort()[0];
			minTime = roundTime(minTime, Math.floor, -(opts.padHours || 0));
			this.fullCalendar.setOption("slotMinTime", minTime);
		}
		if (maxTimes.length) {
			let maxTime = maxTimes.sort()[maxTimes.length - 1];
			maxTime = roundTime(maxTime, Math.ceil, opts.padHours || 0);
			this.fullCalendar.setOption("slotMaxTime", maxTime);
		}

		function roundTime(time, func = Math.round, incr = 0) {
			let [hour, minute] = time.split(":").map(Number);
			minute = func(minute / 15) * 15;
			if (minute >= 60) {
				hour++;
				minute = 0;
			}
			hour = Math.min(Math.max(hour + incr, 0), 24);
			if (hour >= 24) {
				return "24:00:00";
			}
			hour = hour.toString().padStart(2, "0");
			minute = minute.toString().padStart(2, "0");
			return `${hour}:${minute}:00`;
		}

		function formatHms(str) {
			return new Date(str).toTimeString().slice(0, 8);
		}
	}
};
