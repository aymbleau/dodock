# Copyright (c) 2021, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE
from typing import Any

import frappe
from frappe import _
from frappe.contacts.address_and_contact import set_link_title
from frappe.core.doctype.access_log.access_log import make_access_log
from frappe.core.doctype.dynamic_link.dynamic_link import deduplicate_dynamic_links
from frappe.model.document import Document
from frappe.model.naming import append_number_if_name_exists
from frappe.query_builder.functions import Coalesce, Locate, Lower, NullIf
from frappe.utils import cstr


class Contact(Document):
	_DOCTYPE_NAME = "Contact"

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.contacts.doctype.contact_email.contact_email import ContactEmail
		from frappe.contacts.doctype.contact_phone.contact_phone import ContactPhone
		from frappe.core.doctype.dynamic_link.dynamic_link import DynamicLink
		from frappe.types import DF

		address: DF.Link | None
		company_name: DF.Data | None
		department: DF.Data | None
		designation: DF.Data | None
		email_id: DF.Data | None
		email_ids: DF.Table[ContactEmail]
		first_name: DF.Data | None
		full_name: DF.Data | None
		gender: DF.Link | None
		google_contacts: DF.Link | None
		google_contacts_id: DF.Data | None
		image: DF.AttachImage | None
		is_primary_contact: DF.Check
		last_name: DF.Data | None
		links: DF.Table[DynamicLink]
		middle_name: DF.Data | None
		mobile_no: DF.Data | None
		phone: DF.Data | None
		phone_nos: DF.Table[ContactPhone]
		pulled_from_google_contacts: DF.Check
		salutation: DF.Link | None
		sync_with_google_contacts: DF.Check
		unsubscribed: DF.Check
		user: DF.Link | None
	# end: auto-generated types

	def autoname(self):
		# concat first and last name
		self.name = self._get_full_name()

		# concat party name if reqd
		for link in self.links:
			self.name = self.name + "-" + cstr(link.link_name).strip()
			break

		if frappe.db.exists("Contact", self.name):
			self.name = append_number_if_name_exists("Contact", self.name)

	def validate(self):
		self.full_name = self._get_full_name()
		self.normalize_email_ids()
		self.set_primary_email()
		self.clear_primary_phone_numbers()
		self.set_primary("phone")
		self.set_primary("mobile_no")

		self.set_user()

		set_link_title(self)
		deduplicate_dynamic_links(self)
		self.validate_primary_contact()

		if self.get("sync_with_google_contacts") and not self.get("google_contacts"):
			frappe.throw(_("Select Google Contacts to which contact should be synced."))

	def validate_primary_contact(self) -> None:
		if not self.is_primary_contact:
			return

		links = {(link.link_doctype, link.link_name) for link in self.links}
		if not links:
			return

		self._lock_linked_documents(links)
		primary_contacts = self._get_linked_primary_contacts(links)

		if primary_contacts:
			frappe.db.set_value("Contact", {"name": ["in", primary_contacts]}, "is_primary_contact", 0)

	def _lock_linked_documents(self, links: set[tuple[str, str]]) -> None:
		links_by_doctype = {}
		for doctype, name in links:
			links_by_doctype.setdefault(doctype, set()).add(name)

		# Lock in a stable order so concurrent primary-contact updates serialize without deadlocking.
		for doctype, names in sorted(links_by_doctype.items()):
			frappe.qb.get_query(
				doctype,
				fields=["name"],
				filters={"name": ["in", sorted(names)]},
				order_by="name",
				for_update=True,
			).run()

	def _get_linked_primary_contacts(self, links: set[tuple[str, str]]) -> list[str]:
		Contact = frappe.qb.DocType("Contact")
		DynamicLink = frappe.qb.DocType("Dynamic Link")

		link_filter = None
		for doctype, name in links:
			condition = (DynamicLink.link_doctype == doctype) & (DynamicLink.link_name == name)
			link_filter = condition if link_filter is None else link_filter | condition

		return (
			frappe.qb.from_(Contact)
			.join(DynamicLink)
			.on(DynamicLink.parent == Contact.name)
			.select(Contact.name)
			.distinct()
			.where(Contact.is_primary_contact == 1)
			.where(Contact.name != self.name)
			.where(DynamicLink.parenttype == "Contact")
			.where(DynamicLink.parentfield == "links")
			.where(link_filter)
		).run(pluck=True)

	def normalize_email_ids(self):
		"""Strip surrounding whitespace from every email so that lookups by address match.

		Addresses are compared verbatim across `Contact Email`, `Contact.email_id` and
		`Email Group Member.email`. MariaDB ignores trailing spaces but not leading ones,
		so an untrimmed child row silently breaks every one of those lookups.
		"""
		for d in self.email_ids:
			if d.email_id:
				d.email_id = d.email_id.strip()

	def set_user(self):
		if not self.user and self.email_id:
			self.user = frappe.db.get_value("User", {"email": self.email_id})

	def get_link_for(self, link_doctype):
		"""Return the link name, if exists for the given link DocType"""
		for link in self.links:
			if link.link_doctype == link_doctype:
				return link.link_name

		return None

	def has_link(self, doctype, name):
		for link in self.get("links"):
			if link.link_doctype == doctype and link.link_name == name:
				return True

	def get_link_to_doctype(self, doctype):
		for link in self.links:
			if link.link_doctype == doctype:
				return link.link_doctype, link.link_name
		return None, None

	def has_common_link(self, doc):
		reference_links = [(link.link_doctype, link.link_name) for link in doc.links]
		for link in self.links:
			if (link.link_doctype, link.link_name) in reference_links:
				return True

	def add_email(self, email_id, is_primary=0, autosave=False):
		email_id = (email_id or "").strip()
		if not frappe.db.exists("Contact Email", {"email_id": email_id, "parent": self.name}):
			self.append("email_ids", {"email_id": email_id, "is_primary": is_primary})

			if autosave:
				self.save(ignore_permissions=True)

	def add_phone(self, phone, is_primary_phone=0, is_primary_mobile_no=0, autosave=False):
		if not frappe.db.exists("Contact Phone", {"phone": phone, "parent": self.name}):
			self.append(
				"phone_nos",
				{
					"phone": phone,
					"is_primary_phone": is_primary_phone,
					"is_primary_mobile_no": is_primary_mobile_no,
				},
			)

			if autosave:
				self.save(ignore_permissions=True)

	def set_primary_email(self):
		if not self.email_ids:
			self.email_id = ""
			return

		if len([email.email_id for email in self.email_ids if email.is_primary]) > 1:
			frappe.throw(_("Only one {0} can be set as primary.").format(frappe.bold(_("Email ID"))))

		if len(self.email_ids) == 1:
			self.email_ids[0].is_primary = 1

		primary_email_exists = False
		for d in self.email_ids:
			if d.is_primary == 1:
				primary_email_exists = True
				self.email_id = d.email_id
				break

		if not primary_email_exists:
			self.email_ids[0].is_primary = 1
			self.email_id = self.email_ids[0].email_id

	def set_primary(self, fieldname):
		# Used to set primary mobile and phone no.
		if len(self.phone_nos) == 0:
			setattr(self, fieldname, "")
			return

		field_name = "is_primary_" + fieldname

		is_primary = [phone.phone for phone in self.phone_nos if phone.get(field_name)]

		if len(is_primary) > 1:
			frappe.throw(
				_("Only one {0} can be set as primary.").format(frappe.bold(frappe.unscrub(fieldname)))
			)

		primary_number_exists = False
		for d in self.phone_nos:
			if d.get(field_name) == 1:
				primary_number_exists = True
				setattr(self, fieldname, d.phone)
				break

		if not primary_number_exists:
			setattr(self, fieldname, "")

	def clear_primary_phone_numbers(self):
		self.phone = ""
		self.mobile_no = ""

	def after_rename(self, old_name, new_name, merge=False):
		if merge:
			for table in ("Contact Email", "Contact Phone", "Dynamic Link"):
				data = frappe.get_all(table, filters={"parenttype": "Contact", "parent": old_name})
				for d in data:
					frappe.db.set_value(table, d.name, "parent", new_name)

	def has_website_permission(self, ptype, user, verbose=False):
		"""Returns true if the user is linked to the contact"""
		return self.user == frappe.session.user

	def _get_full_name(self) -> str:
		return get_full_name(self.first_name, self.middle_name, self.last_name, self.company_name)

	def get_vcard(self):
		from vobject import vCard
		from vobject.vcard import Name

		vcard = vCard()
		vcard.add("fn").value = self.full_name

		name = Name()
		if self.first_name:
			name.given = self.first_name

		if self.last_name:
			name.family = self.last_name

		if self.middle_name:
			name.additional = self.middle_name

		vcard.add("n").value = name

		if self.designation:
			vcard.add("title").value = self.designation

		org_list = []
		if self.company_name:
			org_list.append(self.company_name)

		if self.department:
			org_list.append(self.department)

		if org_list:
			vcard.add("org").value = org_list

		for row in self.email_ids:
			email = vcard.add("email")
			email.value = row.email_id
			if row.is_primary:
				email.type_param = "pref"

		for row in self.phone_nos:
			tel = vcard.add("tel")
			tel.value = row.phone
			if row.is_primary_phone:
				tel.type_param = "home"

			if row.is_primary_mobile_no:
				tel.type_param = "cell"

		return vcard


