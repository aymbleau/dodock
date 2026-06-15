import { pulse_provider } from "./pulse.js";

class MockTelemetryManager {
	constructor() {
		this.enabled = frappe.boot.enable_telemetry || false;
		this.pulse_available = Boolean(frappe.boot.telemetry_provider?.includes("pulse"));

		this.init_providers();
	}

	init_providers() {
		this.providers = [];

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
		return this.pulse_available || sentry_available;
	}
}

frappe.telemetry = new MockTelemetryManager();
