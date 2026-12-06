"""Two-way sync with Sons of Light (أبناء النور), like iCloud between two devices (asked for 2026-11-18).

Every synced thing keeps a snapshot of what both apps last agreed on (Sons Of Light Sync State). Each run compares
both sides with it, field by field:
  - changed only in Coptic Data  -> sent to Sons of Light
  - changed only in Sons of Light -> written into Coptic Data
  - changed in both, differently  -> the newer edit wins (Coptic's `modified` against Sons of Light's `updated_at`)
  - never synced yet (the first run) -> Sons of Light's value wins where it has one, else ours is sent
After a write the snapshot is the agreed value, so nothing echoes back. What failed is left out of the snapshot (an
add) or kept in it (a removal), so the next run tries again instead of undoing the user's change.

What syncs: student and servant profiles (names, gender, birth date, mobile, e-mail, address, father/mother/other
parent), class membership (moves, joins, leaves), the service-supervisor (امين خدمه) and church-admin roles, attendance
(students and servants, recent meetings), points (as additions and subtractions, never overwritten totals) and visits
(افتقاد: type, time, comment, reached).

A student's form also syncs what Sons of Light's Add Student form has (2026-11-23): his grade (educational system +
grade), his country / state / city / area (Sons of Light's own lists, sol_places), and, read from his full profile in
small batches (DETAIL_FIELDS), his national ID, phone number, Address 2, postal code, landmark and location.

Not synced (Sons of Light has no way to take them, or they are Coptic Data's own): photos, a servant's area/city/state
names, class supervisors, lesson topics, the church structure itself. Church admin is given only inside Sons of Light (its API refuses role 5): changes made there
come here; one made only here stays here and is listed. A visit, attendance or points sent from here show the sync account as their author on
Sons of Light: its API has no field for who did it.

Runs: every 10 minutes (hooks scheduler) and, for one record, right after it is saved in Coptic Data (push_soon).
Writes to Sons of Light go only through sons_of_light._post, refused unless Sync direction is Two-way, and at most
Max changes per run of them per run.
"""

import json
import re
import time
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_datetime, getdate, now_datetime, today

from coptic_sunday_school import sons_of_light as sol
from coptic_sunday_school.arabic import normalize as ar

CHURCH = 780
P = {"parent_entity_id": CHURCH, "parent_entity_type": 5}
STATE = "Sons Of Light Sync State"
SOL_TZ = ZoneInfo("Africa/Cairo")
ROLE_STUDENT, ROLE_SERVANT, ROLE_SUPERVISOR, ROLE_ADMIN, ROLE_PRIEST = 8, 9, 10, 5, 12
STUDENT, SERVANT = "Sunday School Student", "Sunday School Servant"
PERSON_DT = {ROLE_STUDENT: STUDENT, ROLE_SERVANT: SERVANT}
ATT_DAYS = 21
# a new Sons of Light account needs an address and an area: when we have none, the church's own area (get_church_details
# 780) and this placeholder, which reads as "no address" both ways
CHURCH_GEO = {"country_id": 1, "state_id": 8, "city_id": 62, "area_id": 4336}
NO_ADDRESS = "غير مسجل"  # attendance of the meetings of the last three weeks is compared each run
VISIT_TYPE = {"In Person": 1, "Phone Call": 2, "WhatsApp": 3, "Other": 3}
CONTACT_OF = {1: "In Person", 2: "Phone Call", 3: "WhatsApp"}
REL = {"f": "father", "m": "mother", "o": "parent"}
# a person snapshot's e-mail on Sons of Light when it can't be his (another account there has it): no change of his
HELD = "email_there"
# Sons of Light lets an outside app give only roles 8, 9, 18, 10, 11, 12 (asked 2026-11-18): church admin (5) is set only
# there — its changes come here, ours are never sent (and listed in the run's counts). A priest (12) is the church's
# priest there, and here a Priest, with a church admin's power (asked for on 2026-11-19): both ways.
SENDABLE_ROLES = {ROLE_SUPERVISOR, ROLE_PRIEST}
ROLE_SCOPE = {ROLE_SUPERVISOR: ("Service Supervisor", "Service", "Sunday School Service", 3),
			  ROLE_ADMIN: ("Church Admin", "Church", "Church", 5),
			  ROLE_PRIEST: ("Priest", "Church", "Church", 5)}
ROLE_OF = {v[0]: k for k, v in ROLE_SCOPE.items()}


class CapReached(Exception):
	pass


# ---------------------------------------------------------------- times and values

def sol_now():
	"""Sons of Light keeps Cairo wall time."""
	return datetime.now(SOL_TZ).strftime("%Y-%m-%d %H:%M:%S")


def _sol_time(text):
	"""A Sons of Light time (Cairo) as this site's naive local time, to compare with `modified`."""
	if not text:
		return None
	t = get_datetime(str(text)[:19]).replace(tzinfo=SOL_TZ)
	return t.astimezone(ZoneInfo(frappe.utils.get_system_timezone())).replace(tzinfo=None)


def _txt(v):
	v = "" if v is None else str(v).strip()
	return "" if v in ("-", "?", "None", "null") else ar(v)


def _mobile(v):
	from coptic_sunday_school.accounts import clean_mobile
	v = (str(v).strip() if v else "")
	return (clean_mobile(v) or v) if v else ""


def _email(v):
	"""An e-mail as compared: the login names that stand for "no e-mail" (Sons of Light's <name>@sol.com, our
	mobile logins' <mobile>@mobile.invalid) are none."""
	v = (v or "").strip().lower()
	return "" if not v or v.endswith(("@sol.com", "@mobile.invalid")) else v


def _gender(v):
	return {"male": "m", "m": "m", "female": "f", "f": "f"}.get(str(v or "").lower(), "")


# ---------------------------------------------------------------- state

def _state(key):
	raw = frappe.db.get_value(STATE, key, "snapshot")
	return json.loads(raw) if raw else None


def _keep(key, kind, snap, ref=None, scope=None, error=None):
	values = {"kind": kind, "snapshot": json.dumps(snap, ensure_ascii=False, sort_keys=True, default=str),
			  "synced_at": now_datetime(), "last_error": (error or "")[:500], "scope": str(scope or "")}
	if ref:
		values.update(ref_doctype=ref[0], ref_name=ref[1])
	if frappe.db.exists(STATE, key):
		frappe.db.set_value(STATE, key, values, update_modified=False)
	else:
		frappe.get_doc({"doctype": STATE, "key": key, **values}).db_insert()


def _forget(key):
	frappe.db.delete(STATE, {"key": key})


@contextmanager
def pulling():
	"""Writes made by the sync into Coptic Data: their save hooks must not send them back."""
	old = frappe.flags.sol_pulling
	frappe.flags.sol_pulling = True
	try:
		yield
	finally:
		frappe.flags.sol_pulling = old


def merge(ours, theirs, snap, ours_newer):
	"""Three-way merge of two flat dicts against the last agreed one (None: never synced). Returns (push, pull, agreed).
	A field changed on one side goes to the other (emptied too). Changed on both: an emptied one gives way to the
	other's value, else the newer edit wins (`ours_newer()`, asked only then)."""
	push, pull, agreed = {}, {}, {}
	decided = None
	for k in sorted(set(ours) | set(theirs)):
		o, t = ours.get(k, ""), theirs.get(k, "")
		if o == t:
			agreed[k] = o
			continue
		if snap is None:
			win_ours = t in ("", None)
		elif o == snap.get(k, ""):
			win_ours = False
		elif t == snap.get(k, ""):
			win_ours = True
		elif o in ("", None) or t in ("", None):
			win_ours = t in ("", None)  # both changed it, one emptied it: the value stays (nothing is lost)
		else:
			if decided is None:
				decided = bool(ours_newer())
			win_ours = decided
		if win_ours:
			push[k] = o
			agreed[k] = o
		else:
			pull[k] = t
			agreed[k] = t
	return push, pull, agreed


def merge_marks(ours, theirs, snap, ours_newer):
	"""Attendance marks (True came / False did not; no key = no mark, which never removes a mark). Returns (push, pull,
	agreed). A mark only one side has is sent across unless both already agreed to leave it (it is in the snapshot with
	that value) — on the first sync (snap None) ours-only marks are recorded, not sent: the old import wrote 'Absent'
	where Sons of Light had no mark. Changed on both sides to different marks: "came" wins (two servants took the same
	meeting; one of them saw him), whichever was later. `ours_newer` is kept for the callers and not asked."""
	push, pull, agreed, decided = {}, {}, {}, None
	base = snap or {}
	for k in sorted(set(ours) | set(theirs)):
		o, t, s = ours.get(k), theirs.get(k), base.get(k)
		if o == t:
			agreed[k] = o
		elif t is None:
			if snap is None or s == o:
				agreed[k] = o
			else:
				push[k] = agreed[k] = o
		elif o is None:
			if s == t:
				agreed[k] = t
			else:
				pull[k] = agreed[k] = t
		elif snap is None or o == s:
			pull[k] = agreed[k] = t
		elif t == s:
			push[k] = agreed[k] = o
		elif o:  # changed on both sides to different marks: one servant saw him, so he came
			push[k] = agreed[k] = o
		else:
			pull[k] = agreed[k] = t
	return push, pull, agreed


def merge_sets(ours, theirs, snap):
	"""Two sets against the last agreed one: adds and removals on either side both stand (None, the first sync:
	Sons of Light's set)."""
	if snap is None:
		return set(theirs)
	snap = set(snap)
	return (snap | (ours - snap) | (theirs - snap)) - (snap - ours) - (snap - theirs)


# ---------------------------------------------------------------- the run

def synced_scope(doc=None):
	"""(service sol id, {its classes' sol ids}) of the setting's Service name, or (None, None): the whole church. Only
	that service's attendance, points and visits are synced (asked for on 2026-11-28); members, their classes and roles
	sync for the whole church."""
	doc = doc or sol._settings()
	name = (doc.get("service_name") or "").strip()
	if not name:
		return None, None
	svc = frappe.get_all("Sunday School Service", {"service_name": name, "sol_id": ["is", "set"]}, ["name", "sol_id"])
	if len(svc) != 1:
		raise frappe.ValidationError(f"Service name '{name}' matches {len(svc)} Sons of Light services here; it must match one")
	classes = frappe.get_all("Sunday School Class", {"service": svc[0].name, "sol_id": ["is", "set"]}, pluck="sol_id")
	return str(svc[0].sol_id), {str(c) for c in classes}


