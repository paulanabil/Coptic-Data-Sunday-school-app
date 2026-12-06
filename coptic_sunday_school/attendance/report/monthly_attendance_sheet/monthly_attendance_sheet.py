# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

"""One row per student of a class, one column per submitted meeting of the month (P / L / E / A),
then totals — Education's Student Monthly Attendance Sheet, by meeting instead of by calendar day."""

import calendar
from datetime import date

import frappe
from frappe import _
from frappe.utils import cint, getdate

from coptic_sunday_school.reports import CODE, active_only, attendance_rows, percent, student_names


def execute(filters=None):
	f = frappe._dict(filters or {})
	if not f.get("class"):
		return columns([]), []
	year, month = cint(f.year) or getdate().year, cint(f.month) or getdate().month
	start, end = date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])
	meetings = frappe.get_list("Sunday School Meeting", filters={"class": f["class"], "status": "Submitted",
																	"meeting_date": ["between", [start, end]]},
							   fields=["name", "meeting_date"], order_by="meeting_date asc, name asc", limit=0)
	marks = {}
	for r in attendance_rows([m.name for m in meetings]):
		marks.setdefault(r.student, {})[r.parent] = r.status

	enrolled = active_only(frappe.get_list("Student Enrollment", {"class": f["class"], "status": "Active"},
										   pluck="student", limit=0))
	students = list(dict.fromkeys([*enrolled, *marks]))
	names = student_names(students)
	data, totals = [], {"Present": 0, "Late": 0, "Excused": 0, "Absent": 0}
	for s in sorted(students, key=lambda s: names.get(s, s)):
		row = {"student": s, "student_name": names.get(s, s)}
		count = dict.fromkeys(totals, 0)
		for i, m in enumerate(meetings):
			status = marks.get(s, {}).get(m.name)
			row[f"m{i}"] = CODE.get(status, "")
			if status in count:
				count[status] += 1
		recorded = sum(count.values())
		row.update({k.lower(): v for k, v in count.items()}, rate=percent(count["Present"] + count["Late"], recorded))
		for k in totals:
			totals[k] += count[k]
		data.append(row)

	recorded = sum(totals.values())
	summary = [
		{"label": _("Meetings"), "value": len(meetings), "datatype": "Int"},
		{"label": _("Students"), "value": len(data), "datatype": "Int"},
		{"label": _("Attendance"), "value": percent(totals["Present"] + totals["Late"], recorded), "datatype": "Percent",
		 "indicator": "Green" if recorded and (totals["Present"] + totals["Late"]) / recorded >= 0.75 else "Orange"},
	]
	message = _("P = Present, L = Late, E = Excused, A = Absent. Only submitted meetings are counted.")
	return columns(meetings), data, message, None, summary


def columns(meetings):
	cols = [
		{"fieldname": "student", "label": _("Student"), "fieldtype": "Link", "options": "Sunday School Student", "width": 110},
		{"fieldname": "student_name", "label": _("Name"), "fieldtype": "Data", "width": 200},
	]
	cols += [{"fieldname": f"m{i}", "label": m.meeting_date.strftime("%d/%m"), "fieldtype": "Data", "width": 62,
			  "align": "center"} for i, m in enumerate(meetings)]
	cols += [
		{"fieldname": "present", "label": _("Present"), "fieldtype": "Int", "width": 80},
		{"fieldname": "late", "label": _("Late"), "fieldtype": "Int", "width": 70},
		{"fieldname": "excused", "label": _("Excused"), "fieldtype": "Int", "width": 80},
		{"fieldname": "absent", "label": _("Absent"), "fieldtype": "Int", "width": 80},
		{"fieldname": "rate", "label": _("Attendance %"), "fieldtype": "Percent", "width": 110},
	]
	return cols
