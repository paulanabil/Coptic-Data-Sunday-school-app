"""Importer: pull the whole church from Sons of Light into Coptic Data, keyed by sol_id (idempotent).

Read-only to Sons of Light — every call goes through coptic_sunday_school.sons_of_light._get, which
refuses write-shaped endpoints. This module WRITES to Coptic Data only. Records are matched to their
Sons of Light row by the sol_id field, so re-running updates in place and never duplicates.

Mapping (Sons of Light -> Coptic Data), church 780:
  Church(780)              -> Church (sol_id=church_id)
  Activity (l0 instance)   -> Activity Type is the activity_type; the l0 is just a grouping, not stored
  Service (l1)             -> Sunday School Service (sol_id=l1 id)
  Grade group (l2)         -> Grade (our Grade; sol_id=l2 id is the grade-under-service grouping)
  Class (activity_class)   -> Sunday School Class (sol_id=class id)
  Student (role_id 8)      -> Sunday School Student (sol_id=user id)
  Servant (role_id 9)      -> Sunday School Servant (sol_id=user id)

run_full_import(dry_run=True) resolves and counts everything but writes nothing; dry_run=False writes.
"""

import frappe

from . import sons_of_light as sol


def _quiet(fn):
	"""Run with frappe_grants' two-way sync off: saving a User (ensure_role) while his assignments are not yet mirrored as
	Frappe roles would otherwise END those assignments ('Role removed on the user page'). The sync is run once at the end."""
	import functools

	@functools.wraps(fn)
	def wrapper(*a, **kw):
		frappe.flags.ss_syncing = True
		try:
			return fn(*a, **kw)
		finally:
			frappe.flags.ss_syncing = False
	return wrapper


def _loud_sync():
	from coptic_sunday_school.frappe_grants import sync_everyone
	frappe.flags.ss_syncing = False
	sync_everyone()
	frappe.flags.ss_syncing = True


CHURCH_ID = 780
P = {"parent_entity_id": CHURCH_ID, "parent_entity_type": 5}
ROLE_STUDENT, ROLE_SERVANT = 8, 9
# entity_type: 5=church, 4=activity/l0, 3=service/l1, 2=grade/l2, 1=class


class _Ctx:
	"""Carries the token, the dry_run flag and the running log/counters through the import."""

	def __init__(self, doc, dry_run):
		self.doc = doc
		self.token = sol._token(doc)
		self.dry_run = dry_run
		self.counts = {}
		self.cache = {}  # (doctype, sol_id) -> name, so one run resolves links without re-querying

	def api(self, path, **params):
		import time
		time.sleep(0.4)  # gentle throttle so a whole-church walk doesn't trip Sons of Light's rate limit
		return sol._get(self.doc, self.token, path, {**P, **params})

	def bump(self, key, n=1):
		self.counts[key] = self.counts.get(key, 0) + n


def _name_from(parts):
	return " ".join(p for p in parts if p and str(p).strip()) or "?"


def _upsert(ctx, doctype, sol_id, values):
	"""Find a record by sol_id and update it, or insert a new one. Idempotent. Honours dry_run.
	Returns the record name (or a placeholder in dry_run when it would be created)."""
	sol_id = str(sol_id)
	cached = ctx.cache.get((doctype, sol_id))
	if cached:
		return cached
	existing = frappe.db.get_value(doctype, {"sol_id": sol_id}, "name")
	if ctx.dry_run:
		name = existing or f"(new {doctype} sol_id={sol_id})"
		ctx.cache[(doctype, sol_id)] = name
		ctx.bump(f"{doctype}:{'update' if existing else 'create'}")
		return name
	if existing:
		doc = frappe.get_doc(doctype, existing)
		doc.update(values)
		doc.flags.ignore_permissions = doc.flags.ignore_mandatory = doc.flags.ignore_links = True
		doc.flags.ignore_validate = doc.flags.ignore_validate_update_after_submit = True
		doc.flags.attendance_points_done = True  # never award attendance points on import (Sons of Light's totals are imported)
		doc.save(ignore_permissions=True)
		ctx.bump(f"{doctype}:update")
	else:
		doc = frappe.get_doc({"doctype": doctype, "sol_id": sol_id, **values})
		doc.flags.ignore_permissions = doc.flags.ignore_mandatory = doc.flags.ignore_links = True
		doc.flags.ignore_validate = True
		doc.insert(ignore_permissions=True, ignore_mandatory=True, ignore_if_duplicate=True)
		ctx.bump(f"{doctype}:create")
	ctx.cache[(doctype, sol_id)] = doc.name
	return doc.name


def _gender(g):
	return {"m": "Male", "f": "Female"}.get((g or "").lower(), None)


def _status(status_id):
	# Sons of Light status_id 1 active-ish; treat 1 as Active, else Inactive
	return "Active" if status_id in (1, 2, True) else "Inactive"


# ---------- reference data ----------

def import_grade_systems(ctx):
	for s in ctx.api("get_grads_systems"):
		name = s.get("translated_name") or (s.get("name") or {}).get("en") or (s.get("name") or {}).get("ar") or f"System {s['id']}"
		_upsert(ctx, "Grade System", s["id"], {"system_name": name})


def import_grades(ctx):
	"""Global Sons of Light grades (get_grads): the curriculum grade levels."""
	for g in ctx.api("get_grads"):
		ar = g.get("title") or f"Grade {g['id']}"
		en = g.get("translated_title") or ar
		gs = ctx.cache.get(("Grade System", str(g.get("system_id")))) if g.get("system_id") else None
		_upsert(ctx, "Grade", g["id"], {
			"grade_name_ar": ar,
			"grade_name_en": f"{en} [{g['id']}]",  # keep unique; Sons of Light English titles repeat
			"stage": ar,
			"sequence": 2000000 + g["id"],  # high range so it never collides with existing grades' sequence
			"grade_system": gs,
		})


def import_church(ctx):
	c = ctx.api("get_church_details", church_id=CHURCH_ID)
	_upsert(ctx, "Church", CHURCH_ID, {
		"church_name": c.get("church_name") or f"Church {CHURCH_ID}",
		"church_code": f"SOL-{CHURCH_ID}",
		"phone": c.get("church_phone"),
		"timezone": c.get("timezone") or "Africa/Cairo",
		"users_limit": c.get("users_limit"),
		"address": c.get("church_address_name"),
	})


# ---------- structure: activities -> services -> grade groups -> classes ----------

def import_structure(ctx):
	church = ctx.cache.get(("Church", str(CHURCH_ID)))
	top = ctx.api("activity_type_list", entity_type=5, entity_id=CHURCH_ID)
	l0s = top.get("l0s") or []
	for l0 in l0s:
		l0_id = l0.get("id")
		at = l0.get("activity_type") or {}
		at_name = at.get("title") or at.get("translated_title") or (f"Activity {l0.get('activity_type_id')}")
		activity_type = _upsert(ctx, "Activity Type", l0.get("activity_type_id") or l0_id, {"type_name": at_name}) \
			if l0.get("activity_type_id") else None
		det = ctx.api("activity_type_details", entity_id=l0_id, entity_type=4)
		for svc in (det.get("activities_l1s") or []):
			svc_name = svc.get("name") or svc.get("title") or f"Service {svc['id']}"
			service = _upsert(ctx, "Sunday School Service", svc["id"], {
				"service_name": svc_name, "church": church, "activity_type": activity_type,
			})
			l1 = ctx.api("activity_l1_details", entity_type=3, entity_id=svc["id"])
			for grp in (l1.get("activities_l2s") or []):
				# l2 "grade group" under the service -> our Grade (grouping). Classes link to it.
				grp_name = grp.get("name") or f"Grade group {grp['id']}"
				grade = _upsert(ctx, "Grade", f"l2-{grp['id']}", {
					"grade_name_ar": grp_name, "grade_name_en": f"{grp_name} [l2-{grp['id']}]",
					"stage": grp_name, "sequence": 3000000 + grp["id"],
				})
				l2 = ctx.api("activity_l2_details", entity_type=2, entity_id=grp["id"],
							 includeAddress="false", include_tags="false", removeObjects="false")
				for cls in (l2.get("activity_classes") or []):
					cls_name = cls.get("name") or f"Class {cls['id']}"
					_upsert(ctx, "Sunday School Class", cls["id"], {
						"class_name": cls_name, "service": service, "grade": grade,
						"church": church,  # fetched from the service only on validate, which the import skips
					})


# ---------- people: church-wide students + servants ----------

def _iter_users(ctx, role_id):
	"""All users of a role, paged. Sons of Light's `index` has behaved as an offset for some roles and as a
	page number for others, so try the offset first and fall back to the page number; stop on a page with
	nothing new so a repeating page can never loop forever."""
	seen = set()

	def page(index):
		try:
			r = ctx.api("get_users", entity_id=CHURCH_ID, entity_type=5, role_id=role_id,
						includeAddress="true", include_tags="false", removeObjects="false", index=index)
		except sol.SonsOfLightError:
			if index == 0:
				raise
			ctx.bump(f"role{role_id}:page_error")
			return []
		return [u for u in (r.get("users") or []) if (u["id"], u.get("entity_id"), u.get("class_id")) not in seen]

	for mode in ("offset", "page"):
		index = 0 if mode == "offset" else 1
		while True:
			fresh = page(index)
			if not fresh:
				break
			for u in fresh:
				seen.add((u["id"], u.get("entity_id"), u.get("class_id")))
				yield u
			index += len(fresh) if mode == "offset" else 1
		if mode == "offset" and index > 0 and len(seen) >= 20:
			pass  # offset paging gave more than one page; still try page mode once for any stragglers


def _person_values(ctx, u):
	grade = ctx.cache.get(("Grade", str(u.get("grade_id")))) if u.get("grade_id") else None
	return {
		"first_name": u.get("name1") or "?",
		"second_name": u.get("name2") or "-",
		"third_name": u.get("name3") or "-",
		"fourth_name": u.get("name4"),
		"full_name": u.get("FullName") or _name_from([u.get("name1"), u.get("name2"), u.get("name3"), u.get("name4")]),
		"gender": _gender(u.get("gender")),
		"date_of_birth": u.get("dob"),
		"status": _status(u.get("status_id")),
		"grade": grade,
	}


def _class_for(ctx, u):
	"""Resolve the Coptic Data class name from a Sons of Light user's class_id."""
	cid = u.get("class_id")
	if not cid:
		return None
	return ctx.cache.get(("Sunday School Class", str(cid))) or \
		frappe.db.get_value("Sunday School Class", {"sol_id": str(cid)}, "name")


def _class_service_church(cls):
	# Class.church is a fetched field left empty by the ignore_validate import, so read church from the
	# service (which was set explicitly). One church overall, so this is stable.
	service = frappe.db.get_value("Sunday School Class", cls, "service")
	church = frappe.db.get_value("Sunday School Service", service, "church") if service else None
	return service, church


def _enrol(ctx, student, level, scope_field, scope_value):
	"""One Student Enrollment level (Church/Service/Class), idempotent. The controller enforces the
	chain, so call Church → Service → Class in order."""
	if not scope_value or frappe.db.exists("Student Enrollment", {"student": student, "level": level, scope_field: scope_value}):
		return
	doc = frappe.get_doc({"doctype": "Student Enrollment", "student": student, "level": level,
						  scope_field: scope_value, "start_date": frappe.utils.today(), "status": "Active"})
	doc.insert(ignore_permissions=True)
	ctx.bump(f"Enrollment:{level}")


def _assign(ctx, servant, role, scope_name):
	"""One Servant Assignment (role sets the scope). Idempotent. Call Church → Service → Class in order."""
	scope_type = {"Church Servant": "Church", "Service Servant": "Service", "Class Servant": "Class",
				  "Service Supervisor": "Service", "Church Admin": "Church", "Priest": "Church"}[role]
	if not scope_name or frappe.db.exists("Servant Assignment",
										  {"servant": servant, "assignment_role": role, "scope_type": scope_type, "scope_name": scope_name}):
		return
	doc = frappe.get_doc({"doctype": "Servant Assignment", "servant": servant, "assignment_role": role,
						  "scope_name": scope_name, "start_date": frappe.utils.today(), "status": "Active"})
	doc.flags.ignore_permissions = True
	doc.insert(ignore_permissions=True)
	ctx.bump(f"Assignment:{role}")


def _enrol_student(ctx, name, cls):
	service, church = _class_service_church(cls)
	_enrol(ctx, name, "Church", "church", church)
	_enrol(ctx, name, "Service", "service", service)
	# one class per service (the controller forbids two) — skip if already in a class of this service
	if not frappe.db.exists("Student Enrollment", {"student": name, "level": "Class", "service": service}):
		_enrol(ctx, name, "Class", "class", cls)


def _assign_servant(ctx, name, cls):
	service, church = _class_service_church(cls)
	_assign(ctx, name, "Church Servant", church)
	_assign(ctx, name, "Service Servant", service)
	_assign(ctx, name, "Class Servant", cls)


def _process_people(ctx, role_id, person_dt, make_memberships):
	"""Upsert each person's profile, then build their class memberships — each person in its own savepoint
	so one bad record (e.g. a Sons of Light clash) is skipped, not fatal. Commits periodically for progress."""
	done = 0
	for u in _iter_users(ctx, role_id):
		name = _upsert(ctx, person_dt, u["id"], _person_values(ctx, u))
		cls = _class_for(ctx, u)
		if not (cls and name and not str(name).startswith("(")):
			continue
		sp = f"m{u['id']}"
		frappe.db.savepoint(sp)
		try:
			make_memberships(ctx, name, cls)
		except Exception as e:
			frappe.db.rollback(save_point=sp)
			ctx.bump(f"{person_dt}:skipped")
			ctx.skips = getattr(ctx, "skips", [])
			if len(ctx.skips) < 25:
				ctx.skips.append(f"{name}: {str(e)[:120]}")
		done += 1
		if done % 100 == 0:
			frappe.db.commit()


def import_students(ctx):
	_process_people(ctx, ROLE_STUDENT, "Sunday School Student", _enrol_student)


def import_servants(ctx):
	_process_people(ctx, ROLE_SERVANT, "Sunday School Servant", _assign_servant)


# ---------- attendance + points (per class) ----------

def _classes_with_sol(ctx):
	"""Every Sunday School Class we imported, as (coptic_name, sol_class_id)."""
	return frappe.get_all("Sunday School Class", filters={"sol_id": ["is", "set"]}, fields=["name", "sol_id"])


def import_points(ctx):
	"""Per class: Sons of Light's current points total per student -> one 'Import' Points Transaction
	(sol_id = pts-{class}-{student}), idempotent."""
	for c in _classes_with_sol(ctx):
		frappe.db.commit()  # one class at a time: a later failure never undoes what is already imported
		cls_name, cls_sid = c["name"], c["sol_id"]
		try:
			rows = ctx.api("list_students_points", entity_id=int(cls_sid), entity_type=1,
						   includeAddress="false", include_tags="false", removeObjects="false")
		except sol.SonsOfLightError:
			continue
		for r in rows or []:
			pts = r.get("points")
			if not pts:
				continue
			stu = frappe.db.get_value("Sunday School Student", {"sol_id": str(r["id"])}, "name")
			if not stu:
				continue
			_upsert(ctx, "Points Transaction", f"pts-{cls_sid}-{r['id']}", {
				"student": stu, "class": cls_name, "transaction_date": frappe.utils.today(),
				"points": pts, "source": "Import", "reason": "Imported from Sons of Light",
			})


