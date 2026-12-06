"""The My class hub (page my-class, public/js/ss_ui.js): one read per tab and one write per action.

The hub keeps no data of its own. Each write makes the real records (Points Transaction,
Class Points, Follow-up Review / Assignment, Sunday School Student / Servant, Student Enrollment, Servant
Assignment, Sunday School Announcement, Sunday School Meeting)
through the doctypes' own rules: scope permissions, capabilities, weekly limits, duplicate checks. Nothing here
uses ignore_permissions for a write."""

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, now_datetime, today

from coptic_sunday_school import join_requests
from coptic_sunday_school import features
from coptic_sunday_school.delete_account import delete_options
from coptic_sunday_school.ledger import award, class_balance
from coptic_sunday_school.permissions import (above_servant, check_capability, has_capability, is_admin, may_set_class_role,
											 servant_of)
from coptic_sunday_school.utils import period_start

CAPABILITIES = ("record_attendance", "record_servant_attendance", "manage_class_points", "award_points", "deduct_points", "reverse_points", "assign_followup",
				"assign_lesson_leader", "publish_announcement", "change_student_class",
				"view_rankings", "view_reports", "edit_student_profile",
				"create_servant_account", "move_servants", "manage_competitions")
CLASS_ROLES = ("Class Servant", "Class Supervisor")

NAME = ("first_name", "second_name", "third_name", "fourth_name", "full_name")
PHONES = (("mobile", None, "Mobile"), ("father_mobile", "father_name", "Father"),
		  ("mother_mobile", "mother_name", "Mother"), ("parent_mobile", "parent_name", "Parent"))


def _class(klass):
	doc = frappe.get_doc("Sunday School Class", klass)
	doc.check_permission("read")
	return doc


def _titles(doctype, field, names):
	names = [n for n in set(names) if n]
	return dict(frappe.get_all(doctype, {"name": ["in", names]}, ["name", field], as_list=True, ignore_permissions=True)) if names else {}


def _students(klass, fields=()):
	"""The class's active students (enrolled now), by name."""
	names = frappe.get_all("Student Enrollment", {"class": klass, "status": "Active"}, pluck="student", ignore_permissions=True)
	return frappe.get_all("Sunday School Student", {"name": ["in", names or [""]], "status": "Active"},
						  ["name", "full_name", "student_image", *fields], order_by="full_name asc", ignore_permissions=True)


def _phones(s):
	return [{"label": s.get(name) or _(label), "number": s.get(f)} for f, name, label in PHONES if s.get(f)]


# ---- a student's or servant's sheet: everything his form has (public/js/ss_people.js) ----

PRIVATE = ("email", "no_email")  # a servant's login e-mail: for himself and those who manage servants
NOT_TYPED = {"full_name", "classes", "services", "churches", "user"}  # made from other fields or by the enrollments


def _profile(doc, private=()):
	"""Every field of his form that the user may read (field levels included), and which of them he may change."""
	from frappe.model import no_value_fields, table_fields

	meta = frappe.get_meta(doc.doctype)
	readable, writable = set(doc.get_permlevel_access("read")) | {0}, set(doc.get_permlevel_access("write"))
	can_write = bool(frappe.has_permission(doc.doctype, "write", doc))
	out, editable = {"name": doc.name, "can_write": can_write}, []
	for df in meta.fields:
		if df.fieldtype in no_value_fields or df.fieldtype in table_fields or df.fieldname in private or df.permlevel not in readable:
			continue
		out[df.fieldname] = doc.get(df.fieldname)
		if can_write and not df.read_only and df.fieldname not in NOT_TYPED and df.permlevel in writable | ({0} if can_write else set()):
			editable.append(df.fieldname)
	out["editable"] = editable
	out["_titles"] = _link_titles_of(doc.doctype, {k: out[k] for k in out if k not in ("name", "editable", "can_write")})
	if shared := _shared_login_note(doc):
		out["shared_login"] = shared
	return out


def _shared_login_note(doc):
	"""The login he shares with others (merged), for the form's notice: who with (masked) and what it signs in with."""
	from coptic_sunday_school.accounts import MOBILE_DOMAIN, _shared_with, masked_name

	user = doc.get("user")
	others = _shared_with(doc.doctype, doc.name, user)
	if not others:
		return None
	return {"others": list(dict.fromkeys(masked_name(dt, n) for dt, n in others)),
			"by": "mobile" if user.endswith("@" + MOBILE_DOMAIN) else "email"}


def _save_profile(doc, values, private=()):
	editable = set(_profile(doc, private)["editable"])
	doc.update({k: v for k, v in (frappe.parse_json(values) or {}).items() if k in editable})
	doc.flags.sol_form = True  # a student's form checks (person.check_sol_form)
	doc.save()


def _row(doctype, name, title, sub="", date=None, badge=None):
	return {"doctype": doctype, "name": name, "title": title, "sub": sub, "date": str(date) if date else None, "badge": badge}