@frappe.whitelist()
def download_vcard(contact: str):
	"""Download vCard for the contact"""
	contact = frappe.get_doc("Contact", contact)
	contact.check_permission()

	vcard = contact.get_vcard()
	make_access_log(doctype="Contact", document=contact.name, file_type="vcf")

	frappe.response["filename"] = f"{contact.name}.vcf"
	frappe.response["filecontent"] = vcard.serialize().encode("utf-8")
	frappe.response["type"] = "binary"


@frappe.whitelist()
def download_vcards(contacts: str):
	"""Download vCard for the contact"""
	import json

	from frappe.utils.data import now

	contact_ids = frappe.parse_json(contacts)

	vcards = []
	for contact_id in contact_ids:
		contact = frappe.get_doc("Contact", contact_id)
		contact.check_permission()
		vcard = contact.get_vcard()
		vcards.append(vcard.serialize())

	make_access_log(
		doctype="Contact",
		filters=json.dumps([["name", "in", contact_ids]], ensure_ascii=False, indent="\t"),
		file_type="vcf",
	)

	timestamp = now()[:19]  # remove milliseconds

	frappe.response["filename"] = f"{timestamp} Contacts.vcf"
	frappe.response["filecontent"] = "\n".join(vcards).encode("utf-8")
	frappe.response["type"] = "binary"