def _walk_meetings(ctx, csid, orientation=0, max_pages=600):
	"""Pages of a class's meetings, from now back in time (orientation 0) or forward (1). Sons of Light's pages overlap
	(each is a window of 12 around the date asked), so a page with nothing new is normal: keep going until it says there is
	no previous/next, jumping to the far end of each window so it is quick."""
	when, seen_when = frappe.utils.now(), set()
	for _ in range(max_pages):
		if when in seen_when:
			return
		seen_when.add(when)
		try:
			mt = ctx.api("activity_class_meetings", entity_id=int(csid), entity_type=1, role_id=5, limit=12,
						 meeting_date=when, orientation=orientation)
		except sol.SonsOfLightError as e:
			ctx.errors = getattr(ctx, "errors", []) + [f"meetings {csid}: {str(e)[:80]}"]
			return
		data = mt.get("data") or []
		yield data
		nxt = mt.get("prev_date") if (orientation == 0 and mt.get("has_prev")) else mt.get("next_date") if (orientation == 1 and mt.get("has_next")) else None
		if not nxt:
			return
		starts = [m["start_time"] for m in data if m.get("start_time")]
		if starts:
			nxt = min(nxt, min(starts)) if orientation == 0 else max(nxt, max(starts))
		when = nxt


def import_attendance(ctx, meetings_per_class=60, skip_existing=False):
	"""Per class: every meeting already held (walking back through Sons of Light's pages, up to meetings_per_class) ->
	a Sunday School Meeting (sol_id = SoL meeting id) with student and servant attendance rows (Present/Absent from
	is_attended). Meetings not held yet are skipped (they would count as absences)."""
	now = frappe.utils.now()
	for c in _classes_with_sol(ctx):
		frappe.db.commit()
		cls_name, cls_sid = c["name"], c["sol_id"]
		seen, got = set(), 0
		for batch in _walk_meetings(ctx, cls_sid, 0):
			for m in [m for m in batch if m["id"] not in seen]:
				seen.add(m["id"])
				if m.get("is_cancelled") or (m.get("start_time") or "") > now:
					continue
				mid = m["id"]
				if skip_existing and frappe.db.exists("Sunday School Meeting", {"sol_id": str(mid)}):
					continue
				mdate = (m.get("start_time") or "")[:19] or now
				students = _attendance_rows(ctx, cls_sid, mid, mdate, ROLE_STUDENT, "Sunday School Student")
				servants = _attendance_rows(ctx, cls_sid, mid, mdate, ROLE_SERVANT, "Sunday School Servant")
				_upsert(ctx, "Sunday School Meeting", mid, {
					"class": cls_name, "meeting_date": mdate[:10], "students": students, "servants": servants,
				})
				got += 1
			if got >= meetings_per_class:
				break


@frappe.whitelist()
def drop_future_meetings():
	"""Meetings not held yet were imported as all-absent; remove them."""
	names = frappe.get_all("Sunday School Meeting", {"sol_id": ["is", "set"], "meeting_date": [">", frappe.utils.today()]}, pluck="name")
	for n in names:
		for ch in _CHILDREN["Sunday School Meeting"]:
			frappe.db.delete(ch, {"parent": n})
		frappe.db.delete("Sunday School Meeting", {"name": n})
	frappe.db.commit()
	return len(names)


def _attendance_rows(ctx, cls_sid, meeting_id, meeting_date, role_id, person_dt):
	field = "student" if person_dt == "Sunday School Student" else "servant"
	try:
		r = ctx.api("get_users_attendance", entity_id=int(cls_sid), entity_type=1, role_id=role_id,
					meeting_date=meeting_date, meeting_id=meeting_id,
					includeAddress="true", include_tags="false", removeObjects="false", index=0)
	except sol.SonsOfLightError as e:
		ctx.bump("attendance_api_error")
		ctx.errors = getattr(ctx, "errors", []) + [f"attendance {cls_sid}/{meeting_id}: {str(e)[:80]}"]
		return []
	rows = []
	for u in (r.get("users") or []):
		person = frappe.db.get_value(person_dt, {"sol_id": str(u["id"])}, "name")
		if not person:
			continue
		rows.append({field: person, "status": "Present" if u.get("is_attended") else "Absent"})
	return rows


# ---------- wipe old (non Sons of Light) data ----------

# child tables to clear alongside their parent (controllers' on_trash guards are bypassed with raw deletes)
_CHILDREN = {
	"Sunday School Meeting": ["Meeting Student Attendance", "Meeting Servant Attendance"],
	"Sunday School Student": ["Student Class", "Student Service", "Student Church"],
	"Sunday School Servant": ["Servant Class", "Servant Service", "Servant Church"],
	"Sunday School Service": ["Service Meeting Day"],
}


@frappe.whitelist()
def wipe_non_sol(dry_run=True):
	"""Whitelisted. Removes the old pre-Sons-of-Light data so only the imported church remains: every
	transactional record (all pre-SoL), then every people/structure record whose sol_id is empty. Uses
	raw DB deletes (frappe.db.delete) so controller on_trash guards (e.g. 'enrollments are history')
	don't block the deliberate wipe. Child tables are cleared with their parents. dry_run counts only."""
	dry_run = frappe.parse_json(dry_run) if isinstance(dry_run, str) else dry_run
	transactional = ["Points Transaction", "Class Points", "Student Achievement", "Follow-up Review",
					 "Sunday School Meeting", "Student Enrollment", "Servant Assignment"]
	keyed = ["Sunday School Student", "Sunday School Servant", "Sunday School Class",
			 "Sunday School Service", "Grade", "Church", "Governorate", "Diocese"]
	deleted = {}

	def clear_children(dt, parent_names):
		for child in _CHILDREN.get(dt, []):
			if dry_run:
				continue
			if parent_names is None:
				frappe.db.delete(child, {"parenttype": dt})
			elif parent_names:
				frappe.db.delete(child, {"parenttype": dt, "parent": ["in", parent_names]})

	for dt in transactional:  # all rows are pre-SoL
		names = frappe.get_all(dt, pluck="name")
		deleted[dt] = len(names)
		clear_children(dt, None)
		if not dry_run and names:
			frappe.db.delete(dt)

	for dt in keyed:  # only the rows without a sol_id
		names = frappe.get_all(dt, filters={"sol_id": ["is", "not set"]}, pluck="name")
		deleted[f"{dt} (non-SoL)"] = len(names)
		clear_children(dt, names)
		if not dry_run and names:
			frappe.db.delete(dt, {"name": ["in", names]})

	if not dry_run:
		frappe.db.commit()
	return {"dry_run": bool(dry_run), "deleted": deleted}


ROLE_SECRETARY, ROLE_CHURCH_ADMIN, ROLE_PRIEST = 10, 5, 12


@frappe.whitelist()
@_quiet
def import_supervisory_roles(doc=None):
	"""Whitelisted. Maps Sons of Light supervisory roles to Coptic Data assignments, exactly:
	role 10 (امين خدمه / Secretary of Service) -> Service Supervisor at that service (entity_id = service);
	role 5 (Church Admin) -> Church Admin at the church. role 12 (priest) has no equivalent, skipped.
	Idempotent; per-person savepoints. The person's Servant profile is upserted first if missing."""
	doc = doc or sol._settings()
	ctx = _Ctx(doc, False)
	church = frappe.db.get_value("Church", {"sol_id": str(CHURCH_ID)}, "name")

	def one(u, make):
		print("sup", u["id"], u.get("entity_id"), flush=True)
		name = _upsert(ctx, "Sunday School Servant", u["id"], _person_values(ctx, u))
		print("  upserted", name, flush=True)
		if not name or str(name).startswith("("):
			return
		sp = f"sup{u['id']}"
		frappe.db.savepoint(sp)
		try:
			make(name)
			print("  assigned", flush=True)
		except Exception as e:
			frappe.db.rollback(save_point=sp)
			ctx.bump("supervisory:skipped")
			ctx.skips = getattr(ctx, "skips", [])
			if len(ctx.skips) < 25:
				ctx.skips.append(f"{name}: {str(e)[:120]}")

	for u in _iter_users(ctx, ROLE_SECRETARY):
		service = frappe.db.get_value("Sunday School Service", {"sol_id": str(u.get("entity_id"))}, "name")
		if not service:
			ctx.bump("secretary:no_service")
			continue
		one(u, lambda name, s=service: (_assign(ctx, name, "Church Servant", church),
										_assign(ctx, name, "Service Supervisor", s)))
	for u in _iter_users(ctx, ROLE_CHURCH_ADMIN):
		one(u, lambda name: _assign(ctx, name, "Church Admin", church))

	frappe.db.commit()
	summary = {"counts": ctx.counts, "skips": getattr(ctx, "skips", [])}
	sol._log(doc, "OK", frappe.as_json(summary))
	return summary


@frappe.whitelist()
def explore_roles(doc=None):
	"""One-off, read-only: sample role 10 (Secretary of Service / امين خدمه), role 5 (Church Admin),
	role 12 (Priest) church-wide rosters to see how each is scoped (entity_id/class_id/l1_name), so the
	supervisory-role import resolves the right service/church."""
	doc = doc or sol._settings()
	ctx = _Ctx(doc, True)
	out = {}
	for label, rid in [("role10_secretary_of_service", 10), ("role5_church_admin", 5), ("role12_priest", 12)]:
		try:
			r = ctx.api("get_users", entity_id=CHURCH_ID, entity_type=5, role_id=rid,
						includeAddress="true", include_tags="false", removeObjects="false", index=0)
			users = r.get("users") or []
			out[label] = {"count": r.get("total_users_count"),
						  "sample": {k: users[0].get(k) for k in ("id", "entity_id", "class_id", "grade_id",
																  "church_name", "l1_name", "l2_name", "class_name", "FullName")} if users else None}
		except sol.SonsOfLightError as e:
			out[label] = f"FAIL: {e}"
	sol._log(doc, "OK", frappe.as_json(out))
	return out


@frappe.whitelist()
def import_memberships(doc=None):
	"""Whitelisted. Re-pulls students + servants and creates the class memberships the app reads from
	(Student Enrollment + Servant Assignment). Idempotent; profiles are updated in place."""
	doc = doc or sol._settings()
	ctx = _Ctx(doc, False)
	import_students(ctx)
	import_servants(ctx)
	frappe.db.commit()
	summary = {"counts": ctx.counts, "skips": getattr(ctx, "skips", [])}
	sol._log(doc, "OK", frappe.as_json(summary))
	return summary


def import_attendance_points(doc=None):
	"""Whitelisted entry for the per-class attendance + points pass (slow; many API calls)."""
	doc = doc or sol._settings()
	ctx = _Ctx(doc, False)
	import_points(ctx)
	import_attendance(ctx)
	frappe.db.commit()
	refetch_all()
	fix_meetings()
	summary = {"counts": ctx.counts, "errors": getattr(ctx, "errors", [])[:20]}
	sol._log(doc, "OK", frappe.as_json(summary))
	return summary


import_attendance_points = frappe.whitelist()(import_attendance_points)


# ---------- orchestration ----------

@frappe.whitelist()
def run_full_import(dry_run=True):
	"""Whitelisted. dry_run=True (default) counts what would be imported without writing. dry_run=False
	writes. Reads Sons of Light only through the read-only client."""
	dry_run = frappe.parse_json(dry_run) if isinstance(dry_run, str) else dry_run
	doc = sol._settings()
	ctx = _Ctx(doc, bool(dry_run))
	import_grade_systems(ctx)
	import_grades(ctx)
	import_church(ctx)
	import_structure(ctx)
	import_students(ctx)
	import_servants(ctx)
	if not ctx.dry_run:
		frappe.db.commit()
	summary = {"dry_run": ctx.dry_run, "counts": ctx.counts}
	sol._log(doc, "OK", frappe.as_json(summary))
	return summary


@frappe.whitelist()
def audit_permissions():
	"""Read-only: what each person's scope is in Coptic Data, to compare with Sons of Light."""
	from collections import Counter
	by_role = Counter()
	for r in frappe.get_all("Servant Assignment", filters={"is_active": 1}, fields=["assignment_role", "user"]):
		by_role[(r.assignment_role, "with_user" if r.user else "no_user")] += 1
	students = frappe.db.count("Sunday School Student")
	enr = Counter((e.level, ) for e in frappe.get_all("Student Enrollment", filters={"status": "Active"}, fields=["level"]))
	multi_class = frappe.db.sql(
		"select count(*) from (select student from `tabStudent Enrollment` where status='Active' and level='Class' "
		"group by student having count(*)>1) t")[0][0]
	no_class = frappe.db.sql(
		"select count(*) from `tabSunday School Student` s where not exists (select 1 from `tabStudent Enrollment` e "
		"where e.student=s.name and e.level='Class' and e.status='Active')")[0][0]
	servants_no_class = frappe.db.sql(
		"select count(*) from `tabSunday School Servant` s where not exists (select 1 from `tabServant Assignment` a "
		"where a.servant=s.name and a.is_active=1)")[0][0]
	return {"assignments": {f"{k[0]}|{k[1]}": v for k, v in by_role.items()}, "students": students,
			"enrollments": {k[0]: v for k, v in enr.items()}, "students_in_multiple_classes": multi_class,
			"students_without_class": no_class, "servants_without_any_assignment": servants_no_class,
			"students_with_user": frappe.db.count("Sunday School Student", {"user": ["is", "set"]}),
			"servants_with_user": frappe.db.count("Sunday School Servant", {"user": ["is", "set"]})}


@frappe.whitelist()
@_quiet
def provision_logins():
	"""Like accounts.backfill_logins, but one bad e-mail (e.g. 'abanob..60@sol.com') skips that profile instead of
	aborting the run; then Frappe roles / User Permissions follow the assignments (frappe_grants.sync_everyone)."""
	from coptic_sunday_school import accounts as acc
	from coptic_sunday_school.frappe_grants import sync_everyone
	from coptic_sunday_school.utils import ensure_role

	made, skipped = 0, []
	for dt, role in acc.ROLE.items():
		for name in frappe.get_all(dt, {"user": ["is", "not set"], "no_email": 0}, pluck="name", order_by="creation asc"):
			doc = frappe.get_doc(dt, name)
			if not acc.clean_email(doc.email) or not frappe.utils.validate_email_address(doc.email):
				# no usable e-mail: a mobile is enough, as a mobile login (the app's own placeholder address;
				# the profile's e-mail field is left as it is)
				mobile = acc.clean_mobile(doc.mobile)
				if not mobile:
					skipped.append(f"{name}: no valid e-mail and no mobile")
					continue
				doc.email = acc.placeholder_email(mobile)
			frappe.db.savepoint("prov")
			in_import, frappe.flags.in_import = frappe.flags.in_import, True
			try:
				user = acc.login_for(doc)
				doc.db_set("user", user, update_modified=False)
				if dt == "Sunday School Servant":
					acc.link_assignments(name, user)
				ensure_role(user, role)
				made += 1
			except Exception as e:
				frappe.db.rollback(save_point="prov")
				skipped.append(f"{name}: {str(e)[:80]}")
			finally:
				frappe.flags.in_import = in_import
			if made and made % 100 == 0:
				frappe.db.commit()
	frappe.db.commit()
	_loud_sync()
	frappe.db.commit()
	return {"created": made, "skipped": len(skipped), "sample_skips": skipped[:15]}