@frappe.whitelist()
def get_profile_more(doctype, name):
	"""What his form shows below the fields: the Connections (the records linked to him, the latest of each kind,
	read as the user may) and the Activity log (where he was before, what changed in his profile, comments)."""
	if doctype not in ("Sunday School Student", "Sunday School Servant"):
		frappe.throw(_("Not a person"))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	key, n = ("student" if doctype == "Sunday School Student" else "servant"), 20
	groups = []

	def group(label, total, rows):
		groups.append({"label": label, "count": total, "rows": rows})

	def listed(dt, filters, fields, order_by):
		if not frappe.has_permission(dt, "read"):
			return None, []
		total = len(frappe.get_list(dt, filters=filters, pluck="name", limit=0))
		return total, frappe.get_list(dt, filters=filters, fields=fields, order_by=order_by, limit=n)

	classes = {}

	def class_title(k):
		if k and k not in classes:
			classes[k] = frappe.db.get_value("Sunday School Class", k, "class_name")
		return classes.get(k) or k

	if key == "servant":
		total, rows = listed("Servant Assignment", {"servant": name}, ["name", "assignment_role", "scope_doctype", "scope_name",
																	  "status", "start_date", "end_date"], "start_date desc")
		if total is not None:
			def scope_title(r):
				field = r.scope_doctype and frappe.get_meta(r.scope_doctype).title_field
				return (field and frappe.db.get_value(r.scope_doctype, r.scope_name, field)) or r.scope_name

			group(_("Assignments"), total, [_row(r.scope_doctype, r.scope_name, f"{_(r.assignment_role)} · {scope_title(r)}",
												 " → ".join(frappe.format(d, "Date") for d in (r.start_date, r.end_date) if d), r.start_date, _(r.status))
										   for r in rows])
		turns = frappe.get_all("Lesson Leader Rotation Servant", {"servant": name, "parenttype": "Lesson Leader Rotation"}, pluck="parent",
							   ignore_permissions=True)
		group(_("Lesson leader turns"), len(turns), [_row("Sunday School Class", k, class_title(k)) for k in turns[:n]])
	child = "Meeting Student Attendance" if key == "student" else "Meeting Servant Attendance"
	if frappe.has_permission("Sunday School Meeting", "read"):
		meet = [[child, key, "=", name]]
		total = len(frappe.get_list("Sunday School Meeting", filters=meet, pluck="name", limit=0, distinct=True))
		rows = frappe.get_list("Sunday School Meeting", filters=meet, fields=["name", "meeting_date", "class", f"`tab{child}`.status as mark"],
							   order_by="meeting_date desc", limit=n)
		group(_("Meetings"), total, [_row("Sunday School Meeting", r.name, frappe.format(r.meeting_date, "Date"), class_title(r["class"]),
										  None, _(r.mark)) for r in rows])
	if key == "student":
		total, rows = listed("Points Transaction", {"student": name}, ["name", "points", "reason", "transaction_date", "class"],
							 "transaction_date desc, creation desc")
		if total is not None:
			group(_("Points"), total, [_row("Points Transaction", r.name, r.reason or _("Points"), class_title(r["class"]), r.transaction_date,
											f"{r.points:+d}") for r in rows])
	total, rows = listed("Follow-up Assignment", {key: name}, ["name", "class", "student", "student_name", "servant", "servant_name", "is_active"],
						 "creation desc")
	if total is not None:
		group(_("Follow-up"), total, [_row("Sunday School Class", r["class"], r.servant_name if key == "student" else r.student_name,
										   class_title(r["class"]), None, _("Active") if r.is_active else _("Ended")) for r in rows])
	total, rows = listed("Follow-up Review", {key: name}, ["name", "review_date", "contact_method", "review_notes", "student_name",
														   "servant_name", "class"], "review_date desc")
	if total is not None:
		group(_("Follow-up visits"), total, [_row("Follow-up Review", r.name, r.servant_name if key == "student" else r.student_name,
												  " · ".join(x for x in (_(r.contact_method) if r.contact_method else "", r.review_notes) if x),
												  r.review_date, class_title(r["class"])) for r in rows])
	return {"connections": groups, "history": _history(doc)}


def _history(doc):
	"""His form's Activity: his past places (timeline.py), every change to his profile, the comments, his creation."""
	from coptic_sunday_school import timeline

	esc = frappe.utils.escape_html
	items = (timeline.student_history if doc.doctype == "Sunday School Student" else timeline.servant_history)(doc.doctype, doc.name)
	meta, users = frappe.get_meta(doc.doctype), {}

	def who(user):
		if user not in users:
			users[user] = frappe.db.get_value("User", user, "full_name") or user
		return esc(users[user])

	for v in frappe.get_all("Version", {"ref_doctype": doc.doctype, "docname": doc.name}, ["owner", "creation", "data"],
							order_by="creation desc", limit=100):
		data = frappe.parse_json(v.data or "{}") or {}
		changed = [f"<b>{esc(_(meta.get_label(f)))}</b>: {esc(str(old or '—'))} → {esc(str(new or '—'))}"
				   for f, old, new in data.get("changed") or [] if meta.get_field(f) and not meta.get_field(f).hidden]
		if changed:
			items.append({"creation": str(v.creation), "content": f"{who(v.owner)} · " + " · ".join(changed)})
	for c in frappe.get_all("Comment", {"reference_doctype": doc.doctype, "reference_name": doc.name,
										"comment_type": ["in", ["Comment", "Info"]]}, ["owner", "creation", "content"], limit=100):
		items.append({"creation": str(c.creation), "content": f"{who(c.owner)}: {c.content}"})
	items.append({"creation": str(doc.creation), "content": _("{0} created this profile").format(who(doc.owner))})
	return sorted(items, key=lambda i: i["creation"], reverse=True)


# ---- where a record opens in the app's own pages (public/js/ss_ui.js: open_in_pages) ----

REPORT_OF = {"Follow-up Review": "followups", "Points Transaction": "points", "Class Points": "class-points"}


@frappe.whitelist()
def page_route(doctype, name):
	"""The route of the page that shows this record: a service on the Structure page, a meeting or a class's
	follow-up / points on its class report, a competition, governorate, grade or academic year on the Structure page
	(its sheet opens there). None: no page shows it (the form opens)."""
	if doctype in ("Governorate", "Grade", "SS Academic Year"):  # listed, each with its sheet, at the Structure's top
		return ["church-structure"]
	if doctype == "Class Competition":  # its sheet, on its service's Structure page
		doc = frappe.get_doc(doctype, name)
		doc.check_permission("read")
		return ["church-structure", doc.church, doc.service] if doc.service else ["church-structure", doc.church]
	if doctype not in ("Sunday School Service", "Sunday School Meeting", *REPORT_OF):
		return None
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	if doctype == "Sunday School Service":
		return ["church-structure", doc.church, doc.name]
	if doctype == "Sunday School Meeting":
		return ["class-report", doc.get("class"), "meeting", doc.name]
	return ["class-report", doc.get("class"), REPORT_OF[doctype]] if doc.get("class") else None


# ---- the class picker and header ----

@frappe.whitelist()
def get_classes():
	"""The active classes the user can open, his own (where he serves) marked, grouped by church and service."""
	classes = frappe.get_list("Sunday School Class", {"is_active": 1}, ["name", "class_name", "service", "church"],
							  order_by="sequence asc, class_name asc", limit=0)
	me = servant_of()
	mine = set(frappe.get_all("Servant Assignment", {"servant": me, "is_active": 1, "class": ["is", "set"]},
							  pluck="class", ignore_permissions=True)) if me else set()
	services = _titles("Sunday School Service", "service_name", [c.service for c in classes])
	churches = _titles("Church", "church_name", [c.church for c in classes])
	activity = activities_of([c.service for c in classes])
	return [{"name": c.name, "title": c.class_name, "service": c.service, "service_title": services.get(c.service),
			 "church": c.church, "church_title": churches.get(c.church), "mine": c.name in mine,
			 **activity.get(c.service, {})} for c in classes]


