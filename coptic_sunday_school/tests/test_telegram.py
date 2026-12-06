from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils.password import check_password, set_encrypted_password

from coptic_sunday_school import password_reset as pr
from coptic_sunday_school import telegram as tg

EMAIL = "ss-test-tg@example.com"
MOBILE = "01000007731"
SECRET = "ss-test-secret"
STRONG = "Gx7!mountain-Lamp-42"


class TestTelegram(IntegrationTestCase):
	def setUp(self):
		if not frappe.db.exists("User", EMAIL):
			frappe.get_doc({"doctype": "User", "email": EMAIL, "first_name": "ss-test-tg", "mobile_no": MOBILE,
							"send_welcome_email": 0, "language": "en"}).insert(ignore_permissions=True)
		frappe.cache.delete_value(pr._cache_key(EMAIL))
		frappe.cache.delete_value(tg.WANTS.format(EMAIL))
		set_encrypted_password(tg.SETTINGS, tg.SETTINGS, SECRET, tg.SECRET)
		self.sent = []
		self.patches = [patch.object(pr, "RESEND_AFTER", 0),  # (its own test: test_password_reset)
						patch.object(tg, "_token", return_value="ss-test-token"),
						patch.object(tg.time, "sleep"),
						patch.object(tg, "_api", side_effect=lambda method, **kw: self.sent.append((method, kw)))]
		for p in self.patches:
			p.start()
		frappe.local.login_manager = MagicMock()

	def tearDown(self):
		for p in self.patches:
			p.stop()
		frappe.set_user("Administrator")
		frappe.cache.delete_value(pr._cache_key(EMAIL))
		frappe.delete_doc("User", EMAIL, force=True, ignore_permissions=True)
		set_encrypted_password(tg.SETTINGS, tg.SETTINGS, "", tg.SECRET)

	def update(self, message, secret=SECRET):
		self.had_request = getattr(frappe.local, "request", None)
		frappe.local.request = MagicMock()
		frappe.local.request.get_json.return_value = {"message": {"chat": {"id": 555, "type": "private"},
																	"from": {"id": 42, "language_code": "en"}, **message}}
		try:
			with patch.object(frappe, "get_request_header", return_value=secret):
				tg.webhook()
		finally:
			frappe.local.request = self.had_request  # the web calls below run as in tests, outside a request

	def codes(self):
		return [kw["text"] for method, kw in self.sent if method == "sendMessage" and "<code>" in kw.get("text", "")]

	def test_only_telegram_with_the_secret_is_heard(self):
		with self.assertRaises(frappe.PermissionError):
			self.update({"text": "/start"}, secret="wrong")
		self.assertEqual(self.sent, [])
		self.update({"text": "/start"})
		self.assertTrue(self.sent[0][1]["reply_markup"]["keyboard"][0][0]["request_contact"])

	def test_his_own_number_gets_the_code_and_sets_the_password(self):
		frappe.set_user("Guest")
		pr.send_code(MOBILE, channel="telegram")  # asked on the web: waits for the bot to learn his chat
		self.assertEqual(self.codes(), [])
		# someone else's contact card is not his number
		self.update({"contact": {"phone_number": "+201000007731", "user_id": 99}})
		self.assertEqual(self.codes(), [])
		with patch.object(pr.secrets, "randbelow", return_value=135791):
			self.update({"contact": {"phone_number": "+201000007731", "user_id": 42}})
		self.assertEqual(len(self.codes()), 1)
		self.assertIn("135791", self.codes()[0])
		pr.reset_with_code("135791", STRONG, login=MOBILE)
		self.assertTrue(check_password(EMAIL, STRONG))
		# linked now: the next code comes straight away
		pr.send_code(EMAIL, channel="telegram")
		self.assertEqual(len(self.codes()), 2)

	def test_a_code_only_ever_answers_a_request_made_on_the_web(self):
		self.update({"contact": {"phone_number": "+201000007731", "user_id": 42}})  # linking is not asking
		self.assertEqual(self.codes(), [])
		self.assertIn("ask for a code", self.sent[-1][1]["text"])
		self.assertEqual(self.sent[-1][1]["reply_markup"], {"remove_keyboard": True})  # no button of ours left
		for text in ("/start", "/start code", "hello"):  # linked, but nobody asked on the web
			self.update({"text": text})
		self.assertEqual(self.codes(), [])
		# asked on the web while his chat is known: it comes at once, once; Start then brings nothing more
		frappe.set_user("Guest")
		pr.send_code(EMAIL, channel="telegram")
		self.assertEqual(len(self.codes()), 1)
		self.update({"text": "/start"})
		self.assertEqual(len(self.codes()), 1)
		# the web's request (within 10 minutes) is also what a Start answers
		tg.frappe.cache.set_value(tg.WANTS.format(EMAIL), 1, expires_in_sec=600)
		self.update({"text": "/start"})
		self.assertEqual(len(self.codes()), 2)
		self.update({"text": "/start"})
		self.assertEqual(len(self.codes()), 2)

	def test_a_new_mobile_stops_the_old_telegram(self):
		frappe.db.set_value("User", EMAIL, tg.LINK, "555|201000007731")
		self.assertEqual(tg._chat(EMAIL), "555")
		frappe.db.set_value("User", EMAIL, "mobile_no", "01000007799")
		self.assertIsNone(tg._chat(EMAIL))
		tg.send_code(EMAIL)
		self.assertEqual(self.codes(), [])

	def test_saving_settings_keeps_the_secret(self):
		frappe.get_doc(tg.SETTINGS).save(ignore_permissions=True)
		self.update({"text": "/start"})
		self.assertTrue(self.sent)

	def test_an_unknown_number_is_told_so(self):
		self.update({"contact": {"phone_number": "+201000007700", "user_id": 42}})
		self.assertEqual(self.codes(), [])
		self.assertIn("No Coptic Data account", self.sent[-1][1]["text"])
