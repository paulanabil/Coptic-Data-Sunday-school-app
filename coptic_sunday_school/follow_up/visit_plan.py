"""Arrange a visit (asked for on 2026-12-05): a servant picks a student of his class and the day and time he will visit,
and the class's servants are told; any of them may join, and each is told when one does. The planner changes or cancels
his visit and a joiner may withdraw; those changes tell the others on that visit, and only when someone besides the
planner is on it. One plan at a time per student. A servant who wants it is reminded an hour before. When the visit is
done, the servant who writes what happened saves it as a follow-up (a Follow-up Review, In Person) and the plan closes.
The tab is the third chip of the Follow-up tab (my_class.js), for servants only."""

import frappe
from frappe import _
from frappe.utils import add_to_date, get_datetime, now_datetime

from coptic_sunday_school import hub
from coptic_sunday_school.follow_up.doctype.lesson_leader_excuse import lesson_leader_excuse as ex

DOCTYPE = "Visit Plan"
REMIND_BEFORE_HOURS = 1


# ---- who ----

def _me():
	me = ex._servant_of(frappe.session.user)
	if not me:
		frappe.throw(_("Only servants arrange visits."), frappe.PermissionError)
	return me


def class_servants(klass):
	"""The servants of this class now (the same ones as the Servants tab)."""
	return sorted(set(frappe.get_all("Servant Assignment", {"class": klass, "scope_type": "Class", "status": ["in", ("Active", "Scheduled")]},
									 pluck="servant", ignore_permissions=True)))


def _users(servants, besides=()):
	users = {ex._user_of(s) for s in servants} - {ex._user_of(s) for s in besides}
	return sorted(u for u in users if u)


def _when(dt):
	dt = get_datetime(dt)
	return dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M")


def _tell(users, title, text, *args, plan):
	"""Each user is told in his own language: a notification in his bell and on his phones; tapping it opens the visit tab."""
	from coptic_sunday_school import push

	for u in users:
		t, body = ex._in(u, title), ex._in(u, text, *args)
		frappe.get_doc({"doctype": "SS Notification", "user": u, "title": t, "body": body, "ref_doctype": DOCTYPE,
						"ref_name": plan}).insert(ignore_permissions=True)
		ex._realtime(u, t, body, f"{DOCTYPE}|{plan}", "note")  # the phone's data: note:Visit Plan|<name> (the site opens it)


def _doc(name):
	doc = frappe.get_doc(DOCTYPE, name)
	frappe.get_doc("Sunday School Class", doc.get("class")).check_permission("read")
	return doc


def _student_name(student):
	return frappe.db.get_value("Sunday School Student", student, "full_name") or student


def _live(doc):
	if doc.status != "Planned":
		frappe.throw(_("This visit is already {0}.").format(_(doc.status).lower()))


# ---- reading ----

def _shape(doc, me):
	names = ex._name_of
	people = [{"servant": v.servant, "name": names(v.servant), "remind": v.remind} for v in doc.visitors]
	ids = [v.servant for v in doc.visitors]
	when = get_datetime(doc.visit_on)
	mine = next((v for v in doc.visitors if v.servant == me), None)
	return {"name": doc.name, "visit_on": str(when), "servant": doc.servant, "servant_name": names(doc.servant), "visitors": people,
			"joined": me in ids, "mine": me == doc.servant, "remind": bool(mine and mine.remind), "overdue": when < now_datetime()}


@frappe.whitelist()
def get_visits(klass):
	"""Every student of the class with his open plan, if any (planned: not done or cancelled yet)."""
	hub._class(klass)
	me = _me()
	students = hub._students(klass)
	plans = {}
	for name in frappe.get_all(DOCTYPE, {"class": klass, "status": "Planned"}, pluck="name", order_by="visit_on asc", ignore_permissions=True):
		d = frappe.get_doc(DOCTYPE, name)
		plans.setdefault(d.student, _shape(d, me))
	out = [{"student": s.name, "full_name": s.full_name, "image": s.student_image, "plan": plans.get(s.name)} for s in students]
	out.sort(key=lambda s: (s["plan"] is None, s["plan"] and s["plan"]["visit_on"] or "", s["full_name"] or ""))
	return {"students": out, "me": me}


