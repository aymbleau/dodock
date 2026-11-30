// Copyright (c) 2018, Frappe Technologies Pvt. Ltd. and Contributors
// MIT License. See license.txt

import "./resource_dropdown.html";
import "./resource_header.html";
import "../calendar/calendar_print";
import "./resource_event.html";
import { EventPopupManager } from "../calendar/event_popup.js";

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

frappe.views.PlanningView = class PlanningView extends frappe.views.ListView {
	static load_last_view() {
		const route = frappe.get_route();
		if (route.length === 3) {
			const doctype = route[1];
			const user_settings = frappe.get_user_settings(doctype)["Calendar"] || {};
			route.push(user_settings.calendar || "default");
			frappe.route_flags.replace_route = true;
			frappe.set_route(route);
			return true;
		} else {
			return false;
		}
	}

	toggle_result_area() {}

	get view_name() {
		// __("Planning")
		return "Planning";
	}

	setup_page() {
		this.hide_page_form = false;
		super.setup_page();
	}

	setup_defaults() {
		super.setup_defaults();
		this.page_title = __("{0} Planning", [this.page_title]);
		this.calendar_settings = frappe.views.calendar[this.doctype] || {};
		this.calendar_name = frappe.get_route()[3];
		this._resources_dropdown_setup = false;
		this.resource = null;
		this.resource_label = null;
		this.get_resources_method = this.calendar_settings.get_resources_method || null;
	}

	get_view_settings() {
		return {};
	}

	async setup_resources() {
		return frappe
			.call({
				method: "frappe.desk.calendar.get_resources_for_doctype",
				args: {
					doctype: this.doctype,
				},
			})
			.then((res) => {
				const resources = Array.isArray(this.calendar_settings?.excluded_resources)
					? res.message.filter(
							(r) => !this.calendar_settings.excluded_resources.includes(r.id)
					  )
					: res.message;
				if (!this.resource) {
					if (
						this.calendar_settings.default_resource &&
						resources
							.map((r) => r.id)
							.includes(this.calendar_settings.default_resource)
					) {
						this.resource = this.calendar_settings.default_resource;
						this.resource_label = resources.filter(
							(r) => r.id == this.calendar_settings.default_resource
						)[0].title;
					} else {
						this.resource = resources[0].id;
						this.resource_label = resources[0].title;
					}
				}
				return this.setup_dropdown_for_resources(resources);
			});
	}

	before_refresh() {
		super.before_refresh();

		this.setup_resources();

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

		this.load_lib
			.then(() => this.get_calendar_preferences())
			.then((options) => {
				this.calendar = new frappe.views.Planning(options);
			});
	}

	get_calendar_preferences() {
		const options = {
			doctype: this.doctype,
			parent: this.$result,
			page: this.page,
			list_view: this,
		};
		const calendar_name = this.calendar_name;

		return new Promise((resolve) => {
			if (calendar_name.toLowerCase() === "default") {
				Object.assign(options, frappe.views.calendar[this.doctype]);
				resolve(options);
			} else {
				frappe.model.with_doc("Calendar View", calendar_name, () => {
					const doc = frappe.get_doc("Calendar View", calendar_name);
					if (!doc) {
						frappe.show_alert(
							__("{0} is not a valid Calendar. Redirecting to default Planning.", [
								calendar_name.bold(),
							])
						);
						frappe.set_route("List", this.doctype, "Planning", "default");
						return;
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
						},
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

	setup_dropdown_for_resources(resources) {
		if (this._resources_dropdown_setup || !resources || !resources.length) return;
		this._resources_dropdown_setup = true;

		const placeholder = __("Group Planning By");
		resources.forEach((r) => {
			this.page.add_inner_button(
				r.title,
				() => {
					this.resource = r.id;
					this.resource_label = r.title;
					if (this.calendar) {
						this.calendar.fullcalendar.setOption(
							"resourceAreaColumns",
							this.calendar.get_resource_area_columns()
						);
						this.calendar.refresh();
					}
				},
				placeholder
			);
		});
	}
};

frappe.views.Planning = class frappePlanning {
	/** @type {frappe.views.PlanningView} */
	list_view = null;

	constructor(options) {
		Object.assign(this, options);
		this.event_color_style = frappe.views.get_event_color_style(this.event_color_style); // @dokos

		this.fullcalendar = null;
		this.calendar_defaults =
			this.calendar_defaults && Object.keys(this.calendar_defaults)
				? this.calendar_defaults
				: {};

		this.get_default_options();

		this.color_map = {
			danger: "red",
			success: "green",
			warning: "orange",
			default: "blue",
		};
	}

	set field_map(v) {
		this._field_map = v;
	}

	get field_map() {
		const fm = {}; // new object
		if (this._field_map) {
			Object.assign(fm, this._field_map);
		} else {
			fm.id = "name";
			fm.start = "start";
			fm.end = "end";
			fm.allDay = "all_day";
		}
		fm.resourceId = this.resource;
		return fm;
	}

	get resource() {
		return this.list_view.resource;
	}

	get_default_options() {
		return new Promise((resolve) => {
			let initialView = localStorage.getItem("cal_initialView");
			if (initialView) {
				initialView = initialView
					.replace("dayGrid", "resourceTimeline")
					.replace("timeGrid", "resourceTimeline");
			}
			let weekends = localStorage.getItem("cal_weekends");
			let defaults = {
				initialView: initialView ? initialView : "resourceTimelineDay",
				weekends: weekends ? weekends : true,
				eventMaxStack: 12,
				filterResourcesWithEvents:
					localStorage.getItem("planning_hide_empty_resources") === "1",
			};
			resolve(defaults);
		}).then((defaults) => {
			Object.assign(this.calendar_defaults, defaults);
			this.make_page();
			this.setup_options(this.calendar_defaults);
			this.make();
			this.setup_view_mode_button(this.calendar_defaults);
			this.bind();
		});
	}

	make_page() {
		frappe.views.Calendar.prototype.make_page.call(this);
	}

	make() {
		this.$wrapper = this.parent;
		this.$cal = $("<div>").appendTo(this.$wrapper);
		this.footnote_area = frappe.utils.set_footnote(
			this.footnote_area,
			this.$wrapper,
			__("Select or drag across time slots to create a new event.")
		);
		this.footnote_area.addClass("px-4 pb-4").css({
			"border-top": "0px",
		});

		this.fullcalendar = new frappe.FullCalendar(this.$cal[0], this.cal_options);
		this.fullcalendar.render();

		this.$wrapper.find(".fc-today-button").prepend(frappe.utils.icon("today"));

		this.$wrapper.css("--resource-row-height", "48px");
	}

	setup_view_mode_button(defaults) {
		const me = this;
		$(me.footnote_area).find(".btn-weekend").detach();
		const btnTitle = defaults.weekends ? __("Hide Weekends") : __("Show Weekends");
		const btn = `<button class="btn btn-default btn-xs btn-weekend">${btnTitle}</button>`;
		me.footnote_area.append(btn);

		$(me.footnote_area).find(".btn-empty-resources").detach();
		const emptyTitle = defaults.filterResourcesWithEvents
			? __("Show Empty Rows")
			: __("Hide Empty Rows");
		me.footnote_area.append(
			`<button class="btn btn-default btn-xs btn-empty-resources ml-2">${emptyTitle}</button>`
		);
	}

	set_localStorage_option(option, value) {
		localStorage.removeItem(option);
		localStorage.setItem(option, value);
	}

	bind() {
		const me = this;
		const btn_group = me.$wrapper.find(".fc-button-group");
		btn_group.on("click", ".fc-button", function () {
			// Find class like fc-*-button
			let value = $(this)
				.attr("class")
				?.match(/fc-\w+-button/g)?.[0]
				?.split("-")?.[1];
			value = value.replace("resourceTimeline", "timeGrid").replace("dayGrid", "timeGrid");
			me.set_localStorage_option("cal_initialView", value);
		});

		me.$wrapper.on("click", ".btn-weekend", function () {
			me.cal_options.weekends = !me.cal_options.weekends;
			me.fullcalendar.setOption("weekends", me.cal_options.weekends);
			me.set_localStorage_option("cal_weekends", me.cal_options.weekends);
			me.setup_view_mode_button(me.cal_options);
		});
		me.$wrapper.on("click", ".btn-empty-resources", function () {
			me.cal_options.filterResourcesWithEvents = !me.cal_options.filterResourcesWithEvents;
			me.fullcalendar.setOption(
				"filterResourcesWithEvents",
				me.cal_options.filterResourcesWithEvents
			);
			me.set_localStorage_option(
				"planning_hide_empty_resources",
				me.cal_options.filterResourcesWithEvents ? "1" : "0"
			);
			me.setup_view_mode_button(me.cal_options);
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
			plugins: frappe.FullCalendar.ResourcesPlugins,
			schedulerLicenseKey: frappe.boot.fullcalendar_scheduler_licence_key,
			initialView: "resourceTimelineWeek",
			headerToolbar: {
				left: "resourceTimelineDay,resourceTimelineWeek,resourceTimelineMonth resourceTimeGridDay",
				center: "prev,title,next",
				right: "today",
			},
			height: "auto",
			editable: true,
			selectable: true,
			selectMirror: true,
			forceEventDuration: true,
			weekends: true,
			nowIndicator: true,
			resourceAreaColumns: this.get_resource_area_columns(),
			resources: function (parameters, callback) {
				return frappe
					.xcall(me.get_resources_method || "frappe.desk.calendar.get_resource_ids", {
						doctype: me.doctype,
						resource: me.resource,
						filters: me.list_view.filter_area.get(),
					})
					.then((r) => {
						if (!r.length) {
							r.push({ id: null, title: __("None") });
						}
						callback(r);
					});
			},
			events: function (parameters, callback) {
				return frappe
					.xcall(
						me.get_events_method || "frappe.desk.calendar.get_events",
						me.get_args(parameters.start, parameters.end)
					)
					.then((r) => {
						let events = r || [];
						events = me.prepare_events(events);
						events = me.postprocess_events(events);
						callback(events);
					});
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
				$(info.el).tooltip("dispose");
			},
			eventResize: function (info) {
				me.update_event(info);
				$(info.el).tooltip("dispose");
			},
			select: function (selectionInfo) {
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

				if (me.resource) {
					if (me.resource === "_assign") {
						if (String(selectionInfo.resource.id) != "null") {
							event[me.resource] = JSON.stringify([selectionInfo.resource.id]);
						}
					} else {
						event[me.resource] = selectionInfo.resource.id;
					}
				}

				frappe.set_route("Form", me.doctype, event.name);
			},
			dateClick: function (info) {
				if (info.view.type === "resourceTimelineMonth") {
					me.fullcalendar.changeView("resourceTimelineDay");
					me.fullcalendar.gotoDate(info.date);

					// update "active view" btn
					me.$wrapper.find(".fc-dayGridMonth-button").removeClass("active");
					me.$wrapper.find(".fc-timeGridDay-button").addClass("active");
				}
				return false;
			},
			buttonText: {
				today: __("Today"),
				month: __("Month"),
				week: __("Week"),
				day: __("Day"),
				resourceTimeGridDay: __("Vertical"),
			},
			eventDidMount: (info) => {
				const func = this.list_view.calendar_settings?.resourceView?.eventDidMount;
				if (typeof func === "function") {
					const res = func(this, info);
					if (res) {
						return res;
					}
				}
				$(info.el).tooltip({
					title: frappe.utils.html2text(info.event.title),
					placement: "auto",
				});

				me.setupEventContent(info);
				me.addEventPopup(info);
			},
			eventWillUnmount: function (info) {
				$(info.el).tooltip("dispose");
				me.removeEventPopup(info);
			},
			firstDay: defaults.first_day ?? frappe.datetime.get_first_day_of_the_week_index(),
			slotMinTime: defaults.slots_start_time || "06:00:00",
			slotMaxTime: defaults.slots_end_time || "22:00:00",
			expandRows: true,
			refetchResourcesOnNavigate: true,
			resourceAreaWidth: "20%",
			slotMinWidth: 100,
			...defaults,
		};

		if (this.planning_options || this.options) {
			$.extend(this.cal_options, this.planning_options || this.options);
		}
	}

	get_args(start, end) {
		return {
			doctype: this.doctype,
			start: this.get_system_datetime(start),
			end: this.get_system_datetime(end),
			filters: this.list_view.filter_area.get(),
			field_map: this.field_map,
			fields: [this.resource],
		};
	}

	refresh() {
		this.fullcalendar.unselect();
		this.fullcalendar.updateSize();
		this.fullcalendar.refetchResources();
		this.fullcalendar.refetchEvents();
	}

	prepare_events(events) {
		const me = this;
		return (events || []).map((d) => {
			d.id = d.name;
			d.editable = frappe.model.can_write(d.doctype || me.doctype);
			d.classNames = d.classNames || [];

			// do not allow submitted/cancelled events to be moved / extended
			if (d.docstatus && d.docstatus > 0) {
				d.editable = false;
			}

			$.each(me.field_map, function (target, source) {
				d[target] = d[source];
			});

			if (!me.field_map.allDay && !me.no_all_day) {
				d.allDay = true;
			}
			if (!me.field_map.convertToUserTz) d.convertToUserTz = true;

			// convert to user tz
			if (d.convertToUserTz) {
				d.start = frappe.datetime.convert_to_user_tz(d.start);
				d.end = frappe.datetime.convert_to_user_tz(d.end);
			}

			// show event on single day if start or end date is invalid
			if (!frappe.datetime.validate(d.start) && d.end) {
				d.start = frappe.datetime.add_days(d.end, -1);
			}

			if (d.start && !frappe.datetime.validate(d.end)) {
				d.end = frappe.datetime.add_days(d.start, 1);
			}

			me.fix_end_date_for_event_render(d);
			me.prepare_colors(d);

			d.title = frappe.utils.html2text(d.title);

			return d;
		});
	}

	postprocess_events(events) {
		const resource = this.list_view.resource;
		if (resource === "_assign") {
			const output = [];
			for (const event of events) {
				let assigned_users = [];
				try {
					const parsed = JSON.parse((event[resource] ?? event.resourceId) || "[]");
					if (Array.isArray(parsed)) {
						assigned_users = parsed;
					}
				} catch (e) {
					console.warn(e);
				}
				if (!assigned_users.length) {
					assigned_users = [null];
				}
				for (const assigned_user of assigned_users) {
					output.push({
						...event,
						id: event.id,
						groupId: event.id,
						resourceId: assigned_user,
						[resource]: assigned_user,
					});
				}
			}
			return output;
		}
		return events;
	}

	prepare_colors(d) {
		let color, color_name;

		if (this.get_css_class) {
			color_name = this.color_map[this.get_css_class(d)] || "blue";

			if (color_name.startsWith("#")) {
				color_name = frappe.ui.color.validate_hex(color_name) ? color_name : "blue";
			}

			d.backgroundColor = frappe.ui.color.get(color_name, "extra-light");
			d.borderColor = frappe.ui.color.get(color_name, "extra-light");
			d.textColor = frappe.ui.color.get(color_name, "dark");
		} else {
			color = d.color;
			if (!frappe.ui.color.validate_hex(color) || !color) {
				color = color
					? frappe.ui.color.get_color_shade(color, "default")
					: undefined || frappe.ui.color.get("blue", "default");
			}
			d.backgroundColor = color;
			d.borderColor = color;
			d.textColor = frappe.ui.color.get_contrast_color(color);
		}

		// @dokos: outline the event instead of filling it (see calendar.scss). A
		// tentative event is outlined under either style, so it never passes for a filled one
		const is_tentative = this.is_tentative_event?.(d);
		if (is_tentative || frappe.views.is_outlined_event(this.event_color_style, d)) {
			// the css class branch fills with an extra-light shade: outline with the full color
			d.borderColor = color_name
				? frappe.ui.color.get(color_name, "default")
				: d.backgroundColor;
			d.backgroundColor = "var(--card-bg)";
			d.textColor = "var(--text-color)";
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

		const updated_args = me.get_update_args(firstEvent);
		if (this.resource) {
			if (info.newResource?.id) {
				let resourceValue = info.newResource?.id;
				if (this.resource === "_assign" && String(resourceValue) == "null") {
					resourceValue = null;
				}
				updated_args.args[this.resource] = resourceValue;
			} else {
				delete updated_args.args[this.resource];
				delete updated_args.field_map.resourceId;
			}
		}

		function setLoading(isLoading = true) {
			info.el.style.cursor = isLoading ? "wait" : "pointer";
			info.el.style.opacity = isLoading ? 0.5 : "unset";
		}
		if (info.el.style.cursor === "wait") {
			return info.revert();
		}

		setLoading(true);
		return frappe.call({
			method: me.update_event_method || "frappe.desk.calendar.update_event",
			args: updated_args,
			callback: function (r) {
				setLoading(false);
				if (r.exc) {
					frappe.show_alert(__("Unable to update event"));
					info.revert();
				} else {
					if (firstEvent.extendedProps?.rrule) {
						// Fetch some instances of the recurring event that might
						// be missing because they were out of the displayed range
						// but now should be displayed because the recurring event
						// was moved to an earlier date.
						me.refresh();
					}
				}
			},
			error: function (e) {
				console.warn(e);
				setLoading(false);
				info.revert();
			},
		});
	}

	get_update_args(event) {
		const me = this;
		let args = {
			name: event.id,
		};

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

	fix_end_date_for_event_render(event) {
		if (event.allDay) {
			// We use inclusive end dates. This workaround fixes the rendering of events
			event.end = event.end
				? this.get_system_datetime(moment(event.end).add(1, "day"))
				: null;
		}
	}

	get_resource_area_columns() {
		return [
			{
				headerContent: __(this.list_view.resource_label),
				field: "title",
				width: "100%",
				cellContent: (arg) => {
					const func =
						this.list_view.calendar_settings?.resourceView?.resourceCellContent;
					if (typeof func === "function") {
						const res = func(this, arg);
						if (res) {
							return res;
						}
					}
					const html = frappe.render_template("resource_header", {
						arg: arg,
						planning: this,
					});
					return { html };
				},
			},
		];
	}

	async addEventPopup(info) {
		if (!this.eventPopupManager) {
			this.eventPopupManager = new EventPopupManager({
				doctype: this.doctype,
				container: this.$wrapper.get(0),
				on_open: (event_info) => $(event_info.el).tooltip("hide"),
			});
			await this.eventPopupManager.setup();
		}

		this.eventPopupManager.addEventPopup(info);
	}

	removeEventPopup(info) {
		this.eventPopupManager?.removeEventPopup(info);
	}

	setupEventContent(info) {
		const el = info.el.querySelector(".fc-event-main");
		el.classList.add("resource-event--main");
		el.innerHTML = frappe.render_template("resource_event", {
			event: info.event,
			doc: info.event.extendedProps,
		});
	}
};
