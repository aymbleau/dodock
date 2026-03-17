# Copyright (c) 2021, Frappe Technologies and Contributors
# License: MIT. See LICENSE


import frappe
from frappe import _
from frappe.tests import IntegrationTestCase


class TestTranslation(IntegrationTestCase):
	def setUp(self):
		frappe.db.delete("Translation")

	def tearDown(self):
		frappe.local.lang = "en"
		from frappe.translate import clear_cache

		clear_cache()

	def test_doctype(self):
		doctype = "Translation"
		meta = frappe.get_meta(doctype)
		source_string = meta.get_label("translated_text")

		for lang in ["de", "bs", "zh", "hr", "en", "sv"]:
			frappe.local.lang = lang
			original_translation = _(source_string, context=doctype)
			new_translation = f"{original_translation} Customized"

			docname = create_translation(lang, source_string, new_translation, context=doctype)
			self.assertEqual(_(source_string, context=doctype), new_translation)

			frappe.delete_doc(doctype, docname)
			self.assertEqual(_(source_string, context=doctype), original_translation)

	def test_parent_language(self):
		data = {
			"Test Data": {
				"es": "datos de prueba",
				"es-MX": "pruebas de datos",
			},
			"Test Spanish": {
				"es": "prueba de español",
			},
		}

		for source_string, translations in data.items():
			for lang, translation in translations.items():
				create_translation(lang, source_string, translation)

		frappe.local.lang = "es"

		self.assertEqual(_("Test Data"), data["Test Data"]["es"])

		self.assertEqual(_("Test Spanish"), data["Test Spanish"]["es"])

		frappe.local.lang = "es-MX"

		# different translation for es-MX
		self.assertEqual(_("Test Data"), data["Test Data"]["es-MX"])

		# from spanish (general)
		self.assertEqual(_("Test Spanish"), data["Test Spanish"]["es"])

	def test_multi_language_translations(self):
		source = "User"
		self.assertNotEqual(_(source, lang="de"), _(source, lang="es"))

	def test_html_content_translation(self):
		source = """
			To add dynamic subject, use jinja tags like
			<div><pre><code>{{ doc.name }} Billed</code></pre></div>
		""".strip()
		target = """
			Um einen dynamischen Betreff hinzuzufügen, verwenden Sie Jinja-Tags wie
			<div><pre><code>{{ doc.name }} Abgerechnet</code></pre></div>
		""".strip()

		frappe.local.lang = "de"

		self.assertEqual(_(source), source)

		create_translation("de", source, target)

		self.assertEqual(_(source), target)

	def test_translated_html_is_sanitized(self):
		source = "Translation with HTML"
		target = """
			<span style="color:red" onclick="alert('xss')">Hallo</span>
			<script>alert("xss")</script>
			<iframe src="https://example.com"></iframe>
			<div>Ok</div>
		""".strip()

		docname = create_translation("de", source, target)
		translated_text = frappe.db.get_value("Translation", docname, "translated_text")

		source = """
			<span style="font-family: &quot;Amazon Ember&quot;, Arial, sans-serif; font-size:
			small; color: rgb(51, 51, 51);">MacBook Air lasts up to an incredible 12 hours between charges. So from your morning coffee to
			your evening commute, you can work unplugged. When it’s time to kick back and relax,
			you can get up to 12 hours of iTunes movie playback. And with up to 30 days of standby time,
			you can go away for weeks and pick up where you left off.Whatever the task,
			fifth-generation Intel Core i5 and i7 processors with Intel HD Graphics 6000 are up to it.</span><br>
		"""

		self.assertTrue(_(source), target)

	def test_html_message_translations(self):
		"""Test fallback for messages w/ HTML Tags"""
		message = "Hide descendant records of <b>For Value</b>."
		translated_message = "隐藏下层节点<b>值</b>"
		create_translation("zh", message, translated_message)
		self.assertEqual(_(message, lang="zh"), translated_message)


def get_translation_data():
	html_source_data = """<font color="#848484" face="arial, tahoma, verdana, sans-serif">
							<span style="font-size: 11px; line-height: 16.9px;">Test Data</span></font>"""
	html_translated_data = """<font color="#848484" face="arial, tahoma, verdana, sans-serif">
							<span style="font-size: 11px; line-height: 16.9px;"> testituloksia </span></font>"""

	return {
		"hr": ["Test data", "Testdaten"],
		"ms": ["Test Data", "ujian Data"],
		"et": ["Test Data", "testandmed"],
		"es": ["Test Data", "datos de prueba"],
		"en": ["Quotation", "Tax Invoice"],
		"fi": [html_source_data, html_translated_data],
	}


def create_translation(lang, source_string, new_translation) -> str:
	doc = frappe.new_doc("Translation")
	doc.language = lang
	doc.source_text = source_string
	doc.translated_text = new_translation
	doc.context = context
	doc.save()

	return doc.name
