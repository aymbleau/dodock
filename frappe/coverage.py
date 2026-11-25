# Copyright (c) 2021, Frappe Technologies Pvt. Ltd. and Contributors
# MIT License. See LICENSE
"""
frappe.coverage
~~~~~~~~~~~~~~~~

Coverage settings for frappe
"""

STANDARD_INCLUSIONS = ["*.py"]

STANDARD_EXCLUSIONS = [
	"*.js",
	"*.xml",
	"*.pyc",
	"*.css",
	"*.less",
	"*.scss",
	"*.vue",
	"*.html",
	"*/test_*/*",
	"*/node_modules/*",
	"*/doctype/*/*_dashboard.py",
	"*/patches/*",
	"*/.github/*",
]

# tested via commands' test suite
TESTED_VIA_CLI = [
	"*/frappe/installer.py",
	"*/frappe/utils/install.py",
	"*/frappe/utils/scheduler.py",
	"*/frappe/utils/doctor.py",
	"*/frappe/bundler.py",
	"*/frappe/database/__init__.py",
	"*/frappe/database/db_manager.py",
	"*/frappe/database/**/setup_db.py",
]

FRAPPE_EXCLUSIONS = [
	"*/tests/*",
	"*/commands/*",
	"*/frappe/change_log/*",
	"*/frappe/exceptions*",
	"*/frappe/desk/page/setup_wizard/setup_wizard.py",
	"*/frappe/coverage.py",
	"*frappe/setup.py",
	"*/doctype/*/*_dashboard.py",
	"*/patches/*",
	"*/frappe/database/postgres/*",
	"*/.github/helper/ci.py",
	"*/frappe/database/sqlite/*",
	*TESTED_VIA_CLI,
]


def get_app_coverage_config(source_path: str) -> tuple[str | None, list[str]]:
	"""@dokos: let an app declare its own coverage exclusions in its pyproject.toml.

	Only ``FRAPPE_EXCLUSIONS`` drops test code, and it is applied to the ``frappe`` app
	alone, so every other app reports its own tests, patches and declarative config as
	production coverage. An app cannot fix that in ``[tool.coverage.run] omit`` either:
	the explicit ``omit=`` argument passed to ``Coverage()`` overrides the config file
	instead of merging with it. Read the app's own config here so the caller can merge it.

	Returns ``(config_file, omit_patterns)``, both empty unless the app actually declares
	a ``[tool.coverage]`` table.
	"""
	import os
	import tomllib

	config_file = os.path.join(source_path, "pyproject.toml")
	if not os.path.exists(config_file):
		return None, []

	try:
		with open(config_file, "rb") as f:
			config = tomllib.load(f)
	except (OSError, tomllib.TOMLDecodeError):
		return None, []

	coverage_config = config.get("tool", {}).get("coverage")
	if not coverage_config:
		# Coverage() raises ConfigError on an explicitly named config file that carries no
		# coverage settings, and most apps' pyproject.toml has no [tool.coverage] table.
		return None, []

	# coverage.py absolutizes any pattern that does not start with a wildcard against the
	# *current directory* (the bench), so anchor app-relative patterns to the app itself.
	omit = [
		pattern if pattern.startswith(("*", "?", "/")) else os.path.join(source_path, pattern)
		for pattern in coverage_config.get("run", {}).get("omit") or []
	]
	return config_file, omit


class CodeCoverage:
	"""
	Context manager for handling code coverage.

	This class sets up code coverage measurement for a specific app,
	applying the appropriate inclusion and exclusion patterns.
	"""

	def __init__(
		self,
		with_coverage,
		app,
		outfile="coverage.xml",
		impact_map_outfile=None,
		build_number=1,
		total_builds=1,
	):
		# @dokos: building a test impact map needs coverage data
		self.with_coverage = with_coverage or bool(impact_map_outfile)
		self.app = app or "frappe"
		self.outfile = outfile
		self.impact_map_outfile = impact_map_outfile
		self.build_number = build_number
		self.total_builds = total_builds

	def __enter__(self):
		if self.with_coverage:
			import os

			from coverage import Coverage

			from frappe.utils import get_bench_path

			# Generate coverage report only for app that is being tested
			source_path = os.path.join(get_bench_path(), "apps", self.app)
			omit = STANDARD_EXCLUSIONS[:]

			if self.app == "frappe":
				omit.extend(FRAPPE_EXCLUSIONS)

			# @dokos: honour the tested app's own [tool.coverage] configuration
			config_file, app_omit = get_app_coverage_config(source_path)
			omit.extend(app_omit)

			self.coverage = Coverage(
				config_file=config_file or True,
				source=[source_path],
				omit=omit,
				include=STANDARD_INCLUSIONS,
				data_suffix=True,
			)
			# @dokos: label each line with the test file that ran it
			if self.impact_map_outfile:
				from frappe.testing.impact_map import ImpactMapRecorder

				ImpactMapRecorder.enable(self.coverage)
			self.coverage.start()
		return self

	def __exit__(self, exc_type, exc_value, traceback):
		if self.with_coverage:
			self.coverage.stop()
			self.coverage.save()
			self.coverage.xml_report(outfile=self.outfile)
			print("Saved Coverage")

			if self.impact_map_outfile:
				self.save_impact_map()

	def save_impact_map(self):
		"""@dokos: write `{source_file: [test_file]}` for the test files this shard ran."""
		import os

		from frappe.testing.impact_map import ImpactMap, ImpactMapRecorder
		from frappe.utils import get_bench_path

		ImpactMapRecorder.disable()
		# Real path: coverage records resolved file names, and an app can be a symlink.
		root = os.path.realpath(os.path.join(get_bench_path(), "apps", self.app))
		ImpactMap(self.coverage.get_data(), root, self.build_number, self.total_builds).write(
			self.impact_map_outfile
		)
