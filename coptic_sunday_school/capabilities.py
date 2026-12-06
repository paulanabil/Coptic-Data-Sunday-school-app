"""Who may do what, kept by Frappe (asked for on 2026-11-07, in place of the capability table in Sunday School Settings).

Every capability (award_points, create_servant_account, record_attendance …) is a Frappe Permission Type on the doctype
"Sunday School Settings". Role Permission Manager → Sunday School Settings then shows one column per capability and one row
per level role (Class Servant … Diocese Admin): tick what each role may do. Nothing else keeps these rules, and the app
adds no rights of its own: a capability needs the role ticked here AND the place (permissions.get_assignments, which is
itself Frappe's roles and User Permissions paired with the assignments, see frappe_grants.py).

Custom DocPerm is where Frappe stores the ticks; `roles_with` reads them (cached until one changes)."""

import frappe
from frappe.permissions import setup_custom_perms

from coptic_sunday_school.permissions import ROLE_RANK, ROLE_SCOPE

HOST = "Sunday School Settings"
CACHE_KEY = "ss_capability_roles"


def names():
	from coptic_sunday_school.install import DEFAULT_CAPABILITIES

	return list(DEFAULT_CAPABILITIES)


def roles_with(capability):
	"""The level roles the Role Permission Manager lets do `capability`."""
	cached = frappe.cache.hget(CACHE_KEY, "all")
	if cached is None:
		caps = names()
		try:
			rows = frappe.get_all("Custom DocPerm", {"parent": HOST, "permlevel": 0, "if_owner": 0}, ["role", *caps],
								  ignore_permissions=True)
		except Exception:  # the permission types aren't made yet (a site being set up)
			return []
		cached = {c: sorted({r.role for r in rows if r.get(c)}) for c in caps}
		frappe.cache.hset(CACHE_KEY, "all", cached)
	return cached.get(capability, [])


def minimum_role(capability):
	"""The lowest level role that holds `capability` (None: no level role does)."""
	roles = [r for r in roles_with(capability) if r in ROLE_RANK]
	return min(roles, key=ROLE_RANK.get) if roles else None


def clear_cache(doc=None, method=None):
	if doc is None or doc.get("parent") == HOST:
		frappe.cache.delete_value(CACHE_KEY)


def _legacy_rules():
	"""The old table's rules (capability → minimum role, None when switched off), if it is still there."""
	try:
		rows = frappe.db.sql("select capability, minimum_role, enabled from `tabSS Capability Rule` "
							 "where parent = %s", HOST, as_dict=True)
	except Exception:
		return {}
	return {r.capability: (r.minimum_role if r.enabled else None) for r in rows}


def ensure_capabilities():
	"""The permission types, and a row for each level role on Sunday School Settings. A role's row is filled once, from
	the old table if it still has rules, else from the defaults; after that the Role Permission Manager owns the ticks."""
	from coptic_sunday_school.install import DEFAULT_CAPABILITIES

	was, frappe.flags.in_migrate = frappe.flags.in_migrate, True  # Frappe lets permission types be made while migrating only
	for cap in DEFAULT_CAPABILITIES:
		name = f"{frappe.scrub(HOST)}_{cap}"
		if not frappe.db.exists("Permission Type", name):
			frappe.get_doc({"doctype": "Permission Type", "doc_type": HOST, "perm_type": cap}).insert(ignore_permissions=True)
	frappe.flags.in_migrate = was
	frappe.clear_cache(doctype="Custom DocPerm")
	frappe.clear_cache(doctype="DocPerm")
	frappe.clear_cache(doctype=HOST)
	setup_custom_perms(HOST)
	rules = {**DEFAULT_CAPABILITIES, **_legacy_rules()}
	for role in ROLE_SCOPE:
		if frappe.db.exists("Custom DocPerm", {"parent": HOST, "role": role, "permlevel": 0, "if_owner": 0}):
			continue
		row = {cap: int(bool(minimum) and ROLE_RANK[role] >= ROLE_RANK.get(minimum, 99)) for cap, minimum in rules.items()}
		like = role == "Priest" and frappe.db.get_value("Custom DocPerm", {"parent": HOST, "role": "Church Admin", "permlevel": 0,
																			"if_owner": 0}, list(rules), as_dict=True)
		if like:  # a priest is like a church admin: his ticks as they are now, not the defaults
			row = {cap: int(like.get(cap) or 0) for cap in rules}
		frappe.get_doc({"doctype": "Custom DocPerm", "parent": HOST, "parenttype": "DocType", "parentfield": "permissions",
						"role": role, "permlevel": 0, **row}).insert(ignore_permissions=True)
	clear_cache()
