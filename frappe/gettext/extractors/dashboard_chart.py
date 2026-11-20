import json


def extract(fileobj, *args, **kwargs):
	"""
	Extract messages from Dashboard Chart JSON files.

	:param fileobj: the file-like object the messages should be extracted from
	:rtype: `iterator`
	"""
	data = json.load(fileobj)

	if isinstance(data, list):
		return

	if data.get("doctype") != "Dashboard Chart":
		return

	if dashboard_chart := data.get("name"):
		yield None, "_", dashboard_chart, [f"Name of the Dashboard Chart'{dashboard_chart}'"]

	if message := data.get("empty_state_message"):
		yield None, "_", message, [f"Empty state message of Dashboard Chart '{data.get('name', '')}'"]
