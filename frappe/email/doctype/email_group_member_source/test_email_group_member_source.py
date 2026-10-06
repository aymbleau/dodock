# @dokos
import frappe

# @dokos
from frappe.email.doctype.email_group.test_utils import make_email_group
from frappe.tests import IntegrationTestCase


class TestEmailGroupMemberSource(IntegrationTestCase):
	def make_member(self):
		email_group = make_email_group(f"_Test Member Source {frappe.generate_hash(length=8)}")
		return frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": email_group.name,
				"email": f"member-{frappe.generate_hash(length=8)}@example.com",
			}
		).insert()

	def test_manual_origin_is_unique_per_member(self):
		member = self.make_member()
		self.assertEqual(member.sources[0].origin_type, "Manual")
		member.append("sources", {"origin_type": "Manual"})
		# @dokos
		with self.assertRaises((frappe.DuplicateEntryError, frappe.UniqueValidationError)):
			member.save()

	def test_dynamic_origin_requires_source_and_document(self):
		member = self.make_member()
		member.append("sources", {"origin_type": "Dynamic"})
		with self.assertRaises(frappe.ValidationError):
			member.save()

	def test_manual_origin_can_reference_a_document(self):
		member = self.make_member()
		member.append(
			"sources",
			{
				"origin_type": "Manual",
				"reference_doctype": "User",
				"reference_name": "Administrator",
			},
		)
		member.save()
		self.assertEqual(
			member.sources[-1].origin_key,
			"manual||User|Administrator",
		)

	def test_generic_origin_requires_a_document(self):
		member = self.make_member()
		member.append("sources", {"origin_type": "Generic"})
		with self.assertRaises(frappe.ValidationError):
			member.save()

	# @dokos
	def test_legacy_origin_cannot_be_created(self):
		member = self.make_member()
		member.append(
			"sources",
			{
				"origin_type": "Legacy",
				"reference_doctype": "User",
				"reference_name": "Administrator",
			},
		)
		with self.assertRaises(frappe.ValidationError):
			member.save()

	# @dokos
	def test_existing_legacy_origin_remains_editable(self):
		member = self.make_member()
		member.append(
			"sources",
			{
				"origin_type": "Manual",
				"reference_doctype": "User",
				"reference_name": "Administrator",
			},
		)
		member.save()
		legacy_source = member.sources[-1]
		frappe.db.set_value(
			"Email Group Member Source",
			legacy_source.name,
			{
				"origin_type": "Legacy",
				"origin_key": "legacy||User|Administrator",
			},
		)
		member.reload()
		member.save()
		self.assertEqual(member.sources[-1].origin_type, "Legacy")

	# @dokos
	def test_origins_can_coexist_for_one_member(self):
		member = self.make_member()
		source = frappe.get_doc(
			{
				"doctype": "Email Group Source",
				"email_group": member.email_group,
				"source_doctype": "User",
				"contact_discovery": "None",
				"selection_mode": "Direct Email",
				"generic_email_field": "email",
				"responsible_user": "Administrator",
			}
		).insert()
		member.append(
			"sources",
			{
				"origin_type": "Dynamic",
				"source": source.name,
				"reference_doctype": "User",
				"reference_name": "Administrator",
			},
		)
		member.save()
		self.assertEqual({source.origin_type for source in member.sources}, {"Manual", "Dynamic"})
