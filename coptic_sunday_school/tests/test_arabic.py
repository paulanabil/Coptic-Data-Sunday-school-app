from frappe.tests import UnitTestCase

from coptic_sunday_school.arabic import normalize


class TestArabicNormalize(UnitTestCase):
	def test_rules(self):
		cases = {
			"أحمد": "احمد",
			"إبراهيم": "ابراهيم",
			"آمال": "امال",
			"ٱلله": "الله",
			"كنيسة": "كنيسه",
			"مجدي": "مجدى",  # final ي → ى
			"مينا": "مينا",  # middle ي stays
			"بيتر": "بيتر",
			"كيرلس": "كيرلس",
			"الصف الأول الابتدائي": "الصف الاول الابتدائى",
			"خدمة ابتدائي بنين": "خدمه ابتدائى بنين",
			"مِينَا": "مينا",  # tashkeel
			"مجدِي": "مجدى",  # vowel mark before the end doesn't block final ي
			"مـــينا": "مينا",  # tatweel
			"٠١٠٠١٢٣٤٥٦٧": "01001234567",
			"۰۱۲": "012",
			"Peter 12": "Peter 12",
			"مجدي، مينا": "مجدى، مينا",  # punctuation ends a word
			"": "",
		}
		for raw, want in cases.items():
			self.assertEqual(normalize(raw), want, raw)

	def test_idempotent_and_non_text(self):
		self.assertEqual(normalize(normalize("أحمد مجدي")), "احمد مجدى")
		self.assertIsNone(normalize(None))
		self.assertEqual(normalize(5), 5)
