"""Day-to-day flows end to end, as the servant who does them: meetings and their points, the lock once a meeting is
over, inactive people, lesson-leader rotation, achievements, point categories and competitions.

Uses the hierarchy of test_scope_permissions: servant1 is a Class Servant of C1 (and C4), the supervisor is the
Service Supervisor of A-Primary (C1, C2)."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, getdate, now_datetime, today

from coptic_sunday_school.permissions import clear_scope_cache
from coptic_sunday_school.tests.test_scope_permissions import P, build_scope_fixtures, contact, place



def set_minimum_role(capability, role):
	"""What the Role Permission Manager's ticks come to when `role` and every role above it hold `capability`."""
	from coptic_sunday_school import capabilities
	from coptic_sunday_school.permissions import ROLE_RANK, ROLE_SCOPE

	for r in ROLE_SCOPE:
		frappe.db.set_value("Custom DocPerm", {"parent": capabilities.HOST, "role": r, "permlevel": 0, "if_owner": 0}, capability,
							int(ROLE_RANK[r] >= ROLE_RANK[role]))
	capabilities.clear_cache()

class TestWorkflows(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()

	def tearDown(self):
		frappe.set_user("Administrator")

	def s(self, i):
		return self.t.students[i][0]

	def as_user(self, user):
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")

	def class_rules(self, klass, **values):
		frappe.db.set_value("Sunday School Class", klass, values)
		frappe.clear_document_cache("Sunday School Class", klass)

	def meeting(self, klass, date, **kw):
		m = frappe.get_doc({"doctype": "Sunday School Meeting", "class": klass, "meeting_date": date, **kw})
		m.load_class_students()
		return m.insert()

	def during_any_meeting(self):
		"""Meetings dated in the past are locked (2026-11-02); these tests act as if each one were still on."""
		from unittest.mock import patch

		from coptic_sunday_school.attendance.doctype.sunday_school_meeting.sunday_school_meeting import SundaySchoolMeeting

		p = patch.object(SundaySchoolMeeting, "is_over", return_value=False)
		p.start()
		self.addCleanup(p.stop)

	def servant_in(self, klass, key, start=None):
		s = frappe.get_doc(contact({"doctype": "Sunday School Servant", "full_name": f"{P}{key}"})).insert(ignore_permissions=True)
		place(s.name, "Class Servant", klass, start)
		clear_scope_cache()
		return s.name

	def attendance_points(self, meeting, student):
		return frappe.get_all("Points Transaction", {"reference_name": meeting, "student": student},
							  ["name", "points", "source", "reverses", "reversed_by"], order_by="creation asc")

	# ---- meetings ----

	def test_lesson_leaders_table_orders_follow_ups_and_shows_their_meetings(self):
		from datetime import datetime, time
		from unittest.mock import patch

		from frappe.utils import getdate

		from coptic_sunday_school.attendance.page.take_attendance import take_attendance as page
		from coptic_sunday_school.attendance.doctype.sunday_school_meeting.sunday_school_meeting import next_lesson_leader
		from coptic_sunday_school.follow_up.doctype.lesson_leader_rotation.lesson_leader_rotation import (
			get_lesson_leaders, save_class_servants)
		from coptic_sunday_school.tests.test_scope_permissions import _ins

		day = getdate(today())
		svc = frappe.get_doc("Sunday School Service", self.t.a_primary)
		svc.set("meeting_days", [{"weekday": day.strftime("%A"), "start_time": "11:00:00", "end_time": "13:00:00"}])
		svc.save(ignore_permissions=True)
		klass = _ins({"doctype": "Sunday School Class", "class_name": f"{P}Leaders", "service": self.t.a_primary,
					  "grade": "Primary 3"}).name
		a, b = self.servant_in(klass, "Turn A"), self.servant_in(klass, "Turn B")
		week = lambda n: str(add_days(day, 7 * n))
		with patch.object(page, "_now", return_value=datetime.combine(day, time(10))):
			self.as_user(self.t.supervisor)
			m = get_lesson_leaders(klass)
			self.assertTrue(m["can_order"] and m["can_followup"])
			self.assertEqual([(r["servant"], r["dates"]) for r in m["servants"]], [(a, [week(0), week(2)]), (b, [week(1), week(3)])])
			m = save_class_servants(klass, order=[b, a])  # dragged B above A, then Save: B leads today
			self.assertEqual([(r["servant"], r["dates"]) for r in m["servants"]], [(b, [week(0), week(2)]), (a, [week(1), week(3)])])
		with patch.object(page, "_now", return_value=datetime.combine(day, time(14))):  # today's meeting is over
			self.assertEqual(get_lesson_leaders(klass)["servants"][0]["dates"], [week(1), week(3)])
		self.assertEqual(next_lesson_leader(klass), b)  # new meetings take the leader from the table
		# follow-up: tick his students; ticking one for another servant moves him; unticking ends it
		stu = _ins({"doctype": "Sunday School Student", "full_name": f"{P}Followed", "classes": [{"class": klass}]},
				   confirmed_not_duplicate=True).name
		active = lambda: [tuple(r) for r in frappe.get_all("Follow-up Assignment", {"class": klass, "is_active": 1},
														   ["student", "servant"], as_list=True)]
		m = save_class_servants(klass, followups={a: [stu], b: []})
		self.assertEqual((active(), {r["servant"]: r["students"] for r in m["servants"]}), ([(stu, a)], {b: [], a: [stu]}))
		save_class_servants(klass, followups={a: [], b: [stu]})
		self.assertEqual(active(), [(stu, b)])
		save_class_servants(klass, followups={a: [], b: []})
		self.assertEqual(active(), [])
		self.assertEqual(frappe.db.count("Follow-up Assignment", {"class": klass, "student": stu}), 2)  # history kept
		self.as_user(self.t.servant1)  # not his class
		self.assertRaises(frappe.PermissionError, save_class_servants, klass, [a, b])
		self.assertRaises(frappe.PermissionError, save_class_servants, klass, None, {a: [stu]})

	def test_take_attendance_page_saves_into_the_weekly_meeting_and_shows_it_again(self):
		from datetime import datetime, time
		from unittest.mock import patch

		from frappe.utils import getdate

		from coptic_sunday_school.attendance.page.take_attendance import take_attendance as page

		day = getdate(today())
		at = lambda h, m=0: patch.object(page, "_now", return_value=datetime.combine(day, time(h, m)))
		svc = frappe.get_doc("Sunday School Service", self.t.a_primary)
		svc.set("meeting_days", [{"weekday": day.strftime("%A"), "start_time": "11:00:00", "end_time": "13:00:00"}])
		svc.save(ignore_permissions=True)
		self.as_user(self.t.servant1)
		places = page.get_places()
		self.assertEqual({c["value"] for c in places["classes"]}, {self.t.c1, self.t.c4})  # only where he records
		self.assertEqual({c["value"] for c in places["churches"]}, {self.t.ch_a, self.t.ch_b})
		with at(12):
			dates = page.get_meeting_dates(self.t.c1)["dates"]
		self.assertEqual(len(dates), page.WEEKS_BACK + page.WEEKS_AHEAD)
		self.assertEqual([d["date"] for d in dates], sorted(d["date"] for d in dates))  # past, now, then upcoming
		at_now = page.WEEKS_BACK - 1
		self.assertEqual((dates[at_now]["date"], dates[at_now]["start_time"], dates[at_now]["state"]), (today(), "11:00:00", "open"))
		self.assertEqual({d["state"] for d in dates[:at_now]}, {"closed"})
		self.assertEqual({d["state"] for d in dates[at_now + 1:]}, {"later"})
		with at(10):
			self.assertEqual(page.get_meeting_dates(self.t.c1)["dates"][at_now]["state"], "later")
		self.assertRaises(frappe.PermissionError, page.load, self.t.c2, today())  # not his class
		when = dict(klass=self.t.c1, date=today(), start_time="11:00:00")

		# only during the meeting: before it starts, after it ends, or last week's, the page just shows it
		for h, m, date in ((10, 59, today()), (13, 1, today()), (12, 0, dates[1]["date"])):
			with at(h, m):
				self.assertFalse(page.load(**{**when, "date": date})["open"])
				self.assertRaises(frappe.ValidationError, page.save, **{**when, "date": date}, attended=[self.s(1)])
		self.assertRaises(frappe.ValidationError, page.save, **{**when, "start_time": "09:00:00"}, attended=[])  # not on the schedule

		with at(12):
			self.during_the_meeting(page, when)

	def during_the_meeting(self, page, when):
		first = page.load(**when)
		self.assertEqual((first["taken"], first["meeting"]), (False, None))
		self.assertIn(self.s(1), [p["name"] for p in first["people"]])
		saved = page.save(**when, attended=[self.s(1)])
		meeting = saved["meeting"]
		self.assertEqual(frappe.db.get_value("Sunday School Meeting", meeting, ["status", "start_time"]),
						 ("Submitted", frappe.utils.to_timedelta("11:00:00")))
		again = page.load(**when)  # coming back shows what was taken
		self.assertEqual((again["meeting"], again["taken"]), (meeting, True))
		self.assertEqual({p["name"]: p["attended"] for p in again["people"]}[self.s(1)], True)
		page.save(**when, attended=[])  # edited: same meeting, now absent
		self.assertEqual(frappe.db.count("Sunday School Meeting", {"class": self.t.c1, "meeting_date": when["date"]}), 1)
		self.assertEqual(frappe.db.get_value("Meeting Student Attendance", {"parent": meeting, "student": self.s(1)}, "status"),
						 "Absent")
		frappe.db.set_value("Meeting Student Attendance", {"parent": meeting, "student": self.s(1)}, "status", "Late")
		page.save(**when, attended=[self.s(1)])  # still came: Late is kept
		self.assertEqual(frappe.db.get_value("Meeting Student Attendance", {"parent": meeting, "student": self.s(1)}, "status"),
						 "Late")
		# servants are taken on the same meeting, apart from the students, and by a Service Supervisor (2026-10-27): the
		# class servant only sees the students
		self.assertFalse(page.get_meeting_dates(self.t.c1)["can_servants"])
		self.assertRaises(frappe.PermissionError, page.load, **when, kind="Servants")
		self.assertRaises(frappe.PermissionError, page.save, **when, kind="Servants", attended=[self.t.servant1_doc])
		meeting_doc = frappe.get_doc("Sunday School Meeting", meeting)
		meeting_doc.append("servants", {"servant": self.t.servant1_doc, "status": "Present"})
		self.assertRaises(frappe.PermissionError, meeting_doc.save)  # nor through the form
		self.as_user(self.t.supervisor)
		self.assertTrue(page.get_meeting_dates(self.t.c1)["can_servants"])
		page.save(**when, kind="Servants", attended=[self.t.servant1_doc])
		self.as_user(self.t.servant1)
		m = frappe.get_doc("Sunday School Meeting", meeting)
		self.assertEqual([(r.servant, r.status) for r in m.servants if r.servant == self.t.servant1_doc],
						 [(self.t.servant1_doc, "Present")])
		self.assertEqual({r.student: r.status for r in m.students}[self.s(1)], "Late")
		self.assertIn(meeting, [d["meeting"] for d in page.get_meeting_dates(self.t.c1)["dates"]])
		# a student moved out of the class since is no longer on the board, saving still works, and his record stays
		from coptic_sunday_school.tests.test_scope_permissions import P, _ins

		leaver = _ins({"doctype": "Sunday School Student", "full_name": f"{P}Leaver Student Test", "classes": [{"class": self.t.c1}]},
					  confirmed_not_duplicate=True).name
		page.save(**when, attended=[self.s(1), leaver])
		frappe.db.set_value("Student Enrollment", {"student": leaver, "class": self.t.c1, "status": "Active"}, "status", "Completed")
		self.assertNotIn(leaver, [p["name"] for p in page.load(**when)["people"]])
		page.save(**when, attended=[self.s(1)])
		self.assertEqual(frappe.db.get_value("Meeting Student Attendance", {"parent": meeting, "student": leaver}, "status"),
						 "Present")

	def test_meeting_is_submitted_once_and_awards_attendance_points(self):
		self.class_rules(self.t.c1, points_per_attendance=2)
		self.during_any_meeting()
		self.as_user(self.t.servant1)
		m = self.meeting(self.t.c1, "2026-08-01")
		self.assertIn(self.s(1), [r.student for r in m.students])
		empty = frappe.get_doc({"doctype": "Sunday School Meeting", "class": self.t.c1, "meeting_date": "2026-08-02"}).insert()
		self.assertRaises(frappe.ValidationError, empty.submit_attendance)  # nobody on it
		m.submit_attendance()
		self.assertEqual((m.status, m.submitted_by), ("Submitted", self.t.servant1))
		self.assertEqual([p.points for p in self.attendance_points(m.name, self.s(1))], [2])
		m.status = "Draft"
		self.assertRaises(frappe.ValidationError, m.save)

	# ---- inactive people ----

	def test_inactive_students_are_not_loaded_into_meetings(self):
		st = frappe.get_doc(contact({"doctype": "Sunday School Student", "full_name": f"{P}Left Student", "classes": [{"class": self.t.c1}]}))
		st.flags.confirmed_not_duplicate = True
		st.insert(ignore_permissions=True)
		st.status = "Inactive"
		st.save(ignore_permissions=True)
		self.assertEqual(str(st.inactive_since), today())
		m = frappe.get_doc({"doctype": "Sunday School Meeting", "class": self.t.c1, "meeting_date": "2026-08-22"})
		m.load_class_students()
		self.assertIn(self.s(1), [r.student for r in m.students])
		self.assertNotIn(st.name, [r.student for r in m.students])

	def test_inactive_servant_is_withdrawn_from_every_assignment(self):
		name = self.servant_in(self.t.c2, "Leaving servant", start=add_days(today(), -30))
		s = frappe.get_doc("Sunday School Servant", name)
		s.status = "Inactive"
		s.save(ignore_permissions=True)
		rows = frappe.get_all("Servant Assignment", {"servant": name}, ["assignment_role", "status", "end_reason", "end_date", "is_active"])
		self.assertEqual(sorted(a.assignment_role for a in rows), ["Church Servant", "Class Servant", "Service Servant"])
		for a in rows:
			self.assertEqual((a.status, str(a.end_date), a.is_active), ("Withdrawn", add_days(today(), -1), 0))
			self.assertTrue(a.end_reason)

	def test_same_assignment_cant_be_added_twice_and_the_profile_lists_every_class(self):
		from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import (
			add_assignment, end_assignment, get_profile_summary)

		s = frappe.get_doc(contact({"doctype": "Sunday School Servant", "full_name": f"{P}Two classes", "classes": [{"class": self.t.c1}]}))
		s.insert(ignore_permissions=True)
		self.assertRaises(frappe.ValidationError, add_assignment, s.name, "Class Servant", self.t.c1)
		self.assertRaises(frappe.ValidationError, add_assignment, s.name, "Class Servant", self.t.c1,
						  add_days(today(), 10))  # still overlaps the open-ended one
		extra = add_assignment(s.name, "Class Servant", self.t.c2)  # an extra class is fine
		rows = get_profile_summary(s.name)["assignments"]
		self.assertEqual([r.scope_name for r in rows if r.status == "Active" and not r.is_membership], [self.t.c1, self.t.c2])
		places = lambda: tuple(frappe.get_all(dt, {"parent": s.name, "parentfield": fn}, pluck=link, order_by="idx asc")
							   for fn, dt, link in (("churches", "Servant Church", "church"),
													("services", "Servant Service", "service"), ("classes", "Servant Class", "class")))
		self.assertEqual(places(), ([self.t.ch_a], [self.t.a_primary], [self.t.c1, self.t.c2]))
		# filtering the servants list by class finds him under both classes
		for klass in (self.t.c1, self.t.c2):
			self.assertIn(s.name, frappe.get_list("Sunday School Servant", [["Servant Class", "class", "=", klass]], pluck="name"))
		end_assignment(extra)  # started today: removed, and gone from the list
		self.assertEqual(places()[2], [self.t.c1])
		s.reload()
		s.set("classes", [{"class": self.t.c3}])  # the lists are read-only: a save keeps what his assignments say
		s.save(ignore_permissions=True)
		self.assertEqual(places(), ([self.t.ch_a], [self.t.a_primary], [self.t.c1]))

	def test_church_then_service_then_class_and_who_moves_a_servant(self):
		from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import (
			add_assignment, end_assignment, get_profile_summary)

		t = self.t
		paula = self.servant_in(t.c1, "Paula", start=add_days(today(), -30))  # church A | A-Primary | C1
		m = get_profile_summary(paula)
		self.assertEqual((m["in_churches"], m["in_services"]), ([t.ch_a], [t.a_primary]))  # C4 (church B) isn't offered
		# a class or service role elsewhere no longer needs church B first: check_parent joins it (servant_assignment.py)

		self.as_user(t.servant1)  # a class servant can't move anyone
		self.assertRaises(frappe.PermissionError, add_assignment, paula, "Church Servant", t.ch_b)
		frappe.set_user(t.supervisor)  # his service supervisor can (move_servants)
		add_assignment(paula, "Church Servant", t.ch_b)
		service_b = add_assignment(paula, "Service Servant", t.b_primary)
		self.assertRaises(frappe.PermissionError, add_assignment, paula, "Class Servant", t.c4)  # C4 is not his to staff
		frappe.set_user("Administrator")
		add_assignment(paula, "Class Servant", t.c4)

		set_minimum_role("move_servants", "Church Admin")
		try:
			frappe.set_user(t.supervisor)
			self.assertRaises(frappe.PermissionError, add_assignment, paula, "Service Servant", t.a_prep)
		finally:
			frappe.set_user("Administrator")
			set_minimum_role("move_servants", "Service Supervisor")

		frappe.db.set_value("Servant Assignment", {"servant": paula, "status": "Active"}, "start_date", add_days(today(), -5))
		end_assignment(service_b, "Moved", "Back to church A only")  # leaving service B ends class C4 too
		c4 = frappe.db.get_value("Servant Assignment", {"servant": paula, "scope_name": t.c4}, ["status", "end_reason"], as_dict=True)
		self.assertEqual((c4.status, c4.end_reason), ("Moved", "Back to church A only"))

	def test_move_keeps_the_role_somewhere_else(self):
		from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import (
			get_profile_summary, move_assignment)

		t = self.t
		name = self.servant_in(t.c1, "Mover", start=add_days(today(), -10))
		c1 = frappe.db.get_value("Servant Assignment", {"servant": name, "class": t.c1, "scope_type": "Class", "status": "Active"})
		self.as_user(t.servant1)  # a class servant moves no one
		self.assertRaises(frappe.PermissionError, move_assignment, c1, t.c2)
		frappe.set_user(t.supervisor)
		self.assertTrue(all(a.can_move == a.can_end for a in get_profile_summary(name)["assignments"]))
		self.assertRaises(frappe.PermissionError, move_assignment, c1, t.c4)  # not his class
		new = move_assignment(c1, t.c2)
		self.assertEqual(frappe.db.get_value("Servant Assignment", c1, ["status", "end_date"]), ("Moved", getdate(add_days(today(), -1))))
		self.assertEqual(frappe.db.get_value("Servant Assignment", new, ["assignment_role", "class", "status"]),
						 ("Class Servant", t.c2, "Active"))
		from coptic_sunday_school.timeline import servant_history

		history = servant_history("Sunday School Servant", name)  # the ended one lives in his Activity now
		self.assertEqual(len(history), 1)
		self.assertIn("Moved", history[0]["content"])
		frappe.set_user(t.church_a)  # into another service: he joins it first (the church admin may move him)
		move_assignment(new, t.c3)
		self.assertTrue(frappe.db.exists("Servant Assignment", {"servant": name, "assignment_role": "Service Servant",
																"scope_name": t.a_prep, "status": "Active"}))

	def test_a_student_moves_out_of_a_church_or_service(self):
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import get_enrollments, move_place

		t = self.t
		st = frappe.get_doc(contact({"doctype": "Sunday School Student", "full_name": f"{P}Place mover", "classes": [{"class": t.c1}]}))
		st.flags.confirmed_not_duplicate = True
		st.insert(ignore_permissions=True)
		frappe.db.set_value("Student Enrollment", {"student": st.name}, "start_date", add_days(today(), -10))
		service = frappe.db.get_value("Student Enrollment", {"student": st.name, "level": "Service", "status": "Active"})
		self.as_user(t.supervisor)  # Preparatory isn't his
		self.assertRaises(frappe.PermissionError, move_place, service, t.a_prep)
		frappe.set_user(t.church_a)
		self.assertTrue(all(e.can_move for e in get_enrollments(st.name)["enrollments"] if e.status == "Active"))
		move_place(service, t.a_prep)
		active = frappe.get_all("Student Enrollment", {"student": st.name, "status": "Active"}, ["level", "service"])
		self.assertEqual(sorted((e.level, e.service) for e in active if e.level != "Church"), [("Service", t.a_prep)])
		self.assertEqual(frappe.db.get_value("Student Enrollment", {"student": st.name, "class": t.c1}, "status"), "Transferred")
		from coptic_sunday_school.timeline import student_history

		self.assertEqual(len(student_history("Sunday School Student", st.name)), 2)  # the old service and its class

	def test_link_menus_show_where_things_belong_not_codes(self):
		from coptic_sunday_school.arabic import search_link

		t = self.t
		church_a = frappe.db.get_value("Church", t.ch_a, "church_name")
		menu = lambda doctype, txt="": {r["value"]: r for r in search_link(doctype=doctype, txt=txt, page_length=50)}
		svc = menu("Sunday School Service", "Primary")[t.a_primary]
		self.assertEqual((svc["label"], svc["description"]), ("Primary", church_a))
		cls = menu("Sunday School Class", "C1")[t.c1]
		self.assertEqual(cls["description"], f"Primary · {church_a}")
		stu = menu("Sunday School Student", f"{P}Student 1")[self.s(1)]
		self.assertEqual(stu["description"], f"C1 · {church_a}")
		for r in [svc, cls, stu]:
			self.assertNotIn(r["value"], r["description"])

	# ---- lesson leader ----

	def test_lesson_leader_rotation_takes_turns_and_only_supervisors_pick(self):
		a, b = self.servant_in(self.t.c2, "Leader A"), self.servant_in(self.t.c2, "Leader B")
		outsider = self.servant_in(self.t.c3, "Leader C")
		rot = frappe.get_doc({"doctype": "Lesson Leader Rotation", "class": self.t.c2,
							  "servants": [{"servant": a}, {"servant": outsider}]})
		self.assertRaises(frappe.ValidationError, rot.insert)  # C doesn't serve in C2
		rot.servants = []
		rot.extend("servants", [{"servant": a}, {"servant": b}])
		rot.insert()
		self.assertEqual([r["servant"] for r in rot.upcoming(3)], [a, b, a])
		leaders = [self.meeting(self.t.c2, f"2026-07-{d:02d}").lesson_leader for d in (4, 11, 18)]
		self.assertEqual(leaders, [a, b, a])

		self.as_user(self.t.servant1)  # a class servant of C1
		m = frappe.get_doc({"doctype": "Sunday School Meeting", "class": self.t.c1, "meeting_date": "2026-07-04",
							"lesson_leader": self.t.servant1_doc})
		self.assertRaises(frappe.PermissionError, m.insert)
		self.assertFalse(frappe.has_permission("Lesson Leader Rotation", "create",
											   frappe.get_doc({"doctype": "Lesson Leader Rotation", "class": self.t.c1})))

	# ---- configurable capabilities ----

	def test_capabilities_decide_who_edits_categories_competitions_and_achievements(self):
		category = frappe.get_doc({"doctype": "Point Category", "category_name": f"{P}Memorising", "service": self.t.a_primary})
		competition = frappe.get_doc({"doctype": "Class Competition", "title": f"{P}Cup", "service": self.t.a_primary,
									  "start_date": "2026-07-01", "end_date": "2026-07-31"})
		for user, allowed in ((self.t.servant1, False), (self.t.supervisor, True)):
			for doc in (category, competition):
				self.assertEqual(frappe.has_permission(doc.doctype, "create", doc, user=user), allowed, (user, doc.doctype))

		ach = frappe.get_doc({"doctype": "Achievement", "achievement_name": f"{P}Star"}).insert(ignore_if_duplicate=True)
		self.as_user(self.t.servant1)
		sa = frappe.get_doc({"doctype": "Student Achievement", "student": self.s(1), "achievement": ach.name,
							 "class": self.t.c1}).insert()
		self.assertEqual(sa.awarded_by, self.t.servant1)
		other = frappe.get_doc({"doctype": "Student Achievement", "student": self.s(2), "achievement": ach.name, "class": self.t.c1})
		self.assertRaises(frappe.ValidationError, other.insert)  # not a student of C1

	def test_point_category_names_are_unique_per_service(self):
		frappe.get_doc({"doctype": "Point Category", "category_name": f"{P}Hymns", "service": self.t.a_prep}).insert()
		dup = frappe.get_doc({"doctype": "Point Category", "category_name": f"{P}Hymns", "service": self.t.a_prep})
		self.assertRaises(frappe.ValidationError, dup.insert)

	# ---- competitions ----

	def test_competition_standings_within_one_service(self):
		frappe.get_doc({"doctype": "Class Points", "class": self.t.c2, "points": 7, "transaction_date": "2026-06-10"}).insert()
		frappe.get_doc({"doctype": "Class Points", "class": self.t.c2, "points": 50, "transaction_date": "2026-05-10"}).insert()
		self.as_user(self.t.supervisor)
		cmp = frappe.get_doc({"doctype": "Class Competition", "title": f"{P}June", "service": self.t.a_primary,
							  "start_date": "2026-06-01", "end_date": "2026-06-30", "status": "Active",
							  "classes": [{"class": self.t.c1}, {"class": self.t.c3}]})
		self.assertRaises(frappe.ValidationError, cmp.insert)  # C3 is in another service
		cmp.classes = []
		cmp.extend("classes", [{"class": self.t.c1}, {"class": self.t.c2}])
		cmp.insert()
		self.assertEqual(cmp.status, "Completed")  # June is over
		rows = cmp.get_standings()["rows"]
		self.assertEqual([(r["name"], r["score"], r["rank"]) for r in rows], [(self.t.c2, 7, 1), (self.t.c1, 0, 2)])

	def test_points_competition_counts_only_the_dates_and_drops_reversed_points(self):
		from coptic_sunday_school.communication.doctype.class_competition.class_competition import get_competitions

		cp = lambda klass, pts, day: frappe.get_doc({"doctype": "Class Points", "class": klass, "points": pts,
													 "transaction_date": day}).insert()
		cp(self.t.c1, 10, "2026-03-02"), cp(self.t.c1, 5, "2026-03-20")
		cp(self.t.c1, 50, "2026-02-27")  # before the competition
		cp(self.t.c1, 9, "2026-04-01")  # after it
		wrong = cp(self.t.c1, 20, "2026-03-05")
		wrong.reverse("Given by mistake")  # the reversal is dated today, after the competition: both drop out
		cp(self.t.c2, 15, "2026-03-31")
		self.as_user(self.t.supervisor)
		cmp = frappe.get_doc({"doctype": "Class Competition", "title": f"{P}March", "service": self.t.a_primary,
							  "start_date": "2026-03-01", "end_date": "2026-03-31"}).insert()
		classes = {r.get("class") for r in cmp.classes}  # left empty: every active class of the service
		self.assertTrue({self.t.c1, self.t.c2} <= classes)
		self.assertEqual(set(frappe.get_all("Sunday School Class", {"service": self.t.a_primary, "is_active": 1}, pluck="name")), classes)
		self.assertEqual(cmp.status, "Completed")
		cmp.set("classes", [{"class": self.t.c1}, {"class": self.t.c2}])
		cmp.save()
		rows = cmp.get_standings()["rows"]
		self.assertEqual([(r["name"], r["score"], r["rank"]) for r in rows], [(self.t.c1, 15, 1), (self.t.c2, 15, 1)])  # a tie
		cp(self.t.c2, 1, "2026-03-31")
		self.assertEqual([(r["name"], r["rank"]) for r in cmp.get_standings()["rows"]], [(self.t.c2, 1), (self.t.c1, 2)])
		# where a class stands shows on the class and on its students (Connections)
		mine = [c for c in get_competitions("Sunday School Class", self.t.c1) if c["name"] == cmp.name]
		self.assertEqual([(c["rank"], c["of"], c["score"]) for c in mine], [(2, 2, 15)])
		self.assertIn(cmp.name, [c["name"] for c in get_competitions("Sunday School Student", self.s(1))])
		self.assertIn(cmp.name, [c["name"] for c in get_competitions("Sunday School Servant", self.t.servant1_doc)])  # his class's
		self.assertIn(cmp.name, frappe.get_list("Class Competition", {"class": self.t.c1}, pluck="name"))  # the class's link count
		# status follows the dates; one class can't compete alone
		upcoming = frappe.get_doc({"doctype": "Class Competition", "title": f"{P}Next", "service": self.t.a_primary,
								   "start_date": add_days(today(), 3), "end_date": add_days(today(), 30),
								   "classes": [{"class": self.t.c1}, {"class": self.t.c2}]}).insert()
		self.assertEqual(upcoming.status, "Upcoming")
		alone = frappe.get_doc({"doctype": "Class Competition", "title": f"{P}Alone", "service": self.t.a_primary,
								"start_date": today(), "end_date": today(), "classes": [{"class": self.t.c1}]})
		self.assertRaises(frappe.ValidationError, alone.insert)
		# students see it only when Show to students is ticked
		frappe.set_user(self.t.students[1][1])
		self.assertIn(cmp.name, frappe.get_list("Class Competition", pluck="name"))
		frappe.set_user("Administrator")
		frappe.db.set_value("Class Competition", cmp.name, "show_to_students", 0)
		frappe.set_user(self.t.students[1][1])
		self.assertNotIn(cmp.name, frappe.get_list("Class Competition", pluck="name"))

	def test_follow_up_period_begins_as_each_meeting_ends(self):
		from coptic_sunday_school.tests.test_scope_permissions import _ins
		from coptic_sunday_school.utils import period_start

		svc = frappe.get_doc("Sunday School Service", self.t.a_prep)
		svc.set("meeting_days", [{"weekday": "Friday", "start_time": "10:00:00", "end_time": "12:00:00"}])
		svc.save(ignore_permissions=True)
		klass = _ins({"doctype": "Sunday School Class", "class_name": f"{P}Periods", "service": self.t.a_prep,
					  "grade": "Preparatory 1"}).name
		# Friday 2026-10-30: before the meeting ends it is still last Friday's period, after it a new one
		self.assertEqual(str(period_start("2026-10-30 11:59:00", klass)), "2026-10-23")
		self.assertEqual(str(period_start("2026-10-30 12:00:00", klass)), "2026-10-30")
		self.assertEqual(str(period_start("2026-11-05 20:00:00", klass)), "2026-10-30")  # Thursday
		self.assertEqual(str(period_start("2026-11-06 13:00:00", klass)), "2026-11-06")

	def test_follow_up_competition_ranks_the_servants(self):
		from coptic_sunday_school.follow_up.doctype.lesson_leader_rotation.lesson_leader_rotation import save_class_servants
		from coptic_sunday_school.tests.test_scope_permissions import _ins
		from coptic_sunday_school.utils import week_start

		klass = _ins({"doctype": "Sunday School Class", "class_name": f"{P}Followers", "service": self.t.a_prep,
					  "grade": "Preparatory 2"}).name
		a, b = self.servant_in(klass, "Follower A"), self.servant_in(klass, "Follower B")
		s1, s2 = (_ins({"doctype": "Sunday School Student", "full_name": f"{P}Followed {i}", "classes": [{"class": klass}]},
					   confirmed_not_duplicate=True).name for i in (1, 2))
		save_class_servants(klass, followups={a: [s1], b: [s2]})
		this_week = week_start(today())
		review = lambda servant, student, day: frappe.get_doc({"doctype": "Follow-up Review", "class": klass, "student": student,
															   "servant": servant, "review_date": f"{day} 10:00:00",
															   "review_notes": "ok"}).insert()
		review(a, s1, this_week), review(a, s1, add_days(this_week, -7)), review(b, s2, this_week)
		review(a, s1, add_days(this_week, 1))  # twice in a week counts once
		cmp = frappe.get_doc({"doctype": "Class Competition", "title": f"{P}Follow-up", "service": self.t.a_prep,
							  "metric": "Follow-up completion", "start_date": add_days(this_week, -7),
							  "end_date": add_days(this_week, 13), "classes": [{"class": klass}]}).insert()  # one class is enough
		m = cmp.get_standings()
		self.assertEqual(m["kind"], "Servant")
		self.assertEqual([(r["name"], r["score"], r["detail"], r["rank"]) for r in m["rows"]],
						 [(a, 100.0, "2/2", 1), (b, 50.0, "1/2", 2)])
