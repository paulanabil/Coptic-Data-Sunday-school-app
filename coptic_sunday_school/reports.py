# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

"""Shared pieces of the attendance reports. Meetings and students are always read with frappe.get_list,
so a servant's report only covers the classes in their scope; attendance rows are then read for those meetings."""

import frappe

CODE = {"Present": "P", "Late": "L", "Excused": "E", "Absent": "A"}


def meeting_filters(f):
	"""Submitted meetings between f.from_date and f.to_date, narrowed by class / service / church."""
	q = {"status": "Submitted", "meeting_date": ["between", [f.from_date, f.to_date]]}
	q.update({k: f[k] for k in ("class", "service", "church") if f.get(k)})
	return q


def attendance_rows(meeting_names, with_reason=False):
	if not meeting_names:
		return []
	fields = ["parent", "student", "status"] + (["reason"] if with_reason else [])
	return frappe.get_all("Meeting Student Attendance", {"parenttype": "Sunday School Meeting", "parent": ["in", meeting_names]},
						  fields, limit=0)


def student_names(students):
	if not students:
		return {}
	return dict(frappe.get_all("Sunday School Student", {"name": ["in", students]}, ["name", "full_name"], as_list=True, limit=0))


def percent(part, whole):
	return round(100 * part / whole, 1) if whole else 0


def active_only(students):
	"""Drop students marked inactive: they keep their enrollment and history but no longer count as on the roll."""
	students = list(students)
	if not students:
		return students
	inactive = set(frappe.get_all("Sunday School Student", {"name": ["in", students], "status": ["!=", "Active"]},
								  pluck="name", ignore_permissions=True))
	return [s for s in students if s not in inactive]
