"""Link-field searches that follow the class chosen on a form (see public/js/class_filters.js).

The names come from enrollments / assignments, then frappe.get_list applies the viewer's own scope,
so a picker never offers someone the user couldn't open anyway."""

import frappe

from coptic_sunday_school import fuzzy


def _search(doctype, names, txt, start, page_len):
	"""Those of `names` matching `txt` (forgiving, best first: fuzzy.py), a page at a time."""
	found = fuzzy.names(doctype, txt, limit=0)
	if found is not None:
		names = set(names)
		names = [n for n in found if n in names]
	name_field = "display_name" if doctype == "Sunday School Servant" else "full_name"  # a priest with his title
	rows = frappe.get_list(doctype, filters={"name": ["in", list(names) or [""]], "status": "Active"},
						   fields=["name", name_field], order_by="full_name asc", limit=0, as_list=True)
	if found is not None:
		rows = fuzzy.order(rows, found)
	start = int(start or 0)
	return rows[start:start + int(page_len or 20)]


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def students_of_class(doctype, txt, searchfield, start, page_len, filters):
	names = frappe.get_all("Student Enrollment", {"class": filters.get("class"), "status": "Active"},
						   pluck="student", ignore_permissions=True)
	return _search("Sunday School Student", names, txt, start, page_len)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def servants_of_class(doctype, txt, searchfield, start, page_len, filters):
	klass = filters.get("class")
	names = set(frappe.get_all("Servant Assignment", {"class": klass, "is_active": 1}, pluck="servant",
							   ignore_permissions=True))
	return _search("Sunday School Servant", names, txt, start, page_len)