class Run:
	"""One sync run: the Sons of Light session, the write budget and what happened."""

	def __init__(self, dry_run=False, only_users=None, only_classes=None):
		self.doc = sol._settings()
		self.token = sol._token(self.doc)
		self.dry_run = dry_run
		self.cap = 10 ** 9 if dry_run else (cint(self.doc.max_changes_per_run) or 50)  # a dry run counts everything
		self.writes = 0
		self.counts = {}
		self.errors = []
		self.only_users = {int(u) for u in only_users} if only_users else None
		self.only_classes = {str(c) for c in only_classes} if only_classes else None
		self.cache = {}
		self.details_left = 10 ** 6 if only_users else DETAILS_PER_RUN  # full profiles read this run to compare DETAIL_FIELDS
		# members (people, their classes, roles) sync for the whole church; attendance, points and visits only for the
		# setting's Service name (asked for on 2026-11-28)
		self.scope_service, self.scope_classes = None, None
		self.extras_classes = synced_scope(self.doc)[1]

	# Sons of Light
	def api(self, path, **params):
		time.sleep(0.25)
		try:
			return sol._get(self.doc, self.token, path, {**P, **params})
		except sol.SonsOfLightError as e:
			if "HTTP 401" not in str(e):
				raise
			self.token = sol._token(self.doc, fresh=True)  # the saved login expired early: log in again, once
			return sol._get(self.doc, self.token, path, {**P, **params})

	def post(self, path, body, **params):
		if self.writes >= self.cap:
			raise CapReached(path)
		self.writes += 1
		self.bump(f"sent:{path}")
		if self.dry_run:
			return 200, None
		try:
			return sol._post(self.doc, self.token, path, body, {**P, **params})
		except sol.SonsOfLightError as e:
			if "HTTP 401" not in str(e):
				raise
			self.token = sol._token(self.doc, fresh=True)  # a 401 means it was refused before doing anything
			return sol._post(self.doc, self.token, path, body, {**P, **params})

	def bump(self, key, n=1):
		self.counts[key] = self.counts.get(key, 0) + n

	def error(self, what, e):
		self.bump("errors")
		if len(self.errors) < 60:
			self.errors.append(f"{what}: {str(e)[:200]}")

	def wanted_user(self, uid):
		return self.only_users is None or (uid and int(uid) in self.only_users)

	def wanted_class(self, csid):
		return (self.only_classes is None or str(csid) in self.only_classes) and self.in_scope(csid)

	def extras_in_scope(self, csid):
		"""A class whose attendance, points and visits are synced (the setting's Service name; empty: every class)."""
		return self.extras_classes is None or str(csid) in self.extras_classes

	def in_scope(self, csid):
		"""A class of the synced service (the setting's Service name; empty: the whole church)."""
		return self.scope_classes is None or str(csid) in self.scope_classes

	def role_in_scope(self, item):
		"""A "role:entity" item the sync looks after: a service role only in the synced service; church roles always."""
		role, sid = (int(x) for x in str(item).split(":"))
		return self.scope_service is None or role != ROLE_SUPERVISOR or str(sid) == self.scope_service

	# Coptic Data lookups
	def by_sol(self, doctype, sid):
		k = (doctype, str(sid))
		if k not in self.cache:
			self.cache[k] = frappe.db.get_value(doctype, {"sol_id": str(sid)}, "name") if sid else None
		return self.cache[k]


# ================================================================ people

PERSON_FIELDS = (("first_name", "name1"), ("second_name", "name2"), ("third_name", "name3"), ("fourth_name", "name4"),
				 ("gender", "gender"), ("date_of_birth", "dob"), ("mobile", "mobile"), ("email", "email"), ("address", "address"),
				 *[(f"{w}_{x}", f"{w}_{x}") for w in ("father", "mother", "parent") for x in ("name", "mobile", "email")])


# a student's fields read only from his full profile (user_details): compared when one of ours changed, else a few
# people a run, each about weekly (DETAILS_EVERY); key on Sons of Light -> (our field, where it is in user_details)
DETAIL_FIELDS = {"national_id": "national_id", "land_line": "land_line", "address_line_2": "address_line_2",
				 "postal_code": "postal_code", "location_hints": "location_hints", "latitude": "latitude", "longitude": "longitude"}
DETAILS_PER_RUN = 12
DETAILS_EVERY = 7 * 24 * 3600
STUDENT_ONLY = ("grade_id", "place", *DETAIL_FIELDS)


def _place_of(doc):
	"""His place as compared: "state|city|area" names (Sons of Light's roster gives names only)."""
	if doc.meta.get_field("area").fieldtype != "Link" or not doc.get("area"):
		return ""
	a = frappe.db.get_value("Area", doc.area, ["area_name", "city", "state"], as_dict=True)
	if not a:
		return ""
	city = frappe.db.get_value("City", a.city, "city_name") if a.city else ""
	state = frappe.db.get_value("Governorate", a.state, "governorate_name") if a.state else ""
	return "|".join(_txt(x) for x in (state, city, a.area_name))


def _sol_place(u):
	a = u.get("AddressData")
	if a:
		names = (a.get("stateName"), a.get("cityName"), a.get("areaName"))
	else:  # user_details
		ad = u.get("address") or {}
		names = ((ad.get("state") or {}).get("name"), (ad.get("city") or {}).get("name"), (ad.get("area") or {}).get("name"))
	return "|".join(_txt(x) for x in names) if names[2] else ""


def _geo(value):
	try:
		return f"{float(value):.6f}" if value not in (None, "") and float(value) else ""
	except (TypeError, ValueError):
		return ""


def details_from_sol(d):
	a = d.get("address") or {}
	out = {k: _txt(d.get(k)) for k in ("national_id",)}
	out["land_line"] = _mobile(d.get("land_line"))
	out.update({k: _txt(a.get(k)) for k in ("address_line_2", "postal_code", "location_hints")})
	out.update({k: _geo(a.get(k)) for k in ("latitude", "longitude")})
	return out


def details_from_doc(doc):
	out = {k: _txt(doc.get(k)) for k in ("national_id", "address_line_2", "postal_code", "location_hints")}
	out["land_line"] = _mobile(doc.get("land_line"))
	out.update({k: _geo(doc.get(k)) for k in ("latitude", "longitude")})
	return out


def _norm(key, v):
	if key == "gender":
		return _gender(v)
	if key == "dob":
		return str(v)[:10] if v else ""
	if key.endswith("mobile"):
		return _mobile(v)
	if key.endswith("email"):
		return _email(v)
	return _txt(v)


def person_from_sol(u):
	"""A Sons of Light user (get_users row or user_details) as the compared fields."""
	a = u.get("AddressData") or {}
	out = {k: _norm(k, u.get(k)) for k in ("name1", "name2", "name3", "name4", "gender", "dob", "mobile", "email")}
	out["address"] = _txt(a.get("addressName") if a else (u.get("address") or {}).get("name"))
	out["grade_id"] = str(u.get("grade_id") or "")
	out["place"] = _sol_place(u)
	if out["address"] == _txt(NO_ADDRESS):
		out["address"] = ""
	for w in REL.values():
		for x in ("name", "mobile", "email"):
			out[f"{w}_{x}"] = ""
	seen = set()
	for p in u.get("parents") or []:
		w = REL.get(p.get("relation"))
		if not w or w in seen or not (p.get("name") or p.get("mobile") or p.get("email")):
			continue
		seen.add(w)
		for x in ("name", "mobile", "email"):
			out[f"{w}_{x}"] = _norm(f"{w}_{x}", p.get(x))
	return out


def person_from_doc(doc):
	out = {k: _norm(k, doc.get(f)) for f, k in PERSON_FIELDS}
	if doc.meta.has_field("school_grade"):  # a student: his grade and place too
		out["grade_id"] = str(frappe.db.get_value("Grade", doc.school_grade, "sol_id") or "") if doc.school_grade else ""
		out["place"] = _place_of(doc)
	return out


def _place_to_doc(doc, place):
	"""Sons of Light's "state|city|area" as the rows of our lists (read from Sons of Light when not here yet)."""
	from coptic_sunday_school.sol_places import _row
	state_n, city_n, area_n = (place.split("|") + ["", "", ""])[:3]
	if not area_n:
		doc.update({"area": None, "city": None, "state": None})
		return
	country = frappe.db.get_value("Country", {"sol_id": str(CHURCH_GEO["country_id"])}, "name")
	done = {}
	state = _row("Governorate", state_n, {"country": country}, done) or \
		frappe.db.get_value("Governorate", {"governorate_name": state_n}, "name")
	city = _row("City", city_n, {"state": state}, done) if state else None
	area = _row("Area", area_n, {"city": city}, done) if city else None
	if area:
		doc.update({"area": area, "city": city, "state": state, "country": frappe.db.get_value("Governorate", state, "country") or country})


def _person_to_doc(doc, pull):
	from coptic_sunday_school.accounts import clean_mobile
	if doc.meta.has_field("school_grade"):
		if "grade_id" in pull:
			g = frappe.db.get_value("Grade", {"sol_id": pull["grade_id"]}, ["name", "grade_system"], as_dict=True) if pull["grade_id"] else None
			doc.school_grade = g.name if g else None
			doc.educational_system = g.grade_system if g else doc.educational_system
		if "place" in pull:
			_place_to_doc(doc, pull["place"])
		for k in DETAIL_FIELDS:
			if k in pull:
				doc.set(k, (float(pull[k]) if pull[k] else None) if k in ("latitude", "longitude") else (pull[k] or None))
	for f, k in PERSON_FIELDS:
		if k not in pull:
			continue
		v = pull[k]
		if k == "gender":
			v = {"m": "Male", "f": "Female"}.get(v) or doc.get(f)
		elif k == "dob":
			v = v or None
		elif k.endswith("mobile"):
			v = (clean_mobile(v) or v) if v else None
		elif k in ("name2", "name3") and not v:
			v = "-"  # Coptic Data asks for four names; Sons of Light may have fewer
		doc.set(f, v or (None if f != "first_name" else doc.get(f)))
		if k == "email" and doc.meta.has_field("no_email"):
			doc.no_email = 0 if v else 1  # a profile is saved with an e-mail or "Has no e-mail" ticked


def _person_times(run, uid, doc, details=None):
	"""(ours, theirs) edit times of one person, for a conflict."""
	d = details or _details(run, uid)
	theirs = max([_sol_time(d.get("updated_at"))] + [_sol_time(p.get("updated_at")) for p in d.get("parents") or []],
				 key=lambda x: x or datetime.min)
	return get_datetime(doc.modified), theirs


def _details(run, uid, csid=None):
	k = ("details", uid)
	if k not in run.cache:
		run.cache[k] = run.api("user_details", user_id=uid, entity_id=int(csid) if csid else CHURCH, entity_type=1 if csid else 5)
	return run.cache[k]


