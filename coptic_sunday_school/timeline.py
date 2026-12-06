"""Ended assignments and enrollments in the profile's Activity (the additional_timeline_content hook): the
Enrollment tab and the people sheets list only where he is now, and his past places live here."""

from urllib.parse import quote

import frappe
from frappe import _

from coptic_sunday_school.people.doctype.servant_assignment.servant_assignment import ENDED as SERVANT_ENDED


def _link(doctype, name, title):
	if not name:
		return ""
	return f'<a href="/desk/{frappe.scrub(doctype).replace("_", "-")}/{quote(name)}">{frappe.utils.escape_html(title or name)}</a>'


def _item(when, what, places, start, end, status, reason):
	dates = " → ".join(frappe.format(d, "Date") for d in (start, end) if d)
	esc = frappe.utils.escape_html
	return {"icon": "milestone", "creation": str(when),
			"content": f'<b>{esc(what)}</b> · {" · ".join(p for p in places if p)} · {esc(dates)} · '
					   f'<span class="indicator-pill gray">{esc(_(status))}</span>'
					   + (f' <span class="text-muted">{esc(reason)}</span>' if reason else "")}


def _titles(doctype, field, names):
	names = [n for n in set(names) if n]
	return dict(frappe.get_all(doctype, {"name": ["in", names]}, ["name", field], as_list=True)) if names else {}


def servant_history(doctype, docname):
	rows = frappe.get_all("Servant Assignment", {"servant": docname, "status": ["in", SERVANT_ENDED]},
						  ["assignment_role", "class", "service", "church", "scope_type", "scope_doctype", "scope_name",
						   "start_date", "end_date", "status", "end_reason", "modified"], ignore_permissions=True)
	classes = _titles("Sunday School Class", "class_name", [r["class"] for r in rows])
	services = _titles("Sunday School Service", "service_name", [r.service for r in rows])
	churches = _titles("Church", "church_name", [r.church for r in rows])
	items = []
	for r in rows:
		if r.scope_type in ("Class", "Service", "Church"):
			places = [_link("Sunday School Class", r["class"], classes.get(r["class"])),
					  _link("Sunday School Service", r.service, services.get(r.service)),
					  _link("Church", r.church, churches.get(r.church))]
		else:
			places = [_link(r.scope_doctype, r.scope_name, r.scope_name)]
		items.append(_item(r.modified, _(r.assignment_role), places, r.start_date, r.end_date, r.status, r.end_reason))
	return items


def student_history(doctype, docname):
	rows = frappe.get_all("Student Enrollment", {"student": docname, "status": ["!=", "Active"]},
						  ["level", "class", "service", "church", "start_date", "end_date", "status", "end_reason", "modified"],
						  ignore_permissions=True)
	classes = _titles("Sunday School Class", "class_name", [r["class"] for r in rows])
	services = _titles("Sunday School Service", "service_name", [r.service for r in rows])
	churches = _titles("Church", "church_name", [r.church for r in rows])
	return [_item(r.modified, _(r.level or "Class"),
				  [_link("Sunday School Class", r["class"], classes.get(r["class"])),
				   _link("Sunday School Service", r.service, services.get(r.service)),
				   _link("Church", r.church, churches.get(r.church))],
				  r.start_date, r.end_date, r.status, r.end_reason) for r in rows]
