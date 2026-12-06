"""The phone app's API: device sign-in, the tool menu per audience, and lists / forms within the user's scope."""

from unittest.mock import patch

import frappe
from frappe.auth import LoginManager
from frappe.tests import IntegrationTestCase
from frappe.utils.password import update_password

from coptic_sunday_school import mobile
from coptic_sunday_school.tests.test_scope_permissions import P, _ins, build_scope_fixtures


class TestMobile(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()
		mobile.ensure_tools()

	def tearDown(self):
		frappe.local.request = None
		frappe.set_user("Administrator")

	def as_phone(self, token, **args):
		"""A request from the phone, with the call's `args`: Guest until the device header signs it in."""
		frappe.set_user("Guest")
		frappe.local.form_dict = frappe._dict(args)
		frappe.local.request = frappe._dict(headers={mobile.DEVICE_HEADER: token})
		mobile.authenticate()

	def login(self, user, pwd="Phone-Test-1", set_password=True):
		if set_password:
			update_password(user, pwd)
		frappe.set_user("Guest")
		frappe.local.request_ip = "127.0.0.1"
		manager = LoginManager.__new__(LoginManager)  # the request's own, as for /api/method calls
		manager.user = None
		frappe.local.login_manager = manager
		return mobile.login.__wrapped__(user, pwd, device_name="Test phone", platform="ios")

	def test_device_token_signs_in_until_revoked(self):
		out = self.login(self.t.servant1)
		device = frappe.get_doc("SS Device", {"user": self.t.servant1, "token_hash": mobile._hash(out["token"])})
		self.assertEqual((device.device_name, device.platform, device.revoked), ("Test phone", "ios", 0))
		self.assertNotIn(out["token"], str(device.as_dict()))  # only the hash is kept
		self.assertEqual(out["servant"], self.t.servant1_doc)

		self.as_phone(out["token"], doctype="Sunday School Student")
		self.assertEqual(frappe.session.user, self.t.servant1)
		self.assertEqual(frappe.local.form_dict.doctype, "Sunday School Student")  # the call's arguments survive
		self.assertEqual([d.name for d in mobile.devices() if d.current], [device.name])

		mobile.logout()
		with self.assertRaises(frappe.AuthenticationError):
			self.as_phone(out["token"])
		with self.assertRaises(frappe.AuthenticationError):
			self.as_phone("not-a-token")

	def test_wrong_password_gives_no_device(self):
		update_password(self.t.servant1, "Phone-Test-1")
		before = frappe.db.count("SS Device")
		# a failed sign-in commits its log entry (LoginManager.fail): keep the fixtures out of the database
		with patch.object(frappe.db, "commit"), self.assertRaises(frappe.AuthenticationError):
			self.login(self.t.servant1, "not-the-password", set_password=False)
		self.assertEqual(frappe.db.count("SS Device"), before)

	def test_tools_follow_the_audience(self):
		frappe.set_user(self.t.servant1)
		servant = {t["key"] for t in mobile.boot()["tools"]}
		self.assertTrue({"attendance", "follow_up", "students", "give_points", "announcements"} <= servant)
		self.assertNotIn("settings", servant)  # administrators only
		frappe.set_user(self.t.students[1][1])
		student = {t["key"] for t in mobile.boot()["tools"]}
		self.assertTrue({"my_profile", "announcements", "competitions"} <= student)
		self.assertFalse({"attendance", "give_points", "students", "follow_up"} & student)
		frappe.set_user("Administrator")
		self.assertIn("settings", {t["key"] for t in mobile.boot()["tools"]})

	def test_lists_and_forms_stay_in_scope(self):
		t = self.t
		frappe.set_user(t.servant1)
		meta = mobile.get_meta("Sunday School Student")
		fields = [f for tab in meta["tabs"] for s in tab["sections"] for f in s["fields"]]
		self.assertIn("student_enrollments", [f.get("widget") for f in fields])
		self.assertEqual(meta["header"]["widget"], "student_summary")
		rows = mobile.get_list("Sunday School Student", txt=f"{P}Student")["rows"]
		self.assertEqual({r["name"] for r in rows}, {t.students[1][0], t.students[2][0], t.students[4][0]})  # C1, C4, and C2 in C1's service
		form = mobile.get_doc("Sunday School Student", t.students[1][0])
		self.assertEqual(form["titles"]["Sunday School Class"][t.c1], "C1")  # links carry their titles
		self.assertTrue(form["connections"])
		with self.assertRaises(frappe.PermissionError):
			mobile.get_doc("Sunday School Student", t.students[3][0])  # C3 is in another service

	def test_follow_ups_list_phones_and_this_weeks_review(self):
		t = self.t
		frappe.db.set_value("Sunday School Student", t.students[1][0], "father_mobile", "01000000001")
		_ins({"doctype": "Follow-up Assignment", "class": t.c1, "student": t.students[1][0], "servant": t.servant1_doc})
		frappe.set_user(t.servant1)
		row = next(s for s in mobile.my_followups()["students"] if s["student"] == t.students[1][0])
		self.assertFalse(row["done"])
		self.assertIn("01000000001", [p["number"] for p in row["phones"]])
		frappe.get_doc({"doctype": "Follow-up Review", "student": t.students[1][0], "class": t.c1, "servant": t.servant1_doc,
						"review_notes": "Called his father", "contact_method": "Phone Call"}).insert()
		row = next(s for s in mobile.my_followups()["students"] if s["student"] == t.students[1][0])
		self.assertTrue(row["done"])
		self.assertEqual(mobile.home()["followups"]["due"], 0)
