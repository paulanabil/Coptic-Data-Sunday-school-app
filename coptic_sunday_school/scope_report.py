"""My class for those over a service or a church (asked for on 2026-11-02): a Service Supervisor opens his service, a
Church Admin his church (and each of its services), and sees all its classes at once: the last meetings, follow-up
since them, who to reach, the classes side by side, the class points, the servants. Each class's numbers are its
own class report's (class_report.get_summary), added up. Reads only."""

import frappe
from frappe import _

from coptic_sunday_school.class_report import get_summary
from coptic_sunday_school.hub import _titles
from coptic_sunday_school.permissions import ROLE_RANK, best_rank, get_scope, is_admin

# level: (doctype, its title field, the lowest role that opens it)
LEVELS = {"Service": ("Sunday School Service", "service_name", "Service Supervisor"),
		  "Church": ("Church", "church_name", "Church Admin")}


def _oversees(level, name):
	return is_admin() or best_rank(**{level.lower(): name}) >= ROLE_RANK[LEVELS[level][2]]


@frappe.whitelist()
def get_places():
	"""The services and churches the user may open whole: his own as a Service Supervisor or Church Admin, and those
	under a governorate or diocese he is over (an administrator: all of them)."""
	filters = {"is_active": 1}
	if not is_admin():
		filters["name"] = ["in", get_scope()["classes"] or [""]]
	classes = frappe.get_all("Sunday School Class", filters, ["service", "church"], ignore_permissions=True)
	services = [s for s in dict.fromkeys(c.service for c in classes if c.service) if _oversees("Service", s)]
	churches = [c for c in dict.fromkeys(c.church for c in classes if c.church) if _oversees("Church", c)]
	# a service with no class yet still shows under a church he oversees (asked for on 2026-11-28: خدمه التسبحه)
	services += [s for s in frappe.get_all("Sunday School Service", {"church": ["in", churches or [""]], "is_active": 1},
										   pluck="name", ignore_permissions=True) if s not in services]
	service_rows = frappe.get_all("Sunday School Service", {"name": ["in", services or [""]]}, ["name", "service_name", "church"],
								  order_by="sequence asc, service_name asc", ignore_permissions=True)
	church_titles = _titles("Church", "church_name", churches + [s.church for s in service_rows])
	from coptic_sunday_school import features
	from coptic_sunday_school.announce import audiences

	def can_announce(level, name):  # the Announcements tab: something here he may send to (announce.py)
		try:
			return bool(audiences(level, name))
		except Exception:
			return False

	from coptic_sunday_school.hub import activities_of
	activity = activities_of([s.name for s in service_rows])
	return {
		"churches": [{"name": c, "level": "Church", "title": church_titles.get(c, c), "can_announce": can_announce("Church", c), "can_settings": False, "features": {}}
					 for c in sorted(churches, key=lambda c: church_titles.get(c, c))],
		"services": [{"name": s.name, "level": "Service", "title": s.service_name, "church": s.church,
					  "church_title": church_titles.get(s.church), "can_announce": can_announce("Service", s.name),
					  "can_settings": features.can_change("Service", s.name),
					  "can_settings_gear": features.can_change("Service", s.name) and features.gear_allowed(service=s.name), "features": features.for_service(s.name), **activity.get(s.name, {})}
					 for s in service_rows],
	}


def _add(total, part):
	"""Add a meeting's count; one whose attendance wasn't taken (attended None) adds nothing."""
	if part and part.get("attended") is not None:
		for k in ("attended", "total"):
			total[k] = (total.get(k) or 0) + part[k]


