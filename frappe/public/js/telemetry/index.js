import { posthog_provider } from "./posthog.js";
import { pulse_provider } from "./pulse.js";

class MockTelemetryManager {
	constructor() {
		this.enabled = false; // @dokos
		this.posthog_available = false; // @dokos
		this.pulse_available = false; // @dokos

		this.init_providers();
	}

	init_providers() {
		this.providers = [];

		// Initialize posthog provider
		// posthog_provider.init(); // @dokos
		// if (posthog_provider.enabled) {
		// 	this.providers.push(posthog_provider);
		// }

		// Initialize pulse provider
		// pulse_provider.init(); // @dokos
		// if (pulse_provider.enabled) {
		// 	this.providers.push(pulse_provider);
		// }
	}

	initialize() {}
	capture() {}
	disable() {}
	can_enable() {
		let sentry_available = Boolean(frappe.boot.sentry_dsn);
		return this.posthog_available || this.pulse_available || sentry_available;
	}
}

frappe.telemetry = new MockTelemetryManager();
