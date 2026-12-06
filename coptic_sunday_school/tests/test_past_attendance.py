"""A service admin can still change a meeting that is over, with a warning (asked for on 2026-12-05); a class servant can't."""

from datetime import datetime, time
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate, today

from coptic_sunday_school.attendance.page.take_attendance import take_attendance as page
from coptic_sunday_school.permissions import clear_scope_cache
from coptic_sunday_school.tests.test_scope_permissions import build_scope_fixtures


class TestPastAttendance(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()
		clear_scope_cache()

	def setUp(self):
		frappe.set_user("Administrator")
		day = getdate(today())
		svc = frappe.get_doc("Sunday School Service", self.t.a_primary)
		svc.set("meeting_days", [{"weekday": day.strftime("%A"), "start_time": "11:00:00", "end_time": "13:00:00"}])
		svc.save(ignore_permissions=True)
		self.day = day
		self.when = dict(klass=self.t.c1, date=today(), start_time="11:00:00")
		self.student = self.t.students[1][0]

	def tearDown(self):
		frappe.set_user("Administrator")

	def at(self, hour, minute=0):
		return patch.object(page, "_now", return_value=datetime.combine(self.day, time(hour, minute)))

	def test_a_class_servant_cannot_change_a_meeting_that_is_over(self):
		frappe.set_user(self.t.servant1)
		with self.at(14):
			m = page.load(**self.when)
			self.assertEqual((m["open"], m["past_edit"]), (False, False))
			self.assertRaises(frappe.ValidationError, page.save, **self.when, attended=[self.student])

	def test_a_service_admin_can_and_the_board_is_told_to_warn(self):
		frappe.set_user(self.t.supervisor)
		with self.at(14):
			m = page.load(**self.when)
			self.assertEqual((m["open"], m["past_edit"]), (False, True))
			saved = page.save(**self.when, attended=[self.student])
			self.assertTrue({p["name"]: p["attended"] for p in saved["people"]}[self.student])
			self.assertEqual(frappe.db.get_value("Meeting Student Attendance", {"parent": saved["meeting"], "student": self.student},
												 "status"), "Present")

	def test_during_the_meeting_nothing_changes_and_before_it_starts_nobody_may(self):
		frappe.set_user(self.t.supervisor)
		with self.at(12):
			m = page.load(**self.when)
			self.assertEqual((m["open"], m["past_edit"]), (True, False))
			page.save(**self.when, attended=[self.student])
		with self.at(10):
			self.assertEqual((page.load(**self.when)["past_edit"], page.load(**self.when)["before"]), (False, True))
			self.assertRaises(frappe.ValidationError, page.save, **self.when, attended=[])
