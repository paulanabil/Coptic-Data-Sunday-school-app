"""Deleting an account (asked for on 2026-11-03). A student's or servant's profile and his login (User) are one
account: deleting either deletes the other, with everything that is about him — his enrollments or assignments,
attendance, follow-ups, points, achievements, profile-change requests and phone sign-ins. What he did for others
(meetings he submitted, points he gave, the audit log) keeps his name as it was.

What the sheet's Delete account does depends on where he is now and who taps it (plan), never on himself:
	every place of his is yours  → his account is deleted;
	some are elsewhere           → he is only taken out of yours (asked for the same day): his enrollments or
								   assignments there end, as the sheet's End does, and his account stays;
	none is yours                → nothing (no button).
A place is yours when you are above it: a student's class for its Class Servant and up, his service for a Service
Supervisor, his church for a Church Admin; a servant's role for someone above that role there, and at least a Class
Supervisor (a class supervisor takes out his class servants, a service supervisor its classes' servants and
supervisors…); his Church / Service Servant memberships for a Service Supervisor / Church Admin. A church or service
he is in only for places of yours inside it ends (or goes) with them. Administrators delete anyone.
A person with both profiles (a student who serves) keeps his login while the other profile is still there
(accounts.drop_login); deleting the login deletes both."""

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit

from coptic_sunday_school.permissions import ROLE_RANK, above_servant, best_rank, clear_scope_cache, is_admin

STUDENT, SERVANT = "Sunday School Student", "Sunday School Servant"
DELETING = "ss_deleting_user"  # frappe.flags: the login being deleted, whose profiles go with it
NODE = {"Class": ("class", "class_name", "Sunday School Class", "class_name"),
		"Service": ("service", "service", "Sunday School Service", "service_name"),
		"Church": ("church", "church", "Church", "church_name")}  # level → (field, best_rank's key, doctype, title)


def _rows(doc, now=True):
	"""His places (active enrollments / assignments, or every one when not `now`, latest first): each with its level,
	church / service / class, whether it is a membership (a church or service holding others), and the rank over it
	that may take him out of it."""
	if doc.doctype == STUDENT:
		rows = frappe.get_all("Student Enrollment", {"student": doc.name, **({"status": "Active"} if now else {})},
							  ["name", "level", "class", "service", "church"], order_by="creation desc", ignore_permissions=True)
		for r in rows:
			r.level = r.level or "Class"
			r.member = r.level != "Class"
			r.need = ROLE_RANK[{"Class": "Class Servant", "Service": "Service Supervisor", "Church": "Church Admin"}[r.level]]
		return rows
	rows = frappe.get_all("Servant Assignment", {"servant": doc.name, **({"status": ["in", ("Active", "Scheduled")]} if now else {})},
						  ["name", "assignment_role", "scope_type", "scope_name", "class", "service", "church"],
						  order_by="creation desc", ignore_permissions=True)
	for r in rows:
		rank = ROLE_RANK.get(r.assignment_role, 0)
		r.level, r.member = r.scope_type, not rank
		r.need = max(rank + 1, ROLE_RANK["Class Supervisor"]) if rank else \
			ROLE_RANK["Service Supervisor" if r.level == "Service" else "Church Admin"]
	return rows


def _yours(r, user, doc=None):
	node = NODE.get(r.level)
	if not (node and r.get(node[0])):
		return False
	where = {node[1]: r.get(node[0])}
	# and never someone at or above your own level there (asked 2026-11-04)
	return best_rank(**where, user=user) >= r.need and (doc is None or doc.doctype != SERVANT
														  or above_servant(doc.name, user=user, **where))


def _holds(c, r):
	"""Membership `c` (a church or service) holds place `r`."""
	return c.member and r is not c and (c.level == "Church" and r.level != "Church" and r.church == c.church
										or c.level == "Service" and r.level == "Class" and r.service == c.service)


def _title(r):
	node = NODE.get(r.level)
	value = node and r.get(node[0])
	return value and frappe.db.get_value(node[2], value, node[3]) or value or r.get("scope_name") or ""


def plan(doc, user=None):
	"""{"mode": "delete" | "remove" | None, "here": his places of yours, "elsewhere": the others} (module docstring)."""
	user = user or frappe.session.user
	if doc.get("user") == user:  # never himself
		return {"mode": None, "here": [], "elsewhere": []}
	if is_admin(user):
		return {"mode": "delete", "here": [], "elsewhere": []}
	rows = _rows(doc)
	if not rows:  # in nowhere now: whoever was over the last place he was in
		last = _rows(doc, now=False)[:1]
		return {"mode": "delete" if last and _yours(last[0], user, doc) else None, "here": [], "elsewhere": []}
	yours = [r for r in rows if _yours(r, user, doc)]
	holding = lambda c: any(_holds(c, r) for r in yours)  # noqa: E731
	elsewhere = [r for r in rows if r not in yours and not (r.member and holding(r))]
	if not yours:
		return {"mode": None, "here": [], "elsewhere": elsewhere}
	if not elsewhere:
		return {"mode": "delete", "here": yours, "elsewhere": []}
	# a church / service of his that holds only places of yours ends with them
	here = yours + [r for r in rows if r not in yours and r.member and holding(r) and not any(_holds(r, o) for o in elsewhere)]
	return {"mode": "remove", "here": here, "elsewhere": elsewhere}


def may_delete(doc, user=None):
	return plan(doc, user)["mode"] == "delete"


