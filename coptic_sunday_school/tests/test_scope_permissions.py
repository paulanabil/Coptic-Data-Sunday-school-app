"""Isolation rules from the requirements, end to end.

Hierarchy built here:
	Diocese D → Governorate G → Church A (Primary: G1/C1, G2/C2 · Preparatory: G1/C3)
	                          → Church B (Primary: G1/C4)
	servant1   = Class Servant of C1 (church A) and of C4 (church B)
	supervisor = Service Supervisor of A-Primary
	church_a   = Church Admin of A
	stu1..stu4 enrolled in C1..C4
"""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from coptic_sunday_school.permissions import clear_scope_cache
from coptic_sunday_school.person import split_name

P = "ss-test-"


def classes_of(student):
	return frappe.get_all("Student Class", {"parent": student, "parenttype": "Sunday School Student"}, pluck="class",
						  order_by="idx asc")


def _user(key, roles=()):
	email = f"{P}{key}@example.com"
	if not frappe.db.exists("User", email):
		u = frappe.get_doc({"doctype": "User", "email": email, "first_name": key, "send_welcome_email": 0,
							"user_type": "Website User"})
		u.flags.no_welcome_mail = True
		u.insert(ignore_permissions=True)
		if roles:
			u.add_roles(*roles)
	return email


def contact(doc):
	"""What a profile must have (person.py): a gender, three names (a shorter test name gets " Test Fixture", or its last
	word, added), an address, and an e-mail unless "Has no e-mail" (its login's, else a unique test one)."""
	if doc.get("doctype") not in ("Sunday School Student", "Sunday School Servant"):
		return doc
	doc = {"address": "Test address", "gender": "Male", **doc}
	words = len([w for w in split_name(doc.get("full_name")) if w])
	if not doc.get("first_name") and words < 3:
		doc["full_name"] = " ".join([doc["full_name"], *["Test", "Fixture"][words - 1:]])
	if not (doc.get("email") or doc.get("no_email")):
		email = doc.get("user") and frappe.db.get_value("User", doc["user"], "email")
		doc["email"] = email or f"{P}{frappe.generate_hash(length=10)}@example.com"
	return doc


def _ins(doc, **flags):
	d = frappe.get_doc(contact(doc))
	d.flags.update(flags)
	return d.insert(ignore_permissions=True)


def place(servant, role, scope, start=None):
	"""Give `role` at `scope` (as Administrator), joining the church and service above it first."""
	start = start or frappe.utils.today()
	level = {"Class Servant": "Class", "Class Supervisor": "Class", "Service Supervisor": "Service"}.get(role)
	if level:
		c = frappe.db.get_value("Sunday School Class", scope, ["service", "church"], as_dict=True) if level == "Class" \
			else frappe._dict(service=None, church=frappe.db.get_value("Sunday School Service", scope, "church"))
		for member, node in (("Church Servant", c.church), ("Service Servant", c.service)):
			if node and not frappe.db.exists("Servant Assignment", {"servant": servant, "assignment_role": member,
																	"scope_name": node, "status": ["in", ("Active", "Scheduled")]}):
				_ins({"doctype": "Servant Assignment", "servant": servant, "assignment_role": member, "scope_name": node,
					  "start_date": start})
	return _ins({"doctype": "Servant Assignment", "servant": servant, "assignment_role": role, "scope_name": scope,
				 "start_date": start})


def build_scope_fixtures():
	"""The hierarchy in the module docstring; also used by the report tests."""
	frappe.set_user("Administrator")
	t = frappe._dict()
	t.diocese = _ins({"doctype": "Diocese", "diocese_name": f"{P}Diocese"}).name
	t.gov = _ins({"doctype": "Governorate", "governorate_name": f"{P}Gov", "diocese": t.diocese}).name
	t.ch_a = _ins({"doctype": "Church", "church_name": f"{P}Church A", "governorate": t.gov}).name
	t.ch_b = _ins({"doctype": "Church", "church_name": f"{P}Church B", "governorate": t.gov}).name

	def svc(name, church):
		return _ins({"doctype": "Sunday School Service", "service_name": name, "church": church}).name

	def klass(name, service, grade, **kw):
		return _ins({"doctype": "Sunday School Class", "class_name": name, "service": service, "grade": grade, **kw}).name

	t.a_primary, t.a_prep, t.b_primary = svc("Primary", t.ch_a), svc("Preparatory", t.ch_a), svc("Primary", t.ch_b)
	t.c1 = klass("C1", t.a_primary, "Primary 1", weekly_points_limit=10)
	t.c2 = klass("C2", t.a_primary, "Primary 2")
	t.c3 = klass("C3", t.a_prep, "Preparatory 1")
	t.c4 = klass("C4", t.b_primary, "Primary 1")  # same common grade, other church

	t.students = {}
	for i, c in enumerate((t.c1, t.c2, t.c3, t.c4), start=1):
		user = _user(f"stu{i}")
		s = _ins({"doctype": "Sunday School Student", "full_name": f"{P}Student {i}", "classes": [{"class": c}],
				  "user": user}, confirmed_not_duplicate=True).name  # the profile's class opens the enrollment
		t.students[i] = (s, user)

	def servant(key, *assignments):
		user = _user(key)
		s = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}{key}", "user": user}).name
		for role, scope in assignments:
			place(s, role, scope)
		return user, s

	t.servant1, t.servant1_doc = servant("servant1", ("Class Servant", t.c1), ("Class Servant", t.c4))
	t.supervisor, _ = servant("supervisor", ("Service Supervisor", t.a_primary))
	t.church_a, _ = servant("churcha", ("Church Admin", t.ch_a))
	clear_scope_cache()
	return t


def sol_profile(t):
	"""What Sons of Light's Add Student form asks for beyond the names (person.check_sol_form), as a class sheet's
	`values`: birth date, a grade of an educational system, an area (its city, state and country follow), a long
	address and a mobile."""
	if not t.get("sol_profile"):
		system = _ins({"doctype": "Grade System", "system_name": f"{P}System"}).name
		grade = _ins({"doctype": "Grade", "grade_name_en": f"{P}Grade 1", "grade_name_ar": f"{P}Grade 1", "stage": "Primary",
					  "sequence": 9999001, "grade_system": system}).name
		frappe.db.set_value("Governorate", t.gov, "country", "Egypt")
		city = _ins({"doctype": "City", "city_name": f"{P}City", "state": t.gov, "country": "Egypt"}).name
		area = _ins({"doctype": "Area", "area_name": f"{P}Area", "city": city, "state": t.gov, "country": "Egypt"}).name
		t.sol_profile = {"date_of_birth": "2015-03-01", "school_grade": grade, "area": area,
						 "country": "Egypt",
						 "address": "12 Fixture Street, Here", "mother_mobile": "01000000999", "mother_name": "Mother"}
		t.sol_places = {"system": system, "grade": grade, "city": city, "area": area}
	return dict(t.sol_profile)


