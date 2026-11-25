# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Dokos regression guards — the test impact map that run-parallel-tests builds.

The map (``frappe/testing/impact_map.py``) decides which tests a merge request runs once
the docli planner enforces it. A file missing from the map, or a test file missing from a
file's list, would skip a test that the change can break. See
``frappe/tests/test_dokos_specificities.py`` for the full coverage catalog.
"""

import json
import os
import subprocess
import sys
import tempfile
from unittest.mock import patch

import click

import frappe
import frappe.testing.impact_map as impact_map_module
from frappe.commands.testing import read_selected_tests
from frappe.tests.utils import FrappeTestCase

APP_SOURCES = {
	"app/__init__.py": "",
	"app/shared.py": "def shared():\n\treturn 1\n",
	"app/models.py": "def used_by_a():\n\treturn 2\n",
	"app/setup.py": "def make_records():\n\treturn 3\n",
	"app/retried.py": "def retried():\n\treturn 4\n",
	"app/constants.py": "LIMIT = 5\n",
	"app/records.py": "def create_shared_record():\n\treturn 6\n",
	"app/after.py": "def after_shared_record():\n\treturn 7\n",
}

# Runs in a fresh interpreter, so the outer coverage of a CI run does not interfere.
DRIVER = """
import importlib.util, json, sys
import coverage

# By path: importing the frappe.testing package opens a log file under the bench.
spec = importlib.util.spec_from_file_location("impact_map", sys.argv[2])
impact_map = importlib.util.module_from_spec(spec)
spec.loader.exec_module(impact_map)
RETRY_CONTEXT, SETUP_CONTEXT = impact_map.RETRY_CONTEXT, impact_map.SETUP_CONTEXT
ImpactMap, ImpactMapRecorder = impact_map.ImpactMap, impact_map.ImpactMapRecorder

root = sys.argv[1]
sys.path.insert(0, root)
cov = coverage.Coverage(source=[root], data_file=None)
ImpactMapRecorder.enable(cov)
cov.start()
ImpactMapRecorder.switch(SETUP_CONTEXT)
import app.after, app.models, app.records, app.retried, app.setup, app.shared
app.setup.make_records()
ImpactMapRecorder.switch("app/tests/test_a.py")
import app.constants  # first imported by test_a: runs at import time only
app.shared.shared()
app.models.used_by_a()
with ImpactMapRecorder.shared_setup():  # a record kept for later test files
	app.records.create_shared_record()
app.after.after_shared_record()
ImpactMapRecorder.switch("app/tests/test_b.py")
app.shared.shared()
ImpactMapRecorder.switch(RETRY_CONTEXT)
app.retried.retried()
cov.stop()
print(json.dumps(ImpactMap(cov.get_data(), root, build_number=2, total_builds=3).build()))
"""


class TestDokosImpactMapBuild(FrappeTestCase):
	"""``ImpactMap`` inverts per-test-file coverage contexts into ``{source: [test files]}``."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		with tempfile.TemporaryDirectory() as root:
			for name, source in APP_SOURCES.items():
				os.makedirs(os.path.dirname(os.path.join(root, name)), exist_ok=True)
				with open(os.path.join(root, name), "w") as f:
					f.write(source)
			out = subprocess.run(
				[sys.executable, "-c", DRIVER, root, impact_map_module.__file__],
				capture_output=True,
				text=True,
				check=True,
			).stdout
		cls.built = json.loads(out)

	def test_a_line_run_by_two_test_files_maps_to_both(self):
		# Regression guard: with the default sysmon core, test_b would be missing.
		self.assertEqual(self.built["map"]["app/shared.py"], ["app/tests/test_a.py", "app/tests/test_b.py"])
		self.assertEqual(self.built["map"]["app/models.py"], ["app/tests/test_a.py"])

	def test_only_function_bodies_run_in_setup_count_as_setup(self):
		# Every module was imported in the setup; only app/setup.py and app/records.py ran a function there.
		self.assertEqual(self.built["setup"], ["app/records.py", "app/setup.py"])

	def test_shared_records_count_as_setup_not_as_the_first_test_file(self):
		# Regression guard: later test files reuse the record, so its code must send a change to the full suite.
		self.assertEqual(self.built["map"]["app/records.py"], [])
		# The test file's own context comes back after the block.
		self.assertEqual(self.built["map"]["app/after.py"], ["app/tests/test_a.py"])

	def test_import_time_lines_add_no_edge(self):
		# A module-level change can affect every importer: no edge sends it to the full suite.
		self.assertEqual(self.built["map"]["app/constants.py"], [])

	def test_retried_tests_add_no_edge(self):
		self.assertEqual(self.built["map"]["app/retried.py"], [])

	def test_the_map_names_its_shard(self):
		self.assertEqual((self.built["build_number"], self.built["total_builds"]), (2, 3))
		self.assertIn("generated_at", self.built)


