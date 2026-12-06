"""The class report: My class's first tab (the class at a glance) and the report pages behind it (page class-report).

Reads only. Meetings, students and reviews are read for one class the user may open (hub._class); the report
pages reuse the script reports' own execute, so a servant sees what those reports would show him."""

from datetime import date, datetime, timedelta

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_first_day, getdate, now_datetime, today

from coptic_sunday_school.hub import _class, _contact_methods, _phones, _students, _titles
from coptic_sunday_school.ledger import class_balance
from coptic_sunday_school.reports import attendance_rows, percent
from coptic_sunday_school.utils import period_start

ATTENDED = ("Present", "Late")
MEETING = "Sunday School Meeting"
TREND = 8  # meetings shown on the attendance trend


def _meetings(klass, limit=TREND, **filters):
	return frappe.get_all("Sunday School Meeting", {"class": klass, "status": "Submitted", **filters},
						  ["name", "meeting_date", "start_time", "lesson_leader", "lesson_leader_name", "lesson_topic"],
						  order_by="meeting_date desc, start_time desc", limit=limit, ignore_permissions=True)


def _servant_rows(meetings):
	if not meetings:
		return []
	return frappe.get_all("Meeting Servant Attendance", {"parenttype": "Sunday School Meeting", "parent": ["in", meetings]},
						  ["parent", "servant", "status"], limit=0)


def _class_servants(klass):
	return list(dict.fromkeys(frappe.get_all("Servant Assignment", {"class": klass, "is_active": 1}, pluck="servant",
											 order_by="creation asc", ignore_permissions=True)))


def _count(rows, parent):
	mine = [r for r in rows if r.parent == parent]
	return {"attended": sum(1 for r in mine if r.status in ATTENDED), "total": len(mine),
			"late": sum(1 for r in mine if r.status == "Late"), "excused": sum(1 for r in mine if r.status == "Excused")}


def _next_meeting(klass):
	from coptic_sunday_school.attendance.page.take_attendance.take_attendance import WEEKDAY_INDEX, _meeting_days, _span

	now, out = now_datetime(), []
	for d in _meeting_days(klass):
		day = now.date() + timedelta(days=(WEEKDAY_INDEX[d.weekday] - now.weekday()) % 7)
		start, end = _span(day, d)
		if end < now:
			day += timedelta(weeks=1)
			start, end = _span(day, d)
		out.append((start, end))
	if not out:
		return None
	start, end = min(out)
	return {"start": str(start), "end": str(end), "on_now": start <= now <= end}


def _birthdays(students, days=14):
	start, out = getdate(today()), []
	for s in students:
		if not s.date_of_birth:
			continue
		dob = getdate(s.date_of_birth)
		for year in (start.year, start.year + 1):
			try:
				when = dob.replace(year=year)
			except ValueError:  # 29 February
				when = date(year, 3, 1)
			if 0 <= (when - start).days <= days:
				out.append({"student": s.name, "full_name": s.full_name, "image": s.student_image, "date": str(when),
							"age": year - dob.year, "in_days": (when - start).days})
				break
	return sorted(out, key=lambda b: b["in_days"])


def _followup(klass, students):
	"""Who was followed up since the class's last meeting ended, and how each servant's list stands."""
	names = {s.name for s in students}
	period = period_start(now_datetime(), klass)
	done = set(frappe.get_all("Follow-up Review", {"class": klass, "period_start": period, "student": ["in", list(names) or [""]]},
							  pluck="student", ignore_permissions=True))
	owner = {a.student: a.servant for a in frappe.get_all("Follow-up Assignment", {"class": klass, "is_active": 1},
														   ["student", "servant"], ignore_permissions=True) if a.student in names}
	servant_names = _titles("Sunday School Servant", "display_name", owner.values())
	images = dict(frappe.get_all("Sunday School Servant", {"name": ["in", list(set(owner.values())) or [""]]},
								 ["name", "servant_image"], as_list=True, ignore_permissions=True))
	by_servant = {}
	for st, sv in owner.items():
		b = by_servant.setdefault(sv, {"servant": sv, "full_name": servant_names.get(sv, sv), "image": images.get(sv),
									   "done": 0, "total": 0})
		b["total"] += 1
		b["done"] += st in done
	return {"done": len(done), "total": len(names), "since": str(period),
			"unassigned": len(names - set(owner)), "servants": sorted(by_servant.values(), key=lambda b: (b["done"] / b["total"], b["full_name"]))}


