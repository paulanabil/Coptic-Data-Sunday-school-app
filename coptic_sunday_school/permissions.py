"""Scope-based access control.

Frappe roles only say *what kind* of user someone is (SS Administrator / SS Servant / SS Student).
*Which* records they may touch comes from their active Servant Assignments:

	Diocese Admin           → everything under that diocese
	Governorate Supervisor  → every church in that governorate
	Church Admin            → one church
	Priest                  → one church, with a church admin's power (asked for on 2026-11-19)
	Service Supervisor      → one service (all its grades and classes)
	Class Supervisor        → one class
	Class Servant           → one class

	Church Servant / Service Servant are memberships, not authority: the servant belongs to that church /
	service, which is what lets him be given a service in that church, or a class in that service. They add
	no data access.

A servant can hold many assignments in different churches; scopes are unioned.
Students see only their own records. Everything here is enforced server-side via
`permission_query_conditions` (lists, reports, API) and `has_permission` (single documents).
"""

import frappe
from frappe.utils import getdate, today

ADMIN_ROLES = {"System Manager", "SS Administrator"}

ROLE_SCOPE = {
	"Class Servant": "Class",
	"Class Supervisor": "Class",
	"Service Supervisor": "Service",
	"Church Admin": "Church",
	"Priest": "Church",
	"Governorate Supervisor": "Governorate",
	"Diocese Admin": "Diocese",
}
ROLE_RANK = {r: i for i, r in enumerate((r for r in ROLE_SCOPE if r != "Priest"), start=1)}
ROLE_RANK["Priest"] = ROLE_RANK["Church Admin"]  # a priest is like a church admin: the same rank, neither above the other
MEMBER_SCOPE = {"Church Servant": "Church", "Service Servant": "Service"}  # rank 0: grant nothing
ASSIGNMENT_SCOPE = {**MEMBER_SCOPE, **ROLE_SCOPE}

SCOPE_DOCTYPE = {
	"Class": "Sunday School Class",
	"Service": "Sunday School Service",
	"Church": "Church",
	"Governorate": "Governorate",
	"Diocese": "Diocese",
}
# column on Sunday School Class that holds each level
CLASS_COLUMN = {"Class": "name", "Service": "service", "Church": "church", "Governorate": "governorate", "Diocese": "diocese"}

CACHE_KEY = "ss_user_scope"


# ---------- scope resolution ----------