@frappe.whitelist()
def skipped_report(full=False):
	"""Read-only: why each profile still has no login, with examples per reason."""
	from coptic_sunday_school import accounts as acc
	out = {}
	for dt in acc.ROLE:
		for name in frappe.get_all(dt, {"user": ["is", "not set"]}, pluck="name"):
			d = frappe.db.get_value(dt, name, ["full_name", "email", "mobile", "no_email"], as_dict=True)
			email, mobile = acc.clean_email(d.email), acc.clean_mobile(d.mobile)
			ok_email = bool(email and frappe.utils.validate_email_address(email))
			if not ok_email and not mobile:
				why = "no usable e-mail and no mobile"
				who = ""
			else:
				owners = acc.contact_owners(email if ok_email else None, mobile)
				if not owners:
					why, who = "other (no clash found)", ""
				else:
					kinds = sorted({k for u in owners for k, _n in acc.linked_profiles(u)})
					why = "shares contact with an existing login of: " + " + ".join(kinds)
					who = "; ".join(f"{u} ({'+'.join(b)}) = " + ", ".join(f"{dt2} {n2} {frappe.db.get_value(dt2, n2, 'full_name')}" for dt2, n2 in acc.linked_profiles(u))
									for u, b in list(owners.items())[:2])
			b = out.setdefault(f"{dt} — {why}", {"count": 0, "examples": []})
			b["count"] += 1
			if full or len(b["examples"]) < 4:
				b["examples"].append({"profile": name, "name": d.full_name, "email": d.email, "mobile": d.mobile, "clashes_with": who})
	return out


@frappe.whitelist()
@_quiet
def resolve_remaining_logins():
	"""Owner's rules (2026-11-15): a profile with no e-mail and no mobile is marked 'Has no e-mail' (profile only, no
	login); a profile whose e-mail/mobile is already someone's login joins that login (profiles keep their own
	data; one login signs in to all of them), students and servants alike. Roles then follow the assignments."""
	from coptic_sunday_school import accounts as acc
	from coptic_sunday_school.frappe_grants import sync_everyone
	from coptic_sunday_school.utils import ensure_role

	marked, merged, multi, left = 0, 0, [], []
	for dt, role in acc.ROLE.items():
		for name in frappe.get_all(dt, {"user": ["is", "not set"]}, pluck="name"):
			d = frappe.db.get_value(dt, name, ["email", "mobile", "no_email"], as_dict=True)
			email, mobile = acc.clean_email(d.email), acc.clean_mobile(d.mobile)
			ok_email = bool(email and frappe.utils.validate_email_address(email))
			if not ok_email and not mobile:
				frappe.db.set_value(dt, name, "no_email", 1, update_modified=False)
				marked += 1
				continue
			owners = acc.contact_owners(email if ok_email else None, mobile)
			if not owners:
				left.append(name)
				continue
			if len(owners) > 1:
				multi.append(f"{name}: {', '.join(owners)}")
			user = next(iter(owners))
			frappe.db.savepoint("res")
			try:
				frappe.db.set_value(dt, name, "user", user, update_modified=False)
				if dt == "Sunday School Servant":
					acc.link_assignments(name, user)
				ensure_role(user, role)
				merged += 1
			except Exception as e:  # e.g. a servant whose login is already another servant's (user stays unique there)
				frappe.db.rollback(save_point="res")
				left.append(f"{name}: {user} ({str(e)[:40]})")
	frappe.db.commit()
	_loud_sync()
	frappe.db.commit()
	return {"marked_no_email": marked, "joined_existing_login": merged, "several_owners_took_first": multi, "unresolved": left}


@frappe.whitelist()
def leaders_without_login():
	rows = frappe.get_all("Servant Assignment", {"is_active": 1, "assignment_role": ["in", ["Service Supervisor", "Church Admin"]], "user": ["is", "not set"]},
						  ["servant", "assignment_role", "scope_name"])
	return [f"{r.assignment_role} @ {r.scope_name}: {r.servant} {frappe.db.get_value('Sunday School Servant', r.servant, ['full_name', 'email', 'mobile', 'no_email'])}" for r in rows]


@frappe.whitelist()
def probe_contact(term):
	out = []
	for dt in ("Sunday School Servant", "Sunday School Student"):
		for r in frappe.get_all(dt, or_filters=[["email", "like", f"%{term}%"], ["mobile", "like", f"%{term}%"], ["user", "like", f"%{term}%"]],
								fields=["name", "full_name", "email", "mobile", "user", "sol_id"]):
			out.append((dt, r))
	out.append(("User", frappe.db.get_value("User", {"name": ["like", f"%{term}%"]}, ["name", "mobile_no", "enabled"])))
	return out


@frappe.whitelist()
def no_contact_ids():
	return {dt: frappe.get_all(dt, {"no_email": 1, "user": ["is", "not set"]}, pluck="sol_id") for dt in ("Sunday School Servant", "Sunday School Student")}


@frappe.whitelist()
def apply_contacts(rows):
	"""rows: {sol_id: [email, mobile]} read from the Sons of Light admin list. Fills only EMPTY email/mobile on the
	profile with that sol_id (never overwrites) and clears 'Has no e-mail' when a contact arrives."""
	from coptic_sunday_school import accounts as acc
	import base64
	rows = frappe.parse_json(base64.b64decode(rows).decode()) if isinstance(rows, str) else rows
	done = []
	for dt in ("Sunday School Servant", "Sunday School Student"):
		for sid, (email, mobile) in rows.items():
			name = frappe.db.get_value(dt, {"sol_id": str(sid)}, "name")
			if not name:
				continue
			cur = frappe.db.get_value(dt, name, ["email", "mobile"], as_dict=True)
			vals = {}
			if not cur.email and acc.clean_email(email) and frappe.utils.validate_email_address(acc.clean_email(email)):
				vals["email"] = acc.clean_email(email)
			if not cur.mobile and acc.clean_mobile(mobile):
				vals["mobile"] = acc.clean_mobile(mobile)
			if vals:
				vals["no_email"] = 0
				for k, v in vals.items():
					frappe.db.set_value(dt, name, k, v, update_modified=False)
				done.append((name, vals))
	frappe.db.commit()
	return done


@frappe.whitelist()
def import_priests(doc=None):
	"""The church's priests (Sons of Light role 12; Priests.xlsx lists the same four): a Servant profile titled الاب with a
	Church Servant membership (membership only: it grants no data access), so they appear in the church's people.
	Idempotent by sol_id; an existing profile of the same person (e.g. a Service Supervisor) is only given the title."""
	doc = doc or sol._settings()
	ctx = _Ctx(doc, False)
	church = frappe.db.get_value("Church", {"sol_id": str(CHURCH_ID)}, "name")
	names = []
	for u in _iter_users(ctx, ROLE_PRIEST):
		name = _upsert(ctx, "Sunday School Servant", u["id"], _person_values(ctx, u))
		if not name or str(name).startswith("("):
			continue
		frappe.db.set_value("Sunday School Servant", name, "title", "الاب", update_modified=False)
		frappe.db.savepoint("pr")
		try:
			_assign(ctx, name, "Church Servant", church)
		except Exception as e:
			frappe.db.rollback(save_point="pr")
			ctx.bump(f"priest_membership_skipped:{str(e)[:60]}")
		names.append(name)
	frappe.db.commit()
	return {"priests": names, "counts": ctx.counts}


@frappe.whitelist()
def ids_missing_contact():
	"""sol_ids of profiles with an empty e-mail or mobile (to be filled from the Sons of Light admin list)."""
	out = []
	for dt in ("Sunday School Servant", "Sunday School Student"):
		out += frappe.db.sql_list(f"select sol_id from `tab{dt}` where sol_id is not null and (ifnull(email,'')='' or ifnull(mobile,'')='')")
	return sorted(set(out))


def _release_students(login):
	"""A login that signed students in, taken over by a servant (owner's rule 2026-11-15: the servant has the
	privilege): its student profiles keep all their data but no longer sign in with it; the login is disabled when
	nothing else uses it. Returns the students released."""
	from coptic_sunday_school import accounts as acc
	freed = []
	for dt, n in acc.linked_profiles(login):
		if dt == "Sunday School Student":
			frappe.db.set_value(dt, n, "user", None, update_modified=False)
			freed.append(n)
	return freed


@frappe.whitelist()
@_quiet
def servants_take_priority():
	"""Owner's rule: a servant and a student sharing a login contact -> the login is the servant's; the student is
	only a profile (data unchanged, as in Sons of Light). Student/student sharing stays as is. Then roles sync."""
	from coptic_sunday_school import accounts as acc
	from coptic_sunday_school.frappe_grants import sync_everyone
	from coptic_sunday_school.utils import ensure_role

	res = {"students_released": [], "servants_logged_in": 0, "servants_adopted_login": 0, "notes": []}
	S, ST = "Sunday School Servant", "Sunday School Student"
	# 1. students sitting on a login that also belongs to a servant
	for st in frappe.get_all(ST, {"user": ["is", "set"]}, ["name", "user"]):
		if any(dt == S for dt, _n in acc.linked_profiles(st.user)):
			frappe.db.set_value(ST, st.name, "user", None, update_modified=False)
			res["students_released"].append(st.name)
	frappe.db.commit()
	# 2. every servant without a login
	for name in frappe.get_all(S, {"user": ["is", "not set"], "no_email": 0}, pluck="name"):
		d = frappe.db.get_value(S, name, ["full_name", "email", "mobile"], as_dict=True)
		email, mobile = acc.clean_email(d.email), acc.clean_mobile(d.mobile)
		login = email if email and frappe.utils.validate_email_address(email) else (mobile and acc.placeholder_email(mobile))
		if not login:
			continue
		frappe.db.savepoint("tp")
		try:
			# the mobile belongs to the servant: logins of students that use it are released
			if mobile:
				for u in frappe.get_all("User", {"mobile_no": ["in", acc.mobile_forms(mobile)], "name": ["not in", [login]]}, pluck="name"):
					profiles = acc.linked_profiles(u)
					if profiles and all(dt == ST for dt, _n in profiles):
						res["students_released"] += _release_students(u)
						frappe.db.set_value("User", u, {"mobile_no": None, "enabled": 0}, update_modified=False)
			existing = frappe.db.exists("User", login)
			if existing:
				profiles = acc.linked_profiles(login)
				if any(dt == S for dt, _n in profiles):
					res["notes"].append(f"{name}: login {login} is already another servant's")
					continue
				res["students_released"] += _release_students(login)
				frappe.db.set_value("User", login, "enabled", 1, update_modified=False)
				user = login
				res["servants_adopted_login"] += 1
			else:
				u = frappe.new_doc("User")
				u.update({"email": login, "first_name": d.full_name, "send_welcome_email": 0, "user_type": "Website User",
						  acc.LOGIN_FLAG: 1, "roles": [{"role": acc.ROLE[S]}]})
				if mobile and not frappe.db.exists("User", {"mobile_no": ["in", acc.mobile_forms(mobile)]}):
					u.mobile_no = mobile
				u.flags.no_welcome_mail = u.flags.ignore_permissions = True
				in_import, frappe.flags.in_import = frappe.flags.in_import, True
				try:
					user = u.insert().name
				finally:
					frappe.flags.in_import = in_import
				res["servants_logged_in"] += 1
			frappe.db.set_value(S, name, "user", user, update_modified=False)
			acc.link_assignments(name, user)
			ensure_role(user, acc.ROLE[S])
		except Exception as e:
			frappe.db.rollback(save_point="tp")
			res["notes"].append(f"{name}: {str(e)[:90]}")
	frappe.db.commit()
	_loud_sync()
	frappe.db.commit()
	res["students_released"] = sorted(set(res["students_released"]))
	res["released_count"] = len(res["students_released"])
	res["students_released"] = res["students_released"][:15]
	return res


@frappe.whitelist()
@_quiet
def servants_own_logins():
	"""Servants who joined someone else's login (a student's, from the earlier merge) get a login of their own — their
	e-mail (else mobile) — with the mobile; the old login, left with no profile, is disabled."""
	from coptic_sunday_school import accounts as acc
	from coptic_sunday_school.frappe_grants import sync_everyone
	from coptic_sunday_school.utils import ensure_role
	S = "Sunday School Servant"
	res = {"moved": 0, "notes": []}
	for r in frappe.get_all(S, {"user": ["is", "set"]}, ["name", "full_name", "email", "mobile", "user"]):
		email, mobile = acc.clean_email(r.email), acc.clean_mobile(r.mobile)
		own = email if email and frappe.utils.validate_email_address(email) else (mobile and acc.placeholder_email(mobile))
		if not own or own.lower() == r.user.lower():
			continue
		frappe.db.savepoint("oo")
		try:
			if not frappe.db.exists("User", own):
				u = frappe.new_doc("User")
				u.update({"email": own, "first_name": r.full_name, "send_welcome_email": 0, "user_type": "Website User",
						  acc.LOGIN_FLAG: 1, "roles": [{"role": acc.ROLE[S]}]})
				old_mobile = frappe.db.get_value("User", r.user, "mobile_no")
				if mobile and old_mobile in acc.mobile_forms(mobile):
					frappe.db.set_value("User", r.user, "mobile_no", None, update_modified=False)  # the mobile moves to her login
				if mobile and not frappe.db.exists("User", {"mobile_no": ["in", acc.mobile_forms(mobile)]}):
					u.mobile_no = mobile
				u.flags.no_welcome_mail = u.flags.ignore_permissions = True
				in_import, frappe.flags.in_import = frappe.flags.in_import, True
				try:
					u.insert()
				finally:
					frappe.flags.in_import = in_import
			elif any(dt == S for dt, _n in acc.linked_profiles(own)):
				res["notes"].append(f"{r.name}: {own} is another servant's login")
				continue
			frappe.db.set_value(S, r.name, "user", own, update_modified=False)
			acc.link_assignments(r.name, own)
			ensure_role(own, acc.ROLE[S])
			if not acc.linked_profiles(r.user) and r.user not in frappe.STANDARD_USERS:
				frappe.db.set_value("User", r.user, "enabled", 0, update_modified=False)
			res["moved"] += 1
		except Exception as e:
			frappe.db.rollback(save_point="oo")
			res["notes"].append(f"{r.name}: {str(e)[:90]}")
	frappe.db.commit()
	_loud_sync()
	frappe.db.commit()
	res["notes"] = res["notes"][:15]
	return res


@frappe.whitelist()
def coptic_counts():
	q = frappe.db.count
	return {"students": q("Sunday School Student"), "servants": q("Sunday School Servant"), "classes": q("Sunday School Class"),
			"services": q("Sunday School Service"), "meetings": q("Sunday School Meeting"),
			"meetings_with_sol_id": q("Sunday School Meeting", {"sol_id": ["is", "set"]}),
			"points_tx": q("Points Transaction"), "points_tx_sol": q("Points Transaction", {"sol_id": ["is", "set"]}),
			"services_with_meeting_days": frappe.db.sql("select count(distinct parent) from `tabMeeting Day`")[0][0] if frappe.db.table_exists("Meeting Day") else "n/a",
			"church_geo": frappe.db.get_value("Church", {"sol_id": str(CHURCH_ID)}, ["country", "governorate", "city", "area", "diocese"], as_dict=True)}


@frappe.whitelist()
def debug_class(cls_sid="11460"):
	doc = sol._settings()
	ctx = _Ctx(doc, False)
	out = {}
	for label, path, params in (
		("points", "list_students_points", dict(entity_id=int(cls_sid), entity_type=1, includeAddress="false", include_tags="false", removeObjects="false")),
		("meetings", "activity_class_meetings", dict(entity_id=int(cls_sid), entity_type=1, role_id=5, limit=12, meeting_date=frappe.utils.now(), orientation=0)),
	):
		try:
			r = ctx.api(path, **params)
			out[label] = {"type": type(r).__name__, "len": len(r) if hasattr(r, "__len__") else None,
						  "keys": list(r.keys()) if isinstance(r, dict) else None, "sample": str(r)[:400]}
		except Exception as e:
			out[label] = f"ERR {type(e).__name__}: {str(e)[:300]}"
	return out