def _user_body(d, role, csid, push):
	"""update_user's body: Sons of Light replaces the whole profile, so everything it has goes back, with our changes."""
	a = d.get("address") or {}
	area, city = a.get("area") or {}, a.get("city") or {}
	state = a.get("state") or {}
	body = {"id": d["id"], "name1": d.get("name1"), "name2": d.get("name2"), "name3": d.get("name3"), "name4": d.get("name4"),
			"national_id": d.get("national_id"), "email": d.get("email"), "gender": d.get("gender"), "dob": d.get("dob"),
			"mobile": d.get("mobile"), "land_line": d.get("land_line"), "postal_code": a.get("postal_code"),
			"entity_id": int(csid) if csid else CHURCH, "entity_type": 1 if csid else 5, **P,
			"grade_id": d.get("grade_id"), "role_id": role,
			"country_id": state.get("country_id") or (a.get("country") or {}).get("id"), "state_id": city.get("state_id") or state.get("id"),
			"city_id": area.get("city_id") or city.get("id"), "address_name": a.get("name"), "area_id": a.get("area_id"),
			"address_line_2": a.get("address_line_2"), "location_hints": a.get("location_hints"), "image_url": d.get("image_url"),
			"approved": d.get("approved"), "cm_member_id": d.get("cm_member_id"), "cm_family_id": d.get("cm_family_id"),
			"latitude": a.get("latitude"), "longitude": a.get("longitude")}
	for k in ("name1", "name2", "name3", "name4", "gender", "dob", "mobile", "email"):
		if k in push:
			body[k] = push[k] or None
	if "email" in push and not push["email"]:
		body["email"] = d.get("email")  # Sons of Light needs one; its placeholder stays
	if "address" in push:
		body["address_name"] = push["address"] or NO_ADDRESS
	if "grade_id" in push:
		body["grade_id"] = int(push["grade_id"]) if push["grade_id"] else None
	if "place" in push and push.get("_geo"):
		body.update(push["_geo"])
	for k in DETAIL_FIELDS:
		if k in push:
			body[k] = (float(push[k]) if push[k] else None) if k in ("latitude", "longitude") else (push[k] or None)
	if not body.get("area_id"):  # Sons of Light asks for an address and an area on every save
		body.update(CHURCH_GEO)
	body["address_name"] = body.get("address_name") or NO_ADDRESS
	parents = [{"id": str(p["id"]), "relation": p.get("relation"), "name": p.get("name"), "email": p.get("email"),
				"mobile": p.get("mobile")} for p in d.get("parents") or []]
	touched = False
	for code, w in REL.items():
		if not any(f"{w}_{x}" in push for x in ("name", "mobile", "email")):
			continue
		touched = True
		row = next((p for p in parents if p["relation"] == code and (p["name"] or p["mobile"] or p["email"])), None) or \
			next((p for p in parents if p["relation"] == code), None)
		if not row:
			row = {"id": None, "relation": code, "name": None, "email": None, "mobile": None}
			parents.append(row)
		for x in ("name", "mobile", "email"):
			if f"{w}_{x}" in push:
				row[x] = push[f"{w}_{x}"] or None
		if not (row["name"] or row["mobile"] or row["email"]):
			row["name"] = ""  # Sons of Light has no delete for a parent: blank values clear it
	if touched:
		body["parents_data"] = parents
	return body


def _class_sids(dt, name):
	"""The Sons of Light ids of his current classes in Coptic Data."""
	if dt == STUDENT:
		rows = frappe.db.sql("""select c.sol_id from `tabStudent Enrollment` e join `tabSunday School Class` c on c.name = e.`class`
			where e.student = %s and e.level = 'Class' and e.status = 'Active' and ifnull(c.sol_id, '') != ''""", name)
	else:
		rows = frappe.db.sql("""select c.sol_id from `tabServant Assignment` a join `tabSunday School Class` c on c.name = a.scope_name
			where a.servant = %s and a.scope_type = 'Class' and a.assignment_role in ('Class Servant', 'Class Supervisor')
			and a.status = 'Active' and ifnull(c.sol_id, '') != ''""", name)
	return {r[0] for r in rows}


def sync_person(run, role, uid, rows, name, profile=None, checked=None):
	"""One person: profile fields, then classes. `rows`: his Sons of Light get_users rows (one per class), `name`: his
	Coptic Data profile (None if he is not here), `profile`: his Sons of Light profile when he is in no fetched class,
	`checked`: the classes whose Sons of Light lists were read for him (None: the whole church roster was read)."""
	dt = PERSON_DT[role]
	if not name and rows:
		name = _create_here(run, role, rows[0])
		if not name:
			return
	if not name:
		return
	doc = frappe.get_doc(dt, name)
	if not uid:
		uid = _create_there(run, role, doc)
		return
	key = f"person:{role}:{uid}"
	profile = rows[0] if rows else profile
	if profile:
		ours, theirs, snap = person_from_doc(doc), person_from_sol(profile), _state(key)
		csid = next((r.get("class_id") for r in rows if r.get("class_id")), None)
		read_details = False
		if dt != STUDENT:  # a servant's form has no grade or place lists
			for k in STUDENT_ONLY:
				ours.pop(k, None), theirs.pop(k, None)
		else:
			read_details = _with_details(run, uid, csid, doc, ours, theirs, snap)
			if snap is not None:  # compared for the first time: Sons of Light's grade and place win, as on a first sync
				snap = {**snap, **{k: ours.get(k, "") for k in ("grade_id", "place") if k not in snap}}
		# his e-mail that Sons of Light refused (another account there has it): his other one there is no change
		held = snap.get(HELD) if snap and HELD in snap and theirs["email"] == snap[HELD] else None
		if held is not None:
			theirs["email"] = snap.get("email", "")
		push, pull, agreed = merge(ours, theirs, snap, lambda: (lambda o, t: t is None or o >= t)(*_person_times(run, uid, doc)))
		if held is not None and "email" not in push:
			agreed[HELD] = held
		for k in DETAIL_FIELDS:  # not compared this run: as last agreed
			if k not in ours and snap and k in snap:
				agreed[k] = snap[k]
		if dt == STUDENT and (read_details or (snap or {}).get("details_at")):
			agreed["details_at"] = str(now_datetime()) if read_details else snap["details_at"]
		try:
			if push:
				run.bump(f"person:push:{role}")
				for k in push:
					run.bump(f"person:push_field:{k}")
				if "place" in push:
					push["_geo"] = _geo_ids(doc)
				try:
					run.post("update_user", _user_body(_details(run, uid, csid), role, csid, push))
				except sol.SonsOfLightError as e:
					if not (push.get("email") and _email_taken(e)):
						raise
					run.bump("person:email_taken_there")  # the rest goes; the e-mail stays his here only
					rest = {k: v for k, v in push.items() if k != "email"}
					if rest:
						run.post("update_user", _user_body(_details(run, uid, csid), role, csid, rest))
					agreed[HELD] = _email((_details(run, uid, csid) or {}).get("email"))
			if pull:
				run.bump(f"person:pull:{role}")
				for k in pull:
					run.bump(f"person:pull_field:{k}")
			if pull and not run.dry_run:
				with pulling():
					_person_to_doc(doc, pull)
					doc.flags.ignore_permissions = doc.flags.ignore_mandatory = True
					doc.save()
			if not run.dry_run:
				_keep(key, "Person", agreed, (dt, name))
		except CapReached:
			raise
		except Exception as e:
			run.error(f"person {uid} {name}", e)
			if not run.dry_run:
				_keep(key, "Person", snap, (dt, name), error=str(e))  # unchanged: the next run tries again
	if checked is not None or rows:  # someone missing from the whole roster tells nothing about his classes
		sync_classes(run, role, uid, rows, dt, name, checked)
	else:
		run.bump(f"person:not_in_roster:{role}")


def _geo_ids(doc):
	"""Sons of Light's ids of his country / state / city / area (our list rows keep them)."""
	out = {}
	for f, dt, key in (("country", "Country", "country_id"), ("state", "Governorate", "state_id"), ("city", "City", "city_id"),
					   ("area", "Area", "area_id")):
		sid = frappe.db.get_value(dt, doc.get(f), "sol_id") if doc.get(f) else None
		if sid:
			out[key] = int(sid)
	return out if "area_id" in out else {}


def _with_details(run, uid, csid, doc, ours, theirs, snap):
	"""DETAIL_FIELDS join the comparison when his full profile is read this run: one of ours changed since the last
	agreed value, or it is his turn (about weekly, DETAILS_PER_RUN people a run)."""
	mine = details_from_doc(doc)
	changed = any(mine[k] != (snap or {}).get(k, "") for k in DETAIL_FIELDS)
	last = (snap or {}).get("details_at")
	due = not last or (now_datetime() - get_datetime(last)).total_seconds() > DETAILS_EVERY
	if not (changed or (due and run.details_left > 0)):
		return False
	if not changed:
		run.details_left -= 1
	try:
		d = _details(run, uid, csid)
	except Exception:
		run.bump("person:details_unread")
		return False
	ours.update(mine)
	theirs.update(details_from_sol(d))
	run.bump("person:details_read")
	return True


def _alike(a, b):
	"""Two full names that are one person's: each one's words found in the other's (fuzzy, Arabic-normalised), both
	ways, so a first name alone never matches a whole family."""
	from coptic_sunday_school import fuzzy
	wa, wb = fuzzy.words(a), fuzzy.words(b)
	return len(wa) >= 2 and len(wb) >= 2 and min(fuzzy.score(wa, wb), fuzzy.score(wb, wa)) >= 0.7


def _sol_name(u):
	return " ".join(str(u.get(k)).strip() for k in ("name1", "name2", "name3", "name4") if u.get(k) and str(u.get(k)).strip() not in ("-", "?"))


def _phones(p):
	return {p.get(k) for k in ("mobile", "father_mobile", "mother_mobile", "parent_mobile")} - {"", None}


def _same_person_here(dt, u):
	"""Profiles here, not yet linked to Sons of Light, that are this new Sons of Light person: the same child entered
	in both apps before a sync. A close name (both ways) and the same birth date or one same phone (his or a parent's)."""
	theirs = person_from_sol(u)
	rows = frappe.get_all(dt, {"sol_id": ["is", "not set"], "status": "Active"},
						  ["name", "full_name", "date_of_birth", "mobile", "father_mobile", "mother_mobile", "parent_mobile"])
	out = []
	for r in rows:
		if not _alike(r.full_name, _sol_name(u)):
			continue
		ours = {k: _norm(k, r.get(f)) for f, k in (("date_of_birth", "dob"), ("mobile", "mobile"), ("father_mobile", "father_mobile"),
												   ("mother_mobile", "mother_mobile"), ("parent_mobile", "parent_mobile"))}
		if (ours["dob"] and ours["dob"] == theirs["dob"]) or (_phones(ours) & _phones(theirs)):
			out.append(r.name)
	return out


def _same_person_there(run, role, doc, csids):
	"""Sons of Light people of his classes, not yet linked here, that are this new Coptic Data person (the same test as
	_same_person_here)."""
	ours = person_from_doc(doc)
	linked = set(frappe.get_all(doc.doctype, {"sol_id": ["is", "set"]}, pluck="sol_id"))
	out = {}
	for c in csids:
		for u in _class_list(run, role, c):
			if str(u["id"]) in linked or not _alike(doc.full_name, _sol_name(u)):
				continue
			theirs = person_from_sol(u)
			if (ours["dob"] and ours["dob"] == theirs["dob"]) or (_phones(ours) & _phones(theirs)):
				out[int(u["id"])] = u
	return sorted(out)