def _next_leader(klass):
	"""Who leads the next lesson, as the class's Lesson leaders table shows it (its first upcoming date)."""
	from coptic_sunday_school.follow_up.doctype.lesson_leader_rotation.lesson_leader_rotation import get_lesson_leaders

	turns = [(d, s) for s in get_lesson_leaders(klass)["servants"] for d in s["dates"]]
	if not turns:
		return None
	day, s = min(turns, key=lambda t: t[0])
	return {"servant": s["servant"], "full_name": s["full_name"], "date": day}


@frappe.whitelist()
def get_summary(klass):
	"""The class at a glance: the last meeting's students and servants, follow-up since that meeting, the attendance
	trend, who was absent twice in a row, the coming birthdays, the next meeting and the class's points."""
	c = _class(klass)
	students = _students(klass, ("date_of_birth",))
	meetings = _meetings(klass, meeting_date=["<=", today()])
	rows = attendance_rows([m.name for m in meetings])
	srows = _servant_rows([m.name for m in meetings])
	servants = _class_servants(klass)

	last = None
	if meetings:
		m = meetings[0]
		marks = {r.student: r.status for r in rows if r.parent == m.name}
		names = {s.name: s for s in students}
		last = {"meeting": m.name, "date": str(m.meeting_date), "lesson_leader": m.lesson_leader,
				"lesson_leader_name": m.lesson_leader_name or _titles("Sunday School Servant", "display_name", [m.lesson_leader]).get(m.lesson_leader), "lesson_topic": m.lesson_topic,
				"students": _count(rows, m.name), "servants": _count(srows, m.name),
				"absent": [{"student": st, "full_name": names[st].full_name, "image": names[st].student_image, "status": status}
						   for st, status in marks.items() if status not in ATTENDED and st in names]}
		if not last["servants"]["total"]:
			last["servants"] = {"attended": None, "total": len(servants)}  # servants' attendance wasn't taken

	trend = [{"meeting": m.name, "date": str(m.meeting_date), **_count(rows, m.name)} for m in reversed(meetings)]
	for t in trend:
		t["rate"] = percent(t["attended"], t["total"])

	absent_twice = []
	if len(meetings) >= 2:
		twice = [{r.student for r in rows if r.parent == m.name and r.status == "Absent"} for m in meetings[:2]]
		absent_twice = [{"student": s.name, "full_name": s.full_name, "image": s.student_image, "phones": _phones(s)}
						for s in _students(klass, ("mobile", "father_mobile", "father_name", "mother_mobile", "mother_name",
												   "parent_mobile", "parent_name"))
						if s.name in twice[0] & twice[1]]

	service_classes = frappe.get_all("Sunday School Class", {"service": c.service, "is_active": 1}, pluck="name",
									 ignore_permissions=True)
	balances = sorted(((class_balance(k), k) for k in service_classes), reverse=True)
	return {
		"class": klass, "students": len(students), "servants": len(servants),
		"last": last, "trend": trend, "followup": _followup(klass, students),
		"absent_twice": absent_twice, "birthdays": _birthdays(students),
		"next_meeting": _next_meeting(klass), "next_leader": _next_leader(klass),
		"points": {"value": int(class_balance(klass)), "rank": 1 + [k for _b, k in balances].index(klass) if klass in service_classes else None,
				   "of": len(service_classes)},
		"new_this_month": frappe.db.count("Student Enrollment", {"class": klass, "status": "Active",
																 "start_date": [">=", get_first_day(today())]}),
	}


# ---- the report pages ----

def _range(filters, days):
	f = frappe._dict(frappe.parse_json(filters) or {})
	f.from_date, f.to_date = getdate(f.get("from_date") or add_days(today(), -days)), getdate(f.get("to_date") or today())
	return f