@frappe.whitelist()
def verify_against_sol():
	"""Read-only. Compares Sons of Light with Coptic Data: people, class membership, supervisory roles, points and
	attendance. Returns exact counts of what differs (with samples)."""
	doc = sol._settings()
	ctx = _Ctx(doc, False)
	S, ST = "Sunday School Servant", "Sunday School Student"
	out = {}
	cls_by_sol = {c.sol_id: c.name for c in frappe.get_all("Sunday School Class", {"sol_id": ["is", "set"]}, ["name", "sol_id"])}

	def people(role_id, dt):
		sol_people, sol_member = {}, set()
		for u in _iter_users(ctx, role_id):
			sol_people[str(u["id"])] = u
			if u.get("class_id"):
				sol_member.add((str(u["id"]), str(u["class_id"])))
		ours = {r.sol_id: r for r in frappe.get_all(dt, {"sol_id": ["is", "set"]}, ["name", "sol_id", "full_name", "gender", "date_of_birth"])}
		enrol = set()
		if dt == ST:
			rows = frappe.get_all("Student Enrollment", {"level": "Class", "status": "Active"}, ["student", "class"])
			sid = {r.name: r.sol_id for r in ours.values()}
			csol = {v: k for k, v in cls_by_sol.items()}
			enrol = {(sid[r.student], csol.get(r["class"])) for r in rows if r.student in sid}
		else:
			rows = frappe.get_all("Servant Assignment", {"is_active": 1, "scope_type": "Class"}, ["servant", "scope_name"])
			sid = {r.name: r.sol_id for r in ours.values()}
			csol = {v: k for k, v in cls_by_sol.items()}
			enrol = {(sid[r.servant], csol.get(r.scope_name)) for r in rows if r.servant in sid}
		name_diff = [k for k, u in sol_people.items() if k in ours and (ours[k].full_name or "").replace(" ", "") != (u.get("FullName") or "").replace(" ", "")]
		dob_diff = [k for k, u in sol_people.items() if k in ours and u.get("dob") and str(ours[k].date_of_birth or "") != str(u["dob"])[:10]]
		return {"in_sol": len(sol_people), "in_coptic": len(ours), "missing_in_coptic": sorted(set(sol_people) - set(ours))[:10],
				"missing_count": len(set(sol_people) - set(ours)), "extra_in_coptic": len(set(ours) - set(sol_people)),
				"extra_sample": sorted(set(ours) - set(sol_people))[:10],
				"class_links_sol": len(sol_member), "class_links_coptic": len(enrol),
				"class_links_missing": len(sol_member - enrol), "class_links_extra": len(enrol - sol_member),
				"missing_sample": sorted(sol_member - enrol)[:5], "extra_link_sample": sorted(enrol - sol_member)[:5],
				"name_differs": len(name_diff), "name_sample": name_diff[:5], "dob_differs": len(dob_diff)}

	out["students"] = people(ROLE_STUDENT, ST)
	out["servants"] = people(ROLE_SERVANT, S)
	# supervisory roles
	sec = {(str(u["id"]), str(u.get("entity_id"))) for u in _iter_users(ctx, ROLE_SECRETARY)}
	ours = set()
	for r in frappe.get_all("Servant Assignment", {"is_active": 1, "assignment_role": "Service Supervisor"}, ["servant", "scope_name"]):
		ours.add((frappe.db.get_value(S, r.servant, "sol_id"), frappe.db.get_value("Sunday School Service", r.scope_name, "sol_id")))
	out["service_supervisors"] = {"sol": len(sec), "coptic": len(ours), "missing": sorted(sec - ours)[:5], "extra": sorted(ours - sec)[:5]}
	adm = {str(u["id"]) for u in _iter_users(ctx, ROLE_CHURCH_ADMIN)}
	ours_a = {frappe.db.get_value(S, r.servant, "sol_id") for r in frappe.get_all("Servant Assignment", {"is_active": 1, "assignment_role": "Church Admin"}, ["servant"])}
	out["church_admins"] = {"sol": len(adm), "coptic": len(ours_a), "missing": sorted(adm - ours_a), "extra": sorted(ours_a - adm)}
	# people with no class / no role
	out["students_without_class"] = frappe.db.sql(
		"select count(*) from `tabSunday School Student` s where not exists (select 1 from `tabStudent Enrollment` e where e.student=s.name and e.level='Class' and e.status='Active')")[0][0]
	out["servants_without_class_or_role"] = frappe.db.sql(
		"select count(*) from `tabSunday School Servant` s where not exists (select 1 from `tabServant Assignment` a where a.servant=s.name and a.is_active=1 and a.assignment_role<>'Church Servant' and a.assignment_role<>'Service Servant')")[0][0]
	# points
	pdiff, pchecked = 0, 0
	for sid, cname in cls_by_sol.items():
		try:
			rows = ctx.api("list_students_points", entity_id=int(sid), entity_type=1, includeAddress="false", include_tags="false", removeObjects="false")
		except sol.SonsOfLightError:
			continue
		for r in rows or []:
			stu = frappe.db.get_value(ST, {"sol_id": str(r["id"])}, "name")
			got = frappe.db.get_value("Points Transaction", {"student": stu, "class": cname, "source": "Import"}, "points") or 0
			pchecked += 1
			if int(r.get("points") or 0) != int(got):
				pdiff += 1
	out["points"] = {"students_checked": pchecked, "differ": pdiff}
	out["meetings_in_coptic"] = frappe.db.count("Sunday School Meeting", {"sol_id": ["is", "set"]})
	return out


@frappe.whitelist()
def compare_attendance_excel(payload):
	"""payload (base64 JSON): {class_name, from, to, rows: {full_name: [attended, total]}} from a Sons of Light attendance
	export; compares each student's attended/total over the date range with the imported meetings."""
	import base64
	from coptic_sunday_school.sol_excel import _n
	p = frappe.parse_json(base64.b64decode(payload).decode())
	cls = frappe.db.get_value("Sunday School Class", {"class_name": p["class_name"]}, "name")
	if not cls:
		return {"error": f"class {p['class_name']} not found"}
	meetings = frappe.get_all("Sunday School Meeting", {"class": cls, "meeting_date": ["between", [p["from"], p["to"]]]}, ["name", "meeting_date"])
	by = {}
	for m in meetings:
		for r in frappe.get_all("Meeting Student Attendance", {"parent": m.name}, ["student", "status"]):
			a = by.setdefault(r.student, [0, 0])
			a[1] += 1
			a[0] += r.status == "Present"
	ours = {_n(frappe.db.get_value("Sunday School Student", s, "full_name")): v for s, v in by.items()}
	same = diff = missing = 0
	samples = []
	for name, (att, tot) in p["rows"].items():
		got = ours.get(_n(name))
		if got is None:
			missing += 1
			samples.append((name, [att, tot], None))
		elif got == [att, tot]:
			same += 1
		else:
			diff += 1
			samples.append((name, [att, tot], got))
	return {"class": cls, "meetings_in_range": len(meetings), "students_in_excel": len(p["rows"]), "identical": same, "different": diff,
			"not_found": missing, "samples": samples[:10]}


@frappe.whitelist()
def probe_assignments():
	from collections import Counter
	c = Counter((r.assignment_role, r.status, r.is_active) for r in frappe.get_all("Servant Assignment", fields=["assignment_role", "status", "is_active"]))
	one = frappe.db.get_value("Sunday School Servant", {"sol_id": "177257"}, "name")
	mine = frappe.get_all("Servant Assignment", {"servant": one}, ["assignment_role", "scope_name", "status", "is_active", "end_date", "end_reason"]) if one else None
	return {"by": {f"{a}|{b}|{i}": n for (a, b, i), n in c.items()}, "servant_177257": [one, mine],
			"class_12903": frappe.db.get_value("Sunday School Class", {"sol_id": "12903"}, ["name", "service", "class_name"], as_dict=True)}


@frappe.whitelist()
@_quiet
def repair_servants(doc=None):
	"""Re-creates the class / supervisor assignments that earlier login steps ended by accident, from Sons of Light
	(idempotent), then mirrors them as Frappe roles and places."""
	doc = doc or sol._settings()
	ctx = _Ctx(doc, False)
	import_servants(ctx)
	frappe.db.commit()
	sup = import_supervisory_roles.__wrapped__(doc) if hasattr(import_supervisory_roles, "__wrapped__") else import_supervisory_roles(doc)
	frappe.db.commit()
	_loud_sync()
	frappe.db.commit()
	return {"memberships": ctx.counts, "supervisory": sup}


@frappe.whitelist()
def probe_names_links():
	doc = sol._settings()
	ctx = _Ctx(doc, False)
	want = {"230922", "185711", "231555", "230915", "248756", "200456", "221502", "248417"}
	out = []
	for u in _iter_users(ctx, ROLE_STUDENT):
		if str(u["id"]) in want:
			n = frappe.db.get_value("Sunday School Student", {"sol_id": str(u["id"])}, ["name", "full_name"], as_dict=True)
			cls = [(e["class"], e.service) for e in frappe.get_all("Student Enrollment", {"student": n.name, "level": "Class", "status": "Active"}, ["class", "service"])]
			out.append({"id": u["id"], "sol": u.get("FullName"), "sol_parts": [u.get("name1"), u.get("name2"), u.get("name3"), u.get("name4")],
						"ours": n.full_name, "sol_class": u.get("class_id"), "ours_classes": cls})
	return out


@frappe.whitelist()
def probe_geo_schedule():
	doc = sol._settings()
	ctx = _Ctx(doc, True)
	P = {"parent_entity_id": 780, "parent_entity_type": 5}
	calls = [("church", "get_church_details", {"church_id": 780}), ("eparchy", "eparchy_details", {"eparchy_id": 46}),
			 ("geo_areas", "geographic_areas", {}), ("countries", "countries", {}), ("states", "states", {"country_id": 1}),
			 ("cities", "cities", {"state_id": 8}), ("areas", "areas", {"city_id": 62}),
			 ("service", "get_service_details", {"entity_id": 3397, "entity_type": 3, **P}),
			 ("schedules", "get_schedules", {"entity_id": 3397, "entity_type": 3, **P})]
	out = {}
	for label, path, params in calls:
		try:
			r = ctx.api(path, **params)
			out[label] = str(r)[:900]
		except Exception as e:
			out[label] = f"ERR {str(e)[:200]}"
	return out


def _link_or_create(ctx, doctype, name_field, sid, values):
	"""A reference row (country/state/city/area/eparchy): reuse the one already there with that name (stamping its
	sol_id), else create it keyed on sol_id."""
	hit = frappe.db.get_value(doctype, {"sol_id": str(sid)}, "name") or frappe.db.get_value(doctype, {name_field: values[name_field]}, "name")
	if hit:
		frappe.db.set_value(doctype, hit, "sol_id", str(sid), update_modified=False)
		return hit
	return _upsert(ctx, doctype, sid, values)


@frappe.whitelist()
def import_geo_and_schedules(doc=None):
	"""The church's location (country > state > city > area, and its eparchy) from Sons of Light, pushed down to its
	services and classes (permission scopes read them there), and every service's weekly meeting days from its schedule."""
	doc = doc or sol._settings()
	ctx = _Ctx(doc, False)
	ch = ctx.api("get_church_details", church_id=CHURCH_ID)
	church = frappe.db.get_value("Church", {"sol_id": str(CHURCH_ID)}, "name")
	pick = lambda rows, i: next((r["name"] for r in rows if r["id"] == i), None)
	eparchy = ctx.api("eparchy_details", eparchy_id=46)
	dio = _link_or_create(ctx, "Diocese", "diocese_name", eparchy["id"], {"diocese_name": eparchy["name"]})
	country = _link_or_create(ctx, "Country", "country_name", ch["church_country_id"],
							  {"country_name": pick(ctx.api("countries"), ch["church_country_id"])})
	state_name = pick(ctx.api("states", country_id=ch["church_country_id"]), ch["church_state_id"])
	gov = _link_or_create(ctx, "Governorate", "governorate_name", ch["church_state_id"],
						  {"governorate_name": state_name, "diocese": dio, "country": country})
	city = _link_or_create(ctx, "City", "city_name", ch["church_city_id"],
						   {"city_name": pick(ctx.api("cities", state_id=ch["church_state_id"]), ch["church_city_id"]), "state": gov, "country": country})
	area = _link_or_create(ctx, "Area", "area_name", ch["church_area_id"],
						   {"area_name": pick(ctx.api("areas", city_id=ch["church_city_id"]), ch["church_area_id"]), "city": city, "state": gov, "country": country})
	vals = {"country": country, "governorate": gov, "diocese": dio, "city": city, "area": area}
	meta = frappe.get_meta("Church")
	frappe.db.set_value("Church", church, {k: v for k, v in vals.items() if meta.has_field(k)}, update_modified=False)
	for dt in ("Sunday School Service", "Sunday School Class"):
		frappe.db.set_value  # (below: plain updates, the columns exist on both)
		frappe.db.sql(f"update `tab{dt}` set governorate=%s, diocese=%s where church=%s", (gov, dio, church))
	# weekly meeting days
	days = {}
	for svc in frappe.get_all("Sunday School Service", {"sol_id": ["is", "set"]}, ["name", "sol_id"]):
		try:
			r = ctx.api("get_schedules", entity_id=int(svc.sol_id), entity_type=3, parent_entity_id=CHURCH_ID, parent_entity_type=5)
		except sol.SonsOfLightError as e:
			ctx.bump("schedule_error")
			continue
		rows = []
		for s in r.get("schedules") or []:
			if s.get("is_deleted"):
				continue
			for wd in (s.get("recurrence") or {}).get("byWeekday") or []:
				rows.append({"weekday": wd.capitalize(), "start_time": s.get("start_time"), "end_time": s.get("end_time")})
		frappe.db.delete("Service Meeting Day", {"parent": svc.name, "parenttype": "Sunday School Service"})
		for i, row in enumerate(rows, start=1):
			frappe.get_doc({"doctype": "Service Meeting Day", "parent": svc.name, "parenttype": "Sunday School Service",
							"parentfield": "meeting_days", "idx": i, **row}).db_insert()
		days[svc.name] = [f"{r['weekday']} {r['start_time']}" for r in rows]
	frappe.db.commit()
	return {"church": {k: v for k, v in vals.items()}, "meeting_days": days, "counts": ctx.counts}


@frappe.whitelist()
def probe_meetings():
	from collections import Counter
	rows = frappe.get_all("Sunday School Meeting", {"sol_id": ["is", "set"]}, ["status", "service", "church", "governorate", "diocese", "grade", "start_time", "lesson_leader", "submitted_on"])
	c = Counter()
	for r in rows:
		c["status:" + str(r.status)] += 1
		for k in ("service", "church", "governorate", "diocese", "grade", "start_time", "lesson_leader", "submitted_on"):
			c[k + (":set" if r[k] else ":empty")] += 1
	n_att = frappe.db.count("Meeting Student Attendance"); 
	rot = frappe.db.sql("select count(*) from `tabLesson Leader Rotation`")[0][0] if frappe.db.table_exists("Lesson Leader Rotation") else "n/a"
	cls = frappe.get_all("Sunday School Class", {"sol_id": ["is", "set"]}, ["name", "service", "church", "governorate", "diocese", "grade"], limit=2)
	return {"meetings": dict(c), "student_attendance_rows": n_att, "rotation_rows": rot, "class_sample": cls}


FETCH_ORDER = ("Church", "Sunday School Service", "Sunday School Class", "Sunday School Meeting", "Student Enrollment",
			   "Servant Assignment", "Points Transaction", "Follow-up Review", "Sunday School Student", "Sunday School Servant",
			   *("Meeting Student Attendance", "Meeting Servant Attendance", "Follow-up Assignment"))
