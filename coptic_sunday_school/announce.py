"""The Announcements tab (asked for on 2026-11-05): supervisors send, each within his own.

A Class Supervisor sends to his class; a Service Supervisor to the whole service or some of its classes; a Church
Admin to the whole church, some of its services or some of its classes; and so on up (the publish_announcement
capability, Class Supervisor and above: Settings → capabilities). An administrator also sends to all the app's users,
signed in to الخدمات or not (they read it in the app's own notifications: push.app_feed).

The tab is on a class (where it was) and on a service or church (my_class.js). Each chosen class or service gets its
own announcement, so who reads it and who is notified stay as they were (permissions.py, push.py)."""

import json

import frappe
from frappe import _
from frappe.utils import cint, escape_html, strip_html

from coptic_sunday_school.permissions import has_capability, is_admin

ANNOUNCEMENT = "Sunday School Announcement"
APP_USERS = "App Users"
LEVELS = ("Class", "Service", "Church")


def _may(level, name):
	return is_admin() or has_capability("publish_announcement", **{
		"Class": {"class_name": name}, "Service": {"service": name}, "Church": {"church": name}}[level])


def _node(level, name):
	if level not in LEVELS:
		frappe.throw(_("Unknown level"))
	doctype = {"Class": "Sunday School Class", "Service": "Sunday School Service", "Church": "Church"}[level]
	fields = {"Class": ["name", "class_name as title", "service", "church", "governorate", "diocese"],
			  "Service": ["name", "service_name as title", "church", "governorate", "diocese"],
			  "Church": ["name", "church_name as title", "governorate", "diocese"]}[level]
	row = frappe.db.get_value(doctype, name, fields, as_dict=True)
	if not row:
		frappe.throw(_("{0} {1} does not exist").format(_(level), name))
	return row


def _mine(kind, level, node):
	"""Every active class (or service) the user may send to, wherever he is (asked for on 2026-11-05: "each level of
	supervisor should have full freedom to send to a specific class"): all those under what he supervises, the one he
	is on first. An administrator's: those of this church (all of them would be too many to choose from)."""
	church = node.name if level == "Church" else node.get("church")
	if is_admin():
		filters = {"church": church} if church else {"name": "-"}
	else:
		from coptic_sunday_school.permissions import get_scope

		filters = {"name": ["in", get_scope()["classes"] or ["-"]]}
	classes = frappe.get_all("Sunday School Class", {**filters, "is_active": 1}, ["name", "class_name", "service"],
							 order_by="sequence asc, class_name asc", ignore_permissions=True)
	services = frappe.get_all("Sunday School Service", {"name": ["in", list({c.service for c in classes if c.service}) or ["-"]]},
							  ["name", "service_name"], order_by="sequence asc, service_name asc", ignore_permissions=True)
	if kind == "Service":
		return [{"value": s.name, "label": s.service_name} for s in services if _may("Service", s.name)]
	order = {s.name: i for i, s in enumerate(services)}
	titles = {s.name: s.service_name for s in services}
	here = {"Class": node.get("service"), "Service": node.name}.get(level)
	mine = [c for c in classes if _may("Class", c.name)]
	mine.sort(key=lambda c: (c.service != here, order.get(c.service, 99)))
	several = len({c.service for c in mine}) > 1  # then each class says its service
	return [{"value": c.name, "label": f"{c.class_name} · {titles.get(c.service, '')}" if several else c.class_name} for c in mine]


def audiences(level, name):
	"""What the user may choose from here: [{value, label, pick?: [{value, label}]}]. `pick` is a list to choose from
	(some classes, some services: all he may send to, not only this page's)."""
	node = _node(level, name)
	out = []
	if level == "Class":
		# from a class: the class, and its service and church for one over them
		for lvl, n, title in (("Class", node.name, node.title),
							  ("Service", node.service, frappe.db.get_value("Sunday School Service", node.service, "service_name")),
							  ("Church", node.church, frappe.db.get_value("Church", node.church, "church_name"))):
			if n and _may(lvl, n):
				out.append({"value": lvl, "label": _("The whole {0}: {1}").format(_(lvl).lower(), title) if lvl != "Class" else _("The class: {0}").format(title)})
	elif _may(level, name):
		out.append({"value": level, "label": _("The whole {0}: {1}").format(_(level).lower(), node.title)})
	services = _mine("Service", level, node)
	if len(services) > 1 or (services and level == "Church"):
		out.append({"value": "Services", "label": _("Some services"), "pick": services})
	classes = _mine("Class", level, node)
	if len(classes) > 1 or (classes and level != "Class"):
		out.append({"value": "Classes", "label": _("Some classes"), "pick": classes})
	if is_admin():
		out.append({"value": APP_USERS, "label": _("All app users")})
	return out


