"""The Structure page (page church-structure, public/js/ss_ui.js): churches → services → classes as a drill-down,
each level added or edited in a sheet, with the service's meeting days and competitions, the servants who lead each church and service, and the grades and academic years.

Reads follow the viewer's scope (frappe.get_list); every save goes through the doctype's own permissions and
rules (structure is an administrator's, competitions a service supervisor's), never ignore_permissions."""

import frappe
from coptic_sunday_school.join_requests import pending_count, sees_list
from frappe import _
from frappe.utils import cint, get_time

from coptic_sunday_school.permissions import (MEMBER_SCOPE, ROLE_RANK, above_servant, best_rank, get_assignments,
											  has_capability, is_admin)

# what each sheet shows and saves; the full form keeps the rest
EDITABLE = {
	"Church": ("church_name", "church_code", "governorate", "is_active", "phone", "address", "city", "logo"),
	"Sunday School Service": ("service_name", "church", "sequence", "is_active", "description", "meeting_days"),
	"Sunday School Class": ("class_name", "service", "grade", "academic_year", "is_active", "weekly_points_limit",
							"points_per_attendance", "streak_length", "streak_bonus_points"),
	"SS Academic Year": ("year_name", "start_date", "end_date", "is_current"),
	"Governorate": ("governorate_name", "diocese", "is_active"),
	"Diocese": ("diocese_name", "bishop_name", "is_active", "description"),
	"Grade": ("grade_name_ar", "grade_name_en", "stage", "sequence"),
	"Class Competition": ("title", "service", "metric", "start_date", "end_date", "show_to_students", "description"),
}
# the roles held over a church or a service: its leaders, then everyone who serves there (a membership: he belongs
# to that church / service and it grants nothing; it comes with his class, and a leader keeps it)
LEVEL_ROLES = {"Church": ("Church Admin", "Church Servant"), "Service": ("Service Supervisor", "Service Servant")}
NODE_KEY = {"Church": "church", "Service": "service"}


def may_grant_leader(level, node):
	"""Making someone Church Admin / Service Supervisor here: create_servant_account over it and a rank above that
	role (a governorate supervisor makes church admins, a church admin service supervisors), as on save."""
	if is_admin():
		return True
	leader = LEVEL_ROLES[level][0]
	kw = {NODE_KEY[level]: node}
	return has_capability("create_servant_account", **kw) and best_rank(**kw) > ROLE_RANK[leader]
DAY_FIELDS = ("weekday", "start_time", "end_time")


def _day(r):
	# times as 09:00:00 (a timedelta prints 9:00:00, which <input type=time> refuses)
	return {"weekday": r.get("weekday"),
			**{f: r.get(f) and get_time(r.get(f)).strftime("%H:%M:%S") for f in ("start_time", "end_time")}}


def _check(doctype):
	if doctype not in EDITABLE:
		frappe.throw(_("Not editable here"), frappe.PermissionError)


def _days(services):
	rows = frappe.get_all("Service Meeting Day", {"parent": ["in", services or [""]], "parenttype": "Sunday School Service"},
						  ["parent", *DAY_FIELDS], order_by="idx asc", ignore_permissions=True)
	out = {}
	for r in rows:
		out.setdefault(r.parent, []).append(_day(r))
	return out


def _count(doctype, field, names, filters):
	if not names:
		return {}
	return dict(frappe.db.sql(f"""select `{field}`, count(distinct {"student" if doctype == "Student Enrollment" else "servant"})
		from `tab{doctype}` where `{field}` in %(names)s and {filters} group by `{field}`""", {"names": names}))


def _can(doctype, ptype="create", doc=None):
	# frappe.has_permission is quiet (doc.has_permission would msgprint a "no", which only hides a button)
	return bool(frappe.has_permission(doctype, ptype, doc))


def _can_add(doctype, **where):
	# asked of a new record in that place: the role allows any servant to add, his rank where (permissions.py)
	return _can(doctype, "create", frappe.get_doc({"doctype": doctype, **where}))


def _sees_setup():
	"""Grades and academic years are for those who run a service (a Service Supervisor and above): a class servant or
	supervisor sees just his own church, service and classes."""
	return is_admin() or any(ROLE_RANK.get(a.assignment_role, 0) >= ROLE_RANK["Service Supervisor"] for a in get_assignments())


