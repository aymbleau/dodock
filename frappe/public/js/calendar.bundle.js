import { Calendar as FullCalendar } from "@fullcalendar/core";
import dayGridPlugin from "@fullcalendar/daygrid";
import listPlugin from "@fullcalendar/list";
import timeGridPlugin from "@fullcalendar/timegrid";
import interactionPlugin from "@fullcalendar/interaction";
import adaptivePlugin from "@fullcalendar/adaptive";
import resourceTimelinePlugin from "@fullcalendar/resource-timeline";
import resourceTimeGridPlugin from "@fullcalendar/resource-timegrid";
import allLocales from "@fullcalendar/core/locales-all";

frappe.FullCalendar = FullCalendar;
frappe.FullCalendar.Plugins = [dayGridPlugin, listPlugin, timeGridPlugin, interactionPlugin];
// @dokos: plugin sets for the calendar view, the Planning view and the bookings app
frappe.FullCalendar.LimitedPlugins = [dayGridPlugin, timeGridPlugin, interactionPlugin];
frappe.FullCalendar.ResourcesPlugins = [
	resourceTimelinePlugin,
	interactionPlugin,
	adaptivePlugin,
	resourceTimeGridPlugin,
];
frappe.FullCalendar.locales = allLocales;