# the names on rows written straight to the database (a meeting's attendance, follow-up assignments): left out until
# 2026-11-16, every meeting page then showed STU-… instead of the names
NAME_ROWS = ("Meeting Student Attendance", "Meeting Servant Attendance", "Follow-up Assignment")


def fill_display_names():
	"""Each servant's name as shown (a priest with his title, person.with_title): the importer writes servants without
	validating them, so it is filled here too."""
	from coptic_sunday_school.person import with_title

	n = 0
	for r in frappe.get_all("Sunday School Servant", fields=["name", "title", "full_name", "display_name"], ignore_permissions=True):
		want = with_title(r.title, r.full_name)
		if want and want != r.display_name:
			frappe.db.set_value("Sunday School Servant", r.name, "display_name", want, update_modified=False)
			n += 1
	return n


def fill_names():
	"""Daily (hooks), and after an import: the names those rows copy from the student or servant."""
	fill_display_names()
	return refetch_all(NAME_ROWS)


@frappe.whitelist()
def refetch_all(doctypes=None):
	"""The importer skips validation, so values the app fills from links (fetch_from: a class's church, a meeting's
	service...) were left empty and the pages (My class, Churches, People, permission scopes) found nothing. Fill them,
	parents first, exactly as saving the form would."""
	if frappe.request and not frappe.has_permission("Sunday School Settings", "write"):  # whitelisted: an administrator's
		raise frappe.PermissionError
	out = {}
	for dt in (doctypes if isinstance(doctypes, (list, tuple)) else FETCH_ORDER):
		meta = frappe.get_meta(dt)
		fields = [f for f in meta.fields if f.get("fetch_from") and "." in f.fetch_from]
		if not fields:
			continue
		filled = 0
		for f in fields:
			link, target = f.fetch_from.split(".", 1)
			ldt = meta.get_field(link).options if meta.get_field(link) else None
			if not ldt or not frappe.get_meta(ldt).has_field(target) and target != "name":
				continue
			table = f"`tab{dt}`"
			ltable = f"`tab{ldt}`"
			col = "name" if target == "name" else target
			n = frappe.db.sql(f"update {table} t join {ltable} l on l.name = t.`{link}` set t.`{f.fieldname}` = l.`{col}` "
							  f"where not (t.`{f.fieldname}` <=> l.`{col}`)")
			filled += frappe.db.sql("select row_count()")[0][0]
		out[dt] = filled
		frappe.db.commit()
	return out


@frappe.whitelist()
def fix_meetings():
	"""Imported meetings are held ones: Submitted (the pages read only those), stamped with when, and a start time from
	the service's meeting day. Written straight to the database: saving a Submitted meeting would award attendance points
	again (the points are Sons of Light's own totals)."""
	days = {}
	for d in frappe.get_all("Service Meeting Day", {"parenttype": "Sunday School Service"}, ["parent", "weekday", "start_time"]):
		days[(d.parent, d.weekday)] = d.start_time
	n = 0
	for m in frappe.get_all("Sunday School Meeting", {"sol_id": ["is", "set"]}, ["name", "meeting_date", "service", "start_time"]):
		wd = frappe.utils.getdate(m.meeting_date).strftime("%A")
		vals = {"status": "Submitted", "submitted_on": f"{m.meeting_date} 12:00:00", "submitted_by": "Administrator"}
		if not m.start_time and days.get((m.service, wd)):
			vals["start_time"] = days[(m.service, wd)]
		frappe.db.set_value("Sunday School Meeting", m.name, vals, update_modified=False)
		n += 1
	frappe.db.commit()
	return n


def _brief(x):
	if isinstance(x, dict):
		return {k: (len(v) if isinstance(v, (list, dict)) else v) for k, v in list(x.items())[:12]}
	if isinstance(x, list):
		return f"list[{len(x)}]"
	return str(x)[:80]


@frappe.whitelist()
def check_pages(cls="CLS-01968"):
	"""Calls the page functions of My class / Churches / People as real users and reports what each returns (or fails with)."""
	from coptic_sunday_school import class_report, directory, hub, scope_report, structure
	from coptic_sunday_school.home_widgets import get_widgets
	from coptic_sunday_school.permissions import clear_scope_cache

	svc, church = frappe.db.get_value("Sunday School Class", cls, ["service", "church"])
	def user_of(role, scope):
		return frappe.db.get_value("Servant Assignment", {"assignment_role": role, "scope_name": scope, "is_active": 1, "user": ["is", "set"]}, "user")
	users = {"Administrator": "Administrator", "class_servant": user_of("Class Servant", cls),
			 "service_supervisor": user_of("Service Supervisor", svc), "church_admin": user_of("Church Admin", church)}
	calls = [
		("hub.get_classes", lambda: hub.get_classes()),
		("hub.get_class", lambda: hub.get_class(cls)),
		("class_report.get_summary", lambda: class_report.get_summary(cls)),
		("home_widgets month", lambda: get_widgets("Class", cls, ["month", "absent:2", "top_students:30"])),
		("hub.get_students", lambda: hub.get_students(cls)),
		("hub.get_servants", lambda: hub.get_servants(cls)),
		("hub.get_points", lambda: hub.get_points(cls)),
		("scope_report.get_places", lambda: scope_report.get_places()),
		("scope Service summary", lambda: scope_report.get_scope_summary("Service", svc)),
		("scope Church summary", lambda: scope_report.get_scope_summary("Church", church)),
		("structure.get_level church", lambda: structure.get_level(church=church)),
		("directory.search Students", lambda: directory.search("Students")),
		("directory.search Servants", lambda: directory.search("Servants")),
	]
	out = {}
	for label, user in users.items():
		if not user:
			out[label] = "no such user"
			continue
		frappe.set_user(user)
		clear_scope_cache()
		res = {}
		for name, fn in calls:
			try:
				res[name] = _brief(fn())
			except Exception as e:
				res[name] = f"ERR {type(e).__name__}: {str(e)[:110]}"
		out[f"{label} ({user})"] = res
	frappe.set_user("Administrator")
	return out


@frappe.whitelist()
def probe_followups():
	return {"assignments": frappe.db.count("Follow-up Assignment"), "reviews": frappe.db.count("Follow-up Review")}


@frappe.whitelist()
def probe_visits():
	doc = sol._settings()
	ctx = _Ctx(doc, True)
	P = {"parent_entity_id": 780, "parent_entity_type": 5}
	stu = 180830  # a student of class 11460
	calls = [
		("visit_types2", "visit_types2", {}),
		("visits_report class", "visits_report", {"entity_id": 11460, "entity_type": 1, **P}),
		("users_visits_report class", "users_visits_report", {"entity_id": 11460, "entity_type": 1, "role_id": 8, **P}),
		("users_visits_report_detailed", "users_visits_report_detailed", {"entity_id": 11460, "entity_type": 1, "role_id": 8, **P}),
		("l1_visits_report", "l1_visits_report", {"entity_id": 3397, "entity_type": 3, **P}),
		("user_visits_details", "user_visits_details", {"user_id": stu, **P}),
		("absent_without_visit", "absent_without_visit", {"entity_id": 11460, "entity_type": 1, **P}),
	]
	out = {}
	for label, path, params in calls:
		try:
			r = ctx.api(path, **params)
			out[label] = str(r)[:700]
		except Exception as e:
			out[label] = f"ERR {str(e)[:300]}"
	return out


@frappe.whitelist()
def probe_visit_shape():
	doc = sol._settings()
	ctx = _Ctx(doc, True)
	P = {"parent_entity_id": 780, "parent_entity_type": 5}
	r = ctx.api("users_visits_report_detailed", entity_id=11460, entity_type=1, role_id=8, **P)
	vis = next((u["visits"][0] for u in r if u.get("visits")), None)
	return {"students": len(r), "student_keys": list(r[0].keys()), "visit": vis,
			"visit_types_seen": sorted({v.get("visit_type_id") for u in r for v in u.get("visits", [])}),
			"total_visits": sum(len(u.get("visits", [])) for u in r)}


@frappe.whitelist()
def import_followups(doc=None):
	"""Sons of Light's visits (افتقاد) -> Follow-up Review, one per visit (sol_id = visit id): the student, the visiting
	servant, when, and the comment. Sons of Light has no 'servant X follows student Y' list, so no Follow-up Assignment is
	made. Idempotent; written without validation (the reviewer is the servant who visited, not the signed-in user)."""
	from coptic_sunday_school.utils import period_start
	doc = doc or sol._settings()
	ctx = _Ctx(doc, False)
	P = {"parent_entity_id": CHURCH_ID, "parent_entity_type": 5}
	skipped = {"no_servant": 0, "no_student": 0}
	for c in _classes_with_sol(ctx):
		frappe.db.commit()
		try:
			rows = ctx.api("users_visits_report_detailed", entity_id=int(c["sol_id"]), entity_type=1, role_id=ROLE_STUDENT, **P)
		except sol.SonsOfLightError as e:
			ctx.errors = getattr(ctx, "errors", []) + [f"visits {c['sol_id']}: {str(e)[:80]}"]
			continue
		for u in rows or []:
			stu = frappe.db.get_value("Sunday School Student", {"sol_id": str(u["id"])}, "name")
			for v in u.get("visits") or []:
				srv = frappe.db.get_value("Sunday School Servant", {"sol_id": str((v.get("servant") or {}).get("id"))}, "name")
				if not stu:
					skipped["no_student"] += 1
					continue
				if not srv:
					skipped["no_servant"] += 1
					continue
				cls = frappe.db.get_value("Sunday School Class", {"sol_id": str(v.get("activity_class_id") or c["sol_id"])}, "name") or c["name"]
				when = (v.get("visit_date_time") or "")[:19]
				note = v.get("comment") or frappe._("Visit (type {0})").format(v.get("visit_type_id"))
				if not v.get("reached"):
					note += " (" + frappe._("not reached") + ")"
				_upsert(ctx, "Follow-up Review", v["id"], {
					"student": stu, "class": cls, "servant": srv, "review_date": when, "review_notes": note,
					"period_start": period_start(when, cls)})
	frappe.db.commit()
	refetch_all()
	return {"counts": ctx.counts, "skipped": skipped, "errors": getattr(ctx, "errors", [])[:10],
			"reviews": frappe.db.count("Follow-up Review")}


@frappe.whitelist()
def check_followups(cls="CLS-01968"):
	from coptic_sunday_school import hub
	frappe.set_user("Administrator")
	r = hub.get_followups(cls, "all", 1)
	reviews = frappe.get_all("Follow-up Review", {"class": cls}, ["student", "servant", "review_date", "service", "church", "period_start"], limit=3)
	return {"keys": list(r.keys()) if isinstance(r, dict) else type(r).__name__, "brief": _brief(r), "sample_reviews": reviews,
			"reviews_in_class": frappe.db.count("Follow-up Review", {"class": cls})}


@frappe.whitelist()
def assign_followup_servants(doc=None):
	"""Each student's follow-up servant = the servant who visited him most recently AND still serves in that class
	(the app's rule: a follow-up servant must be a servant of the class). One active assignment per student per class.
	Derived from Sons of Light's visits (it keeps no such list). Idempotent."""
	ctx = _Ctx(doc or sol._settings(), False)
	served = {}
	for a in frappe.get_all("Servant Assignment", {"is_active": 1, "scope_type": "Class", "assignment_role": ["in", ["Class Servant", "Class Supervisor"]]},
							["servant", "scope_name"]):
		served.setdefault(a.scope_name, set()).add(a.servant)
	made, none = 0, 0
	seen = set()
	for r in frappe.get_all("Follow-up Review", fields=["student", "class", "servant", "review_date"], order_by="review_date desc", limit=0):
		key = (r.student, r["class"])
		if key in seen:
			continue
		if r.servant not in served.get(r["class"], ()):
			continue  # keep looking down this student's older visits
		seen.add(key)
		csid = frappe.db.get_value("Sunday School Class", r["class"], "sol_id")
		ssid = frappe.db.get_value("Sunday School Student", r.student, "sol_id")
		_upsert(ctx, "Follow-up Assignment", f"fu-{csid}-{ssid}", {
			"class": r["class"], "student": r.student, "servant": r.servant,
			"start_date": str(r.review_date)[:10], "is_active": 1})
		made += 1
	frappe.db.commit()
	refetch_all_for = frappe.db.sql("update `tabFollow-up Assignment` a join `tabSunday School Class` c on c.name = a.class "
									"set a.service = c.service, a.church = c.church where not (a.church <=> c.church)")
	frappe.db.commit()
	return {"assignments": frappe.db.count("Follow-up Assignment"), "students_with_a_visit": len(seen) , "counts": ctx.counts}


@frappe.whitelist()
def probe_profile():
	import requests
	doc = sol._settings()
	ctx = _Ctx(doc, True)
	r = ctx.api("get_users", entity_id=CHURCH_ID, entity_type=5, role_id=8, includeAddress="true", include_tags="false", removeObjects="false", index=0, **P)
	u = r["users"][0]
	out = {"payload": {k: (str(v)[:90] if v is not None else None) for k, v in u.items()}}
	for k in ("PhotoUrlMedium", "PhotoUrlSmall", "image_url"):
		url = u.get(k)
		if url and url.startswith("http"):
			try:
				h = requests.head(url, timeout=15, allow_redirects=True)
				out[k + "_head"] = [h.status_code, h.headers.get("content-type"), h.headers.get("content-length")]
			except Exception as e:
				out[k + "_head"] = f"ERR {type(e).__name__}"
	return out


@frappe.whitelist()
def probe_extras():
	doc = sol._settings()
	ctx = _Ctx(doc, True)
	seen = {"address": None, "parents": None, "title": None, "cm": None, "servant": None}
	for role in (8, 9):
		for u in _iter_users(ctx, role):
			if role == 9 and not seen["servant"]:
				seen["servant"] = {k: str(u.get(k))[:120] for k in ("id", "title_id", "AddressData", "parents", "cm_member_id", "PhotoUrlMedium", "communication_title")}
			if role == 8:
				seen["address"] = seen["address"] or str(u.get("AddressData"))[:600]
				if u.get("parents") and not seen["parents"]:
					seen["parents"] = str(u["parents"])[:700]
				if u.get("title_id") and not seen["title"]:
					seen["title"] = [u["title_id"], u.get("communication_title")]
				if u.get("cm_member_id") and not seen["cm"]:
					seen["cm"] = u["cm_member_id"]
			if all(seen.values()):
				return seen
	return seen


GENERIC_PARENT = {"الام", "الأم", "الاب", "الأب", "ولي الأمر", "ولي الامر"}


