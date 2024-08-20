import json


def extract(fileobj, *args, **kwargs):
	"""
	Extract messages from DocType JSON files. To be used to babel extractor
	:param fileobj: the file-like object the messages should be extracted from
	:rtype: `iterator`
	"""
	data = json.load(fileobj)

	if isinstance(data, list):
		return

	if data.get("doctype") != "Web Form":
		return

	webform_name = data.get("name")

	yield None, "_", data.get("title"), [f"Title of the {webform_name} web form"]

	yield from (
		(None, "_", field.get("label"), [f"Label of a field in the {webform_name} web form"])
		for field in data.get("web_form_fields", []) if field.get("label")
	)