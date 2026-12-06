"""Who may send announcements to whom (announce.py, asked for on 2026-11-05): supervisors, each within his own; an
administrator also to all app users, whose announcements anyone reads in the app's feed (push.app_feed)."""

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school import announce, push
from coptic_sunday_school.tests.test_scope_permissions import build_scope_fixtures


class TestAnnounce(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()

	def tearDown(self):
		frappe.set_user("Administrator")

	def values(self, choices):
		return {c["value"]: [p["value"] for p in c.get("pick", [])] for c in choices}

	def test_a_service_supervisor_sends_to_his_service_or_some_of_its_classes(self):
		t = self.t
		frappe.set_user(t.supervisor)
		got = self.values(announce.audiences("Service", t.a_primary))
		self.assertIn("Service", got)
		self.assertEqual(set(got["Classes"]), {t.c1, t.c2})
		self.assertNotIn(announce.APP_USERS, got)  # an administrator's only
		names = announce.post("Service", t.a_primary, "Classes", "Trip", "Bring a hat", picked=[t.c1, t.c3])
		self.assertEqual(len(names), 1)  # C3 is another service's: left out
		doc = frappe.get_doc("Sunday School Announcement", names[0])
		self.assertEqual((doc.scope_type, doc.scope_name, doc.docstatus), ("Class", t.c1, 1))
		# from a class page too: some of his service's classes
		got = self.values(announce.audiences("Class", t.c1))
		self.assertEqual(set(got["Classes"]), {t.c1, t.c2})
		self.assertNotIn("Services", got)  # not over the church
		names = announce.post("Class", t.c1, "Classes", "Trip", "x", picked=[t.c2], publish=0)
		self.assertEqual(frappe.db.get_value("Sunday School Announcement", names[0], "scope_name"), t.c2)
		with self.assertRaises(frappe.PermissionError):
			announce.post("Service", t.a_prep, "Service", "Not mine", "x")
		with self.assertRaises(frappe.PermissionError):
			announce.post("Service", t.a_primary, announce.APP_USERS, "Everyone", "x")

	def test_a_church_admin_chooses_services_or_classes(self):
		t = self.t
		frappe.set_user(t.church_a)
		got = self.values(announce.audiences("Church", t.ch_a))
		self.assertIn("Church", got)
		self.assertEqual(set(got["Services"]), {t.a_primary, t.a_prep})
		self.assertEqual(set(got["Classes"]), {t.c1, t.c2, t.c3})
		names = announce.post("Church", t.ch_a, "Services", "Meeting", "Saturday", picked=[t.a_primary, t.a_prep], publish=0)
		self.assertEqual({frappe.db.get_value("Sunday School Announcement", n, "scope_name") for n in names},
						 {t.a_primary, t.a_prep})

	def test_a_class_servant_sends_nothing(self):
		t = self.t
		frappe.set_user(t.servant1)
		self.assertEqual(announce.audiences("Class", t.c1), [])
		with self.assertRaises(frappe.PermissionError):
			announce.get_announcements("Class", t.c1)

	def test_to_all_app_users(self):
		t = self.t
		names = announce.post("Service", t.a_primary, announce.APP_USERS, "Feast", "Happy feast")
		doc = frappe.get_doc("Sunday School Announcement", names[0])
		self.assertEqual(doc.scope_type, announce.APP_USERS)
		self.assertFalse(doc.scope_name or doc.service or doc.church)
		push.notify(doc.name)
		self.assertFalse(frappe.db.exists("SS Notification", {"ref_name": doc.name}))  # in the feed, no one's list
		frappe.set_user("Guest")
		self.assertIn(doc.name, [n["name"] for n in push.app_feed()])
		self.assertEqual(push.get_note(doc.name)["title"], "Feast")
		frappe.set_user(t.servant1)
		self.assertTrue(frappe.has_permission("Sunday School Announcement", "read", doc=doc))
