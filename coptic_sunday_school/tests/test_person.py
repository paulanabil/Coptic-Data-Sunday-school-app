"""A profile's four names, required fields and e-mail rule (person.py), and the forgiving search (fuzzy.py)."""

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase

from coptic_sunday_school import fuzzy
from coptic_sunday_school.person import split_name
from coptic_sunday_school.tests.test_scope_permissions import P, _ins, build_scope_fixtures, sol_profile

PAULA = "بولا نبيل صبرى يواقيم"


class TestNames(UnitTestCase):
	def test_split_name(self):
		self.assertEqual(split_name(PAULA), ["بولا", "نبيل", "صبرى", "يواقيم"])
		self.assertEqual(split_name("  مينا   عادل  "), ["مينا", "عادل", "", ""])
		self.assertEqual(split_name("عبد المسيح بولس ابو سيفين جرجس"), ["عبد المسيح", "بولس", "ابو سيفين", "جرجس"])
		self.assertEqual(split_name("ا ب ج د هـ و"), ["ا", "ب", "ج", "د هـ و"])  # past the fourth joins it

	def test_fuzzy_words(self):
		text = fuzzy.words(PAULA)
		for typed in ("بلا بيل يواقي", "نبل صبرى واقيم", "بولا", "يواقيم بولا", "بولص"):
			self.assertTrue(fuzzy.score(fuzzy.words(typed), fuzzy.words("بولس " + PAULA)), typed)
		for typed in ("مينا", "بولا مينا"):
			self.assertFalse(fuzzy.score(fuzzy.words(typed), text), typed)
		self.assertTrue(fuzzy.score(["123456"], text + ["01012345678"], "01012345678"))  # digits inside a mobile


