# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Guard the User link preview metadata."""

import json
import unittest
from pathlib import Path


class TestDokosUserPreview(unittest.TestCase):
	"""@dokos: User links show previews even when they display titles."""

	def test_user_links_keep_preview_and_title(self):
		path = Path(__file__).resolve().parents[2] / "core/doctype/user/user.json"
		metadata = json.loads(path.read_text(encoding="utf-8"))
		self.assertEqual(metadata.get("show_preview_popup"), 1)
		self.assertEqual(metadata.get("show_title_field_in_link"), 1)
