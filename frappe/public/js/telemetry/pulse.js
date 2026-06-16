// The pulse client lives in one place — pulse's CDN — and desk loads it at
// runtime, same as frappe-ui apps. There's no bundled framework copy to keep in
// sync. Telemetry already depends on pulse being reachable (that's where events
// POST), so loading the client from there adds no new failure mode.
const DEFAULT_PULSE_CLIENT_URL = "https://pulse.m.frappe.cloud/assets/pulse/js/pulse_client.js";

class PulseProvider {
	constructor() {
		this.enabled = false;
		this.client = null;
		this.pending = [];
	}

	is_enabled() {
		return frappe.boot.telemetry_provider?.includes("pulse") && frappe.boot.enable_telemetry;
	}

	async init() {
		if (!this.is_enabled()) return;
		this.enabled = true;

		// Attach synchronously so route changes during the async client load aren't
		// missed; the captured events are buffered until the client is ready.
		this.register_pageview_handler();

			// Send remaining events on unload
			window.addEventListener("beforeunload", () => {
				const events = this.eq?.getBufferedEvents?.() || [];
				if (events.length) this.sendBeacon(events);
			});

			this.register_pageview_handler();
		} catch (error) {
			// Remote client failed to load: stop buffering and drop the provider.
			this.enabled = false;
			this.pending = [];
		}
	}

	register_pageview_handler() {
		const site_age = frappe.boot.telemetry_site_age;
		if (site_age && site_age > 15) {
			return;
		}

		frappe.router.on("change", () => {
			this.capture("pageview", "frappe", { route: this.scrub_route(frappe.get_route()) });
		});
	}

	scrub_route(route) {
		if (!route?.length) return "";

		// Document names can be PII. Replace them with a placeholder.
		// In a Form route (e.g. ["Form", "Sales Order", "SO-0001"]) the
		// document name is at index 2.
		if (route[0] === "Form" && route.length >= 3 && route[2] !== route[1]) {
			route = [...route];
			route[2] = "*";
		}

		return route.join("/");
	}

	capture(event, app, props) {
		if (!this.enabled) return;

		this.eq.add({
			event_name: event,
			app: app,
			properties: props,
			user: frappe.session?.user,
			captured_at: new Date().toISOString(),
		});
	}

	flush_pending() {
		// Drain events captured during the import window.
		this.pending.forEach(([event, app, props]) => this.client.capture(event, app, props));
		this.pending = [];
	}

	register_pageview_handler() {
		const site_age = frappe.boot.telemetry_site_age;
		if (site_age && site_age > 15) {
			return;
		}

		frappe.router.on("change", () => {
			this.capture("pageview", "frappe", { route: this.scrub_route(frappe.get_route()) });
		});
	}

	scrub_route(route) {
		if (!route?.length) return "";

		// Document names can be PII. Replace them with a placeholder.
		// In a Form route (e.g. ["Form", "Sales Order", "SO-0001"]) the
		// document name is at index 2.
		if (route[0] === "Form" && route.length >= 3 && route[2] !== route[1]) {
			route = [...route];
			route[2] = "*";
		}

		return route.join("/");
	}

	capture(event, app, props) {
		if (!this.enabled) return;
		if (this.client) {
			this.client.capture(event, app, props);
		} else {
			this.pending.push([event, app, props]);
		}
	}
}

export const pulse_provider = new PulseProvider();
