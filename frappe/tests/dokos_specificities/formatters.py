# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — number/currency formatting.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import re
from pathlib import Path

import frappe
from frappe.model.meta import get_field_precision
from frappe.tests.utils import FrappeTestCase
from frappe.utils import fmt_money
from frappe.website.utils import get_boot_data


class TestDokosCurrencyPrecisionFloatFallback(FrappeTestCase):
	"""@dokos: an unset Currency Precision falls back to Float Precision.

	Upstream goes straight from System Settings' Currency Precision to the precision of the
	currency's number format. Dodock inserts Float Precision in between, in fmt_money(),
	get_field_precision() and frappe.meta.get_field_precision (JS). The zero-precision port
	#42083 replaced those blocks with upstream's ``get_currency_precision()`` helper and
	dropped the Float Precision step (Mode A), so currency amounts silently reverted to the
	number format's decimals on every site that only sets Float Precision.
	"""

	def set_defaults(self, **defaults):
		for key, value in defaults.items():
			self.addCleanup(frappe.db.set_default, key, frappe.db.get_default(key))
			frappe.db.set_default(key, value)

	def test_fmt_money_falls_back_to_float_precision(self):
		self.set_defaults(currency_precision="", float_precision="4", number_format="#,###.##")
		self.assertEqual(
			fmt_money(1.23456),
			"1.2346",
			"@dokos: fmt_money() no longer falls back to Float Precision when Currency Precision is unset.",
		)

	def test_get_field_precision_falls_back_to_float_precision(self):
		self.set_defaults(currency_precision="", float_precision="4", number_format="#,###.##")
		df = frappe._dict(fieldtype="Currency", precision="")
		self.assertEqual(
			get_field_precision(df),
			4,
			"@dokos: get_field_precision() no longer falls back to Float Precision for Currency fields.",
		)

	def test_explicit_zero_currency_precision_wins_over_float_precision(self):
		self.set_defaults(currency_precision="0", float_precision="4", number_format="#,###.##")
		self.assertEqual(fmt_money(1000.6), "1,001")
		self.assertEqual(get_field_precision(frappe._dict(fieldtype="Currency", precision="")), 0)


class TestDokosCurrencyControlPrecision(FrappeTestCase):
	"""@dokos: the Currency control honours an explicit 0 and falls back to Float Precision.

	ControlCurrency.get_precision() (JS) follows the same chain as fmt_money(): Currency
	Precision (0 included), then Float Precision, then the currency's number format. The
	stale-precision port #43809 replaced it with upstream's
	``currency_precision || number format`` (Mode A): 0 decimals were ignored and Float
	Precision skipped. The website boot must send a blank Currency Precision as None, since
	the JS chain reads 0 as "zero decimals".
	"""

	CONTROL = Path(frappe.get_app_path("frappe", "public/js/frappe/form/controls/currency.js"))

	def set_system_setting(self, fieldname, value):
		settings = frappe.get_single("System Settings")
		self.addCleanup(frappe.db.set_single_value, "System Settings", fieldname, settings.get(fieldname))
		frappe.db.set_single_value("System Settings", fieldname, value)
		frappe.clear_cache()

	def get_precision_source(self):
		match = re.search(r"get_precision\(\)\s*\{(.*?)\n\t\}", self.CONTROL.read_text(), re.S)
		self.assertTrue(match, "ControlCurrency.get_precision() not found")
		return re.sub(r"//.*", "", match.group(1))

	def test_control_falls_back_to_float_precision(self):
		self.assertIn(
			"float_precision",
			self.get_precision_source(),
			"@dokos: ControlCurrency.get_precision() no longer falls back to Float Precision.",
		)

	def test_control_keeps_explicit_zero_currency_precision(self):
		source = self.get_precision_source()
		self.assertNotRegex(
			source,
			r"currency_precision\s*\|\|",
			"@dokos: ControlCurrency.get_precision() treats a Currency Precision of 0 as unset.",
		)
		self.assertIn('!== ""', source)

	def test_website_boot_sends_blank_currency_precision_as_none(self):
		self.set_system_setting("currency_precision", "")
		self.assertIsNone(get_boot_data()["sysdefaults"]["currency_precision"])

	def test_website_boot_keeps_explicit_zero_currency_precision(self):
		self.set_system_setting("currency_precision", "0")
		self.assertEqual(get_boot_data()["sysdefaults"]["currency_precision"], 0)


class TestDokosSelectFormatterTranslationContext(FrappeTestCase):
	"""@dokos: the Select formatter translates with a context (origin 4563a32282f).

	The ``fieldtype`` field is translated with the "DocField" context, every other Select
	with its parent doctype. The frappe#48204 port (!13546) resolved its conflict to
	upstream's context-free ``__()`` and dropped both (Mode A).
	"""

	def test_select_formatter_passes_translation_context(self):
		js = Path(frappe.get_app_path("frappe")) / "public/js/frappe/form/formatters.js"
		source = js.read_text(encoding="utf-8")
		select = re.search(r"\n\tSelect: function \(value, df\) \{(.*?)\n\t\},", source, re.S)
		self.assertIsNotNone(select, "frappe.form.formatters.Select not found")
		body = select.group(1)
		self.assertIn('__(txt, null, "DocField")', body, "@dokos: fieldtype lost its DocField context")
		self.assertIn("__(txt, null, df?.parent)", body, "@dokos: Select lost its parent context")
