# Copyright (c) 2021, Frappe Technologies and Contributors
# License: MIT. See LICENSE
import json
from unittest.mock import patch  # @dokos

import frappe

# @dokos
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests import IntegrationTestCase
from frappe.utils import validate_url


# @dokos
def eligible_user_emails(filters=None):
	"""User emails minus legacy global unsubscribes, which the import excludes."""
	emails = frappe.get_all("User", filters=filters or [["email", "!=", ""]], pluck="email")
	unsubscribed = {
		email.strip().casefold()
		for email in frappe.get_all("Email Unsubscribe", filters={"global_unsubscribe": 1}, pluck="email")
		if email and email.strip()
	}
	return [email for email in emails if email.strip().casefold() not in unsubscribed]


class TestEmailGroup(IntegrationTestCase):
	# @dokos
	def test_bulk_service_unsubscribe_requires_reason(self):
		from frappe.email.doctype.email_group.email_group import remove_email_group_members
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = frappe.get_doc({
			"doctype": "Email Group",
			"title": f"Service bulk {frappe.generate_hash(length=8)}",
			"email_group_type": "Service",
			"default_legal_basis": "Contractual Necessity",
		}).insert()
		domain = f"{frappe.generate_hash(length=8)}.example.com"
		emails = [f"member-{index}@{domain}" for index in range(2)]
		members = [row["member"] for row in add_members(group.name, emails)["results"]]
		with self.assertRaises(frappe.ValidationError):
			remove_email_group_members(group.name, members, action="unsubscribe")
		result = remove_email_group_members(group.name, members, reason="Requested", action="unsubscribe")
		self.assertEqual(result["removed"], 2)
		for email in emails:
			self.assertTrue(frappe.db.exists("Email Group Unsubscribe", {"email": email, "email_group": group.name}))

	# @dokos
	def test_bulk_actions_accept_members_selected_from_different_pages(self):
		from frappe.email.doctype.email_group.email_group import get_dashboard_data, remove_email_group_members
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"Dashboard bulk pages {frappe.generate_hash(length=8)}")
		domain = f"{frappe.generate_hash(length=8)}.example.com"
		emails = [f"member-{index}@{domain}" for index in range(4)]
		add_members(group.name, emails)
		first = get_dashboard_data(group.name, page_length=2)["members"]
		second = get_dashboard_data(group.name, start=2, page_length=2)["members"]
		selected = [first[0]["name"], second[0]["name"]]
		self.assertEqual(remove_email_group_members(group.name, selected, action="remove"), {"removed": 2})
		self.assertFalse(frappe.db.exists("Email Group Unsubscribe", {"email": emails[0], "email_group": group.name}))
		add_members(group.name, [emails[0], emails[2]])
		self.assertEqual(remove_email_group_members(group.name, selected, action="unsubscribe"), {"removed": 2})
		for email in (emails[0], emails[2]):
			self.assertTrue(frappe.db.exists("Email Group Unsubscribe", {"email": email, "email_group": group.name}))

	# @dokos
	def test_dashboard_page_size_and_pagination(self):
		from frappe.email.doctype.email_group.email_group import get_dashboard_data
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"Dashboard pages {frappe.generate_hash(length=8)}")
		domain = f"{frappe.generate_hash(length=8)}.example.com"
		emails = [f"member-{index:03d}@{domain}" for index in range(55)]
		add_members(group.name, emails, origin={"origin_type": "Manual", "active": 1})

		for size, expected in [(20, 20), (50, 50), (100, 55), (500, 55)]:
			with self.subTest(size=size):
				result = get_dashboard_data(group.name, page_length=size, relationship="Unlinked")
				self.assertEqual(len(result["members"]), expected)
				self.assertEqual(result["total"], 55)
				self.assertEqual(result["page_length"], size)
		first = get_dashboard_data(group.name, page_length=50)
		second = get_dashboard_data(group.name, start=50, page_length=50)
		self.assertEqual(len(second["members"]), 5)
		self.assertFalse({row["name"] for row in first["members"]} & {row["name"] for row in second["members"]})
		self.assertEqual(get_dashboard_data(group.name, page_length=9999)["page_length"], 500)
		self.assertEqual(get_dashboard_data(group.name, page_length=-1)["page_length"], 1)

	# @dokos
	def test_dashboard_filters_registration_date(self):
		from frappe.email.doctype.email_group.email_group import get_dashboard_data
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"Dashboard registration {frappe.generate_hash(length=8)}")
		email = f"registration.{frappe.generate_hash(length=8)}@example.com"
		member = add_members(group.name, [email])["results"][0]["member"]
		frappe.db.set_value("Email Group Member", member, "creation", "2026-11-17 12:00:00")
		filters = [["creation", "Between", ["2026-11-17", "2026-11-18"]]]
		self.assertEqual(get_dashboard_data(group.name, dashboard_filters=json.dumps(filters))["total"], 1)
		filters.append(["creation", ">", "2026-11-17"])
		self.assertEqual(get_dashboard_data(group.name, dashboard_filters=json.dumps(filters))["total"], 0)

	# @dokos
	def test_dashboard_filters_multiple_member_origins(self):
		from frappe.email.doctype.email_group.email_group import get_dashboard_data
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"Dashboard origins {frappe.generate_hash(length=8)}")
		email = f"multiple-origins.{frappe.generate_hash(length=8)}@example.com"
		add_members(group.name, [email], origin={"origin_type": "Manual", "active": 1})
		add_members(group.name, [email], origin={"origin_type": "Import", "active": 1})
		filters = [["origin_type", "=", "Manual"], ["origin_type", "=", "Import"]]
		self.assertEqual(get_dashboard_data(group.name, dashboard_filters=json.dumps(filters))["total"], 1)
		filters.append(["origin_type", "!=", "Import"])
		self.assertEqual(get_dashboard_data(group.name, dashboard_filters=json.dumps(filters))["total"], 0)

	# @dokos
	def test_saving_stale_group_preserves_current_subscriber_total(self):
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"Stale Total {frappe.generate_hash(length=8)}")
		stale_group = frappe.get_doc("Email Group", group.name)
		add_members(group.name, ["stale-total@example.com"])
		stale_group.auto_update = 1
		stale_group.save()
		self.assertEqual(frappe.db.get_value("Email Group", group.name, "total_subscribers"), 1)

	# @dokos
	def test_updating_subscriber_total_does_not_overwrite_group_settings(self):
		group = make_email_group(f"Stale Settings {frappe.generate_hash(length=8)}")
		stale_group = frappe.get_doc("Email Group", group.name)
		frappe.db.set_value("Email Group", group.name, "auto_update", 1, update_modified=False)
		stale_group.update_total_subscribers()
		self.assertEqual(frappe.db.get_value("Email Group", group.name, "auto_update"), 1)

	# @dokos
	def test_origin_permissions_with_real_restricted_doctype(self):
		from frappe.api.v1 import read_doc
		from frappe.client import get as get_document
		from frappe.client import get_list as get_documents
		from frappe.email.doctype.email_group.email_group import get_dashboard_data
		from frappe.email.doctype.email_group.email_group_service import add_members

		suffix = frappe.generate_hash(length=8)
		group = make_email_group(f"Origin Rights {suffix}")
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"origin.rights.{suffix}@example.com",
				"first_name": "Origin Rights",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager", "Desk User")
		request = frappe.get_doc(
			{"doctype": "Personal Data Deletion Request", "email": f"private.{suffix}@example.com"}
		)
		request.flags.skip_verification_mail = True
		request.insert(ignore_permissions=True)
		source = frappe.get_doc(
			{
				"doctype": "Email Group Source",
				"email_group": group.name,
				"source_doctype": request.doctype,
				"contact_discovery": "None",
				"selection_mode": "Direct Email",
				"generic_email_field": "email",
				"responsible_user": "Administrator",
			}
		).insert()
		email = f"member.rights.{suffix}@example.com"
		member_name = add_members(group.name, [email])["results"][0]["member"]
		add_members(
			group.name,
			[email],
			origin={
				"origin_type": "Dynamic",
				"source": source.name,
				"reference_doctype": request.doctype,
				"reference_name": request.name,
				"filter_snapshot": frappe.as_json([["email", "=", request.email]]),
			},
		)
		hidden_name = frappe.db.get_value(
			"Email Group Member Source", {"parent": member_name, "source": source.name}, "name"
		)
		hidden_only_email = f"hidden.only.{suffix}@example.com"
		hidden_only = add_members(
			group.name,
			[hidden_only_email],
			origin={
				"origin_type": "Dynamic", "source": source.name,
				"reference_doctype": request.doctype, "reference_name": request.name,
			},
		)["results"][0]["member"]
		self.assertEqual(read_doc("Email Group Member Source", hidden_name).reference_name, request.name)
		with self.set_user(manager.name):
			self.assertFalse(frappe.has_permission(request.doctype, "read", doc=request.name))
			self.assertTrue(frappe.has_permission("Email Group Source", "read", doc=source.name))
			visible = get_dashboard_data(group.name)["members"][0]["sources"]
			self.assertEqual([row["origin_type"] for row in visible], ["Manual"])
			member_data = get_document("Email Group Member", name=member_name)
			self.assertEqual([row["origin_type"] for row in member_data["sources"]], ["Manual"])
			rows = get_documents(
				"Email Group Member Source",
				parent="Email Group Member",
				filters={"parent": member_name},
				fields=["name", "origin_type"],
			)
			self.assertEqual([row["origin_type"] for row in rows], ["Manual"])
			with self.assertRaises(frappe.PermissionError):
				read_doc("Email Group Member Source", hidden_name)
			frappe.get_doc(member_data).save()
			hidden_only_data = get_document("Email Group Member", name=hidden_only)
			self.assertEqual(hidden_only_data["sources"], [])
			frappe.get_doc(hidden_only_data).save()
		member = frappe.get_doc("Email Group Member", member_name)
		self.assertEqual({row.origin_type for row in member.sources}, {"Manual", "Dynamic"})
		self.assertEqual(frappe.get_doc("Email Group Member", hidden_only).sources[0].source, source.name)

	# @dokos
	def test_dashboard_hides_dynamic_origin_when_source_is_not_readable(self):
		from frappe.email.doctype.email_group.email_group import get_dashboard_data
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"Dashboard Source {frappe.generate_hash(length=8)}")
		source = frappe.get_doc({
			"doctype": "Email Group Source",
			"email_group": group.name,
			"source_doctype": "User",
			"contact_discovery": "None",
			"selection_mode": "Direct Email",
			"generic_email_field": "email",
			"responsible_user": "Administrator",
		})
		source.insert(ignore_mandatory=True, ignore_permissions=True)
		filters = frappe.as_json([["name", "=", group.name]])
		email = f"source.{frappe.generate_hash(length=8)}@example.com"
		add_members(group.name, [email])
		add_members(group.name, [email], origin={
			"origin_type": "Dynamic", "source": source.name, "reference_doctype": "User",
			"reference_name": "Administrator", "filter_snapshot": filters,
		})
		data = get_dashboard_data(group.name)
		self.assertEqual(len(data["members"][0]["sources"]), 2)
		member_name = frappe.db.get_value("Email Group Member", {"email_group": group.name}, "name")
		source_name = frappe.db.get_value(
			"Email Group Member Source", {"parent": member_name, "origin_type": "Dynamic"}, "name"
		)
		manual_name = frappe.db.get_value(
			"Email Group Member Source", {"parent": member_name, "origin_type": "Manual"}, "name"
		)
		get_list = frappe.get_list
		# @dokos
		def restricted_list(doctype, *args, **kwargs):
			if doctype == restricted_doctype and kwargs.get("fields") == ["name"] and kwargs.get("limit") == 0:
				return []
			return get_list(doctype, *args, **kwargs)
		manager = frappe.get_doc({
			"doctype": "User", "email": f"origin.reader.{frappe.generate_hash(length=8)}@example.com",
			"first_name": "Origin Reader", "send_welcome_email": 0,
		}).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager", "Desk User")

		from frappe.api.v1 import read_doc
		from frappe.client import get as get_document
		from frappe.client import get_list as get_documents
		from frappe.client import get_value

		for restricted_doctype in ("Email Group Source", "User"):
			with self.set_user(manager.name), patch("frappe.get_list", side_effect=restricted_list):
				dashboard = get_dashboard_data(group.name)
				self.assertEqual([row["origin_type"] for row in dashboard["members"][0]["sources"]], ["Manual"])
				member_name = frappe.db.get_value("Email Group Member", {"email_group": group.name}, "name")

				child_rows = get_documents(
					"Email Group Member Source", parent="Email Group Member",
					filters={"parent": member_name}, fields=["origin_type", "filter_snapshot"],
				)
				self.assertEqual([row["origin_type"] for row in child_rows], ["Manual"])
				page = get_documents(
					"Email Group Member Source", parent="Email Group Member", filters={"parent": member_name},
					fields=["origin_type"], order_by="origin_type asc", limit_page_length=1,
				)
				self.assertEqual([row["origin_type"] for row in page], ["Manual"])
				self.assertEqual(
					get_document("Email Group Member Source", name=manual_name)["origin_type"], "Manual"
				)
				self.assertFalse(
					get_value("Email Group Member Source", "filter_snapshot", source_name, parent="Email Group Member")
				)
				with self.assertRaises(frappe.PermissionError):
					get_document("Email Group Member Source", name=source_name)
				with self.assertRaises(frappe.PermissionError):
					read_doc("Email Group Member Source", source_name)
				member_data = get_document("Email Group Member", name=member_name)
				self.assertEqual([row["origin_type"] for row in member_data["sources"]], ["Manual"])
				api_data = read_doc("Email Group Member", member_name)
				self.assertEqual([row.origin_type for row in api_data.sources], ["Manual"])
				api_copy = frappe.get_doc("Email Group Member", member_name).copy_with_fieldlevel_read_permissions()
				self.assertEqual([row.origin_type for row in api_copy.sources], ["Manual"])
				frappe.get_doc(member_data).save()
		persisted = frappe.get_doc("Email Group Member", member_name)
		self.assertEqual({row.origin_type for row in persisted.sources}, {"Manual", "Dynamic"})
		self.assertEqual(next(row.filter_snapshot for row in persisted.sources if row.origin_type == "Dynamic"), filters)

	# @dokos
	def test_preview_respects_generic_fallback_flag(self):
		from frappe.email.doctype.email_group import email_group_resolver as resolver
		from frappe.email.doctype.email_group import email_group_service as service

		with (
			patch.object(service, "get_writable_group"),
			patch.object(resolver, "validate_source_email_group"),
			patch.object(resolver, "resolve_candidates", return_value={"results": []}) as resolve,
		):
			resolver.preview_candidates([], "Example", allow_generic_fallback="0")
			self.assertFalse(resolve.call_args.kwargs["allow_generic_fallback"])
			resolver.preview_candidates([], "Example", allow_generic_fallback="1")
			self.assertTrue(resolve.call_args.kwargs["allow_generic_fallback"])

	# @dokos
	def test_eligible_doctype_list_excludes_submittable_documents(self):
		from frappe.email.doctype.email_group import email_group_resolver as resolver
		from frappe.email.doctype.email_group_settings import email_group_settings

		def get_records(doctype, filters=None, pluck=None):
			if doctype == "DocType":
				self.assertEqual(filters["is_submittable"], 0)
				return ["Contact", "Customer"]
			if doctype == "DocField":
				return ["Customer", "Delivery Note", "Subcontracting Order"]
			return []

		with (
			patch.object(email_group_settings, "is_enabled", return_value=True),
			patch.object(frappe, "get_all", side_effect=get_records),
			patch.object(frappe, "has_permission", return_value=True),
			patch.object(resolver, "check_doctype_eligibility", return_value={"eligible": True}),
		):
			names = {row["doctype"] for row in resolver.get_eligible_doctypes()}
		self.assertEqual(names, {"Contact", "Customer"})

	# @dokos
	def test_eligible_doctype_search_filters_and_pages_results(self):
		from frappe.desk.search import search_widget
		from frappe.email.doctype.email_group import email_group_resolver as resolver

		rows = [
			{"doctype": "Customer", "label": "Client"},
			{"doctype": "Custom Client", "label": "Client personnalisé"},
			{"doctype": "Contact", "label": "Contact"},
		]
		with patch.object(resolver, "get_eligible_doctypes", return_value=rows):
			results = resolver.search_eligible_doctypes("DocType", "client", "name", 1, 1)
			self.assertEqual(results, [("Custom Client", "Client personnalisé")])
			self.assertEqual(resolver.search_eligible_doctypes("User", "", "name", 0, 10), [])
			results = search_widget(
				"DocType",
				"client",
				query="frappe.email.doctype.email_group.email_group_resolver.search_eligible_doctypes",
			)
			self.assertEqual({row[0] for row in results}, {"Customer", "Custom Client"})

	# @dokos
	def run_sync(self, email_group):
		from frappe.email.doctype.email_group.email_group import process_email_group_sync_task

		log = frappe.get_doc(
			{
				"doctype": "Email Group Sync Log",
				"email_group": email_group.name,
				# @dokos
				"trigger": "Manual",
				"status": "Queued",
			}
		).insert()
		return process_email_group_sync_task(email_group.name, log.name)

	# @dokos
	def test_csv_import_stores_details_and_list_unsubscribe(self):
		from frappe.email.doctype.email_group.email_group import add_csv_import

		group = make_email_group(f"CSV Details {frappe.generate_hash(length=8)}")
		email = f"details.{frappe.generate_hash(length=8)}@example.com"
		optout = f"optout.{frappe.generate_hash(length=8)}@example.com"
		content = ("Email,First,Last,Status,Date,Origin\n"
			f"{email},Ada,Lovelace,subscribed,2026-01-02,Form\n"
			f"{optout},Grace,Hopper,unsubscribed,2026-01-03,Web\n")
		mapping = {"first_name": 1, "last_name": 2, "subscription_status": 3, "consent_date": 4, "consent_origin": 5}
		result = add_csv_import(group.name, content, column_mapping=mapping)
		self.assertEqual(result["counts"]["imported"], 1)
		self.assertEqual(result["counts"]["unsubscribed"], 1)
		member = frappe.get_doc("Email Group Member", {"email_group": group.name, "email": email})
		self.assertEqual((member.first_name, member.last_name, member.consent_origin), ("Ada", "Lovelace", "Form"))
		self.assertEqual(str(member.consent_date), "2026-01-02")
		optout_member = frappe.get_doc("Email Group Member", {"email_group": group.name, "email": optout})
		self.assertEqual((optout_member.first_name, optout_member.unsubscribed), ("Grace", 1))
		self.assertTrue(frappe.db.exists("Email Group Unsubscribe", {"email": optout, "scope": "List", "email_group": group.name, "status": "Active"}))

	# @dokos
	def test_csv_import_fills_empty_fields_on_existing_member(self):
		from frappe.email.doctype.email_group.email_group import add_csv_import, preview_csv_import
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"CSV Existing {frappe.generate_hash(length=8)}")
		email = f"existing.{frappe.generate_hash(length=8)}@example.com"
		add_members(group.name, [email])
		member = frappe.get_doc("Email Group Member", {"email_group": group.name, "email": email})
		member.first_name = "Existing"
		member.save()
		content = f"Email,First,Last,Status,Date,Origin\n{email},Different,Name,subscribed,2026-01-02,Form\n"
		mapping = {"first_name": 1, "last_name": 2, "subscription_status": 3, "consent_date": 4, "consent_origin": 5}
		preview = preview_csv_import(group.name, content, column_mapping=mapping)
		self.assertEqual(preview["rows"][0]["status"], "already_member")
		self.assertEqual(preview["rows"][0]["metadata_conflicts"], ["first_name"])
		result = add_csv_import(group.name, content, column_mapping=mapping)
		self.assertEqual(result["counts"]["already_member"], 1)
		member.reload()
		self.assertEqual(member.first_name, "Existing")
		self.assertEqual(member.last_name, "Name")
		self.assertEqual(str(member.consent_date), "2026-01-02")
		self.assertEqual(member.consent_origin, "Form")
		self.assertFalse(member.unsubscribed)

	# @dokos
	def test_csv_preview_checks_mapped_status_and_date(self):
		from frappe.email.doctype.email_group.email_group import preview_csv_import

		group = make_email_group(f"CSV Mapping {frappe.generate_hash(length=8)}")
		content = ("Email,Status,Date\n"
			"ready@example.com,subscribed,2026-01-02\n"
			"optout@example.com,unsubscribed,2026-01-03\n"
			"unknown@example.com,unknown,2026-01-04\n"
			"bad-date@example.com,subscribed,not-a-date\n"
			"duplicate@example.com,subscribed,2026-01-01\n"
			"duplicate@example.com,unsubscribed,2026-01-01\n")
		result = preview_csv_import(group.name, content, column_mapping={"subscription_status": 1, "consent_date": 2})
		self.assertEqual([row["status"] for row in result["rows"]],
			["admissible", "unsubscribe", "invalid", "invalid", "invalid", "unsubscribe"])

	# @dokos
	def test_csv_import_conflicting_duplicate_statuses_preserves_unsubscribe(self):
		from frappe.email.doctype.email_group.email_group import add_csv_import
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"CSV Conflicts {frappe.generate_hash(length=8)}")
		other_group = make_email_group(f"CSV Other {frappe.generate_hash(length=8)}")
		mapping = {"subscription_status": 1}
		for statuses in (("subscribed", "unsubscribed"), ("unsubscribed", "subscribed")):
			with self.subTest(statuses=statuses):
				email = f"conflict.{frappe.generate_hash(length=8)}@example.com"
				content = f"Email,Status\n{email},{statuses[0]}\n{email.upper()},{statuses[1]}\n"
				result = add_csv_import(group.name, content, column_mapping=mapping)
				self.assertEqual(result["counts"]["invalid"], 1)
				self.assertEqual(result["counts"]["unsubscribed"], 1)
				self.assertEqual(result["counts"]["imported"], 0)
				member = frappe.get_doc("Email Group Member", {"email_group": group.name, "email": email})
				self.assertTrue(member.unsubscribed)
				self.assertTrue(frappe.db.exists("Email Group Unsubscribe", {
					"canonical_email": email, "scope": "List", "email_group": group.name, "status": "Active"
				}))
				self.assertEqual(add_members(group.name, [email])["counts"]["excluded"], 1)
				self.assertEqual(add_members(other_group.name, [email])["counts"]["added"], 1)

	# @dokos
	def test_csv_unsubscribe_survives_bad_date_reimport_and_sync(self):
		from frappe.email.doctype.email_group.email_group import add_csv_import, preview_csv_import
		from frappe.email.doctype.email_group.email_group_service import synchronize_members

		group = make_email_group(f"CSV Optout {frappe.generate_hash(length=8)}")
		email = f"optout.{frappe.generate_hash(length=8)}@example.com"
		content = f"Email,Status,Date\n{email},unsubscribed,invalid\n"
		mapping = {"subscription_status": 1, "consent_date": 2}
		preview = preview_csv_import(group.name, content, column_mapping=mapping)
		self.assertEqual(preview["rows"][0]["status"], "unsubscribe")
		self.assertTrue(preview["rows"][0]["metadata_warning"])
		add_csv_import(group.name, content, column_mapping=mapping)
		add_csv_import(group.name, f"Email,Status\n{email},subscribed\n", column_mapping={"subscription_status": 1})
		synchronize_members(group.name, [{"email": email, "reference_name": "Administrator"}], origin_type="Synchronized", reference_doctype="User")
		member = frappe.get_doc("Email Group Member", {"email_group": group.name, "email": email})
		self.assertTrue(member.unsubscribed)
		self.assertFalse(member.consent_date)
		self.assertTrue(frappe.db.exists("Email Group Unsubscribe", {"email": email, "scope": "List", "email_group": group.name, "status": "Active"}))

	# @dokos
	def test_csv_import_requires_confirmation_without_status_mapping(self):
		from frappe.email.doctype.email_group.email_group import add_csv_import

		group = make_email_group(f"CSV Confirmation {frappe.generate_hash(length=8)}")
		content = f"Email\n{frappe.generate_hash(length=8)}@example.com\n"
		with self.assertRaises(frappe.ValidationError):
			add_csv_import(group.name, content)
		self.assertEqual(add_csv_import(group.name, content, confirm_missing_status=True)["counts"]["imported"], 1)

	# @dokos
	def test_csv_preview_reports_rows_without_writing_members(self):
		from frappe.email.doctype.email_group.email_group import preview_csv_import
		from frappe.email.doctype.email_group.email_group_service import add_members, create_opposition

		email_group = make_email_group(f"CSV Preview {frappe.generate_hash(length=8)}")
		existing_email = f"existing.{frappe.generate_hash(length=8)}@example.com"
		excluded_email = f"excluded.{frappe.generate_hash(length=8)}@example.com"
		ready_email = f"ready.{frappe.generate_hash(length=8)}@example.com"
		add_members(email_group.name, [existing_email])
		create_opposition(excluded_email, scope="List", email_group=email_group.name)
		csv_content = (
			"Email;Name\n"
			f"{ready_email};Ready\n"
			"not-an-email;Invalid\n"
			f"{ready_email.upper()};Repeated\n"
			f"{existing_email};Existing\n"
			f"{excluded_email};Excluded\n"
		)
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"csv.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "CSV Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")
		member_count = frappe.db.count("Email Group Member", {"email_group": email_group.name})

		with self.set_user(manager.name):
			result = preview_csv_import(email_group.name, csv_content)

		self.assertEqual(
			result["counts"],
			{
				"admissible": 1,
				"internal_duplicate": 1,
				"already_member": 1,
				"excluded": 1,
				"invalid": 1,
			},
		)
		self.assertEqual([row["row"] for row in result["rows"]], [2, 3, 4, 5, 6])
		invalid_row = next(row for row in result["rows"] if row["status"] == "invalid")
		self.assertEqual(invalid_row["email"], "not-an-email")
		self.assertTrue(invalid_row["reason"])
		self.assertEqual(
			frappe.db.count("Email Group Member", {"email_group": email_group.name}), member_count
		)

	# @dokos
	def test_csv_preview_requires_column_choice_when_headers_are_ambiguous(self):
		from frappe.email.doctype.email_group.email_group import preview_csv_import

		email_group = make_email_group(f"CSV Column {frappe.generate_hash(length=8)}")
		first_email = f"first.{frappe.generate_hash(length=8)}@example.com"
		second_email = f"second.{frappe.generate_hash(length=8)}@example.com"
		csv_content = f"Email,Mail\n{first_email},{second_email}\n"

		result = preview_csv_import(email_group.name, csv_content)

		self.assertTrue(result["needs_column_selection"])
		self.assertEqual(result["suggested_columns"], [0, 1])
		selected = preview_csv_import(email_group.name, csv_content, email_column=1)
		self.assertFalse(selected["needs_column_selection"])
		self.assertEqual(selected["rows"][0]["email"], second_email)
		self.assertEqual(selected["counts"]["admissible"], 1)

	# @dokos
	def test_csv_import_uses_auto_detected_email_column(self):
		from frappe.email.doctype.email_group.email_group import add_csv_import, preview_csv_import

		email_group = make_email_group(f"CSV Auto Column {frappe.generate_hash(length=8)}")
		wrong_value = f"not-an-email-{frappe.generate_hash(length=8)}"
		email = f"auto-column.{frappe.generate_hash(length=8)}@example.com"
		csv_content = f"Reference,Mail\n{wrong_value},{email}\n"

		preview = preview_csv_import(email_group.name, csv_content)
		self.assertEqual(preview["email_column"], 1)
		self.assertEqual(preview["rows"][0]["email"], email)

		result = add_csv_import(email_group.name, csv_content, email_column=preview["email_column"], confirm_missing_status=True)

		self.assertEqual(result["counts"]["imported"], 1)
		self.assertTrue(
			frappe.db.exists("Email Group Member", {"email_group": email_group.name, "email": email})
		)
		self.assertFalse(
			frappe.db.exists("Email Group Member", {"email_group": email_group.name, "email": wrong_value})
		)

	# @dokos
	def test_csv_preview_returns_pages_with_file_wide_counts(self):
		from frappe.email.doctype.email_group.email_group import preview_csv_import

		email_group = make_email_group(f"CSV Pages {frappe.generate_hash(length=8)}")
		emails = [f"page.{frappe.generate_hash(length=8)}@example.com" for _ in range(53)]
		csv_content = "Email\n" + "\n".join(emails) + "\n"

		first_page = preview_csv_import(email_group.name, csv_content, page_length=20)
		second_page = preview_csv_import(email_group.name, csv_content, start=20, page_length=20)
		last_page = preview_csv_import(email_group.name, csv_content, start=40, page_length=20)

		self.assertEqual(first_page["total_rows"], len(emails))
		self.assertEqual(first_page["counts"]["admissible"], len(emails))
		self.assertEqual(len(first_page["rows"]), 20)
		self.assertEqual(len(second_page["rows"]), 20)
		self.assertEqual(len(last_page["rows"]), 13)
		self.assertEqual(
			[row["email"] for page in (first_page, second_page, last_page) for row in page["rows"]],
			emails,
		)

	# @dokos
	def test_csv_preview_rejects_empty_malformed_and_header_only_files(self):
		from frappe.email.doctype.email_group.email_group import preview_csv_import

		email_group = make_email_group(f"CSV Invalid {frappe.generate_hash(length=8)}")
		for csv_content in ("", 'Email\n"unterminated', "Email\n"):
			with self.subTest(csv_content=csv_content):
				with self.assertRaises(frappe.ValidationError):
					preview_csv_import(email_group.name, csv_content)

	# @dokos
	def test_csv_import_requires_column_choice_and_imports_selected_column(self):
		from frappe.email.doctype.email_group.email_group import add_csv_import

		email_group = make_email_group(f"CSV Selected Column {frappe.generate_hash(length=8)}")
		first_email = f"first.{frappe.generate_hash(length=8)}@example.com"
		selected_email = f"selected.{frappe.generate_hash(length=8)}@example.com"
		csv_content = f"Email,Mail\n{first_email},{selected_email}\n"
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"csv.selected.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "CSV Selected Column Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			with self.assertRaises(frappe.ValidationError):
				add_csv_import(email_group.name, csv_content, confirm_missing_status=True)
			result = add_csv_import(email_group.name, csv_content, email_column=1, confirm_missing_status=True)

		self.assertEqual(result["counts"]["imported"], 1)
		self.assertEqual(result["email_column_label"], "Mail")
		self.assertEqual(result["rows"][0]["email"], selected_email)
		self.assertEqual(result["rows"][0]["status"], "imported")
		self.assertTrue(
			frappe.db.exists("Email Group Member", {"email_group": email_group.name, "email": selected_email})
		)

	# @dokos
	def test_csv_preview_requires_write_permission(self):
		from frappe.email.doctype.email_group.email_group import preview_csv_import

		email_group = make_email_group(f"CSV Permission {frappe.generate_hash(length=8)}")
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				preview_csv_import(email_group.name, "Email\nreader@example.com\n")
		finally:
			frappe.set_user("Administrator")

	# @dokos
	def test_csv_import_adds_stable_import_origins_and_respects_oppositions(self):
		from frappe.email.doctype.email_group.email_group import add_csv_import, preview_csv_import
		from frappe.email.doctype.email_group.email_group_service import create_opposition

		email_group = make_email_group(f"CSV Import {frappe.generate_hash(length=8)}")
		first_email = f"first.{frappe.generate_hash(length=8)}@example.com"
		second_email = f"second.{frappe.generate_hash(length=8)}@example.com"
		excluded_email = f"excluded.{frappe.generate_hash(length=8)}@example.com"
		create_opposition(excluded_email, scope="List", email_group=email_group.name)
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"csv.import.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "CSV Import Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")
		csv_content = (
			"Email;Name\n"
			f"{first_email};First\n"
			f"{first_email.upper()};Repeated\n"
			f"{second_email};Second\n"
			f"{excluded_email};Excluded\n"
			"not-an-email;Invalid\n"
		)

		mapping = {"first_name": 1}
		with self.set_user(manager.name):
			preview = preview_csv_import(email_group.name, csv_content, column_mapping=mapping, start=3, page_length=1)
			first_import = add_csv_import(email_group.name, csv_content, column_mapping=mapping, confirm_missing_status=True, import_filename="members.csv")
			second_import = add_csv_import(email_group.name, csv_content, column_mapping=mapping, confirm_missing_status=True)

		self.assertEqual(preview["rows"][0]["status"], "excluded")
		self.assertTrue(preview["rows"][0].get("metadata_warning"))
		excluded_row = next(row for row in first_import["rows"] if row["status"] == "excluded")
		self.assertEqual(excluded_row["metadata_warning"], preview["rows"][0]["metadata_warning"])
		self.assertFalse(frappe.db.exists("Email Group Member", {"email_group": email_group.name, "email": excluded_email}))
		self.assertTrue(frappe.db.exists("Email Group Unsubscribe", {
			"canonical_email": excluded_email, "scope": "List", "email_group": email_group.name, "status": "Active"
		}))

		self.assertEqual(first_import["counts"]["imported"], 2)
		self.assertEqual(first_import["counts"]["internal_duplicate"], 1)
		self.assertEqual(first_import["counts"]["excluded"], 1)
		self.assertEqual(first_import["counts"]["invalid"], 1)
		self.assertEqual(second_import["counts"]["imported"], 0)
		self.assertEqual(second_import["counts"]["already_member"], 2)
		self.assertEqual(email_group.membership_mode, "Static")
		members = frappe.get_all(
			"Email Group Member",
			filters={"email_group": email_group.name},
			fields=["name", "email", "legal_basis", "legal_basis_source"],
		)
		self.assertEqual({member.email for member in members}, {first_email, second_email})
		self.assertTrue(all(member.legal_basis_source == "List Default" for member in members))
		self.assertTrue(all(member.legal_basis == email_group.default_legal_basis for member in members))
		origins = frappe.get_all(
			"Email Group Member Source",
			filters={"parent": ["in", [member.name for member in members]], "origin_type": "Import"},
			fields=["origin_key", "reference_doctype", "reference_name", "import_filename", "started_on", "started_by"],
		)
		self.assertEqual(len(origins), 2)
		self.assertEqual({origin.origin_key for origin in origins}, {"import"})
		self.assertTrue(all(origin.import_filename == "members.csv" for origin in origins))
		self.assertTrue(all(origin.started_on and origin.started_by == manager.name for origin in origins))
		self.assertTrue(all(not origin.reference_doctype and not origin.reference_name for origin in origins))

	# @dokos
	def test_csv_import_members_survive_later_synchronization(self):
		from frappe.email.doctype.email_group.email_group import add_csv_import
		from frappe.email.doctype.email_group.email_group_service import synchronize_members

		email_group = make_email_group(f"CSV Sync {frappe.generate_hash(length=8)}")
		email = f"csv.member.{frappe.generate_hash(length=8)}@example.com"
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"csv.sync.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "CSV Sync Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			result = add_csv_import(email_group.name, f"Email\n{email}\n", confirm_missing_status=True)
			synchronize_members(
				email_group.name,
				[],
				origin_type="Synchronized",
				reference_doctype="User",
			)

		self.assertEqual(result["counts"]["imported"], 1)
		member = frappe.get_doc("Email Group Member", {"email_group": email_group.name, "email": email})
		self.assertEqual(member.membership_status, "Active")
		self.assertEqual(
			[(source.origin_type, source.active) for source in member.sources],
			[("Import", 1)],
		)

	# @dokos
	# @dokos
	# @dokos
	# @dokos
	# @dokos
	def test_group_cannot_be_changed_to_legacy(self):
		email_group = make_email_group(f"_Test Legacy Group {frappe.generate_hash(length=8)}")
		email_group.email_group_type = "Legacy"
		with self.assertRaises(frappe.ValidationError):
			email_group.save()

	# @dokos
	def test_existing_legacy_group_remains_editable(self):
		email_group = make_email_group(f"_Test Historical Legacy {frappe.generate_hash(length=8)}")
		frappe.db.set_value("Email Group", email_group.name, "email_group_type", "Legacy")
		email_group.reload()
		email_group.title = f"{email_group.title} Updated"
		email_group.save()

	# @dokos
	def test_existing_group_can_remain_unqualified_until_migration(self):
		email_group = make_email_group(f"_Test Historical {frappe.generate_hash(length=8)}")
		# @dokos
		frappe.db.set_value(
			"Email Group",
			email_group.name,
			{"email_group_type": None, "default_legal_basis": None},
			update_modified=False,
		)
		email_group.reload()

		self.assertFalse(email_group.email_group_type)
		self.assertFalse(email_group.default_legal_basis)

	def test_import_with_filters(self):  # @dokos
		"""Import should only fetch records matching the stored filters."""
		email_group = make_email_group("Filtered Import")

		filters = [["User", "user_type", "=", "Website User"]]
		email_group.import_from("User", json.dumps(filters), auto_update=False)

		members = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="email"
		)
		website_users = eligible_user_emails({"user_type": "Website User"})
		all_users = frappe.get_all("User", pluck="email")

		self.assertEqual(sorted(members), sorted(website_users))
		# Filters must have excluded some users
		self.assertLess(len(members), len(all_users))

	def test_import_without_filters(self):  # @dokos
		"""Import without filters should fetch all records."""
		email_group = make_email_group("Unfiltered Import")

		email_group.import_from("User")
		members = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="email"
		)
		all_user_emails = eligible_user_emails()
		self.assertEqual(set(members), set(all_user_emails))
		member_names = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="name"
		)
		origin_rows = frappe.get_all(
			"Email Group Member Source",
			filters={"parent": ["in", member_names], "reference_doctype": "User"},
			fields=["name", "origin_type"],
		)
		self.assertEqual({row.origin_type for row in origin_rows}, {"Import"})
		from frappe.email.doctype.email_group.email_group import get_dashboard_data

		# @dokos
		imports = get_dashboard_data(email_group.name, origin_type="Import")
		self.assertEqual(imports["total"], len(all_user_emails))
		# @dokos
		frappe.db.set_value(
			"Email Group Member Source",
			{"name": ["in", [row.name for row in origin_rows]]},
			"origin_type",
			"Legacy",
		)
		# @dokos
		email_group.db_set("import_doctype", "User")
		# @dokos
		self.assertEqual(get_dashboard_data(email_group.name, origin_type="Import")["total"], 0)
		self.assertEqual(
			get_dashboard_data(email_group.name, origin_type="Legacy")["total"], len(all_user_emails)
		)
		# @dokos
		legacy = get_dashboard_data(email_group.name, origin_type="Legacy")
		self.assertTrue(
			all(
				source["origin_type"] == "Legacy" and not source["started_on"] and not source["started_by"]
				for member in legacy["members"]
				for source in member["sources"]
			)
		)
		self.assertEqual(get_dashboard_data(email_group.name, origin_type="Synchronized")["total"], 0)

	# @dokos
	def test_import_stores_source_for_auto_update(self):
		email_group = make_email_group("Auto Update Config")

		filters = [["User", "user_type", "=", "System User"]]
		email_group.import_from("User", json.dumps(filters), auto_update=True)

		email_group.reload()
		self.assertFalse(email_group.import_doctype)
		self.assertFalse(email_group.import_filters)
		source = frappe.get_doc("Email Group Source", {"email_group": email_group.name})
		self.assertEqual(source.source_doctype, "User")
		self.assertEqual(json.loads(source.filters), filters)
		# @dokos
		self.assertEqual(source.last_sync_status, "Succeeded")
		self.assertIsNotNone(source.last_sync_at)
		self.assertTrue(email_group.auto_update)

	# @dokos
	def test_legacy_import_data_applies_filters(self):
		"""Legacy synchronization should respect stored filters."""
		email_group = make_email_group("Auto Update Test")

		filters = [["User", "user_type", "=", "Website User"]]
		email_group.import_from("User", json.dumps(filters), auto_update=True)
		# @dokos
		email_group.db_set({"import_doctype": "User", "import_filters": json.dumps(filters)})

		# Clear members and re-run auto update
		frappe.db.delete("Email Group Member", {"email_group": email_group.name})
		email_group.reload()
		email_group.import_data()

		members = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="email"
		)
		website_users = eligible_user_emails({"user_type": "Website User"})
		self.assertEqual(sorted(members), sorted(website_users))
		member_names = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="name"
		)
		origin_rows = frappe.get_all(
			"Email Group Member Source",
			filters={"parent": ["in", member_names], "reference_doctype": "User"},
			fields=["name", "origin_type"],
		)
		self.assertEqual({row.origin_type for row in origin_rows}, {"Synchronized"})
		from frappe.email.doctype.email_group.email_group import get_dashboard_data

		# @dokos
		synchronized = get_dashboard_data(email_group.name, origin_type="Synchronized")
		self.assertEqual(synchronized["total"], len(website_users))
		self.assertTrue(
			all(
				source["origin_type"] == "Synchronized"
				for member in synchronized["members"]
				for source in member["sources"]
				if source["reference_doctype"] == "User"
			)
		)
		# @dokos
		frappe.db.set_value(
			"Email Group Member Source",
			{"name": ["in", [row.name for row in origin_rows]]},
			"origin_type",
			"Legacy",
		)
		# @dokos
		self.assertEqual(get_dashboard_data(email_group.name, origin_type="Synchronized")["total"], 0)
		self.assertEqual(
			get_dashboard_data(email_group.name, origin_type="Legacy")["total"], len(website_users)
		)
		self.assertEqual(get_dashboard_data(email_group.name, origin_type="Import")["total"], 0)

	# @dokos
	def test_sync_continues_past_a_broken_group(self):
		"""One group with an unusable import source must not block the other groups."""
		# @dokos
		broken_group = make_email_group("Broken Source")
		broken_group.db_set({"auto_update": 1, "import_doctype": "Note"})

		# @dokos
		healthy_group = make_email_group("Healthy Source")
		healthy_group.import_from("User", auto_update=True)
		# @dokos
		from frappe.email.doctype.email_group.email_group import save_import_source_config

		save_import_source_config(healthy_group.name, "User")
		frappe.db.delete("Email Group Member", {"email_group": healthy_group.name})

		self.run_sync(broken_group)
		self.run_sync(healthy_group)

		self.assertTrue(frappe.db.exists("Email Group Member", {"email_group": healthy_group.name}))
		self.assertEqual(
			frappe.db.get_value("Email Group Sync Log", {"email_group": broken_group.name}, "status"),
			"Failed",
		)

	def test_import_from_read_only_email_field(self):  # @dokos
		"""The import picker offers any Email-option field, so a Read Only one must import too."""
		email_field = frappe.get_meta("User").get_field("email")
		# @dokos
		email_group = make_email_group("Read Only Email")

		with patch.object(email_field, "fieldtype", "Read Only"):
			email_group.import_from("User")

		self.assertTrue(frappe.db.exists("Email Group Member", {"email_group": email_group.name}))

	def test_reimport_deactivates_non_matching_members(self):  # @dokos
		"""Re-importing keeps membership history while narrowing active members."""
		email_group = make_email_group("Cleanup Test")

		# Import all users first
		email_group.import_from("User")
		all_members = frappe.get_all(
			"Email Group Member", filters={"email_group": email_group.name}, pluck="email"
		)

		# Re-import with a filter — members outside the filter should be removed
		filters = [["User", "user_type", "=", "Website User"]]
		email_group.import_from("User", json.dumps(filters))

		# @dokos
		remaining = frappe.get_all(
			"Email Group Member",
			filters={"email_group": email_group.name, "membership_status": "Active"},
			pluck="email",
		)
		website_users = eligible_user_emails({"user_type": "Website User"})
		self.assertEqual(sorted(remaining), sorted(website_users))
		# @dokos
		self.assertEqual(
			frappe.db.count("Email Group Member", {"email_group": email_group.name}),
			len(all_members),
		)

	def test_import_excludes_globally_unsubscribed_email(self):  # @dokos
		"""A globally unsubscribed address must never become a member, even via import."""
		from frappe.email.doctype.email_group.email_group_service import synchronize_members

		email = f"excluded.{frappe.generate_hash(length=8)}@example.com"
		frappe.get_doc({"doctype": "Email Unsubscribe", "email": email, "global_unsubscribe": 1}).insert(
			ignore_permissions=True
		)
		try:
			email_group = make_email_group(f"Exclusion {frappe.generate_hash(length=8)}")
			result = synchronize_members(email_group.name, [{"email": email}], origin_type="Manual")
			self.assertEqual(result["results"][0]["status"], "excluded")
			self.assertFalse(frappe.db.exists("Email Group Member", {"email_group": email_group.name}))
		finally:
			frappe.db.delete("Email Unsubscribe", {"email": email})

	def test_add_subscribers_reports_already_subscribed(self):  # @dokos
		"""A second add of the same address must not silently report "0 subscribers added"."""
		from frappe.email.doctype.email_group.email_group import add_subscribers

		email_group = make_email_group("Duplicate Subscriber")
		email = "duplicate.subscriber@example.com"

		self.assertEqual(add_subscribers(email_group.name, [email], legal_basis="Consent (Opt-In)"), 1)
		member = frappe.get_doc("Email Group Member", {"email_group": email_group.name, "email": email})
		self.assertEqual(member.legal_basis, "Consent (Opt-In)")
		self.assertEqual(member.legal_basis_source, "Explicit")
		with self.assertRaises(frappe.ValidationError):
			add_subscribers(email_group.name, [email], legal_basis="invalid")

		frappe.clear_messages()
		self.assertEqual(add_subscribers(email_group.name, [email], legal_basis="Legitimate Interest"), 1)
		member.reload()
		self.assertEqual(member.legal_basis, "Consent (Opt-In)")

		messages = " ".join(msg.get("message", "") for msg in frappe.get_message_log())
		self.assertIn("0 subscribers added", messages)
		self.assertIn("1 already subscribed to this group", messages)

	def test_welcome_url(self):
		email_group = make_email_group("Test")
		email_group.welcome_url = "http://example.com/welcome?hello=world"
		email_group.add_query_parameters = 1
		email_group.save()

		welcome_url = email_group.get_welcome_url("mail@example.org")
		self.assertTrue(validate_url(welcome_url))
		self.assertIn(email_group.welcome_url, welcome_url)
		self.assertIn("email_group=Test", welcome_url)
		self.assertIn("email=mail%40example.org", welcome_url)

		email_group.add_query_parameters = 0
		welcome_url = email_group.get_welcome_url("mail@example.org")
		self.assertTrue(validate_url(welcome_url))
		self.assertIn(email_group.welcome_url, welcome_url)
		self.assertNotIn("email_group=Test", welcome_url)
		self.assertNotIn("email=mail%40example.org", welcome_url)

		email_group.welcome_url = ""
		self.assertEqual(email_group.get_welcome_url(), None)

	# @dokos
	def test_copy_addresses_uses_admissible_members_for_preview_copy_and_export(self):
		from frappe.email.doctype.email_group.email_group import (
			get_copy_addresses_data,
			get_dashboard_emails,
		)
		from frappe.email.doctype.email_group.email_group_service import add_members, create_opposition

		email_group = make_email_group(f"Copy Addresses {frappe.generate_hash(length=8)}")
		normal_email = f"member.{frappe.generate_hash(length=8)}@example.com"
		role_email = f"contact@{frappe.generate_hash(length=8)}.example.com"
		generic_origin_email = f"direct.{frappe.generate_hash(length=8)}@example.com"
		list_opt_out = f"list.optout.{frappe.generate_hash(length=8)}@example.com"
		type_opt_out = f"type.optout.{frappe.generate_hash(length=8)}@example.com"
		global_opt_out = f"global.optout.{frappe.generate_hash(length=8)}@example.com"
		invalid_email = f"invalid.source.{frappe.generate_hash(length=8)}@example.com"
		inactive_email = f"inactive.{frappe.generate_hash(length=8)}@example.com"
		add_members(
			email_group.name,
			[
				normal_email,
				role_email,
				list_opt_out,
				type_opt_out,
				global_opt_out,
				invalid_email,
				inactive_email,
			],
			origin={"origin_type": "Manual", "active": 1},
		)
		add_members(
			email_group.name,
			[
				{
					"email": generic_origin_email,
					"origin": {
						"origin_type": "Generic",
						"reference_doctype": "Email Group",
						"reference_name": email_group.name,
						"active": 1,
					},
				}
			],
			origin={"origin_type": "Manual", "active": 1},
		)
		create_opposition(list_opt_out, scope="List", email_group=email_group.name)
		create_opposition(type_opt_out, scope="Type", email_group_type=email_group.email_group_type)
		create_opposition(global_opt_out, scope="All Email Groups")
		frappe.get_doc(
			{"doctype": "Email Unsubscribe", "email": global_opt_out, "global_unsubscribe": 1}
		).insert(ignore_permissions=True)
		invalid_member = frappe.db.get_value(
			"Email Group Member",
			{"email_group": email_group.name, "canonical_email": invalid_email.casefold()},
			"name",
		)
		inactive_member = frappe.db.get_value(
			"Email Group Member",
			{"email_group": email_group.name, "canonical_email": inactive_email.casefold()},
			"name",
		)
		frappe.db.set_value("Email Group Member", invalid_member, "email", "invalid-address")
		frappe.db.set_value("Email Group Member", inactive_member, "membership_status", "Inactive")

		included = get_copy_addresses_data(email_group.name)
		excluded_generic = get_copy_addresses_data(email_group.name, include_generic=False)

		self.assertEqual(set(included["emails"]), {normal_email, role_email, generic_origin_email})
		self.assertEqual(
			included["counts"],
			{
				"active": 4,
				"inactive": 1,
				"unsubscribed": 3,
				"invalid": 1,
				"generic": 2,
				"recipients": 3,
			},
		)
		self.assertEqual(set(excluded_generic["emails"]), {normal_email})
		self.assertEqual(excluded_generic["counts"]["generic"], 2)
		self.assertEqual(get_dashboard_emails(email_group.name), included["emails"])

	# @dokos
	def test_copy_addresses_requires_group_read_permission(self):
		from frappe.email.doctype.email_group.email_group import get_copy_addresses_data

		email_group = make_email_group(f"Copy Address Permission {frappe.generate_hash(length=8)}")
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				get_copy_addresses_data(email_group.name)
		finally:
			frappe.set_user("Administrator")

	# @dokos
	def test_write_to_list_returns_only_currently_eligible_recipients(self):
		from frappe.email.doctype.email_group.email_group import (
			get_copy_addresses_data,
			validate_email_group_recipients,
		)
		from frappe.email.doctype.email_group.email_group_service import add_members, create_opposition

		email_group = make_email_group(f"Write To List {frappe.generate_hash(length=8)}")
		eligible_email = f"eligible.{frappe.generate_hash(length=8)}@example.com"
		blocked_email = f"blocked.{frappe.generate_hash(length=8)}@example.com"
		add_members(
			email_group.name,
			[eligible_email, blocked_email],
			origin={"origin_type": "Manual", "active": 1},
		)
		create_opposition(blocked_email, scope="List", email_group=email_group.name)

		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"write.to.list.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "List Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			# @dokos
			with patch(
				"frappe.core.doctype.communication.email._make",
				return_value={"name": "_test_communication"},
			):
				self.assertEqual(
					frappe.get_attr("frappe.core.doctype.communication.email.make")(
						doctype="Email Group",
						name=email_group.name,
						send_email=1,
						bcc=eligible_email,
					),
					{"name": "_test_communication"},
				)
			self.assertEqual(
				get_copy_addresses_data(email_group.name, for_sending=True)["emails"], [eligible_email]
			)
			# @dokos
			self.assertEqual(
				get_copy_addresses_data(email_group.name, selected_emails=None, for_sending=True)["emails"],
				[eligible_email],
			)
			self.assertEqual(
				get_copy_addresses_data(email_group.name, selected_emails="", for_sending=True)["emails"], []
			)
			self.assertEqual(
				get_copy_addresses_data(email_group.name, selected_emails=[], for_sending=True)["emails"], []
			)
			self.assertEqual(
				get_copy_addresses_data(email_group.name, selected_emails=eligible_email, for_sending=True)[
					"emails"
				],
				[eligible_email],
			)
			self.assertEqual(
				get_copy_addresses_data(
					email_group.name,
					selected_emails=[eligible_email.upper()],
					for_sending=True,
				)["emails"],
				[eligible_email],
			)
			validate_email_group_recipients(email_group.name, "", "", eligible_email)
			with self.assertRaises(frappe.ValidationError):
				get_copy_addresses_data(
					email_group.name,
					selected_emails=[blocked_email],
					for_sending=True,
				)
			with self.assertRaises(frappe.ValidationError):
				validate_email_group_recipients(email_group.name, eligible_email, "", eligible_email)
			# @dokos
			with self.assertRaises(frappe.ValidationError):
				validate_email_group_recipients(email_group.name, "", "", blocked_email)

	# @dokos
	def test_write_to_list_partial_selection_and_email_permission(self):
		from frappe.email.doctype.email_group.email_group import get_copy_addresses_data
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"Partial selection {frappe.generate_hash(length=8)}")
		first = f"first.{frappe.generate_hash(length=8)}@example.com"
		second = f"second.{frappe.generate_hash(length=8)}@example.com"
		add_members(group.name, [first, second])
		self.assertEqual(
			get_copy_addresses_data(group.name, selected_emails=second, for_sending=True)["emails"], [second]
		)
		original_has_permission = frappe.has_permission

		def deny_email(*args, **kwargs):
			if kwargs.get("ptype") == "email":
				raise frappe.PermissionError
			return original_has_permission(*args, **kwargs)

		with patch("frappe.has_permission", side_effect=deny_email):
			with self.assertRaises(frappe.PermissionError):
				get_copy_addresses_data(group.name, for_sending=True)

	# @dokos
	def test_mailing_list_missing_outgoing_account_offers_authorized_link(self):
		from unittest.mock import MagicMock

		from frappe.core.doctype.communication.email import _make

		for can_read in (True, False):
			comm = MagicMock()
			comm.get_outgoing_email_account.return_value = None
			with (
				patch("frappe.core.doctype.communication.email.frappe.get_doc", return_value=comm),
				patch("frappe.core.doctype.communication.email.frappe.has_permission", return_value=can_read),
				self.assertRaises(frappe.OutgoingEmailError) as error,
			):
				_make(
					doctype="Email Group",
					name="Test",
					sender="test@example.com",
					bcc="member@example.com",
					send_email=True,
				)
			self.assertIn("no outgoing email account", str(error.exception))
			self.assertEqual("/app/email-account" in str(error.exception), can_read)
			comm.send_email.assert_not_called()

	# @dokos
	def test_communication_requires_mailing_list_recipients_in_bcc(self):
		from frappe.email.doctype.email_group.email_group_service import add_members

		email_group = make_email_group(f"BCC validation {frappe.generate_hash(length=8)}")
		email = f"bcc.validation.{frappe.generate_hash(length=8)}@example.com"
		add_members(email_group.name, [email], origin={"origin_type": "Manual", "active": 1})
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"bcc.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "BCC Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			with self.assertRaises(frappe.ValidationError):
				frappe.get_doc(
					{
						"doctype": "Communication",
						"communication_type": "Communication",
						"communication_medium": "Email",
						"sent_or_received": "Sent",
						"reference_doctype": "Email Group",
						"reference_name": email_group.name,
						"recipients": email,
						"subject": "BCC validation",
					}
				).insert(ignore_permissions=True)

			communication = frappe.get_doc(
				{
					"doctype": "Communication",
					"communication_type": "Communication",
					"communication_medium": "Email",
					"sent_or_received": "Sent",
					"reference_doctype": "Email Group",
					"reference_name": email_group.name,
					"bcc": email,
					"subject": "BCC validation",
				}
			).insert(ignore_permissions=True)

		self.assertEqual(communication.bcc, email)

	# @dokos
	def test_marketing_list_unsubscribe_message_is_disabled_for_service_lists(self):
		marketing_group = make_email_group(f"Marketing unsubscribe {frappe.generate_hash(length=8)}")
		service_group = make_email_group(f"Service unsubscribe {frappe.generate_hash(length=8)}")
		service_group.email_group_type = "Service"
		service_group.save()

		marketing_communication = frappe.new_doc(
			"Communication", reference_doctype="Email Group", reference_name=marketing_group.name
		)
		service_communication = frappe.new_doc(
			"Communication", reference_doctype="Email Group", reference_name=service_group.name
		)

		self.assertEqual(
			marketing_communication.get_unsubscribe_message(), "Unsubscribe from this mailing list"
		)
		self.assertEqual(service_communication.get_unsubscribe_message(), "")
		self.assertTrue(
			frappe.new_doc(
				"Email Queue", reference_doctype="Email Group", reference_name=marketing_group.name
			).is_newsletter_email()
		)
		self.assertFalse(
			frappe.new_doc(
				"Email Queue", reference_doctype="Email Group", reference_name=service_group.name
			).is_newsletter_email()
		)

		from frappe.email.queue import unsubscribe

		unsubscribe_email = f"unsubscribe.{frappe.generate_hash(length=8)}@example.com"
		previous_form_dict = frappe.local.form_dict
		previous_request = getattr(frappe.local, "request", None)
		frappe.local.form_dict = frappe._dict(action="confirm-list")
		frappe.local.request = frappe._dict(method="POST")
		self.addCleanup(setattr, frappe.local, "form_dict", previous_form_dict)
		self.addCleanup(setattr, frappe.local, "request", previous_request)
		with self.set_user("Guest"), patch.object(frappe.db, "commit"):
			frappe.form_dict.action = "confirm-list"
			unsubscribe("Email Group", marketing_group.name, unsubscribe_email)
		self.assertTrue(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{
					"canonical_email": unsubscribe_email,
					"scope": "List",
					"email_group": marketing_group.name,
					"source": "Self Service",
					"status": "Active",
				},
			)
		)
		self.assertFalse(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{"canonical_email": unsubscribe_email, "email_group": service_group.name},
			)
		)

	# @dokos
	def test_mailing_list_preferences_require_final_confirmation(self):
		from frappe.email.queue import unsubscribe

		marketing_group = make_email_group(f"Preferences {frappe.generate_hash(length=8)}")
		service_group = make_email_group(f"Service preferences {frappe.generate_hash(length=8)}")
		service_group.email_group_type = "Service"
		service_group.save()
		email = f"preferences.{frappe.generate_hash(length=8)}@example.com"
		previous_form_dict = frappe.local.form_dict
		previous_request = getattr(frappe.local, "request", None)
		responses = []
		frappe.local.form_dict = frappe._dict()
		frappe.local.request = frappe._dict(method="GET")
		self.addCleanup(setattr, frappe.local, "form_dict", previous_form_dict)
		self.addCleanup(setattr, frappe.local, "request", previous_request)

		with (
			self.set_user("Guest"),
			patch.object(frappe.db, "commit"),
			patch("frappe.respond_as_web_page", side_effect=lambda *args, **kwargs: responses.append(args)),
			patch("frappe.email.queue.get_url", side_effect=lambda url: url),
		):
			unsubscribe("Email Group", marketing_group.name, email)
			self.assertFalse(
				frappe.db.exists("Email Group Unsubscribe", {"canonical_email": email.casefold()})
			)

			frappe.form_dict.action = "list"
			unsubscribe("Email Group", marketing_group.name, email)
			self.assertIn('<form method="post"', responses[-1][1])
			self.assertIn('name="csrf_token"', responses[-1][1])
			self.assertFalse(
				frappe.db.exists("Email Group Unsubscribe", {"canonical_email": email.casefold()})
			)

			frappe.form_dict.action = "confirm-list"
			unsubscribe("Email Group", marketing_group.name, email)
			self.assertFalse(
				frappe.db.exists("Email Group Unsubscribe", {"canonical_email": email.casefold()})
			)

			frappe.local.request.method = "POST"
			unsubscribe("Email Group", marketing_group.name, email)
			unsubscribe("Email Group", marketing_group.name, email)

			frappe.local.request.method = "GET"
			frappe.form_dict.action = "marketing"
			unsubscribe("Email Group", marketing_group.name, email)
			frappe.form_dict.action = "confirm-marketing"
			frappe.local.request.method = "POST"
			unsubscribe("Email Group", marketing_group.name, email)

		self.assertTrue(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{
					"canonical_email": email.casefold(),
					"scope": "List",
					"email_group": marketing_group.name,
				},
			)
		)
		self.assertFalse(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{"canonical_email": email.casefold(), "email_group": service_group.name},
			)
		)
		self.assertTrue(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{
					"canonical_email": email.casefold(),
					"scope": "Type",
					"email_group_type": "Marketing",
				},
			)
		)
		self.assertEqual(frappe.db.count("Email Group Unsubscribe", {"canonical_email": email.casefold()}), 2)
		self.assertEqual(len(responses), 7)

	# @dokos
	def test_mailing_list_confirmation_post_requires_valid_signed_link(self):
		from frappe.email.queue import verify_mailing_list_confirmation
		from frappe.utils.verified_command import get_signed_params

		params = {
			"doctype": "Email Group",
			"name": f"List {frappe.generate_hash(length=8)}",
			"email": f"signed.{frappe.generate_hash(length=8)}@example.com",
			"action": "confirm-list",
		}
		query_string = get_signed_params(params)
		previous_request = getattr(frappe.local, "request", None)
		frappe.local.request = frappe._dict(query_string=query_string.encode(), args=frappe._dict(params))
		self.addCleanup(setattr, frappe.local, "request", previous_request)
		self.assertTrue(verify_mailing_list_confirmation(params["doctype"], params["name"], params["email"]))

		frappe.local.request.query_string = query_string.replace("confirm-list", "confirm-marketing").encode()
		self.assertFalse(verify_mailing_list_confirmation(params["doctype"], params["name"], params["email"]))

	# @dokos
	def test_dashboard_data_uses_visible_member_counts_and_source_failures(self):
		from frappe.client import get as get_document
		from frappe.email.doctype.email_group.email_group import get_dashboard_data, get_dashboard_emails
		from frappe.email.doctype.email_group.email_group_service import add_members, create_opposition

		email_group = make_email_group(f"Dashboard {frappe.generate_hash(length=8)}")
		active_email = f"active.{frappe.generate_hash(length=8)}@example.com"
		generic_email = f"generic.{frappe.generate_hash(length=8)}@example.com"
		add_members(email_group.name, [active_email], origin={"origin_type": "Manual", "active": 1})
		member = frappe.get_doc("Email Group Member", {"email_group": email_group.name, "email": active_email})
		member.first_name = "Ada"
		member.last_name = "Lovelace"
		member.save()
		generic_result = add_members(
			email_group.name,
			[generic_email],
			origin={
				"origin_type": "Generic",
				"reference_doctype": "Email Group",
				"reference_name": email_group.name,
				"active": 1,
			},
		)
		self.assertEqual(generic_result["results"][0]["status"], "added")
		create_opposition(generic_email, scope="List", email_group=email_group.name)
		frappe.get_doc(
			{
				"doctype": "Email Group Source",
				"email_group": email_group.name,
				"source_doctype": "User",
				"contact_discovery": "None",
				"selection_mode": "Direct Email",
				"generic_email_field": "email",
				"responsible_user": "Administrator",
				"last_sync_status": "Failed",
				"last_sync_error": "Connection unavailable",
			}
		).insert()

		manager_email = f"dashboard.manager.{frappe.generate_hash(length=8)}@example.com"
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": manager_email,
				"first_name": "Dashboard Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			data = get_dashboard_data(email_group.name)
			emails = get_dashboard_emails(email_group.name)
			generic_data = get_dashboard_data(email_group.name, category="Generic")
			legal_basis_data = get_dashboard_data(
				email_group.name, legal_basis=email_group.default_legal_basis
			)
			other_legal_basis_data = get_dashboard_data(email_group.name, legal_basis="Legacy - Undocumented")
			generic_origin_data = get_dashboard_data(email_group.name, origin_type="Generic")
			# @dokos
			origin_equals = get_dashboard_data(email_group.name, dashboard_filters=json.dumps([["origin_type", "=", "Generic"]]))
			origin_differs = get_dashboard_data(email_group.name, dashboard_filters=json.dumps([["origin_type", "!=", "Generic"]]))
			origin_contains = get_dashboard_data(email_group.name, dashboard_filters=json.dumps([["origin_type", "like", "%ner%"]]))
			combined = get_dashboard_data(email_group.name, category="Unsubscribed", dashboard_filters=json.dumps([["origin_type", "=", "Generic"], ["relationship", "=", "Unlinked"]]))
			with self.assertRaises(frappe.ValidationError):
				get_dashboard_data(email_group.name, dashboard_filters=json.dumps([["origin_type", ">", "Generic"]]))
			unlinked_data = get_dashboard_data(email_group.name, relationship="Unlinked")
			search_data = get_dashboard_data(email_group.name, search=active_email)
			name_search_data = get_dashboard_data(email_group.name, search="Ada Lovelace")
			page_data = get_dashboard_data(email_group.name, start=1, page_length=1)
			active_row = next(member for member in data["members"] if member["email"] == active_email)
			member_details = get_document("Email Group Member", name=active_row["name"])

		self.assertEqual(data["counts"]["all"], 2)
		self.assertEqual(active_row["member_label"], "Ada Lovelace")
		self.assertEqual([member["email"] for member in name_search_data["members"]], [active_email])
		self.assertEqual(data["counts"]["active"], 1)
		self.assertEqual(data["counts"]["unsubscribed"], 1)
		self.assertEqual(data["counts"]["generic"], 1)
		self.assertEqual(data["failed_sources"], 1)
		self.assertEqual(emails, [active_email])
		self.assertEqual([member["email"] for member in generic_data["members"]], [generic_email])
		self.assertEqual(legal_basis_data["total"], 2)
		self.assertEqual(other_legal_basis_data["total"], 0)
		self.assertEqual([member["email"] for member in generic_origin_data["members"]], [generic_email])
		# @dokos
		self.assertEqual([member["email"] for member in origin_equals["members"]], [generic_email])
		self.assertEqual([member["email"] for member in origin_differs["members"]], [active_email])
		self.assertEqual([member["email"] for member in origin_contains["members"]], [generic_email])
		self.assertEqual([member["email"] for member in combined["members"]], [generic_email])
		self.assertEqual(unlinked_data["total"], 2)
		self.assertTrue(generic_data["members"][0]["unsubscribed_on"])
		self.assertEqual([member["email"] for member in search_data["members"]], [active_email])
		self.assertEqual(len(page_data["members"]), 1)
		self.assertEqual(page_data["start"], 1)
		self.assertEqual(active_row["legal_basis"], email_group.default_legal_basis)
		self.assertEqual(active_row["legal_basis_source"], "List Default")
		self.assertTrue(active_row["legal_basis_recorded_on"])
		self.assertEqual(active_row["sources"][0]["origin_type"], "Manual")
		self.assertTrue(active_row["sources"][0]["started_on"])
		self.assertEqual(active_row["sources"][0]["started_by"], "Administrator")
		self.assertEqual(member_details["events"][0]["event_type"], "Subscribed")

		from frappe.email.doctype.email_group.email_group import reset_mailbox_error

		frappe.db.set_value("Email Group Member", member.name, "mailbox_not_found", 1)
		generic_member = generic_result["results"][0]["member"]
		frappe.db.set_value("Email Group Member", generic_member, "mailbox_not_found", 1)
		other_group = make_email_group(f"Other Dashboard {frappe.generate_hash(length=8)}")
		other_member = add_members(other_group.name, ["other-dashboard@example.com"])["results"][0]["member"]
		with self.set_user(manager.name):
			error_data = get_dashboard_data(email_group.name, category="Error")
			self.assertEqual(error_data["counts"]["error"], 2)
			self.assertEqual(error_data["counts"]["active"], 0)
			self.assertEqual(error_data["total"], 2)
			reset_mailbox_error(email_group.name, generic_member)
			self.assertTrue(frappe.db.get_value("Email Group Member", generic_member, "unsubscribed"))
			reset_mailbox_error(email_group.name, member.name)
			self.assertEqual(get_dashboard_emails(email_group.name), [active_email])
			with self.assertRaises(frappe.ValidationError):
				reset_mailbox_error(email_group.name, member.name)
			with self.assertRaises(frappe.PermissionError):
				reset_mailbox_error(email_group.name, other_member)

	# @dokos
	def test_dashboard_marks_common_role_addresses_as_generic(self):
		from frappe.email.doctype.email_group.email_group import get_dashboard_data
		from frappe.email.doctype.email_group.email_group_service import add_members

		email_group = make_email_group(f"Role Addresses {frappe.generate_hash(length=8)}")
		generic_email = f"contact@{frappe.generate_hash(length=8)}.example.com"
		personal_email = f"person.{frappe.generate_hash(length=8)}@example.com"
		add_members(
			email_group.name,
			[generic_email, personal_email],
			origin={"origin_type": "Manual", "active": 1},
		)

		data = get_dashboard_data(email_group.name, category="Generic")

		self.assertEqual(data["counts"]["generic"], 1)
		self.assertEqual([member["email"] for member in data["members"]], [generic_email])
		self.assertTrue(data["members"][0]["generic"])

	# @dokos
	def test_dashboard_data_requires_group_read_permission(self):
		from frappe.email.doctype.email_group.email_group import get_dashboard_data, reset_mailbox_error

		email_group = make_email_group(f"Dashboard Permission {frappe.generate_hash(length=8)}")
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				get_dashboard_data(email_group.name)
			with self.assertRaises(frappe.PermissionError):
				reset_mailbox_error(email_group.name, "missing")
		finally:
			frappe.set_user("Administrator")

	# @dokos
	def test_remove_member_creates_list_opposition_and_blocks_readdition(self):
		from frappe.email.doctype.email_group.email_group import (
			get_dashboard_data,
			remove_email_group_members,
		)
		from frappe.email.doctype.email_group.email_group_service import add_members, synchronize_members

		email_group = make_email_group(f"Remove Members {frappe.generate_hash(length=8)}")
		email = f"removed.{frappe.generate_hash(length=8)}@example.com"
		member = add_members(email_group.name, [email])["results"][0]["member"]
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"remove.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Remove Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			removed = remove_email_group_members(email_group.name, [member], action="remove")
			sync_after_removal = synchronize_members(email_group.name, [{"email": email}], origin_type="Dynamic")
			self.assertEqual(removed, {"removed": 1})
			self.assertEqual(sync_after_removal["counts"]["excluded"], 1)
			self.assertFalse(frappe.db.exists("Email Group Unsubscribe", {"email": email, "email_group": email_group.name}))
			self.assertEqual(add_members(email_group.name, [email])["counts"]["added"], 1)
			result = remove_email_group_members(email_group.name, [member])
			data = get_dashboard_data(email_group.name)
			added = add_members(email_group.name, [email])
			synchronized = synchronize_members(
				email_group.name,
				[{"email": email}],
				origin_type="Dynamic",
			)

		self.assertEqual(result, {"removed": 1})
		self.assertEqual(data["counts"]["active"], 0)
		self.assertEqual(data["counts"]["unsubscribed"], 1)
		self.assertEqual(added["counts"]["excluded"], 1)
		self.assertEqual(synchronized["counts"]["excluded"], 1)
		self.assertTrue(
			frappe.db.exists(
				"Email Group Unsubscribe",
				{"email": email, "scope": "List", "email_group": email_group.name, "status": "Active"},
			)
		)
		opposition_name = frappe.db.get_value(
			"Email Group Unsubscribe",
			{"email": email, "scope": "List", "email_group": email_group.name},
			"name",
		)
		opposition = frappe.get_doc("Email Group Unsubscribe", opposition_name)
		self.assertEqual(opposition.reason, "Removed by a mailing list manager.")
		member_doc = frappe.get_doc("Email Group Member", member)
		self.assertEqual(member_doc.membership_status, "Inactive")
		event = next(event for event in member_doc.events if event.reference_name == opposition.name)
		self.assertEqual(event.event_type, "Commercial Opposition")
		self.assertEqual(event.reason, opposition.reason)

	# @dokos
	def test_service_member_removal_requires_reason_and_records_event(self):
		from frappe.email.doctype.email_group.email_group import remove_email_group_members
		from frappe.email.doctype.email_group.email_group_service import add_members

		group = make_email_group(f"Service removal {frappe.generate_hash(length=8)}")
		group.email_group_type = "Service"
		group.save()
		email = f"service.removed.{frappe.generate_hash(length=8)}@example.com"
		member_name = add_members(group.name, [email])["results"][0]["member"]
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"service.remove.manager.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Service Remove Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user(manager.name):
			for reason in (None, "   "):
				with self.assertRaises(frappe.ValidationError):
					remove_email_group_members(group.name, [member_name], reason)
			self.assertFalse(
				frappe.db.exists(
					"Email Group Unsubscribe",
					{"email": email, "scope": "List", "email_group": group.name},
				)
			)
			result = remove_email_group_members(group.name, [member_name], "Requested by the member")

		self.assertEqual(result, {"removed": 1})
		opposition_name = frappe.db.get_value(
			"Email Group Unsubscribe",
			{"email": email, "scope": "List", "email_group": group.name},
			"name",
		)
		opposition = frappe.get_doc("Email Group Unsubscribe", opposition_name)
		self.assertEqual(opposition.reason, "Requested by the member")
		member_doc = frappe.get_doc("Email Group Member", member_name)
		event = next(event for event in member_doc.events if event.reference_name == opposition.name)
		self.assertEqual(event.event_type, "Unsubscribed")
		self.assertEqual(event.reason, opposition.reason)
		self.assertEqual(event.reference_doctype, "Email Group Unsubscribe")

	# @dokos
	def test_remove_email_group_members_checks_list_write_and_membership(self):
		from frappe.email.doctype.email_group.email_group import remove_email_group_members
		from frappe.email.doctype.email_group.email_group_service import add_members

		target_group = make_email_group(f"Remove Target {frappe.generate_hash(length=8)}")
		other_group = make_email_group(f"Remove Other {frappe.generate_hash(length=8)}")
		other_member = add_members(
			other_group.name,
			[f"other.{frappe.generate_hash(length=8)}@example.com"],
		)["results"][0]["member"]
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"remove.permission.{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Remove Permission",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		with self.set_user("Guest"), self.assertRaises(frappe.PermissionError):
			remove_email_group_members(target_group.name, [other_member])
		with self.set_user(manager.name), self.assertRaises(frappe.PermissionError):
			remove_email_group_members(target_group.name, [other_member])

	# @dokos
	def test_add_from_sources_require_group_write_permission(self):
		from frappe.email.doctype.email_group.email_group_resolver import get_add_from_sources

		email_group = make_email_group(f"Add From Source {frappe.generate_hash(length=8)}")
		manager_email = f"add.from.manager.{frappe.generate_hash(length=8)}@example.com"
		manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": manager_email,
				"first_name": "Add From Manager",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		manager.add_roles("Newsletter Manager")
		manager.add_roles("Desk User")

		registered_sources = [
			{
				"key": "test_source",
				"label": "Test Source",
				"doctype": "User",
				"reference_doctype": "User",
				"method": "frappe.client.get_list",
			}
		]
		get_hooks = frappe.get_hooks
		with patch(
			"frappe.get_hooks",
			side_effect=lambda hook=None, *args, **kwargs: (
				registered_sources
				if hook == "email_group_add_from_sources"
				else get_hooks(hook, *args, **kwargs)
			),
		):
			with self.set_user(manager.name):
				sources = get_add_from_sources(email_group.name)
			self.assertIn("Test Source", [source["label"] for source in sources])
			frappe.set_user("Guest")
			try:
				with self.assertRaises(frappe.PermissionError):
					get_add_from_sources(email_group.name)
			finally:
				frappe.set_user("Administrator")

	# @dokos
	def test_customer_group_source_available_without_app_hook(self):
		from frappe.email.doctype.email_group import email_group_resolver as resolver
		from frappe.email.doctype.email_group import email_group_service as service

		with (
			patch.object(service, "get_writable_group"),
			patch.object(frappe, "get_hooks", return_value=[]),
			patch.object(frappe.db, "exists", return_value=True),
			patch.object(frappe, "has_permission", return_value=True),
			patch.object(frappe, "get_meta") as get_meta,
		):
			get_meta.return_value.has_field.return_value = True
			sources = resolver.get_add_from_sources("Example")
			self.assertEqual(sources[0]["key"], "customer_group")
			self.assertTrue(sources[0]["include_children"])
			frappe.has_permission.side_effect = lambda doctype, *args: doctype != "Customer Group"
			self.assertEqual(resolver.get_add_from_sources("Example"), [])
