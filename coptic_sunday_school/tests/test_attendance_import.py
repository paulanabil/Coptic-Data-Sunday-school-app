from frappe.tests import IntegrationTestCase

from coptic_sunday_school import attendance_import as ai


class TestAttendanceImport(IntegrationTestCase):
	def test_cells(self):
		self.assertEqual(ai._cell("15:24"), ("Present", "15:24:00"))
		self.assertEqual(ai._cell("X"), ("Absent", None))
		self.assertIsNone(ai._cell(None))
		self.assertIsNone(ai._cell("None"))
		with self.assertRaises(ValueError):
			ai._cell("??")

	def test_match(self):
		people = {ai._key("ادم سامى رياض"): "a", ai._key("بولا نبيل صبرى"): "b"}
		self.assertEqual(ai._match("ادم سامي رياض", people), "a")  # ى / ي
		self.assertIsNone(ai._match("شخص آخر تماما", people))