def activities_of(services):
	"""{service: {"activity", "activity_title", "activity_order"}}: the activity (Sons of Light's l0: Sunday School, Bible
	study…) each service is under, so the picker shows church → activity → service (asked for on 2026-11-28)."""
	rows = frappe.get_all("Sunday School Service", {"name": ["in", list(set(filter(None, services))) or [""]]},
						  ["name", "activity_type"], ignore_permissions=True)
	types = {t.name: t for t in frappe.get_all("Activity Type", ["name", "type_name", "sol_id"], ignore_permissions=True)}
	out = {}
	for r in rows:
		t = types.get(r.activity_type)
		if t:
			out[r.name] = {"activity": t.name, "activity_title": _(t.type_name or t.name),
						   "activity_order": int(t.sol_id) if (t.sol_id or "").isdigit() else 10 ** 6}
	return out


@frappe.whitelist()
def get_class(klass):
	c = _class(klass)
	return {
		"name": c.name, "title": c.class_name, "service": c.service, "church": c.church,
		"service_title": frappe.db.get_value("Sunday School Service", c.service, "service_name"),
		"church_title": frappe.db.get_value("Church", c.church, "church_name"),
		"points": int(class_balance(klass)), "weekly_points_limit": c.weekly_points_limit or 0,
		"can": {cap: has_capability(cap, class_name=klass) for cap in CAPABILITIES}
		| {"add_student": bool(frappe.has_permission("Sunday School Student", "create")),
		   "settings": features.can_change("Class", klass),
		   # the gear on each tab that has class settings: a Service Supervisor and above only
		   "settings_gear": features.can_change("Class", klass) and features.gear_allowed(class_name=klass)},
		"features": features.for_page(klass),
		"is_admin": is_admin(), "servant": servant_of(),
	}


# ---- Points tab ----

@frappe.whitelist()
def get_points(klass):
	"""Each student's points in this class and the latest entries."""
	_class(klass)
	balances = dict(frappe.db.sql("""select student, sum(points) from `tabPoints Transaction` where `class`=%s
		group by student""", klass))
	students = [{"student": s.name, "full_name": s.full_name, "image": s.student_image,
				 "points": int(balances.get(s.name) or 0)} for s in _students(klass)]
	recent = frappe.get_list("Points Transaction", {"class": klass},
							 ["name", "student", "student_name", "points", "reason", "transaction_date", "source",
							  "reverses", "reversed_by", "awarded_by"], order_by="creation desc", limit=20)
	class_recent = frappe.get_list("Class Points", {"class": klass},
								   ["name", "points", "reason", "transaction_date", "reverses", "reversed_by",
									"awarded_by"], order_by="creation desc", limit=5)
	users = _titles("User", "full_name", [r.awarded_by for r in recent + class_recent])
	for r in recent + class_recent:
		r.by = users.get(r.awarded_by) or r.awarded_by
	return {"students": students, "recent": recent, "class_recent": class_recent, "class_points": int(class_balance(klass))}


@frappe.whitelist(methods=["POST"])
def give_points(klass, students, points, reason=None, date=None):
	"""One Points Transaction per student (all or none: any refusal rolls the whole request back)."""
	_class(klass)
	students, points = frappe.parse_json(students) or [], cint(points)
	if not students:
		frappe.throw(_("Choose the students first."))
	for st in students:
		award(st, klass, points, reason=reason, date=date or today())
	return len(students)


@frappe.whitelist(methods=["POST"])
def give_class_points(klass, points, reason=None, date=None):
	_class(klass)
	check_capability("manage_class_points", class_name=klass)
	return frappe.get_doc({"doctype": "Class Points", "class": klass, "points": cint(points),
						   "reason": reason, "transaction_date": date or today()}).insert().name


@frappe.whitelist(methods=["POST"])
def reverse_points(doctype, name, reason=None):
	if doctype not in ("Points Transaction", "Class Points"):
		frappe.throw(_("Invalid entry"))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	return doc.reverse(reason)


# ---- Follow-up tab ----

def _contact_methods():
	return [o for o in (frappe.get_meta("Follow-up Review").get_field("contact_method").options or "").split("\n") if o]


@frappe.whitelist()
def get_followups(klass, scope="mine", everyone=0):
	"""The class's students for the Follow-up tab, each with phones, who follows him up, his latest review and
	whether he was followed up this period. `scope`: "mine" (افتقادى: the students given to the user), "rest" (باقى الفصل:
	the class's other students, who are not in his list; any servant may follow them up on his own) or "all"
	(a supervisor's whole class; what `everyone=1` used to ask for)."""
	_class(klass)
	me = servant_of()
	can_all = has_capability("assign_followup", class_name=klass)
	if cint(everyone) and can_all:
		scope = "all"
	if scope not in ("mine", "rest", "all") or (scope == "all" and not can_all):
		scope = "mine"
	owner = dict(frappe.get_all("Follow-up Assignment", {"class": klass, "is_active": 1}, ["student", "servant"],
								as_list=True, ignore_permissions=True))
	per_servant = features.on(klass, "servant_followup")
	if not per_servant:  # class setting: nobody has his own students, the whole class is "the rest"
		scope = "rest" if scope != "all" else scope
		owner = {}
	mine = {n for n, sv in owner.items() if me and sv == me}
	fields = [f for f, _n, _l in PHONES] + [n for _f, n, _l in PHONES if n]
	everyone_in = _students(klass, fields)
	people = [s for s in everyone_in if scope == "all" or (s.name in mine) == (scope == "mine")]
	period = str(period_start(now_datetime(), klass))
	last = {}
	for r in frappe.get_all("Follow-up Review", {"class": klass, "student": ["in", [p.name for p in people] or [""]]},
							["name", "student", "review_date", "contact_method", "period_start", "servant"],
							order_by="review_date asc", ignore_permissions=True):
		last[r.student] = r
	names = _titles("Sunday School Servant", "display_name", list(owner.values()) + [r.servant for r in last.values()])
	out = []
	for p in people:
		r = last.get(p.name)
		out.append({"student": p.name, "full_name": p.full_name, "image": p.student_image, "phones": _phones(p),
					"servant": owner.get(p.name), "servant_name": names.get(owner.get(p.name)),
					"last_review": r and str(r.review_date), "last_method": r and r.contact_method, "last_name": r and r.name,
					"last_by": r and names.get(r.servant), "done": bool(r and str(r.period_start) == period)})
	out.sort(key=lambda s: (s["done"], s["full_name"] or ""))
	return {"period_start": period, "students": out, "can_all": can_all, "scope": scope, "servant": me, "per_servant": per_servant,
			"counts": {"mine": len(mine & {p.name for p in everyone_in}), "rest": len(everyone_in) - len(mine & {p.name for p in everyone_in})},
			"methods": _contact_methods()}