def get_default_contact(doctype, name):
	"""Return default contact for the given doctype, name."""
	Contact = frappe.qb.DocType("Contact")
	DynamicLink = frappe.qb.DocType("Dynamic Link")

	subquery = (
		frappe.qb.from_(Contact).select(Contact.is_primary_contact).where(Contact.name == DynamicLink.parent)
	)

	query = (
		frappe.qb.from_(DynamicLink)
		.select(DynamicLink.parent, Coalesce(subquery, 0).as_("is_primary_contact"))
		.where(DynamicLink.link_doctype == doctype)
		.where(DynamicLink.link_name == name)
		.where(DynamicLink.parenttype == "Contact")
	)

	out = query.run(as_dict=True)

	if out:
		for contact in out:
			if contact.is_primary_contact:
				return contact.parent
		return out[0].parent
	else:
		return None


@frappe.whitelist()
def invite_user(contact: str):
	contact = frappe.get_doc("Contact", contact)
	contact.check_permission()

	if not contact.email_id:
		frappe.throw(_("Please set Email Address"))

	user = frappe.get_doc(
		{
			"doctype": "User",
			"first_name": contact.first_name,
			"last_name": contact.last_name,
			"email": contact.email_id,
			"user_type": "Website User",
			"send_welcome_email": 1,
		}
	).insert()

	return user.name


@frappe.whitelist()
def get_contact_details(contact: str):
	contact = frappe.get_doc("Contact", contact)
	contact.check_permission()

	return {
		"contact_person": contact.get("name"),
		"contact_display": contact.get("full_name"),
		"contact_email": contact.get("email_id"),
		"contact_mobile": contact.get("mobile_no"),
		"contact_phone": contact.get("phone"),
		"contact_designation": contact.get("designation"),
		"contact_department": contact.get("department"),
	}


