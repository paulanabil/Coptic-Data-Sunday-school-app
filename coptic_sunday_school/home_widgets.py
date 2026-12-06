"""The widgets one adds with + to My class's Home tab (asked for on 2026-11-04), for a class, a service or a church.
The Home tab's first pieces come from class_report.get_summary and scope_report.get_scope_summary; these are the
others, loaded only for the widgets on the user's Home. Reads only, for a class the user may open (hub._class) or a
service or church he is over (scope_report._oversees)."""

from datetime import date

import frappe
from frappe import _
from frappe.utils import add_days, cint, add_months, get_first_day, getdate, now_datetime, today

from coptic_sunday_school.class_report import _meetings
from coptic_sunday_school.hub import PHONES, _class, _phones, _students, _titles
from coptic_sunday_school.permissions import servant_of
from coptic_sunday_school.reports import attendance_rows, percent
from coptic_sunday_school.scope_report import LEVELS, _oversees
from coptic_sunday_school.utils import period_start

ATTENDED = ("Present", "Late")
TOP = 5  # students on the points widget
POINTS_DAYS = 30
RECENT = 4  # meetings on a student's widget


@frappe.whitelist()
def get_widgets(level, name, keys):
	"""{key: its data} for each of `keys` this level has. A widget with a choice is asked for as "<widget>:<choice>":
	absent:<meetings>, top_students:<days>, birthdays:<next|prev><days>, student:<name>."""
	keys = frappe.parse_json(keys) if isinstance(keys, str) else keys
	place, out = _place(level, name), {}
	for k in keys or []:
		widget, _sep, choice = k.partition(":")
		if widget in CHOOSING and choice:
			out[k] = CHOOSING[widget](place, choice)
		elif k in WIDGETS:
			out[k] = WIDGETS[k](place)
	return out


@frappe.whitelist()
def get_student_choices(level, name):
	"""The students one can put a widget of on this Home: those enrolled in its classes."""
	place = _place(level, name)
	titles = _titles("Sunday School Class", "class_name", place.classes)
	return sorted(({"student": s.name, "full_name": s.full_name, "image": s.student_image, "class": k, "class_title": titles.get(k)}
				   for s, k in _students_of(place)), key=lambda s: s["full_name"] or "")


def _place(level, name):
	"""The level, the name, its active classes and the names above it (for announcements)."""
	if level == "Class":
		c = _class(name)
		return frappe._dict(level=level, name=name, classes=[name], chain=[c.name, c.service, c.church, c.governorate, c.diocese],
							filters={"class": name})
	if level not in LEVELS:
		frappe.throw(_("Unknown level"))
	if not _oversees(level, name):
		frappe.throw(_("You can't open this {0}.").format(_(level).lower()), frappe.PermissionError)
	doc = frappe.db.get_value(LEVELS[level][0], name, ["church", "governorate", "diocese"] if level == "Service"
							  else ["name as church", "governorate", "diocese"], as_dict=True)
	classes = frappe.get_all("Sunday School Class", {level.lower(): name, "is_active": 1}, pluck="name", ignore_permissions=True)
	return frappe._dict(level=level, name=name, classes=classes, filters={level.lower(): name},
						chain=[name] + ([doc.church] if level == "Service" else []) + [doc.governorate, doc.diocese])


def _students_of(place, fields=()):
	"""(student row, class) for each student enrolled in the place's classes."""
	return [(s, k) for k in place.classes for s in _students(k, fields)]


def _my_followups(place):
	"""The students given to the user to follow up and not followed up since their class's last meeting."""
	me = servant_of()
	if not me or not place.classes:
		return {"students": [], "done": 0, "total": 0}
	given = frappe.get_all("Follow-up Assignment", {"class": ["in", place.classes], "servant": me, "is_active": 1},
						   ["student", "class"], ignore_permissions=True)
	now, out, done = now_datetime(), [], 0
	titles = _titles("Sunday School Class", "class_name", [g["class"] for g in given])
	rows = {s.name: s for s, _k in _students_of(frappe._dict(classes=list({g["class"] for g in given})),
											   [f for f, _n, _l in PHONES] + [n for _f, n, _l in PHONES if n])}
	for g in given:
		s = rows.get(g.student)
		if not s:
			continue
		if frappe.db.exists("Follow-up Review", {"class": g["class"], "student": g.student, "period_start": period_start(now, g["class"])}):
			done += 1
			continue
		out.append({"student": s.name, "full_name": s.full_name, "image": s.student_image, "phones": _phones(s),
					"class": g["class"], "class_title": titles.get(g["class"])})
	return {"students": sorted(out, key=lambda s: s["full_name"] or ""), "done": done, "total": done + len(out)}


