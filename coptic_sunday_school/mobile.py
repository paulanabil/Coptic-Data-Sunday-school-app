"""The phone app's server side: the Coptic Data app's الخدمات tab, a small app of its own inside it.

Sign-in. `login` checks the password the way the web login does (same lockout, login by email, mobile or user
name; a new login takes any password once and must then choose one, see accounts.py) and gives the phone a random
device token. Only the token's hash is kept, on an SS Device row that the user
(My devices) or an administrator can revoke. Each request then carries the token in the X-Coptic-Device header and
`authenticate` (an auth hook) makes that user the session user, so every permission rule applies as on the web.

Screens. The home lists the SS Mobile Tool rows this user may open; administrators edit them in the desk, so the
phone's menu changes without an app update. Lists and forms are drawn from each DocType's meta (Customize Form
changes included), and a few screens the desk builds in JavaScript have native versions on the phone (WIDGETS)."""

import hashlib
import json
import re
import secrets
import time

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, cint, cstr, get_datetime, getdate, now_datetime, strip_html, time_diff_in_seconds, today

from coptic_sunday_school import accounts
from coptic_sunday_school.arabic import normalize
from coptic_sunday_school.permissions import get_assignments, is_admin, servant_of, student_of

DEVICE_HEADER = "X-Coptic-Device"
# all a login that still has to choose its password may call
FIRST_LOGIN_METHODS = {f"coptic_sunday_school.mobile.{m}" for m in ("boot", "logout", "set_first_password")}
SEEN_EVERY = 300  # seconds between last-seen updates of a device
PAGE_MAX = 100

# the groups of the tool menu: key (SS Mobile Tool.category) → (English, Arabic), as the desk sidebar groups them
CATEGORIES = {
	"Daily": ("Daily", "اليوميات"),
	"Reports": ("Reports", "التقارير"),
	"People": ("Students & servants", "المخدومين والخدام"),
	"Competitions": ("Competitions", "المسابقات"),
	"Structure": ("Structure", "الهيكل"),
	"Administration": ("Administration", "الاداره"),
	"Account": ("Account", "الحساب"),
}

# HTML fields the desk fills with JavaScript: the phone draws its own version (others are left out)
WIDGETS = {
	("Sunday School Class", "lesson_leaders_html"): "lesson_leaders",
	("Sunday School Student", "enrollments_html"): "student_enrollments",
	("Sunday School Servant", "assignments_html"): "servant_assignments",
	("Class Competition", "standings_html"): "standings",
}
# a summary above the form (the desk's indicators / competition boxes): widget and the method that feeds it
HEADERS = {
	"Sunday School Student": ("student_summary",
							  "coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student.get_profile_summary"),
	"Sunday School Servant": ("servant_summary",
							  "coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant.get_profile_summary"),
	"Sunday School Class": ("class_competitions",
							"coptic_sunday_school.communication.doctype.class_competition.class_competition.get_competitions"),
}
# the desk's custom buttons: whitelisted document methods, shown when `when(doc)` holds
ACTIONS = {
	"Points Transaction": [dict(method="reverse", label="Reverse", style="danger", confirm="Reverse these points?",
								args=[dict(fieldname="reason", fieldtype="Small Text", label="Reason")],
								when=lambda d: not d.get("reversed_by") and not d.get("reverses"))],
	"Class Points": [dict(method="reverse", label="Reverse", style="danger", confirm="Reverse these points?",
						  args=[dict(fieldname="reason", fieldtype="Small Text", label="Reason")],
						  when=lambda d: not d.get("reversed_by") and not d.get("reverses"))],
}


# ---------- sign-in ----------

def _hash(token):
	return hashlib.sha256(token.encode()).hexdigest()


def new_device(user, device_name=None, platform=None, app_version=None):
	"""A new SS Device for `user` and its token (returned once; only the hash is kept)."""
	token = secrets.token_urlsafe(32)
	frappe.get_doc({
		"doctype": "SS Device", "user": user, "device_name": cstr(device_name)[:140] or _("Phone"),
		"platform": cstr(platform)[:140], "app_version": cstr(app_version)[:140], "token_hash": _hash(token),
		"signed_in_on": now_datetime(), "last_seen": now_datetime(), "last_ip": getattr(frappe.local, "request_ip", None),
	}).insert(ignore_permissions=True)
	return token


def _device(token):
	"""The SS Device a token belongs to, if it may still sign in."""
	device = frappe.db.get_value("SS Device", {"token_hash": _hash(cstr(token))}, ["name", "user", "revoked", "last_seen"],
								 as_dict=True)
	if device and not device.revoked and frappe.db.get_value("User", device.user, "enabled"):
		return device


def authenticate():
	"""auth_hooks: a request with a device token runs as that device's user (a revoked one gets 401)."""
	token = frappe.get_request_header(DEVICE_HEADER)
	if not token or frappe.session.user not in ("", "Guest", None):
		return
	device = _device(token)
	if not device:
		raise frappe.AuthenticationError
	form_dict = frappe.local.form_dict
	frappe.set_user(device.user)
	frappe.local.form_dict = form_dict  # set_user empties it (Frappe's API-key sign-in puts it back the same way)
	frappe.local.ss_device = device.name
	if accounts.must_set_password(device.user) and \
			(getattr(frappe.local.request, "path", None) or "").rsplit("/", 1)[-1] not in FIRST_LOGIN_METHODS:
		raise accounts.PasswordNotSetError(_("Choose your new password first."))
	if not device.last_seen or time_diff_in_seconds(now_datetime(), device.last_seen) > SEEN_EVERY:
		# The app sends several requests at once (right after signing in above all); only the first of them writes, or
		# their writes to this one row deadlock and the transaction of the others is lost (a 500 on the first screen).
		if frappe.cache.set(frappe.cache.make_key(f"ss_seen:{device.name}"), 1, nx=True, ex=SEEN_EVERY):
			frappe.db.set_value("SS Device", device.name, {"last_seen": now_datetime(),
														   "last_ip": getattr(frappe.local, "request_ip", None)},
								update_modified=False)
			frappe.db.commit()  # a GET request is not committed otherwise