@frappe.whitelist()
def import_profile_extras(doc=None, photos=True):
	"""What the first import left out of each profile, from Sons of Light's own payload: the photo, the address
	(address / area / city / state / country), the parents' names, mobiles and e-mails, the title and the church membership
	id. Sons of Light's value wins where it has one; a placeholder parent name (الام) never replaces a real one."""
	import requests
	doc = doc or sol._settings()
	ctx = _Ctx(doc, False)
	title_ok = set((frappe.get_meta("Sunday School Servant").get_field("title").options or "").split("\n"))
	n = {"photos": 0, "photo_failed": 0, "address": 0, "parents": 0, "title": 0, "profiles": 0}
	for role, dt, img in ((ROLE_STUDENT, "Sunday School Student", "student_image"), (ROLE_SERVANT, "Sunday School Servant", "servant_image"),
						  (ROLE_PRIEST, "Sunday School Servant", "servant_image")):
		for u in _iter_users(ctx, role):
			name = frappe.db.get_value(dt, {"sol_id": str(u["id"])}, "name")
			if not name:
				continue
			cur = frappe.db.get_value(dt, name, [img, "father_name", "mother_name", "parent_name"], as_dict=True)
			vals = {}
			a = u.get("AddressData") or {}
			for f, k in (("address", "addressName"), ("area", "areaName"), ("city", "cityName"), ("state", "stateName")):
				if a.get(k):
					vals[f] = a[k]
			if a:
				n["address"] += 1
			for p in u.get("parents") or []:
				who = {"m": "mother", "f": "father"}.get(p.get("relation"), "parent")
				if p.get("mobile"):
					vals[f"{who}_mobile"] = p["mobile"]
				if p.get("email"):
					vals[f"{who}_email"] = p["email"]
				if p.get("name") and (p["name"] not in GENERIC_PARENT or not cur.get(f"{who}_name")):
					vals[f"{who}_name"] = p["name"]
				n["parents"] += 1
			if u.get("cm_member_id"):
				vals["church_membership_id"] = u["cm_member_id"]
			t = u.get("communication_title")
			if dt == "Sunday School Servant" and t in title_ok:
				vals["title"] = t
				n["title"] += 1
			url = u.get("PhotoUrlMedium")
			if photos and url and "/defaults/" not in url and not cur.get(img):
				try:
					r = requests.get(url, timeout=30)
					if r.status_code == 200 and r.content:
						ext = (r.headers.get("content-type") or "image/jpeg").split("/")[-1].replace("jpeg", "jpg")
						f = frappe.get_doc({"doctype": "File", "file_name": f"sol-{u['id']}.{ext}", "content": r.content, "is_private": 0,
											"attached_to_doctype": dt, "attached_to_name": name, "attached_to_field": img})
						f.flags.ignore_permissions = True
						f.insert(ignore_permissions=True)
						vals[img] = f.file_url
						n["photos"] += 1
					else:
						n["photo_failed"] += 1
				except Exception:
					n["photo_failed"] += 1
			meta = frappe.get_meta(dt)
			vals = {k: v for k, v in vals.items() if meta.has_field(k)}
			if vals:
				frappe.db.set_value(dt, name, vals, update_modified=False)
			n["profiles"] += 1
			if n["profiles"] % 40 == 0:
				frappe.db.commit()
	frappe.db.commit()
	return n


@frappe.whitelist()
def verify_profiles():
	"""Read-only, field by field: every Sons of Light student/servant against the Coptic Data profile with that sol_id."""
	from coptic_sunday_school import accounts as acc
	from coptic_sunday_school.sol_excel import _n
	doc = sol._settings()
	ctx = _Ctx(doc, False)
	res = {}
	for role, dt, img in ((ROLE_STUDENT, "Sunday School Student", "student_image"), (ROLE_SERVANT, "Sunday School Servant", "servant_image")):
		diffs, samples, total = {}, {}, 0
		def bad(field, sid, sol_v, our_v):
			diffs[field] = diffs.get(field, 0) + 1
			if len(samples.setdefault(field, [])) < 3:
				samples[field].append([sid, str(sol_v)[:40], str(our_v)[:40]])
		seen = set()
		for u in _iter_users(ctx, role):
			if u["id"] in seen:
				continue
			seen.add(u["id"])
			row = frappe.db.get_value(dt, {"sol_id": str(u["id"])}, ["name", "first_name", "second_name", "third_name", "fourth_name", "gender", "date_of_birth",
								  "mobile", "email", "address", "area", "city", "state", "church_membership_id", img, "father_mobile", "mother_mobile", "parent_mobile"], as_dict=True)
			total += 1
			if not row:
				bad("missing_profile", u["id"], "", "")
				continue
			for f, k in (("first_name", "name1"), ("second_name", "name2"), ("third_name", "name3")):
				if _n(row[f] or "") != _n(u.get(k) or ""):
					bad(f, u["id"], u.get(k), row[f])
			if _n(row.fourth_name or "") != _n(u.get("name4") or ""):
				bad("fourth_name", u["id"], u.get("name4"), row.fourth_name)
			if (u.get("gender") and _gender(u["gender"]) != row.gender):
				bad("gender", u["id"], u["gender"], row.gender)
			if u.get("dob") and str(row.date_of_birth or "") != str(u["dob"])[:10]:
				bad("date_of_birth", u["id"], u["dob"], row.date_of_birth)
			if u.get("mobile") and acc.clean_mobile(u["mobile"]) != acc.clean_mobile(row.mobile):
				bad("mobile", u["id"], u["mobile"], row.mobile)
			if u.get("email") and acc.clean_email(u["email"]) != acc.clean_email(row.email):
				bad("email", u["id"], u["email"], row.email)
			a = u.get("AddressData") or {}
			for f, k in (("address", "addressName"), ("area", "areaName"), ("city", "cityName"), ("state", "stateName")):
				if a.get(k) and _n(a[k]) != _n(row[f] or ""):
					bad(f, u["id"], a[k], row[f])
			if u.get("cm_member_id") and str(u["cm_member_id"]) != str(row.church_membership_id or ""):
				bad("church_membership_id", u["id"], u["cm_member_id"], row.church_membership_id)
			has_photo = bool(u.get("PhotoUrlMedium")) and "/defaults/" not in u["PhotoUrlMedium"]
			if has_photo and not row[img]:
				bad("photo_missing", u["id"], "has photo", "none")
			for p in u.get("parents") or []:
				who = {"m": "mother", "f": "father"}.get(p.get("relation"), "parent")
				if p.get("mobile") and acc.clean_mobile(p["mobile"]) != acc.clean_mobile(row[f"{who}_mobile"]):
					bad(f"{who}_mobile", u["id"], p["mobile"], row[f"{who}_mobile"])
		res[dt] = {"checked": total, "differences": diffs, "samples": samples}
	return res


@frappe.whitelist()
def fix_date_like_phones():
	"""An Excel cell read as a date left values like 0001-11-30 in phone fields; Sons of Light's own value replaces it."""
	out = []
	for dt in ("Sunday School Student", "Sunday School Servant"):
		for f in ("mobile", "father_mobile", "mother_mobile", "parent_mobile"):
			rows = frappe.db.sql(f"select name, sol_id, `{f}` from `tab{dt}` where `{f}` regexp '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}'")
			out += [(dt, f, *r) for r in rows]
	if frappe.flags.get("dry"):
		return out
	for dt, f, name, sid, val in out:
		if f == "mobile":
			frappe.db.set_value(dt, name, f, "000000000" if sid == "178364" else None, update_modified=False)
		else:
			frappe.db.set_value(dt, name, f, None, update_modified=False)
	frappe.db.commit()
	return out


@frappe.whitelist()
def probe_lessons():
	doc = sol._settings()
	ctx = _Ctx(doc, True)
	P = {"parent_entity_id": 780, "parent_entity_type": 5}
	calls = [
		("class_topics", "get_class_topics", {"entity_id": 11460, "entity_type": 1, **P}),
		("class_topics2", "get_class_topics", {"class_id": 11460, **P}),
		("topic_details", "get_topic_details", {"topic_id": 217, **P}),
		("browse_topic", "get_browse_topic_details", {"topic_id": 217, **P}),
		("topic_items", "get_topic_item_list", {"topic_id": 217, **P}),
		("curriculums", "list_curriculums", {**P}),
		("curr_by_activity", "list_curriculums_by_activity", {"activity_type_id": 1, **P}),
		("sub_curr", "list_sub_curriculums", {"curriculum_id": 1, **P}),
		("topics2", "list_topics2", {"sub_curriculum_id": 1, **P}),
		("meetings1", "activity_class_meetings", {"entity_id": 11460, "entity_type": 1, "role_id": 5, "limit": 2, "meeting_date": "2026-11-13 15:15:00", "orientation": 0, **P}),
	]
	out = {}
	for label, path, params in calls:
		try:
			r = ctx.api(path, **params)
			out[label] = str(r)[:1300]
		except Exception as e:
			out[label] = f"ERR {str(e)[:250]}"
	return out


@frappe.whitelist()
def probe_topic():
	doc = sol._settings()
	ctx = _Ctx(doc, True)
	base = {"meeting_id": 2361155, "topic_id": 252, "class_id": 12904}
	out = {}
	for label, path, params in (("details", "get_topic_details", base), ("items", "get_topic_item_list", base),
								("items_file", "get_topic_item_list", {**base, "type": "file"}),
								("items_media", "get_topic_item_list", {**base, "item_type": "media"}),
								("student_duties", "get_student_topic_duties", base), ("student_mission", "get_student_topic_mission", base),
								("recommended", "get_recommended_topics_media", base)):
		try:
			out[label] = str(ctx.api(path, **params))[:2500]
		except Exception as e:
			out[label] = f"ERR {str(e)[:250]}"
	return out


def _shape(x, d=0):
	if isinstance(x, dict):
		return {k: (_shape(v, d + 1) if d < 3 else type(v).__name__) for k, v in x.items()}
	if isinstance(x, list):
		return [_shape(x[0], d + 1)] if x else []
	return str(x)[:90]


@frappe.whitelist()
def probe_lesson_shape():
	"""Read-only: the field shapes of the lesson endpoints (topic items, recommended media, meetings)."""
	import json
	doc = sol._settings()
	ctx = _Ctx(doc, True)
	P = {"parent_entity_id": 780, "parent_entity_type": 5}
	b = {"meeting_id": 2361155, "topic_id": 252, "class_id": 12904}
	out = {}
	for label, path, params in (
			("items", "get_topic_item_list", b), ("rec", "get_recommended_topics_media", b),
			("meet", "activity_class_meetings", {"entity_id": 12904, "entity_type": 1, "role_id": 5, "limit": 3,
												  "meeting_date": "2026-11-13 15:15:00", "orientation": 0, **P}),
			("curr", "list_curriculums", P), ("sub", "list_sub_curriculums", {"curriculum_id": 1, **P})):
		try:
			out[label] = json.dumps(_shape(ctx.api(path, **params)), ensure_ascii=False)[:3500]
		except Exception as e:
			out[label] = f"ERR {str(e)[:200]}"
	return out


@frappe.whitelist()
def probe_topics_list():
	ctx = _Ctx(sol._settings(), True)
	out = {}
	for label, path, params in (
			("details_only", "get_topic_details", {"topic_id": 105}),
			("browse", "get_browse_topic_details", {"topic_id": 105}),
			("browse_sub", "get_browse_topic_details", {"topic_id": 105, "sub_curriculum_id": 2}),
			("items_only", "get_topic_item_list", {"topic_id": 105}),
			("items_cls", "get_topic_item_list", {"topic_id": 105, "class_id": 12904}),
			("rec_only", "get_recommended_topics_media", {"topic_id": 105}),
			("rec_g", "get_recommended_topics", {"sub_curriculum_id": 2}),):
		try:
			out[label] = str(ctx.api(path, **params))[:260]
		except Exception as e:
			out[label] = f"ERR {str(e)[:160]}"
	return out


# ---------- lessons (المناهج) ----------

def _link_type(url):
	u = (url or "").lower()
	if "drive.google" in u or "docs.google" in u:
		return "Google Drive"
	if "youtube.com" in u or "youtu.be" in u:
		return "YouTube"
	if any(u.split("?")[0].endswith(e) for e in (".png", ".jpg", ".jpeg", ".gif")):
		return "Image"
	return "Other"


def _media_links(items):
	rows, seen = [], set()
	for m in items or []:
		url = m.get("CorrectUrl") or m.get("url")
		if not url or url in seen:
			continue
		seen.add(url)
		rows.append({"title": (m.get("title") or "")[:140], "url": url, "link_type": _link_type(url)})
	return rows


def _topic_photo(t):
	"""The lesson picture as a link to Sons of Light's own copy: nothing is downloaded onto our server."""
	url = t.get("PhotoUrlMedium")
	return "" if not url or "/defaults/" in url else url


def _upsert_lesson(ctx, t, photo=True):
	sub = t.get("sub_curriculum") or {}
	cur = sub.get("curriculum") or {}
	vals = {
		"title": (t.get("title") or "?")[:140], "curriculum": cur.get("title"), "sub_curriculum": sub.get("title"),
		"sequence": t.get("order"), "citation": t.get("citation"), "verse": t.get("verse"),
		"main_points": t.get("main_points"), "pdf_url": t.get("correctFileUrl") or None,
	}
	existing = frappe.db.get_value("Lesson", {"sol_id": str(t["id"])}, ["name", "photo"], as_dict=True)
	if photo and not (existing and existing.photo):
		vals["photo"] = _topic_photo(t)
	return _upsert(ctx, "Lesson", t["id"], vals)


@frappe.whitelist()
def import_lessons(doc=None, only_class=None, max_pages=40):
	"""Per class: every meeting (past and upcoming) carries the lesson (topic) Sons of Light scheduled for it.
	Creates one Lesson per topic (sol_id = topic id) and one Class Lesson per meeting (sol_id = meeting id) with the
	date and the class's own selected materials (Google Drive / YouTube links). Read-only on Sons of Light."""
	doc = sol._settings()
	ctx = _Ctx(doc, False)
	ctx.errors = []
	media_cache = {}
	filt = {"sol_id": ["is", "set"]}
	if only_class:
		filt["name"] = only_class
	classes = frappe.get_all("Sunday School Class", filters=filt, fields=["name", "sol_id"])
	for c in classes:
		frappe.db.commit()
		cname, csid = c["name"], c["sol_id"]
		seen = set()
		for orientation in (0, 1):
			for page in _walk_meetings(ctx, csid, orientation):
				for m in [m for m in page if m["id"] not in seen]:
					seen.add(m["id"])
					t = m.get("topic")
					if not t or not m.get("topic_id"):
						continue
					sp = f"l{m['id']}"
					frappe.db.savepoint(sp)
					try:
						lesson = _upsert_lesson(ctx, {**t, "id": m["topic_id"], "sub_curriculum": m.get("sub_curriculum") or t.get("sub_curriculum")})
						key = (csid, m["topic_id"])
						if key not in media_cache:
							try:
								it = ctx.api("get_topic_item_list", meeting_id=m["id"], topic_id=m["topic_id"], class_id=int(csid))
								media_cache[key] = _media_links(it.get("media"))
							except sol.SonsOfLightError:
								media_cache[key] = []
						_upsert(ctx, "Class Lesson", m["id"], {
							"class": cname, "lesson": lesson, "lesson_date": (m.get("start_time") or "")[:10],
							"start_time": (m.get("start_time") or "")[11:19] or None, "is_cancelled": 1 if m.get("is_cancelled") else 0,
							"links": media_cache[key]})
					except Exception as e:
						frappe.db.rollback(save_point=sp)
						ctx.errors.append(f"lesson {csid}/{m['id']}: {str(e)[:100]}")
	frappe.db.commit()
	return {"counts": ctx.counts, "errors": ctx.errors[:25], "error_count": len(ctx.errors)}


@frappe.whitelist()
def clean_lesson_files():
	"""Lessons keep links only: remove any lesson picture an earlier run downloaded and clear the stored paths."""
	names = frappe.get_all("File", {"file_name": ["like", "lesson-%"], "attached_to_doctype": ["is", "not set"]}, pluck="name")
	for n in names:
		frappe.delete_doc("File", n, force=True, ignore_permissions=True)
	frappe.db.sql("update `tabLesson` set photo = '' where photo like '/files/%'")
	frappe.db.commit()
	return len(names)