def _top_students(place, days=POINTS_DAYS):
	"""The students with the most points in the last `days` days."""
	since = add_days(today(), -min(max(cint(days), 1), 366))
	totals, names = {}, {}
	for r in frappe.get_all("Points Transaction", {**place.filters, "transaction_date": [">=", since]},
							["student", "student_name", "points"], ignore_permissions=True):
		totals[r.student] = totals.get(r.student, 0) + (r.points or 0)
		names[r.student] = r.student_name
	rows = [frappe._dict(student=k, student_name=names[k], points=v)
			for k, v in sorted(totals.items(), key=lambda x: -x[1])[:TOP]]
	images = dict(frappe.get_all("Sunday School Student", {"name": ["in", [r.student for r in rows] or [""]]},
								 ["name", "student_image"], as_list=True, ignore_permissions=True))
	return {"since": since, "students": [{"student": r.student, "full_name": r.student_name, "image": images.get(r.student),
										  "points": int(r.points or 0)} for r in rows if (r.points or 0) > 0]}


def _attendance(classes, start, end):
	meetings = frappe.get_all("Sunday School Meeting", {"class": ["in", classes or [""]], "status": "Submitted",
														"meeting_date": ["between", [start, end]]}, pluck="name", ignore_permissions=True)
	rows = attendance_rows(meetings)
	attended = sum(1 for r in rows if r.status in ATTENDED)
	return {"meetings": len(meetings), "attended": attended, "total": len(rows), "rate": percent(attended, len(rows))}


def _month(place):
	"""This month's attendance beside last month's."""
	first = getdate(get_first_day(today()))
	before = getdate(add_months(first, -1))
	return {"this": {"month": str(first), **_attendance(place.classes, first, today())},
			"last": {"month": str(before), **_attendance(place.classes, before, add_days(first, -1))}}


def _announcements(place):
	"""The latest published announcements its students see."""
	now = now_datetime()
	rows = frappe.get_list("Sunday School Announcement",
						   filters={"scope_name": ["in", [n for n in place.chain if n]], "docstatus": 1},
						   or_filters=[["publish_on", "is", "not set"], ["publish_on", "<=", now]],
						   fields=["name", "title", "body", "scope_type", "publish_on", "expires_on", "creation"],
						   order_by="creation desc", limit=20)
	rows.sort(key=lambda r: r.publish_on or r.creation, reverse=True)
	out = [r for r in rows if not r.expires_on or r.expires_on > now][:3]
	for r in out:
		r.body = frappe.utils.strip_html(r.body or "")[:160]
		r.on = str(r.publish_on or r.creation)
	return {"announcements": out}


def _competitions(place):
	"""The running and coming competitions its classes are in, each with its first three."""
	parents = set(frappe.get_all("Class Competition Class", {"parenttype": "Class Competition", "class": ["in", place.classes or [""]]},
								 pluck="parent", ignore_permissions=True))
	names = frappe.get_list("Class Competition", {"name": ["in", list(parents) or [""]], "status": ["!=", "Completed"]},
							pluck="name", order_by="end_date asc", limit=3)
	out = []
	for n in names:
		c = frappe.get_doc("Class Competition", n)
		standing = c.get_standings()
		mine = set(place.classes) if standing["kind"] == "Class" else set(frappe.get_all(
			"Servant Assignment", {"class": ["in", place.classes or [""]], "is_active": 1}, pluck="servant", ignore_permissions=True))
		out.append({"name": c.name, "title": c.title, "status": c.status, "end_date": str(c.end_date or ""), "kind": standing["kind"],
					"rows": [{**r, "mine": r["name"] in mine} for r in standing["rows"][:3]], "of": len(standing["rows"])})
	return {"competitions": out}


