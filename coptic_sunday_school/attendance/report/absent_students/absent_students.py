# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

"""Who missed submitted meetings in a period, with the numbers to call: the follow-up list."""

import frappe
from frappe import _
from frappe.utils import add_days, getdate, today

from coptic_sunday_school.reports import attendance_rows, meeting_filters


def execute(filters=None):
	f = frappe._dict(filters or {})
	f.from_date, f.to_date = getdate(f.from_date or add_days(today(), -7)), getdate(f.to_date or today())
	meetings = {m.name: m for m in frappe.get_list("Sunday School Meeting", filters=meeting_filters(f),
												   fields=["name", "meeting_date", "class"], limit=0)}
	statuses = ["Absent", "Excused"] if f.get("include_excused") else ["Absent"]
	rows = [r for r in attendance_rows(list(meetings), with_reason=True) if r.status in statuses]

	students = {s.name: s for s in frappe.get_list(
		"Sunday School Student", filters={"name": ["in", list({r.student for r in rows}) or [""]]},
		fields=["name", "full_name", "mobile", "father_mobile", "mother_mobile", "parent_mobile", "followup_servant"], limit=0)}
	class_names = dict(frappe.get_all("Sunday School Class", {"name": ["in", list({m["class"] for m in meetings.values()}) or [""]]},
									  ["name", "class_name"], as_list=True, limit=0))
	times = {}
	for r in rows:
		times[r.student] = times.get(r.student, 0) + 1

	data = []
	for r in rows:
		s, m = students.get(r.student), meetings[r.parent]
		if not s:
			continue  # outside the viewer's scope
		data.append({
			"meeting_date": m.meeting_date, "class": m["class"], "class_name": class_names.get(m["class"]),
			"student": s.name, "student_name": s.full_name, "status": r.status, "reason": r.reason,
			"times": times[r.student], "mobile": s.mobile, "father_mobile": s.father_mobile,
			"mother_mobile": s.mother_mobile, "parent_mobile": s.parent_mobile, "followup_servant": s.followup_servant,
			"meeting": m.name,
		})
	data.sort(key=lambda d: (-d["times"], d["class_name"] or "", d["student_name"] or "", d["meeting_date"]))
	summary = [
		{"label": _("Absences"), "value": len(data), "datatype": "Int", "indicator": "Red" if data else "Green"},
		{"label": _("Students"), "value": len({d["student"] for d in data}), "datatype": "Int"},
		{"label": _("Meetings"), "value": len(meetings), "datatype": "Int"},
	]
	return COLUMNS, data, None, None, summary


COLUMNS = [
	{"fieldname": "meeting_date", "label": _("Date"), "fieldtype": "Date", "width": 100},
	{"fieldname": "class_name", "label": _("Class"), "fieldtype": "Data", "width": 160},
	{"fieldname": "student", "label": _("Student"), "fieldtype": "Link", "options": "Sunday School Student", "width": 110},
	{"fieldname": "student_name", "label": _("Name"), "fieldtype": "Data", "width": 190},
	{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 85},
	{"fieldname": "times", "label": _("Times absent in period"), "fieldtype": "Int", "width": 110},
	{"fieldname": "reason", "label": _("Reason"), "fieldtype": "Data", "width": 140},
	{"fieldname": "mobile", "label": _("Mobile"), "fieldtype": "Data", "width": 130},
	{"fieldname": "father_mobile", "label": _("Father Mobile"), "fieldtype": "Data", "width": 130},
	{"fieldname": "mother_mobile", "label": _("Mother Mobile"), "fieldtype": "Data", "width": 130},
	{"fieldname": "parent_mobile", "label": _("Parent Mobile"), "fieldtype": "Data", "width": 130},
	{"fieldname": "followup_servant", "label": _("Follow-up servant"), "fieldtype": "Data", "width": 140},
	{"fieldname": "meeting", "label": _("Meeting"), "fieldtype": "Link", "options": "Sunday School Meeting", "width": 120},
]
