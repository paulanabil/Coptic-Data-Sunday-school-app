import json

import frappe

LINKS = ["sb_links", "links_html"]


def execute():
	"""The Connections tab's links (Attendance, Points, Follow-up) became a field too (2026-10-27): where the form was
	arranged in Customize Form, it goes right after Competitions, where the links were shown."""
	doctype = "Sunday School Student"
	name = frappe.db.get_value("Property Setter", {"doc_type": doctype, "property": "field_order"})
	if not name:
		return
	order = json.loads(frappe.db.get_value("Property Setter", name, "value") or "[]")
	if any(f in order for f in LINKS):
		return
	after = next((f for f in ("competitions_html", "tab_connections") if f in order), None)
	if not after:
		return
	at = order.index(after) + 1
	frappe.db.set_value("Property Setter", name, "value", json.dumps(order[:at] + LINKS + order[at:]))
	frappe.clear_cache(doctype=doctype)