@frappe.whitelist()
def get_reviews(klass, student):
	"""His latest follow-up reviews in this class."""
	_class(klass)
	rows = frappe.get_list("Follow-up Review", {"class": klass, "student": student},
						   ["name", "review_date", "contact_method", "servant", "servant_name", "review_notes"],
						   order_by="review_date desc", limit=5)
	return rows


@frappe.whitelist(methods=["POST"])
def record_followup(klass, student, review_notes, contact_method=None, review_date=None, servant=None):
	"""A follow-up done by `servant` (a supervisor or admin records it for him), else by the user, else by the student's
	follow-up servant (an admin without a servant profile)."""
	_class(klass)
	servant = servant or servant_of() or frappe.db.get_value(
		"Follow-up Assignment", {"class": klass, "student": student, "is_active": 1}, "servant")
	if not servant:
		frappe.throw(_("Choose the servant who did this follow-up."))
	return frappe.get_doc({"doctype": "Follow-up Review", "class": klass, "student": student, "servant": servant,
						   "review_date": review_date or now_datetime(), "contact_method": contact_method or None,
						   "review_notes": review_notes}).insert().name


# ---- Students tab ----

@frappe.whitelist()
def get_students(klass):
	_class(klass)
	balances = dict(frappe.db.sql("""select student, sum(points) from `tabPoints Transaction` where `class`=%s
		group by student""", klass))
	owner = dict(frappe.get_all("Follow-up Assignment", {"class": klass, "is_active": 1}, ["student", "servant"],
								as_list=True, ignore_permissions=True))
	names = _titles("Sunday School Servant", "display_name", owner.values())
	return [{"student": s.name, "full_name": s.full_name, "image": s.student_image, "gender": s.gender,
			 "date_of_birth": s.date_of_birth and str(s.date_of_birth), "mobile": s.mobile,
			 "points": int(balances.get(s.name) or 0), "servant": owner.get(s.name), "servant_name": names.get(owner.get(s.name))}
			for s in _students(klass, ("gender", "date_of_birth", "mobile"))]


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=40, seconds=10 * 60)
def add_student(klass, full_name=None, gender=None, date_of_birth=None, mobile=None, email=None, father_mobile=None,
				mother_mobile=None, confirmed=0, first_name=None, second_name=None, third_name=None, fourth_name=None,
				address=None, no_email=0, merge_into_login=0, values=None):
	"""A new student in this class (his church and service enrollments follow). Possible duplicates come back to be
	looked at first; `confirmed` adds him anyway. An e-mail / mobile that already signs someone in comes back as
	contact_conflict (accounts.check_contact) to be changed, or merged with `merge_into_login`. `values`: the rest of
	Sons of Light's Add Student form (national ID, grade, places, parents, extra info…), any field of his form."""
	_class(klass)
	parts = (first_name, second_name, third_name, fourth_name)
	full_name = " ".join(p.strip() for p in parts if p and p.strip()) or full_name
	if not cint(confirmed):
		matches = match_people("Sunday School Student", full_name, mobile, date_of_birth)
		if matches:
			_remember_found("Sunday School Student", [m["name"] for m in matches])
			return {"duplicates": matches}
	if email and not cint(no_email) and not cint(merge_into_login):
		from coptic_sunday_school.accounts import check_contact

		conflict = check_contact("Sunday School Student", email=email, mobile=mobile)
		if conflict["conflicts"]:
			return {"contact_conflict": conflict}
	doc = frappe.get_doc({"doctype": "Sunday School Student", "full_name": full_name, **dict(zip(NAME, parts)),
						  "gender": gender or None, "date_of_birth": date_of_birth or None, "mobile": mobile, "email": email,
						  "no_email": cint(no_email), "address": address, "father_mobile": father_mobile,
						  "mother_mobile": mother_mobile, "classes": [{"class": klass}], "merge_into_login": cint(merge_into_login)})
	meta = frappe.get_meta("Sunday School Student")
	doc.update({k: v for k, v in (frappe.parse_json(values) or {}).items()
				if (df := meta.get_field(k)) and not df.read_only and k not in NOT_TYPED and df.fieldtype not in ("Table", "Table MultiSelect")
				and k not in ("user", "sol_id", "status", "qr_code")})
	doc.flags.confirmed_not_duplicate = True
	doc.flags.sol_form = True  # all Sons of Light's form asks for (person.check_sol_form)
	doc.insert()
	return {"name": doc.name}


@frappe.whitelist()
def search_students(klass, full_name=None, date_of_birth=None, national_id=None):
	"""Sons of Light's first step of Add Student: look for him by his name and birth date, or by his national ID,
	before making a new one. The people found (anywhere: only their name and photo are shown) may join this class."""
	_class(klass)
	if national_id and national_id.strip():
		rows = frappe.get_all("Sunday School Student", {"national_id": national_id.strip(), "status": "Active"},
							  ["name", "full_name", "student_image as image"], ignore_permissions=True, limit=5)
		found = [{"name": r.name, "full_name": r.full_name, "image": r.image} for r in rows]
	else:
		if not (full_name or "").strip() or not date_of_birth:
			frappe.throw(_("Enter the name and the date of birth."))
		found = match_people("Sunday School Student", full_name, None, date_of_birth)
	_remember_found("Sunday School Student", [m["name"] for m in found])
	return found


@frappe.whitelist()
def new_student_defaults(klass):
	"""What Add Student starts with in this class, as Sons of Light fills it: the church's country / state / city /
	area, and the educational system and grade most of the class's students have."""
	c = _class(klass)
	out = {}
	church = c.church or frappe.db.get_value("Sunday School Service", c.service, "church")  # imported classes may lack it
	church = frappe.db.get_value("Church", church, ["country", "state", "city", "area"], as_dict=True) or {}
	out.update({k: v for k, v in church.items() if v})
	grade = frappe.db.sql("""select s.school_grade, count(*) n from `tabSunday School Student` s join `tabStudent Enrollment` e
		on e.student = s.name and e.`class` = %s and e.status = 'Active' where ifnull(s.school_grade, '') != ''
		group by s.school_grade order by n desc limit 1""", klass)
	if grade:
		out["school_grade"] = grade[0][0]
		out["educational_system"] = frappe.db.get_value("Grade", grade[0][0], "grade_system")
	from coptic_sunday_school.person import student_rules

	return {"values": out, "titles": _link_titles_of("Sunday School Student", out), "rules": student_rules()}


def _link_titles_of(doctype, values):
	"""{fieldname: title} of the link values given (a place, a grade…), for a form to show names, not codes."""
	meta, out = frappe.get_meta(doctype), {}
	for k, v in values.items():
		df = meta.get_field(k)
		if v and df and df.fieldtype == "Link":
			title = frappe.get_meta(df.options).title_field
			out[k] = (frappe.db.get_value(df.options, v, title) if title else None) or v
	return out