def _create_here(run, role, u):
	"""A person new on Sons of Light: his Coptic Data profile (his classes follow in sync_classes). When he is already
	here, entered by another servant before the sync (_same_person_here), the two are linked instead: one person, not
	two; their values merge as on a first sync (Sons of Light's, and ours where it has none)."""
	from coptic_sunday_school.sol_import import _gender as gen, _status
	gone = frappe.db.get_value(STATE, f"deleted:{role}:{u['id']}", "synced_at")
	if gone and get_datetime(gone) > add_days(now_datetime(), -1):  # deleted here today: being taken out there, not made again
		run.bump("person:deleted_here_waits")
		return None
	vals = person_from_sol(u)
	same = _same_person_here(PERSON_DT[role], u)
	if len(same) > 1:
		run.error(f"person {u['id']}", f"is like {', '.join(same)} here (entered in both apps?): set the right one's Sons of Light id")
		return None
	if same:
		run.bump(f"person:linked_here:{role}")
		if not run.dry_run:
			frappe.db.set_value(PERSON_DT[role], same[0], "sol_id", str(u["id"]), update_modified=False)
		return None if run.dry_run else same[0]
	if run.dry_run:
		run.bump(f"person:create_here:{role}")
		return None
	doc = frappe.get_doc({"doctype": PERSON_DT[role], "sol_id": str(u["id"]), "status": _status(u.get("status_id")),
						  "gender": gen(u.get("gender"))})
	_person_to_doc(doc, vals)
	if not vals["email"] and doc.meta.has_field("no_email"):
		doc.no_email = 1
	doc.first_name = doc.first_name or vals["name1"] or "?"
	doc.full_name = " ".join(x for x in (doc.first_name, *(vals[k] for k in ("name2", "name3", "name4"))) if x)
	# like the importer: his class comes right after (sync_classes), so the form's "choose his class" can't apply yet
	doc.flags.ignore_permissions = doc.flags.ignore_mandatory = doc.flags.ignore_validate = True
	frappe.db.savepoint("sol_create_here")
	try:
		with pulling():
			_login_for_new(doc)
			doc.insert()
	except Exception as e:
		frappe.db.rollback(save_point="sol_create_here")  # not his login without him
		run.error(f"create here {u['id']}", e)
		return None
	run.bump(f"person:create_here:{role}")
	_keep(f"person:{role}:{u['id']}", "Person", vals, (doc.doctype, doc.name))
	return doc.name


def _email_taken(e):
	"""Sons of Light's 422 for an e-mail another account there has (each account there needs its own)."""
	s = str(e)
	return "422" in s and "email" in s and "already exists" in s


def _login_for_new(doc):
	"""His login, as the form would make it (validate is skipped here): by his e-mail, or with "Has no e-mail" by his
	mobile. One whose e-mail / mobile already signs someone else in comes without a login, as an older profile does."""
	from coptic_sunday_school.accounts import MissingLoginError, LoginTakenError, login_for
	from frappe.utils.messages import clear_last_message
	if not (doc.email or (doc.no_email and doc.mobile)):
		return
	try:
		doc.user = login_for(doc)
	except (MissingLoginError, LoginTakenError):
		clear_last_message()
		doc.user = None


def _create_there(run, role, doc):
	"""A person new in Coptic Data, in a class Sons of Light knows: his Sons of Light account. A servant signs in to
	Sons of Light with his e-mail, and there "no e-mail" (ليس لديه بريد الكترونى, a <name>@sol.com user name) is for
	students only ("invalid non-student email" for anyone else), so a servant with none stays here, counted in the run.
	A student whose e-mail another account there already has goes there without one; the e-mail stays his here (HELD)."""
	csids = _class_sids(doc.doctype, doc.name)
	if not csids or not run.wanted_class(next(iter(csids))):
		return None
	vals = person_from_doc(doc)
	if role == ROLE_SERVANT and not vals["email"]:
		run.bump("person:servant_without_email")  # listed, not an error: Sons of Light can't take him without one
		return None
	local = f"local:{doc.doctype}:{doc.name}"
	if role == ROLE_SERVANT and (_state(local) or {}).get("email") == vals["email"]:
		# his e-mail is another Sons of Light account's (outside the church): he stays here only (asked for on
		# 2026-11-21), until his e-mail here changes
		run.bump("person:servant_email_taken_kept_here")
		return None
	same = _same_person_there(run, role, doc, csids)
	if len(same) > 1:
		run.error(f"create there {doc.name}", f"is like {', '.join(map(str, same))} on Sons of Light (entered in both apps?): "
				  "set his Sons of Light id to the right one")
		return None
	if same:  # entered on Sons of Light too, before the sync: linked, not made twice; the next run merges them
		run.bump(f"person:linked_there:{role}")
		if not run.dry_run:
			frappe.db.set_value(doc.doctype, doc.name, "sol_id", str(same[0]), update_modified=False)
		return None if run.dry_run else same[0]
	# no e-mail: Sons of Light's user name (<user name>@sol.com) when one is given, as its form makes it
	own = f"{doc.user_name.strip().lower()}@sol.com" if role == ROLE_STUDENT and not vals["email"] and (doc.get("user_name") or "").strip() else None
	tries = [vals["email"] or own] + ([None] if role == ROLE_STUDENT and (vals["email"] or own) else [])
	csid = int(sorted(csids)[0])
	det = details_from_doc(doc) if role == ROLE_STUDENT else {}
	geo = (_geo_ids(doc) if role == ROLE_STUDENT else {}) or CHURCH_GEO
	body = {"name1": doc.first_name, "name2": vals["name2"] or None, "name3": vals["name3"] or None, "name4": vals["name4"] or None,
			"national_id": det.get("national_id") or None, "email": tries[0], "gender": vals["gender"] or "m", "dob": vals["dob"] or None,
			"mobile": vals["mobile"] or None, "land_line": det.get("land_line") or None, "postal_code": det.get("postal_code") or None,
			"entity_id": csid, "entity_type": 1, **P,
			"grade_id": int(vals["grade_id"]) if vals.get("grade_id") else None, "role_id": role, **geo,
			"address_name": vals["address"] or NO_ADDRESS, "address_line_2": det.get("address_line_2") or None,
			"location_hints": det.get("location_hints") or None, "image_url": None, "approved": True,
			"cm_member_id": None, "cm_family_id": None,
			"latitude": float(det["latitude"]) if det.get("latitude") else None,
			"longitude": float(det["longitude"]) if det.get("longitude") else None}
	parents = [{"id": None, "relation": code, "name": vals[f"{w}_name"] or None, "mobile": vals[f"{w}_mobile"] or None,
				"email": vals[f"{w}_email"] or None} for code, w in REL.items()
			   if vals[f"{w}_name"] or vals[f"{w}_mobile"] or vals[f"{w}_email"]]
	if parents:
		body["parents_data"] = parents
	for i, email in enumerate(tries):
		body["email"] = email
		try:
			st, out = run.post("create_user", body)
			break
		except CapReached:
			raise
		except Exception as e:
			if i + 1 < len(tries) and _email_taken(e):
				run.bump("person:email_taken_there")
				continue
			if role == ROLE_SERVANT and _email_taken(e):
				run.bump("person:servant_email_taken_kept_here")  # listed, not an error: tried again only for a new e-mail
				if not run.dry_run:
					_keep(local, "Person", {"email": vals["email"]}, (doc.doctype, doc.name))
				return None
			run.error(f"create there {doc.name}", e)
			return None
	if run.dry_run:
		return None
	uid = out if isinstance(out, int) else (out or {}).get("id") if isinstance(out, dict) else None
	if st == 203 or not uid:
		run.error(f"create there {doc.name}", f"Sons of Light answered {st}: {str(out)[:120]} (already there?)")
		return None
	frappe.db.set_value(doc.doctype, doc.name, "sol_id", str(uid), update_modified=False)
	run.bump(f"person:create_there:{role}")
	snap = dict(vals)
	if _email(email) != vals["email"]:
		snap[HELD] = _email(email)  # Sons of Light took another one: what it has is no change of his
	_keep(f"person:{role}:{uid}", "Person", snap, (doc.doctype, doc.name))
	_keep(f"classes:{role}:{uid}", "Classes", sorted({str(csid)}), (doc.doctype, doc.name))
	return uid


# ---------------------------------------------------------------- classes

def sync_classes(run, role, uid, rows, dt, name, checked=None):
	key = f"classes:{role}:{uid}"
	# another service's classes are left as they are, both sides (synced_scope)
	seen = (lambda s: str(s) in checked and run.in_scope(s)) if checked is not None else run.wanted_class
	ours = {s for s in _class_sids(dt, name) if seen(s)}
	theirs = {str(r["class_id"]) for r in rows if r.get("class_id") and seen(r["class_id"])}
	snap_all = _state(key)
	snap = None if snap_all is None else {s for s in snap_all if seen(s)}
	outside = set() if snap_all is None else {s for s in snap_all if not seen(s)}  # classes not read this time stay as they were
	agreed = merge_sets(ours, theirs, snap)
	if dt == STUDENT and snap is not None:
		agreed = _one_class_per_service(run, uid, name, agreed, ours - snap, theirs - snap)
	failed_add, failed_remove = set(), set()
	add_there, remove_there = sorted(agreed - theirs), sorted(theirs - agreed)
	add_here, remove_here = sorted(agreed - ours), sorted(ours - agreed)
	# Sons of Light: a leave + a join is one move (his points and visits go with him)
	while add_there and remove_there:
		new, old = add_there.pop(0), remove_there.pop(0)
		body = {"old_entity_id": old, "old_entity_type": "1", "old_role_id": str(role), "entity_id": new, "entity_type": "1",
				**{k: str(v) for k, v in P.items()}, "role_id": role, "users_ids": [int(uid)],
				"action": {"visits": "keep", "points": "keep", "tags": "keep"}}
		if not _send(run, "move_users_to_entity", body, f"move {uid} {old}->{new}"):
			failed_add.add(new)
			failed_remove.add(old)
	for new in add_there:
		if not _send(run, "assign_users_to_entity", {"entity_id": new, **{k: str(v) for k, v in P.items()}, "entity_type": "1",
													 "role_id": role, "users_ids": [int(uid)]}, f"join {uid} {new}"):
			failed_add.add(new)
	for old in remove_there:
		if not _send(run, "unassign_user_from_entity", {"entity_id": old, **{k: str(v) for k, v in P.items()}, "entity_type": "1",
														"role_id": role, "user_id": int(uid), "delete_points": True}, f"leave {uid} {old}"):
			failed_remove.add(old)
	if not run.dry_run and (add_here or remove_here):
		with pulling():
			for old in remove_here:
				if not _leave_here(run, dt, name, old):
					failed_remove.add(old)
			for new in add_here:
				if not _join_here(run, dt, name, new, agreed):
					failed_add.add(new)
	if run.dry_run:
		for k, v in (("add_there", add_there), ("remove_there", remove_there), ("add_here", add_here), ("remove_here", remove_here)):
			run.bump(f"classes:{k}", len(v))
		return
	_keep(key, "Classes", sorted((agreed - failed_add) | failed_remove | outside), (dt, name))


