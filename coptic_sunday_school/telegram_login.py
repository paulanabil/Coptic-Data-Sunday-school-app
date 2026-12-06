"""Sign in with Telegram (asked for on 2026-11-12), the same way as Google (google_login.py): the sign-in page's Telegram
button takes a person to Telegram (OpenID Connect, oauth.telegram.org), he confirms in the Telegram app, and comes back
signed in, with no code to type. Only people who already have a login get in; Telegram never creates one.

Who he is. Telegram says who the account is by its number (when he allows it: scope `phone`) and by its user ID. The number
finds the login the way the sign-in does (accounts.find_user: any way a mobile is written); with no number, the Telegram
chat the bot already knows for a login (telegram.py, User.ss_telegram "<chat id>|<number>", a private chat's ID is the
user's ID) does.

The phone app opens `start?app=1` in the system browser's sheet and gets `copticdata://telegram?code=…` back, a one-time code
that google_login.app_exchange turns into a device token. An unknown account is sent back to the sign-in page with
`social_error=no_account` (the "contact Coptic Data service" WhatsApp popup).

Keys: site_config.json `telegram_login`: {"client_id": <bot ID>, "client_secret": …} (BotFather → the bot → Login Widget,
OpenID Connect; its redirect URI is `<site>/api/method/coptic_sunday_school.telegram_login.callback`)."""

import base64
import hashlib
import secrets
from urllib.parse import urlencode

import frappe
import requests
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cstr, get_url

from coptic_sunday_school import accounts
from coptic_sunday_school.google_login import CODE_KEY, CODE_SECONDS, NONCE_KEY, STATE_SECONDS, _safe_path, app_back

AUTH_URL = "https://oauth.telegram.org/auth"
TOKEN_URL = "https://oauth.telegram.org/token"
JWKS_URL = "https://oauth.telegram.org/.well-known/jwks.json"
ISSUER = "https://oauth.telegram.org"
APP_SCHEME = "copticdata"
STATE_KEY = "ss_telegram_state:"


def _keys():
	keys = frappe.conf.get("telegram_login") or {}
	if not keys.get("client_id") or not keys.get("client_secret"):
		frappe.throw(_("Sign in with Telegram is not set up on this site."))
	return keys


def _redirect_uri():
	return (frappe.conf.get("telegram_login") or {}).get("redirect_uri") or get_url(
		"/api/method/coptic_sunday_school.telegram_login.callback")


def _challenge(verifier):
	return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=30, seconds=10 * 60)
def start(app=0, redirect_to=None, nonce=None):
	"""The Telegram button: on to Telegram's own sign-in."""
	state, verifier = frappe.generate_hash(length=32), secrets.token_urlsafe(48)
	frappe.cache.set_value(STATE_KEY + state, {"app": int(bool(int(app or 0))), "redirect_to": _safe_path(redirect_to),
											   "verifier": verifier, "nonce": cstr(nonce)[:64]}, expires_in_sec=STATE_SECONDS)
	query = urlencode({
		"client_id": _keys()["client_id"], "redirect_uri": _redirect_uri(), "response_type": "code",
		"scope": "openid profile phone", "state": state, "code_challenge": _challenge(verifier),
		"code_challenge_method": "S256",
	})
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = f"{AUTH_URL}?{query}"


def _back(flow, **params):
	if flow.get("app"):
		return app_back("telegram", flow, **params)
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = "/login?" + urlencode({f"social_{k}": v for k, v in params.items() if k == "error"})


def _claims(code, verifier):
	"""The signed claims of the Telegram account `code` belongs to (None if Telegram refuses)."""
	import jwt

	keys = _keys()
	reply = requests.post(TOKEN_URL, data={
		"grant_type": "authorization_code", "code": code, "redirect_uri": _redirect_uri(),
		"client_id": keys["client_id"], "code_verifier": verifier}, auth=(keys["client_id"], keys["client_secret"]), timeout=15)
	body = reply.json() if "json" in reply.headers.get("content-type", "") else {}
	token = body.get("id_token") if reply.ok else None
	if not token:
		# what Telegram said (never the tokens): the reason a sign-in cannot be finished
		frappe.log_error(title="Telegram token request refused",
						 message=f"HTTP {reply.status_code}; keys {sorted(body)}; "
								 f"{ {k: v for k, v in body.items() if k in ('error', 'error_description')} }")
		return None
	# fetched with requests: PyJWKClient's own urllib fetch gets Telegram's gzip reply undecoded
	jwks = requests.get(JWKS_URL, timeout=15)
	jwks.raise_for_status()
	kid = jwt.get_unverified_header(token).get("kid")
	key = next(k.key for k in jwt.PyJWKSet.from_dict(jwks.json()).keys if k.key_id == kid)
	return jwt.decode(token, key, algorithms=["RS256", "ES256", "EdDSA", "ES256K"], audience=cstr(keys["client_id"]),
					  issuer=ISSUER)


