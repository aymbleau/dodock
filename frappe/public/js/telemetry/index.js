import { pulse_provider } from "./pulse.js";

class TelemetryManager {
	constructor() {
		// @dokos: `enable_telemetry` is only set in boot when a backend is configured
		// and the site opted in (frappe.utils.telemetry.pulse.client.is_enabled).
		this.enabled = Boolean(frappe.boot.enable_telemetry);
		// @dokos: a backend is plugged in, whatever the site's choice: the setup wizard
		// offers the opt-in only then.
		this.pulse_available = Boolean(frappe.boot.telemetry_available);

		this.init_providers();
	}

	init_providers() {
		this.providers = [];
		if (!this.enabled) return; // @dokos: opted out, no provider is loaded

		pulse_provider.init();
		if (pulse_provider.enabled) {
			this.providers.push(pulse_provider);
		}
	}

	capture(event, app, props) {
		if (!this.enabled) return;

		for (let provider of this.providers) {
			provider.capture(event, app, props);
		}
	}

	disable() {
		this.enabled = false;
		this.providers = [];
	}

	can_enable() {
		return this.pulse_available; // @dokos: Sentry is not used in Dokos
	}
}

frappe.telemetry = new TelemetryManager();