def _sees_servants():
	"""Servants' pages open for a Service Supervisor and above (and admins)."""
	from coptic_sunday_school.structure import _sees_setup

	return _sees_setup()


@frappe.whitelist()
def get_student(student, klass=None):
	doc = frappe.get_doc("Sunday School Student", student)
	doc.check_permission("read")
	out = _profile(doc)
	# who follows him up (every screen's student sheet shows it): one servant per class he is followed up in
	rows = frappe.get_all("Follow-up Assignment", {"student": student, "is_active": 1}, ["class", "servant"], ignore_permissions=True)
	out["can_open_servants"] = _sees_servants()  # a class servant just reads who follows him up
	out["followups"] = [{"class": r["class"], "class_title": frappe.db.get_value("Sunday School Class", r["class"], "class_name"),
						 "servant": r.servant, "full_name": frappe.db.get_value("Sunday School Servant", r.servant, "display_name")}
						for r in rows if r.servant]
	out["delete"] = delete_options(doc)  # what the sheet's Delete account does (delete_account.py)
	return out


@frappe.whitelist(methods=["POST"])
def save_student(student, values, merge_into_login=0, split_login=0):
	"""His edited details. A new e-mail / mobile that already signs someone in comes back as contact_conflict
	(nothing saved) to be changed, or merged with `merge_into_login`; one that takes him off a login he shares comes
	back as login_split, saved with `split_login` (asked for on 2026-11-10): 1 takes him off the shared login, 2 keeps him
	on it and leaves the new contact off the login (2026-11-19)."""
	doc = frappe.get_doc("Sunday School Student", student)
	values = frappe.parse_json(values) or {}
	ask = _contact_questions(doc, values, merge_into_login, split_login)
	if ask:
		return ask
	_save_profile(doc, values)
	return get_student(student)


def _contact_questions(doc, values, merge_into_login, split_login):
	"""What an edit of his e-mail / mobile must ask before it is saved (save_student / save_servant)."""
	from coptic_sunday_school.accounts import check_contact, clean_email, clean_mobile

	if not (("email" in values and clean_email(values["email"]) != clean_email(doc.email))
			or ("mobile" in values and clean_mobile(values["mobile"]) != clean_mobile(doc.mobile))):
		return None
	c = check_contact(doc.doctype, email=values.get("email", doc.email), mobile=values.get("mobile", doc.mobile), name=doc.name)
	if c["conflicts"]:
		if not cint(merge_into_login) or not c["can_merge"]:
			return {"contact_conflict": c}
		doc.merge_into_login = 1
	elif c["split"] and not cint(split_login):
		return {"login_split": c["split"]}
	elif c["split"] and cint(split_login) == 1:  # he agreed to leave the shared login
		doc.flags.confirm_split = 1
	elif c["split"] and cint(split_login) == 2:  # kept on the shared login: the new contact stays on his profile, not on the login
		doc.flags.keep_shared_login = 1
	return None


# ---- Announcements tab ----

def _audiences(c):
	"""Where the user may publish from this class: the class, its service, its church."""
	out = []
	for scope, name, title in (("Class", c.name, c.class_name),
							   ("Service", c.service, frappe.db.get_value("Sunday School Service", c.service, "service_name")),
							   ("Church", c.church, frappe.db.get_value("Church", c.church, "church_name"))):
		kw = {"Class": {"class_name": name}, "Service": {"service": name}, "Church": {"church": name}}[scope]
		if is_admin() or has_capability("publish_announcement", **kw):
			out.append({"value": scope, "name": name, "label": title})
	return out


@frappe.whitelist()
def get_announcements(klass):
	"""What this class's students see (the class, its service, church, governorate, diocese), drafts included. The
	tab is for those who may publish (a Service Supervisor and above: Settings → capabilities)."""
	check_capability("publish_announcement", class_name=klass)
	c = _class(klass)
	rows = frappe.get_list("Sunday School Announcement",
						   filters={"scope_name": ["in", [n for n in (c.name, c.service, c.church, c.governorate, c.diocese) if n]]},
						   fields=["name", "title", "body", "scope_type", "scope_name", "publish_on", "expires_on", "docstatus",
								   "attachment", "owner", "creation"], order_by="creation desc", limit=30)
	for r in rows:
		r.body = frappe.utils.strip_html(r.body or "")[:400]
		r.can_withdraw = r.docstatus == 1 and frappe.has_permission("Sunday School Announcement", "cancel", r.name)
		r.can_publish = r.docstatus == 0 and frappe.has_permission("Sunday School Announcement", "submit", r.name)
	return {"announcements": rows, "audiences": _audiences(c)}


@frappe.whitelist(methods=["POST"])
def post_announcement(klass, title, body, audience="Class", publish_on=None, expires_on=None, send_push=0,
					  attachment=None, publish=1):
	check_capability("publish_announcement", class_name=klass)
	c = _class(klass)
	scope = {"Class": c.name, "Service": c.service, "Church": c.church}.get(audience)
	if not scope:
		frappe.throw(_("Invalid audience"))
	if "<" not in (body or ""):  # typed on a phone: plain lines into the Text Editor's HTML
		body = "".join(f"<p>{frappe.utils.escape_html(line)}</p>" for line in body.splitlines() if line.strip())
	doc = frappe.get_doc({"doctype": "Sunday School Announcement", "title": title, "body": body, "scope_type": audience,
						  "scope_name": scope, "publish_on": publish_on or None, "expires_on": expires_on or None,
						  "attachment": attachment}).insert()  # send_push: no longer asked, all notify (push.py)
	if cint(publish):
		doc.submit()
	return doc.name


@frappe.whitelist(methods=["POST"])
def announcement_action(name, action):
	"""Publish a draft (submit) or withdraw a published one (cancel); Frappe checks the permission for each."""
	doc = frappe.get_doc("Sunday School Announcement", name)
	check_capability("publish_announcement", class_name=doc.get("class"), service=doc.get("service"), church=doc.get("church"))
	if action == "publish" and doc.docstatus == 0:
		doc.submit()
	elif action == "withdraw" and doc.docstatus == 1:
		doc.cancel()
	else:
		frappe.throw(_("Invalid action"))
	return doc.docstatus


# ---- Attendance tab: the lesson of a meeting (the ticks go through take_attendance.save) ----

@frappe.whitelist(methods=["POST"])
def save_meeting(meeting, lesson_topic=None, lesson_leader=None, remarks=None):
	doc = frappe.get_doc("Sunday School Meeting", meeting)
	doc.update({"lesson_topic": lesson_topic, "remarks": remarks})
	if lesson_leader is not None:  # left out by those who may not choose him; "" clears him
		doc.lesson_leader = lesson_leader or None
	doc.save()
	return doc.name


