# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, getdate, today

from coptic_sunday_school.accounts import drop_login, ensure_login, sync_login
from coptic_sunday_school.person import check_person, check_sol_form, resolve_places, set_person_name
from coptic_sunday_school.permissions import check_capability, has_capability, is_admin
from coptic_sunday_school.utils import ensure_role, places_from, write_place_lists


class DuplicateStudentError(frappe.ValidationError):
	pass


# the profile's read-only lists, kept from his active enrollments
PLACES = (("churches", "Student Church", "church"), ("services", "Student Service", "service"),
		  ("classes", "Student Class", "class"))


class SundaySchoolStudent(Document):
	def _validate_links(self):
		resolve_places(self)  # a place written as a name (a church's sheet) → its list row, before the links are checked
		super()._validate_links()

	def before_insert(self):
		# keep the code printed on the church's existing cards; only new students get one generated
		self.qr_code = (self.qr_code or "").strip() or frappe.generate_hash(length=24)
		if frappe.flags.in_import and not self.get("classes") and self.grade:
			self.set_class_from_grade()

	def set_class_from_grade(self):
		"""A church sheet has no class column: use the one active class of the row's grade the importer can see.
		With none or several, the class stays empty and the row fails as missing it."""
		classes = frappe.get_list("Sunday School Class", {"grade": self.grade, "is_active": 1}, pluck="name", limit=2)
		if len(classes) == 1:
			self.set("classes", [{"class": classes[0]}])

	def validate(self):
		set_person_name(self)  # four names → the full name (or an import's full name → four)
		check_person(self)
		check_sol_form(self)  # all that Sons of Light's Add Student form asks for, when saved from a form
		if self.is_new() and not self.flags.confirmed_not_duplicate:
			matches = find_possible_duplicates(self.full_name, self.date_of_birth, self.mobile, self.church_membership_id)
			if matches:
				frappe.throw(
					_("Possible existing student(s): {0}. Link the existing profile, or confirm this is a new person.")
					.format(", ".join(f"{m.name} ({m.full_name})" for m in matches)),
					DuplicateStudentError,
				)
		if self.status == "Active":
			self.inactive_since = None
		elif not self.inactive_since:
			self.inactive_since = today()
		if self.is_new():
			# the classes chosen on a new profile (or by an import) become his first enrollments after insert
			self.flags.enroll_in = list(dict.fromkeys(r.get("class") for r in self.get("classes") or [] if r.get("class")))
			if not self.flags.enroll_in:
				frappe.throw(_("Choose the student's class."), frappe.MandatoryError)
			self.grade = self.grade or frappe.db.get_value("Sunday School Class", self.flags.enroll_in[0], "grade")
			if not self.flags.ignore_permissions:
				self.check_permission("create")  # again, now that the class is known: only into the user's own classes
			services = [r.get("service") for r in self.get("services") or []]
			churches = [r.get("church") for r in self.get("churches") or []]
			for klass in self.flags.enroll_in:  # an import's service / church columns must agree with its class
				c = frappe.db.get_value("Sunday School Class", klass, ["service", "church"], as_dict=True) or {}
				if services and c.get("service") not in services or churches and c.get("church") not in churches:
					frappe.throw(_("Class {0} is not in the service / church given for {1}.").format(klass, self.full_name))
		else:
			self.set_places()  # read-only: always what his enrollments say, whatever the form sent
		ensure_login(self)  # last: only a profile that passed every check gets its login

	def set_places(self):
		now = current_places(self.name)
		for fn, _dt, link in PLACES:
			self.set(fn, [{link: v} for v in now[fn]])

	def on_update(self):
		sync_login(self)
		if self.user:
			ensure_role(self.user, "SS Student")
		if self.flags.enroll_in:
			klasses, self.flags.enroll_in = self.flags.enroll_in, None
			for klass in klasses:  # church → service → class; who may put him there was checked in validate()
				join_class(self.name, klass, today())  # defaults are skipped during imports
		sync_places(self.name)

	def on_trash(self):
		from coptic_sunday_school import delete_account

		delete_account.check(self)  # who may delete his account
		from coptic_sunday_school.sol_sync import instead_of_delete

		instead_of_delete(self)  # a Deleted accounts class set: moved there instead (Sons of Light sync)
		delete_account.purge(self)  # and everything about him goes with it

	def after_delete(self):
		drop_login(self)


