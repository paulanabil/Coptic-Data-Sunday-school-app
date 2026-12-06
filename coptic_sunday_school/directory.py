"""The People page (page people, public/js/ss_ui.js): every student and servant the user can see, found by name or
mobile, by place, or as those without a class. Opening one shows his sheet (hub.py) with all his classes."""

import frappe
from frappe.utils import cint

from coptic_sunday_school import fuzzy
from coptic_sunday_school.hub import _phones

KINDS = {  # doctype, photo, the table that places him, and its link to the person
	"Students": ("Sunday School Student", "student_image", "Student Enrollment", "student", {"status": "Active", "level": "Class"}),
	"Servants": ("Sunday School Servant", "servant_image", "Servant Assignment", "servant", {"is_active": 1, "scope_type": "Class"}),
}
PAGE = 30


@frappe.whitelist()
def search(kind="Students", txt=None, place_type=None, place=None, no_class=0, inactive=0, start=0, sort=None):
	"""One page of people (by name, or best match first when `txt` is given), each with his current classes.
	`place_type`/`place`: only those in that church, service or class; `no_class`: only those in no class now;
	`inactive`: the inactive ones instead. `sort`: name_desc | newest | oldest (else A to Z, or best match first
	when `txt` is given)."""
	doctype, image, table, key, active = KINDS[kind]
	filters = [[doctype, "status", "=", "Inactive" if cint(inactive) else "Active"]]
	found = fuzzy.names(doctype, txt)  # forgiving search, best match first; None: no text, everyone
	if found is not None:
		filters.append([doctype, "name", "in", found or [""]])
	if place_type in ("church", "service", "class") and place:
		where = {"status": "Active"} if kind == "Students" else {"is_active": 1}
		filters.append([doctype, "name", "in", frappe.get_all(table, {**where, place_type: place}, pluck=key, distinct=True,
															  ignore_permissions=True) or [""]])
	if cint(no_class):
		placed = frappe.get_all(table, active, pluck=key, distinct=True, ignore_permissions=True)
		filters.append([doctype, "name", "not in", placed or [""]])
	fields = ["name", "full_name", f"{image} as image", "mobile"] + (["display_name"] if kind != "Students" else [])
	if kind == "Students":  # the parents' numbers too: a call or WhatsApp from the list asks whose
		fields += ["father_mobile", "father_name", "mother_mobile", "mother_name", "parent_mobile", "parent_name"]
	order = {"name_desc": "full_name desc", "newest": "creation desc", "oldest": "creation asc"}.get(sort)
	if found is None or order:
		rows = frappe.get_list(doctype, filters=filters, fields=fields, order_by=order or "full_name asc",
							   start=cint(start), limit=PAGE + 1)
	else:
		rows = fuzzy.order(frappe.get_list(doctype, filters=filters, fields=fields, limit=0), found)
		rows = rows[cint(start):cint(start) + PAGE + 1]
	more = len(rows) > PAGE
	rows = rows[:PAGE]
	for r in rows:  # a priest with his title
		if r.get("display_name"):
			r.full_name = r.pop("display_name")
	classes = {}
	for person, klass in frappe.get_all(table, {**active, key: ["in", [r.name for r in rows] or [""]]}, [key, "class"],
										as_list=True, ignore_permissions=True):
		classes.setdefault(person, []).append(klass)
	titles = dict(frappe.get_all("Sunday School Class", {"name": ["in", sum(classes.values(), []) or [""]]},
								 ["name", "class_name"], as_list=True, ignore_permissions=True))
	for r in rows:
		r.classes = [{"name": c, "title": titles.get(c, c)} for c in dict.fromkeys(classes.get(r.name, []))]
		r.phones = _phones(r)
	can_add = bool(frappe.has_permission(doctype, "create"))
	if kind == "Servants" and not can_add:  # a servant may add where he looks after a church, a service or a class
		from coptic_sunday_school.hub import get_servant_places

		can_add = bool(get_servant_places()["roles"])
	return {"people": rows, "more": more, "can_add": can_add}


@frappe.whitelist()
def places():
	"""The churches, services and classes the user can see, for the filter: each service with its church, each class
	with its service."""
	return {
		"churches": frappe.get_list("Church", {"is_active": 1}, ["name", "church_name as title"], order_by="church_name asc",
									limit=0),
		"services": frappe.get_list("Sunday School Service", {"is_active": 1}, ["name", "service_name as title", "church"],
									order_by="sequence asc, service_name asc", limit=0),
		"classes": frappe.get_list("Sunday School Class", {"is_active": 1}, ["name", "class_name as title", "service", "church"],
								   order_by="sequence asc, class_name asc", limit=0),
	}
