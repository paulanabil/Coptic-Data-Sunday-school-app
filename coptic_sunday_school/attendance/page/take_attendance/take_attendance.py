"""Take Attendance page: church → service → class → this week's meeting, then a tick per student (or servant).

The page keeps no data of its own: Save writes the class's Sunday School Meeting for that date and time
(creating it the first time), so the meeting's own rules still apply: who may record, the end of the meeting,
attendance points on submit. Coming back to the same class and date shows what was saved.

Attendance is taken only while the meeting is on: from its start to its end time on that day, as the service's
Meeting Days say (no end time: until the end of the day). Before or after that the page only shows it, except that a
service admin (a Service Supervisor or above over the class) can still change a meeting that is over, with a warning
(asked for on 2026-12-05); the meeting itself has let him do that since 2026-11-04."""

from datetime import datetime, time, timedelta

import frappe
from frappe import _
from frappe.utils import format_datetime, getdate, now_datetime

from coptic_sunday_school import face_attendance
from coptic_sunday_school.ledger import ATTENDED
from coptic_sunday_school.permissions import ROLE_RANK, best_rank, check_capability, has_capability, is_admin

MARKS = ("Present", "Late", "Absent", "Excused")
WEEKDAY_INDEX = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3, "Friday": 4, "Saturday": 5, "Sunday": 6}
WEEKS_BACK = 8
WEEKS_AHEAD = 2  # upcoming meetings shown after the current one (2026-11-01)
KINDS = {  # the meeting's table for each, and where the person's name and photo are
	"Students": ("students", "student", "Sunday School Student", "student_image"),
	"Servants": ("servants", "servant", "Sunday School Servant", "servant_image"),
}


def check_kind(kind, klass):
	"""Recording attendance, and for the servants' own attendance (2026-10-27) the higher capability as well."""
	check_capability("record_attendance", class_name=klass)
	if kind == "Servants":
		check_capability("record_servant_attendance", class_name=klass)


@frappe.whitelist()
def get_places():
	"""Churches, services and classes where the user may record attendance (titles, not codes)."""
	classes = [c for c in frappe.get_list("Sunday School Class", {"is_active": 1}, ["name", "class_name", "service", "church"],
										   order_by="class_name asc", limit=0)
			   if has_capability("record_attendance", class_name=c.name)]
	services = frappe.get_all("Sunday School Service", {"name": ["in", list({c.service for c in classes}) or [""]]},
							  ["name", "service_name", "church"], order_by="sequence asc, service_name asc")
	churches = frappe.get_all("Church", {"name": ["in", list({c.church for c in classes}) or [""]]},
							  ["name", "church_name"], order_by="church_name asc")
	return {
		"churches": [{"value": c.name, "label": c.church_name} for c in churches],
		"services": [{"value": s.name, "label": s.service_name, "church": s.church} for s in services],
		"classes": [{"value": c.name, "label": c.class_name, "service": c.service} for c in classes],
	}


@frappe.whitelist()
def get_meeting_dates(klass):
	"""The class's meetings from its service's weekly Meeting Days in date order: the last few weeks, today's
	(even before it starts), then the next few upcoming ones; each with whether attendance can be taken now."""
	check_capability("record_attendance", class_name=klass)
	can_servants = has_capability("record_servant_attendance", class_name=klass)
	days = _meeting_days(klass)
	now = _now()
	out = []
	for d in days:
		last = now.date() - timedelta(days=(now.weekday() - WEEKDAY_INDEX[d.weekday]) % 7)
		for week in range(-WEEKS_AHEAD, WEEKS_BACK):
			out.append(_meeting(klass, last - timedelta(weeks=week), d, now))
	out.sort(key=lambda r: (r["date"], r["start_time"] or ""))
	return {"dates": out, "has_schedule": bool(days), "can_servants": can_servants}


def today_meetings(klass):
	"""Today's meetings of a class (same rows as get_meeting_dates; caller has already checked access)."""
	now = _now()
	return [_meeting(klass, now.date(), d, now) for d in _meeting_days(klass)
			if WEEKDAY_INDEX[d.weekday] == now.weekday()]


