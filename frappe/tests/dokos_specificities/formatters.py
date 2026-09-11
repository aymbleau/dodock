# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — number/currency formatting.

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import frappe
from frappe.model.meta import get_field_precision
from frappe.tests.utils import FrappeTestCase
from frappe.utils import fmt_money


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