@frappe.whitelist()
def get_report(klass, report, filters=None):
	c = _class(klass)
	fn = REPORTS.get(report)
	if not fn:
		frappe.throw(_("Unknown report"))
	return {"class": klass, "class_title": c.class_name, "service": c.service, **fn(c, filters)}


def _attendance_sheet(c, filters):
	from coptic_sunday_school.attendance.report.monthly_attendance_sheet.monthly_attendance_sheet import execute

	f = frappe._dict(frappe.parse_json(filters) or {})
	year, month = cint(f.year) or getdate().year, cint(f.month) or getdate().month
	cols, data, _m, _c, summary = execute({"class": c.name, "year": year, "month": month})
	meetings = [{"key": col["fieldname"], "label": col["label"]} for col in cols if col["fieldname"].startswith("m")
				and col["fieldname"][1:].isdigit()]
	images = dict(frappe.get_all("Sunday School Student", {"name": ["in", [d["student"] for d in data] or [""]]},
								 ["name", "student_image"], as_list=True, ignore_permissions=True))
	for d in data:
		d["image"] = images.get(d["student"])
	return {"year": year, "month": month, "meetings": meetings, "rows": data, "summary": summary}


def _absent(c, filters):
	from coptic_sunday_school.attendance.report.absent_students.absent_students import execute

	f = _range(filters, 30)
	_cols, data, _m, _c, summary = execute({"class": c.name, "from_date": f.from_date, "to_date": f.to_date,
											"include_excused": f.get("include_excused")})
	people = {}
	for d in data:
		p = people.setdefault(d["student"], {"student": d["student"], "full_name": d["student_name"], "times": d["times"],
											 "dates": [], "phones": _phones(d)})
		p["dates"].append({"date": str(d["meeting_date"]), "status": d["status"], "reason": d["reason"], "meeting": d["meeting"]})
	images = dict(frappe.get_all("Sunday School Student", {"name": ["in", list(people) or [""]]}, ["name", "student_image"],
								 as_list=True, ignore_permissions=True))
	for p in people.values():
		p["image"] = images.get(p["student"])
	return {"from_date": str(f.from_date), "to_date": str(f.to_date), "students": list(people.values()), "summary": summary}


def _classes(c, filters):
	from coptic_sunday_school.attendance.report.class_attendance_summary.class_attendance_summary import execute

	f = _range(filters, 30)
	_cols, data, _m, _c, summary = execute({"service": c.service, "from_date": f.from_date, "to_date": f.to_date})
	return {"from_date": str(f.from_date), "to_date": str(f.to_date), "rows": data, "summary": summary,
			"service_title": frappe.db.get_value("Sunday School Service", c.service, "service_name")}


def _contacts(c, filters):
	from coptic_sunday_school.people.report.student_contact_details.student_contact_details import execute

	_cols, data, _m, _c, summary = execute({"class": c.name, "status": "Active"})
	images = dict(frappe.get_all("Sunday School Student", {"name": ["in", [d["student"] for d in data] or [""]]},
								 ["name", "student_image"], as_list=True, ignore_permissions=True))
	for d in data:
		d["image"] = images.get(d["student"])
		d["phones"] = _phones(d)
	return {"rows": data, "summary": summary}


def _meeting_list(c, filters):
	f = _range(filters, 92)
	meetings = frappe.get_list("Sunday School Meeting", {"class": c.name, "meeting_date": ["between", [f.from_date, f.to_date]]},
							   ["name", "meeting_date", "start_time", "status", "lesson_leader", "lesson_leader_name",
								"lesson_topic", "meeting_type"], order_by="meeting_date desc, start_time desc", limit=0)
	names = [m.name for m in meetings]
	rows, srows = attendance_rows(names), _servant_rows(names)
	for m in meetings:
		m.students, m.servants = _count(rows, m.name), _count(srows, m.name)
		m.rate = percent(m.students["attended"], m.students["total"])
		m.meeting_date = str(m.meeting_date)
		m.start_time = str(m.start_time) if m.start_time else None
	return {"from_date": str(f.from_date), "to_date": str(f.to_date), "meetings": meetings}


