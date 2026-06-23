# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — query builder (postgres date-part functions).

See ``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

from frappe.tests.utils import FrappeTestCase


class TestDokosPostgresDatePartFunctions(FrappeTestCase):
	"""@dokos: Month/Quarter/Year query functions emit postgres-compatible SQL.

	Upstream frappe is MariaDB-only and uses the native ``YEAR()`` / ``MONTH()`` /
	``QUARTER()`` functions. The fork adds postgres support (frappe/query_builder/custom.py):
	on postgres these emit ``CAST(date_part(...) AS INTEGER)`` via the ``_PostgresIntDatePart``
	mixin, so the result is an integer matching MariaDB's (otherwise ``date_part`` returns
	``double precision`` and a ``2.0`` leaks into report JSON / UI where MariaDB shows ``2``).
	``Year`` was added by the YEAR port (PR #40063) following the same pattern. This whole
	postgres branch carries no ``@dokos`` marker, so a future upstream port could "simplify"
	it back to bare MySQL functions and silently break dokos on postgres. This guard pins both
	dialects for all three functions, independent of the runner's database.
	"""

	@staticmethod
	def _build_sql(cls, postgres):
		from unittest.mock import patch

		from pypika import Field

		import frappe.query_builder.custom as custom

		# _is_postgres() is read in __init__ (selects the date_part vs native branch) and the
		# stored self._postgres drives the CAST wrapper in get_sql — patch it to exercise both
		# dialects regardless of the database the test runner is actually using.
		with patch.object(custom, "_is_postgres", return_value=postgres):
			fn = cls(Field("creation"))
		return fn.get_sql(quote_char='"' if postgres else "`")

	def test_mariadb_emits_native_functions(self):
		from frappe.query_builder.custom import Month, Quarter, Year

		for cls, native in ((Year, "YEAR"), (Month, "MONTH"), (Quarter, "QUARTER")):
			sql = self._build_sql(cls, postgres=False)
			self.assertIn(
				f"{native}(",
				sql,
				f"@dokos: {cls.__name__} must emit the native MariaDB {native}() function.",
			)
			self.assertNotIn(
				"date_part",
				sql,
				f"@dokos: {cls.__name__} must not emit postgres date_part() on MariaDB.",
			)

	def test_postgres_casts_date_part_to_integer(self):
		from frappe.query_builder.custom import Month, Quarter, Year

		for cls, part in ((Year, "year"), (Month, "month"), (Quarter, "quarter")):
			sql = self._build_sql(cls, postgres=True)
			self.assertIn(
				f"date_part('{part}'",
				sql,
				f"@dokos: {cls.__name__} must use date_part('{part}', ...) on postgres "
				"(upstream's native MySQL function does not exist there).",
			)
			self.assertIn(
				"CAST(",
				sql,
				f"@dokos: {cls.__name__} on postgres must CAST(... AS INTEGER) (via "
				"_PostgresIntDatePart) so the result is an int like MariaDB, not a 2.0 double.",
			)
			self.assertIn(
				"AS INTEGER)",
				sql,
				f"@dokos: {cls.__name__} on postgres must CAST the date_part result AS INTEGER.",
			)
