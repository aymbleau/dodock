# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

from unittest.mock import patch

import frappe
from frappe.email.doctype.email_group import email_group_service
from frappe.email.doctype.email_group.test_utils import make_contact, make_email_group
from frappe.tests.test_api import FrappeAPITestCase, make_request
from frappe.utils import get_test_client


# @dokos
class TestEmailGroupHttpFailure(FrappeAPITestCase):
	def test_failed_http_addition_rolls_back_previous_member(self):
		frappe.set_user("Administrator")
		marker = frappe.generate_hash(length=10)
		group = make_email_group(f"_Test HTTP Failure {marker}")
		first = make_contact(f"HTTP Failure {marker}", email=f"first.{marker}@example.com")
		second = make_contact(f"HTTP Failure {marker}", email=f"second.{marker}@example.com")
		sid = self.sid
		site = frappe.local.site
		frappe.db.commit()
		original_add_member = email_group_service.add_member
		first_inserted = []

		def add_with_failure(group_doc, email, **kwargs):
			if email == second.email_id:
				first_inserted.append(
					bool(
						frappe.db.exists(
							"Email Group Member", {"email_group": group.name, "email": first.email_id}
						)
					)
				)
				raise RuntimeError("Simulated HTTP interruption")
			return original_add_member(group_doc, email, **kwargs)

		try:
			with patch.object(email_group_service, "add_member", side_effect=add_with_failure):
				response = make_request(
					target=get_test_client(use_cookies=False).post,
					args=("/api/method/frappe.email.doctype.email_group.email_group_resolver.add_candidate_selection",),
					kwargs={
						"json": {
							"sid": sid,
							"email_group": group.name,
							"references": [
								{"reference_doctype": "Contact", "reference_name": first.name},
								{"reference_doctype": "Contact", "reference_name": second.name},
							],
							"selection": [first.email_id, second.email_id],
						}
					},
					site=site,
				)
			frappe.db.rollback()
			self.assertEqual(response.status_code, 500)
			self.assertEqual(first_inserted, [True])
			self.assertFalse(frappe.db.exists("Email Group Member", {"email_group": group.name}))
		finally:
			frappe.set_user("Administrator")
			frappe.delete_doc("Email Group", group.name, force=True)
			frappe.delete_doc("Contact", first.name, force=True)
			frappe.delete_doc("Contact", second.name, force=True)
			frappe.db.commit()