def current_places(student):
	"""{churches, services, classes} he is enrolled in now (active enrollments, oldest first)."""
	rows = frappe.get_all("Student Enrollment", {"student": student, "status": "Active"}, ["church", "service", "class"],
						  order_by="start_date asc, creation asc", ignore_permissions=True) if student else []
	return places_from(rows, PLACES)


def sync_places(student):
	"""Rewrite the profile's Church / Service / Class lists from his enrollments, without saving the profile."""
	if frappe.db.exists("Sunday School Student", student):
		write_place_lists("Sunday School Student", student, PLACES, current_places(student))


def find_possible_duplicates(full_name=None, date_of_birth=None, mobile=None, church_membership_id=None):
	"""Likely same person: same membership ID, or same mobile *and* name, or same name + birth date.
	A shared mobile alone is normal (brothers on a parent's phone), so it never matches by itself."""
	from coptic_sunday_school.arabic import normalize

	full_name = normalize((full_name or "").strip()) or None
	matches = []
	if church_membership_id:
		matches += frappe.get_all("Sunday School Student", filters={"church_membership_id": church_membership_id},
								  fields=["name", "full_name"], ignore_permissions=True, limit=5)
	if mobile and full_name:
		matches += frappe.get_all("Sunday School Student", filters={"mobile": normalize(mobile), "full_name": full_name},
								  fields=["name", "full_name"], ignore_permissions=True, limit=5)
	if full_name and date_of_birth:
		matches += frappe.get_all("Sunday School Student", filters={"full_name": full_name, "date_of_birth": date_of_birth},
								  fields=["name", "full_name"], ignore_permissions=True, limit=5)
	seen, unique = set(), []
	for m in matches:
		if m.name not in seen:
			seen.add(m.name)
			unique.append(m)
	return unique


def get_timeline_data(doctype, name):
	from coptic_sunday_school.utils import attendance_timeline

	return attendance_timeline("Meeting Student Attendance", "student", name)


@frappe.whitelist()
def get_activity(name):
	"""The Activity field's heatmap (ss.dashboard_blocks): the same data Frappe's dashboard heatmap had."""
	frappe.get_doc("Sunday School Student", name).check_permission("read")
	from coptic_sunday_school.utils import meeting_activity

	return meeting_activity("Meeting Student Attendance", "student", name, _services(name))


@frappe.whitelist()
def get_followup_activity(name):
	"""The follow-ups heatmap: one entry per follow-up period of the last year (a period begins on each meeting
	day of his services), [date, state, servants]: 1 followed up (by `servants`), 0 not followed up while he was
	in a class, None the period still running or he wasn't in a class. Only the reviews the user may read count."""
	frappe.get_doc("Sunday School Student", name).check_permission("read")
	from frappe.utils import getdate, now_datetime

	from coptic_sunday_school.utils import meeting_activity, period_start

	by = {}
	for r in frappe.get_list("Follow-up Review", {"student": name, "period_start": [">", add_days(today(), -366)]},
							 ["period_start", "servant_name"], order_by="review_date"):
		names = by.setdefault(getdate(r.period_start), [])
		if r.servant_name and r.servant_name not in names:
			names.append(r.servant_name)
	spans = frappe.get_all("Student Enrollment", {"student": name, "level": "Class"}, ["start_date", "end_date"])
	klass = next(iter(current_places(name)["classes"]), None)
	running = period_start(now_datetime(), klass) if klass else getdate(today())
	days = sorted({getdate(d) for d, _state in meeting_activity("Meeting Student Attendance", "student", name, _services(name))} | set(by))
	out = []
	for day in days:
		if day in by:
			out.append([str(day), 1, by[day]])
		elif day < running and any(s.start_date and getdate(s.start_date) <= day and (not s.end_date or getdate(s.end_date) >= day)
								   for s in spans):
			out.append([str(day), 0, []])
		else:
			out.append([str(day), None, []])
	return out


