"""Badges (asked for on 2026-11-28): the servants make badges and give them to students; a student sees his.

  * the badges are one list for the whole service (as gifts are): made in any of its classes, given in all of them;
  * whoever may give points in a class makes, edits and gives badges there, and can take one back;
  * a student gets each badge once; he sees his badges (only sees them) in his Points tab and on his class page.

Switched by the class / service setting "badges" (features.py)."""

import frappe
from frappe import _
from frappe.utils import cint, formatdate, nowdate

from coptic_sunday_school import features
from coptic_sunday_school.gifts import _public
from coptic_sunday_school.permissions import has_capability
from coptic_sunday_school.utils import active_enrollment

BADGE = "Badge"
GIVEN = "Student Badge"


def can_manage(klass):
	return has_capability("award_points", class_name=klass)


def _service(klass):
	return frappe.db.get_value("Sunday School Class", klass, "service")


def _class_doc(klass):
	doc = frappe.get_doc("Sunday School Class", klass)
	doc.check_permission("read")
	return doc


def _check(klass):
	_class_doc(klass)
	if not features.on(klass, "badges"):
		frappe.throw(_("Badges are switched off for this class."))
	if not can_manage(klass):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def _badges(service, active_only=False):
	filters = {"service": service or ""}
	if active_only:
		filters["is_active"] = 1
	return frappe.get_all(BADGE, filters, ["name", "badge_name", "description", "image", "is_active"],
						  order_by="is_active desc, badge_name asc", ignore_permissions=True)


def _given(filters):
	rows = frappe.get_all(GIVEN, filters, ["name", "student", "student_name", "badge", "badge_name", "class", "awarded_on"],
						  order_by="awarded_on desc, creation desc", ignore_permissions=True)
	info = {b.name: b for b in frappe.get_all(BADGE, {"name": ["in", list({r.badge for r in rows}) or [""]]},
											  ["name", "image", "description"], ignore_permissions=True)}
	for r in rows:
		b = info.get(r.badge) or {}
		r.image, r.description = b.get("image"), b.get("description")
		r.day = formatdate(r.awarded_on) if r.awarded_on else ""
	return rows


@frappe.whitelist()
def get_badges(klass):
	"""The servants' Badges view: the service's badges, the class's students and which badges each has."""
	_class_doc(klass)
	students = frappe.db.sql("""select e.student, s.full_name, s.student_image as image
		from `tabStudent Enrollment` e join `tabSunday School Student` s on s.name = e.student
		where e.class = %s and e.status = 'Active' order by s.full_name""", klass, as_dict=True)
	ids = [s.student for s in students]
	given = _given({"student": ["in", ids or [""]], "service": _service(klass)})
	have = {}
	for g in given:
		have.setdefault(g.student, []).append(g)
	for s in students:
		s.badges = have.get(s.student, [])
	return {"badges": _badges(_service(klass)), "students": students, "can": {"manage": can_manage(klass)}}


@frappe.whitelist(methods=["POST"])
def save_badge(klass, badge_name, description=None, image=None, is_active=1, name=None):
	_check(klass)
	if not (badge_name or "").strip():
		frappe.throw(_("Write the badge's name."))
	doc = frappe.get_doc(BADGE, name) if name else frappe.new_doc(BADGE)
	if name and doc.service != _service(klass):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if not name:
		doc.update({"class": klass, "service": _service(klass)})
	doc.update({"badge_name": badge_name.strip(), "description": (description or "").strip() or None,
				"image": _public(image) or None, "is_active": cint(is_active)})
	doc.flags.ignore_permissions = True
	doc.save()
	return doc.name


@frappe.whitelist(methods=["POST"])
def delete_badge(name, klass):
	"""Gone if no student has it; otherwise only stopped (not given any more), so the students keep theirs."""
	_check(klass)
	doc = frappe.get_doc(BADGE, name)
	if doc.service != _service(klass):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if frappe.db.exists(GIVEN, {"badge": name}):
		doc.db_set("is_active", 0)
		return "hidden"
	frappe.delete_doc(BADGE, name, ignore_permissions=True)
	return "deleted"


@frappe.whitelist(methods=["POST"])
def give(klass, student, badge):
	_check(klass)
	b = frappe.get_doc(BADGE, badge)
	if b.service != _service(klass) or not b.is_active:
		frappe.throw(_("This badge can't be given any more."))
	if not active_enrollment(student, klass):
		frappe.throw(_("{0} is not an active student of this class.").format(
			frappe.db.get_value("Sunday School Student", student, "full_name") or student))
	if frappe.db.exists(GIVEN, {"student": student, "badge": badge}):
		frappe.throw(_("{0} already has this badge.").format(
			frappe.db.get_value("Sunday School Student", student, "full_name") or student))
	doc = frappe.get_doc({"doctype": GIVEN, "student": student, "badge": badge, "class": klass,
						  "service": _service(klass), "awarded_on": nowdate(), "awarded_by": frappe.session.user})
	doc.flags.ignore_permissions = True
	doc.insert()
	return doc.name


@frappe.whitelist(methods=["POST"])
def take_back(name, klass):
	_check(klass)
	doc = frappe.get_doc(GIVEN, name)
	if doc.service != _service(klass):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	frappe.delete_doc(GIVEN, name, ignore_permissions=True)
	return "deleted"


def for_student(student, klass):
	"""The student page (student_page.py): all his badges, or None when the class has badges switched off."""
	if not klass or not features.on(klass, "badges"):
		return None
	return _given({"student": student})
