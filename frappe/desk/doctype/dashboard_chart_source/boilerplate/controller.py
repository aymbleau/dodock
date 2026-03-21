# Copyright (c) {year}, {app_publisher} and contributors
# For license information, please see license.txt


import frappe
from frappe.utils.dashboard import cache_source
from typing import Any


@frappe.whitelist()
@cache_source
def get(
	chart_name: Any=None,
	chart: Any=None,
	no_cache: Any=None,
	filters: Any=None,
	from_date: Any=None,
	to_date: Any=None,
	timespan: Any=None,
	time_interval: Any=None,
	heatmap_year: Any=None,
):
	labels, datapoints = [], []
