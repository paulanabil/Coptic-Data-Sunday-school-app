"""A priest's name is shown with his title everywhere (person.with_title, the servant's display_name)."""

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school.permissions import clear_scope_cache
from coptic_sunday_school.person import with_title
from coptic_sunday_school.tests.test_scope_permissions import P, _ins, build_scope_fixtures, place


class TestTitles(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()

	def test_with_title(self):
		self.assertEqual(with_title("القمص", "بولس جرجس"), "القمص بولس جرجس")
		self.assertEqual(with_title("القمص", "القمص بولس"), "القمص بولس")  # not twice
		self.assertEqual(with_title("Mr", "Paul George"), "Paul George")  # Mr / Mrs are not shown

	def test_a_priest_is_shown_with_his_title_and_a_new_title_reaches_the_copies(self):
		frappe.set_user("Administrator")
		sv = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}Father Test", "title": "القس"})
		self.assertEqual(sv.display_name, f"القس {sv.full_name}")
		a = place(sv.name, "Class Servant", self.t.c1)
		clear_scope_cache()
		self.assertEqual(frappe.db.get_value("Servant Assignment", a.name, "servant_name"), sv.display_name)
		sv.reload()
		sv.title = "القمص"
		sv.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Servant Assignment", a.name, "servant_name"), f"القمص {sv.full_name}")
		from coptic_sunday_school.student_page import _servants

		names = [s["full_name"] for s in _servants(frappe._dict(name=self.t.c1))]
		self.assertIn(f"القمص {sv.full_name}", names)