def _lesson_rota(place):
	"""The class's next lesson leaders, as its Lesson leaders table shows them."""
	from coptic_sunday_school.follow_up.doctype.lesson_leader_rotation.lesson_leader_rotation import get_lesson_leaders

	if place.level != "Class":
		return {"turns": []}
	turns = sorted(((str(d), s["servant"], s["full_name"]) for s in get_lesson_leaders(place.name)["servants"] for d in s["dates"]))
	return {"turns": [{"date": d, "servant": sv, "full_name": n} for d, sv, n in turns[:4]]}


def _no_phone(place):
	"""The students with no phone number at all (theirs or a parent's)."""
	fields = [f for f, _n, _l in PHONES] + [n for _f, n, _l in PHONES if n]
	titles, everyone = _titles("Sunday School Class", "class_name", place.classes), _students_of(place, fields)
	out = [{"student": s.name, "full_name": s.full_name, "image": s.student_image, "class": k, "class_title": titles.get(k)}
		   for s, k in everyone if not _phones(s)]
	return {"students": sorted(out, key=lambda s: s["full_name"] or ""), "of": len(everyone)}


def _absent(place, meetings):
	"""The students who missed each of their class's last `meetings` meetings (1 to 8): to reach them. A class with
	fewer meetings than that has none."""
	n = min(max(cint(meetings), 1), 8)
	fields = [f for f, _n, _l in PHONES] + [who for _f, who, _l in PHONES if who]
	titles, out, last = _titles("Sunday School Class", "class_name", place.classes), [], None
	for k in place.classes:
		held = _meetings(k, limit=n, meeting_date=["<=", today()])
		if len(held) < n:
			continue
		last = max(last or held[0].meeting_date, held[0].meeting_date)
		marks = {}
		for r in attendance_rows([m.name for m in held]):
			marks.setdefault(r.student, []).append(r.status)
		for s in _students(k, fields):
			got = marks.get(s.name, [])
			if len(got) == n and not any(m in ATTENDED for m in got):
				out.append({"student": s.name, "full_name": s.full_name, "image": s.student_image, "phones": _phones(s), "class": k,
							"class_title": titles.get(k), "excused": sum(m == "Excused" for m in got)})
	return {"meetings": n, "last": str(last or ""), "students": sorted(out, key=lambda s: s["full_name"] or "")}


def _birthdays(place, span):
	"""The birthdays of the coming days (from today: "next14") or of the past ones (before today: "prev7"), up to a month;
	the nearest first."""
	ahead, days = not span.startswith("prev"), min(max(cint(span[4:]), 1), 31)
	start, out = getdate(today()), []
	fields = ["date_of_birth"] + [f for f, _n, _l in PHONES] + [who for _f, who, _l in PHONES if who]
	titles = _titles("Sunday School Class", "class_name", place.classes)
	for s, k in _students_of(place, fields):
		if not s.date_of_birth:
			continue
		dob = getdate(s.date_of_birth)
		for year in (start.year - 1, start.year, start.year + 1):
			try:
				when = dob.replace(year=year)
			except ValueError:  # 29 February
				when = date(year, 3, 1)
			gap = (when - start).days
			if (0 <= gap <= days) if ahead else (-days <= gap < 0):
				out.append({"student": s.name, "full_name": s.full_name, "image": s.student_image, "date": str(when), "age": year - dob.year,
							"in_days": gap, "phones": _phones(s), "class": k, "class_title": titles.get(k)})
				break
	return {"birthdays": sorted(out, key=lambda b: abs(b["in_days"]))}


def _student(place, student):
	"""One student's widget: the photo, the class, the points there, the last meetings and the numbers to reach them.
	None when the student is no longer in the place's classes."""
	fields = [f for f, _n, _l in PHONES] + [n for _f, n, _l in PHONES if n]
	found = next(((s, k) for s, k in _students_of(place, fields) if s.name == student), None)
	if not found:
		return None
	s, k = found
	meetings = frappe.get_all("Sunday School Meeting", {"class": k, "status": "Submitted"}, ["name", "meeting_date"],
							  order_by="meeting_date desc", limit=RECENT, ignore_permissions=True)
	status = {r.parent: r.status for r in attendance_rows([m.name for m in meetings]) if r.student == student}
	points = sum(r.points or 0 for r in frappe.get_all("Points Transaction", {"class": k, "student": student}, ["points"], ignore_permissions=True))
	return {"student": s.name, "full_name": s.full_name, "image": s.student_image, "phones": _phones(s), "class": k,
			"class_title": _titles("Sunday School Class", "class_name", [k]).get(k), "points": int(points),
			"recent": [{"date": str(m.meeting_date), "status": status.get(m.name)} for m in reversed(meetings)]}


