"""Notifications (asked for on 2026-11-05: "notification is primary for iOS"). Every published announcement notifies its
audience: a notification in each one's list (the bell on every page, ss_shell.js) and, on each of their iOS phones, a
notification through Apple (APNs), the app's badge showing how many are unread. Sent once it is published (on submit,
or when its publish time comes: send_due, every five minutes); `notified` marks it done.

Apple: the APNs key (.p8), its Key ID and the team are in Sunday School Settings; without them the notifications are
still made, only no phone is told. A phone's address comes from the app (set_push), with the environment of how the
app was installed: an app from Xcode is "sandbox", from TestFlight or the App Store "production" (tried the other way
when Apple says the address belongs to the other)."""

import json
import time

import frappe
from frappe import _
from frappe.utils import add_days, cint, cstr, get_datetime, now_datetime, strip_html

ANNOUNCEMENT = "Sunday School Announcement"
APP_USERS = "App Users"  # an administrator's, to everyone with the app (announce.py): read in the app's feed
HOSTS = {"production": "https://api.push.apple.com", "sandbox": "https://api.sandbox.push.apple.com"}


# ---- the audience ----

def recipients(doc):
	"""The users who may read this announcement (its students and the servants over its level), but not its author."""
	users = set()
	col = {"Class": "class", "Service": "service", "Church": "church", "Governorate": "governorate",
		   "Diocese": "diocese"}.get(doc.scope_type)
	if col and doc.get(col):  # its students: enrolled in it
		students = frappe.get_all("Student Enrollment", {"status": "Active", col: doc.get(col)}, pluck="student",
								  ignore_permissions=True)
		users |= set(frappe.get_all("Sunday School Student", {"name": ["in", students or ["-"]], "user": ["is", "set"]},
									pluck="user", ignore_permissions=True))
	# servants (any with a current role) and the administrators: each kept if the announcement is theirs to read
	users |= set(frappe.get_all("Servant Assignment", {"is_active": 1, "user": ["is", "set"]}, pluck="user",
								ignore_permissions=True, distinct=True))
	users |= set(frappe.get_all("Has Role", {"role": ["in", ["SS Administrator"]], "parenttype": "User"}, pluck="parent",
								ignore_permissions=True))
	users.discard(doc.published_by or doc.owner)
	enabled = set(frappe.get_all("User", {"name": ["in", list(users) or ["-"]], "enabled": 1}, pluck="name"))
	return sorted(u for u in enabled if frappe.has_permission(ANNOUNCEMENT, "read", doc=doc, user=u))


def on_submit(doc, method=None):
	if doc.publish_on and get_datetime(doc.publish_on) > now_datetime():
		return  # its time comes later: send_due
	frappe.enqueue("coptic_sunday_school.push.notify", name=doc.name, enqueue_after_commit=True, queue="short")


def send_due():
	"""Scheduler, every five minutes: the announcements whose publish time has come and that notified no one yet.
	Only those whose time came within the last day: older ones (before notifications existed) stay quiet."""
	now = now_datetime()
	for name in frappe.get_all(ANNOUNCEMENT, {"docstatus": 1, "notified": 0, "publish_on": ["between", [add_days(now, -1), now]]},
							   pluck="name", ignore_permissions=True):
		notify(name)


def notify(name):
	doc = frappe.get_doc(ANNOUNCEMENT, name)
	if doc.docstatus != 1 or doc.notified:
		return
	doc.db_set("notified", 1, update_modified=False)
	text = " ".join(strip_html(cstr(doc.body)).split())
	if doc.scope_type == APP_USERS:
		# no one's list: it is in the app's own feed (app_feed), signed in or not; every phone with an address is told
		_commit()
		devices = frappe.get_all("SS Device", {"revoked": 0, "push_token": ["is", "set"]}, ["name", "push_token", "push_env", "push_topic"],
								 ignore_permissions=True)
		send_to_devices(devices, doc.title, text[:180], None, {"announcement": doc.name, "app": 1})
		return
	for user in recipients(doc):
		frappe.get_doc({"doctype": "SS Notification", "user": user, "title": doc.title, "body": text[:500],
						"ref_doctype": ANNOUNCEMENT, "ref_name": doc.name}).insert(ignore_permissions=True)
	_commit()
	for user in _notified_users(doc.name):
		n = unread_of(user)
		frappe.publish_realtime("ss_notification", {"unread": n}, user=user)
		send_to_user(user, doc.title, text[:180], n, {"announcement": f"note:{ANNOUNCEMENT}|{doc.name}"})  # tapped: opens الخدمات