@frappe.whitelist()
def load(klass, date, start_time=None, kind="Students"):
	"""Who is in the class, each with a photo and whether they attended this meeting (if it was taken)."""
	check_kind(kind, klass)
	table, key, doctype, image = KINDS[kind]
	meeting = _find_meeting(klass, date, start_time)
	doc = frappe.get_doc("Sunday School Meeting", meeting) if meeting else None
	rows = {r.get(key): r for r in doc.get(table)} if doc else {}
	people = []
	for p in frappe.get_all(doctype, {"name": ["in", list(_roster(kind, klass)) or [""]]},  # who is in the class now
							["name", "full_name", image], order_by="full_name asc", ignore_permissions=True):
		row = rows.get(p.name)
		people.append({"name": p.name, "full_name": p.full_name, "image": p.get(image),
					   "status": row and row.status, "reason": row and row.reason,
					   "arrival_time": kind == "Students" and row and row.get("arrival_time") and _time(row.arrival_time) or None,
					   "attended": bool(row and row.status in ATTENDED)})
	when = _window(klass, date, start_time)
	return {"meeting": meeting, "status": doc and doc.status, "taken": bool(rows), "people": people,
			"face_attendance": kind == "Students" and face_attendance.enabled(klass),  # attendance from a photo
			"submitted_on": doc and doc.submitted_on,
			# the lesson, shown under the board and edited in a sheet (hub.save_meeting)
			"lesson_topic": doc and doc.lesson_topic, "lesson_leader": doc and doc.lesson_leader,
			"lesson_leader_name": doc and doc.lesson_leader_name, "remarks": doc and doc.remarks,
			"can_assign_leader": has_capability("assign_lesson_leader", class_name=klass),
			"open": bool(when and when[0] <= _now() <= when[1]), "before": bool(when and _now() < when[0]),
			"past_edit": bool(when and _now() > when[1] and may_edit_past(klass)),  # over, but a service admin may still change it
			"starts": when and str(when[0]), "ends": when and str(when[1])}


@frappe.whitelist()
def save(klass, date, start_time=None, kind="Students", attended=None, marks=None, faces=None):
	"""Write the ticks into the class's meeting for that date: ticked → Present, not ticked → Absent. A Late or
	Excused mark is kept while the tick still agrees with it; `marks` ({person: {status, reason}}) sets one.
	The meeting is submitted once it has students. `faces` ([{token, assign}] from a photo review) teaches the faces."""
	check_kind(kind, klass)
	check_meeting_time(klass, date, start_time)
	table, key, _doctype, _image = KINDS[kind]
	attended = set(frappe.parse_json(attended) or [])
	marks = {k: v for k, v in (frappe.parse_json(marks) or {}).items() if (v or {}).get("status") in MARKS}
	meeting = _find_meeting(klass, date, start_time)
	doc = frappe.get_doc("Sunday School Meeting", meeting) if meeting else frappe.get_doc({
		"doctype": "Sunday School Meeting", "class": klass, "meeting_date": date, "start_time": start_time or None})
	old = {r.get(key): r for r in doc.get(table)}
	when = _window(klass, date, start_time)
	past = bool(when and _now() > when[1])  # a service admin's change to a meeting that is over
	rows = []
	for p in load(klass, date, start_time, kind)["people"]:
		ticked = p["name"] in attended
		mark = marks.get(p["name"])
		if mark:
			rows.append({key: p["name"], "status": mark["status"], "reason": mark.get("reason") or None,
						 **_arrival(kind, mark["status"], old.get(p["name"]), past)})
			continue
		was = old.get(p["name"])
		keep = was and (was.status in ATTENDED) == ticked
		status = was.status if keep else ("Present" if ticked else "Absent")
		rows.append({key: p["name"], "status": status, "reason": was.reason if keep else None,
					 **_arrival(kind, status, was, past)})
	# someone taken at this meeting who has since left the class isn't on the board, but his record stays
	here = {r[key] for r in rows}
	rows += [{key: n, "status": was.status, "reason": was.reason, **_arrival(kind, was.status, was, past)}
			 for n, was in old.items() if n not in here]
	doc.set(table, rows)
	if doc.students and doc.status != "Submitted":
		doc.status = "Submitted"  # points are given; it can change until the meeting ends
	doc.save()
	if kind == "Students" and faces:
		face_attendance.commit(klass, frappe.parse_json(faces))
	return load(klass, date, start_time, kind)


