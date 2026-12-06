"""Codes on Telegram (asked for on 2026-11-03): the site's bot (Sunday School Settings → Telegram codes) sends the
same six-digit codes as the e-mail (password_reset.py) to the Telegram of the account's mobile.

A bot can't write to a phone number, only to someone who has opened it, and it is told nothing of who he is: the first
time, the user opens the bot from the sign-in or reset page, taps Start, then shares his number once (Telegram's own
button, after Telegram asks him). That button sends only the sender's own verified number (checked: the contact's
user_id is the sender's), and that number finds the account; without it anyone could ask for another's code. The chat
is then kept on the User with that number, with no button or menu of the bot's own (asked for on 2026-11-04); it is used
only while the account's mobile is still that number. A code is sent only as the answer to a request made on the sign-in /
reset page (asked for on 2026-11-10): sharing the number or tapping Start alone never sends one.

Telegram calls the webhook below, which accepts only requests carrying the secret given to Telegram (connect)."""

import hmac
import secrets
import time

import frappe
import requests
from frappe import _

from coptic_sunday_school.accounts import find_user, mobile_forms

SETTINGS = "Sunday School Settings"
LINK = "ss_telegram"  # on User: "<chat id>|<number shared>"
WANTS = "ss_telegram_wants|{}"  # a code asked for on the web, waiting for the bot to learn his chat
ASK_TTL = 60  # seconds: the sign-in page lets him ask again after a minute
API = "https://api.telegram.org/bot{}/{}"
# kept encrypted with Settings but not as one of its fields: saving Settings clears a blank Password field's value
SECRET = "telegram_webhook_secret"
LOGIN_PREFIX = "login_"  # t.me/<bot>?start=login_<nonce>: the app's "Continue with Telegram" (telegram_login.py)


def ensure_field():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_field

	create_custom_field("User", {
		"fieldname": LINK, "fieldtype": "Data", "label": "Telegram for codes", "insert_after": "mobile_no",
		"read_only": 1, "hidden": 1, "no_copy": 1,
	})


def _settings():
	return frappe.get_cached_doc(SETTINGS)


def _token():
	return _settings().get_password("telegram_bot_token", raise_exception=False)


def bot_link():
	username = (_settings().get("telegram_bot_username") or "").lstrip("@").strip()
	return f"https://t.me/{username}?start=code" if username and _token() else None


def _api(method, **params):
	token = _token()
	if not token:
		frappe.throw(_("The Telegram bot isn't set up yet."))
	r = requests.post(API.format(token, method), json=params, timeout=10)
	r.raise_for_status()
	return r.json()


def connect():
	"""Point the bot at this site (Settings save, or an administrator): a fresh secret only Telegram knows."""
	from frappe.utils.password import set_encrypted_password

	if not _token():
		return
	secret = secrets.token_urlsafe(32)
	set_encrypted_password(SETTINGS, SETTINGS, secret, SECRET)
	_api("setWebhook", url=_hook_url(),
		 secret_token=secret, allowed_updates=["message"], drop_pending_updates=True)
	_describe()
	frappe.msgprint(_("The Telegram bot is connected."), alert=True)


def _hook_url():
	return frappe.utils.get_url("/api/method/coptic_sunday_school.telegram.webhook")


def keep_connected():
	"""Hourly: the bot still points at this site. Saving a new token while Telegram wasn't answering (2026-11-18) left
	the bot with no webhook, and it answered no one until it was connected again by hand."""
	if not _token():
		return
	try:
		info = _api("getWebhookInfo").get("result") or {}
		if info.get("url") != _hook_url():
			connect()
			frappe.db.commit()
	except Exception:
		pass  # Telegram still away: the next hour tries again


def _describe():
	"""What Telegram shows of the bot: the text above its Start button (which Telegram names itself), and no menu."""
	for lang in ("ar", "en"):
		code = {"language_code": lang} if lang == "en" else {}  # Arabic for everyone else
		_api("deleteMyCommands", **code)
		_api("setMyDescription", description=_both("Tap Start to sign in to Coptic Data or to receive your code. The first time, share your number once."), **code)
		_api("setMyShortDescription", short_description=_both("Coptic Data codes", sep=" | "), **code)


def _user_of_chat(chat):
	"""The account this chat is linked to, while that account's mobile is still the number shared."""
	user = frappe.db.get_value("User", {LINK: ["like", f"{chat}|%"], "enabled": 1})
	return user if user and _chat(user) == str(chat) else None


def _chat(user):
	"""His Telegram chat, while his account's mobile is still the number he shared."""
	link, mobile = frappe.db.get_value("User", user, [LINK, "mobile_no"]) or (None, None)
	chat, _sep, number = (link or "").partition("|")
	if chat and mobile and set(mobile_forms(number) or []) & set(mobile_forms(mobile) or []):
		return chat
	return None


def _both(text, *args, sep="\n\n"):
	"""Every word of the bot in English, then in Arabic (asked for on 2026-11-10)."""
	return sep.join(_(text, lang=lang).format(*args) for lang in ("en", "ar"))


