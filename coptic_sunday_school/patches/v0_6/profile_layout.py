import json

import frappe
from frappe.modules import scrub


def execute():
	"""Profile layout (2026-10-27): the four names in one row, Family and Church life as collapsible sections of the
	Details tab, Contact arranged as ERPNext's. Where the form was arranged in Customize Form (its field order), that
	order is kept up to the Details tab (e.g. Connections first, with the main fields) and the new layout follows."""
	for doctype in ("Sunday School Student", "Sunday School Servant"):
		name = frappe.db.get_value("Property Setter", {"doc_type": doctype, "property": "field_order"})
		if not name:
			continue
		path = frappe.get_module_path("people", "doctype", scrub(doctype), f"{scrub(doctype)}.json")
		fields = frappe.get_file_json(path)["field_order"]
		saved = json.loads(frappe.db.get_value("Property Setter", name, "value") or "[]")
		head = [f for f in saved[:saved.index("tab_details")] if f in fields] if "tab_details" in saved else []
		frappe.db.set_value("Property Setter", name, "value", json.dumps(head + [f for f in fields if f not in head]))
		frappe.clear_cache(doctype=doctype)
