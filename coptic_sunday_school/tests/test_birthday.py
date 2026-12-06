"""Student birthdays (follow_up/birthday.py): the class's servants are told the day before; once; off when the class says so."""

from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, today

from coptic_sunday_school import features
from coptic_sunday_school.follow_up import birthday
from coptic_sunday_school.tests.test_scope_permissions import build_scope_fixtures


class TestBirthday(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()

	def setUp(self):
		frappe.set_user("Administrator")
		features.forget()
		self.student = self.t.students[1][0]
		self.dob = frappe.db.get_value("Sunday School Student", self.student, "date_of_birth")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.set_value("Sunday School Student", self.student, "date_of_birth", self.dob)
		frappe.db.delete("SS Notification", {"ref_doctype": "Sunday School Student", "ref_name": self.student})
		frappe.db.delete(features.DOCTYPE, {"feature": "birthday", "scope": self.t.c1})  # the switch-off test may have saved a row
		features.forget()

	def told(self):
		return frappe.get_all("SS Notification", {"ref_doctype": "Sunday School Student", "ref_name": self.student}, pluck="user", ignore_permissions=True)

	def run_at(self, hour):
		now = frappe.utils.now_datetime().replace(hour=hour)
		with mock.patch.object(birthday, "now_datetime", return_value=now):
			birthday.remind()

	def test_tomorrow_tells_the_servants_once_and_not_before_the_hour(self):
		frappe.db.set_value("Sunday School Student", self.student, "date_of_birth", getdate(add_days(today(), 1)).replace(year=2012))
		self.run_at(8)  # the class's hour is 6 pm
		self.assertEqual(self.told(), [])
		self.run_at(19)
		first = self.told()
		self.assertTrue(first and self.t.servant1 in first)
		self.run_at(20)  # not told again
		self.assertEqual(len(self.told()), len(first))

	def test_not_tomorrow_and_switched_off(self):
		frappe.db.set_value("Sunday School Student", self.student, "date_of_birth", getdate(add_days(today(), 2)).replace(year=2012))
		self.run_at(19)
		self.assertEqual(self.told(), [])
		frappe.db.delete(features.DOCTYPE, {"feature": "birthday", "scope": self.t.c1})
		features.forget()
		frappe.db.set_value("Sunday School Student", self.student, "date_of_birth", getdate(add_days(today(), 1)).replace(year=2012))
		self.assertTrue(features.on(self.t.c1, "birthday"))  # on by default
		features.save_setting("Class", self.t.c1, "birthday", enabled=0)
		self.run_at(19)
		self.assertEqual(self.told(), [])
