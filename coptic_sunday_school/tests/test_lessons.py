"""The class page's Lessons tab (lessons.py): a lesson shows when its meeting date comes near, links only, and only a
supervisor (or above) can choose the curriculum."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from coptic_sunday_school import lessons
from coptic_sunday_school.tests.test_scope_permissions import P, build_scope_fixtures


def _lesson(title, seq, curriculum=f"{P}Curr", sub=f"{P}Sub"):
	return frappe.get_doc({
		"doctype": "Lesson", "title": f"{P}{title}", "curriculum": curriculum, "sub_curriculum": sub, "sequence": seq,
		"links": [{"title": "Drive", "url": f"https://drive.google.com/file/d/{seq}", "link_type": "Google Drive"}],
	}).insert(ignore_permissions=True)


class TestLessons(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_lesson_appears_when_its_date_comes(self):
		l1, l2 = _lesson("one", 1), _lesson("two", 2)
		for lesson, day in ((l1, today()), (l2, add_days(today(), 30))):
			frappe.get_doc({"doctype": "Class Lesson", "class": self.t.c1, "lesson": lesson.name, "lesson_date": day}).insert(ignore_permissions=True)
		frappe.set_user(self.t.servant1)
		titles = [x["title"] for x in lessons.get_lessons(self.t.c1)["lessons"]]
		self.assertIn(l1.title, titles)
		self.assertNotIn(l2.title, titles)  # not yet: its date is a month away
		got = lessons.get_lessons(self.t.c1)["lessons"][0]
		self.assertEqual(got["links"][0]["type"], "Google Drive")

	def test_only_a_supervisor_chooses_the_curriculum(self):
		_lesson("a", 1, f"{P}Curr2", f"{P}Sub2")
		frappe.set_user(self.t.servant1)  # a Class Servant
		with self.assertRaises(frappe.PermissionError):
			lessons.assign_curriculum(self.t.c1, f"{P}Curr2", f"{P}Sub2")

	def test_choosing_lays_lessons_over_the_meetings_in_order(self):
		for i in (1, 2, 3):
			_lesson(f"b{i}", i, f"{P}Curr3", f"{P}Sub3")
		frappe.set_user(self.t.supervisor)  # the Service Supervisor over C1
		self.assertEqual(lessons.assign_curriculum(self.t.c1, f"{P}Curr3", f"{P}Sub3")["lessons"], 3)
		rows = frappe.get_all("Class Lesson", {"class": self.t.c1, "lesson_title": ["like", f"{P}b%"]}, ["lesson_title", "lesson_date"], order_by="lesson_date asc")
		self.assertEqual([r.lesson_title for r in rows], [f"{P}b1", f"{P}b2", f"{P}b3"])
		self.assertLess(rows[0].lesson_date, rows[1].lesson_date)

	def test_only_the_classes_grade_curricula_are_offered(self):
		grade = frappe.db.get_value("Sunday School Class", self.t.c1, "grade")
		name = frappe.db.get_value("Grade", grade, "grade_name_ar") or frappe.db.get_value("Grade", grade, "grade_name_en")
		_lesson("g1", 1, f"{P}CurrG", name)  # named like this class's grade, spelled with kashida
		_lesson("g2", 1, f"{P}CurrG", f"{P}Other grade")
		frappe.set_user(self.t.supervisor)
		got = lessons.get_curricula(self.t.c1)
		self.assertTrue(got["matched"])
		subs = {o["sub_curriculum"] for o in got["options"]}
		self.assertIn(name, subs)
		self.assertNotIn(f"{P}Other grade", subs)

	def test_arabic_spellings_match(self):
		self.assertEqual(lessons._norm("الصف السادس الابتدائى"), lessons._norm("الصف  السـادس الإبتدائي"))

	def test_changing_one_lesson_keeps_what_it_replaced(self):
		a, b = _lesson("s1", 1, f"{P}CurrS", f"{P}SubS"), _lesson("s2", 2, f"{P}CurrS", f"{P}SubS")
		cl = frappe.get_doc({"doctype": "Class Lesson", "class": self.t.c1, "lesson": a.name, "lesson_date": add_days(today(), 3)}).insert(ignore_permissions=True)
		frappe.set_user(self.t.servant1)  # a Class Servant may not
		with self.assertRaises(frappe.PermissionError):
			lessons.swap_lesson(self.t.c1, cl.name, b.name)
		frappe.set_user(self.t.supervisor)
		got = lessons.swap_lesson(self.t.c1, cl.name, b.name)
		self.assertEqual((got["lesson"], got["replaced"]), (b.title, a.title))
		cl.reload()
		self.assertEqual((cl.lesson, cl.substituted_from, cl.substituted_by), (b.name, a.name, self.t.supervisor))
		shown = [x for x in lessons.get_lessons(self.t.c1)["lessons"] if x["name"] == cl.name][0]
		self.assertEqual(shown["replaced"], a.title)

	def test_drive_copy_endpoints_need_the_secret_and_keep_only_drive_links(self):
		frappe.conf.lessons_drive_token = "secret-for-test"
		l = _lesson("pdf", 9)
		frappe.db.set_value("Lesson", l.name, "pdf_url", "https://example.com/a.pdf")
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			lessons.drive_pending("wrong")
		self.assertIn(l.name, [x["name"] for x in lessons.drive_pending("secret-for-test", 100)["lessons"]])
		with patch.object(frappe.db, "commit"):  # drive_save commits; here that would keep every fixture (2026-11-16)
			self.assertEqual(lessons.drive_save("secret-for-test", frappe.as_json([{"name": l.name, "url": "https://evil.example/x"}]))["saved"], 0)
			self.assertEqual(lessons.drive_save("secret-for-test", frappe.as_json([{"name": l.name, "url": "https://drive.google.com/file/d/abc/view"}]))["saved"], 1)
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Lesson", l.name, "pdf_drive_url"), "https://drive.google.com/file/d/abc/view")
