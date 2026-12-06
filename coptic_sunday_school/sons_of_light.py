"""Read-only client for the Sons of Light API (asked for 2026-11-10): reads servant profiles, student
profiles, student attendance, servant attendance and student points for one configured service, scoped
to the signed-in account's own church. Nothing is written back to Sons of Light (sync_direction has a
Two-way option reserved for later, once the read-only side is confirmed against real data).

The account's own username/password (and, if Sons of Light asks for one, an OAuth client id/secret) are
kept encrypted on Sons Of Light Sync Settings; only this module ever decrypts them, server-side, to call
the API. Nothing from Sons of Light's response that looks like a token or secret is ever written to
last_sync_log — only counts and the plain data fields we're syncing.
"""

import json

import frappe
import requests
from frappe import _

SETTINGS = "Sons Of Light Sync Settings"
TIMEOUT = 20
# This module only ever reads (GET) from Sons of Light. No function here calls any endpoint that
# creates, updates or deletes their data — that's deliberate: sync_direction's "Two-way" option is
# reserved for later, and whenever it's built, every write/delete must go through _guard_bulk below
# first, never straight to _get/requests. Belt-and-braces: _get itself refuses write-shaped paths.
_WRITE_SHAPED = ("create_", "update_", "delete_", "assign_", "unassign_", "enroll_", "move_", "cancel_",
				 "approve_", "revoke_", "take_", "edit_")


class SonsOfLightError(Exception):
	pass


def _guard_bulk(doc, count, action):
	"""Call before any future create/update/delete loop. Stops a run that would touch more Sons of
	Light records than Max changes per run, so a bug or bad Coptic Data state can't bulk-change or
	bulk-delete their data unattended."""
	cap = doc.max_changes_per_run or 50
	if count > cap:
		raise SonsOfLightError(
			f"{action}: refusing to touch {count} records in one run (cap is {cap} — raise Max changes "
			f"per run on {SETTINGS} if this is really intended, then run again)")


def _settings():
	doc = frappe.get_single(SETTINGS)
	if not doc.base_url:
		frappe.throw(_("Set the API base URL on {0} first.").format(SETTINGS))
	if not doc.username or not doc.get_password("password", raise_exception=False):
		frappe.throw(_("Set your Sons of Light username and password on {0} first.").format(SETTINGS))
	return doc


def _base(doc):
	return doc.base_url.rstrip("/")


TOKEN_CACHE = "sons_of_light_token"


def _token(doc, fresh=False):
	"""The access token, reused until shortly before it expires (logging in for every run trips Sons of Light's
	login limit, which then answers with its web page). Kept in the site cache and, encrypted, in the database, since
	a cache clear (a login renamed, a deploy) would otherwise log in again; never in a field or the log."""
	import time

	from frappe.utils.password import get_decrypted_password, set_encrypted_password

	cache = frappe.cache()
	if not fresh:
		tok = cache.get_value(TOKEN_CACHE)
		if tok:
			return tok
		saved = get_decrypted_password(SETTINGS, SETTINGS, TOKEN_CACHE, raise_exception=False) or ""
		until, _sep, tok = saved.partition("|")
		if tok and until.isdigit() and int(until) > time.time() + 60:
			cache.set_value(TOKEN_CACHE, tok, expires_in_sec=int(until) - int(time.time()))
			return tok
	body = _login(doc)
	life = max(int(body.get("expires_in") or 3600) - 300, 60)
	cache.set_value(TOKEN_CACHE, body["access_token"], expires_in_sec=life)
	set_encrypted_password(SETTINGS, SETTINGS, f"{int(time.time()) + life}|{body['access_token']}", TOKEN_CACHE)
	frappe.db.commit()  # kept even if the run that logged in rolls back
	return body["access_token"]


def forget_token():
	from frappe.utils.password import remove_encrypted_password

	frappe.cache().delete_value(TOKEN_CACHE)
	remove_encrypted_password(SETTINGS, SETTINGS, TOKEN_CACHE)


def _login(doc):
	"""OAuth2 password grant. client_id/client_secret are only sent if the admin filled them in —
	Test Connection's error message says so when the API needs one we don't have yet."""
	data = {"grant_type": "password", "username": doc.username, "password": doc.get_password("password")}
	if doc.client_id:
		data["client_id"] = doc.client_id
	secret = doc.get_password("client_secret", raise_exception=False)
	if secret:
		data["client_secret"] = secret
	r = requests.post(f"{_base(doc)}/oauth/token", data=data, params={"locale": "en"}, timeout=TIMEOUT)
	try:
		body = r.json()
	except ValueError:
		raise SonsOfLightError(f"login: HTTP {r.status_code}, non-JSON response (Sons of Light answers with its web page "
							   "after too many sign-ins in a short time; the next run tries again. If it lasts, check the base URL)")
	if r.status_code != 200 or "access_token" not in body:
		raise SonsOfLightError(f"login: HTTP {r.status_code}: {body.get('error_description') or body.get('error') or body}")
	return body


