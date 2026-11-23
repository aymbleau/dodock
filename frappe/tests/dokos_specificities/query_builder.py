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
	on postgres these emit ``CAST(date_part(...) AS INTEGER)`` via the ``_IntegerDatePart``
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
				"_IntegerDatePart) so the result is an int like MariaDB, not a 2.0 double.",
			)
			self.assertIn(
				"AS INTEGER)",
				sql,
				f"@dokos: {cls.__name__} on postgres must CAST the date_part result AS INTEGER.",
			)


class TestDokosPostgresQueryEngineCasts(FrappeTestCase):
	"""Fork integrity (not a divergence): the postgres casts in frappe/database/query.py.

	``frappe/database/query.py`` carries no ``@dokos`` marker and is byte-identical to
	upstream, but dodock's CI runs MariaDB only (``.gitlab-ci.yml``), so every
	postgres-only branch of the query engine is covered by assertions that pass
	*vacuously* here — ``test_autoincrement_link_field_join`` & friends assert
	``assertNotIn("CAST(", ...)`` on MariaDB, which stays green whether or not the cast
	call site still exists. An upstream port that snapshots a stale revision of
	``query.py`` therefore deletes those call sites without turning CI red.

	ft-pr-40625 (upstream PR #40625, link-field join aliasing) did exactly that twice in
	one branch: it dropped ``_cast_autoincrement_name`` from ``LinkTableField.apply_join``
	(postgres compares an integer ``name`` against a varchar link column), and it replaced
	the filter-criterion preamble with a pre-``_get_field_doctype`` revision that no longer
	defined ``filter_field_name`` / ``comparison_field`` / ``is_json_column`` while every
	later use of them stayed — ``NameError`` on *any* filtered query, on every database.

	These guards pin the call sites themselves via a spy, so they discriminate the bug
	independently of the database the runner is using.
	"""

	def test_link_join_casts_the_autoincrement_link_target_name(self):
		"""LinkTableField.apply_join routes the join key through _cast_autoincrement_name."""
		from unittest.mock import patch

		import frappe
		import frappe.database.query as query_module
		from frappe.tests.test_db_query import setup_autoincrement_link_doctypes

		with setup_autoincrement_link_doctypes() as (target_dt_name, source_dt_name, _target, _source):
			calls = []
			real = query_module._cast_autoincrement_name

			def spy(field, doctype):
				calls.append(doctype)
				return real(field, doctype)

			with patch.object(query_module, "_cast_autoincrement_name", spy):
				frappe.qb.get_query(source_dt_name, fields=["name", "link_field.target_title"]).get_sql()

			self.assertIn(
				target_dt_name,
				calls,
				"LinkTableField.apply_join no longer casts the linked table's `name`: on postgres "
				"an autoincrement doctype's integer `name` is compared against a varchar link "
				"column and the join raises. MariaDB cannot see this.",
			)

	def test_simple_filter_compares_the_json_cast_column(self):
		"""_build_criterion_for_simple_filter compares _cast_json_column(_field), not _field."""
		from unittest.mock import patch

		import frappe
		from frappe.database.query import Engine

		calls = []
		real = Engine._cast_json_column

		def spy(engine, field, doctype=None):
			calls.append(getattr(field, "name", None))
			return real(engine, field, doctype)

		# No order_by/group_by: the filter path is then the only caller of _cast_json_column.
		with patch.object(Engine, "_cast_json_column", spy):
			frappe.qb.get_query("ToDo", fields=["name"], filters={"status": "Open"}).get_sql()

		self.assertIn(
			"status",
			calls,
			"The simple-filter criterion no longer resolves its comparison field through "
			"_cast_json_column: postgres `json` has no comparison operators, so a filter on a "
			"JSON field raises. MariaDB cannot see this.",
		)


class TestDokosLinkSearchDraftOrder(FrappeTestCase):
	def test_submittable_documents_sort_drafts_first(self):
		from types import SimpleNamespace

		from frappe.model.qb_query import get_order_by

		for sort_field, expected in (
			("modified", "modified desc"),
			("modified desc, name asc", "modified desc, name asc"),
		):
			meta = SimpleNamespace(sort_field=sort_field, sort_order="desc", is_submittable=1)
			self.assertEqual(get_order_by("Example", meta), f"`tabExample`.docstatus asc, {expected}")
		meta.is_submittable = 0
		self.assertEqual(get_order_by("Example", meta), "modified desc, name asc")