def _points(c, filters):
	f = _range(filters, 92)
	entries = frappe.get_list("Points Transaction", {"class": c.name, "transaction_date": ["between", [f.from_date, f.to_date]]},
							  ["name", "student", "student_name", "points", "reason", "transaction_date", "source",
							   "reversed_by", "reverses", "awarded_by"], order_by="transaction_date desc, creation desc", limit=500)
	totals = dict(frappe.db.sql("""select student, sum(points) from `tabPoints Transaction` where `class`=%s group by student""",
								c.name))
	students = [{"student": s.name, "full_name": s.full_name, "image": s.student_image, "points": int(totals.get(s.name) or 0)}
				for s in _students(c.name)]
	users = _titles("User", "full_name", [e.awarded_by for e in entries])
	for e in entries:
		e.by, e.transaction_date = users.get(e.awarded_by) or e.awarded_by, str(e.transaction_date)
	return {"from_date": str(f.from_date), "to_date": str(f.to_date), "entries": entries,
			"students": sorted(students, key=lambda s: (-s["points"], s["full_name"] or ""))}


def _class_points(c, filters):
	entries = frappe.get_list("Class Points", {"class": c.name}, ["name", "points", "reason", "transaction_date",
																   "reversed_by", "reverses", "awarded_by", "balance_after"],
							  order_by="transaction_date desc, creation desc", limit=500)
	users = _titles("User", "full_name", [e.awarded_by for e in entries])
	for e in entries:
		e.by, e.transaction_date = users.get(e.awarded_by) or e.awarded_by, str(e.transaction_date)
	service_classes = frappe.get_all("Sunday School Class", {"service": c.service, "is_active": 1}, ["name", "class_name"],
									 ignore_permissions=True)
	board = sorted(({"class": k.name, "class_name": k.class_name, "points": int(class_balance(k.name))} for k in service_classes),
				   key=lambda b: -b["points"])
	return {"entries": entries, "points": int(class_balance(c.name)), "board": board}


def _followups(c, filters):
	"""Every call and visit in the period, with who did it and how; each servant's share; who no one reached."""
	f = frappe._dict(frappe.parse_json(filters) or {})
	since = f.get("period") or "meeting"
	if since == "meeting":
		f.from_dt = _period_moment(c.name)
	elif since == "month":
		f.from_dt = datetime.combine(get_first_day(today()), datetime.min.time())
	elif since == "3months":
		f.from_dt = datetime.combine(getdate(add_days(today(), -92)), datetime.min.time())
	else:
		f.from_dt = None
	q = {"class": c.name}
	if since == "meeting":
		q["period_start"] = period_start(now_datetime(), c.name)
	elif f.from_dt:
		q["review_date"] = [">=", f.from_dt]
	reviews = frappe.get_list("Follow-up Review", q, ["name", "student", "student_name", "servant", "servant_name", "review_date",
													  "contact_method", "review_notes"], order_by="review_date desc", limit=1000)
	students = _students(c.name, ("mobile", "father_mobile", "father_name", "mother_mobile", "mother_name",
								  "parent_mobile", "parent_name"))
	on_roll = {s.name: s for s in students}
	reached = {r.student for r in reviews}
	images = dict(frappe.get_all("Sunday School Student", {"name": ["in", list(reached) or [""]]}, ["name", "student_image"],
								 as_list=True, ignore_permissions=True))
	owner = {a.student: a.servant for a in frappe.get_all("Follow-up Assignment", {"class": c.name, "is_active": 1},
														   ["student", "servant"], ignore_permissions=True)}
	servant_names = _titles("Sunday School Servant", "display_name", list(owner.values()) + [r.servant for r in reviews])
	servant_images = dict(frappe.get_all("Sunday School Servant", {"name": ["in", list(servant_names) or [""]]},
										 ["name", "servant_image"], as_list=True, ignore_permissions=True))
	by_servant = {}
	for sv in set(owner.values()) | {r.servant for r in reviews if r.servant}:
		mine = {st for st, o in owner.items() if o == sv and st in on_roll}
		by_servant[sv] = {"servant": sv, "full_name": servant_names.get(sv, sv), "image": servant_images.get(sv),
						  "assigned": len(mine), "reached": len(mine & reached),
						  "visits": sum(1 for r in reviews if r.servant == sv)}
	methods = {}
	for r in reviews:
		methods[r.contact_method or ""] = methods.get(r.contact_method or "", 0) + 1
		r.image = images.get(r.student)
		r.review_date = str(r.review_date)
	waiting = [{"student": s.name, "full_name": s.full_name, "image": s.student_image, "phones": _phones(s),
				"servant": owner.get(s.name), "servant_name": servant_names.get(owner.get(s.name))}
			   for s in students if s.name not in reached]
	return {"period": since, "since": str(f.from_dt) if f.from_dt else None, "reviews": reviews,
			"reached": len(reached & set(on_roll)), "total": len(on_roll), "methods": methods,
			"servants": sorted(by_servant.values(), key=lambda b: (-b["visits"], b["full_name"] or "")),
			"waiting": waiting, "contact_methods": _contact_methods()}


