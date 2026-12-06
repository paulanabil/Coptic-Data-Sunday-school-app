"""Student profile now carries its main class (→ service, church) and a Grade link.
The old free-text "Grade /Academic Year" (school_grade) becomes the Grade it names; the class comes
from the student's active enrollment. Students with no enrollment keep an empty class until set."""

import frappe

from coptic_sunday_school.data_import import _key, _titles


def execute():
	grades = _titles("Grade")
	for doctype in ("Sunday School Student", "Sunday School Servant"):
		table = f"tab{doctype}"
		if not frappe.db.has_column(doctype, "school_grade"):
			continue
		for name, text in frappe.db.sql(f"select name, school_grade from `{table}` where ifnull(school_grade, '') != ''"
										" and ifnull(grade, '') = ''"):
			grade = grades.get(_key(text))
			if grade:
				frappe.db.set_value(doctype, name, "grade", grade, update_modified=False)

	for name in frappe.get_all("Sunday School Student", {"class": ["is", "not set"]}, pluck="name"):
		enr = frappe.get_all("Student Enrollment", {"student": name, "status": "Active"}, ["class"],
							 order_by="start_date asc, creation asc", limit=1)
		if not enr:
			continue
		c = frappe.db.get_value("Sunday School Class", enr[0]["class"], ["service", "church", "grade"], as_dict=True)
		values = {"class": enr[0]["class"], "service": c.service, "home_church": c.church}
		if not frappe.db.get_value("Sunday School Student", name, "grade"):
			values["grade"] = c.grade
		frappe.db.set_value("Sunday School Student", name, values, update_modified=False)
