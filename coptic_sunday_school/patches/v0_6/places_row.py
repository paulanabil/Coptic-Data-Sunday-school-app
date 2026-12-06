import json

import frappe

PLACES = ["sb_places", "places_html"]


def execute():
	"""Church, Service and Class under the student's name (2026-10-27): where the form was arranged in Customize Form,
	the row goes right after the four names, as in the doctype."""
	doctype = "Sunday School Student"
	name = frappe.db.get_value("Property Setter", {"doc_type": doctype, "property": "field_order"})
	if not name:
		return
	order = json.loads(frappe.db.get_value("Property Setter", name, "value") or "[]")
	if "fourth_name" not in order or any(f in order for f in PLACES):
		return
	at = order.index("fourth_name") + 1
	frappe.db.set_value("Property Setter", name, "value", json.dumps(order[:at] + PLACES + order[at:]))
	frappe.clear_cache(doctype=doctype)
