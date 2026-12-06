"""Arrange a visit (follow_up/visit_plan.py): one open plan per student, the class told, joining, withdrawing, the planner's
change and cancel, the reminder, and a done visit saving a follow-up. Servant1 and servant2 are Class Servants of C1; a
student has no part in it."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from coptic_sunday_school.follow_up import visit_plan as vp
from coptic_sunday_school.tests.test_scope_permissions import P, _ins, _user, build_scope_fixtures, clear_scope_cache, place


class TestVisitPlan(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()
		cls.user2 = _user("servant2")
		cls.servant2 = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}servant2", "user": cls.user2}).name
		place(cls.servant2, "Class Servant", cls.t.c1)
		clear_scope_cache()

	def tearDown(self):
		frappe.set_user("Administrator")
		for name in frappe.get_all("Visit Plan", {"class": self.t.c1}, pluck="name"):  # each test starts with no plans
			frappe.delete_doc("Visit Plan", name, force=True, ignore_permissions=True)

	def student(self):
		return self.t.students[1][0]

	def soon(self, days=2, hour=17):
		return add_to_date(now_datetime(), days=days).replace(hour=hour, minute=0, second=0, microsecond=0)

	def told(self, user, plan):
		return frappe.get_all("SS Notification", {"user": user, "ref_doctype": "Visit Plan", "ref_name": plan}, pluck="title", ignore_permissions=True)

	def test_plan_tells_the_class_and_one_at_a_time(self):
		frappe.set_user(self.t.servant1)
		p = vp.plan_visit(self.t.c1, self.student(), self.soon(), remind=1)
		self.assertEqual((p["servant"], len(p["visitors"]), p["remind"], p["mine"]), (self.t.servant1_doc, 1, True, True))
		self.assertEqual(len(self.told(self.user2, p["name"])), 1)  # the class's other servant
		self.assertEqual(self.told(self.t.servant1, p["name"]), [])  # not the one who arranged it
		with self.assertRaises(frappe.ValidationError) as e:  # a second plan for him: told who has it already
			vp.plan_visit(self.t.c1, self.student(), self.soon(3))
		self.assertIn("servant1", str(e.exception))
		frappe.set_user(self.user2)
		with self.assertRaises(frappe.ValidationError):
			vp.plan_visit(self.t.c1, self.student(), self.soon(4))
		listed = {s["student"]: s["plan"] for s in vp.get_visits(self.t.c1)["students"]}
		self.assertEqual(listed[self.student()]["name"], p["name"])

	def test_only_servants_of_the_class(self):
		frappe.set_user(self.t.students[1][1])  # a student
		with self.assertRaises(frappe.PermissionError):
			vp.get_visits(self.t.c1)
		frappe.set_user(self.t.servant1)
		with self.assertRaises(frappe.PermissionError):  # not his class
			vp.get_visits(self.t.c2)
		with self.assertRaises(frappe.ValidationError):  # in the past
			vp.plan_visit(self.t.c1, self.student(), add_to_date(now_datetime(), days=-1))

	def test_join_withdraw_change_cancel(self):
		frappe.set_user(self.t.servant1)
		p = vp.plan_visit(self.t.c1, self.student(), self.soon())["name"]
		frappe.set_user(self.user2)
		j = vp.join(p, remind=0)
		self.assertTrue(j["joined"] and len(j["visitors"]) == 2)
		self.assertEqual(len(self.told(self.t.servant1, p)), 1)  # the planner is told he joined
		with self.assertRaises(frappe.ValidationError):
			vp.join(p)
		with self.assertRaises(frappe.PermissionError):  # only the planner changes or cancels
			vp.reschedule(p, self.soon(5))
		with self.assertRaises(frappe.PermissionError):
			vp.cancel(p)
		vp.withdraw(p)
		self.assertEqual(len(frappe.get_doc("Visit Plan", p).visitors), 1)
		vp.join(p)
		frappe.set_user(self.t.servant1)
		with self.assertRaises(frappe.ValidationError):  # the planner cancels, he doesn't withdraw
			vp.withdraw(p)
		before = len(self.told(self.user2, p))
		vp.reschedule(p, self.soon(6))
		self.assertEqual(len(self.told(self.user2, p)), before + 1)  # the one who joined is told
		vp.cancel(p)
		self.assertEqual(frappe.db.get_value("Visit Plan", p, "status"), "Cancelled")
		vp.plan_visit(self.t.c1, self.student(), self.soon())  # cancelled: a new plan may be made

	def test_alone_nobody_else_is_told_of_a_change(self):
		frappe.set_user(self.t.servant1)
		p = vp.plan_visit(self.t.c1, self.student(), self.soon())["name"]
		before = len(self.told(self.user2, p))
		vp.reschedule(p, self.soon(7))
		vp.cancel(p)
		self.assertEqual(len(self.told(self.user2, p)), before)

	def test_done_saves_a_follow_up(self):
		frappe.set_user(self.t.servant1)
		p = vp.plan_visit(self.t.c1, self.student(), self.soon())["name"]
		frappe.set_user(self.user2)
		vp.join(p)
		with self.assertRaises(frappe.ValidationError):
			vp.complete(p, "  ")
		review = vp.complete(p, "He was glad we came")
		r = frappe.get_doc("Follow-up Review", review)
		self.assertEqual((r.student, r.contact_method, r.servant), (self.student(), "In Person", self.servant2))
		self.assertIn("He was glad", r.review_notes)
		d = frappe.get_doc("Visit Plan", p)
		self.assertEqual((d.status, d.review), ("Done", review))
		with self.assertRaises(frappe.ValidationError):  # already done
			vp.cancel(p)

	def test_reminder_once_an_hour_before(self):
		frappe.set_user(self.t.servant1)
		soon = add_to_date(now_datetime(), minutes=40)
		p = vp.plan_visit(self.t.c1, self.student(), soon, remind=1)["name"]
		frappe.set_user("Administrator")
		vp.remind()
		vp.remind()
		self.assertEqual(len(self.told(self.t.servant1, p)), 1)
