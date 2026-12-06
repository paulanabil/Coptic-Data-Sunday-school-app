"""A servant who serves in another service is added only once that service's supervisor approves (join_requests.py)."""

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school import hub, join_requests, permissions
from coptic_sunday_school.tests.test_scope_permissions import P, _ins, _user, build_scope_fixtures, place


class TestJoinRequests(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = t = build_scope_fixtures()
		t.prep_sup = _user("prepsup")
		s = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}prepsup", "user": t.prep_sup}).name
		place(s, "Service Supervisor", t.a_prep)
		t.joiner = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}joiner", "user": _user("joiner")}).name
		place(t.joiner, "Class Servant", t.c3)  # he serves in the preparatory service
		permissions.clear_scope_cache()

	def tearDown(self):
		frappe.set_user("Administrator")

	def ask(self):
		frappe.set_user(self.t.supervisor)
		hub._remember_found("Sunday School Servant", [self.t.joiner])
		return hub.add_class_servant(self.t.c2, "Class Servant", servant=self.t.joiner)

	def placed(self):
		return frappe.db.exists("Servant Assignment", {"servant": self.t.joiner, "class": self.t.c2, "status": ["in", ("Active", "Scheduled")]})

	def test_asking_for_a_servant_of_another_service_waits_for_its_supervisor(self):
		frappe.db.savepoint("ss_join_wait")
		r = self.ask()
		self.assertTrue(r["pending"])
		self.assertFalse(self.placed())
		req = frappe.get_all("Servant Join Request", {"servant": self.t.joiner, "status": "Pending"}, ["name", "home_service"])
		self.assertEqual([x.home_service for x in req], [self.t.a_prep])
		self.assertTrue(frappe.db.exists("SS Notification", {"user": self.t.prep_sup, "ref_name": req[0].name, "read": 0}))
		self.assertEqual(self.ask()["pending"], True)  # asking again makes no second request
		self.assertEqual(frappe.db.count("Servant Join Request", {"servant": self.t.joiner, "status": "Pending"}), 1)
		frappe.set_user(self.t.supervisor)  # the asker's own service can't approve it
		self.assertRaises(frappe.PermissionError, join_requests.decide, req[0].name, 1)
		frappe.db.rollback(save_point="ss_join_wait")

	def test_approving_adds_him_and_rejecting_does_not(self):
		frappe.db.savepoint("ss_join_decide")
		self.ask()
		name = frappe.get_all("Servant Join Request", {"servant": self.t.joiner, "status": "Pending"}, pluck="name")[0]
		frappe.set_user(self.t.prep_sup)
		self.assertEqual([x["name"] for x in join_requests.get_requests("Service", self.t.a_prep)["pending"]], [name])
		join_requests.decide(name, 1)
		frappe.set_user("Administrator")
		self.assertTrue(self.placed())
		self.assertTrue(frappe.db.exists("SS Notification", {"user": self.t.supervisor, "ref_name": name}))
		frappe.db.rollback(save_point="ss_join_decide")

		frappe.db.savepoint("ss_join_reject")
		self.ask()
		name = frappe.get_all("Servant Join Request", {"servant": self.t.joiner, "status": "Pending"}, pluck="name")[0]
		frappe.set_user(self.t.prep_sup)
		join_requests.decide(name, 0)
		frappe.set_user("Administrator")
		self.assertFalse(self.placed())
		self.assertEqual(frappe.db.get_value("Servant Join Request", name, "status"), "Rejected")
		frappe.db.rollback(save_point="ss_join_reject")

	def test_whoever_supervises_his_service_adds_him_straight_away(self):
		frappe.db.savepoint("ss_join_direct")
		frappe.set_user(self.t.church_a)  # the church admin over both services
		hub._remember_found("Sunday School Servant", [self.t.joiner])
		r = hub.add_class_servant(self.t.c2, "Class Servant", servant=self.t.joiner)
		frappe.set_user("Administrator")
		self.assertNotIn("pending", r)
		self.assertTrue(self.placed())
		frappe.db.rollback(save_point="ss_join_direct")

	def test_every_servant_has_the_list_but_only_approvers_decide(self):
		frappe.db.savepoint("ss_join_list")
		self.ask()
		get = lambda level, name: join_requests.get_requests(level, name)  # noqa: E731
		frappe.set_user(self.t.supervisor)  # the one who asked sees his own request, and cannot decide it
		own = get("Service", self.t.a_prep)
		self.assertEqual([r["can_decide"] for r in own["pending"]], [False])
		frappe.set_user(self.t.servant1)  # another servant: the list, but not this request
		self.assertEqual(get("Service", self.t.a_prep)["pending"], [])
		for who, level, name in ((self.t.prep_sup, "Service", self.t.a_prep), (self.t.church_a, "Church", self.t.ch_a),
								 (self.t.church_a, "Class", self.t.c2)):  # service, church and class each list it
			frappe.set_user(who)
			rows = get(level, name)["pending"]
			self.assertEqual([(r["servant"], r["can_decide"]) for r in rows], [(self.t.joiner, True)], level)
		frappe.set_user(self.t.supervisor)  # and the class's list shows him, undecided, to the one who asked
		self.assertEqual([r["can_decide"] for r in get("Class", self.t.c2)["pending"]], [False])
		frappe.db.rollback(save_point="ss_join_list")