class TestScopePermissions(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()

	def tearDown(self):
		frappe.set_user("Administrator")

	def visible(self, user, doctype="Sunday School Student"):
		frappe.set_user(user)
		names = set(frappe.get_list(doctype, pluck="name", filters={"name": ["like", "%"]}))
		frappe.set_user("Administrator")
		return names

	def s(self, i):
		return self.t.students[i][0]

	# ---- visibility ----

	def test_class_servant_sees_his_classes_services_across_churches(self):
		# C1 and C4 are his; C2 shares C1's service (read-only); C3 is another service
		self.assertEqual(self.visible(self.t.servant1) & set(self.all_students()), {self.s(1), self.s(2), self.s(4)})

	def test_class_servant_reads_but_cannot_edit_other_class_student(self):
		self.assertTrue(frappe.has_permission("Sunday School Student", "read", self.s(2), user=self.t.servant1))
		self.assertFalse(frappe.has_permission("Sunday School Student", "write", self.s(2), user=self.t.servant1))
		self.assertFalse(frappe.has_permission("Sunday School Student", "read", self.s(3), user=self.t.servant1))
		self.assertTrue(frappe.has_permission("Sunday School Student", "write", self.s(1), user=self.t.servant1))

	def test_service_supervisor_sees_whole_service_only(self):
		self.assertEqual(self.visible(self.t.supervisor) & set(self.all_students()), {self.s(1), self.s(2)})

	def test_church_admin_sees_own_church_not_other(self):
		self.assertEqual(self.visible(self.t.church_a) & set(self.all_students()), {self.s(1), self.s(2), self.s(3)})

	def test_student_sees_only_self(self):
		self.assertEqual(self.visible(self.t.students[1][1]) & set(self.all_students()), {self.s(1)})

	def test_structure_visibility(self):
		churches = self.visible(self.t.supervisor, "Church") & {self.t.ch_a, self.t.ch_b}
		self.assertEqual(churches, {self.t.ch_a})
		self.assertEqual(self.visible(self.t.servant1, "Church") & {self.t.ch_a, self.t.ch_b}, {self.t.ch_a, self.t.ch_b})
		self.assertEqual(self.visible(self.t.servant1, "Sunday School Class") & {self.t.c1, self.t.c2, self.t.c3, self.t.c4},
						 {self.t.c1, self.t.c4})

	# ---- points ----

	def test_points_only_in_own_class_and_weekly_limit(self):
		frappe.set_user(self.t.servant1)
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc({"doctype": "Points Transaction", "student": self.s(2), "class": self.t.c2, "points": 5}).insert()
		t1 = frappe.get_doc({"doctype": "Points Transaction", "student": self.s(1), "class": self.t.c1, "points": 6}).insert()
		self.assertEqual(t1.balance_after - t1.balance_before, 6)
		with self.assertRaises(frappe.ValidationError):  # weekly limit 10
			frappe.get_doc({"doctype": "Points Transaction", "student": self.s(1), "class": self.t.c1, "points": 6}).insert()
		frappe.get_doc({"doctype": "Points Transaction", "student": self.s(1), "class": self.t.c1, "points": -2}).insert()

	def test_points_are_immutable_and_student_sees_own(self):
		frappe.set_user(self.t.servant1)
		t = frappe.get_doc({"doctype": "Points Transaction", "student": self.s(4), "class": self.t.c4, "points": 3}).insert()
		t.points = 30
		with self.assertRaises(frappe.PermissionError):
			t.save()
		with self.assertRaises(frappe.PermissionError):  # reversing needs Class Supervisor+
			frappe.get_doc("Points Transaction", t.name).reverse()
		frappe.set_user("Administrator")
		rev = frappe.get_doc("Points Transaction", t.name).reverse()
		self.assertEqual(frappe.db.get_value("Points Transaction", t.name, "reversed_by"), rev)
		self.assertIn(t.name, self.visible(self.t.students[4][1], "Points Transaction"))
		self.assertNotIn(t.name, self.visible(self.t.students[1][1], "Points Transaction"))

	# ---- assignments ----

	def test_no_self_promotion(self):
		frappe.set_user(self.t.supervisor)
		sup_servant = frappe.db.get_value("Sunday School Servant", {"user": self.t.supervisor})
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc({"doctype": "Servant Assignment", "servant": sup_servant,
							"assignment_role": "Church Admin", "scope_name": self.t.ch_a}).insert(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):  # peer role
			frappe.get_doc({"doctype": "Servant Assignment", "servant": self.t.servant1_doc,
							"assignment_role": "Service Supervisor", "scope_name": self.t.a_primary}).insert(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):  # other church
			frappe.get_doc({"doctype": "Servant Assignment", "servant": self.t.servant1_doc,
							"assignment_role": "Class Servant", "scope_name": self.t.c4}).insert(ignore_permissions=True)
		frappe.set_user("Administrator")
		helper = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}helper"}).name  # keep servant1's scope intact
		frappe.set_user(self.t.supervisor)
		new = lambda role, scope: frappe.get_doc({"doctype": "Servant Assignment", "servant": helper, "assignment_role": role,
												  "scope_name": scope}).insert(ignore_permissions=True)
		a = new("Class Servant", self.t.c2)  # church → service → class: the class brings its service and church
		self.assertEqual(a.church, self.t.ch_a)
		self.assertTrue(frappe.db.exists("Servant Assignment", {"servant": helper, "assignment_role": "Service Servant", "scope_name": self.t.a_primary}))
		self.assertTrue(frappe.db.exists("Servant Assignment", {"servant": helper, "assignment_role": "Church Servant", "scope_name": self.t.ch_a}))

	# ---- enrollment ----

	def test_one_active_class_per_service(self):
		with self.assertRaises(frappe.ValidationError):
			_ins({"doctype": "Student Enrollment", "student": self.s(1), "class": self.t.c2})
		with self.assertRaises(frappe.ValidationError):  # church → service → class: not in Preparatory yet
			_ins({"doctype": "Student Enrollment", "student": self.s(1), "class": self.t.c3})
		_ins({"doctype": "Student Enrollment", "student": self.s(1), "level": "Service", "service": self.t.a_prep})
		_ins({"doctype": "Student Enrollment", "student": self.s(1), "class": self.t.c3})  # other service: fine

	def test_duplicate_detection(self):
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import DuplicateStudentError

		frappe.db.set_value("Sunday School Student", self.s(1), "mobile", "+201000000001")
		# a brother on the same phone is fine
		frappe.get_doc(contact({"doctype": "Sunday School Student", "full_name": "Brother", "mobile": "+201000000001",
						"classes": [{"class": self.t.c1}]})).insert(
			ignore_permissions=True)
		# same phone + same name is a likely duplicate
		with self.assertRaises(DuplicateStudentError):
			frappe.get_doc(contact({"doctype": "Sunday School Student", "full_name": f"{P}Student 1",
							"mobile": "+201000000001", "classes": [{"class": self.t.c1}]})).insert(ignore_permissions=True)

	def test_profile_requires_class_and_fills_service_church_grade(self):
		with self.assertRaises(frappe.MandatoryError):
			_ins({"doctype": "Sunday School Student", "full_name": f"{P}No Class"}, confirmed_not_duplicate=True)
		s = frappe.get_doc("Sunday School Student", self.s(4))
		self.assertEqual(([r.service for r in s.services], [r.church for r in s.churches], s.grade),
						 ([self.t.b_primary], [self.t.ch_b], "Primary 1"))

	def test_profile_lists_follow_the_enrollments(self):
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import end_enrollment

		s = _ins({"doctype": "Sunday School Student", "full_name": f"{P}Mover", "classes": [{"class": self.t.c1}]},
				 confirmed_not_duplicate=True)
		first = frappe.get_all("Student Enrollment", {"student": s.name}, ["name", "level", "class", "service", "status"],
							   order_by="creation asc")
		# placed church → service → class
		self.assertEqual([(e.level, e["class"], e.status) for e in first],
						 [("Church", None, "Active"), ("Service", None, "Active"), ("Class", self.t.c1, "Active")])
		self.assertEqual(classes_of(s.name), [self.t.c1])
		# read-only once created: a save keeps what the enrollments say
		s.reload()
		s.set("classes", [{"class": self.t.c2}])
		s.save(ignore_permissions=True)
		self.assertEqual(classes_of(s.name), [self.t.c1])
		self.assertEqual(frappe.db.count("Student Enrollment", {"student": s.name}), 3)
		# another class in another service: both are his classes, so filtering by either finds him
		_ins({"doctype": "Student Enrollment", "student": s.name, "level": "Service", "service": self.t.a_prep})
		_ins({"doctype": "Student Enrollment", "student": s.name, "class": self.t.c3})
		self.assertEqual(classes_of(s.name), [self.t.c1, self.t.c3])
		for klass in (self.t.c1, self.t.c3):
			self.assertIn(s.name, frappe.get_list("Sunday School Student", [["Student Class", "class", "=", klass]], pluck="name"))
		with self.assertRaises(frappe.ValidationError):  # one class per service
			_ins({"doctype": "Student Enrollment", "student": s.name, "class": self.t.c2})
		end_enrollment(first[1].name, "Completed")  # leaving Primary takes his class there with it
		self.assertEqual(classes_of(s.name), [self.t.c3])
		self.assertFalse(frappe.db.exists("Student Enrollment", first[2].name))  # started today: a correction
		self.assertEqual([r.service for r in frappe.get_doc("Sunday School Student", s.name).services], [self.t.a_prep])

	def test_new_servant_is_placed_from_church_service_class(self):
		sv = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}Profile Servant", "classes": [{"class": self.t.c1}]})
		sv.reload()
		self.assertEqual(([r.church for r in sv.churches], [r.service for r in sv.services], [r.get("class") for r in sv.classes]),
						 ([self.t.ch_a], [self.t.a_primary], [self.t.c1]))  # the class brings its service and church
		self.assertTrue(frappe.db.exists("Servant Assignment", {"servant": sv.name, "assignment_role": "Class Servant",
																"scope_name": self.t.c1, "is_active": 1}))
		with self.assertRaises(frappe.ValidationError):  # a class outside the service given
			_ins({"doctype": "Sunday School Servant", "full_name": f"{P}Wrong place",
				  "services": [{"service": self.t.a_primary}], "classes": [{"class": self.t.c3}]})
		# a servant can't hand themselves a class by editing their own profile
		frappe.db.set_value("Sunday School Servant", self.t.servant1_doc, "owner", self.t.servant1)
		frappe.set_user(self.t.servant1)
		try:
			me = frappe.get_doc("Sunday School Servant", self.t.servant1_doc)
			me.set("classes", [{"class": self.t.c3}])
			me.save()
		finally:
			frappe.set_user("Administrator")
		self.assertFalse(frappe.db.exists("Servant Assignment", {"servant": self.t.servant1_doc, "scope_name": self.t.c3}))
		self.assertNotIn(self.t.c3, frappe.get_all("Servant Class", {"parent": self.t.servant1_doc}, pluck="class"))

	# ---- audit ----

	def test_audit_log_written_and_append_only(self):
		frappe.set_user(self.t.servant1)
		t = frappe.get_doc({"doctype": "Points Transaction", "student": self.s(4), "class": self.t.c4, "points": 1}).insert()
		frappe.set_user("Administrator")
		log = frappe.get_all("SS Audit Log", {"ref_doctype": "Points Transaction", "ref_name": t.name, "action": "Create"},
							 ["name", "user"])
		self.assertEqual(len(log), 1)
		self.assertEqual(log[0].user, self.t.servant1)
		entry = frappe.get_doc("SS Audit Log", log[0].name)
		entry.summary = "tamper"
		with self.assertRaises(frappe.PermissionError):
			entry.save(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):
			entry.delete(ignore_permissions=True)
		frappe.set_user(self.t.servant1)
		self.assertFalse(frappe.has_permission("SS Audit Log", "read", entry.name, user=self.t.servant1))

	# ---- attendance ----

	def test_attendance_points_and_the_lock_after_the_meeting(self):
		from unittest.mock import patch

		from coptic_sunday_school.attendance.doctype.sunday_school_meeting.sunday_school_meeting import SundaySchoolMeeting

		frappe.db.set_value("Sunday School Class", self.t.c4, {"points_per_attendance": 2})
		frappe.clear_document_cache("Sunday School Class", self.t.c4)
		frappe.set_user(self.t.servant1)
		m = frappe.get_doc({"doctype": "Sunday School Meeting", "class": self.t.c4, "meeting_date": "2026-10-17",
							"start_time": "10:00:00"})
		m.load_class_students()
		m.status = "Submitted"
		with patch.object(SundaySchoolMeeting, "is_over", return_value=False):  # during the meeting
			m.insert()
			pts = frappe.get_all("Points Transaction", {"reference_name": m.name, "source": "Attendance"}, ["student", "points"])
			self.assertEqual([(p.student, p.points) for p in pts], [(self.s(4), 2)])
			m.reload()
			m.students[0].status = "Late"  # still on: fine
			m.save()
		m.reload()
		m.students[0].status = "Absent"  # it's over: nobody changes it (no correction requests)
		with self.assertRaises(frappe.PermissionError):
			m.save()
		frappe.set_user(self.t.church_a)
		m.reload()
		m.students[0].status = "Absent"
		with self.assertRaises(frappe.PermissionError):  # nor another church's admin
			m.save()
		frappe.set_user(self.t.servant1)
		self.assertEqual(len(frappe.get_all("Points Transaction", {"reference_name": m.name})), 1)  # idempotent
		with self.assertRaises(frappe.PermissionError):  # other church's class? no — other class of same church
			frappe.get_doc({"doctype": "Sunday School Meeting", "class": self.t.c2, "meeting_date": "2026-10-17"}).insert()

	# ---- moving a student: just the class on the profile ----

	def test_only_authorised_admins_change_a_students_class(self):
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import move_enrollment

		s = _ins({"doctype": "Sunday School Student", "full_name": f"{P}Moved", "classes": [{"class": self.t.c1}]},
				 confirmed_not_duplicate=True).name

		def move(user, klass):
			frappe.set_user(user)
			try:
				move_enrollment(frappe.db.get_value("Student Enrollment", {"student": s, "status": "Active", "level": "Class"}), klass)
			finally:
				frappe.set_user("Administrator")

		with self.assertRaises(frappe.PermissionError):  # a class servant doesn't move students, even between his own
			move(self.t.servant1, self.t.c4)
		move(self.t.supervisor, self.t.c2)  # within the service: the yearly promotion
		self.assertEqual(frappe.db.get_value("Student Enrollment", {"student": s, "status": "Active", "level": "Class"}, "class"), self.t.c2)
		self.assertEqual(frappe.db.get_value("Student Enrollment", {"student": s, "class": self.t.c1}, "status"), "Promoted")
		with self.assertRaises(frappe.PermissionError):  # another service is beyond a service supervisor
			move(self.t.supervisor, self.t.c3)
		move(self.t.church_a, self.t.c3)  # the church admin moves across services (he joins Preparatory too)
		self.assertEqual((classes_of(s), frappe.db.get_value("Sunday School Student", s, "grade")), ([self.t.c3], "Preparatory 1"))
		self.assertTrue(frappe.db.exists("Student Enrollment", {"student": s, "level": "Service", "service": self.t.a_prep,
																"status": "Active"}))
		with self.assertRaises(frappe.PermissionError):  # but not into another church
			move(self.t.church_a, self.t.c4)

	def test_enrollments_tab_moves_adds_and_ends(self):
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import (
			add_enrollment, end_enrollment, get_enrollments, move_enrollment)

		s = _ins({"doctype": "Sunday School Student", "full_name": f"{P}Tabbed", "classes": [{"class": self.t.c1}]},
				 confirmed_not_duplicate=True).name
		frappe.db.set_value("Student Enrollment", {"student": s}, "start_date", "2026-09-01")
		frappe.set_user(self.t.church_a)
		try:
			c1 = frappe.db.get_value("Student Enrollment", {"student": s, "class": self.t.c1})
			move_enrollment(c1, self.t.c2, "2026-10-10", "New year")
			with self.assertRaises(frappe.ValidationError):  # Preparatory: add the service first
				add_enrollment(s, "Class", self.t.c3, "2026-10-10")
			add_enrollment(s, "Service", self.t.a_prep, "2026-10-10")
			add_enrollment(s, "Class", self.t.c3, "2026-10-10")
			with self.assertRaises(frappe.ValidationError):  # Primary already has his class: Move it instead
				add_enrollment(s, "Class", self.t.c1)
			tab = get_enrollments(s)
			self.assertEqual((tab["in_churches"], sorted(tab["in_services"])), ([self.t.ch_a], sorted([self.t.a_primary, self.t.a_prep])))
			self.assertEqual([e.level for e in tab["enrollments"] if e.status == "Active"], ["Church", "Service", "Service", "Class", "Class"])
			rows = {e["class"]: e for e in tab["enrollments"] if e.status == "Active" and e.level == "Class"}
			self.assertEqual({k: (e.can_end, e.can_move) for k, e in rows.items()}, {self.t.c2: (True, True), self.t.c3: (True, True)})
			end_enrollment(rows[self.t.c3].name, "Withdrawn")
			prep = frappe.db.get_value("Student Enrollment", {"student": s, "level": "Service", "service": self.t.a_prep})
			end_enrollment(prep, "Transferred", "Left Preparatory")
		finally:
			frappe.set_user("Administrator")
		rows = {e["class"]: e for e in get_enrollments(s)["enrollments"] if e.level == "Class"}
		self.assertEqual((rows[self.t.c1].status, str(rows[self.t.c1].end_date), rows[self.t.c1].end_reason),
						 ("Promoted", "2026-10-09", "New year"))
		self.assertEqual((rows[self.t.c2].status, str(rows[self.t.c2].start_date)), ("Active", "2026-10-10"))
		self.assertEqual((rows[self.t.c3].status, str(rows[self.t.c3].end_date)), ("Withdrawn", add_days(today(), -1)))
		self.assertEqual(frappe.db.get_value("Student Enrollment", prep, ["status", "end_reason"]), ("Transferred", "Left Preparatory"))
		self.assertEqual(classes_of(s), [self.t.c2])
		# ending the church ends everything in it
		church = frappe.db.get_value("Student Enrollment", {"student": s, "level": "Church", "status": "Active"})
		end_enrollment(church, "Withdrawn")
		self.assertEqual(frappe.db.count("Student Enrollment", {"student": s, "status": "Active"}), 0)
		self.assertEqual(classes_of(s), [])

	def test_points_are_kept_per_class(self):
		from coptic_sunday_school.ledger import award, balance
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import (
			get_enrollments, get_profile_summary)

		s = _ins({"doctype": "Sunday School Student", "full_name": f"{P}Two Classes", "classes": [{"class": self.t.c1}]},
				 confirmed_not_duplicate=True).name
		_ins({"doctype": "Student Enrollment", "student": s, "level": "Service", "service": self.t.a_prep})
		_ins({"doctype": "Student Enrollment", "student": s, "class": self.t.c3})
		award(s, self.t.c1, 5, source="Attendance", ignore_permissions=True)
		award(s, self.t.c1, 3, source="Attendance", ignore_permissions=True)
		last = award(s, self.t.c3, 2, source="Attendance", ignore_permissions=True)
		self.assertEqual((balance(s, self.t.c1), balance(s, self.t.c3)), (8, 2))
		self.assertEqual({p["class"]: p["points"] for p in get_profile_summary(s)["points"]}, {self.t.c1: 8, self.t.c3: 2})
		self.assertEqual({e["class"]: e.points for e in get_enrollments(s)["enrollments"] if e.level == "Class"},
						 {self.t.c1: 8, self.t.c3: 2})

	def test_enrollment_tool_moves_the_ticked_students(self):
		from coptic_sunday_school.people.doctype.student_enrollment_tool.student_enrollment_tool import suggest_next_class

		new = [_ins({"doctype": "Sunday School Student", "full_name": f"{P}Year {i}", "classes": [{"class": self.t.c1}]},
					confirmed_not_duplicate=True).name for i in (1, 2)]
		self.assertEqual(suggest_next_class(self.t.c1), self.t.c2)  # next grade, same service
		frappe.set_user(self.t.supervisor)
		try:
			tool = frappe.get_doc("Student Enrollment Tool")
			tool.update({"from_class": self.t.c1, "to_class": self.t.c2, "enrollment_date": frappe.utils.today()})
			tool.get_students()
			self.assertTrue(set(new) <= {r.student for r in tool.students})
			for r in tool.students:
				r.move = int(r.student == new[0])  # the rest (fixtures, the second new one) stay
			self.assertEqual(tool.enroll_students(), 1)
			tool.update({"from_class": self.t.c1, "to_class": self.t.c3})
			tool.set("students", [{"student": new[1], "move": 1}])
			with self.assertRaises(frappe.PermissionError):  # another service is beyond a service supervisor
				tool.enroll_students()
		finally:
			frappe.set_user("Administrator")
		self.assertEqual([classes_of(n) for n in new], [[self.t.c2], [self.t.c1]])

	def test_servant_tab_assigns_and_ends_by_the_rules(self):
		from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import (
			add_assignment, end_assignment, get_profile_summary)

		sv = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}Tab Servant", "classes": [{"class": self.t.c2}]}).name
		profile = frappe.get_value("Servant Assignment", {"servant": sv, "scope_name": self.t.c2, "is_active": 1})
		frappe.db.set_value("Servant Assignment", profile, "start_date", "2026-10-01")
		frappe.set_user(self.t.servant1)  # a class servant may not assign anyone
		try:
			m = get_profile_summary(self.t.servant1_doc)
			self.assertEqual((m["can_assign"], m["role_scope"]), (False, {}))
			with self.assertRaises(frappe.PermissionError):
				add_assignment(self.t.servant1_doc, "Class Servant", self.t.c2)
		finally:
			frappe.set_user("Administrator")
		frappe.set_user(self.t.supervisor)  # Service Supervisor of A-Primary
		try:
			m = get_profile_summary(sv)
			self.assertTrue(m["can_assign"])
			self.assertIn("Class Servant", m["role_scope"])
			self.assertNotIn("Service Supervisor", m["role_scope"])  # nothing at or above his own rank
			self.assertNotIn("Diocese Admin", m["role_scope"])
			same_day = add_assignment(sv, "Class Servant", self.t.c1)
			end_assignment(same_day)  # started today: a correction, removed
			self.assertFalse(frappe.db.exists("Servant Assignment", same_day))
			end_assignment(profile, "Moved", "Serves the girls now")  # ends now, and leaves the profile's classes
			with self.assertRaises(frappe.ValidationError):
				end_assignment(profile)  # already ended
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Servant Assignment", profile, ["is_active", "end_date", "status", "end_reason"]),
						 (0, frappe.utils.getdate(frappe.utils.add_days(frappe.utils.today(), -1)), "Moved", "Serves the girls now"))
		from coptic_sunday_school.people.doctype.servant_assignment.servant_assignment import assignment_status
		self.assertEqual([assignment_status("2026-10-10", e, c, on="2026-10-20") for e, c in
						  ((None, None), ("2026-10-25", None), ("2026-10-15", None), ("2026-10-15", "Withdrawn"))],
						 ["Active", "Active", "Completed", "Withdrawn"])
		self.assertEqual(assignment_status("2026-10-30", None, on="2026-10-20"), "Scheduled")
		self.assertEqual(frappe.get_all("Servant Class", {"parent": sv}, pluck="class"), [])

	def test_servant_creates_students_only_in_own_classes(self):
		frappe.set_user(self.t.servant1)
		try:
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc(contact({"doctype": "Sunday School Student", "full_name": f"{P}Elsewhere", "classes": [{"class": self.t.c3}]})).insert()
			with self.assertRaises(frappe.PermissionError):  # enrollments are the system's record
				frappe.get_doc({"doctype": "Student Enrollment", "student": self.s(1), "class": self.t.c4}).insert()
		finally:
			frappe.set_user("Administrator")

	def test_class_points_are_the_class_score_not_students_points(self):
		from coptic_sunday_school.ledger import balance, class_balance

		student_before, class_before = balance(self.s(1)), class_balance(self.t.c1)
		frappe.set_user(self.t.servant1)
		with self.assertRaises(frappe.PermissionError):  # the class's score is a service supervisor's
			frappe.get_doc({"doctype": "Class Points", "class": self.t.c1, "points": 7}).insert()
		frappe.set_user(self.t.supervisor)
		cp = frappe.get_doc({"doctype": "Class Points", "class": self.t.c1, "points": 7, "reason": "Best hymn"}).insert()
		self.assertEqual((cp.balance_after, cp.awarded_by, cp.service), (class_before + 7, self.t.supervisor, self.t.a_primary))
		self.assertEqual(balance(self.s(1)), student_before)  # nobody's own points change
		with self.assertRaises(frappe.PermissionError):  # only within his service
			frappe.get_doc({"doctype": "Class Points", "class": self.t.c3, "points": 7}).insert()
		cp.points = 70
		with self.assertRaises(frappe.PermissionError):  # fixed, like a points entry
			cp.save()
		frappe.set_user(self.t.servant1)
		with self.assertRaises(frappe.PermissionError):  # reversing needs Service Supervisor+
			frappe.get_doc("Class Points", cp.name).reverse()
		frappe.set_user("Administrator")
		frappe.get_doc("Class Points", cp.name).reverse()
		self.assertEqual(class_balance(self.t.c1), class_before)
		frappe.db.set_value("Class Points", cp.name, "reversed_by", None)  # back to a live +7 for the checks below
		# visible across the service (like competitions): C2's student sees C1's points, C4's (other church) doesn't
		self.assertIn(cp.name, self.visible(self.t.students[2][1], "Class Points"))
		self.assertNotIn(cp.name, self.visible(self.t.students[4][1], "Class Points"))
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import get_profile_summary
		self.assertEqual(get_profile_summary(self.s(1))["class_points"], class_balance(self.t.c1))
		from frappe.desk.notifications import get_open_count
		counts = {c["doctype"]: c["count"] for c in get_open_count("Sunday School Class", self.t.c1)["count"]["external_links_found"]}
		self.assertGreaterEqual(counts.get("Class Points", 0), 2)

	def test_pickers_offer_only_the_chosen_class(self):
		import re

		from coptic_sunday_school import hooks
		from coptic_sunday_school.queries import servants_of_class, students_of_class

		def pick(fn, user, klass):
			frappe.set_user(user)
			try:
				doctype = "Sunday School Student" if fn is students_of_class else "Sunday School Servant"
				return {r[0] for r in fn(doctype, "", "name", 0, 50, {"class": klass})}
			finally:
				frappe.set_user("Administrator")

		mine = set(self.all_students())
		self.assertEqual(pick(students_of_class, "Administrator", self.t.c2) & mine, {self.s(2)})
		self.assertEqual(pick(students_of_class, self.t.servant1, self.t.c1) & mine, {self.s(1)})
		self.assertEqual(pick(students_of_class, self.t.servant1, self.t.c2) & mine, {self.s(2)})  # his service: he reads them
		self.assertIn(self.t.servant1_doc, pick(servants_of_class, "Administrator", self.t.c4))
		self.assertNotIn(self.t.servant1_doc, pick(servants_of_class, "Administrator", self.t.c2))
		js = open(frappe.get_app_path("coptic_sunday_school", "public", "js", "class_filters.js")).read()
		listed = set(re.findall(r'"([^"]+)"', js[js.index("for (const doctype of ["):]))
		self.assertEqual(listed, set(hooks.CLASS_FILTERED))

	# ---- follow-up (افتقاد) ----

	def test_followup_for_his_list_and_for_the_rest_of_the_class(self):
		"""A servant records his own follow-ups for any active student of his class (the rest of the class, 2026-10-27),
		never in another servant's name and never outside his class."""
		frappe.set_user(self.t.servant1)
		review = {"doctype": "Follow-up Review", "student": self.s(4), "class": self.t.c4,
				  "review_date": "2026-10-20 18:00:00", "review_notes": "Called, doing well"}
		r = frappe.get_doc(review).insert()  # not given to him: the rest of the class
		self.assertEqual(r.servant, self.t.servant1_doc)
		other = frappe.db.get_value("Sunday School Servant", {"user": self.t.supervisor})
		with self.assertRaises(frappe.PermissionError):  # not in another servant's name
			frappe.get_doc({**review, "servant": other, "review_date": "2026-10-21 18:00:00"}).insert()
		with self.assertRaises(frappe.PermissionError):  # not in a class that is not his
			frappe.get_doc({**review, "student": self.s(2), "class": self.t.c2}).insert()
		frappe.set_user("Administrator")
		_ins({"doctype": "Follow-up Assignment", "class": self.t.c4, "student": self.s(4), "servant": self.t.servant1_doc})
		frappe.set_user(self.t.servant1)
		r = frappe.get_doc({**review, "review_date": "2026-10-22 18:00:00"}).insert()
		self.assertEqual(str(r.period_start), "2026-10-17")  # week starts Saturday
		self.assertEqual(r.servant, self.t.servant1_doc)

	# ---- announcements ----

	def test_announcement_audience(self):
		frappe.set_user(self.t.servant1)  # announcements are a Service Supervisor's (2026-10-27)
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc({"doctype": "Sunday School Announcement", "title": "C1 news", "scope_type": "Class",
							"scope_name": self.t.c1, "body": "Hello"}).insert()
		frappe.set_user(self.t.supervisor)
		a = frappe.get_doc({"doctype": "Sunday School Announcement", "title": "C1 news", "scope_type": "Class",
							"scope_name": self.t.c1, "body": "Hello"}).insert()
		with self.assertRaises(frappe.PermissionError):  # a service supervisor can't post church-wide
			frappe.get_doc({"doctype": "Sunday School Announcement", "title": "B news", "scope_type": "Church",
							"scope_name": self.t.ch_b, "body": "x"}).insert()
		self.assertNotIn(a.name, self.visible(self.t.students[1][1], "Sunday School Announcement"))  # a draft
		frappe.set_user(self.t.supervisor)
		a.submit()
		self.assertEqual(a.published_by, self.t.supervisor)
		self.assertIn(a.name, self.visible(self.t.students[1][1], "Sunday School Announcement"))
		self.assertNotIn(a.name, self.visible(self.t.students[2][1], "Sunday School Announcement"))  # same service, other class
		self.assertIn(a.name, self.visible(self.t.supervisor, "Sunday School Announcement"))  # service supervisor
		frappe.set_user(self.t.supervisor)
		a.reload()
		a.cancel()  # withdrawn: students no longer see it; amending makes an editable draft copy
		self.assertNotIn(a.name, self.visible(self.t.students[1][1], "Sunday School Announcement"))
		frappe.set_user(self.t.supervisor)
		b = frappe.copy_doc(a, ignore_no_copy=False)  # what the Amend button does
		b.update({"docstatus": 0, "amended_from": a.name})
		b.insert()
		self.assertEqual((b.name, b.docstatus, b.published_by), (a.name + "-1", 0, None))
		frappe.set_user("Administrator")
		svc = _ins({"doctype": "Sunday School Announcement", "title": "Primary A", "scope_type": "Service",
					"scope_name": self.t.a_primary, "body": "x"})
		svc.submit()
		svc = svc.name
		self.assertIn(svc, self.visible(self.t.students[2][1], "Sunday School Announcement"))
		self.assertNotIn(svc, self.visible(self.t.students[3][1], "Sunday School Announcement"))  # preparatory

	# ---- grades ----

	def test_grades_are_common_and_class_order_automatic(self):
		# the common list; grades brought from Sons of Light (deleted accounts…) sit apart, from sequence 2000000 (sol_import)
		rows = frappe.get_all("Grade", {"sequence": ["<", 2000000]}, ["sequence", "grade_name_en", "grade_name_ar"], order_by="sequence asc")
		self.assertEqual([r.sequence for r in rows], list(range(1, 23)))
		self.assertEqual((rows[0].grade_name_en, rows[-1].grade_name_en, rows[-1].grade_name_ar), ("KG1", "Graduate", "خريج"))
		# one common grade used by classes in two churches; order comes from the grade, not the user
		self.assertEqual(frappe.db.get_value("Sunday School Class", self.t.c1, "sequence"), 3)
		self.assertEqual(frappe.db.get_value("Sunday School Class", self.t.c4, "sequence"), 3)
		c = _ins({"doctype": "Sunday School Class", "class_name": "Grad", "service": self.t.a_prep, "grade": "Graduate",
				  "sequence": 99})
		self.assertEqual(c.sequence, 22)
		self.assertEqual(c.church, self.t.ch_a)

	# ---- Arabic normalisation ----

	def test_arabic_normalised_on_save_and_in_search(self):
		from coptic_sunday_school.arabic import search_link

		s = _ins({"doctype": "Sunday School Student", "full_name": "أحمد مجدِي إبراهيم", "mobile": "٠١٢٣٤٥٦٧٨٩٩",
				  "father_name": "مجدي إبراهيم", "siblings": "مِينا", "classes": [{"class": self.t.c1}]}, confirmed_not_duplicate=True)
		s.reload()
		self.assertEqual((s.full_name, s.mobile, s.father_name, s.siblings),
						 ("احمد مجدى ابراهيم", "+201234567899", "مجدى ابراهيم", "مينا"))
		found = [r["value"] for r in search_link(doctype="Sunday School Student", txt="أحمد مجدي")]
		self.assertIn(s.name, found)
		d = _ins({"doctype": "Diocese", "diocese_name": "إيبارشية القديسة"})  # named after a text field
		self.assertEqual(d.name, "ايبارشيه القديسه")

	def all_students(self):
		return [v[0] for v in self.t.students.values()]


	def test_class_roles_edit_only_their_own_class(self):
		from coptic_sunday_school.permissions import has_permission

		t = self.t
		sup = _user("c1sup")
		sup_doc = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}c1sup", "user": sup}).name
		place(sup_doc, "Class Supervisor", t.c1)
		mate = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}c1mate"}).name  # serves in C1, no login
		place(mate, "Class Servant", t.c1)
		other = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}c2mate"}).name  # same service, C2
		place(other, "Class Servant", t.c2)
		clear_scope_cache()
		st = lambda i: frappe.get_doc("Sunday School Student", self.s(i))
		sv = lambda n: frappe.get_doc("Sunday School Servant", n)
		for user in (t.servant1, sup):
			self.assertTrue(has_permission(st(1), "read", user), user)
			self.assertTrue(has_permission(st(1), "write", user), user)  # his class
			self.assertFalse(has_permission(st(2), "write", user), user)  # another class of the service
			self.assertFalse(has_permission(sv(other), "write", user), user)
		self.assertTrue(has_permission(sv(mate), "write", sup))  # a class supervisor edits his class's servants
		self.assertFalse(has_permission(sv(mate), "write", t.servant1))  # a class servant only himself
		self.assertTrue(has_permission(st(2), "write", t.supervisor))  # the service supervisor: the whole service

	def test_class_roles_are_switched_by_a_service_supervisor(self):
		from coptic_sunday_school import hub
		from coptic_sunday_school.permissions import may_set_class_role

		t = self.t
		sup = _user("c1sup2")
		sup_doc = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}c1sup2", "user": sup}).name
		place(sup_doc, "Class Supervisor", t.c1)
		clear_scope_cache()
		self.assertTrue(may_set_class_role(t.c1, t.supervisor))
		self.assertTrue(may_set_class_role(t.c1, t.church_a))  # higher
		self.assertFalse(may_set_class_role(t.c3, t.supervisor))  # not his service
		for user in (t.servant1, sup):
			self.assertFalse(may_set_class_role(t.c1, user), user)
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError):
				hub.set_servant_role(t.c1, t.servant1_doc, "Class Supervisor")
			frappe.set_user("Administrator")
		frappe.set_user(t.supervisor)
		hub.set_servant_role(t.c1, t.servant1_doc, "Class Supervisor")
		self.assertTrue(frappe.db.exists("Servant Assignment", {"servant": t.servant1_doc, "class": t.c1,
																"assignment_role": "Class Supervisor", "is_active": 1}))
		hub.set_servant_role(t.c1, t.servant1_doc, "Class Servant")  # back as it was for the other tests
		frappe.set_user("Administrator")
		clear_scope_cache()

	def test_church_and_service_roles_are_given_one_level_down(self):
		from coptic_sunday_school import structure

		t = self.t
		gov_user = _user("govsup")
		gov_doc = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}govsup", "user": gov_user}).name
		place(gov_doc, "Governorate Supervisor", t.gov)
		clear_scope_cache()
		g = structure.may_grant_leader
		frappe.set_user(t.church_a)  # a church admin makes service supervisors in his church, not church admins
		self.assertTrue(g("Service", t.a_primary))
		self.assertFalse(g("Church", t.ch_a))
		self.assertFalse(g("Service", frappe.db.get_value("Sunday School Class", t.c4, "service")))  # church B
		frappe.set_user(t.supervisor)  # a service supervisor: neither
		self.assertFalse(g("Service", t.a_primary))
		with self.assertRaises(frappe.PermissionError):
			structure.set_level_role("Service", t.a_primary, t.servant1_doc, "Service Supervisor")
		frappe.set_user(gov_user)  # the governorate supervisor makes church admins
		self.assertTrue(g("Church", t.ch_a))
		structure.set_level_role("Church", t.ch_a, t.servant1_doc, "Church Admin")
		self.assertTrue(frappe.db.exists("Servant Assignment", {"servant": t.servant1_doc, "assignment_role": "Church Admin",
																"scope_name": t.ch_a, "is_active": 1}))
		structure.set_level_role("Church", t.ch_a, t.servant1_doc, "Church Servant")  # and back
		self.assertFalse(frappe.db.exists("Servant Assignment", {"servant": t.servant1_doc, "assignment_role": "Church Admin",
																 "scope_name": t.ch_a, "is_active": 1}))
		self.assertTrue(frappe.db.exists("Servant Assignment", {"servant": t.servant1_doc, "assignment_role": "Church Servant",
																"scope_name": t.ch_a, "is_active": 1}))  # he still belongs there
		frappe.set_user(t.church_a)
		structure.set_level_role("Service", t.a_primary, t.servant1_doc, "Service Supervisor")
		members = structure._level_servants("Service", t.a_primary)
		self.assertIn(t.servant1_doc, [l["servant"] for l in members["leaders"]])
		self.assertNotIn(t.servant1_doc, [m["servant"] for m in members["members"]])
		structure.set_level_role("Service", t.a_primary, t.servant1_doc, "Service Servant")
		frappe.set_user("Administrator")
		clear_scope_cache()

	def test_a_church_admin_does_anything_in_his_church(self):
		"""Asked on 2026-11-04: a church admin couldn't change a service's meeting days, nor add or delete a meeting.
		He now adds, edits and deletes anything in his church, and a service supervisor in his service; a class servant
		keeps to his class."""
		from coptic_sunday_school import structure

		t = self.t

		def can(user, ptype, doc):
			return frappe.has_permission(doc.doctype, ptype, doc, user=user)

		def new(doctype, **kw):
			return frappe.get_doc({"doctype": doctype, **kw})

		meeting = new("Sunday School Meeting", **{"class": t.c1, "meeting_date": "2026-10-10"})
		service, klass = frappe.get_doc("Sunday School Service", t.a_primary), frappe.get_doc("Sunday School Class", t.c1)
		for ptype in ("write", "delete"):
			self.assertTrue(can(t.church_a, ptype, service), ptype)
			self.assertTrue(can(t.church_a, ptype, klass), ptype)
			self.assertTrue(can(t.church_a, ptype, meeting), ptype)
			self.assertFalse(can(t.church_a, ptype, frappe.get_doc("Sunday School Service", t.b_primary)), ptype)
			# a service supervisor runs his service: its classes and meetings (2026-11-04)
			self.assertTrue(can(t.supervisor, ptype, klass), ptype)
			self.assertTrue(can(t.supervisor, ptype, meeting), ptype)
			self.assertFalse(can(t.supervisor, ptype, frappe.get_doc("Sunday School Class", t.c3)), ptype)
		self.assertTrue(can(t.supervisor, "write", service))  # its meeting days
		self.assertFalse(can(t.supervisor, "delete", service))  # deleting it is his church admin's
		self.assertTrue(can(t.supervisor, "create", new("Sunday School Class", class_name="New", service=t.a_primary)))
		self.assertFalse(can(t.supervisor, "create", new("Sunday School Class", class_name="New", service=t.a_prep)))
		self.assertFalse(can(t.supervisor, "create", new("Sunday School Service", service_name="New", church=t.ch_a)))
		self.assertFalse(can(t.supervisor, "write", frappe.get_doc("Church", t.ch_a)))
		self.assertTrue(can(t.church_a, "write", frappe.get_doc("Church", t.ch_a)))
		self.assertFalse(can(t.church_a, "write", frappe.get_doc("Church", t.ch_b)))
		self.assertTrue(can(t.church_a, "create", new("Sunday School Service", service_name="New", church=t.ch_a)))
		self.assertFalse(can(t.church_a, "create", new("Sunday School Service", service_name="New", church=t.ch_b)))
		self.assertTrue(can(t.church_a, "create", new("Sunday School Class", class_name="New", service=t.a_prep)))
		self.assertFalse(can(t.church_a, "create", new("Sunday School Class", class_name="New", service=t.b_primary)))
		# a class servant records meetings but doesn't delete them
		self.assertTrue(can(t.servant1, "write", meeting))
		self.assertFalse(can(t.servant1, "delete", meeting))
		# a student: as the people sheet's Delete account (his class servant deletes him: delete_account.py)
		self.assertTrue(can(t.servant1, "delete", frappe.get_doc("Sunday School Student", self.s(1))))
		self.assertFalse(can(t.servant1, "delete", frappe.get_doc("Sunday School Student", self.s(3))))
		self.assertTrue(can(t.church_a, "delete", frappe.get_doc("Sunday School Student", self.s(1))))

		# the meeting days, from the Structure page's sheet
		before = structure.get_values("Sunday School Service", t.a_primary)["meeting_days"]
		frappe.set_user(t.church_a)
		try:
			self.assertTrue(structure.get_values("Sunday School Service", t.a_primary)["can_write"])
			structure.save("Sunday School Service", {"meeting_days": [{"weekday": "Friday", "start_time": "09:00:00",
																	   "end_time": "11:00:00"}]}, name=t.a_primary)
			self.assertEqual([d.weekday for d in frappe.get_doc("Sunday School Service", t.a_primary).meeting_days], ["Friday"])
		finally:
			frappe.set_user("Administrator")
			structure.save("Sunday School Service", {"meeting_days": before}, name=t.a_primary)

	def test_academic_years_are_a_church_admins_and_grades_an_administrators(self):
		"""Asked on 2026-11-04: the Churches tab shows the academic years from a church admin up, who adds and edits
		them; the grades are the system's own list, an administrator's only."""
		from coptic_sunday_school import structure

		t = self.t
		year = frappe.get_all("SS Academic Year", pluck="name", limit=1)
		from coptic_sunday_school.desk_shell import sees_churches

		self.assertEqual([sees_churches(u) for u in (t.servant1, t.supervisor, t.church_a)], [False, True, True])  # the tab
		for user, years, grades in ((t.supervisor, False, False), (t.church_a, True, False), ("Administrator", True, True)):
			frappe.set_user(user)
			try:
				m = structure.get_level()
				self.assertEqual(bool(m["years"]) or m["can"]["year"], years, user)
				self.assertEqual(m["can"]["year"], years, user)
				self.assertEqual(bool(m["grades"]), grades, user)
				if year:
					self.assertEqual(frappe.has_permission("SS Academic Year", "write", frappe.get_doc("SS Academic Year", year[0])), years, user)
					self.assertTrue(frappe.has_permission("SS Academic Year", "read", frappe.get_doc("SS Academic Year", year[0])), user)
			finally:
				frappe.set_user("Administrator")

	def test_nobody_touches_someone_at_or_above_his_level(self):
		"""Asked on 2026-11-04: a service supervisor could edit his church admin's profile and end his roles. Nobody
		edits, ends or deletes someone at or above his own level there; someone high elsewhere (a church admin of
		another church serving in your class) is yours in that class, but his profile isn't."""
		from coptic_sunday_school.delete_account import plan
		from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import _may_assign
		from coptic_sunday_school.permissions import may_manage_servant

		t = self.t

		def servant(key, role, scope):
			user = _user(key)
			s = frappe.db.get_value("Sunday School Servant", {"user": user}) or _ins(
				{"doctype": "Sunday School Servant", "full_name": f"{P}{key}", "user": user}).name
			place(s, role, scope)
			return s

		admin_a = frappe.db.get_value("Sunday School Servant", {"user": t.church_a})
		place(admin_a, "Class Servant", t.c1)  # church A's admin also serves in C1
		peer = servant("supervisor2", "Service Supervisor", t.a_primary)  # a second supervisor of the same service
		admin_b = servant("churchb", "Church Admin", t.ch_b)
		place(admin_b, "Class Servant", t.c1)  # church B's admin serves in C1
		clear_scope_cache()

		def ends(s, klass=t.c1):
			a = frappe.get_all("Servant Assignment", {"servant": s, "class": klass, "is_active": 1}, pluck="name")[0]
			return _may_assign(frappe.get_doc("Servant Assignment", a))

		frappe.set_user(t.supervisor)
		try:
			doc = lambda s: frappe.get_doc("Sunday School Servant", s)  # noqa: E731
			# above him: his church admin, in C1 too
			self.assertFalse(may_manage_servant(doc(admin_a)))
			self.assertFalse(ends(admin_a))
			self.assertIsNone(plan(doc(admin_a))["mode"])
			# beside him: the other supervisor of his service
			self.assertFalse(may_manage_servant(doc(peer)))
			self.assertFalse(any(_may_assign(frappe.get_doc("Servant Assignment", a)) for a in frappe.get_all(
				"Servant Assignment", {"servant": peer, "is_active": 1}, pluck="name")))
			self.assertIsNone(plan(doc(peer))["mode"])
			# high elsewhere: church B's admin is his in C1, but not his profile, and he is only taken out of here
			self.assertFalse(may_manage_servant(doc(admin_b)))
			self.assertTrue(ends(admin_b))
			self.assertEqual(plan(doc(admin_b))["mode"], "remove")
			# below him: a class servant of his service
			self.assertTrue(may_manage_servant(doc(t.servant1_doc)))
			self.assertTrue(ends(t.servant1_doc))
			with self.assertRaises(frappe.PermissionError):  # and the server says no, whatever the page shows
				a = frappe.get_doc("Servant Assignment", frappe.get_all("Servant Assignment", {"servant": admin_a, "class": t.c1,
																							  "is_active": 1}, pluck="name")[0])
				a.end_date = frappe.utils.today()
				a.save()
		finally:
			frappe.set_user("Administrator")
		# and the church admin over all of them in church A
		frappe.set_user(t.church_a)
		try:
			self.assertTrue(may_manage_servant(frappe.get_doc("Sunday School Servant", peer)))
			self.assertTrue(_may_assign(frappe.get_doc("Servant Assignment", frappe.get_all("Servant Assignment", {
				"servant": peer, "assignment_role": "Service Supervisor", "is_active": 1}, pluck="name")[0])))
		finally:
			frappe.set_user("Administrator")
