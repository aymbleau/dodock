from io import BytesIO

from frappe.gettext.extractors.ui_package import extract
from frappe.tests import UnitTestCase


def _messages(code: str, name: str = "ui/src/components/Example.vue"):
	fileobj = BytesIO(code.encode("utf-8"))
	fileobj.name = name
	return [(lineno, message) for lineno, _funcname, message, _comments in extract(fileobj)]


class TestUIPackageExtractor(UnitTestCase):
	def test_extracts_t_and_double_underscore(self):
		code = """<Button :label="t('Start new import')" />
const label = t(
	"Fix issues"
);
const other = __("Apply", null, "context");
const count = t("Failed ({0})", [3]);
"""
		self.assertEqual(
			_messages(code),
			[(1, "Start new import"), (2, "Fix issues"), (5, "Apply"), (6, "Failed ({0})")],
		)

	def test_skips_methods_interpolations_and_tests(self):
		code = "obj.t('Not me'); t(`Row ${index}`); t(`Don't Send Emails`);"
		self.assertEqual(_messages(code), [(1, "Don't Send Emails")])
		self.assertEqual(_messages("t('Hello')", name="ui/src/components/tests/Example.test.ts"), [])
