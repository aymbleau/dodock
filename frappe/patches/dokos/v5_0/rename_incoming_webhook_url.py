import frappe


def execute():
	"""@dokos: rename the fork's "Incoming Webhook URL" to upstream's "Notification Webhook URL".

	Dokos generalized "Slack Webhook URL" into "Incoming Webhook URL" (patch v2_2). Upstream
	PR #44113 does the same under the name "Notification Webhook URL". Upstream's own rename
	patch only knows "Slack Webhook URL", so dokos sites need this one before the model sync.
	"""
	if frappe.db.exists("DocType", "Incoming Webhook URL") and not frappe.db.exists(
		"DocType", "Notification Webhook URL"
	):
		frappe.rename_doc("DocType", "Incoming Webhook URL", "Notification Webhook URL", force=True)