def _services(student):
	"""The services whose meeting days count for him: where he is enrolled now and where he has attended."""
	now = set(current_places(student)["services"])
	past = frappe.db.sql("""select distinct c.service from `tabMeeting Student Attendance` a
		join `tabSunday School Meeting` m on m.name = a.parent join `tabSunday School Class` c on c.name = m.class
		where a.student = %s and m.meeting_date > date_sub(curdate(), interval 1 year)""", student)
	return now | {r[0] for r in past if r[0]}


@frappe.whitelist()
def get_profile_summary(name):
	"""Header indicators: his points in each class, apart (his current classes first, then the ones he has left),
	his class's points and attendance over the last 12 weeks."""
	frappe.get_doc("Sunday School Student", name).check_permission("read")
	from coptic_sunday_school.ledger import class_balance, class_balances
	from coptic_sunday_school.utils import attendance_rate

	attended, recorded = attendance_rate("Meeting Student Attendance", "student", name)
	klass = next(iter(current_places(name)["classes"]), None)  # his first class
	class_points = int(class_balance(klass)) if klass and frappe.has_permission("Sunday School Class", "read", klass) else None
	earned = class_balances(name)
	now = current_places(name)["classes"]
	points = [{"class": c, "class_title": frappe.db.get_value("Sunday School Class", c, "class_name") or c,
			   "points": earned.get(c, 0), "current": c in now} for c in dict.fromkeys(now + list(earned)) if c]
	return {"points": points, "attended": attended, "recorded": recorded, "class_points": class_points,
			"class": klass}



# ---- the Enrollments tab (like Education's Program Enrollments, kept inside the profile) ----

def _student(name, ptype="read"):
	doc = frappe.get_doc("Sunday School Student", name)
	doc.check_permission(ptype)
	return doc


def _enroll(student, level, node, start, previous=None):
	e = frappe.get_doc({"doctype": "Student Enrollment", "student": student, "level": level, frappe.scrub(level): node,
						"status": "Active", "start_date": start, "previous_enrollment": previous})
	e.flags.ignore_permissions = True  # callers check who may do it
	return e.insert()


def join_class(student, klass, start, previous=None):
	"""Enroll him in `klass`, first joining its church and service if he isn't in them yet (church first)."""
	from coptic_sunday_school.people.doctype.student_enrollment.student_enrollment import belongs_to

	c = frappe.db.get_value("Sunday School Class", klass, ["service", "church"], as_dict=True)
	for level, node in (("Church", c.church), ("Service", c.service)):
		if not belongs_to(student, level, node, start):
			_enroll(student, level, node, start)
	return _enroll(student, "Class", klass, start, previous)


def may_change(level, node):
	"""change_student_class over the class / service / church (a church: or over a service in it, so a service
	supervisor can bring a student of that church into his service)."""
	if level == "Class":
		return has_capability("change_student_class", class_name=node)
	if level == "Service":
		return has_capability("change_student_class", service=node)
	return has_capability("change_student_class", church=node) or any(
		has_capability("change_student_class", service=s)
		for s in frappe.get_all("Sunday School Service", {"church": node}, pluck="name"))


def _check_may_change(level, node):
	if not may_change(level, node):
		frappe.throw(_("You are not allowed to do this here ({0}).").format("change_student_class"), frappe.PermissionError)


