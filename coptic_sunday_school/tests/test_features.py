"""Class and service settings (features.py)."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from coptic_sunday_school import features, ledger
from coptic_sunday_school.follow_up.doctype.lesson_leader_excuse import lesson_leader_excuse as ex
from coptic_sunday_school.permissions import clear_scope_cache
from coptic_sunday_school.tests.test_scope_permissions import P, _ins, _user, build_scope_fixtures, place


class TestFeatures(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()
		cls.sup_user, cls.serv_user = _user("ftsup"), _user("ftserv")
		sup = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}ftsup", "user": cls.sup_user}).name
		place(sup, "Class Supervisor", cls.t.c1)
		sv = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}ftserv", "user": cls.serv_user}).name
		place(sv, "Class Servant", cls.t.c1)
		clear_scope_cache()

	def setUp(self):
		frappe.set_user("Administrator")
		features.forget()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Feature Setting")
		frappe.db.delete("Setting Change Request")
		frappe.db.delete("Sunday School Meeting", {"class": self.t.c1})
		frappe.db.delete("Points Transaction", {"class": self.t.c1})
		frappe.db.delete("Class Points", {"class": self.t.c1})
		frappe.db.set_value("Sunday School Class", self.t.c1, {"streak_length": 0, "streak_bonus_points": 0, "points_per_attendance": 0,
															   "weekly_points_limit": 10})
		features.forget()

	def test_everything_is_on_until_changed_and_a_class_follows_its_service(self):
		c1, svc = self.t.c1, self.t.a_primary
		self.assertTrue(features.on(c1, "followup"))
		features.save_setting("Service", svc, "followup", enabled=0)
		features.forget()
		self.assertFalse(features.on(c1, "followup"))  # the service's default reaches the class
		self.assertFalse(features.on(self.t.c2, "followup"))
		self.assertTrue(features.on(self.t.c4, "followup"))  # another service
		features.save_setting("Class", c1, "followup", enabled=1)
		features.forget()
		self.assertTrue(features.on(c1, "followup"))  # the class's own choice wins
		self.assertFalse(features.on(self.t.c2, "followup"))
		features.reset_setting("Class", c1, "followup")
		features.forget()
		self.assertFalse(features.on(c1, "followup"))

	def test_a_feature_needing_another_goes_off_with_it_and_options_are_checked(self):
		c1 = self.t.c1
		features.save_setting("Class", c1, "rota", enabled=0)
		features.forget()
		self.assertFalse(features.on(c1, "excuse"))
		self.assertFalse(features.on(c1, "reminders"))
		features.save_setting("Class", c1, "rota", enabled=1)
		features.save_setting("Class", c1, "excuse", options={"cutoff_days": 2})
		features.forget()
		self.assertEqual(features.opt(c1, "excuse", "cutoff_days"), 2)
		self.assertEqual(features.opt(self.t.c2, "excuse", "cutoff_days"), 1)  # the default
		with self.assertRaises(frappe.ValidationError):
			features.save_setting("Class", c1, "excuse", options={"cutoff_days": 99})
		with self.assertRaises(frappe.ValidationError):
			features.save_setting("Class", c1, "excuse", options={"nope": 1})

	def test_only_a_supervisor_changes_the_settings(self):
		frappe.set_user(self.serv_user)
		with self.assertRaises(frappe.PermissionError):
			features.save_setting("Class", self.t.c1, "followup", enabled=0)
		frappe.set_user(self.sup_user)
		features.save_setting("Class", self.t.c1, "followup", enabled=0)
		with self.assertRaises(frappe.PermissionError):
			features.save_setting("Class", self.t.c3, "followup", enabled=0)  # not his class

	def test_a_switched_off_excuse_refuses_and_the_points_rules_are_enforced(self):
		c1 = self.t.c1
		features.save_setting("Class", c1, "excuse", enabled=0)
		features.forget()
		with self.assertRaises(frappe.ValidationError):
			ex.excuse(c1)
		stu = next(iter(self.t.students.values()))[0]
		features.save_setting("Class", c1, "points", options={"allow_minus": 0})
		features.forget()
		with self.assertRaises(frappe.ValidationError):
			ledger.award(stu, c1, -5, source="Manual")
		ledger.award(stu, c1, 5, source="Manual")
		features.save_setting("Class", c1, "points", enabled=0)
		features.forget()
		with self.assertRaises(frappe.ValidationError):
			ledger.award(stu, c1, 5, source="Manual")

	def test_the_points_options_are_the_class_fields_and_a_service_sets_them_for_its_classes(self):
		c1, c2 = self.t.c1, self.t.c2
		features.save_setting("Class", c1, "points", options={"streak_length": 4, "streak_bonus_points": 20, "points_per_attendance": 2})
		self.assertEqual(frappe.db.get_value("Sunday School Class", c1, ["streak_length", "streak_bonus_points", "points_per_attendance"]), (4, 20, 2))
		# a service's settings are the same as a class's (2026-11-20): its value goes to its classes, except one's own
		features.save_setting("Service", self.t.a_primary, "points", options={"streak_length": 3})
		self.assertEqual(frappe.db.get_value("Sunday School Class", c2, "streak_length"), 3)
		self.assertEqual(frappe.db.get_value("Sunday School Class", c1, "streak_length"), 4)  # C1 set its own
		got = features.get_settings("Class", c1)
		points = next(i for g in got["groups"] for i in g["items"] if i["key"] == "points")
		self.assertEqual(next(o["value"] for o in points["options"] if o["key"] == "streak_bonus_points"), 20)
		svc = features.get_settings("Service", self.t.a_primary)
		self.assertTrue(any(o["key"] == "streak_length" for g in svc["groups"] for i in g["items"] for o in i["options"]))
		frappe.db.set_value("Sunday School Class", c2, "streak_length", 0)

	def test_a_preset_switches_features_and_perfect_attendance_pays_once(self):
		c1 = self.t.c1
		features.apply_preset("Class", c1, "simple")
		features.forget()
		self.assertTrue(features.on(c1, "attendance"))
		self.assertFalse(features.on(c1, "rota"))
		features.apply_preset("Class", c1, "full")
		features.forget()
		self.assertTrue(features.on(c1, "rota"))

	def test_a_meeting_pays_both_the_points_for_attending_and_the_streak_bonus(self):
		c1 = self.t.c1
		stu = list(self.t.students.values())[0][0]
		frappe.db.set_value("Sunday School Class", c1, {"points_per_attendance": 2, "streak_length": 2, "streak_bonus_points": 5})
		frappe.get_doc("Sunday School Class", c1).reload()
		frappe.clear_document_cache("Sunday School Class", c1)
		for day in (add_days(today(), -14), add_days(today(), -7)):
			m = frappe.get_doc({"doctype": "Sunday School Meeting", "class": c1, "meeting_date": day, "status": "Submitted",
								"students": [{"student": stu, "status": "Present"}]})
			m.flags.ignore_permissions = True
			m.insert()
		self.assertEqual(ledger.balance(stu, c1), 2 + 2 + 5)  # 2 per meeting, and the bonus at the second in a row

	def test_the_weekly_limit_is_for_the_whole_class(self):
		c1 = self.t.c1
		frappe.db.set_value("Sunday School Class", c1, "weekly_points_limit", 10)
		frappe.clear_document_cache("Sunday School Class", c1)
		stu = [v[0] for v in self.t.students.values()]
		ledger.award(stu[0], c1, 6, source="Manual")
		enrol = self.t.students  # only one student is in C1: the limit is the class's, so the same student shows it
		with self.assertRaises(frappe.ValidationError):
			ledger.award(stu[0], c1, 6, source="Manual")
		ledger.award(stu[0], c1, 4, source="Manual")  # exactly the limit

	def test_the_class_points_can_be_switched_off(self):
		c1 = self.t.c1
		frappe.get_doc({"doctype": "Class Points", "class": c1, "points": 5}).insert()
		features.save_setting("Class", c1, "class_points", enabled=0)
		features.forget()
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "Class Points", "class": c1, "points": 5}).insert()

	def test_without_a_servant_per_student_the_followup_opens_on_the_whole_class(self):
		from coptic_sunday_school import hub

		c1 = self.t.c1
		self.assertEqual(hub.get_followups(c1)["scope"], "mine")
		features.save_setting("Class", c1, "servant_followup", enabled=0)
		features.forget()
		got = hub.get_followups(c1, "mine")
		self.assertEqual((got["scope"], got["per_servant"]), ("rest", False))
		self.assertEqual(len(got["students"]), 1)  # the class's student, with no servant named
		self.assertIsNone(got["students"][0]["servant"])

	def test_a_class_supervisors_change_to_what_the_service_set_waits_for_approval(self):
		c1, svc = self.t.c1, self.t.a_primary
		frappe.set_user(self.t.supervisor)  # the service supervisor
		features.save_setting("Service", svc, "gifts", enabled=0)
		features.save_setting("Service", svc, "points", options=frappe.as_json({"weekly_points_limit": 20}))
		self.assertEqual(frappe.db.get_value("Sunday School Class", c1, "weekly_points_limit"), 20)  # a points rule too
		self.assertFalse(features.on(c1, "gifts"))
		frappe.set_user(self.sup_user)  # the class supervisor
		self.assertTrue(features.get_settings("Class", c1)["needs_approval"])
		r = features.save_setting("Class", c1, "gifts", enabled=1)
		self.assertEqual(r["asked"], 1)
		features.forget()
		self.assertFalse(features.on(c1, "gifts"))  # not yet
		self.assertTrue(next(i for g in r["groups"] for i in g["items"] if i["key"] == "gifts")["pending"])
		self.assertEqual(features.save_setting("Class", c1, "points", options=frappe.as_json({"weekly_points_limit": 5}))["asked"], 1)
		self.assertEqual(frappe.db.get_value("Sunday School Class", c1, "weekly_points_limit"), 20)
		# what the service never set changes at once
		self.assertFalse(features.save_setting("Class", c1, "absence_alert", enabled=1).get("asked"))
		features.forget()
		self.assertTrue(features.on(c1, "absence_alert"))
		# the service supervisor sees both and approves one, refuses the other
		frappe.set_user(self.t.supervisor)
		reqs = {q["feature"]: q["name"] for q in features.get_settings("Service", svc)["requests"]}
		self.assertEqual(len(reqs), 2)
		gifts_req = frappe.get_all("Setting Change Request", {"class": c1, "feature": "gifts", "status": "Pending"}, pluck="name")[0]
		points_req = frappe.get_all("Setting Change Request", {"class": c1, "feature": "points", "status": "Pending"}, pluck="name")[0]
		features.decide_request(gifts_req, 1)
		features.decide_request(points_req, 0)
		features.forget()
		self.assertTrue(features.on(c1, "gifts"))
		self.assertEqual(frappe.db.get_value("Sunday School Class", c1, "weekly_points_limit"), 20)
		self.assertEqual(features.get_settings("Service", svc)["requests"], [])
		with self.assertRaises(frappe.ValidationError):
			features.decide_request(gifts_req, 1)  # answered once