class TestPerson(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()

	def tearDown(self):
		frappe.set_user("Administrator")

	def student(self, **kw):
		return frappe.get_doc({"doctype": "Sunday School Student", "gender": "Female", "classes": [{"class": self.t.c1}], **kw})

	def test_four_names_make_the_full_name(self):
		s = self.student(first_name=f"{P}بولا", second_name=" نبيل ", third_name="صبرى", fourth_name="يواقيم",
						 address="Here", no_email=1)
		s.flags.confirmed_not_duplicate = True
		s.insert(ignore_permissions=True)
		self.assertEqual(s.full_name, f"{P}بولا نبيل صبرى يواقيم")
		s = self.student(full_name=f"{P}مينا عادل فهيم", address="Here", no_email=1)  # an older call or sheet
		s.flags.confirmed_not_duplicate = True
		s.insert(ignore_permissions=True)
		self.assertEqual((s.first_name, s.second_name, s.third_name, s.fourth_name), (f"{P}مينا", "عادل", "فهيم", None))

	def test_required_fields_and_email(self):
		base = {"first_name": f"{P}One", "second_name": "Two", "third_name": "Three", "address": "Here", "no_email": 1}
		for missing in ("second_name", "third_name", "gender", "address", "no_email"):
			s = self.student(**{k: v for k, v in base.items() if k != missing})
			if missing == "gender":
				s.gender = None
			s.flags.confirmed_not_duplicate = True
			with self.assertRaises(frappe.MandatoryError, msg=missing):
				s.insert(ignore_permissions=True)
		s = self.student(**{**base, "no_email": 0, "email": "not-an-email"})
		s.flags.confirmed_not_duplicate = True
		with self.assertRaises(frappe.ValidationError):
			s.insert(ignore_permissions=True)

	def test_a_login_by_email_or_with_no_email_by_mobile(self):
		names = {"second_name": "Two", "third_name": "Three", "address": "Here"}
		without = self.student(first_name=f"{P}Nomail", no_email=1, email="dropped@example.com", mobile="01000055501", **names)
		without.flags.confirmed_not_duplicate = True
		without.insert(ignore_permissions=True)
		self.assertEqual(without.user, "201000055501@mobile.invalid")  # "Has no e-mail": his mobile signs him in (2026-11-18)
		self.assertFalse(without.email)  # "Has no e-mail" clears it
		email = f"{P}{frappe.generate_hash(length=8)}@example.com"
		with_email = self.student(first_name=f"{P}Mail", email=email.upper(), **names)
		with_email.flags.confirmed_not_duplicate = True
		with_email.insert(ignore_permissions=True)
		self.assertEqual((with_email.email, frappe.db.get_value("User", with_email.user, "email")), (email, email))

	def test_forgiving_search_everywhere(self):
		from coptic_sunday_school import directory
		from coptic_sunday_school.arabic import search_link

		s = _ins({"doctype": "Sunday School Student", "full_name": f"{P}x {PAULA}", "classes": [{"class": self.t.c1}]},
				 confirmed_not_duplicate=True).name
		for typed in ("بلا بيل يواقي", "نبل صبرى واقيم"):
			self.assertIn(s, fuzzy.names("Sunday School Student", typed), typed)
			self.assertIn(s, [r["value"] for r in search_link(doctype="Sunday School Student", txt=typed)], typed)
			self.assertIn(s, [p["name"] for p in directory.search(kind="Students", txt=typed)["people"]], typed)
			self.assertIn(s, fuzzy.search("Sunday School Student", typed), typed)
		self.assertNotIn(s, fuzzy.names("Sunday School Student", "بولا مينا"))
		self.assertIsNone(fuzzy.search("User", "بولا"))  # other apps' doctypes keep Frappe's search

	def test_older_profiles_are_split(self):
		from coptic_sunday_school.patches.v0_6.four_part_names import execute

		s = _ins({"doctype": "Sunday School Student", "full_name": f"{P}Old Name Here Too", "classes": [{"class": self.t.c1}]},
				 confirmed_not_duplicate=True).name
		frappe.db.set_value("Sunday School Student", s, {"first_name": None, "second_name": None, "third_name": None,
														 "fourth_name": None, "email": None, "no_email": 0})
		execute()
		self.assertEqual(frappe.db.get_value("Sunday School Student", s, ["first_name", "second_name", "third_name",
																		   "fourth_name", "no_email"]),
						 (f"{P}Old", "Name", "Here", "Too", 1))

	def test_activity_is_the_services_meeting_days(self):
		from coptic_sunday_school.utils import meeting_activity

		svc = _ins({"doctype": "Sunday School Service", "service_name": f"{P}Fridays", "church": self.t.ch_a,
					"meeting_days": [{"weekday": "Friday", "start_time": "10:00:00"}]}).name
		days = meeting_activity("Meeting Student Attendance", "student", self.t.students[1][0], [svc])
		self.assertTrue(days)
		self.assertEqual({frappe.utils.getdate(d).weekday() for d, _ in days}, {4})
		self.assertEqual(meeting_activity("Meeting Student Attendance", "student", self.t.students[1][0], []), [])


class TestSolForm(IntegrationTestCase):
	"""A student added from a class sheet or form has all Sons of Light's Add Student form asks for (2026-11-23)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()
		cls.full = sol_profile(cls.t)

	def tearDown(self):
		frappe.set_user("Administrator")

	def add(self, name, **values):
		from coptic_sunday_school import hub

		return hub.add_student(self.t.c1, first_name=f"{P}{name}", second_name="Sol", third_name="Form", gender="Male",
							   no_email=1, confirmed=1, values={**self.full, **values})

	def test_a_new_student_needs_all_the_form_asks(self):
		for missing in ("date_of_birth", "school_grade", "area", "address"):
			with self.assertRaises(frappe.MandatoryError, msg=missing):
				self.add(f"Miss {missing}", **{missing: None})
		with self.assertRaises(frappe.MandatoryError):
			self.add("Short Address", address="Short one")  # 15 letters at least
		with self.assertRaises(frappe.MandatoryError):
			self.add("No Mobile", mother_mobile=None)  # his own or a parent's
		with self.assertRaises(frappe.MandatoryError):
			self.add("Nameless Father", father_mobile="01000000998")  # a parent given needs his name
		name = self.add("Complete", father_mobile="01000000998", father_name="Abouna")["name"]
		doc = frappe.get_doc("Sunday School Student", name)
		places = self.t.sol_places
		# the area gives its city, state and country; the grade its educational system
		self.assertEqual((doc.city, doc.state, doc.country, doc.educational_system),
						 (places["city"], self.t.gov, "Egypt", places["system"]))

	def test_an_edit_is_checked_only_where_it_changes(self):
		s = frappe.get_doc({"doctype": "Sunday School Student", "first_name": f"{P}Older", "second_name": "Profile",
							"third_name": "Kid", "gender": "Male", "address": "Here", "no_email": 1, "classes": [{"class": self.t.c1}]})
		s.flags.confirmed_not_duplicate = True
		s.insert(ignore_permissions=True)  # not from a form: an import, the sync
		s.reload()
		s.notes = "Quiet"
		s.flags.sol_form = True
		s.save(ignore_permissions=True)  # his notes don't ask for his grade or places
		s.address = "Short"
		with self.assertRaises(frappe.MandatoryError):
			s.save(ignore_permissions=True)
		s.reload()
		s.area = self.full["area"]
		s.flags.sol_form = True
		s.save(ignore_permissions=True)  # an area fills its city, state and country
		s.area = None
		with self.assertRaises(frappe.MandatoryError):
			s.save(ignore_permissions=True)  # nor can a place be emptied

	def test_the_lists_follow_the_level_above(self):
		from coptic_sunday_school import sol_places

		other = _ins({"doctype": "City", "city_name": f"{P}Other City", "state": self.t.gov, "country": "Egypt"}).name
		_ins({"doctype": "Area", "area_name": f"{P}Other Area", "city": other, "state": self.t.gov, "country": "Egypt"})
		areas = sol_places.areas("Area", P, "area_name", 0, 20, {"city": self.t.sol_places["city"]})
		self.assertEqual([a[0] for a in areas], [self.t.sol_places["area"]])
		cities = {c[0] for c in sol_places.cities("City", P, "city_name", 0, 20, {"state": self.t.gov})}
		self.assertEqual(cities, {self.t.sol_places["city"], other})

	def test_search_before_adding(self):
		from coptic_sunday_school import hub

		name = self.add("Found Me", national_id="31501011234567")["name"]
		frappe.set_user(self.t.servant1)
		self.assertIn(name, [r["name"] for r in hub.search_students(self.t.c1, national_id="31501011234567")])

	def test_places_written_as_names_find_their_rows(self):
		s = frappe.get_doc({"doctype": "Sunday School Student", "first_name": f"{P}Named", "second_name": "Places",
							"third_name": "Kid", "gender": "Male", "address": "Here", "no_email": 1, "classes": [{"class": self.t.c1}],
							"state": frappe.db.get_value("Governorate", self.t.gov, "governorate_name"), "city": f"{P}City",
							"area": "Nowhere Street"})
		s.flags.confirmed_not_duplicate = True
		s.insert(ignore_permissions=True)  # as a church's sheet writes them
		self.assertEqual((s.state, s.city, s.area), (self.t.gov, self.t.sol_places["city"], None))
		self.assertIn("Nowhere Street", s.location_hints)

	def test_the_rules_can_be_turned_off_for_the_whole_system(self):
		frappe.db.savepoint("ss_rules")  # the class's fixtures stay
		settings = frappe.get_single("Sunday School Settings")
		settings.student_sol_form, settings.student_need_mobile, settings.student_min_address = 0, 0, 0
		settings.flags.ignore_mandatory = True
		settings.save(ignore_permissions=True)
		try:
			self.assertTrue(self.add("Few Fields", school_grade=None, area=None, country=None, mother_mobile=None,
									 address="Here")["name"])
		finally:
			frappe.db.rollback(save_point="ss_rules")
			frappe.clear_document_cache("Sunday School Settings", "Sunday School Settings")