def finish_enrollment(e, status, reason):
	"""End `e` now: its last day becomes yesterday, with how it ended and why. One that started today (or hasn't
	started) is removed instead, as a correction. Leaving a church or service also ends his classes in it."""
	from frappe.exceptions import LinkExistsError

	if e.level in ("Church", "Service"):
		inside = {"service": e.service, "level": "Class"} if e.level == "Service" else \
			{"church": e.church, "level": ["in", ("Service", "Class")]}
		for name in frappe.get_all("Student Enrollment", {"student": e.student, "status": "Active", "name": ["!=", e.name], **inside},
								   pluck="name", order_by="level asc", ignore_permissions=True):  # classes first
			if frappe.db.get_value("Student Enrollment", name, "status") == "Active":
				finish_enrollment(frappe.get_doc("Student Enrollment", name), status,
								  reason or _("Left the {0}").format(_(e.level).lower()))
	if getdate(e.start_date) >= getdate(today()):
		frappe.db.savepoint("ss_end_enrollment")
		try:
			frappe.delete_doc("Student Enrollment", e.name, ignore_permissions=True, flags={"correction": True})
			return
		except LinkExistsError:
			frappe.db.rollback(save_point="ss_end_enrollment")  # still linked (a move from it): end it instead
	yesterday = add_days(today(), -1)
	e.update({"status": status, "end_date": max(getdate(yesterday), getdate(e.start_date)), "end_reason": reason})
	e.flags.ignore_permissions = True
	e.save()


@frappe.whitelist()
def get_enrollments(name):
	"""The Enrollments tab: his churches, services and classes (current first, top-down), and the history."""
	_student(name)
	rows = frappe.get_all("Student Enrollment", {"student": name},
						  ["name", "level", "class", "service", "church", "status", "start_date", "end_date", "end_reason",
						   "previous_enrollment"], order_by="start_date desc, creation desc", ignore_permissions=True)
	titles = {}

	def title(doctype, field, value):
		if value and (doctype, value) not in titles:
			titles[doctype, value] = frappe.db.get_value(doctype, value, field) or value
		return titles.get((doctype, value))

	from coptic_sunday_school.ledger import class_balances

	earned, shown = class_balances(name), set()
	in_churches, in_services = set(), set()
	for r in rows:
		r.level = r.level or "Class"
		r.class_title = title("Sunday School Class", "class_name", r["class"])
		r.service_title = title("Sunday School Service", "service_name", r.service)
		r.church_title = title("Church", "church_name", r.church)
		active = r.status == "Active"
		if active and r.level == "Church":
			in_churches.add(r.church)
		if active and r.level == "Service":
			in_services.add(r.service)
		node = {"Class": r["class"], "Service": r.service, "Church": r.church}[r.level]
		r.can_end = active and may_change(r.level, node)
		r.can_move = r.can_end  # a class: move_enrollment; a church or service: move_place
		if r.level == "Class" and r["class"] not in shown:  # his points in that class, on its latest row
			shown.add(r["class"])
			r.points = earned.get(r["class"], 0)
		if active and r.level == "Class":  # the student sheet's Give points
			r.can_award = has_capability("award_points", class_name=r["class"])
			r.can_deduct = has_capability("deduct_points", class_name=r["class"])
	depth = {"Church": 0, "Service": 1, "Class": 2}
	rows.sort(key=lambda r: (r.status != "Active", depth[r.level] if r.status == "Active" else 0))
	return {"enrollments": rows, "can_add": is_admin() or any(r.can_end for r in rows) or may_change_somewhere(),
			"in_churches": sorted(in_churches), "in_services": sorted(in_services)}


def may_change_somewhere():
	from coptic_sunday_school.permissions import get_assignments, get_minimum_role, ROLE_RANK

	minimum = get_minimum_role("change_student_class")
	return bool(minimum) and any(ROLE_RANK.get(a.assignment_role, 0) >= ROLE_RANK[minimum] for a in get_assignments())