# ---- writing ----

@frappe.whitelist(methods=["POST"])
def plan_visit(klass, student, visit_on, remind=0):
	"""Arrange a visit; the class's other servants are told. Only one plan at a time for a student."""
	hub._class(klass)
	me = _me()
	if student not in {s.name for s in hub._students(klass)}:
		frappe.throw(_("This student is not in the class."))
	when = get_datetime(visit_on)
	if when < now_datetime():
		frappe.throw(_("Choose a time that has not passed."))
	# one plan at a time: the check holds the student's open plans while this one is saved
	taken = frappe.db.sql("select name from `tabVisit Plan` where student = %s and status = 'Planned' for update", student)
	if taken:
		d = frappe.get_doc(DOCTYPE, taken[0][0])
		day, hour = _when(d.visit_on)
		frappe.throw(_("There is already a plan: {0} will visit {1} on {2} at {3}.").format(ex._name_of(d.servant), _student_name(student), day, hour))
	doc = frappe.get_doc({"doctype": DOCTYPE, "class": klass, "student": student, "servant": me, "visit_on": when, "status": "Planned",
						  "visitors": [{"servant": me, "remind": int(bool(int(remind or 0)))}]}).insert()
	day, hour = _when(when)
	_tell(_users(class_servants(klass), besides=[me]), "A visit was arranged", "{0} will visit {1} on {2} at {3}. You can join him.",
		  ex._name_of(me), _student_name(student), day, hour, plan=doc.name)
	return _shape(doc, me)


@frappe.whitelist(methods=["POST"])
def join(name, remind=0):
	"""Another servant joins; the class is told."""
	doc = _doc(name)
	me = _me()
	_live(doc)
	if me not in class_servants(doc.get("class")):
		frappe.throw(_("Only the servants of this class can join."), frappe.PermissionError)
	if any(v.servant == me for v in doc.visitors):
		frappe.throw(_("You are already on this visit."))
	doc.append("visitors", {"servant": me, "remind": int(bool(int(remind or 0)))})
	doc.save(ignore_permissions=True)
	day, hour = _when(doc.visit_on)
	_tell(_users(class_servants(doc.get("class")), besides=[me]), "A servant joined a visit",
		  "{0} will join {1} to visit {2} on {3} at {4}.", ex._name_of(me), ex._name_of(doc.servant), _student_name(doc.student), day, hour, plan=doc.name)
	return _shape(doc, me)


@frappe.whitelist(methods=["POST"])
def set_remind(name, remind):
	"""The reminder he asked for after creating or joining (or changed his mind)."""
	doc = _doc(name)
	me = _me()
	row = next((v for v in doc.visitors if v.servant == me), None)
	if not row:
		frappe.throw(_("You are not on this visit."))
	row.remind, row.reminded = int(bool(int(remind or 0))), 0
	doc.save(ignore_permissions=True)
	return _shape(doc, me)


@frappe.whitelist(methods=["POST"])
def withdraw(name):
	"""A joiner leaves the visit (the planner cancels instead); the others on it are told."""
	doc = _doc(name)
	me = _me()
	_live(doc)
	if me == doc.servant:
		frappe.throw(_("The one who arranged the visit cancels it instead."))
	if not any(v.servant == me for v in doc.visitors):
		frappe.throw(_("You are not on this visit."))
	doc.visitors = [v for v in doc.visitors if v.servant != me]
	doc.save(ignore_permissions=True)
	day, hour = _when(doc.visit_on)
	_tell(_users([v.servant for v in doc.visitors], besides=[me]), "A servant left a visit",
		  "{0} will not come to visit {1} on {2} at {3}.", ex._name_of(me), _student_name(doc.student), day, hour, plan=doc.name)
	return _shape(doc, me)