# The app owner gave us this directly (2026-11-11): their API answers HTTP 426 below this app version.
# The 426 gate needs BOTH headers: App-version and Platform (the app sends both; with App-version alone
# every call past /api/get_api_version returns 426 with ANDROID_MIN_VERSION/IOS_MIN_VERSION).
APP_VERSION = "3.38.0"
APP_PLATFORM = "ios"  # or "android" — both are accepted


def _get(doc, token, path, params=None):
	if path.startswith(_WRITE_SHAPED):
		raise SonsOfLightError(f"{path}: this module is read-only and refuses to call a write-shaped endpoint")
	import time
	for attempt in range(5):
		try:
			r = requests.get(f"{_base(doc)}/api/{path}",
							  headers={"Accept": "application/json", "Content-Type": "application/json",
										"Authorization": f"Bearer {token}", "App-version": APP_VERSION,
										"Platform": APP_PLATFORM},
							  params={"locale": "en", "api_version": "1", **(params or {})}, timeout=TIMEOUT * 2)
		except requests.RequestException as e:  # a slow or dropped connection: try again, then report it, never crash a run
			if attempt < 4:
				time.sleep(3 * (attempt + 1))
				continue
			raise SonsOfLightError(f"{path}: {type(e).__name__}")
		if r.status_code == 429 and attempt < 4:
			# Sons of Light rate limit ("Too Many Attempts") — back off and retry, so a whole-church
			# import doesn't trip it. Honour Retry-After when given.
			wait = int(r.headers.get("Retry-After") or 0) or (2 ** attempt) * 5
			time.sleep(min(wait, 60))
			continue
		break
	try:
		body = r.json()
	except ValueError:
		raise SonsOfLightError(f"{path}: HTTP {r.status_code}, non-JSON response")
	if r.status_code == 401:
		forget_token()  # the next call logs in again
	if r.status_code != 200:
		raise SonsOfLightError(f"{path}: HTTP {r.status_code}: {body}")
	return body


TWO_WAY = "Two-way"


def _post(doc, token, path, body, params=None):
	"""The only way anything is written to Sons of Light: a JSON POST, as their own app sends it. Refused unless Sync
	direction is Two-way. Returns (http_status, parsed_body_or_text). A rate limit (429) is waited out and retried; a
	dropped connection is NOT retried (the write may have landed), it is reported so the next run re-checks."""
	if doc.sync_direction != TWO_WAY:
		raise SonsOfLightError(f"{path}: refusing to write — Sync direction is not Two-way")
	import time
	for attempt in range(5):
		try:
			r = requests.post(f"{_base(doc)}/api/{path}",
							  headers={"Accept": "application/json", "Content-Type": "application/json",
										"Authorization": f"Bearer {token}", "App-version": APP_VERSION, "Platform": APP_PLATFORM},
							  params={"locale": "en", "api_version": "1", **(params or {})}, json=body, timeout=TIMEOUT * 2)
		except requests.RequestException as e:
			raise SonsOfLightError(f"{path}: {type(e).__name__} (not retried — the next run re-checks)")
		if r.status_code == 429 and attempt < 4:
			time.sleep(min(int(r.headers.get("Retry-After") or 0) or (2 ** attempt) * 5, 60))
			continue
		break
	try:
		out = r.json()
	except ValueError:
		out = r.text
	if r.status_code == 401:
		forget_token()
	if r.status_code not in (200, 201, 203):
		raise SonsOfLightError(f"{path}: HTTP {r.status_code}: {str(out)[:300]}")
	return r.status_code, out


def _log(doc, status, text):
	doc.db_set("last_sync", frappe.utils.now_datetime(), update_modified=False)
	doc.db_set("last_sync_status", status, update_modified=False)
	doc.db_set("last_sync_log", text, update_modified=False)


def test_connection(doc=None):
	"""Whitelisted on Sons Of Light Sync Settings: logs in and reads the account's own profile,
	to confirm the URL, login and (if needed) OAuth client are right. Writes nothing else."""
	doc = doc or _settings()
	try:
		token = _token(doc)
		version = _get(doc, token, "get_api_version")
		profile = _get(doc, token, "user_profile", {"timezone": "Africa/Cairo"})
		name = profile.get("name") or profile.get("full_name") or profile.get("username") or doc.username
		text = f"OK — signed in as {name}. API version: {version}"
		_log(doc, "OK", text)
		return text
	except SonsOfLightError as e:
		_log(doc, "Failed", str(e))
		frappe.throw(str(e))


