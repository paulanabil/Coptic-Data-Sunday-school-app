"""The student's own page on the web (www/student, asked for on 2026-11-03): a student's login is a Website User with
no desk, so after signing in he lands here. Like My class: one class at a time (his first, or the one chosen from the
header when he is in several), with a tab each for his details, his points there, his attendance there and the
class's servants. Everything is read for the signed-in student only."""

import frappe
from babel.dates import format_date
from frappe import _
from frappe.utils import add_days, formatdate, getdate, now_datetime, today

from coptic_sunday_school import badges, gifts
from coptic_sunday_school.hub import _titles
from coptic_sunday_school.ledger import class_balances
from coptic_sunday_school.permissions import may_manage_student, student_of
from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import current_places
from coptic_sunday_school.utils import meeting_activity

STUDENT = "Sunday School Student"
ATTENDED = ("Present", "Late")
# what he sees of himself: the profile's own fields, not the servants' (Confession father and Notes are permlevel 1)
DETAILS = ("full_name", "gender", "date_of_birth", "student_image", "grade", "mobile", "email", "address", "area", "city",
		   "school_or_college", "hobbies", "church_membership_id", "father_name", "father_mobile", "mother_name",
		   "mother_mobile", "parent_name", "parent_mobile")
CLASS_ROLES = ("Class Servant", "Class Supervisor")
# what he may change himself; a servant of his class (or an administrator) approves it first (2026-11-03)
EDITABLE = ("mobile", "email", "address", "area", "city", "school_or_college", "hobbies", "father_name", "father_mobile",
			"mother_name", "mother_mobile", "parent_name", "parent_mobile")
CHANGE = "Student Profile Change"


def page_data(user=None, klass=None):
	"""Everything the page shows for `klass` (one of his classes; his first when not given), or None when the user
	isn't a student."""
	student = student_of(user)
	if not student:
		return None
	s = frappe.db.get_value(STUDENT, student, ["name", *DETAILS], as_dict=True)
	s.birthday = formatdate(s.date_of_birth) if s.date_of_birth else ""
	classes = _classes(student)
	current = next((c for c in classes if c.name == klass), classes[0] if classes else None)
	points, attendance = _points(student, current), _attendance(student, current)
	pending = pending_change(student)
	asked = {c["field"]: c["new"] for c in (pending or {}).get("changes", [])}  # the form shows what he asked for
	return {
		"student": s,
		"classes": classes,
		"current": current,
		"report": _report(student, current, points, attendance),
		"points": points,
		"attendance": attendance,
		"servants": _servants(current),
		"gifts": gifts.for_student(student, current.name if current else None),
		"badges": badges.for_student(student, current.name if current else None),
		"editable": [{"field": f, "label": _(frappe.get_meta(STUDENT).get_label(f)), "value": asked.get(f, s.get(f) or "")}
					 for f in EDITABLE],
		"pending": pending,
	}


def _report(student, c, points, attendance):
	"""The Report tab: his place in the class by points, his last meeting and the next one."""
	if not c:
		return {}
	from coptic_sunday_school.class_report import _next_meeting

	classmates = frappe.get_all("Student Enrollment", {"class": c.name, "status": "Active"}, pluck="student", ignore_permissions=True)
	totals = dict(frappe.db.sql("""select student, sum(points) from `tabPoints Transaction`
		where `class` = %s and student in %s group by student""", (c.name, tuple(classmates) or ("",))))
	mine = totals.get(student) or 0
	nm = _next_meeting(c.name)
	return {
		"rank": 1 + sum(1 for k in set(classmates) if (totals.get(k) or 0) > mine), "of": len(set(classmates)),
		"last": attendance["meetings"][0] if attendance["meetings"] else None,
		"next": nm and frappe.utils.format_datetime(nm["start"], "EEEE d MMM, h:mm a"),
		"recent": points["entries"][:5],
	}


def pending_change(student):
	"""His change waiting for approval: each field with what it is now and what he asked for."""
	name = frappe.db.get_value(CHANGE, {"student": student, "status": "Pending"}, "name")
	if not name:
		return None
	r = frappe.get_doc(CHANGE, name)
	doc = frappe.db.get_value(STUDENT, student, list(EDITABLE), as_dict=True)
	meta = frappe.get_meta(STUDENT)
	return {"name": r.name, "on": formatdate(r.creation), "changes": [
		{"field": k, "label": _(meta.get_label(k)), "old": doc.get(k) or "", "new": v}
		for k, v in (frappe.parse_json(r.changes) or {}).items() if k in EDITABLE]}


@frappe.whitelist(methods=["POST"])
def request_change(values):
	"""The student asks to change his details: what differs from his profile now waits for approval (one request at a
	time; asking again replaces the one waiting)."""
	student = student_of()
	if not student:
		frappe.throw(_("Only a student can ask to change his details here."), frappe.PermissionError)
	doc = frappe.db.get_value(STUDENT, student, list(EDITABLE), as_dict=True)
	values = frappe.parse_json(values) or {}
	changes = {k: str(v or "").strip() for k, v in values.items()
			   if k in EDITABLE and str(v or "").strip() != str(doc.get(k) or "").strip()}
	if not changes:
		frappe.throw(_("Nothing changed."))
	name = frappe.db.get_value(CHANGE, {"student": student, "status": "Pending"}, "name")
	r = frappe.get_doc(CHANGE, name) if name else frappe.new_doc(CHANGE)
	r.update({"student": student, "status": "Pending", "changes": frappe.as_json(changes)})
	r.flags.ignore_permissions = True
	r.save()
	return pending_change(student)


