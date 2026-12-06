"""Frappe is the head of the permissions (asked for on 2026-11-07); this app takes its power from Frappe.

What a servant may do comes from two things Frappe itself keeps and shows on the User page and the User Permissions page:

	Roles            Class Servant, Class Supervisor, Service Supervisor, Church Admin, Governorate Supervisor,
	                 Diocese Admin: checkboxes on the user, next to SS Servant and SS Student.
	User Permissions the places he looks after (a class, a service, a church, a governorate, a diocese).

A role says what he is, a User Permission where. Which role applies where (Class Supervisor in C1 but only Class Servant
in C2) is kept by our own Servant Assignment records, with their dates and history. The rule that joins them:

	his power = what Frappe grants (the role AND the place)  ∩  what his assignments pair up

so removing a role, or a place, in Frappe takes the power away at once (permissions.get_assignments), and an assignment
can never give more than Frappe does. Church Servant / Service Servant are memberships and need no grant.

Both ways stay in step:
	assignment started / ended in the app  → his roles and User Permissions in Frappe follow (sync)
	role ticked / unticked on the User page → assignments follow (on_user_update)
	User Permission added / removed          → assignments follow (on_user_permission, on_user_permission_trash)
A role ticked with no place yet, or a place with no role yet, waits: it gives nothing until the other is there."""

import frappe
from frappe import _
from frappe.utils import add_days, getdate, today

from coptic_sunday_school.permissions import ROLE_RANK, ROLE_SCOPE, SCOPE_DOCTYPE

LEVEL_ROLES = tuple(ROLE_SCOPE)
LEVEL_OF_DOCTYPE = {v: k for k, v in SCOPE_DOCTYPE.items()}
MARK = "Servant Assignment"  # User Permissions made here apply to this doctype only: they say who looks after where
GRANTS_KEY = "ss_user_grants"


def granted(user):
	"""(roles, nodes): the level roles the user holds in Frappe and the places Frappe lets him look after
	({(doctype, name)}), cached until a role or User Permission changes."""
	cached = frappe.cache.hget(GRANTS_KEY, user)
	if cached is not None:
		return set(cached["roles"]), {tuple(n) for n in cached["nodes"]}
	roles = set(frappe.get_roles(user)) & set(LEVEL_ROLES)
	nodes = {(r.allow, r.for_value) for r in frappe.get_all(
		"User Permission", {"user": user, "allow": ["in", list(SCOPE_DOCTYPE.values())]}, ["allow", "for_value"],
		ignore_permissions=True)}
	frappe.cache.hset(GRANTS_KEY, user, {"roles": sorted(roles), "nodes": sorted(nodes)})
	return roles, nodes


def clear_grants_cache(doc=None, method=None):
	frappe.cache.delete_value(GRANTS_KEY)
	from coptic_sunday_school.permissions import clear_scope_cache

	clear_scope_cache()


def _active(user):
	return frappe.get_all("Servant Assignment", {"user": user, "is_active": 1, "assignment_role": ["in", list(LEVEL_ROLES)]},
						  ["name", "assignment_role", "scope_name", "scope_type"], ignore_permissions=True)


def _managed(user):
	return user and user not in ("Administrator", "Guest") and frappe.db.exists("User", user)


# ---- the app → Frappe ----

def sync(user, ended=None):
	"""His roles and places in Frappe follow his assignments: whatever he holds now is added; with `ended` (an assignment
	that has just ended or gone) the role and the place it alone gave are taken away. A role or place ticked in Frappe
	that no assignment has yet is left alone (it waits)."""
	if not _managed(user) or frappe.flags.ss_syncing:
		return
	frappe.flags.ss_syncing = True
	try:
		now = _active(user)
		want_roles = {a.assignment_role for a in now}
		want_nodes = {(SCOPE_DOCTYPE[a.scope_type], a.scope_name) for a in now}
		have_roles = {r.role: r.name for r in frappe.get_all("Has Role", {"parent": user, "parenttype": "User",
																		  "role": ["in", list(LEVEL_ROLES)]}, ["name", "role"])}
		for role in want_roles - set(have_roles):
			frappe.get_doc({"doctype": "Has Role", "parent": user, "parenttype": "User", "parentfield": "roles",
							"role": role}).insert(ignore_permissions=True)
		if ended and ended["role"] not in want_roles and ended["role"] in have_roles:
			frappe.delete_doc("Has Role", have_roles[ended["role"]], ignore_permissions=True, force=True)
		perms = {(p.allow, p.for_value): p.name for p in frappe.get_all(
			"User Permission", {"user": user, "allow": ["in", list(SCOPE_DOCTYPE.values())]}, ["name", "allow", "for_value"],
			ignore_permissions=True)}
		for allow, node in want_nodes - set(perms):
			frappe.get_doc({"doctype": "User Permission", "user": user, "allow": allow, "for_value": node,
							"apply_to_all_doctypes": 0, "applicable_for": MARK}).insert(ignore_permissions=True)
		if ended and ended["node"] not in want_nodes and ended["node"] in perms:
			frappe.delete_doc("User Permission", perms[ended["node"]], ignore_permissions=True, force=True)
		frappe.clear_cache(user=user)
	finally:
		frappe.flags.ss_syncing = False
		clear_grants_cache()


def on_assignment(doc, method=None):
	"""Servant Assignment on_update: what it gives is now in Frappe; one that has ended takes its role / place away."""
	if doc.assignment_role not in LEVEL_ROLES:
		return
	ended = None if doc.is_active or doc.status == "Scheduled" else {
		"role": doc.assignment_role, "node": (SCOPE_DOCTYPE[doc.scope_type], doc.scope_name)}
	sync(doc.user, ended)


