from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school import accounts, google_login as gl

EMAIL = "ss-test-google@example.com"


class TestGoogleLogin(IntegrationTestCase):
	def setUp(self):
		if not frappe.db.exists("User", EMAIL):
			frappe.get_doc({"doctype": "User", "email": EMAIL, "first_name": "ss-test-google", "send_welcome_email": 0,
							"language": "en"}).insert(ignore_permissions=True)
		frappe.db.set_value("User", EMAIL, {"enabled": 1, accounts.LOGIN_FLAG: 1})
		frappe.local.login_manager = MagicMock()
		self.old_conf = frappe.conf.get("google_login")
		frappe.conf["google_login"] = {"client_id": "id.apps.googleusercontent.com", "client_secret": "s"}

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.conf["google_login"] = self.old_conf
		frappe.delete_doc("User", EMAIL, force=True, ignore_permissions=True)

	def flow(self, **kw):
		state = "ss-test-state"
		frappe.cache.set_value(gl.STATE_KEY + state, {"app": 0, "redirect_to": "", **kw}, expires_in_sec=60)
		return state

	def where(self):
		return frappe.local.response.get("location")

	def test_start_goes_to_google_with_a_state(self):
		gl.start(app=1)
		url = self.where()
		self.assertTrue(url.startswith(gl.AUTH_URL))
		self.assertIn("client_id=id.apps.googleusercontent.com", url)
		self.assertIn("scope=openid+email+profile", url)

	def test_unknown_google_account_is_told_there_is_no_account(self):
		with patch.object(gl, "_google_email", return_value="nobody-here@example.com"):
			gl.callback(code="c", state=self.flow())
		self.assertEqual(self.where(), "/login?social_error=no_account")
		frappe.local.login_manager.login_as.assert_not_called()

	def test_known_account_signs_in_on_the_web_and_needs_no_new_password(self):
		with patch.object(gl, "_google_email", return_value=EMAIL.upper()), patch.object(frappe.db, "commit"):
			gl.callback(code="c", state=self.flow())
		frappe.local.login_manager.login_as.assert_called_once_with(EMAIL)
		self.assertFalse(frappe.db.get_value("User", EMAIL, accounts.LOGIN_FLAG))

	def test_disabled_account_is_refused(self):
		frappe.db.set_value("User", EMAIL, "enabled", 0)
		with patch.object(gl, "_google_email", return_value=EMAIL):
			gl.callback(code="c", state=self.flow())
		self.assertEqual(self.where(), "/login?social_error=no_account")

	def test_state_is_single_use(self):
		state = self.flow()
		with patch.object(gl, "_google_email", return_value=None):
			gl.callback(code="c", state=state)
			gl.callback(code="c", state=state)
		self.assertEqual(self.where(), "/login?social_error=expired")

	def test_app_gets_a_one_time_code_for_a_device_token(self):
		with patch.object(gl, "_google_email", return_value=EMAIL):
			gl.callback(code="c", state=self.flow(app=1, nonce="ss-test-nonce-0123456789"))
		# the app collects the outcome by its nonce, whichever browser the person finished in
		self.assertEqual(gl.app_result("short"), {})
		code = gl.app_result("ss-test-nonce-0123456789")["code"]
		self.assertEqual(gl.app_result("ss-test-nonce-0123456789"), {})
		out = gl.app_exchange(code, device_name="ss-test phone")
		self.assertTrue(out["token"])
		with self.assertRaises(frappe.AuthenticationError):  # the code works once
			gl.app_exchange(code)
		frappe.db.delete("SS Device", {"user": EMAIL})
