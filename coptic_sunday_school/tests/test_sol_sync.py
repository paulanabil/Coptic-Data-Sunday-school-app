"""The two-way Sons of Light sync's rules, without the network (the live checks against Sons of Light are in
sol_live.py, run by hand on dev with the test accounts)."""

from frappe.tests import UnitTestCase

from coptic_sunday_school import sol_sync as S


class TestMerge(UnitTestCase):
	def test_one_side_changed_goes_across(self):
		snap = {"name1": "a", "mobile": "1"}
		push, pull, agreed = S.merge({"name1": "b", "mobile": "1"}, {"name1": "a", "mobile": "2"}, snap, lambda: 1 / 0)
		self.assertEqual(push, {"name1": "b"})
		self.assertEqual(pull, {"mobile": "2"})
		self.assertEqual(agreed, {"name1": "b", "mobile": "2"})

	def test_both_changed_newer_wins(self):
		snap = {"name1": "a"}
		self.assertEqual(S.merge({"name1": "b"}, {"name1": "c"}, snap, lambda: True)[0], {"name1": "b"})
		self.assertEqual(S.merge({"name1": "b"}, {"name1": "c"}, snap, lambda: False)[1], {"name1": "c"})

	def test_same_change_both_sides_is_no_conflict(self):
		self.assertEqual(S.merge({"x": "b"}, {"x": "b"}, {"x": "a"}, lambda: 1 / 0), ({}, {}, {"x": "b"}))

	def test_both_changed_and_one_emptied_keeps_the_value(self):
		snap = {"x": "a", "y": "a"}
		push, pull, agreed = S.merge({"x": "", "y": "mine"}, {"x": "theirs", "y": ""}, snap, lambda: 1 / 0)
		self.assertEqual((push, pull, agreed), ({"y": "mine"}, {"x": "theirs"}, {"x": "theirs", "y": "mine"}))
		self.assertEqual(S.merge({"x": ""}, {"x": "a"}, {"x": "a"}, lambda: 1 / 0)[0], {"x": ""})  # one side only: emptied

	def test_first_sync_sons_of_light_wins_unless_empty(self):
		push, pull, _ = S.merge({"a": "ours", "b": "ours", "c": ""}, {"a": "theirs", "b": "", "c": "theirs"}, None, lambda: 1 / 0)
		self.assertEqual(push, {"b": "ours"})
		self.assertEqual(pull, {"a": "theirs", "c": "theirs"})


class TestSets(UnitTestCase):
	def test_adds_and_removals_from_both_sides_stand(self):
		# we left 1 and joined 3; they joined 4
		self.assertEqual(S.merge_sets({"2", "3"}, {"1", "2", "4"}, ["1", "2"]), {"2", "3", "4"})

	def test_first_sync_is_sons_of_light(self):
		self.assertEqual(S.merge_sets({"1"}, {"2"}, None), {"2"})
		self.assertEqual(S.merge_sets({"1"}, set(), None), set())


class TestMarks(UnitTestCase):
	def test_ours_only_marks_on_first_sync_are_not_sent(self):
		push, pull, agreed = S.merge_marks({"s:1": False, "s:2": True}, {"s:2": False, "s:3": True}, None, lambda: 1 / 0)
		self.assertEqual(push, {})
		self.assertEqual(pull, {"s:2": False, "s:3": True})
		self.assertEqual(agreed, {"s:1": False, "s:2": False, "s:3": True})

	def test_a_mark_agreed_to_stay_ours_only_is_not_resent(self):
		self.assertEqual(S.merge_marks({"s:1": False}, {}, {"s:1": False}, lambda: 1 / 0)[0], {})

	def test_a_new_mark_here_is_sent(self):
		self.assertEqual(S.merge_marks({"s:1": True}, {}, {}, lambda: 1 / 0)[0], {"s:1": True})
		self.assertEqual(S.merge_marks({"s:1": True}, {"s:1": False}, {"s:1": False}, lambda: 1 / 0)[0], {"s:1": True})

	def test_two_servants_marked_differently_he_came(self):
		# a new meeting taken on both sides: one marked him present, the other absent
		self.assertEqual(S.merge_marks({"s:1": True}, {"s:1": False}, {}, lambda: 1 / 0)[:2], ({"s:1": True}, {}))
		self.assertEqual(S.merge_marks({"s:1": False}, {"s:1": True}, {}, lambda: 1 / 0)[:2], ({}, {"s:1": True}))

	def test_a_mark_changed_there_comes_here(self):
		self.assertEqual(S.merge_marks({"s:1": True}, {"s:1": False}, {"s:1": True}, lambda: 1 / 0)[1], {"s:1": False})


