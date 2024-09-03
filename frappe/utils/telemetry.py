# No telemetry for Dokos

POSTHOG_PROJECT_FIELD = "posthog_project_id"
POSTHOG_HOST_FIELD = "posthog_host"


def add_bootinfo(bootinfo):
	return  # @dokos: no telemetry


def site_age():
	return  # @dokos: no telemetry


def init_telemetry():
	return  # @dokos: no telemetry


def capture(event, app, **kwargs):
	return  # @dokos: no telemetry


def capture_doc(doc, action):
	return  # @dokos: no telemetry
