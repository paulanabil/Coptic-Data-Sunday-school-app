"""Attendance from a photo (face_attendance.py): matching with made-up face numbers, and what Save keeps. The models
themselves are not run here (they are checked on dev with real photos)."""

import numpy as np

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school import face_attendance as fa
from coptic_sunday_school import features
from coptic_sunday_school.permissions import clear_scope_cache
from coptic_sunday_school.tests.test_scope_permissions import build_scope_fixtures


def switch(klass, on):
	"""The class's own setting on the Features page."""
	frappe.set_user("Administrator")
	features._upsert("Class", klass, "face_attendance", on, {})
	features.forget()


def person(seed):
	"""A made-up 'face': a fixed random direction."""
	return np.random.default_rng(seed).normal(size=128).astype("float32")


def near(v, closeness):
	"""A vector whose cosine with `v` is about `closeness`."""
	other = np.random.default_rng(999).normal(size=128).astype("float32")
	other -= other @ v / (v @ v) * v  # at right angles to v
	return v / np.linalg.norm(v) * closeness + other / np.linalg.norm(other) * (1 - closeness ** 2) ** 0.5


class TestMatching(IntegrationTestCase):
	def test_a_known_face_is_confident_and_a_stranger_is_unknown(self):
		samples = {"A": [person(1)], "B": [person(2)], "C": [person(3)]}
		out = fa.match_faces([near(person(2), 0.9), person(77)], samples)
		self.assertEqual(out[0]["state"], "confident")
		self.assertEqual(out[0]["suggestions"][0][0], "B")
		self.assertEqual(out[1]["state"], "unknown")

	def test_a_middling_score_is_only_a_suggestion(self):
		out = fa.match_faces([near(person(1), 0.35)], {"A": [person(1)], "B": [person(2)]})
		self.assertEqual(out[0]["state"], "unsure")
		self.assertEqual(out[0]["suggestions"][0][0], "A")

	def test_two_close_students_are_not_confident(self):
		twin = near(person(1), 0.9)
		out = fa.match_faces([near(person(1), 0.95)], {"A": [person(1)], "B": [twin]})
		self.assertEqual(out[0]["state"], "unsure")  # not far enough ahead of the runner-up
		self.assertEqual({s for s, _ in out[0]["suggestions"]}, {"A", "B"})

	def test_one_face_per_student_the_closer_keeps_him(self):
		out = fa.match_faces([near(person(1), 0.8), near(person(1), 0.95)], {"A": [person(1)], "B": [person(2)]})
		self.assertEqual([o["state"] for o in out], ["unsure", "confident"])

	def test_a_student_is_scored_by_his_best_sample(self):
		out = fa.match_faces([person(5)], {"A": [person(1), person(5)], "B": [person(2)]})
		self.assertEqual(out[0]["suggestions"][0][0], "A")

	def test_no_samples_or_no_faces(self):
		self.assertEqual(fa.match_faces([person(1)], {})[0]["state"], "unknown")
		self.assertEqual(fa.match_faces([], {"A": [person(1)]}), [])