def _notified_users(name):
	return frappe.get_all("SS Notification", {"ref_doctype": ANNOUNCEMENT, "ref_name": name}, pluck="user",
						  ignore_permissions=True)


# ---- the app's own notifications (the اليوم page's bell): to all app users, anyone may read them ----

def _live():
	now = now_datetime()
	return {"docstatus": 1, "scope_type": APP_USERS}, [["publish_on", "is", "not set"], ["publish_on", "<=", now]], now


@frappe.whitelist(allow_guest=True)
def app_feed():
	"""What an administrator sent to all app users, published and not expired: newest first."""
	filters, ors, now = _live()
	rows = frappe.get_all(ANNOUNCEMENT, filters, ["name", "title", "body", "publish_on", "expires_on", "attachment", "creation"],
						  or_filters=ors, order_by="creation desc", limit=50, ignore_permissions=True)
	out = []
	for r in rows:
		if r.expires_on and get_datetime(r.expires_on) < now:
			continue
		out.append({"name": r.name, "title": r.title, "body": " ".join(strip_html(cstr(r.body)).split()),
					"attachment": r.attachment, "at": str(r.publish_on or r.creation)})
	return out


@frappe.whitelist(allow_guest=True)
def get_note(name):
	"""One announcement as the app shows it: anyone's if to all app users, else only one who may read it."""
	doc = frappe.get_doc(ANNOUNCEMENT, name)
	if doc.docstatus != 1:
		raise frappe.DoesNotExistError
	if doc.scope_type != APP_USERS and (frappe.session.user == "Guest" or not frappe.has_permission(ANNOUNCEMENT, "read", doc=doc)):
		raise frappe.PermissionError
	return {"name": doc.name, "title": doc.title, "body": " ".join(strip_html(cstr(doc.body)).split()),
			"attachment": doc.attachment, "at": str(doc.publish_on or doc.creation), "app": doc.scope_type == APP_USERS}


# ---- the bell (ss_shell.js) ----

def unread_of(user):
	return frappe.db.count("SS Notification", {"user": user, "read": 0})


@frappe.whitelist()
def unread():
	return unread_of(frappe.session.user)


@frappe.whitelist()
def get_notifications(start=0):
	rows = frappe.get_all("SS Notification", {"user": frappe.session.user},
						  ["name", "title", "body", "ref_doctype", "ref_name", "read", "creation"],
						  order_by="creation desc", start=cint(start), page_length=30, ignore_permissions=True)
	for r in rows:
		try:
			r["actions"] = _actions(r)
		except Exception:
			r["actions"] = None
	return rows


def _actions(n):
	"""What he can do from the list itself: answer a request to lead, or tick a lesson reminder."""
	if n.ref_doctype == "Lesson Leader Excuse" and frappe.db.exists("Lesson Leader Excuse", n.ref_name):
		from coptic_sunday_school.follow_up.doctype.lesson_leader_excuse import lesson_leader_excuse as ex

		x = ex.get_excuse(n.ref_name)
		return {"kind": "respond"} if x["can_respond"] else None
	if n.ref_doctype == "Lesson Preparation" and frappe.db.exists("Lesson Preparation", n.ref_name):
		from coptic_sunday_school.follow_up import lesson_prep

		x = lesson_prep.get_reminder(n.ref_name)
		if not (x["mine"] and x["live"]) or (x["prepared"] and x["aid_prepared"]):
			return None
		return {"kind": "prep", "klass": x["class"], "lesson": not x["prepared"], "aid": not x["aid_prepared"]}
	return None


@frappe.whitelist(methods=["POST"])
def mark_read(name=None, ref_name=None):
	"""One notification (by its name or what it is about), or all of this user's."""
	filters = {"user": frappe.session.user, "read": 0}
	if name:
		filters["name"] = name
	if ref_name:
		filters["ref_name"] = ref_name
	for n in frappe.get_all("SS Notification", filters, pluck="name", ignore_permissions=True):
		frappe.db.set_value("SS Notification", n, "read", 1, update_modified=False)
	return unread_of(frappe.session.user)


# ---- the phone's address (the iOS app, with its device token: mobile.authenticate) ----

