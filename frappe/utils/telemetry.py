# No telemetry for Dokos


def add_bootinfo(bootinfo):
	return  # @dokos: no telemetry


def site_age():
	return  # @dokos: no telemetry


def init_telemetry():
	return  # @dokos: no telemetry


def capture(event, app, **kwargs):
	init_telemetry()
	ph: Posthog = getattr(frappe.local, "posthog", None)
	with suppress(Exception):
		ph and ph.capture(distinct_id=frappe.local.site, event=f"{app}_{event}", **kwargs)


def capture_doc(doc, action):
	return  # @dokos: no telemetry