def on_assignment_gone(doc, method=None):
	if doc.assignment_role in LEVEL_ROLES:
		sync(doc.user, {"role": doc.assignment_role, "node": (SCOPE_DOCTYPE[doc.scope_type], doc.scope_name)})


def sync_everyone():
	"""Every user, as of today (assignments start and end by date: tasks.refresh_assignment_status)."""
	for user in frappe.get_all("Servant Assignment", {"assignment_role": ["in", list(LEVEL_ROLES)], "user": ["is", "set"]},
							   pluck="user", distinct=True):
		sync(user)
	clear_grants_cache()


# ---- Frappe → the app ----

def _servant(user):
	return frappe.db.get_value("Sunday School Servant", {"user": user}, "name")


def _give(servant, role, node):
	"""An assignment of `role` over `node` (with the church and service it needs), unless he has it now."""
	from coptic_sunday_school.people.doctype.servant_assignment.servant_assignment import belongs_to
	from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import _assign, join_class_places

	if frappe.db.exists("Servant Assignment", {"servant": servant, "assignment_role": role, "scope_name": node,
											   "status": ["in", ("Active", "Scheduled")]}):
		return
	level = ROLE_SCOPE[role]
	if level == "Class":
		join_class_places(servant, node, True)
	elif level in ("Service", "Church"):
		church = node if level == "Church" else frappe.db.get_value("Sunday School Service", node, "church")
		if not belongs_to(servant, "Church", church):
			_assign(servant, "Church Servant", church, True)
		if level == "Service" and not belongs_to(servant, "Service", node):
			_assign(servant, "Service Servant", node, True)
	_assign(servant, role, node, True)


def _end(a, reason):
	from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import finish_assignment

	finish_assignment(frappe.get_doc("Servant Assignment", a), "Withdrawn", reason, ignore_permissions=True)


def on_user_update(doc, method=None):
	"""User on_update: a level role ticked on the User page gets assignments over the places he already holds at that level;
	one unticked ends its assignments."""
	if frappe.flags.ss_syncing or not _managed(doc.name) or not (servant := _servant(doc.name)):
		return
	ticked = {r.role for r in doc.get("roles") or []} & set(LEVEL_ROLES)
	have = {}
	for a in _active(doc.name):
		have.setdefault(a.assignment_role, []).append(a.name)
	frappe.flags.ss_syncing = True
	try:
		for role in ticked - set(have):
			places = frappe.get_all("User Permission", {"user": doc.name, "allow": SCOPE_DOCTYPE[ROLE_SCOPE[role]]},
									pluck="for_value", ignore_permissions=True)
			for node in places:
				_give(servant, role, node)
		for role in set(have) - ticked:
			for a in have[role]:
				_end(a, _("Role removed on the user page"))
	finally:
		frappe.flags.ss_syncing = False
		clear_grants_cache()


def on_user_permission(doc, method=None):
	"""A place added in Frappe's User Permissions: the user's role at that level (the lowest, when he has two) looks after it."""
	if frappe.flags.ss_syncing or doc.allow not in LEVEL_OF_DOCTYPE or not _managed(doc.user) or not (servant := _servant(doc.user)):
		return
	level = LEVEL_OF_DOCTYPE[doc.allow]
	roles = [r for r in set(frappe.get_roles(doc.user)) & set(LEVEL_ROLES) if ROLE_SCOPE[r] == level]
	if roles:
		frappe.flags.ss_syncing = True
		try:
			_give(servant, min(roles, key=ROLE_RANK.get), doc.for_value)
		finally:
			frappe.flags.ss_syncing = False
	clear_grants_cache()


def on_user_permission_trash(doc, method=None):
	"""A place taken away in Frappe: his assignments over it end."""
	if frappe.flags.ss_syncing or doc.allow not in LEVEL_OF_DOCTYPE or not _managed(doc.user):
		return
	frappe.flags.ss_syncing = True
	try:
		for a in frappe.get_all("Servant Assignment", {"user": doc.user, "is_active": 1, "scope_name": doc.for_value,
														"assignment_role": ["in", list(LEVEL_ROLES)]}, pluck="name"):
			_end(a, _("Place removed on the user permissions page"))
	finally:
		frappe.flags.ss_syncing = False
		clear_grants_cache()


# ---- check: assignments the login does not back ----

def ungranted_report():
	"""Read-only. Every active level-role assignment whose login does not give the role over the place (a role with no
	place, a place with no role), and those with no login at all. Run after a Sons of Light import; `sync_everyone` makes
	the first kind right."""
	from coptic_sunday_school.permissions import is_admin

	out = {"not_granted": [], "no_login": 0}
	for a in frappe.get_all("Servant Assignment", {"is_active": 1, "assignment_role": ["in", list(LEVEL_ROLES)]},
							["name", "servant", "user", "assignment_role", "scope_type", "scope_name"], ignore_permissions=True):
		if not a.user:
			out["no_login"] += 1
			continue
		if is_admin(a.user):
			continue
		roles, nodes = granted(a.user)
		if a.assignment_role not in roles or (SCOPE_DOCTYPE[a.scope_type], a.scope_name) not in nodes:
			out["not_granted"].append({"servant": a.servant, "user": a.user, "role": a.assignment_role, "place": a.scope_name,
									   "has_role": a.assignment_role in roles})
	out["count"] = len(out["not_granted"])
	return out
