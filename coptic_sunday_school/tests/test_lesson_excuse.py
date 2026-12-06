"""Excuse from leading the next meeting (follow_up/.../lesson_leader_excuse.py): the next servants are asked in turn, or
all at once in the last two days, and the first to accept leads."""

from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, getdate, now_datetime, today

from coptic_sunday_school.follow_up import lesson_prep
from coptic_sunday_school.follow_up.doctype.lesson_leader_excuse import lesson_leader_excuse as ex
from coptic_sunday_school.follow_up.doctype.lesson_leader_rotation import lesson_leader_rotation as rota
from coptic_sunday_school.permissions import clear_scope_cache
from coptic_sunday_school.tests.test_scope_permissions import P, _ins, _user, build_scope_fixtures, place


class TestLessonExcuse(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()
		cls.sv = []  # four servants of C1 with a login each, and its supervisor
		for i in range(4):
			user = _user(f"lx{i}")
			s = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}lx{i}", "user": user}).name
			place(s, "Class Servant", cls.t.c1)
			cls.sv.append((s, user))
		cls.sup_user = _user("lxsup")
		sup = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}lxsup", "user": cls.sup_user}).name
		place(sup, "Class Supervisor", cls.t.c1)
		clear_scope_cache()

	def setUp(self):
		frappe.set_user("Administrator")
		rota.save_order(self.t.c1, [s for s, u in self.sv])
		self.days = 5
		self.patches = [patch.object(rota, "_upcoming_meetings", side_effect=lambda k, n: [(getdate(today()) + timedelta(days=self.days), None)]),
						patch.object(ex, "_starts", side_effect=lambda d: __import__("datetime").datetime.combine(getdate(d.meeting_date), __import__("datetime").time(10)))]
		for p in self.patches:
			p.start()

	def tearDown(self):
		for p in self.patches:
			p.stop()
		frappe.set_user("Administrator")
		frappe.db.delete("Lesson Leader Excuse")
		frappe.db.delete("Lesson Preparation", {"class": self.t.c1})
		frappe.db.delete("SS Notification", {"user": ["in", [u for s, u in self.sv] + [self.sup_user]]})

	def me(self, i):
		frappe.set_user(self.sv[i][1])

	def as_(self, servant):
		frappe.set_user(ex._user_of(servant))

	def states(self, name):
		return [a.state for a in frappe.get_doc(ex.DOCTYPE, name).asks]

	def note(self, i):
		return frappe.get_all("SS Notification", {"user": self.sv[i][1], "ref_doctype": ex.DOCTYPE}, ["name", "body"])

	def excuse(self):
		self.me(0)
		ex.excuse(self.t.c1)
		frappe.set_user("Administrator")
		self.order = rota._order(self.t.c1)  # the four, then the class's other servants
		return frappe.db.get_value(ex.DOCTYPE, {"class": self.t.c1, "status": "Asking"})

	def sup_notes(self):
		return len(frappe.get_all("SS Notification", {"user": self.sup_user, "ref_doctype": ex.DOCTYPE}))

	def test_only_the_one_whose_turn_it_is_may_excuse_and_not_on_the_day(self):
		self.me(1)
		with self.assertRaises(frappe.ValidationError):
			ex.excuse(self.t.c1)
		self.days = 0
		self.me(0)
		with self.assertRaises(frappe.ValidationError):
			ex.excuse(self.t.c1)

	def test_far_from_the_meeting_one_is_asked_at_a_time_and_the_supervisor_is_told(self):
		name = self.excuse()
		n = len(self.order) - 1
		self.assertEqual(self.states(name), ["Asked"] + ["Waiting"] * (n - 1))
		self.assertEqual(len(self.note(1)), 1)
		self.assertEqual(self.note(2), [])
		self.assertEqual(self.sup_notes(), 1)
		# an hour later the next is asked too, and the first can still accept
		frappe.db.set_value("Lesson Leader Excuse Ask", {"parent": name, "servant": self.sv[1][0]}, "asked_at", add_to_date(now_datetime(), hours=-2))
		ex.advance(name)
		self.assertEqual(self.states(name), ["Asked", "Asked"] + ["Waiting"] * (n - 2))
		self.me(1)
		ex.respond(name, 1)
		frappe.set_user("Administrator")
		self.assertEqual(frappe.get_doc(ex.DOCTYPE, name).taken_by, self.sv[1][0])

	def test_a_refusal_asks_the_next_at_once_and_the_taker_goes_first_the_excused_second(self):
		name = self.excuse()
		n = len(self.order) - 1
		self.me(1)
		ex.respond(name, 0)
		self.assertEqual(self.states(name), ["Refused", "Asked"] + ["Waiting"] * (n - 2))
		self.me(2)
		ex.respond(name, 1)
		frappe.set_user("Administrator")
		doc = frappe.get_doc(ex.DOCTYPE, name)
		self.assertEqual((doc.status, doc.taken_by), ("Taken", self.sv[2][0]))
		first, gone = self.sv[2][0], self.sv[0][0]
		self.assertEqual(rota._order(self.t.c1), [first, gone] + [s for s in self.order if s not in (first, gone)])
		self.assertEqual(rota.next_turn(self.t.c1)["leader"], first)
		self.assertEqual(len(self.note(1)), 1)  # the refuser's request now says so
		self.assertEqual(self.note(3), [])  # one never asked got nothing

	def test_in_the_last_two_days_everyone_is_asked_at_once_and_the_first_to_accept_leads(self):
		self.days = 2
		name = self.excuse()
		n = len(self.order) - 1
		self.assertEqual(self.states(name), ["Asked"] * n)
		self.me(3)
		ex.respond(name, 1)
		self.me(1)
		with self.assertRaises(frappe.ValidationError):
			ex.respond(name, 1)
		frappe.set_user("Administrator")
		self.assertEqual(self.states(name), ["Closed", "Closed", "Accepted"] + ["Closed"] * (n - 3))

	def test_undo_while_asking_and_after_it_was_taken_he_leads_again_and_the_others_are_told(self):
		name = self.excuse()
		self.me(0)
		self.assertTrue(ex.get_state(self.t.c1)["can_undo"])
		self.me(1)
		with self.assertRaises(frappe.ValidationError):
			ex.undo(self.t.c1)
		self.me(0)
		ex.undo(self.t.c1)
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value(ex.DOCTYPE, name, "status"), "Undone")
		self.assertEqual(len(self.note(1)), 1)  # the asked servant is told
		self.assertEqual(rota.next_turn(self.t.c1)["leader"], self.sv[0][0])
		# the same, after somebody took it
		name = self.excuse()
		self.me(1)
		ex.respond(name, 1)
		frappe.set_user("Administrator")
		self.assertEqual(rota.next_turn(self.t.c1)["leader"], self.sv[1][0])
		self.me(0)
		ex.undo(self.t.c1)
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value(ex.DOCTYPE, name, "status"), "Undone")
		self.assertEqual(rota._order(self.t.c1), self.order)
		self.assertEqual(rota.next_turn(self.t.c1)["leader"], self.sv[0][0])
		self.days = 0
		self.me(0)
		with self.assertRaises(frappe.ValidationError):
			ex.undo(self.t.c1)

	def notes0(self):
		return frappe.get_all("SS Notification", {"user": self.sv[0][1], "ref_doctype": "Lesson Preparation"}, "body")

	def at(self, hour):
		from datetime import datetime, time
		return patch.object(lesson_prep, "now_datetime", return_value=datetime.combine(getdate(today()), time(hour)))

	def test_the_leader_is_told_when_assigned_then_every_day_at_nine_until_he_snoozes_or_stops(self):
		frappe.db.delete("Lesson Preparation", {"class": self.t.c1})
		with self.at(15):
			lesson_prep.remind()
			lesson_prep.remind()
		self.assertEqual(len(self.notes0()), 1)  # told once when assigned
		with self.at(21):
			lesson_prep.remind()
			lesson_prep.remind()
		self.assertEqual(len(self.notes0()), 2)  # and once at 9 pm that day
		name = frappe.db.get_value("Lesson Preparation", {"class": self.t.c1, "servant": self.sv[0][0]})
		frappe.db.set_value("Lesson Preparation", name, "last_reminded", add_to_date(today(), days=-1))
		self.me(0)
		lesson_prep.snooze(name)
		frappe.set_user("Administrator")
		with self.at(21):
			lesson_prep.remind()
		self.assertEqual(len(self.notes0()), 2)  # snoozed for two days
		frappe.db.set_value("Lesson Preparation", name, "snooze_until", None)
		self.me(0)
		lesson_prep.stop_reminders(name)
		frappe.set_user("Administrator")
		with self.at(21):
			lesson_prep.remind()
		self.assertEqual(len(self.notes0()), 2)  # stopped

	def test_when_both_are_done_only_the_day_before_gets_a_reminder_and_ticks_can_be_undone(self):
		frappe.db.delete("Lesson Preparation", {"class": self.t.c1})
		with self.at(15):
			lesson_prep.remind()
		self.me(0)
		lesson_prep.set_prepared(self.t.c1, "lesson")
		lesson_prep.set_prepared(self.t.c1, "aid", "poster")
		lesson_prep.unset_prepared(self.t.c1, "aid")
		self.assertFalse(lesson_prep.get_prep(self.t.c1)["aid_prepared"])
		lesson_prep.set_prepared(self.t.c1, "aid", "poster")
		frappe.set_user("Administrator")
		before = len(self.notes0())
		with self.at(21):
			lesson_prep.remind()  # five days before: nothing
		self.assertEqual(len(self.notes0()), before)
		name = frappe.db.get_value("Lesson Preparation", {"class": self.t.c1, "servant": self.sv[0][0]})
		frappe.db.set_value("Lesson Preparation", name, "meeting_date", add_to_date(today(), days=1))
		self.days = 1
		with self.at(21):
			lesson_prep.remind()
		self.assertEqual(len(self.notes0()), before + 1)

	def test_when_everyone_refuses_the_supervisor_is_told_and_the_order_stays(self):
		name = self.excuse()
		others = self.order[1:]
		for s in others:
			self.as_(s)
			ex.respond(name, 0)
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value(ex.DOCTYPE, name, "status"), "Nobody")
		self.assertEqual(rota._order(self.t.c1), self.order)
		self.assertEqual(self.sup_notes(), 1 + len(others) + 1 + 1)  # the excuse, each refusal, "nobody", and his own ask (he is asked too)

	def test_the_leader_ticks_the_lesson_and_the_visual_aid_and_both_supervisors_are_told(self):
		self.me(1)
		with self.assertRaises(frappe.ValidationError):  # not his turn
			lesson_prep.set_prepared(self.t.c1, "lesson")
		self.me(0)
		with self.assertRaises(frappe.ValidationError):  # the aid must say what it is
			lesson_prep.set_prepared(self.t.c1, "aid", " ")
		p = lesson_prep.set_prepared(self.t.c1, "lesson")
		self.assertEqual((p["prepared"], p["aid_prepared"]), (1, 0))
		p = lesson_prep.set_prepared(self.t.c1, "aid", "A map of the journey")
		self.assertEqual((p["prepared"], p["aid_prepared"], p["aid"]), (1, 1, "A map of the journey"))
		lesson_prep.set_prepared(self.t.c1, "lesson")  # again: nothing more is sent
		frappe.set_user("Administrator")
		for user in (self.sup_user, self.t.supervisor):  # the class's supervisor and its service's
			notes = frappe.get_all("SS Notification", {"user": user, "ref_doctype": lesson_prep.DOCTYPE}, "body")
			self.assertEqual(len(notes), 2, user)
		frappe.db.delete("SS Notification", {"ref_doctype": lesson_prep.DOCTYPE})
		frappe.db.delete(lesson_prep.DOCTYPE)