def is_admin(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or bool(ADMIN_ROLES & set(frappe.get_roles(user)))


def get_assignments(user=None):
	"""His active assignments that Frappe grants (frappe_grants.py): a level role needs the Frappe role AND the User
	Permission for its place, so taking either away in Frappe takes the power away. Memberships need no grant."""
	user = user or frappe.session.user
	rows = frappe.get_all(
		"Servant Assignment",
		filters={"user": user, "is_active": 1},
		fields=["assignment_role", "scope_type", "scope_name", "class", "service", "church", "governorate", "diocese"],
		ignore_permissions=True,
	)
	if is_admin(user):
		return rows
	from coptic_sunday_school.frappe_grants import granted

	roles, nodes = granted(user)
	return [a for a in rows if a.assignment_role in MEMBER_SCOPE or (
		a.assignment_role in roles and (SCOPE_DOCTYPE[a.scope_type or ASSIGNMENT_SCOPE[a.assignment_role]], a.scope_name) in nodes)]


def get_scope(user=None):
	"""Return the user's resolved scope (cached in Redis; cleared on assignment/structure changes).

	down_* = nodes the user has authority over (data access)
	up_*   = ancestors of those nodes (read-only structure, e.g. a class servant may read its church)
	see_services = the services of his classes: a class servant / supervisor reads the students and servants there
	               (asked 2026-11-01), but edits only his own class's (may_manage_student / may_manage_servant)
	"""
	user = user or frappe.session.user
	cached = frappe.cache.hget(CACHE_KEY, user)
	if cached is not None:
		return cached

	scope = {k: set() for k in (
		"classes", "services", "churches", "governorates", "dioceses",
		"up_services", "up_churches", "up_governorates", "up_dioceses", "see_services",
	)}
	for a in get_assignments(user):
		level = a.scope_type or ASSIGNMENT_SCOPE.get(a.assignment_role)
		if not level or not a.scope_name:
			continue
		if a.assignment_role in MEMBER_SCOPE:
			_add_member_structure(scope, level, a.scope_name)
			continue
		{"Class": scope["classes"], "Service": scope["services"], "Church": scope["churches"],
		 "Governorate": scope["governorates"], "Diocese": scope["dioceses"]}[level].add(a.scope_name)
		rows = frappe.get_all(
			"Sunday School Class",
			filters={CLASS_COLUMN[level]: a.scope_name},
			fields=["name", "service", "church", "governorate", "diocese"],
			ignore_permissions=True,
		)
		for c in rows:
			if level == "Class":
				scope["see_services"].add(c.service)
			scope["classes"].add(c.name)
			scope["up_services"].add(c.service)
			scope["up_churches"].add(c.church)
			scope["up_governorates"].add(c.governorate)
			scope["up_dioceses"].add(c.diocese)
		# levels above the class (a supervisor of a church with no classes yet still sees the church)
		_add_ancestors(scope, level, a.scope_name)

	result = {k: sorted(v - {None}) for k, v in scope.items()}
	frappe.cache.hset(CACHE_KEY, user, result)
	return result


def _add_member_structure(scope, level, name):
	"""A member may read the church / service he belongs to (and what's above it), nothing below."""
	if level == "Service":
		scope["up_services"].add(name)
		name, level = frappe.db.get_value("Sunday School Service", name, "church"), "Church"
	if level == "Church" and name:
		scope["up_churches"].add(name)
		ch = frappe.db.get_value("Church", name, ["governorate", "diocese"], as_dict=True)
		if ch:
			scope["up_governorates"].add(ch.governorate)
			scope["up_dioceses"].add(ch.diocese)


def _add_ancestors(scope, level, name):
	if level == "Service":
		scope["up_services"].add(name)
		svc = frappe.db.get_value("Sunday School Service", name, ["church", "governorate", "diocese"], as_dict=True)
		if svc:
			scope["up_churches"].add(svc.church)
			scope["up_governorates"].add(svc.governorate)
			scope["up_dioceses"].add(svc.diocese)
	elif level == "Church":
		scope["up_churches"].add(name)
		ch = frappe.db.get_value("Church", name, ["governorate", "diocese"], as_dict=True)
		if ch:
			scope["up_governorates"].add(ch.governorate)
			scope["up_dioceses"].add(ch.diocese)
	elif level == "Governorate":
		scope["up_governorates"].add(name)
		scope["up_dioceses"].add(frappe.db.get_value("Governorate", name, "diocese"))
	elif level == "Diocese":
		scope["up_dioceses"].add(name)
	if level in ("Church", "Governorate", "Diocese"):
		col = {"Church": "church", "Governorate": "governorate", "Diocese": "diocese"}[level]
		for svc in frappe.get_all("Sunday School Service", filters={col: name}, pluck="name", ignore_permissions=True):
			scope["up_services"].add(svc)
		for ch in frappe.get_all("Church", filters={col: name} if col != "church" else {"name": name}, pluck="name", ignore_permissions=True):
			scope["up_churches"].add(ch)
			if level != "Church":
				scope["churches"].add(ch)
		if level == "Diocese":
			for g in frappe.get_all("Governorate", filters={"diocese": name}, pluck="name", ignore_permissions=True):
				scope["up_governorates"].add(g)
				scope["governorates"].add(g)


def clear_scope_cache(doc=None, method=None):
	frappe.cache.delete_value(CACHE_KEY)


def chosen_profile():
	"""The profile the signed-in person picked at the "which profile?" step (2026-11-10): the phone app sends it with
	every request (X-SS-Profile); otherwise the server keeps it for the login until the next sign-in or the next time the
	app is opened (accounts.set_profile / forget_profile)."""
	request = getattr(frappe.local, "request", None)
	headers = getattr(request, "headers", None)
	if headers and headers.get("X-SS-Profile"):
		return headers.get("X-SS-Profile")
	user = getattr(getattr(frappe.local, "session", None), "user", None)
	return frappe.cache.get_value(f"ss_profile_choice|{user}") if user and user != "Guest" else None


def _profile_of(doctype, role, user):
	"""His profile, if Frappe lets him have it: the login holds the role (SS Student / SS Servant). The role is the ceiling:
	take it off the User and he is no longer that student / servant to the app; tick it again and he is.
	A login with several student profiles (merged siblings) is the one he picked, else the oldest."""
	user = user or frappe.session.user
	names = frappe.get_all(doctype, {"user": user}, pluck="name", order_by="creation asc, name asc", ignore_permissions=True)
	if not names or not (user == "Administrator" or role in frappe.get_roles(user)):
		return None
	chosen = chosen_profile()
	if chosen in names:
		return chosen
	# a login that is both a servant and a student (merged, 2026-11-10) is one of them at a time: the profile picked,
	# the servant until he picks; otherwise the student's class would show among the servant's and the other way round
	other = "Sunday School Servant" if doctype == "Sunday School Student" else "Sunday School Student"
	others = frappe.get_all(other, {"user": user}, pluck="name", ignore_permissions=True)
	if others and (chosen in others or (not chosen and doctype == "Sunday School Student")):
		return None
	return names[0]


def student_of(user=None):
	return _profile_of("Sunday School Student", "SS Student", user)


def servant_of(user=None):
	return _profile_of("Sunday School Servant", "SS Servant", user)


# ---------- capabilities ("who can do what": Frappe's Role Permission Manager, capabilities.py) ----------

def get_minimum_role(capability):
	"""The lowest level role Frappe lets do `capability` (capabilities.py: Role Permission Manager → Sunday School Settings)."""
	from coptic_sunday_school.capabilities import minimum_role

	return minimum_role(capability)


def has_capability(capability, *, class_name=None, service=None, church=None, user=None):
	"""True if the user holds an assignment, granted by Frappe, in a role that Frappe lets do the capability (Role
	Permission Manager), whose scope covers the given class / service / church."""
	user = user or frappe.session.user
	if is_admin(user):
		return True
	from coptic_sunday_school.capabilities import roles_with

	allowed = set(roles_with(capability))
	if not allowed:
		return False
	target = _target_chain(class_name, service, church)
	if target is None:  # no node given (or it doesn't exist): never grant by default
		return False
	for a in get_assignments(user):
		if a.assignment_role not in allowed:
			continue
		level = a.scope_type or ASSIGNMENT_SCOPE[a.assignment_role]
		if target.get(level) == a.scope_name:
			return True
	return False


def best_rank(*, class_name=None, service=None, church=None, user=None):
	"""Highest assignment rank the user holds over the given node (0 = none)."""
	user = user or frappe.session.user
	target = _target_chain(class_name, service, church) or {}
	rank = 0
	for a in get_assignments(user):
		level = a.scope_type or ASSIGNMENT_SCOPE[a.assignment_role]
		if target.get(level) == a.scope_name:
			rank = max(rank, ROLE_RANK.get(a.assignment_role, 0))
	return rank


def servant_rank(servant, *, class_name=None, service=None, church=None):
	"""A servant's own highest rank over a node, by his active assignments (0 = none); with no node, anywhere.
	An administrator's login counts above every rank."""
	user = frappe.db.get_value("Sunday School Servant", servant, "user")
	if user and is_admin(user):
		return len(ROLE_RANK) + 1
	node = class_name or service or church
	target = _target_chain(class_name, service, church) or {} if node else None
	rank = 0
	for a in frappe.get_all("Servant Assignment", {"servant": servant, "is_active": 1},
							["assignment_role", "scope_type", "scope_name"], ignore_permissions=True):
		if target is None or target.get(a.scope_type or ASSIGNMENT_SCOPE.get(a.assignment_role)) == a.scope_name:
			rank = max(rank, ROLE_RANK.get(a.assignment_role, 0))
	return rank


def above_servant(servant, *, user=None, anywhere=False, **node):
	"""Is the user above this servant (asked 2026-11-04: nobody touches someone at or above his own level)? Over a
	node: a higher rank there than the servant's own there (a church admin of another church who serves in your class
	is yours in that class, never in his church). `anywhere`: higher than his highest rank anywhere (his profile)."""
	user = user or frappe.session.user
	if is_admin(user):
		return True
	theirs = servant_rank(servant) if anywhere else servant_rank(servant, **node)
	return not theirs or best_rank(**node, user=user) > theirs


def check_capability(capability, **kw):
	if not has_capability(capability, **kw):
		frappe.throw(frappe._("You are not allowed to do this here ({0}).").format(capability), frappe.PermissionError)


def _target_chain(class_name=None, service=None, church=None):
	if class_name:
		c = frappe.db.get_value("Sunday School Class", class_name, ["service", "church", "governorate", "diocese"], as_dict=True)
		return c and {"Class": class_name, "Service": c.service, "Church": c.church, "Governorate": c.governorate, "Diocese": c.diocese}
	if service:
		s = frappe.db.get_value("Sunday School Service", service, ["church", "governorate", "diocese"], as_dict=True)
		return s and {"Service": service, "Church": s.church, "Governorate": s.governorate, "Diocese": s.diocese}
	if church:
		c = frappe.db.get_value("Church", church, ["governorate", "diocese"], as_dict=True)
		return c and {"Church": church, "Governorate": c.governorate, "Diocese": c.diocese}
	return None


# ---------- SQL helpers ----------

def _in(column, values):
	if not values:
		return "1=0"
	return f"{column} in ({', '.join(frappe.db.escape(v) for v in values)})"


def _any(*conds):
	conds = [c for c in conds if c and c != "1=0"]
	return "(" + " or ".join(conds) + ")" if conds else "1=0"


def _t(doctype):
	return f"`tab{doctype}`"


# ---------- per-doctype rules ----------
# Each rule returns (sql_condition, python_check(doc, scope, user)).

def _class_scoped(doctype, student_field=None):
	def cond(scope, user):
		c = _in(f"{_t(doctype)}.`class`", scope["classes"])
		if student_field and (stu := student_of(user)):
			c = _any(c, f"{_t(doctype)}.`{student_field}` = {frappe.db.escape(stu)}")
		return c

	def check(doc, scope, user):
		if doc.get("class") in scope["classes"]:
			return True
		return bool(student_field and doc.get(student_field) and doc.get(student_field) == student_of(user))

	return cond, check


def _structure(doctype, up_key, down_key=None, column="name"):
	"""Org structure is readable up the tree; writes are gated by `manage_structure` capability."""
	def cond(scope, user):
		vals = set(scope[up_key]) | set(scope.get(down_key, []) if down_key else [])
		stu_vals = _student_structure(user, column if column != "name" else doctype)
		return _in(f"{_t(doctype)}.`{column}`", vals | stu_vals)

	def check(doc, scope, user):
		val = doc.get(column) if column != "name" else doc.name
		return val in set(scope[up_key]) | set(scope.get(down_key, []) if down_key else []) \
			or val in _student_structure(user, column if column != "name" else doctype)

	return cond, check


def _student_structure(user, key):
	"""Structure records a student may read: those of their own active enrollments."""
	stu = student_of(user)
	if not stu:
		return set()
	col = {"Sunday School Class": "class", "Sunday School Service": "service",
		   "Church": "church", "Governorate": "governorate", "Diocese": "diocese", "service": "service"}.get(key)
	if not col:
		return set()
	return set(frappe.get_all("Student Enrollment", filters={"student": stu, "status": "Active"}, pluck=col,
							  ignore_permissions=True)) - {None}


def _enrolled_in(scope, e):
	"""An enrollment (alias `e`) at any level inside the user's classes, services or churches."""
	return _any(_in(f"{e}.`class`", scope["classes"]), _in(f"{e}.service", scope["services"]),
				_in(f"{e}.church", scope["churches"]))


def _seen_in(scope, e):
	"""Where the user may read students: his classes, services, churches, and his classes' services."""
	return _any(_enrolled_in(scope, e), _in(f"{e}.service", scope.get("see_services", [])))


def _student_cond(scope, user):
	enrolled = _seen_in(scope, "e")
	c = f"""exists (select 1 from `tabStudent Enrollment` e where e.student = `tabSunday School Student`.name
			and e.status = 'Active' and {enrolled})""" if enrolled != "1=0" else "1=0"
	return _any(c, f"`tabSunday School Student`.`user` = {frappe.db.escape(user)}")


def _student_check(doc, scope, user):
	if doc.get("user") == user:
		return True
	if doc.is_new():
		# creating: into one of the user's classes (an import may fill the class later, then validate re-checks)
		chosen = {r.get("class") for r in doc.get("classes") or []} - {None}
		return bool(scope["classes"]) and doc.is_new() and chosen <= set(scope["classes"])
	return bool(frappe.db.sql(f"""select 1 from `tabStudent Enrollment` e where e.student = %s and e.status = 'Active'
		and {_seen_in(scope, "e")} limit 1""", doc.name))


def _servant_cond(scope, user):
	a = "`tabServant Assignment`"
	inner = _any(_in(f"{a}.`class`", scope["classes"]), _in(f"{a}.service", scope["services"]),
				 _in(f"{a}.church", scope["churches"]), _in(f"{a}.governorate", scope["governorates"]),
				 _in(f"{a}.diocese", scope["dioceses"]), _in(f"{a}.service", scope.get("see_services", [])))
	others = f"""exists (select 1 from {a} where {a}.servant = `tabSunday School Servant`.name
				 and {a}.is_active = 1 and {inner})""" if inner != "1=0" else "1=0"
	return _any(others, f"`tabSunday School Servant`.`user` = {frappe.db.escape(user)}")


def _servant_check(doc, scope, user):
	if doc.get("user") == user:
		return True
	return bool(frappe.db.sql(
		f"select 1 from `tabSunday School Servant` where name = %s and {_servant_cond(scope, user)} limit 1", doc.name))


def _assignment_cond(scope, user):
	a = "`tabServant Assignment`"
	return _any(_in(f"{a}.`class`", scope["classes"]), _in(f"{a}.service", scope["services"]),
				_in(f"{a}.church", scope["churches"]), _in(f"{a}.governorate", scope["governorates"]),
				_in(f"{a}.diocese", scope["dioceses"]), f"{a}.`user` = {frappe.db.escape(user)}")


def _assignment_check(doc, scope, user):
	return doc.get("user") == user or doc.get("class") in scope["classes"] or doc.get("service") in scope["services"] \
		or doc.get("church") in scope["churches"] or doc.get("governorate") in scope["governorates"] \
		or doc.get("diocese") in scope["dioceses"]


def _announcement_audience(classes, services, churches, governorates, dioceses):
	"""Match on the announcement's own level only: a class announcement must not leak to the whole service
	just because its row also stores the service."""
	t = _t("Sunday School Announcement")
	return _any(*(
		f"({t}.scope_type = '{level}' and {_in(f'{t}.`{col}`', vals)})"
		for level, col, vals in (("Class", "class", classes), ("Service", "service", services),
								 ("Church", "church", churches), ("Governorate", "governorate", governorates),
								 ("Diocese", "diocese", dioceses))
		if vals
	))


def _announcement_cond(scope, user):
	t = _t("Sunday School Announcement")
	mine = _announcement_audience(scope["classes"], scope["up_services"], scope["up_churches"],
								  scope["up_governorates"], scope["up_dioceses"])
	if stu := student_of(user):
		enr = frappe.get_all("Student Enrollment", filters={"student": stu, "status": "Active"},
							 fields=["class", "service", "church", "governorate", "diocese"], ignore_permissions=True)
		audience = _announcement_audience({e["class"] for e in enr} - {None}, {e.service for e in enr}, {e.church for e in enr},
										  {e.governorate for e in enr}, {e.diocese for e in enr})
		mine = _any(mine, f"({t}.docstatus = 1 and {audience})")  # submitted: drafts and cancelled stay with servants
	# to all app users (an administrator's): everyone's, once published
	return _any(mine, f"({t}.scope_type = 'App Users' and {t}.docstatus = 1)")


def _announcement_check(doc, scope, user):
	if not doc.is_new():
		return bool(frappe.db.sql(
			f"select 1 from `tabSunday School Announcement` where name=%s and {_announcement_cond(scope, user)}", doc.name))
	# create is checked before validate() resolves the audience, so resolve it here
	from coptic_sunday_school.utils import resolve_scope

	r = resolve_scope(doc.scope_type, doc.scope_name) if doc.scope_type and doc.scope_name else {}
	return r.get("class") in scope["classes"] or r.get("service") in scope["services"] \
		or r.get("church") in scope["churches"] or r.get("governorate") in scope["governorates"] \
		or r.get("diocese") in scope["dioceses"]


def _service_scoped(doctype, student_visible=False):
	def cond(scope, user):
		vals = set(scope["up_services"])
		if student_visible:
			vals |= _student_structure(user, "service")
		return _in(f"{_t(doctype)}.service", vals)

	def check(doc, scope, user):
		vals = set(scope["up_services"])
		if student_visible:
			vals |= _student_structure(user, "service")
		return doc.get("service") in vals

	return cond, check


_CLASS_POINTS = _service_scoped("Class Points", student_visible=True)


def _competition_cond(scope, user):
	"""Servants see their services' competitions; a student, those of his services marked Show to students."""
	t = _t("Class Competition")
	mine = _in(f"{t}.service", scope["up_services"])
	if stu := _student_structure(user, "service"):
		mine = _any(mine, f"({t}.show_to_students = 1 and {_in(f'{t}.service', stu)})")
	return mine


def _competition_check(doc, scope, user):
	return doc.get("service") in scope["up_services"] or bool(
		doc.get("show_to_students") and doc.get("service") in _student_structure(user, "service"))

RULES = {
	"Diocese": _structure("Diocese", "up_dioceses"),
	"Governorate": _structure("Governorate", "up_governorates"),
	"Church": _structure("Church", "up_churches"),
	"Sunday School Service": _structure("Sunday School Service", "up_services"),
	"Sunday School Class": _structure("Sunday School Class", "classes"),
	"Sunday School Student": (_student_cond, _student_check),
	"Sunday School Servant": (_servant_cond, _servant_check),
	"Servant Assignment": (_assignment_cond, _assignment_check),
	"Student Enrollment": (
		lambda s, u: _any(_enrolled_in(s, _t("Student Enrollment")), _class_scoped("Student Enrollment", "student")[0](s, u)),
		lambda d, s, u: d.get("service") in s["services"] or d.get("church") in s["churches"]
		or _class_scoped("Student Enrollment", "student")[1](d, s, u)),
	"Sunday School Meeting": _class_scoped("Sunday School Meeting"),
	"Point Category": _service_scoped("Point Category"),
	"Points Transaction": _class_scoped("Points Transaction", student_field="student"),
	"Gift Item": _service_scoped("Gift Item", student_visible=True),  # one list for the whole service
	"Gift Request": _class_scoped("Gift Request", student_field="student"),
	"Badge": _service_scoped("Badge", student_visible=True),  # one list for the whole service
	"Student Badge": _class_scoped("Student Badge", student_field="student"),
	# a class's score is visible across its service, like competitions (students see other classes' points);
	# new entries are checked by class, since the service is only fetched from it later
	"Class Points": (_CLASS_POINTS[0], lambda d, s, u: d.get("class") in s["classes"] or _CLASS_POINTS[1](d, s, u)),
	"Student Achievement": _class_scoped("Student Achievement", student_field="student"),
	"Follow-up Assignment": _class_scoped("Follow-up Assignment"),
	"Follow-up Review": _class_scoped("Follow-up Review"),
	"Visit Plan": _class_scoped("Visit Plan"),
	"Lesson Leader Rotation": _class_scoped("Lesson Leader Rotation"),
	"Sunday School Announcement": (_announcement_cond, _announcement_check),
	"Class Competition": (_competition_cond, _competition_check),
}


# writes that need a configurable capability over the record's own class / service (Settings → capabilities)
WRITE_CAPABILITY = {
	"Point Category": ("manage_point_categories", "service"),
	"Class Competition": ("manage_competitions", "service"),
	"Lesson Leader Rotation": ("assign_lesson_leader", "class"),
	"Follow-up Assignment": ("assign_followup", "class"),
	"Student Achievement": ("award_points", "class"),
}
WRITE_PTYPES = ("write", "create", "delete", "submit", "cancel", "amend")


def query_conditions(doctype, user=None):
	user = user or frappe.session.user
	if is_admin(user):
		return ""
	rule = RULES.get(doctype)
	if not rule:
		return ""
	return rule[0](get_scope(user), user)


def has_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if is_admin(user):
		return True
	rule = RULES.get(doc.doctype)
	if not rule:
		return True
	scope = get_scope(user)
	# a new church, service or class isn't in anyone's scope yet: where it is put is checked below
	if not (doc.doctype in STRUCTURE and _new(doc)) and not rule[1](doc, scope, user):
		return False
	# students are read-only everywhere except their own profile
	if ptype not in ("read", "print", "select") and "SS Servant" not in frappe.get_roles(user):
		return doc.doctype == "Sunday School Student" and doc.get("user") == user and ptype == "write"
	# a church admin does anything in his church, a service supervisor in his service (2026-11-04)
	if ptype == "delete" and not may_delete(doc, user):
		return False
	if ptype in WRITE_PTYPES and doc.doctype in STRUCTURE:
		return all(has_capability("manage_structure", **node, user=user) for node in _structure_nodes(doc, ptype))
	if ptype in WRITE_PTYPES and doc.doctype == "Sunday School Servant" and not doc.is_new():
		return may_manage_servant(doc, user)
	if ptype in WRITE_PTYPES and doc.doctype == "Sunday School Student" and not doc.is_new():
		return may_manage_student(doc, user)
	if ptype in WRITE_PTYPES and doc.doctype in WRITE_CAPABILITY:
		capability, key = WRITE_CAPABILITY[doc.doctype]
		return has_capability(capability, **{"class_name" if key == "class" else key: doc.get(key)}, user=user)
	return True


# Their DocTypes give SS Servant write / create / delete (and the meeting delete) so Frappe reaches this hook at all; without
# them a church admin was refused before his place was looked at (fixed 2026-11-16). The hook above decides.
STRUCTURE = ("Church", "Sunday School Service", "Sunday School Class")


def _new(doc):
	return doc.is_new() or not doc.name  # (a doc built from a dict is new before insert() marks it)


def _structure_nodes(doc, ptype="write"):
	"""Where a church, service or class is judged: an edit over itself (and the place it is moved to); adding or
	deleting one, over the place it is in (a service supervisor edits his service, his church admin adds or deletes it)."""
	if doc.doctype == "Church":
		return [{"church": doc.name}]
	key, up_key = ("service", "church") if doc.doctype == "Sunday School Service" else ("class_name", "service")
	up = {up_key: doc.get(up_key)}
	if _new(doc) or ptype == "delete":
		nodes = [up]
	else:
		nodes = [{key: doc.name}]
		if frappe.db.get_value(doc.doctype, doc.name, up_key) != doc.get(up_key):
			nodes.append(up)
	return [n for n in nodes if all(n.values())] or [{}]


def may_delete(doc, user=None):
	"""Deleting is `delete_records` (default: Service Supervisor and up) over the record's class, service or church; a
	person, as the people sheet's Delete account (delete_account.plan)."""
	user = user or frappe.session.user
	if is_admin(user):
		return True
	if doc.doctype in ("Sunday School Student", "Sunday School Servant"):  # a person: the people sheet's own rules
		from coptic_sunday_school.delete_account import may_delete as may_delete_account

		return may_delete_account(doc, user)
	if doc.doctype in STRUCTURE:
		nodes = _structure_nodes(doc, "delete")
	else:
		nodes = [next(({kw: doc.get(key)} for key, kw in (("class", "class_name"), ("service", "service"),
														   ("church", "church")) if doc.get(key)), {})]
	return all(has_capability("delete_records", **n, user=user) for n in nodes)


def has_year_permission(doc, ptype=None, user=None, debug=False):
	"""hooks has_permission: the academic years are added and edited by a church admin and above (2026-11-04);
	everyone reads them."""
	user = user or frappe.session.user
	if ptype in ("read", "print", "select") or is_admin(user):
		return True
	from coptic_sunday_school.structure import runs_a_church

	return ptype in ("write", "create") and runs_a_church(user)


def may_set_class_role(class_name, user=None):
	"""Switching a servant between Class Servant and Class Supervisor is a Service Supervisor's over that class, or
	above (asked 2026-11-01): a class supervisor or class servant can't."""
	user = user or frappe.session.user
	return is_admin(user) or best_rank(class_name=class_name, user=user) >= ROLE_RANK["Service Supervisor"]


def may_manage_student(doc, user=None):
	"""A student is edited by those serving over one of his classes now (his class's servants and supervisors, the
	service supervisor, church admin and up); anyone else who can see him only reads (2026-11-01)."""
	user = user or frappe.session.user
	if is_admin(user) or doc.get("user") == user:
		return True
	return any(best_rank(class_name=k, user=user) >= ROLE_RANK["Class Servant"] for k in frappe.get_all(
		"Student Enrollment", {"student": doc.name, "status": "Active", "class": ["is", "set"]}, pluck="class",
		ignore_permissions=True))


def may_manage_servant(doc, user=None):
	"""Another servant's data (and e-mail) belongs to those with create_servant_account over a place he serves in
	(default: Service Supervisor+), and to the Class Supervisor of a class he serves in (2026-11-01); a class
	servant has only his own."""
	user = user or frappe.session.user
	if is_admin(user) or doc.get("user") == user:
		return True
	for a in frappe.get_all("Servant Assignment", {"servant": doc.name, "is_active": 1}, ["class", "service", "church"],
							ignore_permissions=True):
		node = {"class_name": a["class"]} if a["class"] else {"service": a.service} if a.service else {"church": a.church}
		if not any(node.values()) or not above_servant(doc.name, user=user, anywhere=True, **node):
			continue  # only someone above his highest role anywhere edits his profile (2026-11-04)
		if has_capability("create_servant_account", user=user, **node):
			return True
		if a["class"] and best_rank(class_name=a["class"], user=user) >= ROLE_RANK["Class Supervisor"]:
			return True
	return False


# one tiny function per doctype, because Frappe calls permission_query_conditions with (user) only;
# hooks.py builds its entries from RULES with the same naming, so a new doctype can't be forgotten
for _dt in RULES:
	globals()[f"pqc_{_dt.lower().replace(' ', '_').replace('-', '_')}"] = (
		lambda user=None, doctype=None, _dt=_dt: query_conditions(_dt, user)
	)
