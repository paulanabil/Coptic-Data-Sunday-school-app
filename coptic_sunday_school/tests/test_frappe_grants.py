"""Frappe leads the permissions (frappe_grants.py): roles and User Permissions are the grant, assignments pair them up."""

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school import permissions
from coptic_sunday_school.tests.test_scope_permissions import P, _ins, _user, build_scope_fixtures


def up(user, doctype, name):
	return frappe.db.exists("User Permission", {"user": user, "allow": doctype, "for_value": name})


class TestFrappeGrants(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()

	def tearDown(self):
		frappe.set_user("Administrator")

	def active(self, user, role=None):
		f = {"user": user, "is_active": 1, **({"assignment_role": role} if role else {})}
		return frappe.get_all("Servant Assignment", f, pluck="name")

	def test_an_assignment_puts_its_role_and_place_in_frappe(self):
		t = self.t
		self.assertIn("Service Supervisor", frappe.get_roles(t.supervisor))
		self.assertTrue(up(t.supervisor, "Sunday School Service", t.a_primary))
		self.assertIn("Class Servant", frappe.get_roles(t.servant1))
		self.assertTrue(up(t.servant1, "Sunday School Class", t.c1) and up(t.servant1, "Sunday School Class", t.c4))
		self.assertNotIn("Service Supervisor", frappe.get_roles(t.servant1))  # a role he doesn't hold

	def test_taking_a_role_away_in_frappe_takes_the_power_and_the_assignments(self):
		t = self.t
		frappe.db.savepoint("ss_grant_role")
		self.assertIn(t.a_primary, permissions.get_scope(t.supervisor)["services"])
		user = frappe.get_doc("User", t.supervisor)
		user.remove_roles("Service Supervisor")
		self.assertEqual(self.active(t.supervisor, "Service Supervisor"), [])  # the assignment follows
		self.assertNotIn(t.a_primary, permissions.get_scope(t.supervisor)["services"])  # and so does the power
		self.assertFalse(permissions.has_capability("view_reports", service=t.a_primary, user=t.supervisor))
		frappe.db.rollback(save_point="ss_grant_role")

	def test_taking_a_place_away_in_frappe_ends_its_assignments(self):
		t = self.t
		frappe.db.savepoint("ss_grant_place")
		self.assertIn(t.c4, permissions.get_scope(t.servant1)["classes"])
		frappe.delete_doc("User Permission", up(t.servant1, "Sunday School Class", t.c4), ignore_permissions=True)
		self.assertFalse(frappe.db.exists("Servant Assignment", {"user": t.servant1, "scope_name": t.c4, "is_active": 1}))
		self.assertNotIn(t.c4, permissions.get_scope(t.servant1)["classes"])
		self.assertIn(t.c1, permissions.get_scope(t.servant1)["classes"])  # his other class stays
		frappe.db.rollback(save_point="ss_grant_place")

	def test_a_role_or_place_without_the_other_gives_nothing_until_both_are_there(self):
		t = self.t
		frappe.db.savepoint("ss_grant_wait")
		user = _user("grants-wait")
		servant = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}grants wait", "user": user}).name
		frappe.get_doc("User", user).add_roles("Class Supervisor")  # the role first: no place yet
		self.assertEqual(self.active(user), [])
		self.assertEqual(permissions.get_scope(user)["classes"], [])
		frappe.get_doc({"doctype": "User Permission", "user": user, "allow": "Sunday School Class", "for_value": t.c2}).insert(
			ignore_permissions=True)  # now the place, in Frappe's own User Permissions
		assignment = frappe.get_all("Servant Assignment", {"servant": servant, "assignment_role": "Class Supervisor", "is_active": 1},
									["scope_name"])
		self.assertEqual([a.scope_name for a in assignment], [t.c2])
		self.assertIn(t.c2, permissions.get_scope(user)["classes"])
		frappe.db.rollback(save_point="ss_grant_wait")

	def test_an_assignment_is_never_more_than_frappe_grants(self):
		t = self.t
		frappe.db.savepoint("ss_grant_ceiling")
		# the assignment stays on file, but with the User Permission gone from under it the power is gone
		frappe.flags.ss_syncing = True
		try:
			frappe.delete_doc("User Permission", up(t.supervisor, "Sunday School Service", t.a_primary), ignore_permissions=True)
		finally:
			frappe.flags.ss_syncing = False
		permissions.clear_scope_cache()
		self.assertTrue(self.active(t.supervisor, "Service Supervisor"))
		self.assertEqual(permissions.get_scope(t.supervisor)["services"], [])
		frappe.db.rollback(save_point="ss_grant_ceiling")

	def test_a_capability_follows_the_ticks_in_the_role_permission_manager(self):
		from coptic_sunday_school import capabilities

		frappe.db.savepoint("ss_cap_tick")
		self.assertNotIn("Class Servant", capabilities.roles_with("create_servant_account"))
		row = frappe.get_doc("Custom DocPerm", {"parent": "Sunday School Settings", "role": "Class Servant", "permlevel": 0})
		row.create_servant_account = 1
		row.save(ignore_permissions=True)  # the tick, as the Role Permission Manager writes it
		self.assertIn("Class Servant", capabilities.roles_with("create_servant_account"))
		self.assertEqual(capabilities.minimum_role("create_servant_account"), "Class Servant")
		frappe.db.rollback(save_point="ss_cap_tick")
		frappe.cache.delete_value(capabilities.CACHE_KEY)
		self.assertNotIn("Class Servant", capabilities.roles_with("create_servant_account"))

	def test_a_profile_counts_only_while_its_login_holds_the_role(self):
		t = self.t
		frappe.db.savepoint("ss_profile_role")
		student, user = t.students[1]
		self.assertEqual(permissions.student_of(user), student)
		self.assertEqual(permissions.servant_of(t.servant1), t.servant1_doc)
		frappe.get_doc("User", user).remove_roles("SS Student")
		frappe.get_doc("User", t.servant1).remove_roles("SS Servant")
		self.assertIsNone(permissions.student_of(user))  # Frappe took the role: the app takes the access
		self.assertIsNone(permissions.servant_of(t.servant1))
		frappe.get_doc("User", user).add_roles("SS Student")
		self.assertEqual(permissions.student_of(user), student)
		frappe.db.rollback(save_point="ss_profile_role")