@frappe.whitelist()
def add_enrollment(name, level, node, start_date=None):
	"""Church, then a service in one of his churches, then a class in one of his services (checked on save)."""
	_student(name)
	if level not in ("Church", "Service", "Class"):
		frappe.throw(_("Invalid level"))
	_check_may_change(level, node)
	return _enroll(name, level, node, start_date or today()).name


@frappe.whitelist()
def end_enrollment(enrollment, status="Completed", reason=None):
	"""Ends now, like ending a servant's assignment (see finish_enrollment)."""
	e = frappe.get_doc("Student Enrollment", enrollment)
	_student(e.student)
	_check_may_change(e.level or "Class", e.node())
	if e.status != "Active":
		frappe.throw(_("This enrollment has already ended."))
	if status not in ("Completed", "Transferred", "Withdrawn"):
		frappe.throw(_("Invalid status"))
	finish_enrollment(e, status, reason)


@frappe.whitelist()
def move_enrollment(enrollment, new_class, date=None, reason=None):
	"""Transfer or promotion out of a class: it ends (Promoted to a higher grade, else Transferred) and he joins
	`new_class` on `date` (with its church and service if he isn't in them yet). His other classes stay."""
	e = frappe.get_doc("Student Enrollment", enrollment)
	student = _student(e.student)
	if e.status != "Active" or (e.level or "Class") != "Class":
		frappe.throw(_("Only a current class can be moved."))
	if new_class == e.get("class"):
		frappe.throw(_("The student is already in this class."))
	for klass in (e.get("class"), new_class):
		check_capability("change_student_class", class_name=klass)
	start = getdate(date or today())
	if start < getdate(e.start_date):
		frappe.throw(_("The move date {0} is before {1} joined the class ({2}).")
					 .format(frappe.format(start, "Date"), student.full_name, frappe.format(e.start_date, "Date")))
	seq = lambda k: frappe.db.get_value("Sunday School Class", k, "sequence") or 0
	e.update({"status": "Promoted" if seq(new_class) > seq(e.get("class")) else "Transferred",
			  "end_date": add_days(start, -1) if start > getdate(e.start_date) else start,
			  "end_reason": reason or _("Moved to another class")})
	e.flags.ignore_permissions = True
	e.save()
	new = join_class(e.student, new_class, start, previous=e.name)
	grade = frappe.db.get_value("Sunday School Class", new_class, "grade")
	if grade and frappe.db.get_value("Sunday School Class", e.get("class"), "grade"):
		frappe.db.set_value("Sunday School Student", e.student, "grade", grade)  # a grade's class brings its grade
	return new.name


@frappe.whitelist(methods=["POST"])
def move_place(enrollment, node, reason=None):
	"""Out of this church / service into another from today (joining the new service's church if he isn't in it);
	this one ends as Transferred, and so does what he had inside it. A class moves with move_enrollment."""
	from coptic_sunday_school.people.doctype.student_enrollment.student_enrollment import belongs_to

	e = frappe.get_doc("Student Enrollment", enrollment)
	_student(e.student)
	if e.status != "Active" or e.level not in ("Church", "Service"):
		frappe.throw(_("Only a current church or service can be moved here."))
	if node == e.node():
		frappe.throw(_("The student is already there."))
	_check_may_change(e.level, e.node())
	_check_may_change(e.level, node)
	if e.level == "Service":
		church = frappe.db.get_value("Sunday School Service", node, "church")
		if not belongs_to(e.student, "Church", church):
			_enroll(e.student, "Church", church, today())
	new = _enroll(e.student, e.level, node, today())
	title = frappe.db.get_value(*(("Church", node, "church_name") if e.level == "Church"
								  else ("Sunday School Service", node, "service_name"))) or node
	finish_enrollment(frappe.get_doc("Student Enrollment", e.name), "Transferred", reason or _("Moved to {0}").format(title))
	return new.name