@frappe.whitelist(methods=["POST"])
def set_push(push_token, env=None, topic=None):
	from coptic_sunday_school.mobile import retry_on_contention

	return retry_on_contention(_set_push, push_token, env, topic)


def _set_push(push_token, env=None, topic=None):
	device = getattr(frappe.local, "ss_device", None)
	if not device:
		frappe.throw(_("Only the phone app sets its notification address."), frappe.PermissionError)
	push_token = cstr(push_token).strip()[:200]
	# the same phone signed in again elsewhere: only its newest device keeps the address
	for other in frappe.get_all("SS Device", {"push_token": push_token, "name": ["!=", device]}, pluck="name",
								ignore_permissions=True):
		frappe.db.set_value("SS Device", other, "push_token", None, update_modified=False)
	frappe.db.set_value("SS Device", device, {"push_token": push_token,
											  "push_env": env if env in HOSTS else "production",
											  "push_topic": cstr(topic).strip()[:100] or None}, update_modified=False)
	return {"unread": unread_of(frappe.session.user)}


# ---- Apple ----

def _settings():
	s = frappe.get_cached_doc("Sunday School Settings")
	if not (s.get("apns_key") and s.get("apns_key_id") and s.get("apns_team_id")):
		return None
	key = frappe.cache.get_value("ss_apns_key")
	if not key:
		f = frappe.get_doc("File", {"file_url": s.apns_key})
		key = cstr(f.get_content())
		frappe.cache.set_value("ss_apns_key", key, expires_in_sec=3600)
	return {"key": key, "key_id": s.apns_key_id.strip(), "team": s.apns_team_id.strip(),
			"topic": (s.get("apns_topic") or "org.copticdata.copticData").strip()}


def _jwt(conf):
	"""Apple's sign-in for the server: an ES256 token, made again every 50 minutes (Apple takes it up to an hour)."""
	import jwt

	cached = frappe.cache.get_value("ss_apns_jwt")
	if cached:
		return cached
	token = jwt.encode({"iss": conf["team"], "iat": int(time.time())}, conf["key"], algorithm="ES256",
					   headers={"kid": conf["key_id"]})
	frappe.cache.set_value("ss_apns_jwt", token, expires_in_sec=50 * 60)
	return token


def send_to_user(user, title, body, badge, data):
	devices = frappe.get_all("SS Device", {"user": user, "revoked": 0, "push_token": ["is", "set"]},
							 ["name", "push_token", "push_env", "push_topic"], ignore_permissions=True)
	send_to_devices(devices, title, body, badge, data)


def send_to_devices(devices, title, body, badge, data):
	"""badge None: the phone's count is left as it is (the app sets it itself once opened)."""
	if not devices:
		return
	conf = _settings()
	if not conf:
		return
	import httpx

	aps = {"alert": {"title": title, "body": body}, "sound": "default"}
	if badge is not None:
		aps["badge"] = badge
	payload = json.dumps({"aps": aps, **data})
	with httpx.Client(http2=True, timeout=10) as client:
		for d in devices:
			env = d.push_env if d.push_env in HOSTS else "production"
			for attempt in (env, "sandbox" if env == "production" else "production"):
				r = client.post(f"{HOSTS[attempt]}/3/device/{d.push_token}", content=payload, headers={
					"authorization": f"bearer {_jwt(conf)}", "apns-topic": d.push_topic or conf["topic"], "apns-push-type": "alert",
					"apns-priority": "10"})
				if r.status_code == 200:
					if attempt != env:
						frappe.db.set_value("SS Device", d.name, "push_env", attempt, update_modified=False)
					break
				reason = (r.json() if r.content else {}).get("reason")
				if r.status_code == 400 and reason == "BadDeviceToken" and attempt == env:
					continue  # the address is the other environment's: try there
				if r.status_code == 410 or reason in ("BadDeviceToken", "Unregistered"):
					frappe.db.set_value("SS Device", d.name, "push_token", None, update_modified=False)
				elif r.status_code == 403 and reason in ("ExpiredProviderToken", "InvalidProviderToken"):
					frappe.cache.delete_value("ss_apns_jwt")
				frappe.log_error(f"APNs {r.status_code} {reason} for {d.name}", "Phone notification")
				break
	_commit()


def _commit():
	"""A background job commits as it goes (the notifications are kept even if Apple fails); a test never does, or its
	records would stay on the site."""
	if not frappe.flags.in_test:
		frappe.db.commit()
