import json

import frappe

BLOCKS = ["sb_activity", "activity_html", "sb_stats", "stats_html", "cb_stats", "competitions_html"]


def execute():
	"""The Connections tab's Activity and Stats became fields (2026-10-27): where the form was arranged in Customize
	Form, they go at the top of the Connections tab, where they were shown before; the rest stays as arranged."""
	doctype = "Sunday School Student"
	name = frappe.db.get_value("Property Setter", {"doc_type": doctype, "property": "field_order"})
	if not name:
		return
	order = json.loads(frappe.db.get_value("Property Setter", name, "value") or "[]")
	if "tab_connections" not in order or any(f in order for f in BLOCKS):
		return
	at = order.index("tab_connections") + 1
	frappe.db.set_value("Property Setter", name, "value", json.dumps(order[:at] + BLOCKS + order[at:]))
	frappe.clear_cache(doctype=doctype)
