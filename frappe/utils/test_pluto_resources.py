import importlib.util
import os
import unittest
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils.pdf import get_host_url


@unittest.skipUnless(importlib.util.find_spec("plutoprint"), "plutoprint is not installed")
class TestPlutoLocalResources(IntegrationTestCase):
	"""Local resources must be owned by plutobook, not by a Python buffer.

	plutobook frees a Python-owned buffer through a Python callback. Fonts stay in its
	global caches until `exit()`, after the interpreter is gone, and the process then
	segfaults on exit.
	"""

	def setUp(self):
		self.path = frappe.get_site_path("public", "files", "test_pluto_resources.css")
		with open(self.path, "w") as f:
			f.write("p { word-wrap: break-word; }")
		self.addCleanup(os.remove, self.path)

	def fetch(self, url):
		import plutoprint

		from frappe.utils.pdf_generator.pluto import local_resource_fetcher

		with patch.object(plutoprint, "ResourceData", side_effect=AssertionError("Python-owned data")):
			return local_resource_fetcher().fetch_url(get_host_url() + url)

	def test_local_css_is_owned_by_plutobook(self):
		resource = self.fetch("/files/test_pluto_resources.css")
		self.assertEqual(resource.get_mime_type(), "text/css")
		self.assertEqual(bytes(resource.get_content()), b"p { word-wrap: normal; }")

	def test_unknown_local_file_type_is_owned_by_plutobook(self):
		os.rename(self.path, self.path + ".bin")
		self.addCleanup(os.rename, self.path + ".bin", self.path)
		resource = self.fetch("/files/test_pluto_resources.css.bin")
		self.assertEqual(resource.get_mime_type(), "application/octet-stream")
		self.assertEqual(bytes(resource.get_content()), b"p { word-wrap: break-word; }")