class TestValues(UnitTestCase):
	def test_sons_of_light_profile_compares_like_ours(self):
		u = {"name1": "مجدي", "name2": "", "name3": None, "name4": "-", "gender": "m", "dob": "2015-01-01",
			 "mobile": "+201000000001", "email": "x.y@sol.com", "AddressData": {"addressName": "شارع"},
			 "parents": [{"relation": "f", "name": "", "mobile": None, "email": None},
						 {"relation": "f", "name": "أب", "mobile": "01000000002", "email": "A@B.com"},
						 {"relation": "o", "name": "خال", "mobile": None, "email": None}]}
		p = S.person_from_sol(u)
		self.assertEqual(p["name1"], "مجدى")  # Coptic Data writes a final ي as ى
		self.assertEqual((p["name2"], p["name3"], p["name4"]), ("", "", ""))
		self.assertEqual(p["email"], "")  # Sons of Light's placeholder is no e-mail
		self.assertEqual(p["father_name"], "اب")  # the blanked parent row is skipped
		self.assertEqual(p["father_email"], "a@b.com")
		self.assertEqual(p["father_mobile"], S._mobile("+201000000002"))
		self.assertEqual(p["parent_name"], "خال")
		self.assertEqual(p["mother_name"], "")

	def test_update_body_keeps_their_fields_and_clears_a_parent(self):
		d = {"id": 5, "name1": "a", "name2": "b", "name3": "c", "name4": "d", "email": "e@sol.com", "gender": "m", "dob": "2015-01-01",
			 "mobile": None, "grade_id": 7, "approved": True, "image_url": "x", "national_id": 9,
			 "address": {"name": "st", "area_id": 4, "area": {"city_id": 62}, "city": {"state_id": 8}, "state": {"country_id": 1}},
			 "parents": [{"id": 11, "relation": "f", "name": "أب", "mobile": "+201", "email": None},
						 {"id": 12, "relation": "m", "name": "أم", "mobile": None, "email": None}]}
		b = S._user_body(d, 8, "11460", {"name4": "", "father_name": "", "father_mobile": "", "mother_mobile": "+2012"})
		self.assertEqual((b["name1"], b["name4"], b["national_id"], b["email"]), ("a", None, 9, "e@sol.com"))
		self.assertEqual((b["area_id"], b["city_id"], b["state_id"], b["country_id"]), (4, 62, 8, 1))
		father = next(p for p in b["parents_data"] if p["relation"] == "f")
		self.assertEqual((father["id"], father["name"], father["mobile"]), ("11", "", None))
		mother = next(p for p in b["parents_data"] if p["relation"] == "m")
		self.assertEqual((mother["name"], mother["mobile"]), ("أم", "+2012"))

	def test_no_email_logins_compare_as_no_email(self):
		self.assertEqual([S._email(v) for v in ("abanob..60@sol.com", "201000000001@mobile.invalid", " A@B.com ", None)],
						 ["", "", "a@b.com", ""])

	def test_email_taken_is_told_apart(self):
		taken = "create_user: HTTP 422: {'message': 'The given data was invalid.', 'errors': {'email': ['A user with the email \"t@t.com\" already exists in the system']}}"
		self.assertTrue(S._email_taken(Exception(taken)))
		self.assertFalse(S._email_taken(Exception("create_user: HTTP 422: {'errors': {'mobile': ['invalid']}}")))
		self.assertFalse(S._email_taken(Exception("HTTP 500")))

	def test_visit_notes(self):
		self.assertEqual(S._notes("Visit (type 3)"), "")
		self.assertEqual(S._notes("كلمته (not reached)"), "كلمته")
		self.assertEqual(S._notes("-"), "")