def runs_a_church(user=None):
	"""The academic years are a church admin's and above, who add and edit them (2026-11-04); the grades, the system's
	own list, an administrator's only."""
	return is_admin(user) or any(ROLE_RANK.get(a.assignment_role, 0) >= ROLE_RANK["Church Admin"]
								 for a in get_assignments(user))


@frappe.whitelist()
def get_level(church=None, service=None, class_name=None):
	"""One level of the tree: the churches (with the academic years), a church's services, a service's classes
	with its competitions, or one class with everything about it. `can` says what the viewer may add."""
	if class_name:
		return _class_level(class_name)
	if service:
		svc = frappe.get_doc("Sunday School Service", service)
		svc.check_permission("read")
		classes = frappe.get_list("Sunday School Class", {"service": service},
								  ["name", "class_name", "grade", "academic_year", "is_active"],
								  order_by="is_active desc, sequence asc, class_name asc", limit=0)
		names = [c.name for c in classes]
		students = _count("Student Enrollment", "class", names, "status='Active'")
		servants = _count("Servant Assignment", "class", names, "is_active=1")
		for c in classes:
			c.students, c.servants = students.get(c.name, 0), servants.get(c.name, 0)
		return {
			"service": {"name": svc.name, "title": svc.service_name, "church": svc.church, "is_active": svc.is_active,
						"church_title": frappe.db.get_value("Church", svc.church, "church_name"),
						"days": _days([svc.name]).get(svc.name, [])},
			"classes": classes,
			"competitions": frappe.get_list("Class Competition", {"service": service},
											["name", "title", "metric", "start_date", "end_date", "status"],
											order_by="start_date desc", limit=20),
			"servants": _level_servants("Service", service),
			"approvals": pending_count(service) if sees_list(service) else None,  # the approval list's tab (join_requests.py)
			"can": {"service": _can(svc.doctype, "write", svc), "class": _can_add("Sunday School Class", service=service),
					"competition": _can("Class Competition") and (is_admin() or has_capability("manage_competitions", service=service))},
		}
	if church:
		ch = frappe.get_doc("Church", church)
		ch.check_permission("read")
		services = frappe.get_list("Sunday School Service", {"church": church}, ["name", "service_name", "is_active"],
								   order_by="is_active desc, sequence asc, service_name asc", limit=0)
		days = _days([s.name for s in services])
		counts = dict(frappe.db.sql("""select service, count(*) from `tabSunday School Class` where is_active=1
			and service in %(s)s group by service""", {"s": [s.name for s in services] or [""]}))
		for s in services:
			s.days, s.classes = days.get(s.name, []), counts.get(s.name, 0)
		return {"church": {"name": ch.name, "title": ch.church_name, "governorate": ch.governorate, "is_active": ch.is_active,
						   "governorate_title": frappe.db.get_value("Governorate", ch.governorate, "governorate_name")},
				"services": services,
				"servants": _level_servants("Church", church),
				"can": {"church": _can(ch.doctype, "write", ch), "service": _can_add("Sunday School Service", church=church)}}
	churches = frappe.get_list("Church", fields=["name", "church_name", "governorate", "is_active", "city"],
							   order_by="is_active desc, church_name asc", limit=0)
	counts = dict(frappe.db.sql("""select church, count(*) from `tabSunday School Service` where is_active=1
		and church in %(c)s group by church""", {"c": [c.name for c in churches] or [""]}))
	for c in churches:
		c.services = counts.get(c.name, 0)
	return {
		"churches": churches,
		"years": frappe.get_all("SS Academic Year", fields=["name", "year_name", "start_date", "end_date", "is_current"],
								order_by="start_date desc") if runs_a_church() else [],
		"governorates": frappe.get_list("Governorate", fields=["name", "governorate_name", "diocese", "is_active"],
										order_by="governorate_name asc", limit=0),
		"dioceses": frappe.get_list("Diocese", fields=["name", "diocese_name", "is_active"], order_by="diocese_name asc", limit=0),
		"grades": frappe.get_all("Grade", fields=["name", "grade_name_ar", "grade_name_en", "stage", "sequence"],
								 order_by="sequence asc") if is_admin() else [],  # the system's own list (2026-11-04)
		"is_admin": is_admin(),
		"can": {"church": _can("Church"), "year": _can_add("SS Academic Year"), "governorate": _can("Governorate"),
				"diocese": _can("Diocese"), "grade": _can("Grade")},
	}