def _period_moment(klass):
	"""When the current follow-up period began: the end of the class's last meeting (midnight of its week start without one)."""
	from coptic_sunday_school.attendance.page.take_attendance.take_attendance import _meeting_days, _span

	day = getdate(period_start(now_datetime(), klass))
	ends = [_span(day, d)[1] for d in _meeting_days(klass) if d.weekday == day.strftime("%A")]
	return max(ends) if ends else datetime.combine(day, datetime.min.time())


def _meeting(c, filters):
	"""One meeting: its lesson, and each student and servant by how he attended; the meetings before and after it."""
	name = (frappe.parse_json(filters) or {}).get("meeting")
	if not name or frappe.db.get_value(MEETING, name, "class") != c.name:
		frappe.throw(_("This meeting isn't one of this class's."))
	m = frappe.get_doc(MEETING, name)
	m.check_permission("read")
	students = {s.name: s for s in frappe.get_all(
		"Sunday School Student", {"name": ["in", [r.student for r in m.students] or [""]]},
		["name", "full_name", "student_image", "mobile", "father_mobile", "father_name", "mother_mobile", "mother_name",
		 "parent_mobile", "parent_name"], ignore_permissions=True)}
	servants = {s.name: s for s in frappe.get_all("Sunday School Servant", {"name": ["in", [r.servant for r in m.servants] or [""]]},
												 ["name", "full_name", "servant_image"], ignore_permissions=True)}
	around = frappe.get_all(MEETING, {"class": c.name}, ["name", "meeting_date"], order_by="meeting_date asc, start_time asc",
							limit=0, ignore_permissions=True)
	i = [x.name for x in around].index(m.name)
	return {
		"meeting": m.name, "date": str(m.meeting_date), "start_time": str(m.start_time) if m.start_time else None,
		"status": m.status, "meeting_type": m.meeting_type, "lesson_topic": m.lesson_topic, "remarks": m.remarks,
		"lesson_leader": m.lesson_leader, "lesson_leader_name": m.lesson_leader_name
		or _titles("Sunday School Servant", "display_name", [m.lesson_leader]).get(m.lesson_leader),
		# the name on the row, else the student's own (rows the import wrote had none: 2026-11-16)
		"students": [{"student": r.student, "full_name": r.student_name or (students.get(r.student) or {}).get("full_name") or r.student,
					  "status": r.status, "reason": r.reason,
					  "image": (students.get(r.student) or {}).get("student_image"),
					  "phones": _phones(students[r.student]) if r.student in students else []} for r in m.students],
		"servants": [{"servant": r.servant, "full_name": r.servant_name or (servants.get(r.servant) or {}).get("full_name") or r.servant,
					  "status": r.status, "reason": r.reason, "image": (servants.get(r.servant) or {}).get("servant_image")}
					 for r in m.servants],
		"prev": around[i - 1].name if i else None, "next": around[i + 1].name if i + 1 < len(around) else None,
	}


REPORTS = {
	"attendance-sheet": _attendance_sheet, "absent": _absent, "classes": _classes, "contacts": _contacts,
	"meetings": _meeting_list, "meeting": _meeting, "points": _points, "class-points": _class_points, "followups": _followups,
}
