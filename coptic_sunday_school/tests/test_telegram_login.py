from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school import accounts, google_login, telegram_login as tl
from coptic_sunday_school.telegram import LINK

EMAIL = "ss-test-tglogin@example.com"
MOBILE = "01000007744"


class TestTelegramLogin(IntegrationTestCase):
	def setUp(self):
		if not frappe.db.exists("User", EMAIL):
			frappe.get_doc({"doctype": "User", "email": EMAIL, "first_name": "ss-test-tglogin", "mobile_no": MOBILE,
							"send_welcome_email": 0, "language": "en"}).insert(ignore_permissions=True)
		frappe.db.set_value("User", EMAIL, {"enabled": 1, accounts.LOGIN_FLAG: 1, LINK: "4242|+201000007744"})
		frappe.local.login_manager = MagicMock()
		self.old_conf = frappe.conf.get("telegram_login")
		frappe.conf["telegram_login"] = {"client_id": "123", "client_secret": "s"}

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.conf["telegram_login"] = self.old_conf
		frappe.delete_doc("User", EMAIL, force=True, ignore_permissions=True)

	def flow(self, **kw):
		frappe.cache.set_value(tl.STATE_KEY + "ss-test-tg-state", {"app": 0, "redirect_to": "", "verifier": "v", **kw},
							   expires_in_sec=60)
		return "ss-test-tg-state"

	def where(self):
		return frappe.local.response.get("location")

	def test_start_goes_to_telegram_with_pkce(self):
		tl.start(app=1)
		url = self.where()
		self.assertTrue(url.startswith(tl.AUTH_URL))
		self.assertIn("code_challenge_method=S256", url)
		self.assertIn("scope=openid+profile+phone", url)

	def test_the_number_finds_the_login(self):
		with patch.object(tl, "_claims", return_value={"sub": "1", "phone_number": "+201000007744"}), \
				patch.object(frappe.db, "commit"):
			tl.callback(code="c", state=self.flow())
		frappe.local.login_manager.login_as.assert_called_once_with(EMAIL)
		self.assertFalse(frappe.db.get_value("User", EMAIL, accounts.LOGIN_FLAG))

	def test_without_a_number_the_known_chat_finds_it(self):
		with patch.object(tl, "_claims", return_value={"sub": "4242"}), patch.object(frappe.db, "commit"):
			tl.callback(code="c", state=self.flow())
		frappe.local.login_manager.login_as.assert_called_once_with(EMAIL)

	def test_unknown_account_is_told_there_is_none(self):
		with patch.object(tl, "_claims", return_value={"sub": "999", "phone_number": "+201999999999"}):
			tl.callback(code="c", state=self.flow())
		self.assertEqual(self.where(), "/login?social_error=no_account")
		frappe.local.login_manager.login_as.assert_not_called()

	def test_refused_code_fails_and_state_is_single_use(self):
		state = self.flow()
		with patch.object(tl, "_claims", return_value=None):
			tl.callback(code="c", state=state)
			self.assertEqual(self.where(), "/login?social_error=failed")
			tl.callback(code="c", state=state)
		self.assertEqual(self.where(), "/login?social_error=expired")

	def test_app_gets_a_code_the_exchange_accepts(self):
		with patch.object(tl, "_claims", return_value={"sub": "4242"}):
			tl.callback(code="c", state=self.flow(app=1, nonce="ss-test-nonce-9876543210"))
		code = google_login.app_result("ss-test-nonce-9876543210")["code"]
		out = google_login.app_exchange(code, device_name="ss-test phone")
		self.assertTrue(out["token"])
		frappe.db.delete("SS Device", {"user": EMAIL})


class TestTelegramBotLogin(IntegrationTestCase):
	"""The phone app's sign-in through the site's bot."""

	NONCE = "sstestbotnonce0123456789"

	def setUp(self):
		TestTelegramLogin.setUp(self)
		from coptic_sunday_school import telegram

		settings = MagicMock()
		settings.get.return_value = "copticdata_bot"
		self.patches = [patch.object(telegram, "_settings", return_value=settings),
						patch.object(telegram, "_token", return_value="t"),
						patch.object(telegram, "_api")]
		self.api = [p.start() for p in self.patches][2]

	def tearDown(self):
		for p in self.patches:
			p.stop()
		frappe.cache.delete_value(tl.BOT_WAITING + "5555")
		TestTelegramLogin.tearDown(self)

	def test_app_link_opens_the_bot_with_the_nonce(self):
		self.assertEqual(tl.app_link("short"), {})
		self.assertEqual(tl.app_link(self.NONCE)["url"], f"https://t.me/copticdata_bot?start=login_{self.NONCE}")

	def test_a_linked_chat_signs_the_app_in(self):
		tl.app_link(self.NONCE)
		tl.bot_login_started(4242, self.NONCE)
		code = google_login.app_result(self.NONCE)["code"]
		out = google_login.app_exchange(code, device_name="ss-test phone")
		self.assertTrue(out["token"])
		self.assertFalse(frappe.db.get_value("User", EMAIL, accounts.LOGIN_FLAG))
		frappe.db.delete("SS Device", {"user": EMAIL})
		tl.bot_login_started(4242, self.NONCE)  # the nonce works once
		self.assertEqual(google_login.app_result(self.NONCE), {})

	def test_a_new_chat_signs_in_once_the_number_is_shared(self):
		from coptic_sunday_school import telegram

		frappe.db.set_value("User", EMAIL, LINK, None)
		tl.app_link(self.NONCE)
		tl.bot_login_started(5555, self.NONCE)
		self.assertEqual(google_login.app_result(self.NONCE), {})
		telegram._on_contact({"chat": {"id": 5555}, "from": {"id": 5555},
							  "contact": {"user_id": 5555, "phone_number": "+201000007744"}})
		self.assertTrue(google_login.app_result(self.NONCE)["code"])

	def test_an_unregistered_nonce_signs_nobody_in(self):
		tl.bot_login_started(4242, "sstestnotregistered00000")
		self.assertEqual(google_login.app_result("sstestnotregistered00000"), {})
