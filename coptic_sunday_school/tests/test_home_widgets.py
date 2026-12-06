"""The Home widgets of My class (home_widgets.py) added on 2026-11-16: the user's own follow-up since the last meeting,
the students still to follow up and the new students. Uses the hierarchy of test_scope_permissions."""

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school import home_widgets, hub
from coptic_sunday_school.tests.test_scope_permissions import _ins, build_scope_fixtures


class TestHomeWidgets(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()

	def tearDown(self):
		frappe.set_user("Administrator")

	def keys(self, *keys):
		return home_widgets.get_widgets("Class", self.t.c1, list(keys))

	def test_my_followup_counts_mine_and_given(self):
		t = self.t
		student = t.students[1][0]
		frappe.set_user(t.servant1)
		before = self.keys("my_followup", "not_followed")
		self.assertIn(student, [s["student"] for s in before["not_followed"]["students"]])
		frappe.set_user("Administrator")
		_ins({"doctype": "Follow-up Assignment", "class": t.c1, "student": student, "servant": t.servant1_doc})
		frappe.set_user(t.servant1)
		m = self.keys("my_followup")["my_followup"]
		self.assertEqual((m["given_done"], m["given_total"]), (0, 1))
		self.assertEqual([x["student"] for x in m["left"]], [student])
		hub.record_followup(t.c1, student, "Called", contact_method="Phone Call")
		after = self.keys("my_followup", "not_followed")
		m = after["my_followup"]
		self.assertEqual((m["did"], m["given_done"], m["given_total"], m["left"]), (before["my_followup"]["did"] + 1, 1, 1, []))
		self.assertNotIn(student, [s["student"] for s in after["not_followed"]["students"]])

	def test_new_students_and_next_lesson_answer(self):
		frappe.set_user(self.t.servant1)
		out = self.keys("new_students", "next_lesson")
		self.assertIsInstance(out["new_students"]["students"], list)
		self.assertIn("lesson", out["next_lesson"])
		with self.assertRaises(frappe.PermissionError):  # not his class
			home_widgets.get_widgets("Class", self.t.c2, ["my_followup"])

	def test_rows_without_names_get_them(self):
		"""Rows the Sons of Light import wrote had no names: the meeting page listed STU-… (2026-11-16)."""
		from unittest.mock import patch

		from coptic_sunday_school import sol_import

		t, student = self.t, self.t.students[1][0]
		name = frappe.db.get_value("Follow-up Assignment", {"class": t.c1, "student": student, "is_active": 1}) \
			or _ins({"doctype": "Follow-up Assignment", "class": t.c1, "student": student, "servant": t.servant1_doc}).name
		frappe.db.set_value("Follow-up Assignment", name, {"student_name": None, "servant_name": None})
		with patch.object(frappe.db, "commit"):  # it commits as it goes; here that would keep the fixtures
			sol_import.fill_names()
		self.assertEqual(frappe.db.get_value("Follow-up Assignment", name, "student_name"),
						 frappe.db.get_value("Sunday School Student", student, "full_name"))
		self.assertTrue(frappe.db.get_value("Follow-up Assignment", name, "servant_name"))