def _one_class_per_service(run, uid, name, agreed, added_here, added_there):
	"""A student is in one class of a service. Moved to one class here and to another of the same service on Sons of
	Light before a sync: Coptic Data's move stands and the other gives way. Sons of Light keeps no time for a move (a
	move changes none of its dates), so which came later can't be known; and a move here is sent within a minute, so
	this happens only for two moves in about the same minute."""
	service = {c: frappe.db.get_value("Sunday School Class", run.by_sol("Sunday School Class", c), "service") for c in agreed}
	out = set(agreed)
	for svc in {v for v in service.values() if v}:
		mine = {c for c in added_here if service.get(c) == svc}
		other = {c for c in added_there if service.get(c) == svc}
		if mine and other:
			out -= other
			run.bump("classes:two_moves_kept_here")
	return out


def _send(run, path, body, what):
	try:
		st, out = run.post(path, body)
	except CapReached:
		raise
	except Exception as e:
		run.error(what, e)
		return False
	if isinstance(out, dict) and (out.get("success") is False or out.get("notAddedIds")):
		run.error(what, out)
		return False
	return True


def _leave_here(run, dt, name, csid):
	klass = run.by_sol("Sunday School Class", csid)
	try:
		if dt == STUDENT:
			from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import finish_enrollment
			for e in frappe.get_all("Student Enrollment", {"student": name, "level": "Class", "class": klass, "status": "Active"}, pluck="name"):
				finish_enrollment(frappe.get_doc("Student Enrollment", e), "Transferred", "Sons of Light")
		else:
			from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import finish_assignment
			for a in frappe.get_all("Servant Assignment", {"servant": name, "scope_type": "Class", "scope_name": klass, "status": "Active",
														   "assignment_role": ["in", ("Class Servant", "Class Supervisor")]}, pluck="name"):
				finish_assignment(frappe.get_doc("Servant Assignment", a), "Completed", "Sons of Light", True)
		run.bump("classes:leave_here")
		return True
	except Exception as e:
		run.error(f"leave here {name} {csid}", e)
		return False


def _join_here(run, dt, name, csid, agreed=()):
	klass = run.by_sol("Sunday School Class", csid)
	if not klass:
		run.error(f"join here {name} {csid}", "class not in Coptic Data")
		return False
	sp = f"sj{abs(hash((name, csid))) % 10**8}"
	frappe.db.savepoint(sp)
	try:
		if dt == STUDENT:
			from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import finish_enrollment, join_class
			service = frappe.db.get_value("Sunday School Class", klass, "service")
			# Coptic Data keeps one class per service: a class he is leaving gives way; one he keeps (two classes of one
			# service on Sons of Light) can't be held here, so this join waits and is listed
			for e, cls in frappe.get_all("Student Enrollment", {"student": name, "level": "Class", "service": service, "status": "Active"},
										 ["name", "class"], as_list=True):
				if frappe.db.get_value("Sunday School Class", cls, "sol_id") in agreed:
					raise frappe.ValidationError(f"two classes of one service on Sons of Light ({cls} and {klass}); Coptic Data keeps one")
				finish_enrollment(frappe.get_doc("Student Enrollment", e), "Transferred", "Sons of Light")
			join_class(name, klass, today())
		else:
			from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import _assign
			_assign(name, "Class Servant", klass, True)
		run.bump("classes:join_here")
		return True
	except Exception as e:
		frappe.db.rollback(save_point=sp)
		if "two classes of one service" in str(e):
			run.bump("classes:two_in_one_service_there")  # Coptic Data keeps one class per service; listed, not an error
		else:
			run.error(f"join here {name} {csid}", e)
		return False


# ---------------------------------------------------------------- roles

def _roles_here(servant):
	out = set()
	for a in frappe.get_all("Servant Assignment", {"servant": servant, "status": "Active",
												   "assignment_role": ["in", list(ROLE_OF)]},
							["assignment_role", "scope_type", "scope_name"]):
		role = ROLE_OF[a.assignment_role]
		sid = frappe.db.get_value(ROLE_SCOPE[role][2], a.scope_name, "sol_id")
		if sid:
			out.add(f"{role}:{sid}")
	return out


def sync_roles(run, uid, theirs, servant):
	key = f"roles:{uid}"
	ours, snap = _roles_here(servant), _state(key)
	# a service role in another service is left as it is, both sides (synced_scope)
	outside = {i for i in snap or [] if not run.role_in_scope(i)}
	ours, theirs = {i for i in ours if run.role_in_scope(i)}, {i for i in theirs if run.role_in_scope(i)}
	snap = None if snap is None else {i for i in snap if run.role_in_scope(i)}
	agreed = merge_sets(ours, theirs, snap)
	failed_add, failed_remove = set(), set()
	for item in sorted(agreed - theirs):
		role, sid = (int(x) for x in item.split(":"))
		if role not in SENDABLE_ROLES:  # church admin is given only inside Sons of Light: ours stays ours, listed
			run.bump("roles:church_admin_set_only_there")
			failed_add.add(item)
			continue
		etype = ROLE_SCOPE[role][3]
		if not _send(run, "assign_users_to_entity", {"entity_id": str(sid), **{k: str(v) for k, v in P.items()}, "entity_type": str(etype),
													 "role_id": role, "users_ids": [int(uid)]}, f"role+ {uid} {item}"):
			failed_add.add(item)
	for item in sorted(theirs - agreed):
		role, sid = (int(x) for x in item.split(":"))
		if role not in SENDABLE_ROLES:
			run.bump("roles:church_admin_set_only_there")
			failed_remove.add(item)
			continue
		if not _send(run, "unassign_user_from_entity", {"entity_id": str(sid), **{k: str(v) for k, v in P.items()},
														"entity_type": str(ROLE_SCOPE[role][3]), "role_id": role, "user_id": int(uid)},
					 f"role- {uid} {item}"):
			failed_remove.add(item)
	if run.dry_run:
		run.bump("roles:add_there", len(agreed - theirs))
		run.bump("roles:remove_there", len(theirs - agreed))
		run.bump("roles:add_here", len(agreed - ours))
		run.bump("roles:remove_here", len(ours - agreed))
		return
	with pulling():
		for item in sorted(agreed - ours):
			role, sid = item.split(":")
			label, scope_type, doctype, _e = ROLE_SCOPE[int(role)]
			node = run.by_sol(doctype, sid)
			try:
				from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import _assign
				_assign(servant, label, node, True)
				run.bump("roles:add_here")
			except Exception as e:
				run.error(f"role here {servant} {item}", e)
				failed_add.add(item)
		for item in sorted(ours - agreed):
			role, sid = item.split(":")
			label, scope_type, doctype, _e = ROLE_SCOPE[int(role)]
			node = run.by_sol(doctype, sid)
			try:
				from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import finish_assignment
				for a in frappe.get_all("Servant Assignment", {"servant": servant, "assignment_role": label, "scope_name": node,
															   "status": "Active"}, pluck="name"):
					finish_assignment(frappe.get_doc("Servant Assignment", a), "Completed", "Sons of Light", True)
				run.bump("roles:remove_here")
			except Exception as e:
				run.error(f"role here- {servant} {item}", e)
				failed_remove.add(item)
	_keep(key, "Roles", sorted((agreed - failed_add) | failed_remove | outside), (SERVANT, servant))


# ================================================================ per class: points, visits, attendance

def _class_people(dt, klass):
	"""{sol id: name} of everyone with a sol_id in the class (students: enrolled; servants: serving)."""
	if dt == STUDENT:
		rows = frappe.db.sql("""select s.sol_id, s.name from `tabStudent Enrollment` e join `tabSunday School Student` s on s.name = e.student
			where e.`class` = %s and e.level = 'Class' and e.status = 'Active' and ifnull(s.sol_id, '') != ''""", klass)
	else:
		rows = frappe.db.sql("""select s.sol_id, s.name from `tabServant Assignment` a join `tabSunday School Servant` s on s.name = a.servant
			where a.scope_name = %s and a.scope_type = 'Class' and a.status = 'Active' and ifnull(s.sol_id, '') != ''""", klass)
	return {int(r[0]): r[1] for r in rows}


def _latest_meeting(run, csid):
	k = ("meetings", csid)
	if k not in run.cache:
		now = sol_now()
		mt = run.api("activity_class_meetings", entity_id=int(csid), entity_type=1, role_id=5, limit=12, meeting_date=now, orientation=0)
		run.cache[k] = [m for m in mt.get("data") or [] if not m.get("is_cancelled") and (m.get("start_time") or "") <= now]
	return run.cache[k]


# ---------------------------------------------------------------- points

def sync_points(run, csid, klass):
	"""Points add up on both sides: what each side added since the last agreed total is added to the other."""
	from coptic_sunday_school.ledger import award, balance
	rows = run.api("list_students_points", entity_id=int(csid), entity_type=1, includeAddress="false", include_tags="false",
				   removeObjects="false")
	theirs = {int(r["id"]): int(r.get("points") or 0) for r in rows or []}
	students = _class_people(STUDENT, klass)
	meetings = None
	for uid in sorted(set(theirs) | set(students)):
		if not run.wanted_user(uid):
			continue
		name = students.get(uid) or run.by_sol(STUDENT, uid)
		if not name:
			continue
		key = f"points:{csid}:{uid}"
		snap = _state(key)
		ours, t = int(balance(name, klass)), theirs.get(uid, 0)
		if snap is None:  # the import's transaction is the last time both agreed
			snap = {"total": int(frappe.db.get_value("Points Transaction", {"sol_id": f"pts-{csid}-{uid}"}, "points") or 0)}
		base = int(snap["total"])
		d_ours, d_theirs = ours - base, t - base
		if not d_ours and not d_theirs:
			if snap.get("total") != base and not run.dry_run:
				_keep(key, "Points", {"total": base}, (STUDENT, name), csid)
			continue
		agreed = base
		try:
			if d_ours:
				if meetings is None:
					meetings = _latest_meeting(run, csid)
				mid = max(meetings, key=lambda m: m["start_time"])["id"] if meetings else None
				run.post("points", {"users": [{"points": d_ours, "meeting_id": mid, "class_id": int(csid), "user_id": uid,
											   "operation": "g" if d_ours > 0 else "t", "date": sol_now()}]},
						 entity_id=str(csid), entity_type="1")
				agreed += d_ours
				run.bump("points:push")
			if d_theirs:
				if not run.dry_run:
					with pulling():
						award(name, klass, d_theirs, source="Import", reason="Sons of Light", ignore_permissions=True)
				agreed += d_theirs
				run.bump("points:pull")
		except CapReached:
			raise
		except Exception as e:
			run.error(f"points {csid} {uid}", e)
		if not run.dry_run:
			_keep(key, "Points", {"total": agreed}, (STUDENT, name), csid)


