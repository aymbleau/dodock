import json


def extract(fileobj, *args, **kwargs):
	"""
	Extract messages from Module Onboarding JSON files.

	:param fileobj: the file-like object the messages should be extracted from
	:rtype: `iterator`
	"""
	data = json.load(fileobj)

	if isinstance(data, list):
		return

	if data.get("doctype") != "Summary Card":
		return

	if summary_card := data.get("name"):
		yield None, "_", summary_card, [f"Name of the Summary Card'{summary_card}'"]

	if summary_card := data.get("label"):
		yield None, "_", summary_card, [f"Label of the Summary Card'{summary_card}'"]

	for row in data.get("rows"):
		if label := row.get("label"):
			yield None, "_", label, [f"Label of a Summary Card Row'{label}'"]
