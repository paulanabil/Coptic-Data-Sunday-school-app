# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

"""Each class in a period: meetings held, students, and how they attended — with a chart to compare classes."""

import frappe
from frappe import _
from frappe.utils import add_days, getdate, today

from coptic_sunday_school.reports import active_only, attendance_rows, meeting_filters, percent


def execute(filters=None):
	f = frappe._dict(filters or {})
	f.from_date, f.to_date = getdate(f.from_date or add_days(today(), -30)), getdate(f.to_date or today())
	class_filters = {"is_active": 1, **{k: f[k] for k in ("service", "church") if f.get(k)}}
	classes = frappe.get_list("Sunday School Class", filters=class_filters, fields=["name", "class_name", "grade", "service"],
							  order_by="sequence asc, class_name asc", limit=0)
	meetings = frappe.get_list("Sunday School Meeting", filters=meeting_filters(f), fields=["name", "class"], limit=0)
	held, by_meeting = {}, {}
	for m in meetings:
		held[m["class"]] = held.get(m["class"], 0) + 1
		by_meeting[m.name] = m["class"]
	counts = {}
	for r in attendance_rows(list(by_meeting)):
		c = counts.setdefault(by_meeting[r.parent], dict.fromkeys(("Present", "Late", "Excused", "Absent"), 0))
		if r.status in c:
			c[r.status] += 1
	enrolled = {}
	rows = frappe.get_list("Student Enrollment", {"status": "Active", "class": ["in", [c.name for c in classes] or [""]]},
						   ["class", "student"], limit=0)
	on_roll = set(active_only(r.student for r in rows))
	for e in rows:
		if e.student in on_roll:
			enrolled[e["class"]] = enrolled.get(e["class"], 0) + 1

	data = []
	for c in classes:
		n = counts.get(c.name, dict.fromkeys(("Present", "Late", "Excused", "Absent"), 0))
		recorded = sum(n.values())
		data.append({"class": c.name, "class_name": c.class_name, "grade": c.grade, "service": c.service,
					 "students": enrolled.get(c.name, 0), "meetings": held.get(c.name, 0),
					 "present": n["Present"], "late": n["Late"], "excused": n["Excused"], "absent": n["Absent"],
					 "rate": percent(n["Present"] + n["Late"], recorded),
					 "avg": round((n["Present"] + n["Late"]) / held[c.name], 1) if held.get(c.name) else 0})
	shown = [d for d in data if d["meetings"]]
	chart = {
		"data": {"labels": [d["class_name"] for d in shown],
				 "datasets": [{"name": _("Attendance %"), "values": [d["rate"] for d in shown]}]},
		"type": "bar", "colors": ["#2490ef"], "fieldtype": "Percent",
	} if shown else None
	total = [sum(d[k] for d in data) for k in ("present", "late", "excused", "absent")]
	summary = [
		{"label": _("Classes"), "value": len(data), "datatype": "Int"},
		{"label": _("Meetings"), "value": len(meetings), "datatype": "Int"},
		{"label": _("Attendance"), "value": percent(total[0] + total[1], sum(total)), "datatype": "Percent"},
	]
	return COLUMNS, data, None, chart, summary


COLUMNS = [
	{"fieldname": "class", "label": _("Class"), "fieldtype": "Link", "options": "Sunday School Class", "width": 100},
	{"fieldname": "class_name", "label": _("Class name"), "fieldtype": "Data", "width": 170},
	{"fieldname": "grade", "label": _("Grade"), "fieldtype": "Link", "options": "Grade", "width": 140},
	{"fieldname": "service", "label": _("Service"), "fieldtype": "Link", "options": "Sunday School Service", "width": 150},
	{"fieldname": "students", "label": _("Students"), "fieldtype": "Int", "width": 85},
	{"fieldname": "meetings", "label": _("Meetings"), "fieldtype": "Int", "width": 85},
	{"fieldname": "avg", "label": _("Avg. attending"), "fieldtype": "Float", "width": 100, "precision": 1},
	{"fieldname": "present", "label": _("Present"), "fieldtype": "Int", "width": 80},
	{"fieldname": "late", "label": _("Late"), "fieldtype": "Int", "width": 70},
	{"fieldname": "excused", "label": _("Excused"), "fieldtype": "Int", "width": 80},
	{"fieldname": "absent", "label": _("Absent"), "fieldtype": "Int", "width": 80},
	{"fieldname": "rate", "label": _("Attendance %"), "fieldtype": "Percent", "width": 110},
]