def _my_followup(place):
	"""The user's own follow-up since each class's last meeting (asked for on 2026-11-16): how many students he followed up
	himself, and, of the students given to him, how many are done (and who is left)."""
	me = servant_of()
	if not me or not place.classes:
		return {"servant": None}
	now, did, since = now_datetime(), set(), None
	for k in place.classes:
		period = period_start(now, k)
		since = min(since or period, period)
		did.update((k, s) for s in frappe.get_all("Follow-up Review", {"class": k, "servant": me, "period_start": period},
												  pluck="student", ignore_permissions=True))
	given = _my_followups(place)
	return {"servant": me, "did": len(did), "since": str(since or ""), "given_done": given["done"], "given_total": given["total"],
			"left": given["students"]}


def _not_followed(place):
	"""The students no one has followed up since their class's last meeting: to reach them, with who has each."""
	now, out = now_datetime(), []
	fields = [f for f, _n, _l in PHONES] + [n for _f, n, _l in PHONES if n]
	titles = _titles("Sunday School Class", "class_name", place.classes)
	for k in place.classes:
		done = set(frappe.get_all("Follow-up Review", {"class": k, "period_start": period_start(now, k)}, pluck="student",
								  ignore_permissions=True))
		owner = dict(frappe.get_all("Follow-up Assignment", {"class": k, "is_active": 1}, ["student", "servant"], as_list=True,
									ignore_permissions=True))
		names = _titles("Sunday School Servant", "display_name", owner.values())
		for s in _students(k, fields):
			if s.name not in done:
				out.append({"student": s.name, "full_name": s.full_name, "image": s.student_image, "phones": _phones(s), "class": k,
							"class_title": titles.get(k), "servant_name": names.get(owner.get(s.name))})
	return {"students": sorted(out, key=lambda s: s["full_name"] or ""), "of": len(_students_of(place))}


def _new_students(place, days=30):
	"""The students who joined its classes in the last 30 days, the newest first."""
	since = add_days(today(), -days)
	rows = frappe.get_all("Student Enrollment", {"class": ["in", place.classes or [""]], "status": "Active", "start_date": [">=", since]},
						  ["student", "class", "start_date"], order_by="start_date desc", ignore_permissions=True)
	students = {s.name: s for s in frappe.get_all("Sunday School Student", {"name": ["in", [r.student for r in rows] or [""]]},
												  ["name", "full_name", "student_image"], ignore_permissions=True)}
	titles = _titles("Sunday School Class", "class_name", place.classes)
	return {"students": [{"student": r.student, "full_name": students[r.student].full_name, "image": students[r.student].student_image,
						  "date": str(r.start_date), "class": r["class"], "class_title": titles.get(r["class"])}
						 for r in rows if r.student in students]}


def _next_lesson(place):
	"""The class's next lesson (today's or the coming one): its title, date and verse."""
	if place.level != "Class":
		return {"lesson": None}
	r = frappe.get_all("Class Lesson", {"class": place.name, "lesson_date": [">=", today()], "is_cancelled": 0},
					   ["name", "lesson", "lesson_date"], order_by="lesson_date asc", limit=1, ignore_permissions=True)
	if not r:
		return {"lesson": None}
	lesson = frappe.db.get_value("Lesson", r[0].lesson, ["title", "citation", "photo"], as_dict=True) or {}
	return {"lesson": {"date": str(r[0].lesson_date), "title": lesson.get("title"), "citation": lesson.get("citation"),
					   "photo": lesson.get("photo")}}


CHOOSING = {"absent": _absent, "birthdays": _birthdays, "top_students": _top_students, "student": _student}
WIDGETS = {"my_followups": _my_followups, "top_students": _top_students, "month": _month, "announcements": _announcements,
		   "competitions": _competitions, "lesson_rota": _lesson_rota, "no_phone": _no_phone,
		   "my_followup": _my_followup, "not_followed": _not_followed, "new_students": _new_students, "next_lesson": _next_lesson}