class TestDokosImpactMapSharedRecords(FrappeTestCase):
	"""Test records kept for later test files are created inside ``ImpactMapRecorder.shared_setup()``."""

	def test_shared_setup_does_nothing_without_a_map(self):
		from frappe.testing.impact_map import ImpactMapRecorder

		with (
			patch.object(ImpactMapRecorder, "coverage", None),
			patch.object(ImpactMapRecorder, "context", "x.py"),
		):
			with ImpactMapRecorder.shared_setup():
				self.assertEqual(ImpactMapRecorder.context, "x.py")

	def test_record_generators_use_shared_setup(self):
		from contextlib import nullcontext

		from frappe.tests.utils import generators

		calls = []
		with (
			patch.object(generators, "_shared_setup", lambda: calls.append(1) or nullcontext()),
			patch.object(generators, "_generate_all_records_towards", lambda *a, **k: iter(())),
			patch.object(generators, "_generate_records_for", lambda *a, **k: iter(())),
			patch.object(generators, "_sync_records", lambda *a, **k: iter(())),
		):
			generators.make_test_records("ToDo")
			generators.make_test_records_for_doctype("ToDo")
			generators.make_test_objects("ToDo", test_records={})
		self.assertEqual(len(calls), 3)


class TestDokosSelectedTestsFile(FrappeTestCase):
	"""``run-parallel-tests --selected-tests-file`` never passes a job that ran less than asked."""

	def test_an_empty_selection_is_refused(self):
		with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
			f.write("\n")
			f.flush()
			with self.assertRaises(click.UsageError):
				read_selected_tests(f.name)

	def test_selection_is_read_one_path_per_line(self):
		with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
			f.write("frappe/tests/test_a.py\n\nfrappe/tests/test_b.py\n")
			f.flush()
			self.assertEqual(
				read_selected_tests(f.name), {"frappe/tests/test_a.py", "frappe/tests/test_b.py"}
			)

	def test_a_selected_test_that_does_not_exist_fails(self):
		from frappe import parallel_test_runner

		with tempfile.TemporaryDirectory() as root:
			app_path = os.path.join(root, "app")
			tests = [[app_path, "test_a.py"]]
			runner = object.__new__(parallel_test_runner.ParallelTestRunner)
			runner.app, runner.build_number, runner.total_builds = "app", 1, 1
			runner.selected_tests = {"app/test_a.py", "app/test_gone.py"}
			with (
				patch.object(frappe, "get_app_path", lambda app, *parts: os.path.join(app_path, *parts)),
				patch.object(parallel_test_runner, "get_all_tests", lambda app: tests),
				self.assertRaises(click.UsageError) as raised,
			):
				runner.get_test_file_list()
		self.assertIn("app/test_gone.py", str(raised.exception))


class TestDokosImpactMapContexts(FrappeTestCase):
	"""``ParallelTestRunner`` labels each test file's lines with its app-relative path."""

	def test_each_test_file_switches_the_context(self):
		from frappe import parallel_test_runner
		from frappe.testing.impact_map import ImpactMapRecorder

		runner = object.__new__(parallel_test_runner.ParallelTestRunner)
		runner.app, runner.dry_run, runner.lightmode = "frappe", False, True
		runner.test_result = None
		path = os.path.join(frappe.get_app_path("frappe"), "tests")
		with (
			patch.object(ImpactMapRecorder, "switch") as switch,
			patch.object(runner, "get_module", side_effect=RuntimeError("stop")),
			self.assertRaises(RuntimeError),
		):
			runner.run_tests_for_file((path, "test_api.py"))
		switch.assert_called_once_with("frappe/tests/test_api.py")