# ---- Follow-up tab: who follows up whom (a supervisor's) ----

@frappe.whitelist(methods=["POST"])
def assign_followup(klass, student, servant=None):
	"""`servant` follows up `student` in this class from today (none: nobody does); the previous one ends today."""
	from coptic_sunday_school.permissions import check_capability

	_class(klass)
	check_capability("assign_followup", class_name=klass)
	if servant and servant not in _class_servants(klass):
		frappe.throw(_("Only a servant of this class can follow up its students."))
	for name, current in frappe.get_all("Follow-up Assignment", {"class": klass, "student": student, "is_active": 1},
										["name", "servant"], as_list=True, ignore_permissions=True):
		if current == servant:
			return name
		frappe.db.set_value("Follow-up Assignment", name, {"is_active": 0, "end_date": today()})
	if servant:
		return frappe.get_doc({"doctype": "Follow-up Assignment", "class": klass, "student": student,
							   "servant": servant}).insert().name


def _class_servants(klass):
	return frappe.get_all("Servant Assignment", {"class": klass, "scope_type": "Class", "is_active": 1},
						  pluck="servant", ignore_permissions=True)


# ---- Students tab: his classes, moving him, an existing student joining, the whole class moving ----

@frappe.whitelist(methods=["POST"])
def enroll_student(klass, student):
	"""A student already in the system joins this class (and its church and service, if he isn't in them)."""
	from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import (_check_may_change,
																								 _student, join_class,
																								 move_enrollment)

	_class(klass)
	found = _was_found("Sunday School Student", student)  # found by name + mobile/birth date: he may be outside the user's scope
	if not found:
		_student(student)
	_check_may_change("Class", klass)
	if frappe.db.exists("Student Enrollment", {"student": student, "class": klass, "status": "Active"}):
		frappe.throw(_("The student is already in this class."))
	other = _class_in_service(student, klass)
	if other and found and not frappe.has_permission("Sunday School Student", "read", student):
		frappe.throw(_("He is already in another class of this service. Ask someone who looks after it to move him."),
					 frappe.PermissionError)
	if other:  # one class per service: he moves here from it
		return move_enrollment(other.name, klass)
	return join_class(student, klass, today()).name


def _class_in_service(student, klass):
	"""His current class in `klass`'s service (a student is in one class per service), if any."""
	service = frappe.db.get_value("Sunday School Class", klass, "service")
	return frappe.db.get_value("Student Enrollment", {"student": student, "status": "Active", "level": "Class",
													  "service": service, "class": ["!=", klass]}, ["name", "class"],
							   as_dict=True)


# ---- an existing person found when a new one is added ----
# The rule: the typed name is close to his (at least two words) AND the typed birth date is his OR the typed mobile is one of
# his phones (his own, or his father's, mother's, parent's), exactly. A name alone, or a date or mobile alone, finds no one.
# What comes back is his name and photo; finding him lets this user add him for a short while, even though he is outside
# what they can open.

FOUND_FOR = 15 * 60


def _digits(mobile):
	import re

	from coptic_sunday_school.arabic import normalize

	d = re.sub(r"\D", "", normalize(str(mobile or "")))
	return d[-9:] if len(d) >= 8 else ""


PHONES_OF = ("mobile", "father_mobile", "mother_mobile", "parent_mobile")


def match_people(doctype, full_name, mobile=None, date_of_birth=None, limit=5):
	"""Active people of `doctype` whose name is close to `full_name` (at least two words) and whose birth date is the one
	given, or one of whose phones is the mobile given, exactly: [{name, full_name, image}] (permissions are not applied:
	the caller decides what to show)."""
	from frappe.utils import getdate

	from coptic_sunday_school import fuzzy

	query = fuzzy.words(full_name)
	tail = _digits(mobile)
	try:
		dob = getdate(date_of_birth) if date_of_birth else None
	except Exception:
		dob = None
	if len(query) < 2 or not (tail or dob):
		return []
	image = frappe.scrub(doctype.replace("Sunday School ", "")) + "_image"
	clean = lambda col: f"replace(replace(replace(replace({col}, ' ', ''), '-', ''), '+', ''), '.', '')"  # noqa: E731
	cond, args = [], {}
	if dob:
		cond.append("date_of_birth = %(dob)s")
		args["dob"] = dob
	if tail:
		cond += [f"{clean(f)} like %(tail)s" for f in PHONES_OF]
		args["tail"] = f"%{tail}"
	rows = frappe.db.sql(f"select name, full_name, date_of_birth, {image} as image, {', '.join(PHONES_OF)} from `tab{doctype}` "
						 f"where status = 'Active' and ({' or '.join(cond)})", args, as_dict=True)
	out = []
	for r in rows:
		if not ((dob and r.date_of_birth == dob) or (tail and any(_digits(r[f]) == tail for f in PHONES_OF))):
			continue
		if fuzzy.score(query, fuzzy.words(r.full_name)) >= 0.7:
			out.append({"name": r.name, "full_name": r.full_name, "image": r.image})
	return out[:limit]


def _remember_found(doctype, names):
	for n in names:
		frappe.cache.set_value(f"ss_found|{frappe.session.user}|{doctype}|{n}", 1, expires_in_sec=FOUND_FOR)


def _was_found(doctype, name):
	return bool(frappe.cache.get_value(f"ss_found|{frappe.session.user}|{doctype}|{name}"))


@frappe.whitelist()
def get_class_move(klass):
	"""The whole class's move (the yearly promotion): its students, and the next grade's class if there is one."""
	from coptic_sunday_school.people.doctype.student_enrollment_tool.student_enrollment_tool import suggest_next_class
	from coptic_sunday_school.permissions import check_capability

	_class(klass)
	check_capability("change_student_class", class_name=klass)
	return {"students": [{"student": s.name, "full_name": s.full_name, "image": s.student_image} for s in _students(klass)],
			"suggested": suggest_next_class(klass)}


@frappe.whitelist(methods=["POST"])
def move_class(klass, to_class, students, date=None):
	"""Move the ticked students to `to_class` from `date`: the Student Enrollment Tool's move (all or nothing)."""
	tool = frappe.get_doc({"doctype": "Student Enrollment Tool", "from_class": klass, "to_class": to_class,
						   "enrollment_date": date or today(),
						   "students": [{"student": s, "move": 1} for s in frappe.parse_json(students) or []]})
	return tool.enroll_students()


# ---- Servants tab: who serves in the class, adding one (new or existing), his role, taking him out ----

