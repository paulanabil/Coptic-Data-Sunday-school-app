"""Changing a password (asked for on 2026-11-03), on www/reset-password: with the current password, or with a
six-digit code sent to the account's e-mail (logins with a real e-mail only; a mobile-only login has a placeholder)
or on Telegram to the account's mobile (telegram.py).
The sign-in page's "Forgot password" sends the same code (hooks.override_whitelisted_methods).

Security: the code is random (secrets), kept only as a keyed hash in the cache for 10 minutes, good for one use and
5 tries; sending is limited to one code a minute per account, the answers never tell whether an account exists, and the
new password goes through Frappe's own reset (strength rules, its reset key, other sessions signed out)."""

import hashlib
import hmac
import secrets

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, now_datetime

from coptic_sunday_school.accounts import MOBILE_DOMAIN, find_user

CODE_TTL = 10 * 60
MAX_TRIES = 5
RESEND_AFTER = 60  # seconds between two codes (the page's send buttons count it down)


def _cache_key(user):
	return f"ss_reset_code|{user}"


def _hash(user, code):
	secret = frappe.local.conf.get("encryption_key") or frappe.local.conf.get("secret_key") or ""
	return hmac.new(secret.encode(), f"{user}|{code}".encode(), hashlib.sha256).hexdigest()


def code_email(user):
	"""The address a code may go to: an enabled login's own e-mail, not a placeholder."""
	if not user or user in frappe.STANDARD_USERS:
		return None
	row = frappe.db.get_value("User", user, ["email", "enabled"], as_dict=True)
	if not row or not row.enabled or not row.email or row.email.endswith("@" + MOBILE_DOMAIN):
		return None
	return row.email


def masked(email):
	name, _at, domain = (email or "").partition("@")
	return f"{name[:2]}{'•' * max(2, len(name) - 2)}@{domain}" if domain else ""


def _who(login):
	"""The account: the signed-in user, or the one a guest names by e-mail or mobile."""
	if frappe.session.user != "Guest":
		return frappe.session.user
	return find_user(login)


def issue_code(user):
	"""A new code for `user` (its hash kept), or None within RESEND_AFTER of the last one (the only limit on sending,
	by his own wish on 2026-11-10: no cap per 10 minutes and none per network on the sign-in page's request)."""
	key = _cache_key(user)
	entry = frappe.cache.get_value(key) or {}
	now = now_datetime().timestamp()
	sent = [t for t in entry.get("sent", []) if t > now - CODE_TTL]
	if sent and now - sent[-1] < RESEND_AFTER:
		return None
	code = f"{secrets.randbelow(10**6):06d}"
	frappe.cache.set_value(key, {"hash": _hash(user, code), "tries": 0, "sent": [*sent, now_datetime().timestamp()],
								 "until": now_datetime().timestamp() + CODE_TTL}, expires_in_sec=CODE_TTL)
	return code


def _send(user):
	email = code_email(user)
	code = email and issue_code(user)
	if not code:
		return
	lang = frappe.db.get_value("User", user, "language") or "ar"
	frappe.sendmail(
		recipients=[email],
		subject=_("Your Coptic Data code: {0}", lang=lang).format(code),
		message=frappe.render_template("templates/emails/ss_reset_code.html", {
			"code": code, "minutes": CODE_TTL // 60, "lang": lang,
			"link": frappe.utils.get_url("/reset-password"),
		}),
		now=True,
		retry=1,
	)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def send_code(login=None, channel="email"):
	"""Send a code to the account's e-mail, or on Telegram (telegram.py: straight away when his Telegram is linked,
	otherwise once he opens the bot and shares his number). The answer is the same whether or not there is such an
	account."""
	from coptic_sunday_school import telegram

	user = _who(login)
	try:
		if channel == "telegram":
			telegram.send_code(user)
		else:
			_send(user)
	except Exception:
		frappe.clear_messages()
		frappe.log_error(title="Password code could not be sent", message=frappe.get_traceback())
	out = {"sent_to": None}
	if channel == "telegram":
		out["telegram"] = telegram.bot_link()
	elif frappe.session.user != "Guest":
		email = code_email(user)
		out["sent_to"] = masked(email) if email else None
	return out


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=5, seconds=60 * 60)
def reset_password(user):
	"""Sign-in page → Forgot password (in place of Frappe's link by e-mail): the same code, the same generic answer."""
	try:
		_send(find_user(user))
	except Exception:
		frappe.clear_messages()
		frappe.log_error(title="Password code could not be sent", message=frappe.get_traceback())
	frappe.msgprint(
		_("If this account has an e-mail, a code was sent to it. Enter it on the {0} page.").format(
			f'<a href="/reset-password">{_("Reset Password")}</a>'),
		title=_("Password Reset"),
	)


def _check_strength(new_password):
	from frappe.core.doctype.user.user import handle_password_test_fail, test_password_strength

	if not new_password or len(new_password) > 512:
		frappe.throw(_("Password size exceeded the maximum allowed size.") if new_password else _("Choose your new password first."))
	feedback = (test_password_strength(new_password) or {}).get("feedback")
	if feedback and not feedback.get("password_policy_validation_passed", False):
		handle_password_test_fail(feedback)


def _wrong():
	frappe.throw(_("The code is wrong or has expired. Ask for a new one."), title=_("Password Reset"))


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=15 * 60)
def reset_with_code(code, new_password, login=None):
	"""A right code (within its time and tries) sets the new password through Frappe's own reset."""
	from frappe.core.doctype.user.user import update_password

	_check_strength(new_password)
	user = _who(login)
	key = user and _cache_key(user)
	entry = key and frappe.cache.get_value(key)
	if not entry or not entry.get("hash"):
		_wrong()
	left = int(entry["until"] - now_datetime().timestamp())
	entry["tries"] = cint(entry.get("tries")) + 1
	ok = hmac.compare_digest(entry["hash"], _hash(user, str(code or "").strip()))
	if ok or entry["tries"] >= MAX_TRIES or left <= 0:
		entry.pop("hash")  # used, or too many tries: ask for a new one
	if left > 0:
		frappe.cache.set_value(key, entry, expires_in_sec=left)
	if not ok or entry["tries"] > MAX_TRIES or left <= 0:
		_wrong()
	link = frappe.get_doc("User", user)._reset_password()
	return _done(update_password(new_password, logout_all_sessions=1, key=link.split("key=", 1)[1].split("&", 1)[0]))


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=10, seconds=15 * 60)
def change_password(old_password, new_password):
	"""The signed-in user's password, given the current one (Frappe's own change, other sessions signed out)."""
	from frappe.core.doctype.user.user import update_password

	from frappe.utils.password import check_password

	_check_strength(new_password)
	check_password(frappe.session.user, old_password)  # a wrong one fails here, and counts as a failed sign-in
	return _done(update_password(new_password, logout_all_sessions=1, old_password=old_password))


def _done(result):
	"""Frappe answers a refused change with a message (HTTP 410) rather than an error: make it one."""
	if frappe.local.response.get("http_status_code") == 410:
		frappe.throw(result or _("Something went wrong. Try again."), title=_("Password Reset"))
	return result