def _login_of(claims):
	"""The enabled login this Telegram account is: by its number, else by the chat the bot knows."""
	candidates = []
	if claims.get("phone_number"):
		candidates.append(accounts.find_user(cstr(claims["phone_number"])))
	if claims.get("sub"):
		from coptic_sunday_school.telegram import LINK

		candidates.append(frappe.db.get_value("User", {LINK: ["like", f"{cstr(claims['sub'])}|%"]}))
	for user in candidates:
		if user and user not in frappe.STANDARD_USERS and frappe.db.get_value("User", user, "enabled"):
			return user


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=30, seconds=10 * 60)
def callback(code=None, state=None, error=None):
	"""Telegram sends the person back here."""
	key = STATE_KEY + cstr(state)
	flow = frappe.cache.get_value(key)
	frappe.cache.delete_value(key)
	if not isinstance(flow, dict):
		frappe.local.response["type"] = "redirect"
		frappe.local.response["location"] = "/login?social_error=expired"
		return
	if error or not code:
		return _back(flow, error="cancelled")
	try:
		claims = _claims(code, flow["verifier"])
	except Exception:
		frappe.log_error(title="Telegram sign-in failed", message=frappe.get_traceback())
		return _back(flow, error="failed")
	user = claims and _login_of(claims)
	if not user:
		return _back(flow, error="no_account" if claims else "failed")
	if accounts.must_set_password(user):
		accounts.password_is_set(user)  # Telegram vouched for this person: no code or new password needed first
	if flow.get("app"):
		one_time = frappe.generate_hash(length=40)
		frappe.cache.set_value(CODE_KEY + one_time, user, expires_in_sec=CODE_SECONDS)
		return _back(flow, code=one_time)
	frappe.local.login_manager.login_as(user)
	frappe.db.commit()  # a GET request is not committed otherwise
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = flow.get("redirect_to") or "/" + cstr(
		frappe.local.response.get("home_page")).lstrip("/")


# ---- the phone app, through the site's bot (asked for on 2026-11-12) ----
# Telegram's web sign-in always passes through a browser and leaves the person in the Telegram app. From the app, the
# bot does it instead: the app opens t.me/<bot>?start=login_<nonce> (straight into Telegram), the bot knows the chat
# (linked by the shared number, telegram.py) and puts a one-time code under the app's nonce, which the app collects
# (google_login.app_result) as soon as it is on screen again; the bot's reply has a button back to the app.

BOT_NONCE = "ss_tg_bot_nonce:"  # registered by the app: only these sign in, for 10 minutes
BOT_WAITING = "ss_tg_bot_waiting:"  # chat → nonce, while the bot waits for the number to be shared
BOT_SECONDS = 10 * 60


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=30, seconds=10 * 60)
def app_link(nonce, device_name=None):
	"""The bot address the app opens for "Continue with Telegram" ({} when the site has no bot: the web sign-in then)."""
	from coptic_sunday_school import telegram

	nonce = cstr(nonce)
	username = (telegram._settings().get("telegram_bot_username") or "").lstrip("@").strip()
	if not (username and telegram._token()) or not (16 <= len(nonce) <= 40 and nonce.isalnum()):
		return {}
	frappe.cache.set_value(BOT_NONCE + nonce, {"device": cstr(device_name)[:60]}, expires_in_sec=BOT_SECONDS)
	return {"url": f"https://t.me/{username}?start={telegram.LOGIN_PREFIX}{nonce}"}


def bot_login_started(chat, nonce):
	"""Start with the app's nonce: signs in now when the chat is linked, else once the number is shared."""
	from coptic_sunday_school import telegram

	if not frappe.cache.get_value(BOT_NONCE + cstr(nonce)):
		return telegram._api("sendMessage", chat_id=chat, reply_markup={"remove_keyboard": True},
							 text=telegram._both("This sign-in has expired. Tap Continue with Telegram in the app again."))
	user = telegram._user_of_chat(chat)
	if user:
		return _bot_finish(user, chat, nonce)
	frappe.cache.set_value(BOT_WAITING + str(chat), nonce, expires_in_sec=BOT_SECONDS)
	telegram._api("sendMessage", chat_id=chat, text=telegram._both(
		"The first time only: share your number so we know your account."),
		reply_markup={"keyboard": [[{"text": telegram._both("Share my number", sep=" | "), "request_contact": True}]],
					  "resize_keyboard": True, "one_time_keyboard": True})


def bot_login_waiting(user, chat):
	"""The number was just shared: finish the app's sign-in that waited for it (True when there was one)."""
	key = BOT_WAITING + str(chat)
	nonce = frappe.cache.get_value(key)
	frappe.cache.delete_value(key)
	if not nonce or not frappe.cache.get_value(BOT_NONCE + cstr(nonce)):
		return False
	_bot_finish(user, chat, nonce)
	return True


def _bot_finish(user, chat, nonce):
	from coptic_sunday_school import telegram

	frappe.cache.delete_value(BOT_NONCE + cstr(nonce))  # one sign-in per nonce
	if accounts.must_set_password(user):
		accounts.password_is_set(user)  # Telegram vouched for this number: no code or new password needed first
	one_time = frappe.generate_hash(length=40)
	frappe.cache.set_value(CODE_KEY + one_time, user, expires_in_sec=CODE_SECONDS)
	frappe.cache.set_value(NONCE_KEY + cstr(nonce), {"code": one_time}, expires_in_sec=CODE_SECONDS)
	telegram._api("sendMessage", chat_id=chat, text=telegram._both("You are signed in. Go back to Coptic Data."),
				  reply_markup={"inline_keyboard": [[{
					  "text": telegram._both("Open Coptic Data", sep=" | "),
					  "url": get_url("/api/method/coptic_sunday_school.telegram_login.back")}]]})


@frappe.whitelist(allow_guest=True, methods=["GET"])
def back():
	"""The bot's "Open Coptic Data" button: a page that opens the app (which has already collected its sign-in)."""
	app_back("telegram", {})