def _may(fn, *args):
	try:
		fn(*args)
		return True
	except frappe.PermissionError:
		frappe.clear_messages()  # the throw queued a popup; a "no" here just hides the button
		return False


@frappe.whitelist()
def get_servants(klass):
	"""The class's servants now, each with his role(s) here; whether the user may add servants, make new ones,
	and change or end each one."""
	from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import _grantable_roles, _may_assign

	_class(klass)
	rows = frappe.get_all("Servant Assignment", {"class": klass, "scope_type": "Class", "status": ["in", ("Active", "Scheduled")]},
						  ["name", "servant", "assignment_role", "start_date", "status"], order_by="start_date asc",
						  ignore_permissions=True)
	info = {s.name: s for s in frappe.get_all("Sunday School Servant", {"name": ["in", [r.servant for r in rows] or [""]]},
											  ["name", "display_name as full_name", "servant_image", "mobile", "status"], ignore_permissions=True)}
	people = {}
	for r in rows:
		s = info.get(r.servant)
		if not s:
			continue
		p = people.setdefault(r.servant, {"servant": r.servant, "full_name": s.full_name, "image": s.servant_image,
										  "mobile": s.mobile, "roles": [], "can_end": True,
										  "above": above_servant(r.servant, class_name=klass)})  # his role here is yours to switch
		p["roles"].append({"assignment": r.name, "role": r.assignment_role, "status": r.status, "since": str(r.start_date)})
		p["can_end"] = p["can_end"] and _may_assign(frappe.get_doc("Servant Assignment", r.name))
	roles = [r for r in CLASS_ROLES if r in _grantable_roles()]
	out = sorted(people.values(), key=lambda p: ("Class Supervisor" not in [r["role"] for r in p["roles"]], p["full_name"] or ""))
	return {"servants": out, "roles": roles if (is_admin() or has_capability("move_servants", class_name=klass)
												or has_capability("create_servant_account", class_name=klass)) else [],
			"can_set_role": may_set_class_role(klass),
			"can_create": is_admin() or has_capability("create_servant_account", class_name=klass)}


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=40, seconds=10 * 60)
def add_class_servant(klass, role="Class Servant", servant=None, full_name=None, gender=None, mobile=None, email=None,
					  confirmed=0, first_name=None, second_name=None, third_name=None, fourth_name=None, address=None,
					  no_email=0, date_of_birth=None):
	"""An existing servant (`servant`) or a new one (his name and mobile or e-mail: his login) serves in this class as
	`role`, joining its church and service if he isn't in them. Possible duplicates of a new one come back first."""
	_class(klass)
	if role not in CLASS_ROLES:
		frappe.throw(_("Invalid role"))
	if role == "Class Supervisor" and not may_set_class_role(klass):
		frappe.throw(_("Only a service supervisor or above can make a class supervisor."), frappe.PermissionError)
	if not servant:
		parts = (first_name, second_name, third_name, fourth_name)
		full_name = " ".join(p.strip() for p in parts if p and p.strip()) or full_name
		if not cint(confirmed):
			matches = match_people("Sunday School Servant", full_name, mobile, date_of_birth)
			if matches:
				_remember_found("Sunday School Servant", [m["name"] for m in matches])
				return {"duplicates": matches}
		doc = frappe.get_doc({"doctype": "Sunday School Servant", "full_name": full_name, **dict(zip(NAME, parts)),
							  "gender": gender or None, "date_of_birth": date_of_birth or None, "mobile": mobile, "email": email,
							  "no_email": cint(no_email),
							  "address": address, "classes": [{"class": klass}]})
		check_capability("create_servant_account", class_name=klass)  # a class supervisor too (the rule's default since 2026-11-07)
		doc.flags.ignore_permissions = True  # the right over this class is checked just above
		doc.insert()
		servant = doc.name  # placed as a Class Servant here, with the church and service
	else:
		if not _was_found("Sunday School Servant", servant):  # found by name + mobile/birth date: may be outside the user's scope
			frappe.get_doc("Sunday School Servant", servant).check_permission("read")
		service = frappe.db.get_value("Sunday School Class", klass, "service")
		homes = join_requests.homes_needing_approval(servant, service)
		if homes:  # he serves in another service: its supervisor says yes first (join_requests.py)
			return join_requests.ask(servant, role, klass, service, homes, klass)
	place_servant(servant, role, klass, klass)
	return {"name": servant}


# ---- servants added from the People page: a role, then where ----
# The roles, lowest first: Class Servant, Class Supervisor, Service Supervisor, Church Admin, Governorate Supervisor, Diocese
# Admin. Church and service membership are never chosen: they come with the role. Whoever adds may give only roles strictly
# below his own there (a class supervisor: Class Servant in his class; a church admin: the service, class roles below him;
# a Diocese Admin: a Governorate Supervisor; administrators all). Not a peer, never a higher one.

ROLE_LEVEL = {"Class Servant": "Class", "Class Supervisor": "Class", "Service Supervisor": "Service", "Church Admin": "Church",
			  "Priest": "Church", "Governorate Supervisor": "Governorate", "Diocese Admin": "Diocese"}
LEVEL_KEY = {"Class": "class_name", "Service": "service", "Church": "church"}


def _may_give(role, node):
	"""May the user give `role` over `node` (a name at the role's level)? Administrators anywhere; else create_servant_account
	over it and a rank above the role's (a Governorate Supervisor: the Diocese Admin of its diocese)."""
	from coptic_sunday_school.permissions import ROLE_RANK, best_rank, get_assignments

	if is_admin():
		return True
	level = ROLE_LEVEL[role]
	if level == "Diocese":
		return False
	if level == "Governorate":
		diocese = frappe.db.get_value("Governorate", node, "diocese")
		return any(a.assignment_role == "Diocese Admin" and a.scope_name == diocese for a in get_assignments())
	kw = {LEVEL_KEY[level]: node}
	if role == "Class Supervisor" and not may_set_class_role(node):
		return False
	return has_capability("create_servant_account", **kw) and best_rank(**kw) > ROLE_RANK[role]


