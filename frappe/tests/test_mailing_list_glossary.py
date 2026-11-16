# Copyright (c) 2026, Dokos SAS and contributors
# License: MIT. See LICENSE

# @dokos
import re
import unittest
from pathlib import Path

from babel.messages.pofile import read_po

import frappe

FR_PO = Path(frappe.__file__).parent / "locale" / "fr.po"

# Glossary of dokos/dokos#747, section 5: (msgid, msgctxt) -> French term.
GLOSSARY = {
	("Email Group", None): "Liste de diffusion",
	("Mailing List", None): "Liste de diffusion",
	("Marketing", "Email Group"): "Commerciale",
	("Marketing", "Email Group Unsubscribe"): "Commerciale",
	("Service", "Email Group"): "Information de service",
	("Service", "Email Group Unsubscribe"): "Information de service",
	("Static", None): "Statique",
	("Dynamic", None): "Dynamique",
	("Unsubscribed", None): "Désinscrit",
	("Generic", "Email Group Member Source"): "Adresse générique",
	("Consent (Opt-In)", None): "Consentement",
	("Legitimate Interest", None): "Intérêt légitime",
	("Contractual Necessity", None): "Exécution du contrat",
	("Run Import Now", None): "Synchroniser maintenant",
}

LEGACY_TERMS = re.compile(r"Mailing List|Groupe d'e-?mails?|Désabonn", re.IGNORECASE)


class TestMailingListGlossary(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		with FR_PO.open("rb") as handle:
			cls.catalog = read_po(handle)

	def test_glossary_terms_are_used(self):
		for (msgid, context), expected in GLOSSARY.items():
			message = self.catalog.get(msgid, context)
			self.assertIsNotNone(message, f"Missing entry: {msgid!r} ({context})")
			self.assertEqual(message.string, expected, f"{msgid!r} ({context})")

	def test_mailing_list_strings_avoid_legacy_terms(self):
		for message in self.catalog:
			if not any("email_group" in location for location, _line in message.locations):
				continue
			if isinstance(message.string, tuple):
				continue
			if message.id == "Email Unsubscribe" or message.id.startswith("Unsubscribed from Newsletter"):
				continue
			self.assertIsNone(
				LEGACY_TERMS.search(message.string or ""),
				f"Legacy term in the translation of {message.id!r}: {message.string!r}",
			)