# ---------------------------------------------------------------- visits

def _notes(text):
	"""The visit's comment as both apps keep it ('-' and the importer's placeholders are no comment)."""
	t = (text or "").strip()
	for tail in (" (not reached)", " (لم يتم الوصول)", " (لم يتم الوصول إليه)"):
		if t.endswith(tail):
			t = t[: -len(tail)].strip()
	if t.startswith("Visit (type ") or t.startswith("زيارة (نوع"):
		t = ""
	return _txt(t)


def visit_from_sol(v):
	return {"type": int(v.get("visit_type_id") or 3), "when": str(v.get("visit_date_time") or "")[:16],
			"comment": _txt(v.get("comment")), "reached": bool(v.get("reached") in (True, 1, "1", "true"))}


def visit_from_doc(r):
	return {"type": VISIT_TYPE.get(r.contact_method, 3), "when": str(r.review_date or "")[:16], "comment": _notes(r.review_notes),
			"reached": bool(cint(r.reached))}


def sync_visits(run, csid, klass):
	rep = run.api("users_visits_report_detailed", entity_id=int(csid), entity_type=1, role_id=ROLE_STUDENT)
	theirs = {}
	for u in rep or []:
		if not run.wanted_user(u.get("id")):
			continue
		for v in u.get("visits") or []:
			theirs[int(v["id"])] = {**v, "user_id": u["id"]}
	fields = ["name", "student", "servant", "review_date", "contact_method", "review_notes", "reached", "sol_id", "modified"]
	ours = {}
	new_here = []
	for r in frappe.get_all("Follow-up Review", {"class": klass}, fields):
		uid = frappe.db.get_value(STUDENT, r.student, "sol_id")
		if not run.wanted_user(uid):
			continue
		if r.sol_id:
			ours[int(r.sol_id)] = r
		else:
			new_here.append((r, uid))
	known = {int(k.split(":")[1]) for k in frappe.get_all(STATE, {"kind": "Visit", "scope": str(csid)}, pluck="key")}
	new_here = _pair_visits(run, csid, theirs, ours, known, new_here)
	run.seen_visits = getattr(run, "seen_visits", set()) | set(theirs)
	for vid in sorted(set(theirs) | set(ours) | known):
		key = f"visit:{vid}"
		t, o = theirs.get(vid), ours.get(vid)
		if t and not o:  # moved to this class on Sons of Light (its visits went with the student): follow it here
			moved = frappe.db.get_value("Follow-up Review", {"sol_id": str(vid)}, fields, as_dict=True)
			if moved:
				if not run.dry_run:
					frappe.db.set_value("Follow-up Review", moved.name, "class", klass)
				run.bump("visit:moved_class")
				o = moved
		snap = _state(key)
		try:
			if t and o:
				push, pull, agreed = merge(visit_from_doc(o), visit_from_sol(t), snap,
										   lambda: get_datetime(o.modified) >= (_visit_time(run, t, csid) or datetime.min))
				if push:
					run.post("edit_visit", {"visit_id": str(vid), "visit_type_id": agreed["type"], "visit_date_time": agreed["when"] + ":00",
											"comment": agreed["comment"], "user_id": str(t["user_id"]), "entity_id": str(csid),
											**{k: str(v) for k, v in P.items()}, "entity_type": "1", "reached": agreed["reached"]})
					run.bump("visit:push")
				if pull:
					run.bump("visit:pull")
					for k in pull:
						run.bump(f"visit:pull_field:{k}")
				if pull and not run.dry_run:
					_visit_to_doc(o.name, pull)
				if not run.dry_run:
					_keep(key, "Visit", agreed, ("Follow-up Review", o.name), csid)
			elif t and not o:
				if snap is not None:  # it was here and was deleted here: delete it there
					run.post("delete_visit", {"visit_id": str(vid), "entity_id": str(csid), **{k: str(v) for k, v in P.items()}, "entity_type": "1"})
					run.bump("visit:delete_there")
					if not run.dry_run:
						_forget(key)
				else:
					name = _visit_here(run, t, csid, klass)
					if name and not run.dry_run:
						_keep(key, "Visit", visit_from_sol(t), ("Follow-up Review", name), csid)
			elif o and not t:
				if snap is not None:  # gone from this class there: deleted, or moved to another class — the full run decides
					run.pending_deletes = getattr(run, "pending_deletes", {})
					run.pending_deletes[vid] = o.name
				else:
					run.bump("visit:unmatched_here")
			elif snap is not None and not run.dry_run:
				_forget(key)
		except CapReached:
			raise
		except Exception as e:
			run.error(f"visit {vid}", e)
	for r, uid in new_here:
		try:
			v = visit_from_doc(r)
			st, out = run.post("create_visit", {"entity_id": str(csid), "entity_type": "1", **{k: str(x) for k, x in P.items()},
												"user_id": str(uid), "visit_type_id": v["type"], "visit_date_time": v["when"] + ":00",
												"comment": v["comment"], "role_id": ROLE_STUDENT, "activity_class_id": str(csid),
												"reached": v["reached"]})
			run.bump("visit:create_there")
			if not run.dry_run and isinstance(out, dict) and out.get("id"):
				frappe.db.set_value("Follow-up Review", r.name, "sol_id", str(out["id"]), update_modified=False)
				_keep(f"visit:{out['id']}", "Visit", v, ("Follow-up Review", r.name), csid)
		except CapReached:
			raise
		except Exception as e:
			run.error(f"visit there {r.name}", e)


def _visit_time(run, t, csid):
	"""When a Sons of Light visit was last edited (its class report has no such time; the student's visit list does),
	asked only for a visit edited on both sides."""
	if t.get("updated_at"):
		return _sol_time(t["updated_at"])
	k = ("visits", t["user_id"], str(csid))
	if k not in run.cache:
		run.cache[k] = {int(v["id"]): v for v in run.api("user_visits_details", user_id=int(t["user_id"]), entity_id=int(csid),
														 entity_type=1) or []}
	return _sol_time((run.cache[k].get(int(t["id"])) or {}).get("updated_at"))


def _pair_visits(run, csid, theirs, ours, known, new_here):
	"""A visit new here and one new on Sons of Light, of the same student on the same day: one visit two servants
	entered (asked for on 2026-11-18), linked instead of each made again on the other side. Its fields are Sons of
	Light's, its comment both servants' words (one of them when they are the same); the joined comment goes back there.
	Returns the visits here still to be made there."""
	taken = set(ours) | known
	left = []
	for r, uid in new_here:
		day = str(r.review_date)[:10]
		match = next((vid for vid, t in sorted(theirs.items()) if vid not in taken and str(t["user_id"]) == str(uid)
					  and str(t.get("visit_date_time") or "")[:10] == day), None)
		if not match:
			left.append((r, uid))
			continue
		taken.add(match)
		t = theirs[match]
		run.bump("visit:linked")
		if run.dry_run:
			continue
		mine, other = _notes(r.review_notes), _notes(t.get("comment"))
		comment = other if (not mine or _txt(mine) == _txt(other)) else mine if not other else f"{other} — {mine}"
		frappe.db.set_value("Follow-up Review", r.name, "sol_id", str(match), update_modified=False)
		with pulling():
			_visit_to_doc(r.name, {**{k: v for k, v in visit_from_sol(t).items() if k != "comment"}, "comment": comment})
		# agreed = Sons of Light's as it is: the joined comment is then a change here, which the merge sends there
		_keep(f"visit:{match}", "Visit", visit_from_sol(t), ("Follow-up Review", r.name), csid)
		ours[match] = frappe.db.get_value("Follow-up Review", r.name, ["name", "student", "servant", "review_date", "contact_method",
																		 "review_notes", "reached", "sol_id", "modified"], as_dict=True)
	return left


def _visit_to_doc(name, pull):
	vals = {}
	if "type" in pull:
		vals["contact_method"] = CONTACT_OF.get(pull["type"], "WhatsApp")
	if "when" in pull:
		vals["review_date"] = pull["when"] + ":00"
	if "comment" in pull:
		vals["review_notes"] = pull["comment"] or "-"
	if "reached" in pull:
		vals["reached"] = 1 if pull["reached"] else 0
	frappe.db.set_value("Follow-up Review", name, vals)


def _visit_here(run, v, csid, klass):
	from coptic_sunday_school.utils import period_start
	stu = run.by_sol(STUDENT, v["user_id"])
	srv = run.by_sol(SERVANT, (v.get("servant") or {}).get("id") or v.get("created_by"))
	if not stu or not srv:
		run.bump("visit:skipped_unknown_person")
		return None
	run.bump("visit:create_here")
	if run.dry_run:
		return None
	x = visit_from_sol(v)
	when = x["when"] + ":00"
	doc = frappe.get_doc({"doctype": "Follow-up Review", "sol_id": str(v["id"]), "student": stu, "class": klass, "servant": srv,
						  "review_date": when, "contact_method": CONTACT_OF.get(x["type"], "WhatsApp"), "reached": 1 if x["reached"] else 0,
						  "review_notes": x["comment"] or "-", "period_start": period_start(when, klass)})
	doc.flags.ignore_permissions = doc.flags.ignore_mandatory = doc.flags.ignore_validate = True
	with pulling():
		doc.insert()
	return doc.name


# ---------------------------------------------------------------- attendance

def sync_attendance(run, csid, klass):
	"""The class's meetings of the last ATT_DAYS: each person's mark (came / did not), merged per person."""
	start = str(add_days(getdate(sol_now()[:10]), -ATT_DAYS))
	meetings = [m for m in _latest_meeting(run, csid) if m["start_time"][:10] >= start]
	if not meetings:
		return
	theirs = {}  # meeting start "YYYY-MM-DD HH:MM" -> {"s:uid"/"v:uid": bool}
	for role, tag in ((ROLE_STUDENT, "s"), (ROLE_SERVANT, "v")):
		rep = run.api("users_attendance_report_detailed", entity_id=int(csid), entity_type=1, role_id=role,
					  start_date=start, end_date=sol_now()[:10] + " 23:59:59")
		times = rep.get("meetings") or []
		for u in rep.get("users") or []:
			if not run.wanted_user(u.get("id")):
				continue
			for i, mark in enumerate(u.get("attendance") or []):
				if i < len(times) and mark not in ("", None):
					theirs.setdefault(str(times[i])[:16], {})[f"{tag}:{u['id']}"] = mark != "X"
	for m in meetings:
		when = m["start_time"][:16]
		key = f"attendance:{m['id']}"
		try:
			_sync_meeting(run, csid, klass, m, theirs.get(when, {}), key)
		except CapReached:
			raise
		except Exception as e:
			run.error(f"attendance {csid} {when}", e)