@frappe.whitelist()
def get_scope_summary(level, name):
	"""A service or a church at a glance: totals over its active classes, each class (and, for a church, each service)
	with its numbers, follow-up by servant over all of them, who was absent the last two meetings, the coming
	birthdays and its servants."""
	if level not in LEVELS:
		frappe.throw(_("Unknown level"))
	if not _oversees(level, name):
		frappe.throw(_("You can't open this {0}.").format(_(level).lower()), frappe.PermissionError)
	doctype, title_field, _role = LEVELS[level]
	classes = frappe.get_all("Sunday School Class", {level.lower(): name, "is_active": 1}, ["name", "class_name", "service"],
							 order_by="sequence asc, class_name asc", ignore_permissions=True)
	service_titles = _titles("Sunday School Service", "service_name", [c.service for c in classes])

	totals = {"students": 0, "last": {}, "servants_last": {}, "followup": {"done": 0, "total": 0, "unassigned": 0}, "points": 0}
	rows, by_servant, absent, birthdays = [], {}, [], []
	for c in classes:
		s = get_summary(c.name)
		last, f = s["last"], s["followup"]
		where = {"class": c.name, "class_title": c.class_name}
		rows.append({**where, "service": c.service, "service_title": service_titles.get(c.service),
					 "students": s["students"], "servants": s["servants"],
					 "last": last and {"meeting": last["meeting"], "date": last["date"], "students": last["students"],
									   "servants": last["servants"]},
					 "followup": {k: f[k] for k in ("done", "total", "unassigned", "since")},
					 "points": s["points"]["value"], "next_meeting": s["next_meeting"], "next_leader": s["next_leader"],
					 "absent_twice": len(s["absent_twice"])})
		totals["students"] += s["students"]
		totals["points"] += s["points"]["value"]
		if last:
			_add(totals["last"], last["students"])
			_add(totals["servants_last"], last["servants"])
		for k in ("done", "total", "unassigned"):
			totals["followup"][k] += f[k]
		for b in f["servants"]:
			m = by_servant.setdefault(b["servant"], {**b, "done": 0, "total": 0, "classes": []})
			m["done"] += b["done"]
			m["total"] += b["total"]
			m["classes"].append(c.class_name)
		absent += [{**a, **where} for a in s["absent_twice"]]
		birthdays += [{**b, **where} for b in s["birthdays"]]

	services = []
	if level == "Church":
		for sv in dict.fromkeys(r["service"] for r in rows):
			mine = [r for r in rows if r["service"] == sv]
			agg = {"service": sv, "title": service_titles.get(sv, sv), "classes": len(mine), "students": sum(r["students"] for r in mine),
				   "last": {}, "followup": {"done": sum(r["followup"]["done"] for r in mine), "total": sum(r["followup"]["total"] for r in mine)},
				   "points": sum(r["points"] for r in mine)}
			for r in mine:
				_add(agg["last"], r["last"] and r["last"]["students"])
			services.append(agg)

	servants = _servants(level, name)
	totals["servants"] = len(servants)
	return {
		"level": level, "name": name, "title": frappe.db.get_value(doctype, name, title_field),
		"church": frappe.db.get_value(doctype, name, "church") if level == "Service" else name,
		"totals": totals, "classes": rows, "services": services,
		"followup_servants": sorted(by_servant.values(), key=lambda b: (b["done"] / b["total"] if b["total"] else 1, b["full_name"])),
		"absent_twice": absent, "birthdays": sorted(birthdays, key=lambda b: b["in_days"]), "servants": servants,
	}


def _servants(level, name):
	"""Everyone serving in it now, each with his roles and where (a class, the service, the church)."""
	rows = frappe.get_all("Servant Assignment", {level.lower(): name, "is_active": 1},
						  ["servant", "assignment_role", "scope_type", "scope_name"], order_by="creation asc", ignore_permissions=True)
	people = {p.name: p for p in frappe.get_all("Sunday School Servant", {"name": ["in", list({r.servant for r in rows}) or [""]]},
												["name", "display_name as full_name", "servant_image", "mobile"], ignore_permissions=True)}
	where = {}
	for lvl, (doctype, field, _role) in {**LEVELS, "Class": ("Sunday School Class", "class_name", None)}.items():
		where.update(_titles(doctype, field, [r.scope_name for r in rows if r.scope_type == lvl]))
	out = {}
	for r in rows:
		p = people.get(r.servant)
		if not p:
			continue
		s = out.setdefault(r.servant, {"servant": r.servant, "full_name": p.full_name, "image": p.servant_image,
									   "mobile": p.mobile, "roles": []})
		s["roles"].append({"role": r.assignment_role, "where": where.get(r.scope_name, r.scope_name)})
	return sorted(out.values(), key=lambda s: s["full_name"] or "")
