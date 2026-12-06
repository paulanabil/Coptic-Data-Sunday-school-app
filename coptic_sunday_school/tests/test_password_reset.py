from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils.password import check_password, update_password

from coptic_sunday_school import password_reset as pr

EMAIL = "ss-test-reset@example.com"
MOBILE_ONLY = "201000001234@mobile.invalid"
STRONG = "Gx7!mountain-Lamp-42"


class TestPasswordReset(IntegrationTestCase):
	def setUp(self):
		for email in (EMAIL, MOBILE_ONLY):
			if not frappe.db.exists("User", email):
				frappe.get_doc({"doctype": "User", "email": email, "first_name": "ss-test-reset", "send_welcome_email": 0,
								"language": "en"}).insert(ignore_permissions=True)
			frappe.cache.delete_value(pr._cache_key(email))
		update_password(EMAIL, "Old!pass-word-123")
		frappe.local.login_manager = MagicMock()

	def tearDown(self):
		frappe.set_user("Administrator")
		for email in (EMAIL, MOBILE_ONLY):
			frappe.cache.delete_value(pr._cache_key(email))
			frappe.delete_doc("User", email, force=True, ignore_permissions=True)

	def _send(self, login, code=123456):
		with patch.object(pr.secrets, "randbelow", return_value=code), patch.object(frappe, "sendmail") as mail:
			pr.send_code(login)
		return mail

	def test_a_code_by_email_changes_the_password_once(self):
		frappe.set_user("Guest")
		mail = self._send(EMAIL)
		self.assertEqual(mail.call_args.kwargs["recipients"], [EMAIL])
		self.assertIn("123456", mail.call_args.kwargs["message"])
		self.assertNotIn("123456", str(frappe.cache.get_value(pr._cache_key(EMAIL))))  # only its hash is kept
		pr.reset_with_code("123456", STRONG, login=EMAIL)
		self.assertTrue(check_password(EMAIL, STRONG))
		with self.assertRaises(frappe.ValidationError):  # used once
			pr.reset_with_code("123456", STRONG + "x", login=EMAIL)

	def test_wrong_codes_run_out(self):
		frappe.set_user("Guest")
		self._send(EMAIL)
		for _i in range(pr.MAX_TRIES):
			with self.assertRaises(frappe.ValidationError):
				pr.reset_with_code("000000", STRONG, login=EMAIL)
		with self.assertRaises(frappe.ValidationError):  # even the right one, after too many tries
			pr.reset_with_code("123456", STRONG, login=EMAIL)
		self.assertTrue(check_password(EMAIL, "Old!pass-word-123"))

	def test_nothing_tells_whether_an_account_exists(self):
		frappe.set_user("Guest")
		self.assertEqual(pr.send_code("nobody-ss-test@example.com"), {"sent_to": None})
		self.assertEqual(self._send(MOBILE_ONLY).call_count, 0)  # a mobile-only login has no e-mail to send to
		self.assertEqual(pr.send_code(EMAIL), {"sent_to": None})

	def test_sending_is_limited_to_one_a_minute(self):
		frappe.set_user("Guest")
		self.assertEqual(sum(self._send(EMAIL).call_count for _i in range(3)), 1)  # one a minute, nothing else
		with patch.object(pr, "RESEND_AFTER", 0):
			self.assertEqual(sum(self._send(EMAIL).call_count for _i in range(5)), 5)  # no cap per 10 minutes

	def test_signed_in_with_the_current_password(self):
		frappe.set_user(EMAIL)
		with self.assertRaises(frappe.AuthenticationError):
			pr.change_password("not-it", STRONG)
		pr.change_password("Old!pass-word-123", STRONG)
		self.assertTrue(check_password(EMAIL, STRONG))
		self.assertEqual(self._send(None).call_args.kwargs["recipients"], [EMAIL])  # his own e-mail, no address asked

	def test_the_page_asks_a_guest_for_his_email_or_number(self):
		from frappe.website.serve import get_response_content

		frappe.set_user("Guest")
		html = get_response_content("reset-password")  # its context (www/reset_password.py) is read
		self.assertIn('name="login"', html)
		self.assertIn('href="/login"', html)
		frappe.local.form_dict = frappe._dict(first="1", login="01000001234")  # sent by a first sign-in
		html = get_response_content("reset-password")
		frappe.local.form_dict = frappe._dict()
		self.assertIn('value="01000001234"', html)
		frappe.set_user(EMAIL)
		self.assertIn('name="old_password"', get_response_content("reset-password"))