def update_contact(doc, method):
	"""Update contact when user is updated, if contact is found. Called via hooks"""
	contact_name = frappe.db.get_value("Contact", {"email_id": doc.name})
	if contact_name:
		contact = frappe.get_doc("Contact", contact_name)
		for key in ("first_name", "last_name", "phone"):
			if doc.get(key):
				contact.set(key, doc.get(key))
		contact.flags.ignore_mandatory = True
		contact.save(ignore_permissions=True)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def contact_query(
	doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict[str, Any]
):
	doctype = "Contact"
	if not frappe.get_meta(doctype).get_field(searchfield) and searchfield not in frappe.db.DEFAULT_COLUMNS:
		return []

	link_doctype = filters.get("link_doctype")
	link_name = filters.get("link_name")
	if not (link_doctype and link_name):
		return []

	Contact = frappe.qb.DocType(doctype)
	query = frappe.qb.get_query(
		Contact,
		fields=[Contact.name, Contact.full_name, Contact.company_name],
		filters=[
			[Contact[searchfield], "like", f"%{txt}%"],
			Contact.name.isin(get_linked_contacts_query(link_doctype, link_name)),
		],
		limit=page_len,
		offset=start,
		ignore_permissions=False,
	)

	if txt:
		# Locate is case-sensitive on Postgres, unlike the LIKE filter
		search_text = Lower(txt.replace("%", ""))
		full_name_position = NullIf(Locate(search_text, Lower(Contact.full_name)), 0)
		company_name_position = NullIf(Locate(search_text, Lower(Contact.company_name)), 0)
		relevance = (
			frappe.qb.terms.Case()
			.when(full_name_position.isnull(), Coalesce(company_name_position, 99999))
			.when(company_name_position.isnull(), full_name_position)
			.when(full_name_position <= company_name_position, full_name_position)
			.else_(company_name_position)
		)
		query = query.orderby(relevance)

	return query.orderby(Contact.idx, order=frappe.qb.desc).orderby(Contact.full_name).run()


def get_linked_contacts_query(link_doctype: str, link_name: str):
	"""Return a subquery of Contact names linked to the given document."""
	DynamicLink = frappe.qb.DocType("Dynamic Link")
	return (
		frappe.qb.from_(DynamicLink)
		.select(DynamicLink.parent)
		.where(DynamicLink.parenttype == "Contact")
		.where(DynamicLink.link_doctype == link_doctype)
		.where(DynamicLink.link_name == link_name)
	)


@frappe.whitelist()
def address_query(links: str | list):
	links = [
		{"link_doctype": d.get("link_doctype"), "link_name": d.get("link_name")}
		for d in frappe.parse_json(links)
	]
	result = []

	for link in links:
		if not frappe.has_permission(
			doctype=link.get("link_doctype"), ptype="read", doc=link.get("link_name")
		):
			continue

		res = frappe.db.sql(
			"""
			SELECT `tabAddress`.name
			FROM `tabAddress`, `tabDynamic Link`
			WHERE `tabDynamic Link`.parenttype='Address'
				AND `tabDynamic Link`.parent=`tabAddress`.name
				AND `tabDynamic Link`.link_doctype = %(link_doctype)s
				AND `tabDynamic Link`.link_name = %(link_name)s
		""",
			{
				"link_doctype": link.get("link_doctype"),
				"link_name": link.get("link_name"),
			},
			as_dict=True,
		)

		result.extend([l.name for l in res])

	return result


def get_contact_with_phone_number(number):
	if not number:
		return

	contacts = frappe.get_all(
		"Contact Phone",
		filters=[["phone", "like", f"%{number}"]],
		fields=["parent"],
		limit=1,
	)

	return contacts[0].parent if contacts else None


def get_contact_name(email_id: str) -> str | None:
	"""Return the contact ID for the given email ID."""
	for contact_id in frappe.get_all(
		"Contact Email", filters={"email_id": email_id, "parenttype": "Contact"}, pluck="parent"
	):
		if frappe.db.exists("Contact", contact_id):
			return contact_id


def get_contacts_linking_to(doctype, docname, fields=None):
	"""Return a list of contacts containing a link to the given document."""
	return frappe.get_list(
		"Contact",
		fields=fields,
		filters=[
			["Dynamic Link", "link_doctype", "=", doctype],
			["Dynamic Link", "link_name", "=", docname],
		],
	)


def get_contacts_linked_from(doctype, docname, fields=None):
	"""Return a list of contacts that are contained in (linked from) the given document."""
	link_fields = frappe.get_meta(doctype).get("fields", {"fieldtype": "Link", "options": "Contact"})
	if not link_fields:
		return []

	contact_names = frappe.get_value(doctype, docname, fieldname=[f.fieldname for f in link_fields])
	if not contact_names:
		return []

	return frappe.get_list("Contact", fields=fields, filters={"name": ("in", contact_names)})


def get_full_name(
	first: str | None = None,
	middle: str | None = None,
	last: str | None = None,
	company: str | None = None,
) -> str:
	full_name = " ".join(filter(None, [cstr(f).strip() for f in [first, middle, last]]))
	if not full_name and company:
		full_name = company

	return full_name


def get_contact_display_list(doctype: str, name: str) -> list[dict]:
	if not frappe.has_permission("Contact", "read"):
		return []

	return frappe.get_list(
		"Contact",
		filters=[
			["Dynamic Link", "link_doctype", "=", doctype],
			["Dynamic Link", "link_name", "=", name],
			["Dynamic Link", "parenttype", "=", "Contact"],
		],
		fields=["*"],
		order_by="is_primary_contact DESC, creation ASC",
	)