@frappe.whitelist()
def get_values(doctype, name):
	_check(doctype)
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	out = {f: doc.get(f) for f in EDITABLE[doctype] if f != "meeting_days"}
	if "meeting_days" in EDITABLE[doctype]:
		out["meeting_days"] = [_day(r) for r in doc.meeting_days]
	out["can_write"] = _can(doctype, "write", doc)
	return out


@frappe.whitelist(methods=["POST"])
def save(doctype, values, name=None):
	"""Add (no `name`) or edit one record: only the sheet's fields are taken."""
	_check(doctype)
	values = {k: v for k, v in (frappe.parse_json(values) or {}).items() if k in EDITABLE[doctype]}
	days = values.pop("meeting_days", None)
	doc = frappe.get_doc(doctype, name) if name else frappe.new_doc(doctype)
	doc.update(values)
	if days is not None:
		doc.set("meeting_days", [{f: d.get(f) or None for f in DAY_FIELDS} for d in days if d.get("weekday")])
	if "is_active" in values:
		doc.is_active = cint(values["is_active"])
	doc.save() if name else doc.insert()
	return doc.name


def _class_level(class_name):
	"""A class's own screen (asked 2026-11-01): its place, counts, settings, the service's meeting days, its servants
	(supervisors first; add one, change his role or remove him: the My class hub's rules) and its competitions."""
	from coptic_sunday_school import hub
	from coptic_sunday_school.communication.doctype.class_competition.class_competition import get_competitions
	from coptic_sunday_school.ledger import class_balance

	doc = frappe.get_doc("Sunday School Class", class_name)
	doc.check_permission("read")
	setup = _sees_setup()
	svc = frappe.db.get_value("Sunday School Service", doc.service, ["service_name", "church"], as_dict=True) or {}
	students = frappe.db.count("Student Enrollment", {"class": doc.name, "status": "Active"})
	servants = hub.get_servants(doc.name)
	return {
		"class": {"name": doc.name, "title": doc.class_name, "is_active": doc.is_active, "service": doc.service,
				  "service_title": svc.get("service_name"), "church": doc.church or svc.get("church"),
				  "church_title": frappe.db.get_value("Church", doc.church or svc.get("church"), "church_name"),
				  "grade": doc.grade if setup else None, "academic_year": doc.academic_year if setup else None,
				  "weekly_points_limit": doc.weekly_points_limit,
				  "points_per_attendance": doc.points_per_attendance, "streak_length": doc.streak_length,
				  "streak_bonus_points": doc.streak_bonus_points,
				  "days": _days([doc.service]).get(doc.service, []), "students": students,
				  "servants": len(servants["servants"]), "class_points": class_balance(doc.name)},
		"servants": servants,
		"competitions": get_competitions("Sunday School Class", doc.name),
		"can": {"class": _can(doc.doctype, "write", doc),
				"service": _can("Sunday School Service", "write", frappe.get_doc("Sunday School Service", doc.service))},
	}


# ---- the servants who lead a church or a service, and how many serve there ----

def _level_servants(level, node):
	from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import _grantable_roles, _may_assign

	rows = frappe.get_all("Servant Assignment", {"scope_type": level, "scope_name": node, "status": ["in", ("Active", "Scheduled")]},
						  ["name", "servant", "assignment_role", "start_date"], order_by="start_date asc", ignore_permissions=True)
	info = {s.name: s for s in frappe.get_all("Sunday School Servant", {"name": ["in", [r.servant for r in rows] or [""]],
																		 "status": "Active"},
											  ["name", "display_name as full_name", "servant_image", "mobile"], ignore_permissions=True)}
	above = lambda s: above_servant(s, **{NODE_KEY[level]: node})  # noqa: E731  his role here is yours to switch
	leaders = [{"assignment": r.name, "servant": r.servant, "role": r.assignment_role, "full_name": info[r.servant].full_name,
				"image": info[r.servant].servant_image, "mobile": info[r.servant].mobile,
				"can_end": _may_assign(frappe.get_doc("Servant Assignment", r.name)), "above": above(r.servant)}
			   for r in rows if r.assignment_role not in MEMBER_SCOPE and r.servant in info]
	grantable = set(_grantable_roles())
	# everyone who belongs here (membership) and isn't a leader: each can be made one with a tap
	led = {l["servant"] for l in leaders}
	members = [{"servant": r.servant, "full_name": info[r.servant].full_name, "image": info[r.servant].servant_image,
				"mobile": info[r.servant].mobile, "above": above(r.servant)}
			   for r in rows if r.assignment_role == LEVEL_ROLES[level][1] and r.servant in info and r.servant not in led]
	members.sort(key=lambda m: m["full_name"] or "")
	return {"leaders": leaders, "members": members, "count": len({r.servant for r in rows}),
			"roles": [r for r in LEVEL_ROLES[level] if r in grantable], "can_set_role": may_grant_leader(level, node)}