# ---- the servants' side: My class → Report lists the changes waiting in the class ----

def _may_review(student_doc):
	return student_doc.user != frappe.session.user and may_manage_student(student_doc)


@frappe.whitelist()
def get_profile_changes(klass):
	"""The class's students' changes waiting for the user's approval."""
	from coptic_sunday_school.hub import _class, _students

	_class(klass)
	students = {s.name: s for s in _students(klass)}
	out = []
	for r in frappe.get_all(CHANGE, {"student": ["in", list(students) or [""]], "status": "Pending"}, ["name", "student", "creation"],
							order_by="creation asc", ignore_permissions=True):
		if _may_review(frappe.get_doc(STUDENT, r.student)):
			s = students[r.student]
			out.append({"name": r.name, "student": r.student, "full_name": s.full_name, "image": s.student_image,
						"on": str(r.creation), "changes": pending_change(r.student)["changes"]})
	return out


@frappe.whitelist(methods=["POST"])
def review_profile_change(name, approve, note=None):
	"""Approve (his profile takes the changes) or reject a student's change."""
	r = frappe.get_doc(CHANGE, name)
	if r.status != "Pending":
		frappe.throw(_("This change was already reviewed."))
	doc = frappe.get_doc(STUDENT, r.student)
	if not _may_review(doc):
		frappe.throw(_("Only a servant of his class can review his changes."), frappe.PermissionError)
	if frappe.utils.cint(approve):
		doc.update({k: v for k, v in (frappe.parse_json(r.changes) or {}).items() if k in EDITABLE})
		doc.save()
	r.update({"status": "Approved" if frappe.utils.cint(approve) else "Rejected", "reviewed_by": frappe.session.user,
			  "reviewed_on": now_datetime(), "review_note": note})
	r.flags.ignore_permissions = True
	r.save()
	return r.status


def _classes(student):
	"""The classes he can choose: his current ones, then any he has left but has points in."""
	now = current_places(student)["classes"]
	names = list(dict.fromkeys(now + list(class_balances(student))))
	rows = {c.name: c for c in frappe.get_all("Sunday School Class", {"name": ["in", names or [""]]},
											  ["name", "class_name", "service", "church"], ignore_permissions=True)}
	services = _titles("Sunday School Service", "service_name", [c.service for c in rows.values()])
	churches = _titles("Church", "church_name", [c.church for c in rows.values()])
	out = []
	for n in names:
		if n in rows:
			c = rows[n]
			out.append(frappe._dict(name=c.name, title=c.class_name, service=c.service, service_title=services.get(c.service),
									church_title=churches.get(c.church), current=n in now))
	return out


def _points(student, c):
	"""His points in the class and his latest entries there."""
	if not c:
		return {"total": 0, "entries": []}
	rows = frappe.get_all("Points Transaction", {"student": student, "class": c.name},
						  ["transaction_date", "points", "reason", "reverses", "reversed_by"],
						  order_by="transaction_date desc, creation desc", limit=50, ignore_permissions=True)
	for r in rows:
		r.day = formatdate(r.transaction_date)
	return {"total": class_balances(student).get(c.name, 0), "entries": rows}


def _attendance(student, c):
	"""In the class: the last 12 weeks' rate, the year's meeting days by month (as on his profile's Activity) and
	his meetings."""
	if not c:
		return {"rate": None, "attended": 0, "recorded": 0, "months": [], "meetings": []}
	meetings = frappe.db.sql("""select m.meeting_date, a.status
		from `tabMeeting Student Attendance` a join `tabSunday School Meeting` m on m.name = a.parent
		where a.parenttype = 'Sunday School Meeting' and a.student = %s and m.class = %s and m.status = 'Submitted'
			and m.meeting_date > %s
		order by m.meeting_date desc""", (student, c.name, add_days(today(), -366)), as_dict=True)
	for m in meetings:
		m.came = m.status in ATTENDED
		m.day = formatdate(m.meeting_date)
	recent = [m for m in meetings if getdate(m.meeting_date) > getdate(add_days(today(), -84))]
	attended = sum(m.came for m in recent)
	came = {getdate(m.meeting_date): m.came for m in meetings}
	months = []
	for day, _state in meeting_activity("Meeting Student Attendance", "student", student, [c.service]):
		d = getdate(day)
		if not months or months[-1]["key"] != (d.year, d.month):
			months.append({"key": (d.year, d.month), "label": format_date(d, "MMM", locale=frappe.local.lang or "en"), "days": []})
		state = came.get(d)  # this class's meetings only
		months[-1]["days"].append({"day": formatdate(d), "state": "" if state is None else "yes" if state else "no"})
	return {"attended": attended, "recorded": len(recent), "rate": round(100 * attended / len(recent)) if recent else None,
			"months": months, "meetings": meetings[:60]}


def _servants(c):
	"""Who serves in the class now, each once with his roles there."""
	if not c:
		return []
	rows = frappe.get_all("Servant Assignment", {"class": c.name, "is_active": 1, "assignment_role": ["in", CLASS_ROLES]},
						  ["servant", "assignment_role"], order_by="creation asc", ignore_permissions=True)
	names = _titles("Sunday School Servant", "display_name", [r.servant for r in rows])
	out = {}
	for r in rows:
		s = out.setdefault(r.servant, {"full_name": names.get(r.servant, r.servant), "roles": []})
		if frappe._(r.assignment_role) not in s["roles"]:
			s["roles"].append(frappe._(r.assignment_role))
	return sorted(out.values(), key=lambda s: s["full_name"] or "")
