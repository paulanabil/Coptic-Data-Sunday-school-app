import json

import frappe

NAME_ROW = ["sb_name", "first_name", "cb_name_1", "second_name", "cb_name_2", "third_name", "cb_name_3", "fourth_name", "sb_id"]


def execute():
	"""The four names replace the full name (now hidden: it repeated them) where the form was arranged in Customize
	Form to show it: the Student form's first tab, Connections (2026-10-27)."""
	for doctype in ("Sunday School Student", "Sunday School Servant"):
		name = frappe.db.get_value("Property Setter", {"doc_type": doctype, "property": "field_order"})
		if not name:
			continue
		order = json.loads(frappe.db.get_value("Property Setter", name, "value") or "[]")
		if "full_name" not in order:
			continue
		order = [f for f in order if f not in NAME_ROW]
		at = order.index("full_name")
		frappe.db.set_value("Property Setter", name, "value", json.dumps(order[:at] + NAME_ROW + order[at:]))
		frappe.clear_cache(doctype=doctype)
