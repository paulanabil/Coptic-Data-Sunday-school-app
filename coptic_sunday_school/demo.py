"""A frozen demo (like Deep Freeze): visitors try the app as the service admin of a made-up church, edit whatever they like,
and when they leave the next visitor finds the original data again.

Safety first: this runs only on a SEPARATE demo site (own database, nothing real in it) whose site_config has "demo_mode": 1.
Without that flag every method here refuses, so the production site can never log anyone in through it. The production
site only needs "demo_url" (the address of the demo site) so its sign-in page can show a "Try the demo" button.

The reset itself is done from outside by tools/demo-freeze.sh (it restores the pristine database dump): this module only
leaves a marker file saying "someone visited" and answers whether a restore is still pending."""

import os
import random

import frappe
from frappe import _
from frappe.utils import add_days, add_to_date, now_datetime, nowdate

USER = "demo.admin@example.com"
ENTER = "/api/method/coptic_sunday_school.demo.enter"
# what the demo account must never do: change the shared password, delete itself, or reach the outside world
BLOCKED = ("frappe.core.doctype.user.user.update_password", "coptic_sunday_school.delete_account",
		   "coptic_sunday_school.mobile.set_first_password", "coptic_sunday_school.sol_sync",
		   "coptic_sunday_school.telegram", "coptic_sunday_school.push.set_push", "coptic_sunday_school.accounts.backfill_logins")


def enabled():
	return bool(frappe.conf.get("demo_mode"))


def _marker():
	return frappe.get_site_path("private", "demo_dirty")


def _touch():
	os.makedirs(os.path.dirname(_marker()), exist_ok=True)
	with open(_marker(), "w") as f:
		f.write(str(now_datetime()))


def _others_active(minutes=12):  # Frappe only writes a session's lastupdate every ~10 minutes
	since = add_to_date(now_datetime(), minutes=-minutes)
	return frappe.db.sql("select count(*) from tabSessions where user=%s and lastupdate > %s", (USER, since))[0][0]


@frappe.whitelist(allow_guest=True)
def info():
	"""For the sign-in page: where its demo button goes ("" when there is none)."""
	return {"url": ENTER if enabled() else (frappe.conf.get("demo_url") or "")}


@frappe.whitelist(allow_guest=True)
def enter():
	"""Sign in as the demo service admin (demo site only). While the last visitor's changes are still being wiped, wait."""
	if not enabled():
		frappe.throw(_("Not found"), frappe.DoesNotExistError)
	if os.path.exists(_marker()) and not _others_active():
		frappe.respond_as_web_page(
			_("Preparing the demo"),
			"<p>" + _("Getting a fresh copy of the demo ready, one moment…") + "</p>"
			"<script>setTimeout(()=>location.reload(),4000)</script>", http_status_code=503, indicator_color="blue")
		return
	# An old session cookie from an earlier visit (wiped by the freezer) makes Frappe clear the cookies in this very response,
	# which would also delete the new login. Answer with a redirect that carries the clearing, and come back with a clean slate.
	if frappe.session.user == "Guest" and frappe.request.cookies.get("sid") and not frappe.form_dict.get("again"):
		frappe.local.response["type"] = "redirect"
		frappe.local.response["location"] = ENTER + "?again=1"
		return
	_touch()
	frappe.local.login_manager.login_as(USER)
	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = "/desk/my-class"


def on_logout(login_manager=None):
	"""hooks on_logout: the demo account leaving marks the demo as used (the freezer restores it once nobody is in)."""
	if enabled() and (getattr(login_manager, "user", None) or frappe.session.user) == USER:
		frappe.db.delete("Sessions", {"user": USER})  # one shared account: whoever leaves ends the visit, the freezer restores
		_touch()


def guard():
	"""hooks before_request: the demo account may edit data but not the things listed in BLOCKED."""
	if not enabled() or frappe.session.user != USER or not frappe.request:
		return
	if any(b in frappe.request.path for b in BLOCKED):
		frappe.throw(_("Not available in the demo"), frappe.PermissionError)


# ---- the made-up church (run once on the new demo site, then take the pristine dump) ----

BOYS = ["مينا", "مارك", "بيتر", "جورج", "أبانوب", "كيرلس", "يوسف", "دانيال", "مايكل", "فادي", "أندرو", "توما", "إسحق",
		"داود", "بولس", "شنودة", "تادرس", "مرقس", "لوقا", "يوحنا", "مكاريوس", "أنطونيوس", "ديمتري", "سمعان", "إيليا",
		"موسى", "هارون", "إبراهيم", "يعقوب", "صموئيل", "نبيل", "رامي"]
FATHERS = ["جرجس", "ميخائيل", "صموئيل", "بشرى", "نصحي", "عادل", "سمير", "إميل", "رأفت", "وجيه"]
SERVANTS = ["كيرلس بشرى", "مينا عادل", "بيشوي سمير", "مارك إميل", "أنطونيوس رأفت", "يوسف وجيه", "بولا نصحي"]


def _make(doctype, title_field, title, **fields):
	name = frappe.db.get_value(doctype, {title_field: title})
	return name or frappe.get_doc({"doctype": doctype, title_field: title, **fields}).insert(ignore_permissions=True).name


def _avatar(kind, i):
	"""Hand-drawn cartoon avatars shipped with the app (public/images/demo): never photos of real people."""
	n = 32 if kind == "boy" else 8
	return f"/assets/coptic_sunday_school/images/demo/demo-{kind}{i % n + 1:02d}.jpg"