@frappe.whitelist()
def get_announcements(level, name):
	"""What is sent to here and from here: this class / service / church, what is under it, and what is above it."""
	choices = audiences(level, name)
	if not choices:
		frappe.throw(_("You are not allowed to do this here ({0}).").format("publish_announcement"), frappe.PermissionError)
	node = _node(level, name)
	# here and under it (each row stores its whole chain), and what comes down from each level above it
	own = "class" if level == "Class" else level.lower()
	above = ("Service", "Church", "Governorate", "Diocese")[("Class", "Service", "Church").index(level):]
	ors = [[own, "=", name]] + [[lvl.lower(), "=", node.get(lvl.lower())] for lvl in above if node.get(lvl.lower())]
	if is_admin():
		ors.append(["scope_type", "=", APP_USERS])
	rows = frappe.get_list(ANNOUNCEMENT, or_filters=ors,
						   fields=["name", "title", "body", "scope_type", "scope_name", "class", "service", "church",
								   "governorate", "diocese", "publish_on", "expires_on", "docstatus", "attachment", "owner",
								   "creation"], order_by="creation desc", limit=80)
	rows = [r for r in rows if r.get(own) == name or r.scope_type == APP_USERS
			or (r.scope_type in above and r.get(r.scope_type.lower()) == node.get(r.scope_type.lower()))][:40]
	titles = _titles(rows)
	for r in rows:
		r.body = strip_html(r.body or "")[:400]
		r.audience = _("All app users") if r.scope_type == APP_USERS else titles.get((r.scope_type, r.scope_name), r.scope_name)
		r.can_withdraw = r.docstatus == 1 and frappe.has_permission(ANNOUNCEMENT, "cancel", r.name)
		r.can_publish = r.docstatus == 0 and frappe.has_permission(ANNOUNCEMENT, "submit", r.name)
	return {"announcements": rows, "audiences": choices}


def _titles(rows):
	out = {}
	for lvl, doctype, field in (("Class", "Sunday School Class", "class_name"), ("Service", "Sunday School Service", "service_name"),
								("Church", "Church", "church_name"), ("Governorate", "Governorate", "governorate_name"),
								("Diocese", "Diocese", "diocese_name")):
		names = [r.scope_name for r in rows if r.scope_type == lvl and r.scope_name]
		if names:
			for n, t in frappe.get_all(doctype, {"name": ["in", names]}, ["name", field], as_list=True, ignore_permissions=True):
				out[(lvl, n)] = t
	return out


@frappe.whitelist(methods=["POST"])
def post(level, name, audience, title, body, picked=None, publish_on=None, expires_on=None, attachment=None, publish=1):
	"""Send from this class / service / church to `audience` (one of audiences()): `picked`, the classes or services
	chosen. One announcement each; returns their names."""
	choice = next((a for a in audiences(level, name) if a["value"] == audience), None)
	if not choice:
		frappe.throw(_("You can't send to this audience."), frappe.PermissionError)
	node = _node(level, name)
	if audience in ("Classes", "Services"):
		picked = json.loads(picked) if isinstance(picked, str) else (picked or [])
		allowed = {p["value"] for p in choice["pick"]}
		targets = [("Class" if audience == "Classes" else "Service", p) for p in dict.fromkeys(picked) if p in allowed]
		if not targets:
			frappe.throw(_("Choose at least one."))
	elif audience == APP_USERS:
		targets = [(APP_USERS, None)]
	elif level == "Class":
		targets = [(audience, {"Class": node.name, "Service": node.service, "Church": node.church}[audience])]
	else:
		targets = [(level, name)]
	if "<" not in (body or ""):  # typed on a phone: plain lines into the Text Editor's HTML
		body = "".join(f"<p>{escape_html(line)}</p>" for line in (body or "").splitlines() if line.strip())
	names = []
	for scope_type, scope_name in targets:
		doc = frappe.get_doc({"doctype": ANNOUNCEMENT, "title": title, "body": body, "scope_type": scope_type,
							  "scope_name": scope_name, "publish_on": publish_on or None, "expires_on": expires_on or None,
							  "attachment": attachment}).insert()
		if cint(publish):
			doc.submit()
		names.append(doc.name)
	return names
