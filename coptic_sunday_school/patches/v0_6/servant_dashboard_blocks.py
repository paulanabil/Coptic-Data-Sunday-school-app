import json

import frappe

BLOCKS = ["sb_activity", "activity_html", "sb_stats", "stats_html", "cb_stats", "competitions_html", "sb_links", "links_html"]


def execute():
	"""The Servant's Connections tab got all the Student's blocks as fields (2026-10-28): where the form was arranged
	in Customize Form, the missing ones go after the last block it already has (else at the top of the tab)."""
	doctype = "Sunday School Servant"
	name = frappe.db.get_value("Property Setter", {"doc_type": doctype, "property": "field_order"})
	if not name:
		return
	order = json.loads(frappe.db.get_value("Property Setter", name, "value") or "[]")
	missing = [b for b in BLOCKS if b not in order]
	if "tab_connections" not in order or not missing:
		return
	have = [order.index(b) for b in BLOCKS if b in order]
	at = max(have) + 1 if have else order.index("tab_connections") + 1
	frappe.db.set_value("Property Setter", name, "value", json.dumps(order[:at] + missing + order[at:]))
	frappe.clear_cache(doctype=doctype)