def add_avatars():
	"""bench execute: give the already-seeded demo students and servants their avatars (same order as seed)."""
	if not enabled():
		raise Exception("demo_mode is not set on this site")
	for doctype, field, kind in (("Sunday School Student", "student_image", "boy"), ("Sunday School Servant", "servant_image", "servant")):
		for i, name in enumerate(frappe.get_all(doctype, pluck="name", order_by="creation, name")):
			frappe.db.set_value(doctype, name, field, _avatar(kind, i), update_modified=False)
	frappe.db.commit()
	print("avatars added")


def _person(doctype, full_name, **fields):
	doc = frappe.get_doc({"doctype": doctype, "full_name": full_name, "gender": "Male", "address": "عنوان تجريبي", **fields})
	doc.flags.confirmed_not_duplicate = True
	return doc.insert(ignore_permissions=True).name


def seed():
	"""bench --site <demo site> execute coptic_sunday_school.demo.seed   (a fresh demo site only; prints nothing secret)"""
	from coptic_sunday_school.hub import place_servant
	if not enabled():
		raise Exception("demo_mode is not set on this site: refusing to seed a real site")
	frappe.set_user("Administrator")
	diocese = _make("Diocese", "diocese_name", "إيبارشية تجريبية")
	gov = _make("Governorate", "governorate_name", "محافظة تجريبية", diocese=diocese)
	church = _make("Church", "church_name", "كنيسة الشهيد مارمينا (تجريبية)", governorate=gov)
	service = _make("Sunday School Service", "service_name", "خدمة ابتدائي بنين (تجريبية)", church=church,
					meeting_days=[{"weekday": "Friday", "start_time": "18:00:00", "end_time": "19:30:00"}])
	classes = [_make("Sunday School Class", "class_name", f"ابتدائي {i} (تجريبي)", service=service, grade=f"Primary {i}")
			   for i in (1, 2, 3, 4)]
	rnd = random.Random(7)
	students = {c: [] for c in classes}
	for i, boy in enumerate(BOYS):
		klass = classes[i % 4]
		students[klass].append(_person("Sunday School Student", f"{boy} {rnd.choice(FATHERS)} {rnd.choice(FATHERS)}",
									   classes=[{"class": klass}], no_email=1, student_image=_avatar("boy", i)))
	servants = []
	for i, name in enumerate(SERVANTS):
		extra = {"email": USER} if i == 0 else {"no_email": 1}
		extra["servant_image"] = _avatar("servant", i)
		sv = _person("Sunday School Servant", f"{name} حنا", **extra)
		servants.append(sv)
		if i == 0:
			place_servant(sv, "Service Supervisor", service)  # the demo account: service admin of the church
		else:
			place_servant(sv, "Class Supervisor", classes[(i - 1) % 4], classes[(i - 1) % 4])
	cat = _make("Point Category", "category_name", "مشاركة", service=service, church=church, default_points=5, is_active=1)
	friday = getdate_last_friday()
	for klass in classes:
		for w in range(4):
			day = add_days(friday, -7 * w)
			m = frappe.get_doc({"doctype": "Sunday School Meeting", "class": klass, "meeting_date": day, "start_time": "18:00:00", "status": "Submitted",
								"students": [{"student": s, "status": rnd.choice(["Present"] * 5 + ["Absent", "Late", "Excused"])}
											 for s in students[klass]]})
			m.insert(ignore_permissions=True)
		for s in students[klass]:
			frappe.get_doc({"doctype": "Points Transaction", "student": s, "class": klass, "transaction_date": add_days(friday, -7),
							"points": rnd.choice([5, 10, 15]), "category": cat, "source": "Manual", "reason": "مشاركة"}).insert(ignore_permissions=True)
	user = frappe.get_doc("User", USER)
	user.new_password = frappe.generate_hash(length=24)  # nobody knows it: the demo is entered through enter()
	user.flags.ignore_password_policy = True
	user.save(ignore_permissions=True)
	from coptic_sunday_school.language import CHOSEN
	frappe.db.set_value("User", USER, {"ss_must_set_password": 0, CHOSEN: 1})  # straight in: no "choose your language" screen
	# a new site is sent to Frappe's first-run wizard until setup is complete, which the demo account may not open
	frappe.db.set_single_value("System Settings", "setup_complete", 1)
	frappe.db.sql("update `tabInstalled Application` set is_setup_complete=1")
	frappe.db.commit()
	print("demo church ready:", church)


def getdate_last_friday():
	from frappe.utils import getdate
	d = getdate(nowdate())
	return add_days(d, -((d.weekday() - 4) % 7 or 7))


def idle():
	"""For tools/demo-freeze.sh (bench execute): prints IDLE when nobody has used the demo account for 12 minutes
	(or everybody signed out)."""
	print("BUSY" if _others_active() else "IDLE")


def submit_meetings():
	"""bench execute: submit the demo's draft meetings (an older seed left them as drafts, so Home showed no meeting yet)."""
	if not enabled():
		raise Exception("demo_mode is not set on this site")
	frappe.set_user("Administrator")
	for name in frappe.get_all("Sunday School Meeting", {"status": ["!=", "Submitted"]}, pluck="name"):
		doc = frappe.get_doc("Sunday School Meeting", name)
		doc.status = "Submitted"
		doc.save(ignore_permissions=True)
	frappe.db.commit()
	print("meetings submitted")
