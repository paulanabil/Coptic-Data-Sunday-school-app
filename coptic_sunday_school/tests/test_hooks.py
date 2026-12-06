from frappe.tests import UnitTestCase

from coptic_sunday_school import hooks
from coptic_sunday_school.permissions import RULES


class TestHooks(UnitTestCase):
	def test_every_scoped_doctype_is_hooked(self):
		self.assertEqual(set(hooks.permission_query_conditions), set(RULES))
		self.assertEqual(set(hooks.has_permission), set(RULES) | {"SS Academic Year"})  # its own: has_year_permission
