"""Church / service membership is not a role: a role brings it, nobody picks it, and a profile lists only the real roles."""

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import (
	_grantable_roles, get_profile_summary)
from coptic_sunday_school.tests.test_scope_permissions import P, _ins, build_scope_fixtures


class TestRolesDisplay(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_a_role_brings_its_memberships_and_nobody_picks_them(self):
		frappe.set_user("Administrator")
		sv = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}Role Probe"})
		# a Service Supervisor with no church membership first: the church membership is made for him, no error
		frappe.get_doc({"doctype": "Servant Assignment", "servant": sv.name, "assignment_role": "Service Supervisor",
						"scope_name": self.t.a_prep, "start_date": frappe.utils.today()}).insert(ignore_permissions=True)
		roles = {r.assignment_role for r in frappe.get_all("Servant Assignment", {"servant": sv.name}, ["assignment_role"])}
		self.assertEqual(roles, {"Service Supervisor", "Church Servant"})
		self.assertFalse({"Church Servant", "Service Servant"} & set(_grantable_roles()))
		# a church admin of that church sees the service role in the profile (his own User Permissions don't hide it)
		frappe.set_user(self.t.church_a)
		rows = get_profile_summary(sv.name)["assignments"]
		real = [r.assignment_role for r in rows if not r.is_membership]
		self.assertEqual(real, ["Service Supervisor"])
		self.assertTrue(any(r.is_membership for r in rows))  # kept for the system, flagged so the screens hide it

	def test_a_role_the_login_does_not_back_is_flagged(self):
		from coptic_sunday_school.frappe_grants import ungranted_report

		frappe.set_user("Administrator")
		s = self.t.servant1_doc
		rows = get_profile_summary(s)["assignments"]
		self.assertTrue(all(r.granted for r in rows if not r.is_membership))  # his class roles are backed
		user = frappe.db.get_value("Sunday School Servant", s, "user")
		for name in frappe.get_all("Has Role", {"parent": user, "parenttype": "User", "role": "Class Servant"}, pluck="name"):
			frappe.db.delete("Has Role", name)  # the role taken away behind the app's back
		frappe.clear_cache(user=user)
		frappe.cache.delete_value("ss_user_grants")
		rows = get_profile_summary(s)["assignments"]
		self.assertTrue(all(r.granted is False for r in rows if r.assignment_role == "Class Servant"))
		self.assertTrue(any(x["user"] == user for x in ungranted_report()["not_granted"]))