def _send_code_to(user, chat):
	from coptic_sunday_school.password_reset import issue_code

	code = issue_code(user)
	if not code:
		return
	_api("sendMessage", chat_id=chat, parse_mode="HTML", reply_markup={"remove_keyboard": True},  # no button of ours left
		 text=_both("Your Coptic Data code: {0}", f"<code>{code}</code>") + "\n\n" + _both("Never share this code."))


def send_code(user):
	"""A code on Telegram: now when his chat is known, else once he shares his number with the bot (within a minute)."""
	if not user or user in frappe.STANDARD_USERS or not frappe.db.get_value("User", user, "enabled") \
			or not frappe.db.get_value("User", user, "mobile_no"):
		return
	chat = _chat(user)
	if chat:
		_send_code_to(user, chat)
	else:
		frappe.cache.set_value(WANTS.format(user), 1, expires_in_sec=ASK_TTL)


def _ask_for_number(chat):
	_api("sendMessage", chat_id=chat, text=_both("The first time only: share your number so we know your account. Your code comes right after."),
		 reply_markup={"keyboard": [[{"text": _both("Share my number", sep=" | "), "request_contact": True}]],
					   "resize_keyboard": True, "one_time_keyboard": True})


def _on_contact(message):
	chat, sender, contact = message["chat"]["id"], message.get("from") or {}, message["contact"]
	if contact.get("user_id") != sender.get("id"):  # someone else's contact card, not his own number
		return _ask_for_number(chat)
	number = "".join(ch for ch in str(contact.get("phone_number") or "") if ch.isdigit())
	user = number and find_user(number)
	if not user or not frappe.db.get_value("User", user, "enabled"):
		return _api("sendMessage", chat_id=chat, reply_markup={"remove_keyboard": True},
					text=_both("No Coptic Data account has this number. Ask your servant to add it to your profile."))
	frappe.db.set_value("User", user, LINK, f"{chat}|{number}", update_modified=False)
	from coptic_sunday_school.telegram_login import bot_login_waiting

	if bot_login_waiting(user, chat):
		return
	if _asked_on_the_web(user):
		_send_code_to(user, chat)
	else:  # linking is not asking: a code only ever answers a request made on the sign-in / reset page
		_api("sendMessage", chat_id=chat, reply_markup={"remove_keyboard": True},
			 text=_both("Your number is saved. Now ask for a code on the Coptic Data page, then tap Start here."))


def _just_sent(user):
	"""A code went out in the last 30 seconds (the web's own request, which reached him before this Start did)."""
	from frappe.utils import now_datetime

	from coptic_sunday_school.password_reset import _cache_key

	sent = (frappe.cache.get_value(_cache_key(user)) or {}).get("sent") or []
	return bool(sent) and sent[-1] > now_datetime().timestamp() - 30


def _answer_start(user, chat):
	"""The page opens the bot and asks the server at the same moment, so the Start can arrive a second before the request
	is known: wait for it a little, and stay silent when the code was already sent."""
	for attempt in range(4):
		if _asked_on_the_web(user):
			return _send_code_to(user, chat)
		if _just_sent(user):
			return
		if attempt < 3:
			time.sleep(1)
	_api("sendMessage", chat_id=chat, reply_markup={"remove_keyboard": True},
		 text=_both("To get a code, ask for one on the Coptic Data page first."))


def _asked_on_the_web(user):
	"""True once, within a minute of a code being asked for on the web while his chat was not yet known."""
	key = WANTS.format(user)
	asked = frappe.cache.get_value(key)
	frappe.cache.delete_value(key)
	return bool(asked)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def webhook():
	"""Telegram's updates for the bot: only with the secret given to Telegram."""
	from frappe.utils.password import get_decrypted_password

	secret = get_decrypted_password(SETTINGS, SETTINGS, SECRET, raise_exception=False)
	given = frappe.get_request_header("X-Telegram-Bot-Api-Secret-Token") or ""
	if not secret or not hmac.compare_digest(given, secret):
		raise frappe.PermissionError
	message = (frappe.request.get_json(silent=True) or {}).get("message") or {}
	if not message.get("chat") or message["chat"].get("type") != "private":
		return
	try:
		chat = message["chat"]["id"]
		if (message.get("text") or "").startswith("/start " + LOGIN_PREFIX):
			from coptic_sunday_school.telegram_login import bot_login_started

			return bot_login_started(chat, message["text"].split(LOGIN_PREFIX, 1)[1].strip())
		if message.get("contact"):
			_on_contact(message)
		elif user := _user_of_chat(message["chat"]["id"]):
			_answer_start(user, message["chat"]["id"])  # Start (or any message), once his number is linked
		else:  # not linked yet (or anything else): ask for the number
			_ask_for_number(message["chat"]["id"])
	except Exception:
		frappe.log_error(title="Telegram bot", message=frappe.get_traceback())