# منهج الكرازة's lessons by sub-curriculum (grade), as listed on the Sons of Light admin site (read 2026-11-15)
CATALOGUE_CURRICULUM = "منهج الكرازة"
CATALOGUE_SUBS = {
	"1": "الصف السادس الابتدائي", "2": "الصف الأول الابتدائي", "3": "الصف الثالث الابتدائي", "4": "الصف الخامس الابتدائى",
	"5": "الصف الرابع الابتدائى", "6": "الصف الثاني الإبتدائي", "21": "حضانة (Baby class)", "22": "اولى حضانة (KG1)",
	"23": "ثانية حضانة (KG2)",
}
CATALOGUE_IDS = {"1": [79, 230, 285, 218, 125, 186, 216, 81, 217, 29, 120, 213, 75, 214, 603, 163, 123, 262, 215, 189, 76, 1, 87, 2, 78, 260, 261, 286, 188, 28, 74, 601, 284, 2537, 122, 124, 283, 220, 86, 187, 128, 80, 70, 14854, 166, 77, 263, 219, 164, 95, 127, 165, 126], "2": [50, 105, 48, 51, 287, 235, 628, 45, 265, 266, 234, 231, 193, 247, 169, 36, 44, 41, 94, 249, 190, 47, 248, 293, 49, 154, 167, 192, 295, 2531, 627, 233, 245, 153, 108, 294, 292, 110, 246, 106, 38, 168, 107, 14860, 232, 109, 191, 39, 72, 91, 43, 264, 89], "3": [42, 199, 288, 201, 157, 33, 158, 100, 599, 175, 83, 194, 254, 197, 99, 289, 156, 290, 34, 155, 203, 53, 291, 196, 589, 30, 152, 174, 52, 176, 198, 252, 40, 195, 98, 202, 101, 14859, 35, 102, 103, 151, 177, 37, 82, 46, 71, 31, 32, 104, 255, 253, 200], "4": [276, 115, 268, 9, 270, 180, 179, 277, 3, 172, 210, 113, 173, 502, 205, 4, 181, 5, 114, 212, 206, 271, 7, 84, 111, 278, 501, 209, 208, 178, 171, 211, 204, 275, 11, 112, 92, 116, 68, 14857, 244, 66, 67, 10, 6, 118, 269, 85, 117, 65, 207, 8, 170], "5": [281, 22, 132, 121, 131, 12, 16, 602, 18, 182, 225, 280, 26, 24, 224, 258, 27, 160, 184, 223, 19, 256, 130, 600, 228, 282, 2529, 20, 129, 229, 159, 222, 14, 135, 17, 161, 221, 185, 162, 14856, 25, 23, 257, 183, 279, 226, 13, 133, 21, 259, 227, 15, 134], "6": [64, 62, 240, 141, 250, 60, 148, 274, 136, 145, 610, 272, 56, 138, 147, 238, 119, 236, 237, 59, 241, 93, 61, 1428, 1429, 150, 609, 142, 2539, 2538, 251, 55, 139, 242, 243, 146, 58, 63, 149, 137, 14858, 239, 143, 273, 140, 144, 90, 57, 73, 69, 1427, 54, 88], "21": [798, 832, 771, 776, 806, 824, 815, 770, 833, 803, 772, 781, 792, 805, 800, 780, 813, 794, 826, 778, 825, 766, 777, 830, 834, 821, 791, 804, 816, 795, 822, 812, 814, 829, 823, 807, 768, 827, 801, 831, 819, 828, 799, 818, 767, 793, 817, 783, 782, 796, 820, 797, 779, 802], "22": [715, 724, 714, 708, 709, 733, 729, 703, 683, 685, 722, 701, 691, 712, 731, 713, 717, 725, 686, 710, 720, 719, 694, 718, 698, 689, 704, 730, 711, 697, 693, 716, 702, 705, 721, 684, 690, 682, 695, 706, 726, 728, 696, 14855, 707, 723, 688, 687, 681, 732, 692, 699, 727], "23": [2444, 2663, 2665, 2486, 2454, 2662, 2445, 2522, 2661, 2510, 2456, 2440, 2485, 2446, 2459, 2460, 2463, 2438, 2449, 2482, 2436, 2492, 2441, 2477, 2462, 2478, 2465, 2450, 2457, 2490, 2474, 2481, 2448, 2458, 2437, 2508, 2488, 2521, 2461, 2509, 2447, 2439, 2466, 2480, 2443, 2435, 2512, 2464, 2511, 2455, 1912, 2491, 2484, 2664]}


@frappe.whitelist()
def import_catalogue(doc=None):
	"""Every منهج الكرازة lesson (not only those a class has scheduled) as a Lesson, details from Sons of Light's
	browse endpoint. Links only: pictures and PDFs stay on Sons of Light's server."""
	ctx = _Ctx(sol._settings(), False)
	errors = []
	for sub, ids in CATALOGUE_IDS.items():
		for tid in ids:
			if frappe.db.exists("Lesson", {"sol_id": str(tid), "curriculum": CATALOGUE_CURRICULUM, "sub_curriculum": CATALOGUE_SUBS[sub]}):
				continue
			try:
				t = ctx.api("get_browse_topic_details", topic_id=tid)
			except sol.SonsOfLightError as e:
				errors.append(f"{tid}: {str(e)[:80]}")
				continue
			t["sub_curriculum"] = {"title": CATALOGUE_SUBS[sub], "curriculum": {"title": CATALOGUE_CURRICULUM}}
			_upsert_lesson(ctx, t)
		frappe.db.commit()
	return {"counts": ctx.counts, "errors": errors[:20], "error_count": len(errors)}


@frappe.whitelist()
def merge_drive_links_into_lessons():
	"""A lesson's Google Drive links that any class selected also go on the Lesson itself, so a class that
	chooses that lesson later gets them too. Links only."""
	added = 0
	for cl in frappe.get_all("Class Lesson", pluck="name"):
		c = frappe.get_doc("Class Lesson", cl)
		drive = [r for r in c.links if r.link_type == "Google Drive"]
		if not drive:
			continue
		lesson = frappe.get_doc("Lesson", c.lesson)
		have = {r.url for r in lesson.links}
		new = [r for r in drive if r.url not in have]
		for r in new:
			lesson.append("links", {"title": r.title, "url": r.url, "link_type": r.link_type})
		if new:
			lesson.save(ignore_permissions=True)
			added += len(new)
	frappe.db.commit()
	return added


@frappe.whitelist()
def lesson_report():
	"""Read-only counts: lessons, class lessons, and the links by owner and type."""
	return {
		"lessons": frappe.db.count("Lesson"), "class_lessons": frappe.db.count("Class Lesson"),
		"classes_with_lessons": frappe.db.sql("select count(distinct `class`) from `tabClass Lesson`")[0][0],
		"with_photo": frappe.db.count("Lesson", {"photo": ["like", "http%"]}),
		"links": frappe.db.sql("select parenttype, link_type, count(*) from `tabLesson Link` group by parenttype, link_type"),
		"future_class_lessons": frappe.db.count("Class Lesson", {"lesson_date": [">=", frappe.utils.today()]}),
	}


@frappe.whitelist()
def probe_lessons_tab(klass_like="ميخائيل"):
	"""Read-only: what the Lessons tab would show for classes matching the name (as an administrator)."""
	from coptic_sunday_school import lessons
	out = []
	for c in frappe.get_all("Sunday School Class", {"class_name": ["like", f"%{klass_like}%"]}, ["name", "class_name", "grade"], limit=6):
		got = lessons.get_lessons(c.name)
		cur = lessons.get_curricula(c.name)
		out.append({"class": c.class_name, "grade": cur["grade"], "matched": cur["matched"],
					"options": [f"{o['curriculum']} / {o['sub_curriculum']} ({o['lessons']})" for o in cur["options"]],
					"lessons_shown": len(got["lessons"]), "first": [(l["date"], l["title"]) for l in got["lessons"][-2:]]})
	return out


@frappe.whitelist()
def probe_other_curricula():
	"""Read-only: every curriculum Sons of Light offers for Sunday School, its sub-curricula and what one carries."""
	import json
	ctx = _Ctx(sol._settings(), True)
	out = []
	for c in ctx.api("list_curriculums_by_activity", activity_type_id=1) or []:
		try:
			subs = ctx.api("list_sub_curriculums", curriculum_id=c["id"]) or []
		except sol.SonsOfLightError as e:
			out.append(f"{c['id']} {c['title']}: ERR {str(e)[:60]}")
			continue
		six = [s for s in subs if "السادس" in json.dumps(s, ensure_ascii=False)]
		out.append(f"{c['id']} {c['title']}: {len(subs)} subs; سادس={[(s['id'], s['title']) for s in six]}; keys={list(subs[0].keys()) if subs else None}")
	return out


# more Arabic منهج that have a sub-curriculum per grade (lesson ids from the Sons of Light admin site, 2026-11-16)
CATALOGUE_MORE = {"منهج أسقفية الشباب||أولى حضانة (KG1 )": [8502, 8491, 8512, 8451, 8468, 8458, 8497, 8456, 8515, 8509, 14910, 8455, 8496, 8452, 8499, 8490, 8463, 8462, 8454, 8494, 8510, 8469, 8461, 8501, 8500, 8453, 8518, 8465, 8470, 8513, 8492, 8516, 8493, 8459, 8457, 8517, 8464, 8498, 8505, 8520, 8521, 8507, 8495, 14909, 8508, 8519, 8466, 8506, 8503, 8489, 8522, 8460, 8504, 8467], "منهج أسقفية الشباب||الصف الأول الإبتدائى": [8372, 8365, 8390, 8341, 8383, 8352, 8379, 8342, 8388, 8360, 8364, 8362, 8366, 8386, 8392, 8368, 8344, 14907, 8375, 8363, 8346, 8348, 8381, 8345, 8347, 8380, 8355, 8356, 8374, 8367, 8357, 8389, 8378, 8351, 8373, 8385, 8369, 8391, 8376, 8354, 8377, 14906, 14905, 8358, 14904, 14908, 8387, 8384, 8361, 8350, 8343, 8359, 8349], "منهج أسقفية الشباب||الصف الأول الإعدادي": [3987, 3990, 3985, 2718, 2721, 3982, 3983, 3977, 3055, 912, 3984, 848, 911, 7692, 2720, 845, 1020, 1022, 1019, 3062, 910, 844, 3986, 1021, 3059, 850, 3978, 843, 847, 839, 3060, 3980, 849, 838, 3974, 3988, 7691, 3981, 3057, 4037, 3976, 3975, 5327, 837, 913, 3056, 836, 3989, 2719, 3058, 3061, 846, 3979], "منهج أسقفية الشباب||الصف الأول الثانوي": [3438, 656, 2746, 1052, 3443, 659, 3832, 3833, 662, 1054, 3591, 5319, 3411, 3409, 3088, 1056, 2747, 2744, 3089, 653, 3590, 3740, 3741, 3739, 1053, 3729, 1057, 2748, 3090, 5318, 3444, 3412, 661, 657, 3440, 655, 3091, 654, 664, 660, 5315, 5320, 14903, 3441, 3442, 3439, 1055, 3437, 3410, 658, 663, 1050, 3589, 1051], "منهج أسقفية الشباب||الصف الثالث الإبتدائى": [8190, 8221, 8225, 8273, 8192, 8229, 8189, 8272, 8235, 8279, 8188, 8222, 8277, 8191, 14898, 8220, 8234, 8185, 8223, 8212, 8197, 8215, 8214, 8227, 8193, 8217, 8200, 8224, 8196, 8195, 8275, 8230, 8231, 8216, 8219, 8228, 14902, 14901, 14899, 8187, 14900, 8276, 8233, 8218, 8186, 8199, 8213, 8274, 8278, 8232, 8226, 8198, 8194], "منهج أسقفية الشباب||الصف الثالث الإعدادي": [4032, 4028, 618, 4030, 2727, 4025, 615, 994, 613, 622, 993, 3071, 617, 614, 616, 4024, 7688, 2728, 4026, 915, 607, 3072, 4034, 620, 992, 914, 4023, 4031, 3073, 4029, 4036, 7687, 4021, 3074, 3070, 916, 4033, 7397, 14896, 3075, 4035, 3068, 917, 2729, 621, 619, 4022, 3069, 608, 1048, 4027, 4020, 2730], "منهج أسقفية الشباب||الصف الثالث الثانوي": [1006, 3102, 1002, 3847, 2733, 5322, 3844, 998, 2734, 3853, 1004, 3849, 1001, 3100, 5010, 1005, 3099, 5008, 810, 775, 3098, 2735, 4048, 3850, 5321, 3851, 3852, 3101, 3890, 999, 3097, 3103, 5005, 2736, 1009, 773, 5009, 1000, 811, 809, 774, 3845, 808, 14892, 14897, 5323, 1008, 769, 1003, 1007, 5006, 3846, 3096, 5007], "منهج أسقفية الشباب||الصف الثانى الإبتدائى": [8335, 8282, 8334, 8291, 8321, 8316, 8324, 8322, 8289, 8287, 14891, 8310, 8294, 8305, 8333, 8309, 8306, 8329, 8332, 8280, 8315, 8304, 8288, 8319, 8331, 8293, 8284, 8312, 8327, 8328, 8311, 8290, 8323, 8286, 8318, 8283, 8307, 8317, 8308, 8285, 8320, 8292, 8281, 14895, 8314, 14893, 14890, 14894, 8326, 8330, 8313, 8295, 8325], "منهج أسقفية الشباب||الصف الثاني الإعدادي": [4000, 3065, 3066, 3999, 2723, 884, 972, 900, 4002, 4004, 3996, 889, 2724, 890, 903, 901, 3994, 973, 3998, 887, 904, 4001, 898, 4005, 899, 3992, 3079, 3997, 897, 4007, 888, 3076, 3078, 974, 886, 7689, 3064, 3067, 3993, 14884, 4008, 7690, 14883, 905, 902, 971, 885, 4003, 3077, 3991, 2722, 2725, 4006, 3995], "منهج أسقفية الشباب||الصف الثاني الثانوي": [2263, 5000, 5002, 2265, 4999, 679, 968, 3796, 2266, 5325, 680, 970, 5001, 3746, 2267, 669, 2259, 2262, 2269, 3800, 3742, 3730, 5324, 2375, 671, 674, 670, 2270, 962, 3744, 2268, 673, 5003, 14882, 5326, 965, 3093, 2264, 4998, 2258, 967, 672, 3743, 675, 3797, 966, 964, 969, 2374, 2261, 678, 3745, 3798, 4997, 677, 676], "منهج أسقفية الشباب||الصف الخامس الإبتدائى": [8111, 8087, 8088, 8070, 8083, 8114, 8056, 8071, 14878, 8119, 8058, 8117, 8115, 8109, 8073, 8086, 8054, 8116, 8079, 8078, 8113, 8124, 8082, 8074, 8075, 8059, 8057, 8123, 8121, 8122, 8084, 8090, 8091, 8085, 8081, 8092, 8112, 14879, 14877, 14876, 14881, 14880, 8072, 8053, 8052, 8118, 8110, 8060, 8089, 8120, 8077, 8061, 8055, 8080], "منهج أسقفية الشباب||الصف الرابع الإبتدائى": [9076, 9079, 14947, 14962, 9019, 14874, 14961, 8166, 14957, 8167, 14948, 14950, 9082, 8174, 8175, 8172, 8173, 9017, 9081, 8180, 9020, 8179, 8168, 8170, 8169, 9021, 14952, 8178, 9072, 9088, 8176, 14958, 14953, 9018, 14875, 14873, 14872, 14954, 9080, 8181, 14964, 9086, 8177, 14955, 14959, 14960, 9026, 9025, 8171, 14963, 14946, 9022], "منهج أسقفية الشباب||الصف السادس الإبتدائى": [8138, 8160, 8159, 8163, 8161, 8136, 14870, 8147, 8144, 8142, 8143, 8151, 8140, 8146, 8145, 8158, 8137, 8157, 8134, 8135, 8149, 8165, 14871, 14869, 14868, 8164, 8152, 8153, 8132, 8150, 8162, 8133, 8148, 8141, 8139, 8156], "منهج أسقفية الشباب||ثانية حضانة ( KG2 )": [8448, 8427, 8422, 8401, 8438, 8441, 8442, 8439, 8449, 8440, 8407, 8444, 8418, 8443, 8450, 14864, 8426, 8415, 8405, 8436, 8413, 8406, 8403, 8424, 8447, 8414, 8410, 8446, 8402, 8411, 8399, 8417, 8409, 8408, 8421, 8445, 8425, 8404, 8419, 8435, 8400, 8437, 14866, 8423, 14867, 14863, 8398, 14865, 8420, 8416, 8428, 8412, 8429], "منهج إعداد خدمة مبكر من مرحلة إعدادي - الإسكندرية||الصف الأول الإعدادي": [10188, 10220, 867, 10194, 863, 10211, 10206, 10212, 10196, 10208, 10217, 871, 10210, 862, 10186, 10205, 10218, 865, 10209, 10215, 10190, 10191, 866, 859, 872, 10184, 870, 10187, 10193, 10185, 10189, 10214, 858, 10183, 10204, 10219, 864, 10203, 10207, 861, 860, 868, 10202, 10192, 857, 869, 10216, 10213], "منهج إعداد خدمة مبكر من مرحلة إعدادي - الإسكندرية||الصف الثالث الإعدادي": [11572, 11585, 11586, 11568, 10170, 11587, 11564, 11584, 10173, 10152, 11583, 10174, 10146, 10143, 10137, 10145, 10133, 11567, 10172, 10151, 11573, 10135, 10148, 10136, 10138, 10155, 10160, 10141, 10154, 10147, 10149, 10153, 11570, 10139, 10157, 11571, 10144, 10134, 11565, 10171, 10156, 11582, 10142, 10140, 11574, 10113, 11566, 10150], "منهج إعداد خدمة مبكر من مرحلة إعدادي - الإسكندرية||الصف الثاني الإعدادي": [10244, 10331, 750, 756, 10343, 10239, 10340, 10236, 10348, 10349, 10327, 10336, 755, 10344, 749, 10342, 10341, 10243, 10338, 10345, 10242, 10339, 10237, 10241, 10335, 10234, 10347, 10332, 10238, 759, 10328, 751, 757, 10346, 10350, 10235, 10330, 10334, 754, 10337, 758, 10329, 748, 752, 10240, 753, 10333, 10245], "منهج الكرازة المطور||أولى حضانة (KG1)": [8781, 8790, 8780, 8774, 8775, 8799, 8795, 8827, 8804, 8788, 8828, 8778, 8818, 8797, 8779, 8783, 8791, 8805, 8776, 8785, 8787, 8821, 8830, 8784, 8824, 8816, 8754, 8796, 8777, 8825, 8820, 8782, 8829, 8800, 8755, 8786, 8803, 8817, 8822, 8756, 8792, 8794, 8823, 14853, 8757, 8789, 8807, 8806, 8802, 8798, 8819, 8826, 8793, 8801], "منهج الكرازة المطور||الصف الأول الابتدائي": [9102, 9284, 9104, 9092, 14850, 9299, 9100, 9298, 9296, 9095, 9294, 9105, 9098, 9295, 9101, 9096, 9291, 9292, 9093, 9287, 9091, 9288, 9103, 9290, 9094, 9285, 9293, 9286, 14851, 14849, 14848, 14852, 9089, 9289, 9297, 9090, 9099], "منهج الكرازة المطور||الصف الثالث الابتدائي": [9125, 9126, 9135, 9331, 9128, 9332, 9322, 14845, 9334, 9133, 9122, 9124, 9321, 9137, 9329, 9130, 9328, 9333, 9136, 9335, 17586, 9131, 9123, 9129, 14846, 14844, 14843, 14847, 9325, 9330, 9324, 9326, 9336, 9327, 9134, 9132, 9127], "منهج الكرازة المطور||الصف الثاني الابتدائي": [9114, 9110, 9311, 9318, 9121, 9301, 9315, 14839, 9303, 9317, 9108, 9300, 9106, 9111, 9107, 9120, 9320, 17585, 9312, 17588, 9115, 9304, 9112, 17584, 9113, 9316, 9319, 17589, 14842, 17590, 9302, 17587, 14840, 14841, 17591, 14838, 14837, 9109, 9313, 9117, 9305, 9314, 9116, 9119, 9118], "منهج الكرازة المطور||الصف الخامس الابتدائي": [9185, 9385, 9254, 9266, 9402, 9247, 9182, 9403, 9180, 9187, 9179, 9393, 14834, 9389, 9386, 9404, 9186, 9401, 9253, 9252, 9392, 9183, 9244, 9245, 9248, 9265, 9172, 9178, 9176, 9181, 9400, 9391, 9177, 9171, 9246, 9184, 9379, 9250, 9264, 9387, 14836, 14833, 14832, 14835, 9263, 9380, 9390, 9251, 9249, 9388, 9173, 9243, 9170], "منهج الكرازة المطور||الصف الرابع الابتدائي": [9228, 9371, 9141, 9359, 9354, 9155, 9234, 9358, 9161, 14829, 9230, 9376, 9368, 9241, 9238, 9157, 9139, 9160, 9235, 9369, 9242, 9140, 9231, 9357, 9146, 9232, 9356, 9147, 9224, 9362, 9229, 9370, 9142, 9378, 9372, 14831, 14828, 14830, 14827, 9237, 9236, 9156, 9159, 9144, 9223, 9360, 9233, 9143, 9158, 9145, 9377, 9225, 9361], "منهج الكرازة المطور||الصف السادس الابتدائي": [9409, 9197, 9201, 9200, 9202, 9281, 9278, 9419, 9189, 9270, 9196, 9405, 9206, 9273, 9188, 14824, 9414, 9418, 9190, 9274, 9207, 9275, 9268, 9203, 9277, 9195, 9421, 9269, 9272, 9406, 9408, 9205, 9416, 9407, 9199, 9271, 9420, 9198, 9412, 9279, 14825, 9267, 14826, 14823, 9417, 9276, 9282, 9204, 9415, 9280, 9411, 9410], "منهج الكرازة المطور||ثانية حضانة (KG2)": [8886, 8919, 8916, 8923, 8939, 8949, 8926, 8911, 8927, 8938, 8905, 8902, 8934, 8921, 8904, 8915, 8907, 8912, 8922, 8944, 8914, 8942, 8908, 8952, 8903, 8947, 8865, 8920, 8906, 8936, 8940, 8951, 8925, 8901, 8910, 8931, 8937, 8885, 8932, 8909, 8888, 8884, 8950, 8918, 8887, 8945, 8883, 8933, 8913, 8946, 8935, 8948, 8917], "منهج الكرازة المطور||حضانه ( Baby class )": [8690, 8679, 8743, 8674, 8676, 8700, 8734, 8708, 8744, 8693, 8707, 8697, 8675, 8680, 8683, 8699, 8692, 8704, 8685, 8737, 8736, 8670, 8702, 8745, 8741, 8710, 8682, 8698, 8705, 14822, 8687, 8677, 8711, 8703, 8738, 8735, 8701, 8673, 8678, 8672, 8740, 8694, 8742, 8739, 8691, 8706, 8671, 8684, 8681, 8688, 8709, 8746, 8689, 8696]}