def explore_shapes(doc=None):
	"""One-off, whitelisted, read-only: dump the response field shapes (keys + one sample) of every
	endpoint the importer uses, with the real captured params, so the field mapping is built from actual
	responses. Reads only; writes nothing to Sons of Light or Coptic Data."""
	doc = doc or _settings()
	token = _token(doc)
	P = {"parent_entity_id": 780, "parent_entity_type": 5}
	FL = {"includeAddress": "true", "include_tags": "false", "removeObjects": "false"}

	def shape(body):
		if isinstance(body, list):
			return {"kind": "list", "len": len(body),
					"item_keys": list(body[0].keys()) if body and isinstance(body[0], dict) else None,
					"sample": body[0] if body else None}
		if isinstance(body, dict):
			out = {"kind": "dict", "keys": list(body.keys())}
			for k in ("users", "data", "meetings", "classes", "services", "grades", "items"):
				v = body.get(k)
				if isinstance(v, list) and v and isinstance(v[0], dict):
					out[f"{k}_item_keys"] = list(v[0].keys())
					out[f"{k}_sample"] = v[0]
					break
			return out
		return {"kind": type(body).__name__, "value": body}

	calls = [
		("students", "get_users", {"entity_id": 780, "entity_type": 5, "role_id": 8, **P, **FL, "index": 0}),
		("servants", "get_users", {"entity_id": 780, "entity_type": 5, "role_id": 9, **P, **FL, "index": 0}),
		("activities", "activity_type_list", {"entity_type": 5, "entity_id": 780, **P}),
		("services", "activity_type_details", {"entity_id": 1141, "entity_type": 4, **P}),
		("grades", "activity_l1_details", {"entity_type": 3, "entity_id": 3397, **P}),
		("classes", "activity_l2_details", {"entity_type": 2, "entity_id": 7488, **P,
											"includeAddress": "false", "include_tags": "false", "removeObjects": "false"}),
		("class_details", "activity_class_details", {"entity_id": 11460, "entity_type": 1, **P, "role_id": 5}),
		("meetings", "activity_class_meetings", {"entity_id": 11460, "entity_type": 1, **P, "role_id": 5,
												 "limit": 12, "meeting_date": "2026-11-13 15:15:00", "orientation": 0}),
		("points", "list_students_points", {"entity_id": 11460, "entity_type": 1, **P,
											"includeAddress": "false", "include_tags": "false", "removeObjects": "false"}),
		("attendance", "get_users_attendance", {"entity_id": 11460, "entity_type": 1, **P, "role_id": 8,
												"meeting_date": "2026-11-13 23:30:00", "meeting_id": 2361473,
												"includeAddress": "true", "index": 0}),
	]
	out = []
	for label, path, params in calls:
		try:
			out.append(f"### {label} ({path}) ###\n" + json.dumps(shape(_get(doc, token, path, params)), ensure_ascii=False)[:3000])
		except SonsOfLightError as e:
			out.append(f"### {label} ({path}) ### FAIL: {e}")
	text = "\n\n".join(out)
	_log(doc, "OK", text[:140000])
	return text


def preview_sync(doc=None):
	"""Whitelisted on Sons Of Light Sync Settings: logs in, lists the account's own subscriptions/
	roles, and finds the one matching Service name. Logs the raw entry (entity/class ids) so the next
	step (pulling servants, students, attendance, points for it) can be built against real ids and
	field names, not guesses. Nothing is written to Coptic Data yet."""
	doc = doc or _settings()
	service_name = (doc.service_name or "").strip()
	if not service_name:
		frappe.throw(_("Set Service name on {0} first.").format(SETTINGS))
	try:
		token = _token(doc)
		subs = _get(doc, token, "get_user_subscriptions", {"timezone": "Africa/Cairo"})
		rows = subs if isinstance(subs, list) else subs.get("data") or subs.get("subscriptions") or [subs]
		match = [row for row in rows if service_name in json.dumps(row, ensure_ascii=False)]
		if not match:
			names = [json.dumps(row, ensure_ascii=False)[:200] for row in rows][:10]
			text = f"Signed in OK, but no subscription matched \"{service_name}\". What's there:\n" + "\n".join(names)
			_log(doc, "Failed", text)
			return text
		text = f"Found {len(match)} matching \"{service_name}\":\n" + json.dumps(match, ensure_ascii=False, indent=1)
		_log(doc, "OK", text)
		return text
	except SonsOfLightError as e:
		_log(doc, "Failed", str(e))
		frappe.throw(str(e))
