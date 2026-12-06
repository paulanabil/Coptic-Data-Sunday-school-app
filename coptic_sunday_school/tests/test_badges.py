"""Badges (badges.py): servants make badges and give them to students once; a student only sees his."""

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school import badges, features
from coptic_sunday_school.permissions import clear_scope_cache
from coptic_sunday_school.tests.test_scope_permissions import build_scope_fixtures


class TestBadges(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()
		clear_scope_cache()

	def setUp(self):
		frappe.set_user("Administrator")
		features.forget()
		self.student, self.student_user = self.t.students[1]

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Student Badge", {"class": self.t.c1})
		frappe.db.delete("Badge", {"service": self.t.a_primary})
		frappe.db.delete("Feature Setting")
		features.forget()

	def test_a_servant_gives_a_badge_once_and_the_student_sees_it(self):
		frappe.set_user(self.t.servant1)
		b = badges.save_badge(self.t.c1, "Faithful attendance", "Came every week")
		g = badges.give(self.t.c1, self.student, b)
		with self.assertRaises(frappe.ValidationError):  # once per student
			badges.give(self.t.c1, self.student, b)
		row = [s for s in badges.get_badges(self.t.c1)["students"] if s.student == self.student][0]
		self.assertEqual([x.badge for x in row.badges], [b])
		frappe.set_user(self.student_user)
		self.assertEqual([x.badge_name for x in badges.for_student(self.student, self.t.c1)], ["Faithful attendance"])
		with self.assertRaises(frappe.PermissionError):  # a student only sees
			badges.give(self.t.c1, self.student, b)
		frappe.set_user(self.t.servant1)
		badges.take_back(g, self.t.c1)
		self.assertEqual(badges.for_student(self.student, self.t.c1), [])
		self.assertEqual(badges.delete_badge(b, self.t.c1), "deleted")

	def test_a_given_badge_is_only_stopped_when_removed(self):
		frappe.set_user(self.t.servant1)
		b = badges.save_badge(self.t.c1, "Memory verse")
		badges.give(self.t.c1, self.student, b)
		self.assertEqual(badges.delete_badge(b, self.t.c1), "hidden")
		self.assertEqual(len(badges.for_student(self.student, self.t.c1)), 1)  # he keeps it