def get_contact_email_ids(contact: str) -> list[str]:
	"""Return every email address of a contact, trimmed and without blanks."""
	return [
		email.strip()
		for email in frappe.get_all(
			"Contact Email", filters={"parent": contact, "parenttype": "Contact"}, pluck="email_id"
		)
		if email and email.strip()
	]


def match_contact_email(contact: str, email: str) -> str | None:
	"""Return the contact's own spelling of `email`, or None if it does not belong to them.

	Matching ignores surrounding whitespace and case, mirroring the collation-insensitive
	comparison the database lookup used to provide.
	"""
	needle = (email or "").strip().casefold()
	if not needle:
		return None

	return next((e for e in get_contact_email_ids(contact) if e.casefold() == needle), None)


@frappe.whitelist()
def get_email_groups_for_contact(contact: str):
	# get all emails from Contact Email child table (not just primary)
	emails = get_contact_email_ids(contact)
	return frappe.get_all(
		"Email Group Member",
		filters={"email": ["in", emails]},
		fields=["name", "email_group", "email", "unsubscribed"],
	)


@frappe.whitelist()
def add_to_email_group(contact: str, email_group: str, email: str):
	# validate email belongs to contact, then call add_subscribers
	frappe.has_permission("Email Group Member", "write", throw=True)
	# verify email belongs to this contact
	matched_email = match_contact_email(contact, email)
	if not matched_email:
		frappe.throw(_("Email does not belong to this contact"))
	from frappe.email.doctype.email_group.email_group import add_subscribers

	add_subscribers(email_group, [matched_email])


@frappe.whitelist()
def remove_from_email_group(member_name: str, contact: str):
	# validate the member's email belongs to this contact
	frappe.has_permission("Email Group Member", "write", throw=True)
	member = frappe.get_doc("Email Group Member", member_name)
	if not match_contact_email(contact, member.email):
		frappe.throw(_("This member does not belong to this contact"))
	member.delete()


# @dokos
@frappe.whitelist(methods=["POST"])
def unsubscribe_from_commercial_email_groups(contact: str, email_group: str | None = None) -> dict[str, int]:
	contact_doc = frappe.get_doc("Contact", contact)
	contact_doc.check_permission("write")
	from frappe.email.doctype.email_group.email_group_service import (
		check_opposition_target_permission,
		create_opposition,
		normalize_email,
	)

	emails = {}
	for email in get_contact_email_ids(contact):
		normalized = normalize_email(email)
		emails.setdefault(normalized.casefold(), normalized)
	if not emails:
		return {"created": 0, "existing": 0, "memberships": 0}

	filters = {"canonical_email": ["in", list(emails)]}
	# @dokos
	if email_group:
		filters["email_group"] = email_group
	members = frappe.get_all(
		"Email Group Member",
		filters=filters,
		fields=["email_group", "canonical_email"],
	)
	groups = {
		group
		for group in {member.email_group for member in members}
		if frappe.db.get_value("Email Group", group, "email_group_type") == "Marketing"
	}
	# @dokos
	if email_group and email_group not in groups:
		frappe.throw(_("The Contact does not belong to this commercial mailing list."))
	if not groups:
		return {"created": 0, "existing": 0, "memberships": 0}

	frappe.has_permission("Email Group Unsubscribe", "create", throw=True)
	for group in sorted(groups):
		check_opposition_target_permission("List", group, None)

	created = 0
	existing = 0
	# @dokos
	processed = set()
	for member in members:
		if member.email_group not in groups:
			continue
		key = (member.canonical_email, member.email_group)
		if key in processed:
			continue
		processed.add(key)
		active_key = f"{member.canonical_email}|List|{member.email_group}"
		was_opposed = bool(frappe.db.exists("Email Group Unsubscribe", {"active_key": active_key}))
		# @dokos
		legacy_unsubscribed = frappe.db.exists(
			"Email Group Member",
			{
				"canonical_email": member.canonical_email,
				"email_group": member.email_group,
				"unsubscribed": 1,
			},
		)
		create_opposition(
			emails[member.canonical_email],
			scope="List",
			email_group=member.email_group,
			reason=_("Removed from Contact."),
			reconcile_all_groups=False,
		)
		if was_opposed or legacy_unsubscribed:
			existing += 1
		else:
			created += 1
	# @dokos
	membership_count = len(processed)
	return {"created": created, "existing": existing, "memberships": membership_count}