def delete_options(doc):
	"""For the sheet: what its Delete account would do, with the places' names."""
	p = plan(doc)
	return {"mode": p["mode"], "here": sorted({_title(r) for r in p["here"]}), "elsewhere": sorted({_title(r) for r in p["elsewhere"]})}


@frappe.whitelist(methods=["POST"])
def delete_account(doctype, name):
	"""The people sheet's Delete account: the profile, his login and everything about him (purge); or, when he is
	also elsewhere, only out of the places of the user's (plan)."""
	if doctype not in (STUDENT, SERVANT):
		frappe.throw(_("Not a person"))
	doc = frappe.get_doc(doctype, name)
	p = plan(doc)
	if p["mode"] == "delete":
		frappe.delete_doc(doctype, name, ignore_permissions=True, flags={"ss_may_delete": True})
	elif p["mode"] == "remove":
		_take_out(doc, p)
	else:
		frappe.throw(_("You can't delete {0}'s account.").format(doc.full_name), frappe.PermissionError)
	return {"mode": p["mode"], "full_name": doc.full_name}


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=5, seconds=15 * 60)
def delete_my_account(password):
	"""Delete my own account (the App Store requires it inside the app): his login, profile and everything about him
	(on_user_trash), after his password. An administrator can't (someone else must, so the site is never left without)."""
	user = frappe.session.user
	if user in ("Guest", "Administrator") or is_admin(user):
		frappe.throw(_("An administrator account can't be deleted here. Ask another administrator."), frappe.PermissionError)
	if not frappe.db.exists(SERVANT, {"user": user}):
		frappe.throw(_("Only a servant can delete his own account. Ask a servant to do it."), frappe.PermissionError)
	from frappe.utils.password import check_password

	try:
		check_password(user, password or "")
	except frappe.AuthenticationError:
		frappe.throw(_("Wrong password"), frappe.AuthenticationError)
	# as the people sheet's Delete account: through the profile (its login goes with it, accounts.drop_login), else the login
	frappe.flags.sol_really_delete = True  # his own account: gone for good, never kept in the Deleted accounts class
	for dt in (STUDENT, SERVANT):
		for name in frappe.get_all(dt, {"user": user}, pluck="name", ignore_permissions=True):
			frappe.delete_doc(dt, name, ignore_permissions=True, flags={"ss_may_delete": True})
	if frappe.db.exists("User", user):
		frappe.delete_doc("User", user, ignore_permissions=True)
	manager = getattr(frappe.local, "login_manager", None)
	if manager:  # a web request: sign out and forget the cookies (a test has no cookie jar)
		try:
			manager.logout(user=user)
		except AttributeError:
			pass
	return {"deleted": True}


def _take_out(doc, p):
	"""End his places of yours, classes first (as the sheet's End: one that started today goes, as a correction)."""
	reason = _("Removed here; still in {0}").format(", ".join(sorted({_title(r) for r in p["elsewhere"]})))
	if doc.doctype == STUDENT:
		from coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student import finish_enrollment

		dt, active, finish = "Student Enrollment", ("Active",), lambda d: finish_enrollment(d, "Withdrawn", reason)
	else:
		from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import finish_assignment

		dt, active = "Servant Assignment", ("Active", "Scheduled")
		finish = lambda d: finish_assignment(d, "Withdrawn", reason, ignore_permissions=True)  # noqa: E731
	for r in sorted(p["here"], key=lambda r: r.member):  # (ending a church / service ends what is inside it)
		if frappe.db.get_value(dt, r.name, "status") in active:
			finish(frappe.get_doc(dt, r.name))
	clear_scope_cache()


def check(doc):
	"""Profile on_trash: from the desk too, only who may_delete (the sheet's call and a deleted login have checked)."""
	if not (doc.flags.ss_may_delete or frappe.flags.get(DELETING) or may_delete(doc)):
		frappe.throw(_("You can't delete {0}'s account.").format(doc.full_name), frappe.PermissionError)


def purge(doc):
	"""Profile on_trash, before Frappe looks for records linking to him: everything about him goes."""
	if doc.doctype == STUDENT:
		for dt in ("Student Enrollment", "Follow-up Assignment", "Follow-up Review", "Points Transaction",
				   "Student Achievement", "Student Profile Change", "Student Face Sample"):
			frappe.db.delete(dt, {"student": doc.name})
		for child in ("Meeting Student Attendance", "Student Enrollment Tool Student"):
			frappe.db.delete(child, {"student": doc.name})
	else:
		for dt in ("Servant Assignment", "Follow-up Assignment", "Follow-up Review"):
			frappe.db.delete(dt, {"servant": doc.name})
		for child in ("Meeting Servant Attendance", "Lesson Leader Rotation Servant"):
			frappe.db.delete(child, {"servant": doc.name})
		frappe.db.set_value("Sunday School Meeting", {"lesson_leader": doc.name}, "lesson_leader", None, update_modified=False)
		clear_scope_cache()


def on_user_trash(doc, method=None):
	"""User on_trash: deleting a login deletes its profiles (and with them everything about him), and his phones."""
	frappe.flags[DELETING] = doc.name
	try:
		for dt in (STUDENT, SERVANT):
			for name in frappe.get_all(dt, {"user": doc.name}, pluck="name", ignore_permissions=True):
				frappe.delete_doc(dt, name, ignore_permissions=True)
	finally:
		frappe.flags[DELETING] = None
	frappe.db.delete("SS Device", {"user": doc.name})
	frappe.db.set_value("Servant Assignment", {"user": doc.name}, "user", None, update_modified=False)