def contention(e):
	"""Whether `e` is two requests meeting on one row (a deadlock, or what is left of one: its savepoint gone)."""
	while e is not None:
		if isinstance(e, frappe.QueryDeadlockError) or (getattr(e, "args", None) or [None])[0] in (1020, 1205, 1213, 1305):
			return True
		e = e.__cause__ or e.__context__
	return False


def retry_on_contention(fn, *args, tries=4, **kwargs):
	"""Runs `fn` again (from a rolled-back start) when it meets another request on the same row."""
	for attempt in range(tries):
		try:
			return fn(*args, **kwargs)
		except Exception as e:
			if not contention(e) or attempt == tries - 1:
				raise
			frappe.db.rollback()
			time.sleep(0.2 * (attempt + 1))


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=10 * 60)
def login(usr, pwd=None, device_name=None, platform=None, app_version=None):
	"""Password check as on the web, then a new device token (returned once; only its hash is kept)."""
	from frappe.auth import LoginManager, validate_ip_address
	from frappe.twofactor import should_run_2fa

	from coptic_sunday_school.audit import write

	manager = getattr(frappe.local, "login_manager", None) or LoginManager()
	usr = accounts.find_user(usr) or usr  # a login with no password yet fails here: its first sign-in is by e-mail code
	manager.authenticate(user=usr, pwd=pwd)
	user = manager.user
	if should_run_2fa(user):
		frappe.throw(_("This account signs in with a second step, which the phone app doesn't support yet. "
					   "Sign in on the website."), frappe.AuthenticationError)
	validate_ip_address(user)
	token = new_device(user, device_name, platform, app_version)
	frappe.set_user(user)
	write("Login", ref_doctype="User", ref_name=user, summary=_("Signed in on the phone app"))
	return {"token": token, **boot()}


# The app that shows the site (lib/khidma/site_view.dart, asked for on 2026-11-03: "the session must not expire ever
# for the logged user through the app"). The web session ends after System Settings' inactivity time, as in any
# browser; the app keeps a device token instead, taken once it is signed in (link_device), and when the site asks it
# to sign in again it posts that token to open_site, which starts a new web session. Signing out on the site
# revokes it (ss_offline.js tells the app, which calls logout).

@frappe.whitelist(methods=["POST"])
def link_device(device_name=None, platform=None, app_version=None):
	"""A device token for the app this web session is signed in from (returned once; only its hash is kept)."""
	user = frappe.session.user
	if user in ("Guest", None) or accounts.must_set_password(user):
		raise frappe.PermissionError
	return {"token": new_device(user, device_name, platform, app_version)}


def _login_as(user):
	"""Starts the web session; the user row is written by the app's other requests at sign-in too."""
	return retry_on_contention(frappe.local.login_manager.login_as, user)


@frappe.whitelist(allow_guest=True, methods=["POST", "GET"])
@rate_limit(limit=30, seconds=10 * 60)
def open_site(token=None, redirect_to=None, quiet=0):
	"""The app's way back in: its device token starts a new web session, then on to the page asked for. A token that
	no longer signs in leads to the sign-in page, marked so that the app forgets it. `quiet`: the page already on show
	(a saved copy, ss_offline.js) signs in again behind it and only needs the new session's CSRF token."""
	if frappe.request and frappe.request.method == "GET":
		# a refresh of this page (its answer to the app's POST): nothing to sign in with, so on to the home page, where
		# the app signs in anew if the session isn't there
		frappe.local.response["type"] = "redirect"
		frappe.local.response["location"] = "/"
		return
	device = token and _device(token)
	if cint(quiet):
		if not device or accounts.must_set_password(device.user):
			return {"unlinked": 1}
		_login_as(device.user)
		return {"user": device.user, "csrf_token": frappe.sessions.get_csrf_token()}
	frappe.local.response["type"] = "redirect"
	if not device or accounts.must_set_password(device.user):
		frappe.local.response["location"] = "/login?ss_unlinked=1"
		return
	_login_as(device.user)
	target = cstr(redirect_to)
	if not target.startswith("/") or target.startswith("//") or target.startswith("/login"):
		target = "/" + (frappe.local.response.get("home_page") or "").lstrip("/")  # Frappe gives "desk", not "/desk"
	frappe.local.response["location"] = target


@frappe.whitelist(allow_guest=True, methods=["GET"])
def session_info():
	"""Who is signed in here, and this session's CSRF token: a desk page opened from its saved copy (ss_sw.js) carries
	the token of the session it was saved in."""
	user = frappe.session.user
	return {"user": user, "csrf_token": frappe.sessions.get_csrf_token() if user != "Guest" else None}


@frappe.whitelist(methods=["POST"])
def set_first_password(new_password):
	"""A new login's own password, chosen right after its first sign-in (see accounts.py)."""
	accounts.set_first_password(new_password)
	return boot()


@frappe.whitelist(methods=["POST"])
def logout():
	"""Sign this phone out: its token stops working."""
	device = getattr(frappe.local, "ss_device", None)
	if device:
		frappe.db.set_value("SS Device", device, "revoked", 1, update_modified=False)
	return {"ok": True}


