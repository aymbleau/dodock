"""@dokos: test impact map, which test files run which source files.

Built by `bench run-parallel-tests --impact-map-outfile` during a full run, from
coverage data where each line records the test file that ran it. CI merges the
shards' maps, and the docli planner uses the result to pick the tests a merge
request needs. Upstream builds the same map from `.github/helper/ci.py`, which
Dodock's GitLab CI does not run.

Contexts are per test file, not per test function (upstream): a test file's
`setUpClass` then counts for the file. Lines run by the shared setup record the
setup context; a change to such a file can affect every test. The shared setup
is `before_tests`, `global_test_dependencies`, and every test record created
once and kept for later test files (`ImpactMapRecorder.shared_setup()`):
otherwise only the first test file that needed a record would map to the code
that creates it.

Only lines inside function bodies make edges. Module and class level lines run
once, on the first import, so they would tie a module to whichever test file
imported it first. A file no test ran a function of maps to no test, and the
planner runs the full suite for it, as for a change outside function bodies.
"""

import ast
import json
import os
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

SETUP_CONTEXT = "__setup__"
# Tests that run again after a failure run outside their file; their first run already counted.
RETRY_CONTEXT = "__retry__"


class ImpactMapRecorder:
	"""Labels the lines coverage records with the test file that ran them."""

	coverage = None
	context = None

	@classmethod
	def enable(cls, coverage):
		"""Call before `coverage.start()`."""
		# The sysmon core (default on Python 3.12+) records each line for its first context
		# only, so every file after the first would be missing from the map.
		coverage.set_option("run:core", "ctrace")
		cls.coverage = coverage

	@classmethod
	def disable(cls):
		cls.coverage = None

	@classmethod
	def switch(cls, context):
		cls.context = context
		if cls.coverage:
			cls.coverage.switch_context(context)

	@classmethod
	@contextmanager
	def shared_setup(cls):
		"""Labels as setup what runs inside: records created once and reused by later test files."""
		previous = cls.context
		if not cls.coverage or previous == SETUP_CONTEXT:
			yield
			return
		cls.switch(SETUP_CONTEXT)
		try:
			yield
		finally:
			cls.switch(previous)


class ImpactMap:
	"""Inverts coverage contexts into `{source_file: [test_file]}`, paths relative to `root`."""

	def __init__(self, coverage_data, root, build_number=1, total_builds=1):
		self.data = coverage_data
		self.root = root
		self.build_number = build_number
		self.total_builds = total_builds

	def build(self):
		impact, setup = {}, []
		for measured_file in self.data.measured_files():
			source = os.path.relpath(measured_file, self.root)
			impact[source], in_setup = self.file_edges(measured_file)
			if in_setup:
				setup.append(source)

		return {
			"generated_at": datetime.now(UTC).isoformat(),
			"build_number": self.build_number,
			"total_builds": self.total_builds,
			"map": impact,
			"setup": sorted(setup),
		}

	def file_edges(self, measured_file):
		"""Test files that ran a function body of the file, and whether the shared setup did."""
		contexts_by_line = self.data.contexts_by_lineno(measured_file)
		body_lines = function_body_lines(measured_file)
		if body_lines is None:
			# Unparsable source: every line counts, and the file is in the setup.
			body = contexts_by_line.values()
		else:
			body = [contexts for line, contexts in contexts_by_line.items() if line in body_lines]
		tests = sorted({c for contexts in body for c in contexts if c.endswith(".py")})
		return tests, body_lines is None or any(SETUP_CONTEXT in contexts for contexts in body)

	def write(self, outfile):
		built = self.build()
		Path(outfile).write_text(json.dumps(built))
		print(f"Saved impact map for {len(built['map'])} source files to {outfile}")


def function_body_lines(path):
	"""Line numbers of the statements inside function bodies, or None if the file cannot be parsed."""
	try:
		tree = ast.parse(Path(path).read_text(encoding="utf-8"))
	except (OSError, SyntaxError, ValueError):
		return None

	lines = set()
	for node in ast.walk(tree):
		# Not lambdas: `X = lambda: ...` shares its line with the module-level assignment.
		if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
			for statement in node.body:
				lines.update(range(statement.lineno, (statement.end_lineno or statement.lineno) + 1))
	return lines
