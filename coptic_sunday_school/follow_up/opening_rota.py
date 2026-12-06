"""The opening-lesson rota (دور شرح الافتتاحيه), asked for on 2026-12-06: the same turn-taking as the class's lesson leaders, but
over every servant of the service, from all its classes. It is a tab inside the class's Lesson rota and Follow-up tab.

  * the service admin can switch it off, choose whether it belongs to the whole service or to each class (then only the class's
    servants, with the class admin in charge), and (feature "opening_rota", on by default) and, in its options, chooses the servants who may
    change the order (the admin always may) and how many servants open together each time (1 to 4);
  * the servants lead in groups of that many, one group per meeting of the service's Meeting Days; the first group leads the
    first meeting on or after the day the order was saved, and the turns go on from there (nothing to advance by hand)."""

import frappe
from frappe import _
from frappe.utils import cint, getdate

from coptic_sunday_school import features

MAX_PER_TURN = 4
ROUNDS = 2  # how many rounds of turns ahead the table shows


def _service(klass):
	service = frappe.db.get_value("Sunday School Class", klass, "service")
	if not service:
		frappe.throw(_("Invalid"))
	return service


def per_class(service):
	"""The service admin chooses: one rota for the whole service (default), or one for each class (its own servants only)."""
	return features._service_effective(service)["opening_rota"]["options"].get("scope") == "class"


def _key(klass):
	"""What the rota is kept under: the service, or the class."""
	return klass if per_class(_service(klass)) else _service(klass)


def _options(klass):
	"""A rota for the service uses the service's settings; a rota for each class uses that class's (its own, else the service's)."""
	if per_class(_service(klass)):
		return features.effective(klass)["opening_rota"]["options"]
	return features._service_effective(_service(klass))["opening_rota"]["options"]


def per_turn(klass):
	return max(1, min(cint(_options(klass).get("per_turn")) or 1, MAX_PER_TURN))


def editors(klass):
	return list(_options(klass).get("editors") or [])


def can_edit(klass):
	from coptic_sunday_school.permissions import ROLE_RANK, best_rank, is_admin, servant_of

	if per_class(_service(klass)):
		admin = is_admin() or best_rank(class_name=klass) >= ROLE_RANK["Class Supervisor"]
	else:
		admin = features.gear_allowed(service=_service(klass))
	return admin or (servant_of() in editors(klass))


def _servants(klass):
	"""Everyone serving now, oldest assignment first: in the class (a rota for each class), else in the service or one of its classes."""
	where = {"class": klass, "is_active": 1} if per_class(_service(klass)) else {"service": _service(klass), "is_active": 1}
	names = frappe.get_all("Servant Assignment", where, pluck="servant",
						   order_by="start_date asc, creation asc", ignore_permissions=True)
	active = set(frappe.get_all("Sunday School Servant", {"name": ["in", names or [""]], "status": "Active"}, pluck="name",
								ignore_permissions=True))
	return [n for n in dict.fromkeys(names) if n in active]


def _order(klass):
	serving = _servants(klass)
	key = _key(klass)
	rot = frappe.get_doc("Opening Lesson Rotation", key) if frappe.db.exists("Opening Lesson Rotation", key) else None
	saved = [r.servant for r in rot.servants if r.servant in serving] if rot else []
	return list(dict.fromkeys(saved + serving)), (rot.anchor if rot else None)


def _meetings(klass, anchor, count):
	"""(elapsed, upcoming): the service's meetings since `anchor` that are over, and the next `count`."""
	from datetime import timedelta

	from coptic_sunday_school.attendance.page.take_attendance.take_attendance import (
		WEEKDAY_INDEX, _meeting_days, _now, _span, _time)

	days, now = _meeting_days(klass), _now()
	if not days:
		return 0, []
	start = getdate(anchor) if anchor else now.date()
	allm = []
	for week in range(0, 400):
		first = start + timedelta(days=7 * week)
		for d in days:
			day = first + timedelta(days=(WEEKDAY_INDEX[d.weekday] - first.weekday()) % 7)
			if day >= start:
				allm.append((day, _time(d.start_time), _span(day, d)[1]))
		allm = sorted(set(allm))
		over = sum(1 for m in allm if m[2] < now)
		if len(allm) - over >= count and len(allm) > over:
			break
	elapsed = [m for m in allm if m[2] < now]
	return len(elapsed), [(m[0], m[1]) for m in allm if m[2] >= now][:count]


@frappe.whitelist()
def get_opening_rota(klass):
	"""The table: the service's servants in turn order, in groups, with the next meeting each group leads."""
	frappe.get_doc("Sunday School Class", klass).check_permission("read")
	service = _service(klass)
	if not features.on(klass, "opening_rota"):
		frappe.throw(_("The opening lesson rota is switched off."))
	order, anchor = _order(klass)
	cols = per_turn(klass)
	groups = -(-len(order) // cols) if order else 0
	info = {s.name: s for s in frappe.get_all("Sunday School Servant", {"name": ["in", order or [""]]},
											  ["name", "full_name", "servant_image"], ignore_permissions=True)}
	dates = {s: [] for s in order}
	elapsed, upcoming = _meetings(klass, anchor, ROUNDS * groups) if order else (0, [])
	for i, (day, _start) in enumerate(upcoming):
		g = (elapsed + i) % groups
		for s in order[g * cols:(g + 1) * cols]:
			dates[s].append(str(day))
	return {
		"columns": cols, "has_schedule": bool(upcoming), "can_edit": can_edit(klass),
		"servants": [{"servant": s, "full_name": info[s].full_name, "image": info[s].servant_image, "dates": dates[s]} for s in order],
	}


@frappe.whitelist(methods=["POST"])
def save_opening_order(klass, order):
	"""Save the turn order (the first group leads the first meeting from today)."""
	key = _key(klass)
	if not can_edit(klass):
		frappe.throw(_("You may not change the opening lesson order."), frappe.PermissionError)
	serving = set(_servants(klass))
	order = [s for s in dict.fromkeys(frappe.parse_json(order) or []) if s in serving]
	rot = frappe.get_doc("Opening Lesson Rotation", key) if frappe.db.exists("Opening Lesson Rotation", key) else \
		frappe.get_doc({"doctype": "Opening Lesson Rotation", "scope": key, "service": _service(klass)})
	rot.set("servants", [{"servant": s} for s in order])
	rot.anchor = frappe.utils.today()
	rot.flags.ignore_permissions = True  # checked above
	rot.save()
	return get_opening_rota(klass)