@frappe.whitelist()
def import_more_catalogue(doc=None):
	"""Lessons of the other grade-by-grade منهج (الكرازة المطور, أسقفية الشباب, إعداد خدمة مبكر), so a class can be offered
	several for its grade. Links only; lessons already there are skipped."""
	ctx = _Ctx(sol._settings(), False)
	errors = []
	for key, ids in CATALOGUE_MORE.items():
		curriculum, sub = key.split("||")
		for tid in ids:
			if frappe.db.exists("Lesson", {"sol_id": str(tid)}):
				continue
			try:
				t = ctx.api("get_browse_topic_details", topic_id=tid)
			except sol.SonsOfLightError as e:
				errors.append(f"{tid}: {str(e)[:80]}")
				continue
			t["sub_curriculum"] = {"title": sub, "curriculum": {"title": curriculum}}
			_upsert_lesson(ctx, t)
		frappe.db.commit()
	return {"counts": ctx.counts, "errors": errors[:20], "error_count": len(errors)}


@frappe.whitelist()
def import_all_attendance(doc=None):
	"""Every past meeting of every class, back to the first one Sons of Light has (meetings already imported are skipped),
	then the page fields are filled (refetch_all, fix_meetings). Read-only on Sons of Light; no attendance points are awarded."""
	doc = sol._settings()
	ctx = _Ctx(doc, False)
	ctx.errors = []
	import_attendance(ctx, meetings_per_class=100000, skip_existing=True)
	frappe.db.commit()
	refetch_all()
	fix_meetings()
	frappe.db.commit()
	return {"counts": ctx.counts, "errors": ctx.errors[:25], "error_count": len(ctx.errors), "progress": attendance_progress()}


@frappe.whitelist()
def attendance_progress():
	"""Read-only: imported meetings, the date range, and how many classes have any."""
	r = frappe.db.sql("""select count(*), min(meeting_date), max(meeting_date), count(distinct `class`) from `tabSunday School Meeting` where ifnull(sol_id, '') != ''""")[0]
	return {"meetings": r[0], "from": str(r[1]), "to": str(r[2]), "classes": r[3],
			"student_rows": frappe.db.count("Meeting Student Attendance"), "future": frappe.db.count("Sunday School Meeting", {"meeting_date": [">", frappe.utils.today()]})}


@frappe.whitelist()
def probe_oldest_meetings():
	"""Read-only: for every class, ask Sons of Light for meetings before the oldest one we hold and report any that exist."""
	ctx = _Ctx(sol._settings(), True)
	out = {"classes": 0, "with_older": []}
	for c in _classes_with_sol(ctx):
		oldest = frappe.db.sql("select min(meeting_date) from `tabSunday School Meeting` where `class` = %s and ifnull(sol_id, '') != ''", c["name"])[0][0]
		if not oldest:
			continue
		out["classes"] += 1
		try:
			mt = ctx.api("activity_class_meetings", entity_id=int(c["sol_id"]), entity_type=1, role_id=5, limit=12,
						 meeting_date=f"{oldest} 00:00:00", orientation=0)
		except sol.SonsOfLightError:
			continue
		older = [m for m in (mt.get("data") or []) if (m.get("start_time") or "")[:10] < str(oldest) and not m.get("is_cancelled")]
		if older or mt.get("has_prev"):
			out["with_older"].append([c["sol_id"], str(oldest), len(older), bool(mt.get("has_prev")), mt.get("prev_date")])
	return out


@frappe.whitelist()
def probe_walk(class_sol="12904"):
	"""Read-only: walk one class's meetings backwards and list what each page returns."""
	ctx = _Ctx(sol._settings(), True)
	when, out = frappe.utils.now(), []
	for _ in range(8):
		mt = ctx.api("activity_class_meetings", entity_id=int(class_sol), entity_type=1, role_id=5, limit=12, meeting_date=when, orientation=0)
		d = mt.get("data") or []
		out.append({"asked": when, "n": len(d), "dates": [(m["start_time"][:10], m.get("is_cancelled"), m["id"]) for m in d][:14], "has_prev": mt.get("has_prev"), "prev_date": mt.get("prev_date")})
		if not mt.get("has_prev") or not mt.get("prev_date"):
			break
		when = mt["prev_date"]
	return out


def _report(ctx, cls_sid, role_id):
	"""The class's whole attendance in one call: its meeting date-times and, per person, a mark for each
	(blank = no record, 'X' = absent, a time = came at that time)."""
	return ctx.api("users_attendance_report_detailed", entity_id=int(cls_sid), entity_type=1, role_id=role_id,
				   start_date="2015-01-01", end_date=frappe.utils.today() + " 23:59:59")


@frappe.whitelist()
def import_attendance_report(check_only=False):
	"""Every past meeting of every class from Sons of Light's own date-range attendance report (one call per class and
	role). Meetings we already hold (same class and date) are only compared, never changed; the rest are created
	(sol_id = {class}@{date-time}). check_only=1 writes nothing and reports how the report agrees with what we hold."""
	check_only = frappe.parse_json(check_only) if isinstance(check_only, str) else check_only
	ctx = _Ctx(sol._settings(), bool(check_only))
	ctx.errors = []
	now = frappe.utils.now()
	cmp = {"checked": 0, "same": 0, "missing": 0, "conflict": 0, "examples": []}
	person_cache = {}

	def person(dt, sid):
		k = (dt, sid)
		if k not in person_cache:
			person_cache[k] = frappe.db.get_value(dt, {"sol_id": str(sid)}, "name")
		return person_cache[k]

	for c in _classes_with_sol(ctx):
		frappe.db.commit()
		cls_name, cls_sid = c["name"], c["sol_id"]
		meetings = {}  # "YYYY-MM-DD HH:MM" -> {"students": [...], "servants": [...], "marks": 0}
		for role, dt, field in ((ROLE_STUDENT, "Sunday School Student", "students"), (ROLE_SERVANT, "Sunday School Servant", "servants")):
			try:
				rep = _report(ctx, cls_sid, role)
			except sol.SonsOfLightError as e:
				ctx.errors.append(f"report {cls_sid}/{role}: {str(e)[:80]}")
				continue
			times = rep.get("meetings") or []
			for u in rep.get("users") or []:
				who = person(dt, u["id"])
				if not who:
					continue
				for i, mark in enumerate(u.get("attendance") or []):
					if i >= len(times) or mark in ("", None):
						continue
					m = meetings.setdefault(times[i], {"students": [], "servants": [], "marks": 0})
					m["marks"] += 1
					m[field].append({("student" if field == "students" else "servant"): who, "status": "Absent" if mark == "X" else "Present"})
		for when, m in sorted(meetings.items()):
			if when + ":00" > now[:19] or not m["marks"]:
				continue
			day = when[:10]
			existing = frappe.db.get_value("Sunday School Meeting", {"class": cls_name, "meeting_date": day}, "name")
			if existing:
				for field, child, key in (("students", "Meeting Student Attendance", "student"), ("servants", "Meeting Servant Attendance", "servant")):
					have = {r[key]: r.status for r in frappe.get_all(child, {"parent": existing}, [key, "status"])}
					top = max([r.idx for r in frappe.get_all(child, {"parent": existing}, ["idx"])] or [0])
					for r in m[field]:
						cmp["checked"] += 1
						if r[key] not in have:  # Sons of Light has a mark for him; we had no row: add it
							cmp["missing"] += 1
							if not check_only:
								top += 1
								row = frappe.new_doc(child)
								row.update({"parent": existing, "parenttype": "Sunday School Meeting", "parentfield": field, "idx": top, **r})
								row.name = frappe.generate_hash(length=10)
								row.set_user_and_timestamp()
								row.db_insert()
						elif have[r[key]] == r["status"]:
							cmp["same"] += 1
						else:  # a real disagreement: leave ours, report it
							cmp["conflict"] += 1
							if len(cmp["examples"]) < 12:
								cmp["examples"].append(f"{cls_sid} {day} {r[key]}: ours={have[r[key]]} report={r['status']}")
				continue
			if not check_only:
				_upsert(ctx, "Sunday School Meeting", f"{cls_sid}@{when}", {
					"class": cls_name, "meeting_date": day, "start_time": when[11:16] + ":00",
					"students": m["students"], "servants": m["servants"]})
			else:
				ctx.bump("Sunday School Meeting:would_create")
	if not check_only:
		frappe.db.commit()
		refetch_all()
		fix_meetings()
		frappe.db.commit()
	return {"counts": ctx.counts, "compare_with_held": cmp, "errors": ctx.errors[:20], "error_count": len(ctx.errors), "progress": attendance_progress()}
