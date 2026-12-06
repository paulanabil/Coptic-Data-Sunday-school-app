"""Deleting an account (delete_account.py): who may, and that the profile, its login and everything about him go
together, whichever is deleted; a profile and its login stay one (accounts.sync_login / on_user_update)."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils.password import update_password

from coptic_sunday_school import delete_account as da
from coptic_sunday_school.permissions import clear_scope_cache
from coptic_sunday_school.tests.test_scope_permissions import P, _ins, _user, build_scope_fixtures, place

STUDENT, SERVANT = da.STUDENT, da.SERVANT


class TestDeleteAccount(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		t = cls.t = build_scope_fixtures()

		def servant(key, *assignments):
			user = _user(key)
			s = _ins({"doctype": SERVANT, "full_name": f"{P}{key}", "user": user}).name
			for role, scope in assignments:
				place(s, role, scope)
			return user, s

		t.csup, t.csup_doc = servant("del-csup", ("Class Supervisor", t.c1))
		t.cserv, t.cserv_doc = servant("del-cserv", ("Class Servant", t.c1))
		clear_scope_cache()

	def tearDown(self):
		frappe.set_user("Administrator")

	def may(self, user, doctype, name):
		frappe.set_user(user)
		try:
			return da.may_delete(frappe.get_doc(doctype, name))
		finally:
			frappe.set_user("Administrator")

	def student(self, name, *klasses, mobile=None):
		return _ins({"doctype": STUDENT, "full_name": f"{P}{name} Del Kid", "classes": [{"class": k} for k in klasses],
					 "email": f"{P}{name.lower()}.del@example.com", "mobile": mobile}, confirmed_not_duplicate=True)

	def mode(self, user, doctype, name):
		frappe.set_user(user)
		try:
			return da.delete_options(frappe.get_doc(doctype, name))
		finally:
			frappe.set_user("Administrator")

	def test_who_may_delete_a_student(self):
		t, stu = self.t, lambda i: self.t.students[i][0]
		self.assertTrue(self.may(t.servant1, STUDENT, stu(1)))  # a class servant: his class's students
		self.assertFalse(self.may(t.servant1, STUDENT, stu(2)))  # not another class's
		self.assertTrue(self.may(t.supervisor, STUDENT, stu(2)))  # the service supervisor: his service's
		self.assertFalse(self.may(t.supervisor, STUDENT, stu(3)))  # not another service's
		self.assertTrue(self.may(t.church_a, STUDENT, stu(3)))
		self.assertFalse(self.may(t.students[1][1], STUDENT, stu(1)))  # nobody himself

	def test_who_may_delete_a_servant(self):
		t = self.t
		self.assertTrue(self.may(t.csup, SERVANT, t.cserv_doc))  # a class supervisor: his class's servants
		self.assertFalse(self.may(t.cserv, SERVANT, t.csup_doc))  # not the other way
		self.assertFalse(self.may(t.csup, SERVANT, t.servant1_doc))  # who also serves where he isn't
		self.assertTrue(self.may(t.supervisor, SERVANT, t.csup_doc))  # a service supervisor: its classes' supervisors
		self.assertFalse(self.may(t.servant1, SERVANT, t.cserv_doc))  # a class servant deletes no servant
		self.assertFalse(self.may(t.csup, SERVANT, t.csup_doc))  # nor anyone himself

	def test_deleting_a_student_deletes_his_login_and_records(self):
		s = self.student("Gone", self.t.c1)
		user = s.user
		self.assertTrue(user and frappe.db.exists("Student Enrollment", {"student": s.name}))
		frappe.set_user(self.t.servant1)
		da.delete_account(STUDENT, s.name)
		frappe.set_user("Administrator")
		self.assertFalse(frappe.db.exists(STUDENT, s.name))
		self.assertFalse(frappe.db.exists("Student Enrollment", {"student": s.name}))
		self.assertFalse(frappe.db.exists("User", user))
		other = self.student("Kept", self.t.c2)
		frappe.set_user(self.t.servant1)
		with self.assertRaises(frappe.PermissionError):  # not his class
			da.delete_account(STUDENT, other.name)

	def test_deleting_the_login_deletes_the_servant(self):
		user, servant = _user("del-login"), None
		servant = _ins({"doctype": SERVANT, "full_name": f"{P}del-login", "user": user}).name
		place(servant, "Class Servant", self.t.c2)
		frappe.delete_doc("User", user, ignore_permissions=True)
		self.assertFalse(frappe.db.exists(SERVANT, servant))
		self.assertFalse(frappe.db.exists("Servant Assignment", {"servant": servant}))

	def test_a_profile_and_its_login_stay_one(self):
		s = self.student("Same", self.t.c1, mobile="01000004401")
		s.reload()
		s.first_name = f"{P}Renamed"
		s.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("User", s.user, "full_name"), s.full_name)  # profile → login
		u = frappe.get_doc("User", s.user)
		u.mobile_no, u.first_name = "01000004402", f"{P}Login Named Kid"
		u.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value(STUDENT, s.name, ["mobile", "full_name"]),
						 ("+201000004402", f"{P}Login Named Kid"))  # login → profile

	def test_a_student_also_elsewhere_only_leaves_your_class(self):
		t = self.t
		s = self.student("TwoPlaces", t.c1, t.c3)  # C1 is servant1's, C3 (another service) isn't
		o = self.mode(t.servant1, STUDENT, s.name)
		self.assertEqual(o["mode"], "remove")
		self.assertIn("C1", o["here"])
		self.assertIn("C3", o["elsewhere"])
		self.assertEqual(self.mode(t.church_a, STUDENT, s.name)["mode"], "delete")  # both are the church admin's
		frappe.set_user(t.servant1)
		self.assertEqual(da.delete_account(STUDENT, s.name)["mode"], "remove")
		frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists(STUDENT, s.name) and frappe.db.exists("User", s.user))  # his account stays
		active = frappe.get_all("Student Enrollment", {"student": s.name, "status": "Active"}, pluck="class")
		self.assertNotIn(t.c1, active)
		self.assertIn(t.c3, active)

	def test_a_servant_also_elsewhere_only_leaves_your_class(self):
		t = self.t
		user = _user("del-two")
		sv = _ins({"doctype": SERVANT, "full_name": f"{P}del-two", "user": user}).name
		place(sv, "Class Servant", t.c1)
		place(sv, "Class Servant", t.c4)  # church B: not the class supervisor's
		o = self.mode(t.csup, SERVANT, sv)
		self.assertEqual(o["mode"], "remove")
		frappe.set_user(t.csup)
		da.delete_account(SERVANT, sv)
		frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists(SERVANT, sv))
		active = frappe.get_all("Servant Assignment", {"servant": sv, "status": ["in", ("Active", "Scheduled")]},
								["assignment_role", "scope_name"])
		self.assertNotIn(t.c1, [a.scope_name for a in active])  # out of C1 (and its service and church A)
		self.assertNotIn(t.ch_a, [a.scope_name for a in active])
		self.assertIn(t.c4, [a.scope_name for a in active])  # still in C4
		self.assertIsNone(self.mode(t.cserv, SERVANT, sv)["mode"])  # a class servant: no button


class TestDeleteMyAccount(IntegrationTestCase):
	"""delete_my_account (the App Store asks for deleting an account inside the app)."""

	def setUp(self):
		# a login manager left by an earlier test would try to clear cookies a test has no jar for, when a User goes
		try:
			del frappe.local.login_manager
		except AttributeError:
			pass

	def tearDown(self):
		frappe.set_user("Administrator")
		for user in frappe.get_all("User", {"name": ["like", f"{P}selfdel-%"]}, pluck="name"):
			frappe.db.delete("SS Audit Log", {"user": user})
			frappe.delete_doc("User", user, ignore_permissions=True, force=True)

	def servant(self, key):
		"""A servant whose login (made with the profile) has a known password."""
		s = _ins({"doctype": SERVANT, "full_name": f"{P}{key}", "email": f"{P}{key}@example.com"})
		update_password(s.user, "Correct-horse-9")
		return s.user, s.name

	def test_wrong_password_deletes_nothing(self):
		user, servant = self.servant("selfdel-wrong")
		frappe.set_user(user)
		with self.assertRaises(frappe.AuthenticationError):
			da.delete_my_account("nope")
		frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists("User", user))
		self.assertTrue(frappe.db.exists(SERVANT, servant))

	def test_right_password_deletes_login_and_profile(self):
		user, servant = self.servant("selfdel-ok")
		frappe.set_user(user)
		self.assertTrue(da.delete_my_account("Correct-horse-9")["deleted"])
		frappe.set_user("Administrator")
		self.assertFalse(frappe.db.exists("User", user))
		self.assertFalse(frappe.db.exists(SERVANT, servant))

	def test_administrator_cannot(self):
		frappe.set_user("Administrator")
		with self.assertRaises(frappe.PermissionError):
			da.delete_my_account("anything")

	def test_student_cannot(self):
		user = f"{P}selfdel-student@example.com"
		frappe.get_doc({"doctype": "User", "email": user, "first_name": "S", "send_welcome_email": 0}).insert(ignore_permissions=True)
		update_password(user, "Correct-horse-9")
		frappe.set_user(user)
		with self.assertRaises(frappe.PermissionError):
			da.delete_my_account("Correct-horse-9")
		frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists("User", user))
