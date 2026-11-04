import re

# @dokos
# The `@framework/ui` package (`ui/src`) has no i18n of its own: its `t()` helper
# forwards to the desk's global `__()`. Extract both so the package labels reach
# the PO files.
UI_TRANSLATE_PATTERN = re.compile(
	r"(?<![\w.$])(?:t|__)\(\s*"  # `t(` or `__(`, not a method such as `foo.t(`
	r"(?P<quote>[\"'`])"
	r"(?P<message>(?:\\.|(?!(?P=quote)).)*?)"
	r"(?P=quote)\s*[,)]",
	re.DOTALL,
)


def extract(fileobj, *args, **kwargs):
	"""Extract `t("…")` and `__("…")` messages from the `@framework/ui` sources.

	Test files are skipped. Template literals with an interpolation are skipped,
	because their message is not a constant.
	"""
	if "/tests/" in getattr(fileobj, "name", "") or ".test." in getattr(fileobj, "name", ""):
		return

	code = fileobj.read().decode("utf-8")
	for match in UI_TRANSLATE_PATTERN.finditer(code):
		message = match.group("message")
		if not message.strip() or "${" in message:
			continue

		message = re.sub(r"\\(.)", r"\1", message)
		lineno = code.count("\n", 0, match.start()) + 1
		yield lineno, "_", message, []
