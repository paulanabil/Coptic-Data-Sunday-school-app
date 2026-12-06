"""The attendance reports: right numbers, and a servant's report covers only their own classes.

Uses the hierarchy of test_scope_permissions: servant1 serves C1 (church A) and C4 (church B),
the supervisor has A-Primary (C1, C2). One submitted meeting each for C1, C2 and C4 in September 2026,
plus a draft one for C1 that must not count.
"""

import frappe
from frappe.desk.query_report import run
from frappe.tests import IntegrationTestCase

from coptic_sunday_school.tests.test_scope_permissions import build_scope_fixtures

SEPT = {"from_date": "2026-09-01", "to_date": "2026-09-30"}


class TestReports(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		t = cls.t = build_scope_fixtures()
		s = {i: t.students[i][0] for i in t.students}

		def meeting(klass, day, rows, status="Submitted"):
			return frappe.get_doc({"doctype": "Sunday School Meeting", "class": klass, "meeting_date": f"2026-09-{day:02d}",
								   "status": status, "students": [{"student": st, "status": v, "reason": r}
																 for st, v, r in rows]}).insert(ignore_permissions=True).name

		meeting(t.c1, 5, [(s[1], "Absent", "Sick")])
		meeting(t.c1, 12, [(s[1], "Late", None)])
		meeting(t.c1, 19, [(s[1], "Absent", None)], status="Draft")
		meeting(t.c2, 5, [(s[2], "Absent", None)])
		meeting(t.c4, 5, [(s[4], "Present", None)])
		frappe.db.set_value("Sunday School Student", s[1], {"father_mobile": "01000000001"})
		cls.s = s

	def tearDown(self):
		frappe.set_user("Administrator")

	def run_as(self, user, report, filters):
		frappe.set_user(user)
		try:
			return run(report, filters=filters, ignore_prepared_report=True)
		finally:
			frappe.set_user("Administrator")

	def students_in(self, result, key="student"):
		return {r[key] for r in result["result"] if isinstance(r, dict) and r.get(key) in self.s.values()}

	def test_monthly_attendance_sheet(self):
		res = self.run_as("Administrator", "Monthly Attendance Sheet", {"class": self.t.c1, "month": "9", "year": 2026})
		self.assertEqual([c["label"] for c in res["columns"][2:4]], ["05/09", "12/09"])  # the draft isn't a column
		[row] = [r for r in res["result"] if r["student"] == self.s[1]]
		self.assertEqual((row["m0"], row["m1"], row["absent"], row["late"], row["rate"]), ("A", "L", 1, 1, 50.0))

	def test_monthly_sheet_of_another_class_is_empty_for_a_class_servant(self):
		res = self.run_as(self.t.servant1, "Monthly Attendance Sheet", {"class": self.t.c2, "month": "9", "year": 2026})
		self.assertEqual(self.students_in(res), set())

	def test_absent_students_with_reason_and_phones(self):
		res = self.run_as("Administrator", "Absent Students", SEPT)
		rows = [r for r in res["result"] if r["student"] == self.s[1]]
		self.assertEqual(len(rows), 1)  # Late and the draft meeting don't count
		self.assertEqual((rows[0]["reason"], rows[0]["father_mobile"], rows[0]["times"]), ("Sick", "01000000001", 1))

	def test_absent_students_follow_scope(self):
		self.assertEqual(self.students_in(self.run_as(self.t.servant1, "Absent Students", SEPT)), {self.s[1]})
		self.assertEqual(self.students_in(self.run_as(self.t.supervisor, "Absent Students", SEPT)), {self.s[1], self.s[2]})

	def test_class_attendance_summary(self):
		mine = {self.t.c1, self.t.c2, self.t.c3, self.t.c4}
		res = self.run_as(self.t.servant1, "Class Attendance Summary", SEPT)
		rows = {r["class"]: r for r in res["result"] if r["class"] in mine}
		self.assertEqual(set(rows), {self.t.c1, self.t.c4})
		self.assertEqual((rows[self.t.c1]["meetings"], rows[self.t.c1]["rate"]), (2, 50.0))
		self.assertEqual((rows[self.t.c4]["students"], rows[self.t.c4]["rate"]), (1, 100.0))
		self.assertTrue(res["chart"])

	def test_student_contact_details_follow_scope(self):
		self.assertEqual(self.students_in(self.run_as(self.t.servant1, "Student Contact Details", {})),
						 {self.s[1], self.s[2], self.s[4]})  # his classes, and C2 in his C1's service (read-only)
		res = self.run_as(self.t.church_a, "Student Contact Details", {"church": self.t.ch_a})
		self.assertEqual(self.students_in(res), {self.s[1], self.s[2], self.s[3]})
