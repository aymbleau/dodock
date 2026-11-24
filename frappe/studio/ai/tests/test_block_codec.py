# @dokos: the compact block format keeps the elements and attributes that make a page accessible
from frappe.studio.ai.block_codec import BlockCodec
from frappe.tests import UnitTestCase


class TestBlockCodec(UnitTestCase):
	def test_attributes_survive_a_round_trip(self):
		block = {
			"componentId": "nav-1",
			"componentName": "container",
			"originalElement": "nav",
			"attributes": {"aria-label": "Pages", "id": "main-nav"},
			"children": [],
		}

		compact = BlockCodec.compress(block)
		self.assertEqual(compact["attrs"], {"aria-label": "Pages", "id": "main-nav"})
		self.assertEqual(compact["originalElement"], "nav")

		expanded = BlockCodec.expand(compact)
		self.assertEqual(expanded["attributes"], {"aria-label": "Pages", "id": "main-nav"})
		self.assertEqual(expanded["originalElement"], "nav")

	def test_a_block_without_attributes_gets_none(self):
		expanded = BlockCodec.expand({"name": "Button", "props": {"label": "Save"}})
		self.assertNotIn("attributes", expanded)
		self.assertNotIn("attrs", BlockCodec.compress(expanded))

	def test_attributes_that_are_not_a_mapping_are_dropped(self):
		self.assertNotIn("attributes", BlockCodec.expand({"name": "container", "attrs": "aria-label"}))
