"""Sign in with Google (asked for on 2026-11-12): the sign-in page's Google button takes a person to Google, and back
signed in, with no password and no code. Only people who already have a login here get in: the Google account's
e-mail (verified by Google) must be a login's e-mail; Google never creates one.

The web. start → Google → callback: the e-mail is looked up (accounts.find_user), the web session starts, and the
person lands where a password sign-in would land them.

The phone app. Google refuses to sign in inside an embedded web view, so the app opens `start?app=1` in the system
browser's sign-in sheet (lib/khidma/google_sign_in.dart). The callback then ends on `copticdata://google?code=…`, a
one-time code that only the app's `app_exchange` turns into a device token, the same token mobile.login gives.

A Google account with no login here (or a disabled one) is sent back to the sign-in page with `google_error=no_account`,
which shows "contact Coptic Data service" and a WhatsApp button (ss_web.js).

Keys: site_config.json `google_login`: {"client_id": …, "client_secret": …} (a "Web application" OAuth client whose
authorized redirect URI is `<site>/api/method/coptic_sunday_school.google_login.callback`). Nothing else to set up."""

from urllib.parse import urlencode

import frappe
import requests
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cstr, get_url

from coptic_sunday_school import accounts, mobile

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
APP_SCHEME = "copticdata"
STATE_SECONDS = 10 * 60
CODE_SECONDS = 2 * 60
STATE_KEY = "ss_google_state:"
CODE_KEY = "ss_google_code:"
NONCE_KEY = "ss_social_nonce:"


def _keys():
	keys = frappe.conf.get("google_login") or {}
	if not keys.get("client_id") or not keys.get("client_secret"):
		frappe.throw(_("Sign in with Google is not set up on this site."))
	return keys


def _redirect_uri():
	return (frappe.conf.get("google_login") or {}).get("redirect_uri") or get_url(
		"/api/method/coptic_sunday_school.google_login.callback")


def _safe_path(path):
	"""A page of this site to land on, or nothing (never another site)."""
	path = cstr(path)
	return path if path.startswith("/") and not path.startswith("//") and not path.startswith("/login") else ""


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=30, seconds=10 * 60)
def start(app=0, redirect_to=None, nonce=None):
	"""The Google button: on to Google's account chooser."""
	state = frappe.generate_hash(length=32)
	frappe.cache.set_value(STATE_KEY + state, {"app": int(bool(int(app or 0))), "redirect_to": _safe_path(redirect_to), "nonce": cstr(nonce)[:64]},
						   expires_in_sec=STATE_SECONDS)
	query = urlencode({
		"client_id": _keys()["client_id"], "redirect_uri": _redirect_uri(), "response_type": "code",
		"scope": "openid email profile", "state": state, "prompt": "select_account",
	})
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = f"{AUTH_URL}?{query}"


def app_back(provider, flow, **params):
	"""Where an attempt from the phone app ends. The person may finish in another browser than the app's sheet (the
	Telegram app opens its own), so the outcome is also kept under the app's `nonce` for `app_result` to collect, and
	the page shown opens the app by itself or by a tap."""
	from frappe.utils import escape_html

	if flow.get("nonce"):
		frappe.cache.set_value(NONCE_KEY + flow["nonce"], params, expires_in_sec=CODE_SECONDS)
	url = escape_html(f"{APP_SCHEME}://{provider}?{urlencode(params)}")
	ok = "code" in params
	frappe.respond_as_web_page(
		"Coptic Data",
		f'<meta http-equiv="refresh" content="0;url={url}">'
		f'<p dir="rtl">{"تم تسجيل الدخول. اضغط للرجوع الى التطبيق" if ok else "اضغط للرجوع الى التطبيق"}</p>'
		f'<p>{"You are signed in. Tap to go back to the app." if ok else "Tap to go back to the app."}</p>'
		f'<p><a class="btn btn-primary btn-lg btn-block" href="{url}">افتح Coptic Data · Open Coptic Data</a></p>'
		f'<script>location.href="{url}"</script>',
		indicator_color="green")