class TestSamples(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()
		clear_scope_cache()

	def setUp(self):
		frappe.set_user("Administrator")
		self.klass = self.t.c1
		self.student = self.t.students[1][0]
		switch(self.klass, 1)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Student Face Sample", {"student": ["in", [s for s, _ in self.t.students.values()]]})
		switch(self.klass, 0)

	def stash(self, vectors, klass=None):
		token = f"t{len(vectors)}{id(vectors)}"
		frappe.cache.set_value(fa._cache_key(token), {"klass": klass or self.klass, "embeddings": [fa._encode(v) for v in vectors]},
							   expires_in_sec=60)
		return token

	def count(self):
		return frappe.db.count("Student Face Sample", {"student": self.student})

	def test_confirmed_faces_become_samples_and_the_token_is_used_up(self):
		token = self.stash([person(1), person(2)])
		fa.commit(self.klass, [{"token": token, "assign": {"0": self.student}}])
		self.assertEqual(self.count(), 1)
		self.assertIsNone(frappe.cache.get_value(fa._cache_key(token)))

	def test_a_nearly_identical_face_adds_nothing(self):
		fa.commit(self.klass, [{"token": self.stash([person(1)]), "assign": {"0": self.student}}])
		fa.commit(self.klass, [{"token": self.stash([near(person(1), 0.97), person(9)]), "assign": {"0": self.student}}])
		self.assertEqual(self.count(), 1)

	def test_only_the_latest_samples_are_kept(self):
		for i in range(fa.SAMPLES_PER_STUDENT + 3):
			fa.commit(self.klass, [{"token": self.stash([person(100 + i)]), "assign": {"0": self.student}}])
		self.assertEqual(self.count(), fa.SAMPLES_PER_STUDENT)

	def test_another_class_students_and_other_classes_photos_are_refused(self):
		stranger = self.t.students[2][0]  # in C2, not C1
		fa.commit(self.klass, [{"token": self.stash([person(1)]), "assign": {"0": stranger}}])
		fa.commit(self.klass, [{"token": self.stash([person(2)], klass=self.t.c2), "assign": {"0": self.student}}])
		self.assertEqual(frappe.db.count("Student Face Sample", {"student": ["in", [stranger, self.student]]}), 0)

	def test_nothing_is_kept_when_the_class_has_it_switched_off(self):
		switch(self.klass, 0)
		fa.commit(self.klass, [{"token": self.stash([person(1)]), "assign": {"0": self.student}}])
		self.assertEqual(self.count(), 0)

	def test_forget_removes_a_students_samples(self):
		fa.commit(self.klass, [{"token": self.stash([person(1)]), "assign": {"0": self.student}}])
		fa.forget(self.klass, self.student)
		self.assertEqual(self.count(), 0)

	def test_a_photo_is_turned_upright_and_kept_small(self):
		import io
		from PIL import Image
		buf = io.BytesIO()
		Image.new("RGB", (4000, 2000), "white").save(buf, "JPEG")
		from coptic_sunday_school import face_worker
		bgr = face_worker.read_photo(buf.getvalue())
		self.assertEqual(max(bgr.shape[:2]), face_worker.MAX_SIDE)
		with self.assertRaises(ValueError):
			face_worker.read_photo(b"not a photo")
		with self.assertRaises(frappe.ValidationError):
			fa.find_faces(b"not a photo")  # the worker process says so, and the servant is told


class TestPhotoToSave(IntegrationTestCase):
	"""The whole way through, as a class servant: photo → faces → review → Save ticks the student and teaches his face."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()
		clear_scope_cache()

	def tearDown(self):
		frappe.set_user("Administrator")
		switch(self.t.c1, 0)

	def test_photo_review_and_save(self):
		import base64
		from unittest.mock import patch

		from coptic_sunday_school.attendance.doctype.sunday_school_meeting.sunday_school_meeting import SundaySchoolMeeting
		from coptic_sunday_school.attendance.page.take_attendance import take_attendance as ta

		t = self.t
		student, other = t.students[1][0], "STU-NOBODY"
		switch(t.c1, 1)
		frappe.set_user(t.servant1)
		# the class's board says the photo button is there
		with patch.object(ta, "check_meeting_time"):
			self.assertTrue(ta.load(t.c1, "2026-08-22", None, "Students")["face_attendance"])
			with patch.object(fa, "find_faces", return_value=[(person(1), b"crop1"), (person(2), b"crop2")]):
				res = fa.recognize(t.c1, "2026-08-22", None, base64.b64encode(b"a photo").decode())
		self.assertEqual([f["id"] for f in res["faces"]], [0, 1])
		self.assertEqual({f["state"] for f in res["faces"]}, {"unknown"})  # nobody has been learned yet
		self.assertEqual(base64.b64decode(res["faces"][0]["crop"]), b"crop1")
		# the servant says face 0 is the student; Save ticks him and keeps his face numbers
		with patch.object(ta, "check_meeting_time"), patch.object(SundaySchoolMeeting, "is_over", return_value=False):
			m = ta.save(t.c1, "2026-08-22", None, "Students", frappe.as_json([student]), None,
						frappe.as_json([{"token": res["token"], "assign": {"0": student, "1": other}}]))
		self.assertEqual({p["name"]: p["status"] for p in m["people"]}[student], "Present")
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count("Student Face Sample", {"student": student}), 1)  # "1": a stranger, not kept
		# the next photo knows him
		frappe.set_user(t.servant1)
		with patch.object(ta, "check_meeting_time"), patch.object(fa, "find_faces", return_value=[(near(person(1), 0.95), b"c")]):
			again = fa.recognize(t.c1, "2026-08-22", None, base64.b64encode(b"x").decode())
		self.assertEqual((again["faces"][0]["state"], again["faces"][0]["suggestions"][0]["student"]), ("confident", student))

	def test_a_class_without_it_refuses_a_photo(self):
		import base64

		frappe.set_user(self.t.servant1)
		with self.assertRaises(frappe.ValidationError):
			fa.recognize(self.t.c1, "2026-08-22", None, base64.b64encode(b"x").decode())
