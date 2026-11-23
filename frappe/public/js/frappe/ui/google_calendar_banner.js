// Copyright (c) 2026, Dokos SAS and contributors
// For license information, please see license.txt

/**
 * @dokos: tells a user that one of their Google Calendars stopped syncing because Google
 * refused its authorization, and offers to reconnect or disable it.
 *
 * The calendars come from `frappe.boot.disconnected_google_calendars` and are refreshed by
 * the `google_calendar_disconnected` / `google_calendar_reconnected` realtime events.
 * Reconnect and Disable are only offered when the server says the user may edit the
 * calendar (`can_manage`); the server checks the same permission again on each call.
 */

frappe.provide("frappe.integrations.google_calendar");

const GCAL_METHOD = "frappe.integrations.doctype.google_calendar.google_calendar";
const LATER_KEY = "google_calendar_banner_later";
const LATER_DELAY_MS = 24 * 60 * 60 * 1000;

Object.assign(frappe.integrations.google_calendar, {
	is_disconnected(doc) {
		return ["Disconnected", "Calendar not found"].includes(doc.authorization_status);
	},

	reconnect(name) {
		return frappe
			.xcall(`${GCAL_METHOD}.reconnect`, {
				g_calendar: name,
				redirect_to: window.location.pathname + window.location.search,
			})
			.then((r) => window.open(r.url));
	},

	disable(name) {
		return new Promise((resolve) => {
			frappe.confirm(
				__(
					"Stop syncing Google Calendar {0}? It can be enabled again from its settings.",
					[frappe.utils.escape_html(name)]
				),
				() =>
					frappe
						.xcall(`${GCAL_METHOD}.disable_calendar`, { g_calendar: name })
						.then(() => {
							frappe.show_alert({
								message: __("Google Calendar {0} is disabled.", [
									frappe.utils.escape_html(name),
								]),
								indicator: "green",
							});
							frappe.integrations.google_calendar.banner.remove(name);
						})
						.finally(resolve),
				resolve
			);
		});
	},
});

class GoogleCalendarBanner {
	constructor() {
		this.calendars = frappe.boot.disconnected_google_calendars || [];
		this.$wrapper = $('<div class="google-calendar-banners container"></div>').insertBefore(
			"#body"
		);

		frappe.realtime.on("google_calendar_disconnected", () => this.refresh());
		frappe.realtime.on("google_calendar_reconnected", (data) => this.remove(data.name));
		this.render();
	}

	refresh() {
		frappe.xcall(`${GCAL_METHOD}.get_my_disconnected_calendars`).then((calendars) => {
			this.calendars = calendars || [];
			this.render();
		});
	}

	remove(name) {
		this.calendars = this.calendars.filter((calendar) => calendar.name !== name);
		this.render();
	}

	render() {
		this.$wrapper.empty();
		this.calendars
			.filter((calendar) => !this.is_postponed(calendar.name))
			.forEach((calendar) => this.$wrapper.append(this.make_alert(calendar)));
		this.$wrapper.toggleClass("py-2", Boolean(this.$wrapper.children().length));
	}

	make_alert(calendar) {
		const google_calendar = frappe.integrations.google_calendar;
		const since = calendar.authorization_failed_on
			? frappe.datetime.str_to_user(calendar.authorization_failed_on)
			: "";
		const title =
			calendar.authorization_status === "Calendar not found"
				? __("Google can no longer find your Google Calendar {0}.", [
						calendar.calendar_name,
				  ])
				: __("Your Google Calendar {0} is disconnected.", [calendar.calendar_name]);
		const description = calendar.can_manage
			? __("Events have not been synced since {0}. Reconnect it to sync them again.", [
					since,
			  ])
			: __(
					"Events have not been synced since {0}. Ask your administrator to reconnect it.",
					[since]
			  );

		const later = frappe.ui.button({
			label: __("Remind me later"),
			variant: "ghost",
			size: "md",
			onclick: () => {
				this.postpone(calendar.name);
				this.render();
			},
		});

		return frappe.ui.alert({
			title,
			description,
			theme: "yellow",
			primary_action: calendar.can_manage
				? {
						label: __("Reconnect Google"),
						onclick: () => google_calendar.reconnect(calendar.name),
				  }
				: null,
			secondary_action: calendar.can_manage
				? {
						label: __("Disable"),
						onclick: () => google_calendar.disable(calendar.name),
				  }
				: null,
			footer: later,
			css_class: "mb-2",
		});
	}

	get_postponed() {
		try {
			return JSON.parse(localStorage.getItem(LATER_KEY) || "{}");
		} catch {
			return {};
		}
	}

	is_postponed(name) {
		return Date.now() - (this.get_postponed()[name] || 0) < LATER_DELAY_MS;
	}

	postpone(name) {
		const postponed = this.get_postponed();
		postponed[name] = Date.now();
		localStorage.setItem(LATER_KEY, JSON.stringify(postponed));
	}
}

frappe.ui.setup_google_calendar_banner = function () {
	if (frappe.session.user === "Guest" || !$("#body").length) return;
	frappe.integrations.google_calendar.banner = new GoogleCalendarBanner();
};