@frappe.whitelist()
def devices():
	"""The phones signed in to this account (this one first)."""
	current = getattr(frappe.local, "ss_device", None)
	rows = frappe.get_all("SS Device", {"user": _user(), "revoked": 0},
						  ["name", "device_name", "platform", "app_version", "signed_in_on", "last_seen", "last_ip"],
						  order_by="last_seen desc", ignore_permissions=True)
	for r in rows:
		r.current = r.name == current
	rows.sort(key=lambda r: not r.current)
	return rows


@frappe.whitelist(methods=["POST"])
def revoke_device(name):
	"""Sign one of my phones out (an administrator may sign out anyone's)."""
	owner = frappe.db.get_value("SS Device", name, "user")
	if owner != _user() and not is_admin():
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	frappe.db.set_value("SS Device", name, "revoked", 1, update_modified=False)
	return devices()


def _user():
	if frappe.session.user in ("", "Guest", None):
		frappe.throw(_("Please sign in"), frappe.AuthenticationError)
	return frappe.session.user


# ---------- home ----------

@frappe.whitelist()
def boot(opened=0):
	"""Who is signed in, and the tools this user may open (the phone keeps its own order of them). `opened`: the app was
	just started, so a login with several profiles is asked again which one (accounts.forget_profile; 2026-11-10)."""
	user = _user()
	if frappe.utils.cint(opened):
		accounts.forget_profile(user=user)
	u = frappe.db.get_value("User", user, ["full_name", "user_image", "email", "mobile_no"], as_dict=True)
	if accounts.must_set_password(user):  # the phone asks for the new password before anything else
		return {"user": user, "full_name": u.full_name, "email": u.email, "mobile": u.mobile_no,
				"must_set_password": True, "categories": [], "tools": [], "server_time": str(now_datetime())}
	servant, student = servant_of(user), student_of(user)
	image = u.user_image or (servant and frappe.db.get_value("Sunday School Servant", servant, "servant_image")) \
		or (student and frappe.db.get_value("Sunday School Student", student, "student_image"))
	return {
		"user": user, "full_name": u.full_name, "email": u.email, "mobile": u.mobile_no, "image": image,
		"servant": servant, "student": student, "is_admin": is_admin(user), "places": _places(user),
		"profiles": accounts.my_profiles(), "notices": _notices(user),
		"categories": [{"key": k, "label": _label(*v)} for k, v in CATEGORIES.items()],
		"tools": tools(), "server_time": str(now_datetime()),
	}