def _back(flow, **params):
	"""Where a finished (or failed) attempt ends: the app's own address, or the sign-in page."""
	if flow.get("app"):
		# straight back to the app: Google is always done in the app's own sheet, which waits for this address. An
		# Android browser sheet does not follow a page's script to an app's address without a tap (2026-11-18).
		if flow.get("nonce"):
			frappe.cache.set_value(NONCE_KEY + flow["nonce"], params, expires_in_sec=CODE_SECONDS)
		frappe.local.response["type"] = "redirect"
		frappe.local.response["location"] = f"{APP_SCHEME}://google?{urlencode(params)}"
		return
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = "/login?" + urlencode({f"social_{k}": v for k, v in params.items() if k == "error"})


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=200, seconds=10 * 60)
def app_result(nonce):
	"""What the app's attempt `nonce` ended with ({code} or {error}), once it has ended; else nothing."""
	key = NONCE_KEY + cstr(nonce)
	if len(cstr(nonce)) < 16:
		return {}
	out = frappe.cache.get_value(key)
	if out:
		frappe.cache.delete_value(key)
	return out or {}


def _google_email(code):
	"""The verified e-mail of the Google account `code` belongs to (None if Google didn't vouch for it)."""
	import jwt

	keys = _keys()
	reply = requests.post(TOKEN_URL, data={
		"code": code, "client_id": keys["client_id"], "client_secret": keys["client_secret"],
		"redirect_uri": _redirect_uri(), "grant_type": "authorization_code"}, timeout=15)
	if not reply.ok:
		return None
	# the token came straight from Google over TLS in answer to our own secret, so its signature needs no second check
	info = jwt.decode(reply.json().get("id_token") or "", options={"verify_signature": False}, audience=keys["client_id"])
	if info.get("iss") not in ISSUERS or not info.get("email_verified"):
		return None
	return cstr(info.get("email")).strip().lower() or None


def _login_of(email):
	user = email and accounts.find_user(email)
	if user and user not in frappe.STANDARD_USERS and frappe.db.get_value("User", user, "enabled"):
		return user


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=30, seconds=10 * 60)
def callback(code=None, state=None, error=None):
	"""Google sends the person back here."""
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
		email = _google_email(code)
	except Exception:
		frappe.log_error(title="Google sign-in failed", message=frappe.get_traceback())
		return _back(flow, error="failed")
	user = _login_of(email)
	if not user:
		return _back(flow, error="no_account")
	if accounts.must_set_password(user):
		accounts.password_is_set(user)  # Google vouched for this e-mail: no code or new password needed first
	if flow.get("app"):
		one_time = frappe.generate_hash(length=40)
		frappe.cache.set_value(CODE_KEY + one_time, user, expires_in_sec=CODE_SECONDS)
		return _back(flow, code=one_time)
	frappe.local.login_manager.login_as(user)
	frappe.db.commit()  # a GET request is not committed otherwise
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = flow.get("redirect_to") or "/" + cstr(
		frappe.local.response.get("home_page")).lstrip("/")


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=20, seconds=10 * 60)
def app_exchange(code, device_name=None, platform=None, app_version=None):
	"""The app's one-time code (from `copticdata://google?code=`) for its device token, as mobile.login gives it."""
	from coptic_sunday_school.audit import write

	key = CODE_KEY + cstr(code)
	user = frappe.cache.get_value(key)
	frappe.cache.delete_value(key)
	if not user or not frappe.db.get_value("User", user, "enabled"):
		frappe.throw(_("This Google sign-in has expired. Try again."), frappe.AuthenticationError)
	token = mobile.new_device(user, device_name, platform, app_version)
	frappe.set_user(user)
	write("Login", ref_doctype="User", ref_name=user, summary=_("Signed in on the phone app with Google"))
	return {"token": token, **mobile.boot()}