def _meeting_here(klass, day):
	names = frappe.get_all("Sunday School Meeting", {"class": klass, "meeting_date": day}, pluck="name", order_by="start_time asc")
	return frappe.get_doc("Sunday School Meeting", names[0]) if names else None


def _marks_here(run, mt):
	out = {}
	if not mt:
		return out
	for tag, table, field, dt in (("s", "students", "student", STUDENT), ("v", "servants", "servant", SERVANT)):
		for r in mt.get(table) or []:
			sid = frappe.db.get_value(dt, r.get(field), "sol_id")
			if sid and run.wanted_user(sid) and r.status:
				out[f"{tag}:{int(sid)}"] = r.status in ("Present", "Late")
	return out


def _sync_meeting(run, csid, klass, m, theirs, key):
	day = m["start_time"][:10]
	mt = _meeting_here(klass, day)
	if mt and mt.status != "Submitted":
		run.bump("attendance:draft_here_waits")  # a servant is taking it here right now: leave it until he submits
		return
	ours, snap = _marks_here(run, mt), _state(key)
	push, pull, agreed = merge_marks(ours, theirs, snap,
									 lambda: bool(mt) and get_datetime(mt.modified) >= (_sol_time(m.get("updated_at")) or datetime.min))
	if push:
		users = [{"id": int(k[2:]), "meeting_id": m["id"], "role_id": ROLE_STUDENT if k[0] == "s" else ROLE_SERVANT,
				  "is_attended": v, "entry_time": m["start_time"][:19] if v else None} for k, v in sorted(push.items())]
		run.post("take_users_attendance", {"entity_id": str(csid), "entity_type": "1", **{k: str(v) for k, v in P.items()}, "users": users})
		run.bump("attendance:push", len(users))
	if pull:
		run.bump("attendance:pull", len(pull))
		if not run.dry_run:
			_marks_to_doc(run, klass, m, mt, pull)
	if not run.dry_run and (ours or theirs):
		mt = mt or _meeting_here(klass, day)
		_keep(key, "Attendance", agreed, ("Sunday School Meeting", mt.name) if mt else None, csid)


def _marks_to_doc(run, klass, m, mt, pull):
	with pulling():
		if not mt:
			mt = frappe.get_doc({"doctype": "Sunday School Meeting", "class": klass, "meeting_date": m["start_time"][:10],
								 "start_time": m["start_time"][11:19], "status": "Submitted", "sol_id": f"{m['id']}"})
		for k, came in pull.items():
			tag, uid = k.split(":")
			dt, table, field = (STUDENT, "students", "student") if tag == "s" else (SERVANT, "servants", "servant")
			who = run.by_sol(dt, uid)
			if not who:
				continue
			row = next((r for r in mt.get(table) or [] if r.get(field) == who), None)
			status = "Present" if came else "Absent"
			if row:
				if (row.status in ("Present", "Late")) != came:
					row.status = status
			else:
				mt.append(table, {field: who, "status": status})
		mt.flags.ignore_permissions = mt.flags.ignore_mandatory = mt.flags.ignore_validate = True
		mt.flags.attendance_points_done = True  # Sons of Light gives no attendance points; their points arrive as points
		mt.save() if not mt.is_new() else mt.insert()


# ================================================================ the whole run

def _people_there(run, role):
	"""The whole church roster of a role: {uid: [rows, one per class]}. None when a page failed (a gap must never read
	as people who left)."""
	from coptic_sunday_school.sol_import import _iter_users
	out = {}
	for u in _iter_users(run, role):
		if not run.wanted_user(u["id"]):
			continue
		# only the synced service's classes (and its service role); someone in none of them isn't synced here
		if role in (ROLE_STUDENT, ROLE_SERVANT) and not (u.get("class_id") and run.in_scope(u["class_id"])):
			continue
		if role in ROLE_SCOPE and not run.role_in_scope(f"{role}:{u.get('entity_id')}"):
			continue
		out.setdefault(int(u["id"]), []).append(u)
	if run.counts.get(f"role{role}:page_error"):
		run.error(f"roster {role}", "a page of the roster could not be read; this part waits for the next run")
		return None
	return out


def _class_list(run, role, csid):
	"""Everyone of a role in one Sons of Light class (paged by offset until nothing new)."""
	k = ("list", role, str(csid))
	if k not in run.cache:
		rows, seen, index = [], set(), 0
		while True:
			r = run.api("get_users", entity_id=int(csid), entity_type=1, role_id=role, includeAddress="true", include_tags="false",
						removeObjects="false", index=index)
			fresh = [u for u in r.get("users") or [] if u["id"] not in seen]
			if not fresh:
				break
			seen |= {u["id"] for u in fresh}
			rows += fresh
			index += len(fresh)
		run.cache[k] = rows
	return run.cache[k]


def _people_targeted(run, role):
	"""Only the asked people: their classes here, the ones last agreed and the asked classes are read there."""
	dt = PERSON_DT[role]
	out = []
	for uid in sorted(run.only_users):
		name = run.by_sol(dt, uid)
		checked = (_class_sids(dt, name) if name else set()) | set(_state(f"classes:{role}:{uid}") or []) | (run.only_classes or set())
		checked = {str(c) for c in checked if run.in_scope(c)}
		rows = [u for c in sorted(checked) for u in _class_list(run, role, c) if int(u["id"]) == uid]
		if not name and not rows:
			continue
		profile = None
		if name and not rows:
			try:
				profile = _details(run, uid)
			except sol.SonsOfLightError as e:
				run.error(f"profile {uid}", e)
		out.append((uid, rows, name, profile, checked))
	return out


LOCK = "sons_of_light_sync_lock"


def _lock(blocking=True, wait=600):
	"""One sync at a time across all workers (a save's push and the 10-minute run): two at once would each send the
	same points / marks. A held lock expires after an hour, so a crashed job can't keep it. None: not had."""
	lock = frappe.cache.lock(frappe.cache.make_key(LOCK), timeout=3600)
	return lock if lock.acquire(blocking=blocking, blocking_timeout=wait if blocking else None) else None


@contextmanager
def _one_at_a_time(wait):
	"""The sync lock for this job (a no-op inside a job that has it already). Yields False when it wasn't had."""
	if frappe.flags.sol_locked:
		yield True
		return
	lock = _lock(wait=wait)
	if not lock:
		yield False
		return
	frappe.flags.sol_locked = True
	try:
		yield True
	finally:
		frappe.flags.sol_locked = False
		try:
			lock.release()
		except Exception:
			pass  # expired meanwhile


def run(dry_run=False, only_users=None, only_classes=None, parts=("people", "roles", "classes")):
	"""One sync (see _run); a run that writes waits for any other to finish first."""
	if dry_run:
		return _run(dry_run, only_users, only_classes, parts)
	full = not only_users and not only_classes
	with _one_at_a_time(wait=300 if full else 540) as had:
		if not had:  # another sync kept it all this time: its changes are in, the next run does this one's
			return {"dry_run": False, "sent": 0, "counts": {"skipped:another_sync_running": 1}, "errors": []}
		return _run(dry_run, only_users, only_classes, parts)


def _run(dry_run=False, only_users=None, only_classes=None, parts=("people", "roles", "classes")):
	"""One sync. dry_run: decides everything, writes nothing anywhere, returns the counts. only_users / only_classes:
	just those (a record saved here, and the tests)."""
	r = Run(dry_run, only_users, only_classes)
	full = r.only_users is None and r.only_classes is None
	try:
		if "people" in parts and (full or r.only_users):
			for role in (ROLE_STUDENT, ROLE_SERVANT):
				dt = PERSON_DT[role]
				if r.only_users:
					for uid, rows, name, profile, checked in _people_targeted(r, role):
						sync_person(r, role, uid, rows, name, profile, checked)
						if not dry_run:
							frappe.db.commit()
					continue
				there = _people_there(r, role)
				if there is None:
					continue
				here = {int(s): n for s, n in frappe.get_all(dt, {"sol_id": ["is", "set"]}, ["sol_id", "name"], as_list=True)}
				for uid in sorted(set(there) | set(here)):
					rows, checked = there.get(uid, []), None
					if not rows and here.get(uid):
						# in no class there now (off the whole roster): the classes last agreed are read, so leaving
						# his last class there takes him out of it here too
						checked = {str(c) for c in _state(f"classes:{role}:{uid}") or []}
						try:
							rows = [u for c in sorted(checked) for u in _class_list(r, role, c) if int(u["id"]) == uid]
						except sol.SonsOfLightError as e:
							r.error(f"classes of {uid}", e)
							continue
					sync_person(r, role, uid, rows, here.get(uid), None, checked)
					if not dry_run:
						frappe.db.commit()
				for name in frappe.get_all(dt, {"sol_id": ["is", "not set"], "status": "Active"}, pluck="name"):
					sync_person(r, role, None, [], name)
					if not dry_run:
						frappe.db.commit()
		if "roles" in parts and (full or r.only_users):
			rosters, broken = {}, False
			for role in (ROLE_SUPERVISOR, ROLE_ADMIN, ROLE_PRIEST):
				people = _people_there(r, role)
				if people is None:
					broken = True
					break
				for uid, rows in people.items():
					for u in rows:
						rosters.setdefault(uid, set()).add(f"{role}:{u.get('entity_id')}")
			if not broken:
				known = {int(k.split(":")[1]) for k in frappe.get_all(STATE, {"kind": "Roles"}, pluck="key")}
				here = {int(s): n for s, n in frappe.get_all(SERVANT, {"sol_id": ["is", "set"]}, ["sol_id", "name"], as_list=True)}
				with_role = {int(s) for s in frappe.db.sql_list("""select s.sol_id from `tabServant Assignment` a join `tabSunday School Servant` s
					on s.name = a.servant where a.status = 'Active' and a.assignment_role in ('Service Supervisor', 'Church Admin', 'Priest')
					and ifnull(s.sol_id, '') != ''""")}
				for uid in sorted(set(rosters) | known | with_role | set(here)):  # everyone gets a first snapshot
					if r.wanted_user(uid) and here.get(uid):
						sync_roles(r, uid, rosters.get(uid, set()), here[uid])
						if not dry_run:
							frappe.db.commit()
		if "classes" in parts:
			for c in frappe.get_all("Sunday School Class", {"sol_id": ["is", "set"]}, ["name", "sol_id"]):
				if not r.wanted_class(c.sol_id) or not r.extras_in_scope(c.sol_id):
					continue
				for part in (sync_attendance, sync_points, sync_visits):
					try:
						part(r, c.sol_id, c.name)
					except CapReached:
						raise
					except Exception as e:
						r.error(f"{part.__name__} {c.sol_id}", e)
					if not dry_run:
						frappe.db.commit()
			_visit_deletes(r, full)
	except CapReached as e:
		r.error("stopped", f"Max changes per run ({r.cap}) reached at {e}; the rest waits for the next run")
	result = {"dry_run": bool(dry_run), "sent": r.writes, "counts": r.counts, "errors": r.errors}
	if not dry_run and full:
		from coptic_sunday_school.frappe_grants import sync_everyone
		sync_everyone()
		sol._log(r.doc, "Failed" if r.errors else "OK", json.dumps(result, ensure_ascii=False, indent=1)[:140000])
		frappe.db.commit()
	return result


