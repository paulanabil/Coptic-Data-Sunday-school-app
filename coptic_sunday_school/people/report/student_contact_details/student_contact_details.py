# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

"""Students with every number to reach them and their parents — Education's Student and Guardian Contact Details."""

import frappe
from frappe import _

FIELDS = ["name", "full_name", "grade", "mobile", "father_name", "father_mobile", "mother_name", "mother_mobile",
		  "parent_name", "parent_mobile", "address", "area", "followup_servant", "status"]


def execute(filters=None):
	f = frappe._dict(filters or {})
	q = {k: f[k] for k in ("grade", "status") if f.get(k)}
	# class / service / church: where he is enrolled now (a student can be in several)
	where = {k: f[k] for k in ("class", "service", "church") if f.get(k)}
	enrollments = frappe.get_all("Student Enrollment", {"status": "Active", **where}, ["student", "class"], limit=0)
	if where:
		q["name"] = ["in", list({e.student for e in enrollments}) or [""]]
	data = frappe.get_list("Sunday School Student", filters=q, fields=FIELDS, order_by="full_name asc", limit=0)
	class_names = dict(frappe.get_all("Sunday School Class", {"name": ["in", list({e["class"] for e in enrollments}) or [""]]},
									  ["name", "class_name"], as_list=True, limit=0))
	classes = {}
	for e in enrollments:
		if e["class"]:  # his church / service memberships have no class
			classes.setdefault(e.student, []).append(class_names.get(e["class"]) or e["class"])
	for d in data:
		d["student"] = d.pop("name")
		d["class_name"] = "، ".join(classes.get(d["student"], []))
	summary = [{"label": _("Students"), "value": len(data), "datatype": "Int"},
			   {"label": _("Without any phone"), "datatype": "Int", "indicator": "Red",
				"value": sum(1 for d in data if not any(d[k] for k in ("mobile", "father_mobile", "mother_mobile", "parent_mobile")))}]
	return COLUMNS, data, None, None, summary


COLUMNS = [
	{"fieldname": "student", "label": _("Student"), "fieldtype": "Link", "options": "Sunday School Student", "width": 110},
	{"fieldname": "full_name", "label": _("Name"), "fieldtype": "Data", "width": 190},
	{"fieldname": "class_name", "label": _("Class"), "fieldtype": "Data", "width": 150},
	{"fieldname": "grade", "label": _("Grade"), "fieldtype": "Link", "options": "Grade", "width": 130},
	{"fieldname": "mobile", "label": _("Mobile"), "fieldtype": "Data", "width": 130},
	{"fieldname": "father_name", "label": _("Father Name"), "fieldtype": "Data", "width": 150},
	{"fieldname": "father_mobile", "label": _("Father Mobile"), "fieldtype": "Data", "width": 130},
	{"fieldname": "mother_name", "label": _("Mother Name"), "fieldtype": "Data", "width": 150},
	{"fieldname": "mother_mobile", "label": _("Mother Mobile"), "fieldtype": "Data", "width": 130},
	{"fieldname": "parent_name", "label": _("Parent Name"), "fieldtype": "Data", "width": 150},
	{"fieldname": "parent_mobile", "label": _("Parent Mobile"), "fieldtype": "Data", "width": 130},
	{"fieldname": "area", "label": _("Area"), "fieldtype": "Data", "width": 120},
	{"fieldname": "address", "label": _("Address"), "fieldtype": "Data", "width": 220},
	{"fieldname": "followup_servant", "label": _("Follow-up servant"), "fieldtype": "Data", "width": 140},
	{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 80},
]