def _notices(user):
	"""Unread notes for the sign-in (a student profile merged into this login, 2026-11-10)."""
	return frappe.get_all("Notification Log", {"for_user": user, "read": 0, "document_type": "Sunday School Student"},
						  ["name", "subject", "creation"], order_by="creation desc", limit=10, ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def dismiss_notice(name):
	if frappe.db.get_value("Notification Log", name, "for_user") != _user():
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	frappe.db.set_value("Notification Log", name, "read", 1)


def _label(en, ar):
	return ar if (frappe.local.lang or "").startswith("ar") else en


def _places(user):
	"""Where the user serves (role · place) and, for a student, his classes: shown under his name."""
	out = []
	for a in get_assignments(user):
		level = a.scope_type
		doctype = {"Class": "Sunday School Class", "Service": "Sunday School Service", "Church": "Church",
				   "Governorate": "Governorate", "Diocese": "Diocese"}.get(level)
		out.append({"role": _(a.assignment_role), "doctype": doctype, "name": a.scope_name,
					"title": _title(doctype, a.scope_name) if doctype else a.scope_name})
	student = student_of(user)
	if student:
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import current_places

		for c in current_places(student)["classes"]:
			out.append({"role": _("Student"), "doctype": "Sunday School Class", "name": c,
						"title": _title("Sunday School Class", c)})
	return out


def tools():
	rows = frappe.get_all("SS Mobile Tool", {"enabled": 1}, ["*"], order_by="sequence asc, label asc", ignore_permissions=True)
	ar = (frappe.local.lang or "").startswith("ar")
	out = []
	for t in rows:
		if not _may_open(t):
			continue
		single = bool(t.ref_doctype and frappe.get_meta(t.ref_doctype).issingle)
		out.append({
			"key": t.tool_key, "label": t.label_ar if ar else t.label, "category": t.category, "kind": t.kind,
			"screen": t.screen if t.kind == "Screen" else None, "doctype": t.ref_doctype, "report": t.report, "single": single,
			"filters": frappe.parse_json(t.filters_json) if t.filters_json else None,
			"icon": t.icon or "apps", "color": t.color or "Green", "pinned": cint(t.pinned),
			"description": t.description,
		})
	return out


def _may_open(t):
	roles = set(frappe.get_roles())
	admin = is_admin()
	if t.audience == "Administrators" and not admin:
		return False
	if t.audience == "Servants" and not (admin or "SS Servant" in roles):
		return False
	if t.audience == "Students" and not student_of():
		return False
	try:
		if t.kind in ("List", "New"):
			return bool(t.ref_doctype) and frappe.has_permission(t.ref_doctype, "create" if t.kind == "New" else "read")
		if t.kind == "Report":
			return bool(t.report) and frappe.get_cached_doc("Report", t.report).is_permitted()
	except frappe.DoesNotExistError:
		return False
	return SCREEN_ACCESS.get(t.screen, lambda: False)()


SCREEN_ACCESS = {
	"attendance": lambda: is_admin() or "SS Servant" in frappe.get_roles(),
	"lesson_leaders": lambda: is_admin() or "SS Servant" in frappe.get_roles(),
	"follow_up": lambda: bool(servant_of()),
	"my_profile": lambda: bool(servant_of() or student_of()),
	"announcements": lambda: True,
	"competitions": lambda: True,
	"devices": lambda: True,
}


@frappe.whitelist()
def home():
	"""The home's cards, each computed only for who it concerns: meetings on now, the next lesson this servant
	leads, follow-ups still due this week, a student's points and attendance, and the latest announcements."""
	user = _user()
	servant, student = servant_of(user), student_of(user)
	out = {"meetings": [], "my_lessons": [], "followups": None, "student": None, "announcements": _announcements(5),
		   "stats": _stats() if servant or is_admin() else []}
	if servant or is_admin():
		out["meetings"] = _meetings_now()
	if servant:
		out["my_lessons"] = _my_lessons(servant)
		f = my_followups()
		out["followups"] = {"due": sum(1 for s in f["students"] if not s["done"]), "total": len(f["students"])}
	if student:
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import get_profile_summary

		out["student"] = {"name": student, **get_profile_summary(student)}
	return out


def _stats():
	"""The desk home's number cards, counted within what this user may see."""
	from coptic_sunday_school.utils import week_start

	week = str(week_start(today()))
	cards = [
		("Sunday School Student", {"status": "Active"}, "Students", "المخدومين", "groups"),
		("Sunday School Servant", {"status": "Active"}, "Servants", "الخدام", "badge"),
		("Sunday School Class", {"is_active": 1}, "Classes", "الفصول", "class"),
		("Sunday School Meeting", {"meeting_date": [">=", week]}, "Meetings this week", "اجتماعات الاسبوع", "event"),
		("Follow-up Review", {"review_date": [">=", week]}, "Follow-ups this week", "افتقاد الاسبوع", "phone_in_talk"),
	]
	out = []
	for doctype, filters, en, ar, icon in cards:
		if frappe.has_permission(doctype, "read"):
			out.append({"label": _label(en, ar), "icon": icon, "doctype": doctype, "filters": filters,
						"value": frappe.get_list(doctype, filters, [{"COUNT": "*", "as": "n"}])[0].n})
	return out


def _meetings_now():
	"""This user's classes meeting now or later today (attendance can be taken while it is on)."""
	from coptic_sunday_school.attendance.page.take_attendance.take_attendance import get_places, today_meetings

	out = []
	day = today()
	for c in get_places()["classes"][:30]:
		# only today's meetings: get_meeting_dates would build weeks of dates per class
		for d in today_meetings(c["value"]):
			if str(d["date"]) == day and d.get("state") in ("open", "later"):
				out.append({"class": c["value"], "class_title": c["label"], "date": str(d["date"]),
							"start_time": cstr(d.get("start_time")) or None, "end_time": cstr(d.get("end_time")) or None,
							"state": d["state"], "taken": bool(d.get("meeting")) and d.get("status") == "Submitted"})
	out.sort(key=lambda m: (m["state"] != "open", m["start_time"] or ""))
	return out


def _my_lessons(servant):
	"""The next meetings this servant leads, in each class he serves."""
	from coptic_sunday_school.follow_up.doctype.lesson_leader_rotation.lesson_leader_rotation import get_lesson_leaders

	out = []
	classes = {a["class"] for a in get_assignments() if a.get("class") and a.scope_type == "Class"}
	for klass in sorted(classes):
		try:
			table = get_lesson_leaders(klass)
		except frappe.PermissionError:
			continue
		for s in table["servants"]:
			if s["servant"] == servant and s["dates"]:
				out.append({"class": klass, "class_title": _title("Sunday School Class", klass), "date": s["dates"][0],
							"meeting": s["meetings"].get(s["dates"][0])})
	out.sort(key=lambda r: r["date"])
	return out


def _announcements(limit=20, start=0):
	now = now_datetime()
	rows = frappe.get_list(
		"Sunday School Announcement",
		filters=[["docstatus", "=", 1], ["publish_on", "<=", now]],
		or_filters=[["expires_on", "is", "not set"], ["expires_on", ">=", now]],
		fields=["name", "title", "body", "publish_on", "scope_type", "scope_doctype", "scope_name", "attachment", "published_by"],
		order_by="publish_on desc", start=start, page_length=limit)
	for r in rows:
		r.text = re.sub(r"\s+", " ", strip_html(r.body or "")).strip()
		r.audience = _title(r.scope_doctype, r.scope_name) if r.scope_doctype else r.scope_name
		r.publish_on = str(r.publish_on)
		r.by = frappe.utils.get_fullname(r.published_by) if r.published_by else None
	return rows


@frappe.whitelist()
def announcements(start=0):
	return _announcements(20, cint(start))


# ---------- follow-up (servant dashboard: his students, call / WhatsApp, then a review) ----------

@frappe.whitelist()
def my_followups():
	"""The students ticked for this servant on their classes' lesson leaders table, with their phones and whether
	they were followed up since their class's last meeting ended (utils.period_start)."""
	from coptic_sunday_school.utils import period_start

	servant = servant_of()
	if not servant:
		return {"period_start": None, "students": []}
	assigned = frappe.get_all("Follow-up Assignment", {"servant": servant, "is_active": 1}, ["student", "class"],
							  ignore_permissions=True)
	if not assigned:
		return {"period_start": None, "students": []}
	klass = {a.student: a["class"] for a in assigned}
	people = frappe.get_list("Sunday School Student", {"name": ["in", list(klass)]},
							 ["name", "full_name", "student_image", "mobile", "father_name", "father_mobile", "mother_name",
							  "mother_mobile", "parent_name", "parent_mobile"], limit=0)
	reviews = {}
	for r in frappe.get_all("Follow-up Review", {"servant": servant, "student": ["in", list(klass)]},
							["student", "review_date", "contact_method", "period_start"], order_by="review_date asc",
							ignore_permissions=True):
		reviews[r.student] = r  # the latest
	periods = {k: str(period_start(now_datetime(), k)) for k in set(klass.values())}
	out = []
	for p in people:
		last = reviews.get(p.name)
		phones = [{"label": _("Mobile"), "number": p.mobile}, {"label": p.father_name or _("Father"), "number": p.father_mobile},
				  {"label": p.mother_name or _("Mother"), "number": p.mother_mobile},
				  {"label": p.parent_name or _("Parent"), "number": p.parent_mobile}]
		out.append({"student": p.name, "full_name": p.full_name, "image": p.student_image, "class": klass[p.name],
					"class_title": _title("Sunday School Class", klass[p.name]),
					"phones": [ph for ph in phones if ph["number"]],
					"last_review": last and str(last.review_date), "last_method": last and last.contact_method,
					"done": bool(last and str(last.period_start) == periods[klass[p.name]])})
	out.sort(key=lambda s: (s["done"], s["full_name"] or ""))
	return {"period_start": min(periods.values()), "students": out, "servant": servant}


# ---------- generic lists and forms, drawn from the meta ----------

@frappe.whitelist()
def get_meta(doctype):
	"""A DocType's form for the phone: tabs → sections → fields (one column), its list fields and filters, the
	child tables' forms, and the native widgets that replace desk-only parts."""
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	meta = frappe.get_meta(doctype)
	out = _meta(meta)
	out["children"] = {df.options: _meta(frappe.get_meta(df.options), child=True)
					   for df in meta.get_table_fields()}
	header = HEADERS.get(doctype)
	out["header"] = {"widget": header[0], "method": header[1]} if header else None
	return out


def _meta(meta, child=False):
	readable = (set(meta.get_permlevel_access("read")) | {0}) if not child else {0}
	tabs = [{"label": None, "sections": []}]  # fields before the first Tab Break: the desk's "Details" tab
	section = None

	def new_section(df=None):
		nonlocal section
		section = {"label": _(df.label) if df and df.label else None, "collapsible": cint(df and df.collapsible),
				   "depends_on": df and df.depends_on, "fields": []}
		tabs[-1]["sections"].append(section)

	new_section()
	for df in meta.fields:
		if df.fieldtype == "Tab Break":
			tabs.append({"label": _(df.label) if df.label else None, "sections": []})
			new_section()
		elif df.fieldtype == "Section Break":
			new_section(df)
		elif df.fieldtype in ("Column Break", "Button", "Fold") or df.hidden or cint(df.permlevel) not in readable:
			continue
		elif df.fieldtype == "HTML":
			widget = WIDGETS.get((meta.name, df.fieldname))
			if widget:
				section["fields"].append({**_df(df), "widget": widget})
		else:
			section["fields"].append(_df(df))
	return {
		"doctype": meta.name, "label": _(meta.name), "title_field": meta.title_field, "image_field": meta.image_field,
		"is_submittable": cint(meta.is_submittable), "issingle": cint(meta.issingle), "istable": cint(meta.istable),
		"sort_field": meta.sort_field or "modified", "sort_order": meta.sort_order or "DESC",
		"has_status": bool(meta.get_field("status")), "list_fields": _list_fields(meta),
		"filters": [_df(df) for df in meta.fields if df.in_standard_filter and not df.hidden
					and df.fieldtype in ("Link", "Select", "Check", "Date", "Data")][:6],
		"tabs": _prune(tabs),
	}


def _list_fields(meta):
	return [df.fieldname for df in meta.fields if df.in_list_view and not df.hidden and df.fieldtype not in
			("Table", "Table MultiSelect", "HTML", "Section Break", "Column Break", "Tab Break", "Text Editor")][:4]


def _prune(tabs):
	out = []
	for t in tabs:
		t["sections"] = [s for s in t["sections"] if s["fields"]]
		if t["sections"]:
			out.append(t)
	return out


def _df(df):
	d = {k: df.get(k) for k in ("fieldname", "fieldtype", "options", "depends_on", "mandatory_depends_on",
								"read_only_depends_on", "fetch_from", "link_filters")}
	d.update({"label": _(df.label) if df.label else "", "reqd": cint(df.reqd), "read_only": cint(df.read_only),
			  "bold": cint(df.bold), "in_list_view": cint(df.in_list_view), "no_copy": cint(df.no_copy),
			  "allow_on_submit": cint(df.allow_on_submit), "description": _(df.description) if df.description else None,
			  "default": df.default})
	if df.fieldtype == "Select":
		d["choices"] = [{"value": v, "label": _(v) if v else ""} for v in cstr(df.options).split("\n")]
	elif df.fieldtype in ("Link", "Table", "Table MultiSelect") and df.options:
		d["options_label"] = _(df.options)
		if df.fieldtype == "Table MultiSelect":
			child = frappe.get_meta(df.options)
			link = next((c for c in child.fields if c.fieldtype == "Link"), None)
			d["link_field"], d["link_doctype"] = (link.fieldname, link.options) if link else (None, None)
	return d


@frappe.whitelist()
def get_list(doctype, txt=None, filters=None, start=0, page_length=20, order_by=None):
	"""One page of a list: each row's title, image, status and its list-view values (links shown by title)."""
	meta = frappe.get_meta(doctype)
	filters = frappe.parse_json(filters) if filters else {}
	list_fields = _list_fields(meta)
	fields = list(dict.fromkeys(f for f in ["name", meta.title_field, meta.image_field, "docstatus",
											"status" if meta.get_field("status") else None, *list_fields] if f))
	or_filters = None
	if txt:
		txt = normalize(cstr(txt).strip())
		search = ["name", meta.title_field, *[s.strip() for s in cstr(meta.search_fields).split(",")]]
		or_filters = [[f, "like", f"%{txt}%"] for f in dict.fromkeys(s for s in search if s and (s == "name" or meta.get_field(s)))]
	sort = order_by if order_by and re.fullmatch(r"[a-z_]+ (asc|desc)", order_by) else f"{meta.sort_field or 'modified'} {meta.sort_order or 'desc'}"
	page = min(cint(page_length) or 20, PAGE_MAX)
	rows = frappe.get_list(doctype, filters=filters, or_filters=or_filters, fields=fields, order_by=sort,
						   start=cint(start), page_length=page)
	titles = _titles_for(meta, rows, list_fields)
	out = []
	for r in rows:
		values = []
		for f in list_fields:
			df = meta.get_field(f)
			v = r.get(f)
			if v in (None, "") or f == meta.title_field:
				continue
			values.append({"label": _(df.label), "value": _display(df, v, titles), "fieldname": f,
						   "doctype": df.options if df.fieldtype == "Link" else None, "name": v if df.fieldtype == "Link" else None})
		out.append({"name": r.name, "title": cstr(r.get(meta.title_field) or r.name) if meta.title_field else r.name,
					"image": r.get(meta.image_field) if meta.image_field else None, "docstatus": r.docstatus,
					"status": r.get("status"), "values": values})
	return {"rows": out, "more": len(rows) == page,
			"can_create": bool(frappe.has_permission(doctype, "create")) and not meta.issingle and not meta.istable}


def _display(df, value, titles):
	if df.fieldtype == "Link":
		return titles.get(df.options, {}).get(value, value)
	if df.fieldtype == "Check":
		return _("Yes") if cint(value) else _("No")
	if df.fieldtype == "Select":
		return _(value)
	return cstr(value)


def _title(doctype, name):
	if not doctype or not name:
		return name
	meta = frappe.get_meta(doctype)
	if meta.title_field and meta.title_field != "name":
		return frappe.db.get_value(doctype, name, meta.title_field) or name
	return name


def _titles_for(meta, rows, fields):
	"""{doctype: {name: title}} for the Link values in these rows (one query per linked DocType)."""
	wanted = {}
	for f in fields:
		df = meta.get_field(f)
		if df and df.fieldtype == "Link":
			wanted.setdefault(df.options, set()).update(r.get(f) for r in rows if r.get(f))
	return _titles(wanted)


def _titles(wanted):
	out = {}
	for doctype, names in wanted.items():
		if not names or not frappe.db.exists("DocType", doctype):
			continue
		title = frappe.get_meta(doctype).title_field
		if not title or title == "name":
			continue
		out[doctype] = dict(frappe.get_all(doctype, {"name": ["in", list(names)]}, ["name", title], as_list=True,
										   ignore_permissions=True))
	return out


@frappe.whitelist()
def get_doc(doctype, name=None):
	"""A record for the phone form: its values (fields the user may not read are left out), what he may do with
	it, the titles of everything it links to, its Connections with counts, and the desk's custom buttons."""
	meta = frappe.get_meta(doctype)
	doc = frappe.get_doc(doctype, doctype if meta.issingle else name)
	doc.check_permission("read")
	doc.apply_fieldlevel_read_permissions()
	may = lambda ptype: bool(doc.has_permission(ptype))  # noqa: E731
	perms = {
		"write": doc.docstatus == 0 and may("write"),
		"submit": bool(meta.is_submittable) and doc.docstatus == 0 and may("submit"),
		"cancel": bool(meta.is_submittable) and doc.docstatus == 1 and may("cancel"),
		"amend": bool(meta.is_submittable) and doc.docstatus == 2 and may("amend") and may("create"),
		"delete": not meta.issingle and doc.docstatus != 1 and may("delete"),
		"edit_on_submit": doc.docstatus == 1 and may("write") and any(df.allow_on_submit for df in meta.fields),
	}
	return {"doc": doc.as_dict(convert_dates_to_str=True), "perms": perms, "titles": _doc_titles(doc),
			"connections": _connections(doc) if not meta.issingle else [],
			"actions": [{k: a.get(k) for k in ("method", "label", "style", "confirm", "args", "fixed")}
						| {"label": _(a["label"]), "confirm": a.get("confirm") and _(a["confirm"])}
						for a in ACTIONS.get(doctype, []) if a["when"](doc)]}


def _doc_titles(doc):
	wanted = {}

	def collect(d):
		for df in d.meta.fields:
			v = d.get(df.fieldname)
			if not v:
				continue
			if df.fieldtype == "Link":
				wanted.setdefault(df.options, set()).add(v)
			elif df.fieldtype == "Dynamic Link" and d.get(df.options):
				wanted.setdefault(d.get(df.options), set()).add(v)
			elif df.fieldtype in ("Table", "Table MultiSelect"):
				for row in v:
					collect(row)

	collect(doc)
	return _titles(wanted)


def _connections(doc):
	"""The Connections tab: groups of linked DocTypes with how many records link here, and the filter that lists them."""
	data = doc.meta.get_dashboard_data()
	if not data or not data.get("transactions"):
		return []
	from frappe.desk.notifications import get_open_count

	counts = {}
	try:
		for c in get_open_count(doc.doctype, doc.name)["count"]["external_links_found"]:
			counts[c["doctype"]] = c.get("count") or 0
	except frappe.PermissionError:
		pass
	out = []
	for group in data.transactions:
		items = []
		for dt in group.get("items"):
			if not frappe.has_permission(dt, "read"):
				continue
			field = (data.get("non_standard_fieldnames") or {}).get(dt, data.get("fieldname"))
			items.append({"doctype": dt, "label": _(dt), "count": counts.get(dt, 0), "filters": _link_filter(dt, field, doc.name)})
		if items:
			out.append({"label": _(group.get("label")), "items": items})
	return out


def _link_filter(doctype, field, name):
	"""A filter listing `doctype` rows that point at `name` through `field` (on the row itself or in a child table)."""
	meta = frappe.get_meta(doctype)
	if meta.get_field(field):
		return [[doctype, field, "=", name]]
	for t in meta.get_table_fields():
		if frappe.get_meta(t.options).get_field(field):
			return [[t.options, field, "=", name]]
	return [[doctype, field, "=", name]]


@frappe.whitelist()
def new_doc(doctype, values=None):
	"""A new record with the server's defaults (Today, the user's defaults…) and any given values."""
	if not frappe.has_permission(doctype, "create"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	doc = frappe.new_doc(doctype)
	for k, v in (frappe.parse_json(values) or {}).items():
		if doc.meta.get_field(k):
			doc.set(k, v)
	return {"doc": doc.as_dict(convert_dates_to_str=True), "titles": _doc_titles(doc)}


@frappe.whitelist()
def run_report(report, filters=None):
	"""A script / query report's columns (labels translated) and rows, links shown by title."""
	from frappe.desk.query_report import run

	data = run(report, filters=frappe.parse_json(filters) or {})
	columns = []
	for c in data.get("columns") or []:
		if isinstance(c, str):  # "Label:Type/Options:width"
			parts = c.split(":")
			kind = (parts[1] if len(parts) > 1 else "Data").split("/")
			c = {"label": parts[0], "fieldtype": kind[0] or "Data", "options": kind[1] if len(kind) > 1 else None,
				 "fieldname": frappe.scrub(parts[0])}
		columns.append({"label": _(c.get("label") or ""), "fieldname": c.get("fieldname"), "fieldtype": c.get("fieldtype") or "Data",
						"options": c.get("options")})
	rows = []
	for r in data.get("result") or []:
		if isinstance(r, (list, tuple)):
			r = {c["fieldname"]: v for c, v in zip(columns, r)}
		if isinstance(r, dict):
			rows.append({k: (str(v) if v is not None and not isinstance(v, (int, float, str)) else v) for k, v in r.items()})
	wanted = {}
	for c in columns:
		if c["fieldtype"] == "Link" and c["options"]:
			wanted.setdefault(c["options"], set()).update(r.get(c["fieldname"]) for r in rows if r.get(c["fieldname"]))
	return {"columns": columns, "rows": rows, "titles": _titles(wanted)}


# ---------- the default tool menu (installed once per key; administrators change it in the desk) ----------

# (key, Arabic, English, category, kind, target, icon, color, audience, pinned, filters)
DEFAULT_TOOLS = [
	("attendance", "تسجيل الحضور", "Take attendance", "Daily", "Screen", "attendance", "how_to_reg", "Green", "Servants", 1, None),
	("follow_up", "الافتقاد", "My follow-ups", "Daily", "Screen", "follow_up", "phone_in_talk", "Teal", "Servants", 1, None),
	("lesson_leaders", "شرح الدروس", "Lesson leaders", "Daily", "Screen", "lesson_leaders", "record_voice_over", "Purple", "Servants", 1, None),
	("give_points", "اضافه نقاط", "Give points", "Daily", "New", "Points Transaction", "add_circle", "Amber", "Servants", 1, None),
	("announcements", "الاعلانات", "Announcements", "Daily", "Screen", "announcements", "campaign", "Red", "Everyone", 1, None),
	("my_profile", "ملفى", "My profile", "Daily", "Screen", "my_profile", "person", "Blue", "Everyone", 1, None),
	("meetings", "الاجتماعات والحضور", "Meetings", "Daily", "List", "Sunday School Meeting", "event_available", "Green", "Servants", 0, None),
	("points", "النقاط", "Points", "Daily", "List", "Points Transaction", "stars", "Amber", "Everyone", 0, None),
	("class_points", "نقاط الفصول", "Class points", "Daily", "List", "Class Points", "star", "Orange", "Everyone", 0, None),
	("followup_reviews", "تقارير الافتقاد", "Follow-up reviews", "Daily", "List", "Follow-up Review", "edit_note", "Teal", "Servants", 0, None),
	("report_monthly", "كشف الحضور الشهرى", "Monthly attendance", "Reports", "Report", "Monthly Attendance Sheet", "calendar_month", "Indigo", "Servants", 0,
	 [{"fieldname": "class", "label": "Class", "fieldtype": "Link", "options": "Sunday School Class", "reqd": 1},
	  {"fieldname": "month", "label": "Month", "fieldtype": "Select", "reqd": 1, "default": "ThisMonth",
	   "options": "\n".join(str(i) for i in range(1, 13))},
	  {"fieldname": "year", "label": "Year", "fieldtype": "Int", "reqd": 1, "default": "ThisYear"}]),
	("report_absent", "الغائبين", "Absent students", "Reports", "Report", "Absent Students", "person_off", "Red", "Servants", 0,
	 [{"fieldname": "from_date", "label": "From", "fieldtype": "Date", "reqd": 1, "default": "Today-7"},
	  {"fieldname": "to_date", "label": "To", "fieldtype": "Date", "reqd": 1, "default": "Today"},
	  {"fieldname": "class", "label": "Class", "fieldtype": "Link", "options": "Sunday School Class"},
	  {"fieldname": "service", "label": "Service", "fieldtype": "Link", "options": "Sunday School Service"},
	  {"fieldname": "church", "label": "Church", "fieldtype": "Link", "options": "Church"},
	  {"fieldname": "include_excused", "label": "Include excused", "fieldtype": "Check", "default": 0}]),
	("report_summary", "ملخص حضور الفصول", "Class attendance summary", "Reports", "Report", "Class Attendance Summary", "insights", "Blue", "Servants", 0,
	 [{"fieldname": "from_date", "label": "From", "fieldtype": "Date", "reqd": 1, "default": "Today-30"},
	  {"fieldname": "to_date", "label": "To", "fieldtype": "Date", "reqd": 1, "default": "Today"},
	  {"fieldname": "service", "label": "Service", "fieldtype": "Link", "options": "Sunday School Service"},
	  {"fieldname": "church", "label": "Church", "fieldtype": "Link", "options": "Church"}]),
	("report_contacts", "بيانات التواصل", "Contact details", "Reports", "Report", "Student Contact Details", "contact_phone", "Teal", "Servants", 0,
	 [{"fieldname": "class", "label": "Class", "fieldtype": "Link", "options": "Sunday School Class"},
	  {"fieldname": "service", "label": "Service", "fieldtype": "Link", "options": "Sunday School Service"},
	  {"fieldname": "church", "label": "Church", "fieldtype": "Link", "options": "Church"},
	  {"fieldname": "grade", "label": "Grade", "fieldtype": "Link", "options": "Grade"},
	  {"fieldname": "status", "label": "Status", "fieldtype": "Select", "options": "\nActive\nInactive", "default": "Active"}]),
	("students", "المخدومين", "Students", "People", "List", "Sunday School Student", "groups", "Blue", "Servants", 1, None),
	("servants", "الخدام", "Servants", "People", "List", "Sunday School Servant", "badge", "Indigo", "Servants", 0, None),
	("assignments", "تكليفات الخدام", "Servant assignments", "People", "List", "Servant Assignment", "military_tech", "Purple", "Servants", 0, None),
	("enrollments", "قيد المخدومين", "Student enrollments", "People", "List", "Student Enrollment", "assignment_ind", "Blue", "Servants", 0, None),
	("followup_assignments", "توزيع الافتقاد", "Follow-up assignments", "People", "List", "Follow-up Assignment", "swap_vert", "Teal", "Servants", 0, None),
	("rotations", "ترتيب شرح الدروس", "Lesson leader order", "People", "List", "Lesson Leader Rotation", "record_voice_over", "Purple", "Servants", 0, None),
	("competitions", "المسابقات", "Competitions", "Competitions", "Screen", "competitions", "emoji_events", "Amber", "Everyone", 1, None),
	("competition_list", "مسابقات الفصول", "Class competitions", "Competitions", "List", "Class Competition", "emoji_events", "Orange", "Servants", 0, None),
	("classes", "الفصول", "Classes", "Structure", "List", "Sunday School Class", "class", "Orange", "Everyone", 1, None),
	("services", "خدمات الكنيسه", "Services", "Structure", "List", "Sunday School Service", "school", "Green", "Servants", 0, None),
	("churches", "الكنائس", "Churches", "Structure", "List", "Church", "church", "Brown", "Servants", 0, None),
	("governorates", "المحافظات", "Governorates", "Structure", "List", "Governorate", "map", "Gray", "Servants", 0, None),
	("dioceses", "الايبارشيات", "Dioceses", "Structure", "List", "Diocese", "cross", "Gray", "Servants", 0, None),
	("grades", "المراحل الدراسيه", "Grades", "Structure", "List", "Grade", "account_tree", "Gray", "Servants", 0, None),
	("academic_years", "السنوات الدراسيه", "Academic years", "Structure", "List", "SS Academic Year", "calendar_month", "Gray", "Servants", 0, None),
	("settings", "الاعدادات", "Settings", "Administration", "List", "Sunday School Settings", "settings", "Gray", "Administrators", 0, None),
	("audit_log", "سجل التغييرات", "Audit log", "Administration", "List", "SS Audit Log", "history", "Gray", "Administrators", 0, None),
	("phone_menu", "قائمه التطبيق", "Phone menu", "Administration", "List", "SS Mobile Tool", "apps", "Gray", "Administrators", 0, None),
	("all_devices", "اجهزه المستخدمين", "Signed-in phones", "Administration", "List", "SS Device", "devices", "Gray", "Administrators", 0, None),
	("devices", "اجهزتى", "My devices", "Account", "Screen", "devices", "devices", "Gray", "Everyone", 0, None),
]


def ensure_tools():
	"""Add any default tool that isn't there yet (by key); never change ones that exist."""
	for i, (key, ar, en, category, kind, target, icon, color, audience, pinned, filters) in enumerate(DEFAULT_TOOLS):
		if frappe.db.exists("SS Mobile Tool", key):
			continue
		frappe.get_doc({
			"doctype": "SS Mobile Tool", "tool_key": key, "label_ar": ar, "label": en, "category": category,
			"sequence": (i + 1) * 10, "kind": kind, "audience": audience, "pinned": pinned, "icon": icon, "color": color,
			"ref_doctype": target if kind in ("List", "New") else None, "screen": target if kind == "Screen" else None,
			"report": target if kind == "Report" else None,
			"filters_json": json.dumps(filters, ensure_ascii=False, indent=1) if filters else None,
		}).insert(ignore_permissions=True)
