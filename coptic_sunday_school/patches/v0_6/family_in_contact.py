import json

import frappe
from frappe.modules import scrub


def execute():
	"""The family moved from the Details tab into the contact details (2026-10-27): where the form was arranged in
	Customize Form, its fields go right before the Address section, in the new order; the rest stays as arranged."""
	for doctype in ("Sunday School Student", "Sunday School Servant"):
		name = frappe.db.get_value("Property Setter", {"doc_type": doctype, "property": "field_order"})
		if not name:
			continue
		path = frappe.get_module_path("people", "doctype", scrub(doctype), scrub(doctype) + ".json")
		with open(path) as f:
			new_order = json.load(f)["field_order"]
		family = new_order[new_order.index("sb_family"):new_order.index("sb_address")]
		order = json.loads(frappe.db.get_value("Property Setter", name, "value") or "[]")
		if "sb_address" not in order:
			continue
		order = [f for f in order if f not in family]
		at = order.index("sb_address")
		frappe.db.set_value("Property Setter", name, "value", json.dumps(order[:at] + family + order[at:]))
		frappe.clear_cache(doctype=doctype)