@frappe.whitelist(methods=["POST"])
def add_level_servant(level, node, servant, role):
	"""`servant` gets `role` over the church or service (a service first brings its church's membership)."""
	from coptic_sunday_school.people.doctype.servant_assignment.servant_assignment import belongs_to
	from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import add_assignment

	if level not in LEVEL_ROLES or role not in LEVEL_ROLES[level]:
		frappe.throw(_("Invalid role"))
	frappe.get_doc("Sunday School Servant", servant).check_permission("read")
	if level == "Service":
		church = frappe.db.get_value("Sunday School Service", node, "church")
		if not belongs_to(servant, "Church", church):
			add_assignment(servant, "Church Servant", church)
	if frappe.db.exists("Servant Assignment", {"servant": servant, "assignment_role": role, "scope_name": node,
											   "status": ["in", ("Active", "Scheduled")]}):
		frappe.throw(_("He already has this role here."))
	return add_assignment(servant, role, node)


@frappe.whitelist(methods=["POST"])
def set_level_role(level, node, servant, role):
	"""His role over this church / service becomes `role`: the leader role starts today (his membership stays), or
	going back to the membership ends the leader role. Who may: may_grant_leader (checked again on save)."""
	from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import add_assignment, end_assignment

	if level not in LEVEL_ROLES or role not in LEVEL_ROLES[level]:
		frappe.throw(_("Invalid role"))
	if not may_grant_leader(level, node):
		frappe.throw(_("You can only assign roles below your own."), frappe.PermissionError)
	leader, member = LEVEL_ROLES[level]
	current = frappe.get_all("Servant Assignment", {"servant": servant, "scope_type": level, "scope_name": node,
													"status": ["in", ("Active", "Scheduled")]}, ["name", "assignment_role"],
							 ignore_permissions=True)
	have = {a.assignment_role for a in current}
	if role == leader:
		if leader not in have:
			add_level_servant(level, node, servant, leader)
		return
	if member not in have:
		add_assignment(servant, member, node)
	for a in current:
		if a.assignment_role == leader:
			end_assignment(a.name, "Moved", _("Now {0}").format(_(member)))


@frappe.whitelist(methods=["POST"])
def end_level_servant(assignment, reason=None):
	from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import end_assignment

	end_assignment(assignment, "Completed", reason)


# ---- competitions ----

@frappe.whitelist()
def get_competition(name):
	doc = frappe.get_doc("Class Competition", name)
	doc.check_permission("read")
	return {**{f: doc.get(f) for f in EDITABLE["Class Competition"]}, "name": doc.name,
			"classes": [{"class": r.get("class"), "class_name": r.class_name, "manual_score": r.manual_score} for r in doc.classes],
			"standings": doc.get_standings(), "can_write": _can("Class Competition", "write", doc)}


@frappe.whitelist(methods=["POST"])
def save_competition(values, classes, name=None):
	"""Add or edit a competition: its fields, and the classes that take part (with their scores when they're set
	by hand)."""
	values = {k: v for k, v in (frappe.parse_json(values) or {}).items() if k in EDITABLE["Class Competition"]}
	doc = frappe.get_doc("Class Competition", name) if name else frappe.new_doc("Class Competition")
	doc.update(values)
	doc.show_to_students = cint(values.get("show_to_students"))
	doc.set("classes", [{"class": c.get("class"), "manual_score": c.get("manual_score") or 0}
						for c in frappe.parse_json(classes) or [] if c.get("class")])
	doc.save() if name else doc.insert()
	return doc.name