def _visit_deletes(r, full):
	"""A visit gone from its class on Sons of Light is deleted here only once every class was read in this run and it is
	nowhere (else it moved class with its student)."""
	pending = getattr(r, "pending_deletes", {})
	if not pending:
		return
	if not full and not r.only_users:
		r.bump("visit:delete_waits_full_run", len(pending))
		return
	for vid, name in pending.items():
		if vid in getattr(r, "seen_visits", set()):
			continue
		if not full:  # a test or a single student's run: ask Sons of Light about this one visit's student
			uid = frappe.db.get_value(STUDENT, frappe.db.get_value("Follow-up Review", name, "student"), "sol_id")
			klass = frappe.db.get_value("Follow-up Review", name, "class")
			csid = frappe.db.get_value("Sunday School Class", klass, "sol_id")
			still = r.api("user_visits_details", user_id=int(uid), entity_id=int(csid), entity_type=1)  # all his visits
			if any(int(v["id"]) == vid for v in still or []):
				continue
		r.bump("visit:delete_here")
		if not r.dry_run:
			with pulling():
				frappe.delete_doc("Follow-up Review", name, ignore_permissions=True, force=True)
			_forget(f"visit:{vid}")
	frappe.db.commit() if not r.dry_run else None


# ================================================================ when it runs

def _two_way():
	s = frappe.get_cached_doc(sol.SETTINGS)
	return bool(s.enabled) and s.sync_direction == sol.TWO_WAY


def scheduled():
	"""hooks scheduler, every 10 minutes."""
	if _two_way():
		frappe.enqueue("coptic_sunday_school.sol_sync.run", queue="long", timeout=3000, job_id="sol_sync_run", deduplicate=True)


@frappe.whitelist()
def run_now(dry_run=1):
	frappe.only_for(("System Manager", "SS Administrator"))
	if cint(dry_run):
		return run(dry_run=True)
	frappe.enqueue("coptic_sunday_school.sol_sync.run", queue="long", timeout=3000, job_id="sol_sync_run", deduplicate=True)
	return "queued"


SYNCED = {STUDENT, SERVANT, "Student Enrollment", "Servant Assignment", "Sunday School Meeting", "Points Transaction", "Follow-up Review"}


def push_soon(doc, method=None):
	"""doc_events: a record saved or deleted in Coptic Data reaches Sons of Light within a minute, not at the next run."""
	if frappe.flags.sol_pulling or frappe.flags.in_import or frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_test:
		return
	if doc.doctype not in SYNCED or not _two_way():
		return
	if method == "on_trash" and doc.doctype in (STUDENT, SERVANT):
		return  # person_deleted takes him out there; a push now would only bring him back
	scope = _scope_of(doc)
	if not scope:
		return
	frappe.enqueue("coptic_sunday_school.sol_sync.push_scope", queue="short", timeout=1500, enqueue_after_commit=True,
				   job_id=f"sol_push:{json.dumps(scope, sort_keys=True)}", deduplicate=True, **scope)


def instead_of_delete(doc):
	"""The profile's on_trash, right after who-may-delete and before anything of his is removed: with a Deleted
	accounts class set, deleting moves him there (move_to_deleted) and the delete is stopped; one in that class only is
	deleted for good (person_deleted then takes him out there)."""
	gone = frappe.db.get_single_value(sol.SETTINGS, "deleted_class")
	real = (frappe.flags.in_test or frappe.flags.in_import or frappe.flags.in_migrate or frappe.flags.in_install
			or frappe.flags.get("ss_deleting_user") or frappe.flags.sol_really_delete)
	if gone and not real and not _only_in(doc, gone):
		# the delete is stopped (everything in it is undone), so the move runs on its own, right after
		frappe.enqueue("coptic_sunday_school.sol_sync.move_to_deleted", queue="short", doctype=doc.doctype, name=doc.name, klass=gone)
		frappe.throw(_("{0} was moved to {1} instead of being deleted, here and on Sons of Light. Delete him again from that "
					   "class to delete him for good.").format(doc.full_name, frappe.db.get_value("Sunday School Class", gone, "class_name")),
					 title=_("Moved to deleted accounts"))


def person_deleted(doc, method=None):
	"""Profile on_trash (asked for on 2026-11-19: a deleted student's sync records blocked his delete). Sons of Light
	can't delete an account, so deleting him here takes him out of every class he has there (with his points there), or
	the next run would find him in a class and make him again here; his sync records go with him."""
	if doc.doctype not in (STUDENT, SERVANT):
		return
	sid = doc.get("sol_id")
	role = ROLE_STUDENT if doc.doctype == STUDENT else ROLE_SERVANT
	classes = sorted(set(_state(f"classes:{role}:{sid}") or []) | _class_sids(doc.doctype, doc.name)) if sid else []
	frappe.db.delete(STATE, {"ref_doctype": doc.doctype, "ref_name": doc.name})
	if sid:
		frappe.db.delete(STATE, {"key": ["in", [f"person:{role}:{sid}", f"classes:{role}:{sid}", f"roles:{sid}"]]})
		_keep(f"deleted:{role}:{sid}", "Person", {"deleted": str(now_datetime())})  # not made again here meanwhile (_create_here)
	if sid and classes and _two_way() and not frappe.flags.sol_pulling:
		frappe.enqueue("coptic_sunday_school.sol_sync.take_out_there", queue="short", timeout=1500, enqueue_after_commit=True,
					   uid=int(sid), role=role, classes=classes)


def _only_in(doc, klass):
	"""He is in the deleted accounts class and in no other class (a delete then deletes him for good)."""
	if doc.doctype == STUDENT:
		rows = frappe.get_all("Student Enrollment", {"student": doc.name, "status": "Active", "level": "Class"}, pluck="class")
	else:
		rows = frappe.get_all("Servant Assignment", {"servant": doc.name, "status": "Active", "scope_type": "Class"}, pluck="scope_name")
	return set(rows) == {klass}


def move_to_deleted(doctype, name, klass):
	"""Job queued by a delete (person_deleted): him to the deleted accounts class (asked for on 2026-11-19): everything
	he is in ends, and he is in that class only, here and, by the sync, on Sons of Light."""
	if not frappe.db.exists(doctype, name):
		return
	_to_deleted_class(frappe.get_doc(doctype, name), klass)
	frappe.db.commit()


def _to_deleted_class(doc, klass):
	if _only_in(doc, klass):
		return
	today_ = today()
	if doc.doctype == STUDENT:
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import finish_enrollment, join_class
		active = frappe.get_all("Student Enrollment", {"student": doc.name, "status": "Active"}, ["name", "level", "class"])
		for r in active:
			finish_enrollment(frappe.get_doc("Student Enrollment", r.name), "Transferred", "Deleted")
		join_class(doc.name, klass, today_)
	else:
		from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import _assign, finish_assignment
		active = frappe.get_all("Servant Assignment", {"servant": doc.name, "status": "Active"}, ["name", "scope_type", "scope_name"])
		for r in active:
			finish_assignment(frappe.get_doc("Servant Assignment", r.name), "Completed", "Deleted", True)
		_assign(doc.name, "Class Servant", klass, True)


def take_out_there(uid, role, classes):
	"""A person deleted here: out of each of his Sons of Light classes."""
	with _one_at_a_time(wait=540) as had:
		if not had:
			return
		r = Run()
		for c in classes:
			_send(r, "unassign_user_from_entity", {"entity_id": str(c), **{k: str(v) for k, v in P.items()}, "entity_type": "1",
												   "role_id": role, "user_id": int(uid), "delete_points": True}, f"take out {uid} {c}")
		if r.errors:
			frappe.log_error("Sons of Light: a deleted person is still in a class there", "\n".join(r.errors))


def _scope_of(doc):
	"""Which people / classes a saved record touches."""
	dt = doc.doctype
	if dt in (STUDENT, SERVANT):
		return {"users": [doc.sol_id] if doc.get("sol_id") else [], "names": [] if doc.get("sol_id") else [[dt, doc.name]]}
	person = doc.get("student") or doc.get("servant")
	pdt = STUDENT if doc.get("student") else SERVANT
	sid = frappe.db.get_value(pdt, person, "sol_id") if person else None
	klass = doc.get("class") or (doc.get("scope_name") if doc.get("scope_type") == "Class" else None)
	csid = frappe.db.get_value("Sunday School Class", klass, "sol_id") if klass else None
	if dt == "Sunday School Meeting":
		return {"classes": [csid]} if csid else None
	if person and not sid:
		return {"names": [[pdt, person]]}
	if dt in ("Points Transaction", "Follow-up Review"):
		return {"classes": [csid], "users": [sid]} if csid and sid else None
	return {"users": [sid]} if sid else None


def push_scope(users=None, classes=None, names=None):
	if not _two_way():
		return
	with _one_at_a_time(wait=540) as had:
		if had:
			_push_scope(users, classes, names)


def _push_scope(users=None, classes=None, names=None):
	users = [u for u in users or [] if u]
	if names:  # new in Coptic Data: give them a Sons of Light account
		r = Run()
		for dt, name in names:
			role = ROLE_STUDENT if dt == STUDENT else ROLE_SERVANT
			try:
				sync_person(r, role, frappe.db.get_value(dt, name, "sol_id") or None, [], name)
			except CapReached:
				pass
		frappe.db.commit()
	if users or classes:
		parts = ("people", "roles") if not classes else ("people", "roles", "classes") if users else ("classes",)
		run(only_users=users or None, only_classes=classes or None, parts=parts)
		frappe.db.commit()


def setup_deleted_class(service, sol_class="17376", sol_grade="10324"):
	"""Once per site (bench execute): the deleted accounts grade and class here, linked to Sons of Light's (made there on
	2026-11-19: grade 10324, class 17376 in خدمه ابتدائي بنين), and set as the Deleted accounts class."""
	grade = frappe.db.get_value("Grade", {"sol_id": sol_grade}, "name")
	if not grade:
		grade = frappe.get_doc({"doctype": "Grade", "sequence": 2000000 + int(sol_grade), "stage": "Deleted", "sol_id": sol_grade,
								"grade_name_ar": "الحسابات المحذوفة", "grade_name_en": "Deleted accounts"}).insert(ignore_permissions=True).name
	klass = frappe.db.get_value("Sunday School Class", {"sol_id": sol_class}, "name")
	if not klass:
		klass = frappe.get_doc({"doctype": "Sunday School Class", "class_name": "الحسابات المحذوفة", "service": service, "grade": grade,
								"sol_id": sol_class, "is_active": 1}).insert(ignore_permissions=True).name
	frappe.db.set_single_value(sol.SETTINGS, "deleted_class", klass)
	frappe.db.commit()
	return {"grade": grade, "class": klass}
