# Copyright (c) 2026, Dokos SAS and Contributors
# License: GNU General Public License v3. See license.txt
"""Guards for fork behavior retained by the guest endpoint port."""

import inspect
import unittest
from unittest.mock import patch

import frappe
from frappe.email.queue import unsubscribe
from frappe.website.doctype.help_article import help_article
from frappe.website.doctype.web_form.web_form import make_route_string


class TestDokosGuestPort(unittest.TestCase):
	"""@dokos: retain mailing-list and website helpers when guest endpoints change."""

	def test_unsubscribe_allows_preference_forms(self):
		self.assertIn("POST", frappe.allowed_http_methods_for_whitelisted_func[unsubscribe])
		self.assertIsNone(inspect.signature(unsubscribe).parameters["email"].default)

	def test_category_provider_filters_published_categories(self):
		with patch.object(frappe, "get_all", return_value=[]) as get_all:
			help_article.get_category_list("Help Category", filters=frappe._dict(category="Guides"))
		self.assertEqual(get_all.call_args.kwargs["filters"], {"name": "Guides", "published": 1})

	def test_web_form_route_helper_remains_available(self):
		self.assertEqual(make_route_string({"web_form_name": "Form", "foo": "bar"}), ("?foo=bar", "&"))
