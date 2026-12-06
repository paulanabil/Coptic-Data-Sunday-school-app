"""Announcements notify their audience (push.py): a notification in each one's list (the bell), read and marked read
by that user only. Apple isn't called here: no APNs key is set in tests, so no phone is told."""

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school import hub, push
from coptic_sunday_school.tests.test_scope_permissions import build_scope_fixtures


class TestPush(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_a_class_announcement_notifies_its_class_only(self):
		t = self.t
		frappe.set_user(t.supervisor)
		name = hub.post_announcement(t.c1, "Trip on Friday", "Bring a hat", audience="Class")
		frappe.set_user("Administrator")
		push.notify(name)
		users = set(frappe.get_all("SS Notification", {"ref_name": name}, pluck="user"))
		self.assertIn(t.servant1, users)  # the class's servant
		self.assertNotIn(t.supervisor, users)  # not its author
		c1_students = {u for s, u in t.students.values() if u and frappe.db.exists(
			"Student Enrollment", {"student": s, "class": t.c1, "status": "Active"})}
		c2_students = {u for s, u in t.students.values() if u and frappe.db.exists(
			"Student Enrollment", {"student": s, "class": t.c2, "status": "Active"})}
		self.assertTrue(c1_students <= users)
		self.assertFalse(c2_students & users)  # another class's students never see it
		push.notify(name)  # once only
		self.assertEqual(frappe.db.count("SS Notification", {"ref_name": name, "user": t.servant1}), 1)

		frappe.set_user(t.servant1)
		before = push.unread()
		self.assertGreaterEqual(before, 1)
		mine = push.get_notifications()
		self.assertTrue(all(frappe.db.get_value("SS Notification", n.name, "user") == t.servant1 for n in mine))
		self.assertEqual(push.mark_read(ref_name=name), before - 1)
		self.assertEqual(push.mark_read(), 0)

	def test_a_later_announcement_waits_for_its_time(self):
		t = self.t
		frappe.set_user(t.supervisor)
		name = hub.post_announcement(t.c1, "Next month", "Later", audience="Class", publish_on="2099-01-01 10:00:00")
		frappe.set_user("Administrator")
		push.send_due()
		self.assertFalse(frappe.db.exists("SS Notification", {"ref_name": name}))
		self.assertEqual(frappe.db.get_value("Sunday School Announcement", name, "notified"), 0)

	def test_only_the_phone_app_sets_an_address(self):
		frappe.set_user(self.t.servant1)
		with self.assertRaises(frappe.PermissionError):
			push.set_push("abc", "sandbox")
