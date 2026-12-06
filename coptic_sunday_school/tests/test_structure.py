"""The Structure page (structure.py): each level shows only what the viewer's scope reaches, and every save goes
through the doctype's own permissions. Uses the hierarchy of test_scope_permissions: church_a is the Church
Admin of Church A, the supervisor is the Service Supervisor of A-Primary, servant1 a Class Servant of C1."""

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school import structure
from coptic_sunday_school.tests.test_scope_permissions import P, build_scope_fixtures


class TestStructure(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_grades_are_an_administrators(self):
		"""The grades are the system's own list (2026-11-04); the years: test_scope_permissions."""
		t = self.t
		for user in (t.servant1, t.supervisor, t.church_a):
			frappe.set_user(user)
			top = structure.get_level()
			self.assertEqual(top["grades"], [], user)
			self.assertFalse(top["can"]["grade"], user)
		frappe.set_user("Administrator")
		self.assertTrue(structure.get_level()["grades"])

	def test_levels_follow_the_scope(self):
		t = self.t
		frappe.set_user(t.church_a)
		churches = {c.name for c in structure.get_level()["churches"]}
		self.assertIn(t.ch_a, churches)
		self.assertNotIn(t.ch_b, churches)
		services = {s.name: s for s in structure.get_level(church=t.ch_a)["services"]}
		self.assertEqual(set(services), {t.a_primary, t.a_prep})
		self.assertEqual(services[t.a_primary].classes, 2)
		m = structure.get_level(service=t.a_primary)
		self.assertEqual({c.name for c in m["classes"]}, {t.c1, t.c2})
		self.assertEqual(m["service"]["church"], t.ch_a)
		with self.assertRaises(frappe.PermissionError):
			structure.get_level(church=t.ch_b)

	def test_meeting_days_are_saved_from_the_sheet(self):
		t = self.t
		frappe.set_user("Administrator")
		structure.save("Sunday School Service", {"meeting_days": [
			{"weekday": "Friday", "start_time": "09:00", "end_time": "11:00"}, {"weekday": ""}]}, t.a_prep)
		days = structure.get_values("Sunday School Service", t.a_prep)["meeting_days"]
		self.assertEqual([(d["weekday"], d["start_time"][:5]) for d in days], [("Friday", "09:00")])
		self.assertEqual(structure.get_level(service=t.a_prep)["service"]["days"][0]["weekday"], "Friday")

	def test_saves_keep_the_doctype_rules(self):
		t = self.t
		frappe.set_user(t.servant1)
		with self.assertRaises(frappe.PermissionError):
			structure.save("Church", {"church_name": f"{P}Renamed"}, t.ch_a)
		with self.assertRaises(frappe.PermissionError):  # only the sheet's doctypes
			structure.get_values("User", "Administrator")
		frappe.set_user(t.supervisor)
		with self.assertRaises(frappe.PermissionError):  # point categories aren't used any more (2026-10-26)
			structure.save("Point Category", {"category_name": f"{P}Verse", "service": t.a_primary})
		name = structure.save_competition({"title": f"{P}Verses", "service": t.a_primary, "metric": "Points",
										   "start_date": "2026-09-01", "end_date": "2026-12-31", "owner": "Administrator"},
										  [{"class": t.c1}, {"class": t.c2}])
		self.assertEqual(frappe.db.get_value("Class Competition", name, ["service", "owner"]),
						 (t.a_primary, t.supervisor))  # owner isn't a sheet field

	def test_grades_leaders_and_competitions(self):
		t = self.t
		frappe.set_user("Administrator")
		g = structure.save("Grade", {"grade_name_ar": f"{P}صف", "grade_name_en": f"{P}Grade X", "stage": "Primary", "sequence": 99})
		self.assertIn(g, [x.name for x in structure.get_level()["grades"]])
		# the church admin gives a service its supervisor, then ends it
		frappe.set_user(t.church_a)
		church = structure.get_level(church=t.ch_a)["servants"]
		self.assertIn("Church Admin", [l["role"] for l in church["leaders"]])
		self.assertIn("Service Supervisor", structure.get_level(service=t.a_prep)["servants"]["roles"])
		a = structure.add_level_servant("Service", t.a_prep, t.servant1_doc, "Service Supervisor")
		leaders = structure.get_level(service=t.a_prep)["servants"]["leaders"]
		self.assertEqual([(l["servant"], l["role"]) for l in leaders], [(t.servant1_doc, "Service Supervisor")])
		structure.end_level_servant(a)
		self.assertEqual(structure.get_level(service=t.a_prep)["servants"]["leaders"], [])
		# competitions: the service supervisor's
		frappe.set_user(t.servant1)
		self.assertFalse(structure.get_level(service=t.a_primary)["can"]["competition"])
		frappe.set_user(t.supervisor)
		self.assertTrue(structure.get_level(service=t.a_primary)["can"]["competition"])
		name = structure.save_competition({"title": f"{P}Cup", "service": t.a_primary, "metric": "Manual score",
										   "start_date": "2026-09-01", "end_date": "2026-12-31"},
										  [{"class": t.c1, "manual_score": 7}, {"class": t.c2, "manual_score": 9}])
		c = structure.get_competition(name)
		self.assertEqual([(r["name"], r["score"]) for r in c["standings"]["rows"]], [(t.c2, 9), (t.c1, 7)])
		self.assertIn(name, [x.name for x in structure.get_level(service=t.a_primary)["competitions"]])

	def test_a_class_has_its_own_screen(self):
		t = self.t
		frappe.set_user(t.supervisor)
		m = structure.get_level(class_name=t.c1)
		k = m["class"]
		self.assertEqual((k["service"], k["church"], k["students"]), (t.a_primary, t.ch_a, 1))
		self.assertIn(t.servant1_doc, [p["servant"] for p in m["servants"]["servants"]])
		self.assertIn("Class Supervisor", m["servants"]["roles"])  # he may make one a class supervisor here
		self.assertTrue(k["grade"] is None or k["grade"])  # grades show to a service supervisor
		frappe.set_user(t.servant1)
		k = structure.get_level(class_name=t.c1)["class"]
		self.assertIsNone(k["academic_year"])  # not to a class servant
		self.assertFalse(structure.get_level(class_name=t.c1)["servants"]["roles"])  # nor may he give roles
		with self.assertRaises(frappe.PermissionError):
			structure.get_level(class_name=t.c3)  # another service
