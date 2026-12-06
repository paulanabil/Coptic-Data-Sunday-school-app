"""Gifts (gifts.py): listings, a student asking for one with his points, servants handing over, refusing and taking back."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school import features, gifts, ledger
from coptic_sunday_school.permissions import clear_scope_cache
from coptic_sunday_school.tests.test_scope_permissions import P, _ins, _user, build_scope_fixtures, place


class TestGifts(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.t = build_scope_fixtures()
		cls.other_user = _user("giftserv")
		cls.other = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}giftserv", "user": cls.other_user}).name
		place(cls.other, "Class Servant", cls.t.c1)
		clear_scope_cache()

	def setUp(self):
		frappe.set_user("Administrator")
		features.forget()
		self.student, self.student_user = self.t.students[1]
		ledger.award(self.student, self.t.c1, 10, source="Import", ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Gift Request", {"class": self.t.c1})
		frappe.db.delete("Gift Item", {"service": self.t.a_primary})
		frappe.db.delete("Points Transaction", {"class": self.t.c1})
		frappe.db.delete("Feature Setting")
		frappe.db.delete("Setting Change Request")
		features.forget()

	def item(self, points=6, name="Bible"):
		frappe.set_user(self.t.servant1)
		n = gifts.save_item(self.t.c1, name, points)
		frappe.set_user("Administrator")
		return n

	def test_a_student_gets_a_gift_and_his_points_come_back_when_refused(self):
		g = self.item()
		frappe.set_user(self.student_user)
		self.assertEqual([i.name for i in gifts.for_student(self.student, self.t.c1)["items"]], [g])
		r = gifts.request_gift(g, self.t.c1)
		self.assertEqual(ledger.balance(self.student, self.t.c1), 4)  # taken at once
		with self.assertRaises(frappe.ValidationError):  # 4 left: not enough for a second
			gifts.request_gift(g, self.t.c1)
		frappe.set_user(self.t.servant1)
		self.assertEqual([w.name for w in gifts.get_gifts(self.t.c1)["waiting"]], [r])
		self.assertEqual(gifts.act(r, "refuse"), "Refused")
		self.assertEqual(ledger.balance(self.student, self.t.c1), 10)
		with self.assertRaises(frappe.ValidationError):  # done once
			gifts.act(r, "deliver")

	def test_delivered_then_taken_back_and_a_student_can_cancel_his_own(self):
		g = self.item(points=3)
		frappe.set_user(self.student_user)
		r1, r2 = gifts.request_gift(g, self.t.c1), gifts.request_gift(g, self.t.c1)
		self.assertEqual(gifts.act(r2, "cancel"), "Cancelled")  # his own, still waiting
		with self.assertRaises(frappe.PermissionError):  # handing over is a servant's
			gifts.act(r1, "deliver")
		frappe.set_user(self.t.servant1)
		gifts.act(r1, "deliver")
		self.assertEqual(ledger.balance(self.student, self.t.c1), 7)
		gifts.act(r1, "return")
		self.assertEqual(ledger.balance(self.student, self.t.c1), 10)
		self.assertEqual(frappe.db.get_value("Gift Request", r1, "status"), "Returned")
		# taken back by mistake: handed over again, his points taken again; and back once more
		self.assertEqual(gifts.act(r1, "redo"), "Delivered")
		self.assertEqual(ledger.balance(self.student, self.t.c1), 7)
		gifts.act(r1, "return")
		self.assertEqual(ledger.balance(self.student, self.t.c1), 10)
		ledger.award(self.student, self.t.c1, -9, source="Import", ignore_permissions=True)  # 1 left: not enough
		with self.assertRaises(frappe.ValidationError):
			gifts.act(r1, "redo")
		self.assertEqual(frappe.db.get_value("Gift Request", r1, "status"), "Returned")

	def test_a_servant_gets_one_for_a_student_and_the_setting_chooses_who_hands_over(self):
		g = self.item()
		frappe.set_user(self.t.servant1)
		r = gifts.request_gift(g, self.t.c1, student=self.student)
		# waits to be handed over, even when a servant got it (2026-11-20)
		self.assertEqual(frappe.db.get_value("Gift Request", r, ["status", "for_student"]), ("Requested", 1))
		gifts.act(r, "deliver")
		# only the other servant may hand over now
		frappe.set_user(self.t.supervisor)  # the service admin chooses them, in the service's settings
		features.save_setting("Service", self.t.a_primary, "gifts", options=frappe.as_json({"handlers": [self.other]}))
		with patch("coptic_sunday_school.features._can_change", lambda level, name: level == "Class"):
			frappe.set_user(self.t.servant1)  # one who may change a class's settings, but not the service's
			with self.assertRaises(frappe.PermissionError):
				features.save_setting("Service", self.t.a_primary, "gifts", options=frappe.as_json({"handlers": []}))
			# in the class: the service chose them, so it is asked first and nothing changes yet
			self.assertEqual(features.save_setting("Class", self.t.c1, "gifts", options=frappe.as_json({"handlers": []}))["asked"], 1)
		frappe.set_user(self.t.servant1)
		self.assertFalse(gifts.can_handle(self.t.c1))
		with self.assertRaises(frappe.PermissionError):
			gifts.act(r, "return")
		frappe.set_user(self.other_user)
		self.assertTrue(gifts.can_handle(self.t.c1))
		gifts.act(r, "return")
		self.assertEqual(ledger.balance(self.student, self.t.c1), 10)
		# the chosen servants are also the ones who add and change the listings
		frappe.set_user(self.t.servant1)
		with self.assertRaises(frappe.PermissionError):
			gifts.save_item(self.t.c1, "Icon", 5)
		frappe.set_user(self.other_user)
		self.assertTrue(gifts.save_item(self.t.c1, "Icon", 5))

	def test_the_listings_are_one_list_for_the_whole_service(self):
		g = self.item()
		frappe.set_user("Administrator")
		self.assertEqual([i.name for i in gifts.get_gifts(self.t.c2)["items"]], [g])  # another class, same service
		self.assertEqual(gifts.get_gifts(self.t.c3)["items"], [])  # another service
		frappe.set_user(self.t.students[3][1])  # a student of the other service can't get it
		with self.assertRaises(frappe.ValidationError):
			gifts.request_gift(g, self.t.c3)

	def test_the_student_page_shows_the_gifts_tab(self):
		from frappe.website.serve import get_response

		g = self.item(points=4, name="Cross")
		frappe.set_user(self.student_user)
		gifts.request_gift(g, self.t.c1)
		frappe.local.form_dict = frappe._dict({"class": self.t.c1})
		resp = get_response("student")
		html = resp.get_data(as_text=True)
		self.assertEqual(resp.status_code, 200, html[:500])
		for bit in ('data-sub="gifts"', "Cross", f'data-gift="{g}"', "data-cancel="):
			self.assertIn(bit, html)

	def test_switched_off_the_tab_and_the_gifts_are_gone(self):
		g = self.item()
		frappe.set_user("Administrator")
		features.save_setting("Class", self.t.c1, "gifts", enabled=0)
		self.assertIsNone(gifts.for_student(self.student, self.t.c1))
		self.assertFalse(features.for_page(self.t.c1)["gifts"])
		frappe.set_user(self.student_user)
		with self.assertRaises(frappe.ValidationError):
			gifts.request_gift(g, self.t.c1)