@frappe.whitelist(methods=["POST"])
def reschedule(name, visit_on):
	"""Only the one who arranged it; the others on the visit are told (nobody if he is alone)."""
	doc = _doc(name)
	me = _me()
	_live(doc)
	if me != doc.servant:
		frappe.throw(_("Only the one who arranged the visit can change it."), frappe.PermissionError)
	when = get_datetime(visit_on)
	if when < now_datetime():
		frappe.throw(_("Choose a time that has not passed."))
	doc.visit_on = when
	for v in doc.visitors:
		v.reminded = 0
	doc.save(ignore_permissions=True)
	day, hour = _when(when)
	_tell(_users([v.servant for v in doc.visitors], besides=[me]), "A visit was moved", "{0} moved the visit to {1} to {2} at {3}.",
		  ex._name_of(me), _student_name(doc.student), day, hour, plan=doc.name)
	return _shape(doc, me)


@frappe.whitelist(methods=["POST"])
def cancel(name):
	"""Only the one who arranged it; the others on the visit are told (nobody if he is alone)."""
	doc = _doc(name)
	me = _me()
	_live(doc)
	if me != doc.servant:
		frappe.throw(_("Only the one who arranged the visit can cancel it."), frappe.PermissionError)
	doc.status = "Cancelled"
	doc.save(ignore_permissions=True)
	day, hour = _when(doc.visit_on)
	_tell(_users([v.servant for v in doc.visitors], besides=[me]), "A visit was cancelled", "{0} cancelled the visit to {1} on {2} at {3}.",
		  ex._name_of(me), _student_name(doc.student), day, hour, plan=doc.name)
	return True


@frappe.whitelist(methods=["POST"])
def complete(name, review_notes, contact_method="In Person"):
	"""The visit was made: what happened is saved as a follow-up of the servant who writes it, and the plan is done."""
	doc = _doc(name)
	me = _me()
	_live(doc)
	if not any(v.servant == me for v in doc.visitors):
		frappe.throw(_("Only the servants on this visit can mark it done."), frappe.PermissionError)
	notes = (review_notes or "").strip()
	if not notes:
		frappe.throw(_("Write what happened."))
	others = [ex._name_of(v.servant) for v in doc.visitors if v.servant != me]
	if others:
		notes += "\n" + _("Visited with: {0}").format("، ".join(others))
	review = frappe.get_doc({"doctype": "Follow-up Review", "class": doc.get("class"), "student": doc.student, "servant": me,
							 "review_date": now_datetime(), "contact_method": contact_method or "In Person", "review_notes": notes}).insert()
	doc.status, doc.review = "Done", review.name
	doc.save(ignore_permissions=True)
	return review.name


# ---- reminders ----

def remind():
	"""Scheduler, every five minutes: whoever asked is told once, an hour before."""
	now = now_datetime()
	for name in frappe.get_all(DOCTYPE, {"status": "Planned", "visit_on": ["between", [now, add_to_date(now, hours=REMIND_BEFORE_HOURS)]]},
							   pluck="name", ignore_permissions=True):
		try:
			doc = frappe.get_doc(DOCTYPE, name)
			day, hour = _when(doc.visit_on)
			for v in doc.visitors:
				if v.remind and not v.reminded:
					v.reminded = 1
					_tell(_users([v.servant]), "Visit reminder", "Remember: you visit {0} in about an hour, at {1}.", _student_name(doc.student), hour, plan=doc.name)
			doc.save(ignore_permissions=True)
			if not frappe.flags.in_test:  # a commit would keep a test's fixtures
				frappe.db.commit()
		except Exception:
			if frappe.flags.in_test:
				raise
			frappe.db.rollback()
			frappe.log_error(title="Visit reminder")
