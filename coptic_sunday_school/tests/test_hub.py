"""The My class hub (hub.py) as the servant who uses it: every action writes the real records, under the same
rules as the forms. Uses the hierarchy of test_scope_permissions: servant1 is a Class Servant of C1 (and C4),
the supervisor is the Service Supervisor of A-Primary (C1, C2)."""

import frappe
from frappe import _
from frappe.tests import IntegrationTestCase
from frappe.utils import today

from coptic_sunday_school import hub, join_requests
from coptic_sunday_school.tests.test_scope_permissions import P, _ins, build_scope_fixtures, place, sol_profile


class TestHub(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()
		# a second student in C1, so points can go to several at once
		cls.s5 = _ins({"doctype": "Sunday School Student", "full_name": f"{P}Student 5", "classes": [{"class": cls.t.c1}],
					   "date_of_birth": "2015-03-01"}, confirmed_not_duplicate=True).name

	def tearDown(self):
		frappe.set_user("Administrator")

	def s(self, i):
		return self.t.students[i][0]

	def test_classes_header_and_scope(self):
		frappe.set_user(self.t.servant1)
		classes = {c["name"]: c for c in hub.get_classes()}
		self.assertTrue(classes[self.t.c1]["mine"] and classes[self.t.c4]["mine"])
		self.assertNotIn(self.t.c2, classes)
		c = hub.get_class(self.t.c1)
		self.assertTrue(c["can"]["record_attendance"] and c["can"]["award_points"])
		self.assertFalse(c["can"]["reverse_points"])  # a Class Supervisor's
		with self.assertRaises(frappe.PermissionError):
			hub.get_class(self.t.c2)

	def test_points_to_several_students_then_reverse(self):
		t = self.t
		frappe.set_user(t.servant1)
		self.assertEqual(hub.give_points(t.c1, [self.s(1), self.s5], 3, reason="Memorised the verse"), 2)
		m = hub.get_points(t.c1)
		points = {s["student"]: s["points"] for s in m["students"]}
		self.assertEqual((points[self.s(1)], points[self.s5]), (3, 3))
		self.assertEqual(len([r for r in m["recent"] if r.reason == "Memorised the verse"]), 2)
		with self.assertRaises(frappe.ValidationError):  # C1's weekly limit is 10
			hub.give_points(t.c1, [self.s(1)], 8)
		with self.assertRaises(frappe.PermissionError):  # not his class
			hub.give_points(t.c2, [self.s(2)], 1)
		entry = m["recent"][0].name
		with self.assertRaises(frappe.PermissionError):  # reversing is a supervisor's
			hub.reverse_points("Points Transaction", entry, "typo")
		frappe.set_user(t.supervisor)
		hub.reverse_points("Points Transaction", entry, "typo")
		self.assertTrue(frappe.db.get_value("Points Transaction", entry, "reversed_by"))
		hub.give_class_points(t.c1, 5, reason="Cleanest classroom")
		self.assertEqual(hub.get_points(t.c1)["class_points"], 5)

	def test_followup_mine_then_whole_class(self):
		t = self.t
		frappe.set_user(t.servant1)
		self.assertEqual(hub.get_followups(t.c1)["students"], [])  # nobody given to him yet
		frappe.set_user("Administrator")
		_ins({"doctype": "Follow-up Assignment", "class": t.c1, "student": self.s(1), "servant": t.servant1_doc})
		frappe.set_user(t.servant1)
		m = hub.get_followups(t.c1, everyone=1)  # not a supervisor: still only his own
		self.assertFalse(m["can_all"])
		self.assertEqual([s["student"] for s in m["students"]], [self.s(1)])
		self.assertFalse(m["students"][0]["done"])
		hub.record_followup(t.c1, self.s(1), "Called, he is well", contact_method="Phone Call")
		self.assertTrue(hub.get_followups(t.c1)["students"][0]["done"])
		self.assertEqual(hub.get_reviews(t.c1, self.s(1))[0].servant, t.servant1_doc)
		# the student sheet's follow-ups heatmap: this period followed up, by him
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import get_followup_activity
		done = [d for d in get_followup_activity(self.s(1)) if d[1] == 1]
		self.assertEqual(len(done), 1)
		self.assertEqual(done[0][2], [frappe.db.get_value("Sunday School Servant", t.servant1_doc, "full_name")])
		# باقى الفصل: the rest of the class, not in his list, whom he may follow up on his own
		rest = hub.get_followups(t.c1, scope="rest")
		self.assertNotIn(self.s(1), {s["student"] for s in rest["students"]})
		self.assertIn(self.s5, {s["student"] for s in rest["students"]})
		self.assertEqual(hub.get_followups(t.c1, scope="mine")["counts"]["mine"], 1)
		review = hub.record_followup(t.c1, self.s5, "Called him too", contact_method="WhatsApp")
		self.assertEqual(frappe.db.get_value("Follow-up Review", review, "servant"), t.servant1_doc)
		self.assertTrue(next(s for s in hub.get_followups(t.c1, scope="rest")["students"] if s["student"] == self.s5)["done"])
		with self.assertRaises(frappe.PermissionError):  # only under his own name
			hub.record_followup(t.c1, self.s5, "x", servant=frappe.db.get_value("Sunday School Servant", {"user": t.supervisor}))
		self.assertEqual(hub.get_followups(t.c1, scope="all")["scope"], "mine")  # the whole class is a supervisor's
		frappe.set_user(t.supervisor)
		everyone = hub.get_followups(t.c1, everyone=1)
		self.assertTrue(everyone["can_all"])
		self.assertLessEqual({self.s(1), self.s5}, {s["student"] for s in everyone["students"]})
		self.assertNotIn("student_condition", hub.get_reviews(t.c1, self.s5)[0])  # the field is gone

	def test_quick_add_student_checks_duplicates_and_scope(self):
		t = self.t
		frappe.set_user(t.servant1)
		r = hub.add_student(t.c1, first_name=f"{P}Student", second_name="5", third_name="Fixture", gender="Male", address="Here", no_email=1, date_of_birth="2015-03-01", mobile="01000000077")
		self.assertEqual([d["name"] for d in r["duplicates"]], [self.s5])
		r = hub.add_student(t.c1, first_name=f"{P}Student", second_name="5", third_name="Fixture", gender="Male", address="Here", no_email=1, date_of_birth="2015-03-01", mobile="01000000077", confirmed=1,
						  values=sol_profile(t))
		self.assertTrue(frappe.db.exists("Student Enrollment", {"student": r["name"], "class": t.c1, "status": "Active"}))
		self.assertIn(r["name"], {s["student"] for s in hub.get_students(t.c1)})
		hub.save_student(r["name"], {"father_name": "Abouna", "user": "Administrator", "notes": "Shy"})
		saved = hub.get_student(r["name"])
		self.assertEqual((saved["father_name"], saved["notes"]), ("Abouna", "Shy"))
		self.assertNotEqual(frappe.db.get_value("Sunday School Student", r["name"], "user"), "Administrator")
		with self.assertRaises(frappe.PermissionError):  # not his class
			hub.add_student(t.c2, first_name=f"{P}Elsewhere", second_name="A", third_name="B", gender="Male", address="Here", no_email=1, mobile="01000000078", confirmed=1)

	def test_quick_add_offers_to_merge_a_contact_already_in_use(self):
		t = self.t
		frappe.set_user(t.servant1)
		args = dict(first_name=f"{P}Shared", second_name="Mail", third_name="Kid", gender="Male", address="Here",
					email=t.servant1, mobile="01000000091", confirmed=1)
		r = hub.add_student(t.c1, **args)  # the servant's own e-mail: asked first, nothing saved
		who = r["contact_conflict"]["conflicts"][0]
		servant = frappe.db.get_value("Sunday School Servant", {"user": t.servant1}, ["first_name", "second_name"], as_dict=True)
		self.assertTrue(who["name"].startswith(servant.first_name))  # his first name, the rest masked, nothing else
		if servant.second_name:
			self.assertIn(f"{servant.second_name[0]}****", who["name"])
		self.assertEqual(set(who), {"name", "by"})
		# since 2026-11-18 a student can be merged into a servant's login (one login, a profile chosen at sign-in): offered,
		# nothing saved until he says so
		self.assertTrue(r["contact_conflict"]["can_merge"])
		self.assertFalse(r["contact_conflict"].get("notice"))
		self.assertFalse(frappe.db.exists("Sunday School Student", {"first_name": f"{P}Shared"}))

	def test_editing_to_a_contact_in_use_offers_to_merge(self):
		t = self.t
		frappe.set_user(t.servant1)
		r = hub.add_student(t.c1, first_name=f"{P}Own", second_name="Mail", third_name="Kid", gender="Male", address="Here",
							email=f"{P}own.mail.kid@example.com", mobile="01000000093", confirmed=1, values=sol_profile(t))
		own = frappe.db.get_value("Sunday School Student", r["name"], "user")
		self.assertEqual(own, f"{P}own.mail.kid@example.com")
		out = hub.save_student(r["name"], {"email": t.servant1})  # someone else's login: asked first, nothing saved
		self.assertTrue(out["contact_conflict"]["can_merge"])  # a servant's login: offered to merge (2026-11-18)
		self.assertFalse(out["contact_conflict"].get("notice"))
		self.assertEqual(frappe.db.get_value("Sunday School Student", r["name"], "user"), own)
		hub.save_student(r["name"], {"notes": "Quiet"})  # a later edit of anything else asks nothing
		frappe.set_user("Administrator")
		frappe.delete_doc("Sunday School Student", r["name"], force=True, ignore_permissions=True, flags={"ss_may_delete": True})
		frappe.delete_doc("User", own, force=True, ignore_permissions=True)

	def test_a_new_contact_takes_him_off_a_shared_login(self):
		t = self.t
		frappe.set_user(t.servant1)
		kid = dict(second_name="Split", third_name="Kid", gender="Male", address="Here", confirmed=1, values=sol_profile(t))
		a = hub.add_student(t.c1, first_name=f"{P}Elder", email=f"{P}split.home@example.com", mobile="01000000094", **kid)["name"]
		b = hub.add_student(t.c1, first_name=f"{P}Younger", email=f"{P}split.home@example.com", merge_into_login=1, **kid)["name"]
		shared = frappe.db.get_value("Sunday School Student", a, "user")
		self.assertEqual(frappe.db.get_value("Sunday School Student", b, "user"), shared)
		out = hub.save_student(b, {"email": f"{P}split.own@example.com"})  # asked first, nothing saved
		self.assertEqual(out["login_split"]["by"], ["email"])
		self.assertEqual(frappe.db.get_value("Sunday School Student", b, "user"), shared)
		hub.save_student(b, {"email": f"{P}split.own@example.com"}, split_login=1)
		self.assertEqual(frappe.db.get_value("Sunday School Student", b, "user"), f"{P}split.own@example.com")
		self.assertEqual(frappe.db.get_value("Sunday School Student", a, "user"), shared)  # the others keep it, as it was
		self.assertEqual(frappe.db.get_value("User", shared, "enabled"), 1)
		self.assertIn("SS Student", frappe.get_roles(shared))
		frappe.set_user("Administrator")
		for s in (a, b):
			frappe.delete_doc("Sunday School Student", s, force=True, ignore_permissions=True, flags={"ss_may_delete": True})
		for u in (shared, f"{P}split.own@example.com"):
			if frappe.db.exists("User", u):
				frappe.delete_doc("User", u, force=True, ignore_permissions=True)

	def test_announcements_are_a_service_supervisors(self):
		t = self.t
		frappe.set_user(t.servant1)  # a class servant neither sees the tab nor posts
		self.assertFalse(hub.get_class(t.c1)["can"]["publish_announcement"])
		with self.assertRaises(frappe.PermissionError):
			hub.get_announcements(t.c1)
		with self.assertRaises(frappe.PermissionError):
			hub.post_announcement(t.c1, "Trip", "Bring a hat", audience="Class")
		frappe.set_user(t.supervisor)
		self.assertTrue(hub.get_class(t.c1)["can"]["publish_announcement"])
		m = hub.get_announcements(t.c1)
		self.assertEqual([a["value"] for a in m["audiences"]], ["Class", "Service"])  # to his service, not the church
		name = hub.post_announcement(t.c1, "Trip", "Bring a hat\nand water", audience="Class")
		a = frappe.get_doc("Sunday School Announcement", name)
		self.assertEqual((a.docstatus, a.scope_name), (1, t.c1))
		self.assertEqual(a.body, "<p>Bring a hat</p><p>and water</p>")
		with self.assertRaises(frappe.PermissionError):
			hub.post_announcement(t.c1, "Church news", "x", audience="Church")
		frappe.set_user(t.servant1)
		with self.assertRaises(frappe.PermissionError):  # nor withdraws one
			hub.announcement_action(name, "withdraw")
		frappe.set_user(t.supervisor)
		self.assertEqual(hub.announcement_action(name, "withdraw"), 2)
		draft = hub.post_announcement(t.c1, "Later", "Soon", publish=0)
		self.assertEqual(hub.announcement_action(draft, "publish"), 1)

	def test_meeting_lesson_is_saved_by_the_rules(self):
		t = self.t
		frappe.set_user(t.servant1)
		m = frappe.get_doc({"doctype": "Sunday School Meeting", "class": t.c1, "meeting_date": today()})
		m.load_class_students()
		m.insert()
		hub.save_meeting(m.name, lesson_topic="The good shepherd", remarks="Rainy")
		self.assertEqual(frappe.db.get_value("Sunday School Meeting", m.name, "lesson_topic"), "The good shepherd")
		with self.assertRaises(frappe.PermissionError):  # choosing the leader is a supervisor's
			hub.save_meeting(m.name, lesson_topic="x", lesson_leader=t.servant1_doc)

	# ---- the flows added for the complete pages (2026-10-26) ----

	def test_followup_is_assigned_by_a_supervisor(self):
		t = self.t
		frappe.set_user(t.servant1)
		with self.assertRaises(frappe.PermissionError):
			hub.assign_followup(t.c1, self.s5, t.servant1_doc)
		frappe.set_user(t.supervisor)
		hub.assign_followup(t.c1, self.s5, t.servant1_doc)
		frappe.set_user(t.servant1)
		self.assertIn(self.s5, [s["student"] for s in hub.get_followups(t.c1)["students"]])
		frappe.set_user("Administrator")  # no servant profile: the review is his follow-up servant's
		review = hub.record_followup(t.c1, self.s5, "Visited him at home")
		self.assertEqual(frappe.db.get_value("Follow-up Review", review, "servant"), t.servant1_doc)
		frappe.set_user(t.supervisor)
		hub.assign_followup(t.c1, self.s5, None)  # nobody follows him up now
		frappe.set_user("Administrator")
		with self.assertRaises(frappe.ValidationError):  # then he must say who did it
			hub.record_followup(t.c1, self.s5, "Called")
		review = hub.record_followup(t.c1, self.s5, "Called", servant=t.servant1_doc)
		self.assertEqual(frappe.db.get_value("Follow-up Review", review, "servant"), t.servant1_doc)
		frappe.set_user(t.supervisor)
		self.assertFalse(frappe.db.exists("Follow-up Assignment", {"class": t.c1, "student": self.s5, "is_active": 1}))

	def test_late_and_excused_marks_are_saved_with_the_ticks(self):
		from unittest.mock import patch

		from coptic_sunday_school.attendance.doctype.sunday_school_meeting.sunday_school_meeting import SundaySchoolMeeting
		from coptic_sunday_school.attendance.page.take_attendance import take_attendance as ta

		t = self.t
		frappe.set_user(t.servant1)
		with patch.object(ta, "check_meeting_time"), patch.object(SundaySchoolMeeting, "is_over", return_value=False):
			m = ta.save(t.c1, "2026-08-22", None, "Students", frappe.as_json([self.s(1)]),
						frappe.as_json({self.s5: {"status": "Excused", "reason": "Travelling"}}))
		people = {p["name"]: p for p in m["people"]}
		self.assertEqual((people[self.s(1)]["status"], people[self.s5]["status"], people[self.s5]["reason"]),
						 ("Present", "Excused", "Travelling"))

	def test_class_report_counts_the_last_meeting_and_follow_up(self):
		from frappe.utils import add_days

		from coptic_sunday_school import class_report

		t = self.t
		for i, (day, marks) in enumerate(((add_days(today(), -14), ("Absent", "Present")), (add_days(today(), -7), ("Absent", "Late")))):
			_ins({"doctype": "Sunday School Meeting", "class": t.c1, "meeting_date": day, "status": "Submitted",
				  "start_time": f"0{i + 8}:00:00", "students": [{"student": self.s(1), "status": marks[0]},
																{"student": self.s5, "status": marks[1]}]})
		frappe.set_user(t.servant1)
		hub.record_followup(t.c1, self.s5, "Called", contact_method="WhatsApp")
		s = class_report.get_summary(t.c1)
		self.assertEqual(s["last"]["date"], str(add_days(today(), -7)))
		self.assertEqual((s["last"]["students"]["attended"], s["last"]["students"]["total"], s["last"]["students"]["late"]), (1, 2, 1))
		self.assertEqual([a["student"] for a in s["absent_twice"]], [self.s(1)])
		self.assertEqual(s["followup"]["done"], 1)
		self.assertEqual(s["followup"]["total"], s["students"])
		self.assertEqual([x["attended"] for x in s["trend"]], [1, 1])
		for report in set(class_report.REPORTS) - {"meeting"}:  # every page opens
			self.assertEqual(class_report.get_report(t.c1, report)["class"], t.c1)
		m = class_report.get_report(t.c1, "meeting", {"meeting": s["last"]["meeting"]})
		self.assertEqual({p["student"]: p["status"] for p in m["students"]}, {self.s(1): "Absent", self.s5: "Late"})
		self.assertTrue(m["prev"])
		self.assertIn("next_leader", s)
		# its links open in the app's pages (public/js/ss_ui.js)
		self.assertEqual(hub.page_route("Sunday School Meeting", s["last"]["meeting"]), ["class-report", t.c1, "meeting", s["last"]["meeting"]])
		self.assertEqual(hub.page_route("Follow-up Review", frappe.db.get_value("Follow-up Review", {"class": t.c1, "student": self.s5})), ["class-report", t.c1, "followups"])
		service = frappe.db.get_value("Sunday School Class", t.c1, "service")
		self.assertEqual(hub.page_route("Sunday School Service", service)[2], service)
		self.assertIsNone(hub.page_route("User", t.servant1))
		with self.assertRaises(frappe.ValidationError):  # another class's meeting
			class_report.get_report(t.c4, "meeting", {"meeting": s["last"]["meeting"]})
		visits = class_report.get_report(t.c1, "followups", {"period": "all"})
		self.assertEqual([r.student for r in visits["reviews"]], [self.s5])
		self.assertIn(self.s(1), {w["student"] for w in visits["waiting"]})
		with self.assertRaises(frappe.PermissionError):  # not his class
			class_report.get_summary(t.c2)

	def test_another_servants_email_and_data_are_not_for_a_class_servant(self):
		t = self.t
		mail = f"{P}colleague@example.com"
		other = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}Colleague Servant Two Three", "gender": "Male",
					  "mobile": "01000077701", "email": mail, "address": "Here"}).name
		place(other, "Class Servant", t.c1)
		frappe.set_user(t.supervisor)
		self.assertEqual(hub.get_servant(other)["email"], mail)  # a service supervisor manages him
		frappe.set_user(t.servant1)
		seen = hub.get_servant(other)
		self.assertNotIn("email", seen)
		self.assertFalse(seen["can_write"])
		with self.assertRaises(frappe.PermissionError):
			hub.save_servant(other, frappe.as_json({"area": "Elsewhere"}))
		self.assertIn("email", hub.get_servant(t.servant1_doc))  # his own e-mail he sees
		self.assertTrue(hub.get_servant(t.servant1_doc)["can_write"])  # and his own profile he controls
		hub.save_servant(t.servant1_doc, frappe.as_json({"area": "Mine"}))
		self.assertEqual(frappe.db.get_value("Sunday School Servant", t.servant1_doc, "area"), "Mine")
		student = frappe.get_all("Student Enrollment", {"class": t.c1, "status": "Active"}, pluck="student")[0]
		self.assertFalse(hub.get_student(student, t.c1)["can_open_servants"])  # who follows him up: information only
		frappe.set_user(t.supervisor)
		self.assertTrue(hub.get_student(student, t.c1)["can_open_servants"])

	def test_a_persons_sheet_has_his_forms_fields_connections_and_history(self):
		t = self.t
		frappe.set_user(t.servant1)
		seen = hub.get_student(self.s5, t.c1)
		self.assertLessEqual({"first_name", "date_of_birth", "father_mobile", "area", "school_or_college", "editable"}, set(seen))
		self.assertNotIn("full_name", seen["editable"])  # made from the names
		self.assertNotIn("classes", seen)  # a table: the enrollments show it
		hub.save_student(self.s5, frappe.as_json({"hobbies": "Football", "full_name": "Changed"}))
		hobbies, full_name = frappe.db.get_value("Sunday School Student", self.s5, ["hobbies", "full_name"])
		self.assertEqual(hobbies, "Football")
		self.assertNotEqual(full_name, "Changed")
		frappe.get_doc("Sunday School Student", self.s5).add_comment("Comment", "Plays football on Fridays")
		more = hub.get_profile_more("Sunday School Student", self.s5)
		self.assertLessEqual({_("Meetings"), _("Points"), _("Follow-up"), _("Follow-up visits")}, {g["label"] for g in more["connections"]})
		self.assertTrue(any("football on Fridays" in h["content"] for h in more["history"]))  # comments, in his Activity
		mine = hub.get_profile_more("Sunday School Servant", t.servant1_doc)
		assignments = next(g for g in mine["connections"] if g["label"] == _("Assignments"))
		self.assertIn(t.c1, [r["name"] for r in assignments["rows"]])
		with self.assertRaises(frappe.ValidationError):
			hub.get_profile_more("User", t.servant1)

	def test_servants_are_added_given_a_role_and_removed(self):
		t = self.t
		frappe.set_user(t.servant1)
		self.assertEqual(hub.get_servants(t.c1)["roles"], [])  # a class servant adds no one
		self.assertEqual(frappe.message_log, [])  # and gets no "not allowed" popup for it
		frappe.set_user(t.supervisor)
		m = hub.get_servants(t.c2)
		self.assertEqual(m["roles"], ["Class Servant", "Class Supervisor"])
		# an existing servant joins another class of the service
		sname = frappe.db.get_value("Sunday School Servant", t.servant1_doc, "full_name")
		frappe.db.set_value("Sunday School Servant", t.servant1_doc, {"mobile": "01000099001", "date_of_birth": "1990-05-05"})
		def find(**kw):
			try:
				r = hub.add_class_servant(t.c2, gender="Male", address="Here", no_email=1, **kw)
			except (frappe.PermissionError, frappe.MandatoryError):  # none found: it tried to make a new one
				return []
			return r.get("duplicates", [])  # none found: it made him (rolled back below)

		frappe.db.savepoint("ss_dupes")
		self.assertEqual(find(full_name=sname), [])  # a name alone finds no one
		frappe.db.rollback(save_point="ss_dupes")
		self.assertEqual(find(full_name=sname, mobile="01000099999"), [])  # a wrong mobile and no date
		frappe.db.rollback(save_point="ss_dupes")
		self.assertEqual(find(full_name="Someone Else Entirely", mobile="01000099001"), [])  # another name
		frappe.db.rollback(save_point="ss_dupes")
		self.assertEqual(find(full_name="Fixture", mobile="01000099001"), [])  # one word is not enough
		frappe.db.rollback(save_point="ss_dupes")
		one = find(full_name=sname, mobile="+20 100 009 9001", date_of_birth="1999-01-01")  # mobile right, date wrong: found
		self.assertEqual([(m["name"], m["full_name"]) for m in one], [(t.servant1_doc, sname)])
		self.assertIn("image", one[0])
		typo = sname.replace("Fixture", "Fixtrue")
		self.assertEqual([m["name"] for m in find(full_name=typo, date_of_birth="1990-05-05", mobile="01000011111")], [t.servant1_doc])  # date right, mobile wrong
		frappe.db.set_value("Sunday School Servant", t.servant1_doc, "father_mobile", "01000077777")
		self.assertEqual([m["name"] for m in find(full_name=sname, mobile="01000077777")], [t.servant1_doc])  # any of his phones
		asked = hub.add_class_servant(t.c2, "Class Servant", servant=t.servant1_doc)
		if asked.get("pending"):  # he serves in another service too: that service's supervisor approves (test_join_requests.py)
			me = frappe.session.user
			frappe.set_user("Administrator")
			for r in frappe.get_all("Servant Join Request", {"servant": t.servant1_doc, "status": "Pending"}, pluck="name"):
				join_requests.decide(r, 1)
			frappe.set_user(me)
		self.assertIn(t.servant1_doc, [s["servant"] for s in hub.get_servants(t.c2)["servants"]])

		hub.set_servant_role(t.c2, t.servant1_doc, "Class Supervisor")
		roles = {s["servant"]: [r["role"] for r in s["roles"]] for s in hub.get_servants(t.c2)["servants"]}
		self.assertEqual(roles[t.servant1_doc], ["Class Supervisor"])
		hub.end_class_servant(t.c2, t.servant1_doc)
		self.assertNotIn(t.servant1_doc, [s["servant"] for s in hub.get_servants(t.c2)["servants"]])
		self.assertIn(t.servant1_doc, [s["servant"] for s in hub.get_servants(t.c1)["servants"]])  # his other class stays
		# a new one: possible duplicates first
		self.assertTrue(hub.add_class_servant(t.c2, full_name=f"{P}servant1 Test Fixture", mobile="01000099001")["duplicates"])
		if m["can_create"]:
			new = hub.add_class_servant(t.c2, first_name=f"{P}New", second_name="servant", third_name="Here", gender="Male", address="Here", no_email=1,
									 mobile="01000099002", confirmed=1)["name"]
			self.assertIn(new, [s["servant"] for s in hub.get_servants(t.c2)["servants"]])
			self.assertTrue(hub.get_servant(new)["mobile"].endswith("1000099002"))  # saved as +20…

	def test_students_join_and_the_class_moves(self):
		t = self.t
		frappe.set_user(t.servant1)
		with self.assertRaises(frappe.PermissionError):
			hub.get_class_move(t.c1)
		frappe.set_user(t.supervisor)
		sname = frappe.db.get_value("Sunday School Student", self.s(2), "full_name")
		frappe.db.set_value("Sunday School Student", self.s(2), "date_of_birth", "2014-02-02")
		found = hub.add_student(t.c1, full_name=sname, gender="Male", date_of_birth="2014-02-02", mobile="01000055555")["duplicates"]
		self.assertEqual([m["name"] for m in found], [self.s(2)])  # his date is right, the mobile is not
		hub.enroll_student(t.c1, self.s(2))
		self.assertIn(self.s(2), [s["student"] for s in hub.get_students(t.c1)])
		self.assertNotIn(self.s(2), [s["student"] for s in hub.get_students(t.c2)])
		self.assertEqual(frappe.db.get_value("Student Enrollment", {"student": self.s(2), "class": t.c2}, "status"), "Transferred")
		with self.assertRaises(frappe.ValidationError):
			hub.enroll_student(t.c1, self.s(2))
		move = hub.get_class_move(t.c1)
		self.assertLessEqual({self.s(1), self.s5}, {s["student"] for s in move["students"]})
		self.assertEqual(hub.move_class(t.c1, t.c2, frappe.as_json([self.s5])), 1)
		self.assertNotIn(self.s5, [s["student"] for s in hub.get_students(t.c1)])
		self.assertIn(self.s5, [s["student"] for s in hub.get_students(t.c2)])

	def test_a_found_student_outside_the_scope_can_be_added(self):
		t = self.t
		frappe.db.savepoint("ss_found")
		frappe.set_user(t.supervisor)
		self.assertFalse(frappe.has_permission("Sunday School Student", "read", self.s(4)))  # another church
		with self.assertRaises(frappe.PermissionError):  # not found first: no way in by his ID
			hub.enroll_student(t.c1, self.s(4))
		sname = frappe.db.get_value("Sunday School Student", self.s(4), "full_name")
		frappe.db.set_value("Sunday School Student", self.s(4), "mobile", "01000088004")
		found = hub.add_student(t.c1, full_name=sname, gender="Male", mobile="01000088004")["duplicates"]
		self.assertEqual([m["name"] for m in found], [self.s(4)])
		hub.enroll_student(t.c1, self.s(4))
		self.assertIn(self.s(4), [s["student"] for s in hub.get_students(t.c1)])
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="ss_found")

	def test_servants_are_added_by_role_below_his_own(self):
		t = self.t
		service = frappe.db.get_value("Sunday School Class", t.c1, "service")
		frappe.set_user(t.servant1)  # a class servant adds nobody
		self.assertEqual(hub.get_servant_places()["roles"], [])
		frappe.set_user(t.supervisor)  # a service supervisor
		from coptic_sunday_school import directory

		self.assertTrue(directory.search("Servants")["can_add"])  # the + shows on the Servants tab
		offered = {r["role"]: r for r in hub.get_servant_places()["roles"]}
		self.assertEqual(set(offered), {"Class Servant", "Class Supervisor"})  # below his own: never a peer or higher
		self.assertIn(t.c1, [x["name"] for x in offered["Class Servant"]["places"]])
		with self.assertRaises(frappe.PermissionError):  # his own level
			hub.add_servant_at("Service Supervisor", service, servant=t.servant1_doc)
		with self.assertRaises(frappe.ValidationError):  # a class goes through add_class_servant
			hub.add_servant_at("Class Servant", t.c1, servant=t.servant1_doc)
		frappe.set_user("Administrator")
		frappe.db.savepoint("ss_above")
		new = hub.add_servant_at("Service Supervisor", service, first_name=f"{P}Above", second_name="Class", third_name="Servant",
								 gender="Male", address="Here", no_email=1, mobile="01000066001", confirmed=1)["name"]
		roles = {(a.assignment_role) for a in frappe.get_all("Servant Assignment", {"servant": new, "status": "Active"}, ["assignment_role"])}
		self.assertEqual(roles, {"Church Servant", "Service Servant", "Service Supervisor"})  # the memberships come with the role
		frappe.db.rollback(save_point="ss_above")

	def test_a_class_supervisor_adds_class_servants_to_his_class_only(self):
		from coptic_sunday_school.tests.test_scope_permissions import _user

		t = self.t
		frappe.db.savepoint("ss_cs")
		user = _user("selfdel-classsup")
		doc = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}classsup Test", "user": user}).name
		place(doc, "Class Supervisor", t.c1)
		frappe.set_user(user)
		offered = {r["role"]: r for r in hub.get_servant_places()["roles"]}
		self.assertEqual(set(offered), {"Class Servant"})  # not his own role, not higher
		self.assertEqual([x["name"] for x in offered["Class Servant"]["places"]], [t.c1])  # his class only
		new = hub.add_class_servant(t.c1, "Class Servant", first_name=f"{P}Brand", second_name="New", third_name="Servant", gender="Male",
									address="Here", no_email=1, mobile="01000066002", confirmed=1)["name"]
		self.assertTrue(frappe.db.exists("Servant Assignment", {"servant": new, "class": t.c1, "assignment_role": "Class Servant"}))
		with self.assertRaises(frappe.PermissionError):  # a peer
			hub.add_class_servant(t.c1, "Class Supervisor", servant=t.servant1_doc)
		with self.assertRaises(frappe.PermissionError):  # another class
			hub.add_class_servant(t.c3, "Class Servant", servant=t.servant1_doc)
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="ss_cs")

	def test_people_page_searches_in_scope(self):
		from coptic_sunday_school import directory

		t = self.t
		frappe.set_user(t.supervisor)
		found = {p.name for p in directory.search("Students", txt=f"{P}Student")["people"]}
		self.assertLessEqual({self.s(1), self.s(2)}, found)
		self.assertNotIn(self.s(4), found)  # another church
		in_c1 = directory.search("Students", place_type="class", place=t.c1)["people"]
		self.assertTrue(in_c1 and all(any(c["name"] == t.c1 for c in p.classes) for p in in_c1))
		servants = {p.name for p in directory.search("Servants", txt=f"{P}servant1")["people"]}
		self.assertIn(t.servant1_doc, servants)

	def test_my_class_opens_a_whole_service_or_church_for_those_over_it(self):
		from coptic_sunday_school import scope_report

		t = self.t
		frappe.set_user(t.servant1)  # a class servant: no service or church view
		self.assertEqual(scope_report.get_places(), {"churches": [], "services": []})
		with self.assertRaises(frappe.PermissionError):
			scope_report.get_scope_summary("Service", t.a_primary)
		frappe.set_user(t.supervisor)  # his service, all its classes
		places = scope_report.get_places()
		self.assertEqual(([p["name"] for p in places["services"]], places["churches"]), ([t.a_primary], []))
		s = scope_report.get_scope_summary("Service", t.a_primary)
		self.assertEqual({r["class"] for r in s["classes"]}, {t.c1, t.c2})
		self.assertEqual(s["totals"]["students"], sum(r["students"] for r in s["classes"]))
		self.assertIn(t.servant1_doc, {x["servant"] for x in s["servants"]})
		with self.assertRaises(frappe.PermissionError):  # another service of his church
			scope_report.get_scope_summary("Service", t.a_prep)
		with self.assertRaises(frappe.PermissionError):
			scope_report.get_scope_summary("Church", t.ch_a)
		frappe.set_user(t.church_a)  # his church: each service, every class, and each service on its own
		places = scope_report.get_places()
		self.assertEqual([p["name"] for p in places["churches"]], [t.ch_a])
		self.assertEqual({p["name"] for p in places["services"]}, {t.a_primary, t.a_prep})
		c = scope_report.get_scope_summary("Church", t.ch_a)
		self.assertEqual({r["service"] for r in c["services"]}, {t.a_primary, t.a_prep})
		self.assertEqual({r["class"] for r in c["classes"]}, {t.c1, t.c2, t.c3})
		self.assertEqual(sum(r["students"] for r in c["services"]), c["totals"]["students"])
		with self.assertRaises(frappe.PermissionError):
			scope_report.get_scope_summary("Church", t.ch_b)

	def test_home_widgets_load_for_a_class_a_service_and_a_church(self):
		from coptic_sunday_school import home_widgets, ledger

		t = self.t
		keys = list(home_widgets.WIDGETS) + ["not a widget"]
		a = _ins({"doctype": "Follow-up Assignment", "class": t.c1, "student": self.s5, "servant": t.servant1_doc})
		self.addCleanup(lambda: frappe.db.delete("Follow-up Assignment", {"name": a.name}))
		given = ledger.award(self.s5, t.c1, 7, ignore_permissions=True)
		self.addCleanup(lambda: frappe.db.delete("Points Transaction", {"name": given.name}))  # the points tests count his
		frappe.set_user(t.servant1)
		w = home_widgets.get_widgets("Class", t.c1, frappe.as_json(keys))
		self.assertEqual(set(w), set(home_widgets.WIDGETS))
		done = {s["student"]: s["done"] for s in hub.get_followups(t.c1)["students"]}  # as his Follow-up tab has them
		self.assertEqual({s["student"] for s in w["my_followups"]["students"]}, {k for k, v in done.items() if not v})
		self.assertEqual(w["my_followups"]["total"], len(done))
		self.assertIn(self.s5, [s["student"] for s in w["top_students"]["students"]])
		self.assertIn(self.s5, [s["student"] for s in w["no_phone"]["students"]])  # he has no number at all
		self.assertEqual(set(w["month"]), {"this", "last"})
		self.assertIn(self.s5, [s["student"] for s in home_widgets.get_student_choices("Class", t.c1)])
		one = home_widgets.get_widgets("Class", t.c1, [f"student:{self.s5}", "student:not in the class"])
		self.assertEqual((one[f"student:{self.s5}"]["class"], one[f"student:{self.s5}"]["points"] >= 7), (t.c1, True))
		self.assertIsNone(one["student:not in the class"])
		chosen = home_widgets.get_widgets("Class", t.c1, ["absent:1", "absent:99", "top_students:7"])
		self.assertEqual((chosen["absent:1"]["meetings"], chosen["absent:99"]["meetings"]), (1, 8))  # 1 to 8 meetings
		self.assertIn(self.s5, [s["student"] for s in chosen["top_students:7"]["students"]])  # given today
		born = frappe.db.get_value("Sunday School Student", self.s5, "date_of_birth")
		self.addCleanup(lambda: frappe.db.set_value("Sunday School Student", self.s5, "date_of_birth", born))
		frappe.db.set_value("Sunday School Student", self.s5, "date_of_birth", frappe.utils.add_days(frappe.utils.add_years(frappe.utils.today(), -10), -3))
		days = home_widgets.get_widgets("Class", t.c1, ["birthdays:prev7", "birthdays:next7"])
		self.assertEqual([(b["in_days"], b["age"]) for b in days["birthdays:prev7"]["birthdays"] if b["student"] == self.s5], [(-3, 10)])
		self.assertNotIn(self.s5, [b["student"] for b in days["birthdays:next7"]["birthdays"]])
		for level, name in (("Class", t.c2), ("Service", t.a_primary), ("Church", t.ch_a)):
			with self.assertRaises(frappe.PermissionError):  # not his
				home_widgets.get_widgets(level, name, keys)
		frappe.set_user(t.supervisor)
		w = home_widgets.get_widgets("Service", t.a_primary, keys)
		self.assertIn(self.s5, [s["student"] for s in w["top_students"]["students"]])
		self.assertEqual(w["lesson_rota"], {"turns": []})
		with self.assertRaises(frappe.PermissionError):
			home_widgets.get_widgets("Church", t.ch_a, keys)
		frappe.set_user(t.church_a)
		self.assertIn(self.s5, [s["student"] for s in home_widgets.get_widgets("Church", t.ch_a, keys)["top_students"]["students"]])
		with self.assertRaises(frappe.PermissionError):
			home_widgets.get_widgets("Church", t.ch_b, keys)

	def test_a_student_signs_in_to_his_own_page(self):
		from coptic_sunday_school.student_page import page_data

		t = self.t
		self.assertIsNone(page_data(t.servant1))  # a servant has no student page
		self.assertEqual(frappe.get_hooks("role_home_page").get("SS Student"), ["student"])
		from coptic_sunday_school.tests.test_scope_permissions import _user

		page_user = _user("page", roles=("SS Student",))  # the role is what makes him a student to the app
		frappe.db.set_value("Sunday School Student", self.s5, "user", page_user)
		d = page_data(f"{P}page@example.com")
		self.assertEqual(d["student"].name, self.s5)
		self.assertNotIn("confession_father", d["student"])  # the servants' fields stay theirs
		self.assertEqual([c.name for c in d["classes"]], [t.c1])  # like My class: one class at a time
		self.assertEqual(d["current"].name, t.c1)
		self.assertIn(frappe.db.get_value("Sunday School Servant", t.servant1_doc, "full_name"), [s["full_name"] for s in d["servants"]])
		self.assertIn("months", d["attendance"])
		self.assertEqual(page_data(f"{P}page@example.com", klass=t.c4)["current"].name, t.c1)  # not his class: his own

	def test_a_students_account_page_has_his_language_and_no_desk(self):
		from frappe.website.serve import get_response_content

		stu, me = self.t.students[1]
		frappe.set_user(me)
		try:
			html = get_response_content("me")
		finally:
			frappe.set_user("Administrator")
		self.assertIn('data-lang="en"', html)
		self.assertIn('data-lang="ar"', html)
		self.assertIn('href="/student"', html)
		for gone in ("/third_party_apps", 'href="/desk"', "/update-profile/"):
			self.assertNotIn(gone, html)

	def test_a_students_own_edits_wait_for_his_class_servant(self):
		from coptic_sunday_school import student_page

		t = self.t
		stu, me = t.students[1]  # in C1, with his own login
		frappe.set_user(me)
		with self.assertRaises(frappe.ValidationError):  # nothing changed
			student_page.request_change({"hobbies": frappe.db.get_value("Sunday School Student", stu, "hobbies")})
		p = student_page.request_change({"hobbies": "Chess", "first_name": "Not his to change"})
		self.assertEqual([(c["field"], c["new"]) for c in p["changes"]], [("hobbies", "Chess")])
		self.assertNotEqual(frappe.db.get_value("Sunday School Student", stu, "hobbies"), "Chess")  # not yet
		form = {f["field"]: f["value"] for f in student_page.page_data(me)["editable"]}
		self.assertEqual(form["hobbies"], "Chess")  # the form shows what he asked for
		with self.assertRaises(frappe.PermissionError):  # not his own approval
			student_page.review_profile_change(p["name"], 1)
		frappe.set_user(t.servant1)  # his class's servant
		self.assertEqual([w["student"] for w in student_page.get_profile_changes(t.c1)], [stu])
		self.assertEqual(student_page.review_profile_change(p["name"], 1), "Approved")
		self.assertEqual(frappe.db.get_value("Sunday School Student", stu, "hobbies"), "Chess")
		self.assertEqual(student_page.get_profile_changes(t.c1), [])
		frappe.set_user(me)  # asked again, then rejected: his profile stays
		p = student_page.request_change({"hobbies": "Swimming"})
		frappe.set_user(t.supervisor)
		self.assertEqual(student_page.review_profile_change(p["name"], 0, "Ask in class"), "Rejected")
		self.assertEqual(frappe.db.get_value("Sunday School Student", stu, "hobbies"), "Chess")
