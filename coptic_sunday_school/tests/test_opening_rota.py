"""The opening lesson rota: on by default, and the service chooses whether it belongs to the whole service or to each class."""

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school import features
from coptic_sunday_school.follow_up import opening_rota as rota
from coptic_sunday_school.permissions import clear_scope_cache
from coptic_sunday_school.tests.test_scope_permissions import build_scope_fixtures


class TestOpeningRota(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()
		clear_scope_cache()

	def setUp(self):
		frappe.set_user("Administrator")
		self.service = frappe.db.get_value("Sunday School Class", self.t.c1, "service")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Feature Setting", {"level": "Service", "scope": self.service, "feature": "opening_rota"})
		features.forget()

	def test_on_by_default_and_belongs_to_the_service(self):
		self.assertTrue(features.on(self.t.c1, "opening_rota"))
		self.assertFalse(rota.per_class(self.service))
		self.assertEqual(rota._key(self.t.c1), self.service)

	def test_a_service_can_make_it_one_per_class(self):
		features._upsert("Service", self.service, "opening_rota", None, {"scope": "class"})
		features.forget()
		self.assertTrue(rota.per_class(self.service))
		self.assertEqual(rota._key(self.t.c1), self.t.c1)
		in_class = set(frappe.get_all("Servant Assignment", {"class": self.t.c1, "is_active": 1}, pluck="servant"))
		self.assertTrue(set(rota._servants(self.t.c1)) <= in_class)