def _arrival(kind, status, was, past=False):
	"""A student who attended has the time he was marked (kept when he was already marked as attended, as in an
	imported past meeting); one who didn't has none. Servants have no arrival time. Marked after the meeting is over,
	the real time of arrival is unknown, so a student newly marked present gets none."""
	if kind != "Students":
		return {}
	if status not in ATTENDED:
		return {"arrival_time": None}
	kept = was and was.status in ATTENDED and was.get("arrival_time")
	return {"arrival_time": kept or (None if past else _now().strftime("%H:%M:%S"))}


def may_edit_past(klass):
	"""A service admin: a Service Supervisor or above over the class (or the system's administrator)."""
	return frappe.session.user == "Administrator" or is_admin() or best_rank(class_name=klass) >= ROLE_RANK["Service Supervisor"]


def check_meeting_time(klass, date, start_time):
	when = _window(klass, date, start_time)
	if not when:
		frappe.throw(_("This isn't one of the service's meeting days. Add its Meeting Days to take attendance here."))
	if _now() > when[1] and may_edit_past(klass):
		return  # a service admin changes a meeting that is over; the board warns him
	if not when[0] <= _now() <= when[1]:
		frappe.throw(_("Attendance for this meeting can only be taken during it: {0} to {1}.").format(
			format_datetime(when[0], "EEEE d MMM, h:mm a"), format_datetime(when[1], "h:mm a")))


def _meeting_days(klass):
	service = frappe.db.get_value("Sunday School Class", klass, "service")
	return frappe.get_all("Service Meeting Day", {"parent": service, "parenttype": "Sunday School Service"},
						  ["weekday", "start_time", "end_time"], order_by="idx asc")


def _span(day, d):
	"""(start, end) datetimes of meeting-day row `d` on `day`; an end before the start runs past midnight."""
	start = datetime.combine(day, _clock(d.start_time) or time(0))
	end = datetime.combine(day, _clock(d.end_time)) if d.end_time else datetime.combine(day, time(23, 59, 59))
	return start, end if end >= start else end + timedelta(days=1)


def _window(klass, date, start_time):
	"""When attendance can be taken for that meeting, or None if it isn't on the schedule."""
	day = getdate(date)
	for d in _meeting_days(klass):
		if WEEKDAY_INDEX[d.weekday] == day.weekday() and _time(d.start_time) == (_time(start_time) if start_time else None):
			return _span(day, d)
	return None


def _meeting(klass, day, d, now):
	start, end = _span(day, d)
	m = frappe.db.get_value("Sunday School Meeting", {"class": klass, "meeting_date": day,
													  "start_time": _time(d.start_time) or ["is", "not set"]},
							["name", "status"], as_dict=True)
	return {"date": str(day), "start_time": _time(d.start_time), "end_time": _time(d.end_time),
			"weekday": day.strftime("%A"), "meeting": m and m.name, "status": m and m.status,
			"state": "open" if start <= now <= end else "later" if now < start else "closed"}


def _now():
	return now_datetime()


def _clock(t):
	"""A meeting-day time (timedelta or text) as a time of day."""
	if t is None:
		return None
	h, m, sec = (int(float(x)) for x in (_time(t).split(":") + ["0", "0"])[:3])
	return time(h, m, sec)


def _roster(kind, klass):
	"""The class's active students (enrolled now) or servants (serving in it now)."""
	if kind == "Students":
		names = frappe.get_all("Student Enrollment", {"class": klass, "status": "Active"}, pluck="student", ignore_permissions=True)
	else:
		names = frappe.get_all("Servant Assignment", {"class": klass, "is_active": 1}, pluck="servant", ignore_permissions=True)
	return set(frappe.get_all(KINDS[kind][2], {"name": ["in", names or [""]], "status": "Active"}, pluck="name",
							  ignore_permissions=True))


def _find_meeting(klass, date, start_time):
	return frappe.db.get_value("Sunday School Meeting", {"class": klass, "meeting_date": date,
														 "start_time": start_time or ["is", "not set"]})


def _time(t):
	"""Time as HH:MM:SS (the database gives a timedelta)."""
	if t is None:
		return None
	if isinstance(t, timedelta):
		s = int(t.total_seconds())
		return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"
	return str(t)