@frappe.whitelist()
def get_servant_places():
	"""For + on the People page's Servants: `roles`, lowest first, each with the places the user may give it in
	([{name, title, parent}]); only roles with a place are listed."""
	from coptic_sunday_school import directory

	p = directory.places()
	church = {c.name: c.title for c in p["churches"]}
	service = {x.name: x.title for x in p["services"]}
	nodes = {
		"Class": [{"name": c.name, "title": c.title, "parent": " · ".join(filter(None, [church.get(c.church), service.get(c.service)]))}
				  for c in p["classes"]],
		"Service": [{"name": x.name, "title": x.title, "parent": church.get(x.church, "")} for x in p["services"]],
		"Church": [{"name": c.name, "title": c.title} for c in p["churches"]],
		"Governorate": [{"name": g.name, "title": g.name} for g in frappe.get_all("Governorate", ["name"], limit=0)] if (
			is_admin() or frappe.db.exists("Servant Assignment", {"user": frappe.session.user, "assignment_role": "Diocese Admin", "is_active": 1})) else [],
		"Diocese": [{"name": d.name, "title": d.name} for d in frappe.get_all("Diocese", ["name"], limit=0)] if is_admin() else [],
	}
	roles = []
	for role, level in ROLE_LEVEL.items():
		places = [n for n in nodes[level] if _may_give(role, n["name"])]
		if places:
			roles.append({"role": role, "level": level, "places": places})
	return {"roles": roles, "can_create": bool(roles)}


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=40, seconds=10 * 60)
def add_servant_at(role, node, servant=None, gender=None, mobile=None, email=None, confirmed=0, first_name=None,
				   second_name=None, third_name=None, fourth_name=None, address=None, no_email=0, date_of_birth=None):
	"""An existing servant (`servant`) or a new one gets `role` over `node` (a service, church, governorate or diocese; a
	class goes through add_class_servant). Their church and service memberships come with it. Possible duplicates of a new
	one come back first."""
	from coptic_sunday_school.permissions import SCOPE_DOCTYPE

	level = ROLE_LEVEL.get(role)
	if level in (None, "Class"):
		frappe.throw(_("Invalid role"))
	frappe.get_doc(SCOPE_DOCTYPE[level], node).check_permission("read")
	if not _may_give(role, node):
		frappe.throw(_("You can only assign roles below your own."), frappe.PermissionError)
	existing = bool(servant)
	if not servant:
		parts = (first_name, second_name, third_name, fourth_name)
		full_name = " ".join(p.strip() for p in parts if p and p.strip())
		if not cint(confirmed):
			matches = match_people("Sunday School Servant", full_name, mobile, date_of_birth)
			if matches:
				_remember_found("Sunday School Servant", [m["name"] for m in matches])
				return {"duplicates": matches}
		doc = frappe.get_doc({"doctype": "Sunday School Servant", "full_name": full_name, **dict(zip(NAME, parts)),
							  "gender": gender or None, "date_of_birth": date_of_birth or None, "mobile": mobile, "email": email,
							  "no_email": cint(no_email), "address": address})
		doc.flags.ignore_permissions = True  # the right over this place is checked just above
		doc.insert()
		servant = doc.name
	elif not _was_found("Sunday School Servant", servant):
		frappe.get_doc("Sunday School Servant", servant).check_permission("read")
	if existing and level == "Service":
		homes = join_requests.homes_needing_approval(servant, node)
		if homes:  # he serves in another service: its supervisor says yes first (join_requests.py)
			return join_requests.ask(servant, role, node, node, homes)
	place_servant(servant, role, node)
	return {"name": servant}


def place_servant(servant, role, node, klass=None):
	"""Give `servant` `role` over `node` (a class when `klass` is given), with the church and service memberships it needs.
	Whether the user may is checked by the callers (and by the assignment itself); also what an approved request does."""
	from coptic_sunday_school.people.doctype.servant_assignment.servant_assignment import belongs_to
	from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import _assign, join_class_places

	if klass:
		join_class_places(servant, klass, True)
	elif ROLE_LEVEL[role] in ("Service", "Church"):
		church = node if ROLE_LEVEL[role] == "Church" else frappe.db.get_value("Sunday School Service", node, "church")
		if not belongs_to(servant, "Church", church):
			_assign(servant, "Church Servant", church, True)
		if ROLE_LEVEL[role] == "Service" and not belongs_to(servant, "Service", node):
			_assign(servant, "Service Servant", node, True)
	if not frappe.db.exists("Servant Assignment", {"servant": servant, "assignment_role": role, "scope_name": node,
												   "status": ["in", ("Active", "Scheduled")]}):
		_assign(servant, role, node, True)


@frappe.whitelist(methods=["POST"])
def set_servant_role(klass, servant, role):
	"""His role in this class becomes `role`: the new one starts today, the other ends."""
	from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import add_assignment, end_assignment

	_class(klass)
	if role not in CLASS_ROLES:
		frappe.throw(_("Invalid role"))
	if not may_set_class_role(klass):
		frappe.throw(_("Only a service supervisor or above can change a servant's role in a class."), frappe.PermissionError)
	current = frappe.get_all("Servant Assignment", {"servant": servant, "class": klass, "scope_type": "Class",
													"status": ["in", ("Active", "Scheduled")]}, ["name", "assignment_role"],
							 ignore_permissions=True)
	if not any(a.assignment_role == role for a in current):
		add_assignment(servant, role, klass)
	for a in current:
		if a.assignment_role != role:
			end_assignment(a.name, "Moved", _("Now {0}").format(_(role)))


@frappe.whitelist(methods=["POST"])
def end_class_servant(klass, servant, reason=None):
	"""He no longer serves in this class (his church and service stay); the history keeps his time here."""
	from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import end_assignment

	_class(klass)
	names = frappe.get_all("Servant Assignment", {"servant": servant, "class": klass, "scope_type": "Class",
												  "status": ["in", ("Active", "Scheduled")]}, pluck="name", ignore_permissions=True)
	if not names:
		frappe.throw(_("He doesn't serve in this class."))
	for name in names:
		end_assignment(name, "Completed", reason)


@frappe.whitelist()
def get_servant(servant):
	doc = frappe.get_doc("Sunday School Servant", servant)
	doc.check_permission("read")
	from coptic_sunday_school.permissions import may_manage_servant

	manage = may_manage_servant(doc)
	return {**_profile(doc, () if manage else PRIVATE), "can_see_email": manage, "delete": delete_options(doc)}


@frappe.whitelist(methods=["POST"])
def save_servant(servant, values, merge_into_login=0, split_login=0):
	from coptic_sunday_school.permissions import may_manage_servant

	doc = frappe.get_doc("Sunday School Servant", servant)
	values = frappe.parse_json(values) or {}
	if ask := _contact_questions(doc, values, merge_into_login, split_login):
		return ask
	_save_profile(doc, values, () if may_manage_servant(doc) else PRIVATE)
	return get_servant(servant)


# ---- Points tab: the class's competitions ----

@frappe.whitelist()
def get_competitions(klass):
	from coptic_sunday_school.communication.doctype.class_competition.class_competition import get_competitions as standings

	_class(klass)
	return standings("Sunday School Class", klass) or []
