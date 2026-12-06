import json

import frappe


def execute():
	"""The Servant's Connections tab got an Activity field (2026-10-27): where the form was arranged in Customize
	Form, it goes at the top of that tab; the rest stays as arranged."""
	doctype = "Sunday School Servant"
	name = frappe.db.get_value("Property Setter", {"doc_type": doctype, "property": "field_order"})
	if not name:
		return
	order = json.loads(frappe.db.get_value("Property Setter", name, "value") or "[]")
	if "tab_connections" not in order or "activity_html" in order:
		return
	at = order.index("tab_connections") + 1
	frappe.db.set_value("Property Setter", name, "value", json.dumps(order[:at] + ["sb_activity", "activity_html"] + order[at:]))
	frappe.clear_cache(doctype=doctype)
