import json

import frappe


def execute():
	"""The student's single class (and its service / church) became Class / Service / Church lists read from his
	active enrollments (2026-10-23): fill them for everyone. A Customize Form field order that placed the old
	fields gets the new ones in the same places, so the layout stays as it was tuned."""
	from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import sync_places

	for student in frappe.get_all("Sunday School Student", pluck="name"):
		sync_places(student)
	renamed = {"class": "classes", "service": "services", "home_church": "churches"}
	for ps in frappe.get_all("Property Setter", {"doc_type": "Sunday School Student", "property": "field_order"},
							 ["name", "value"]):
		order = json.loads(ps.value or "[]")
		new = [renamed.get(f, f) for f in order]
		if new != order:
			frappe.db.set_value("Property Setter", ps.name, "value", json.dumps(new), update_modified=False)
	frappe.clear_cache(doctype="Sunday School Student")
