"""Gifts (asked for on 2026-11-20): a class offers gifts its students get with their points in that class.

  * the listings (name, points, photo) are one list for the whole service (2026-11-20): added from any of its classes,
    shown in all of them;
  * any servant who may give points can get one for a student who has no app;
  * a student sees the class's gifts on his page and asks for one: his points are taken at once, so he can't spend
    them twice;
  * the servants the service admin chose (the setting "gifts" → handlers; none chosen: every servant who may give
    points) add and edit the listings, hand a gift over (Delivered), refuse it, or later take it back (Returned);
    refused, cancelled or returned, his points come back to him. He sees all of it in his history.

The points move as Points Transaction rows (source Gift; the refund reverses the row that took them)."""

import frappe
from frappe import _
from frappe.utils import cint, formatdate, now_datetime

from coptic_sunday_school import features
from coptic_sunday_school.ledger import balance
from coptic_sunday_school.permissions import has_capability, is_admin, servant_of, student_of
from coptic_sunday_school.utils import active_enrollment

ITEM = "Gift Item"
REQ = "Gift Request"
REFUNDED = ("Refused", "Cancelled", "Returned")


# ---- who may ----

def can_give(klass):
	"""Get a gift for a student: whoever may give points in the class."""
	return has_capability("award_points", class_name=klass)


def can_handle(klass):
	"""Add or edit the listings, hand over, refuse or take back: the servants chosen in the settings, else whoever may
	give points."""
	if is_admin():
		return True
	chosen = features.opt(klass, "gifts", "handlers") or []
	if chosen:
		return servant_of() in chosen
	return can_give(klass)


def _service(klass):
	return frappe.db.get_value("Sunday School Class", klass, "service")


def _check_on(klass):
	if not features.on(klass, "gifts"):
		frappe.throw(_("Gifts are switched off for this class."))


def _class_doc(klass):
	doc = frappe.get_doc("Sunday School Class", klass)
	doc.check_permission("read")
	return doc


# ---- what the pages read ----

def _items(klass, active_only=False):
	"""The service's listings, as seen from one of its classes."""
	filters = {"service": _service(klass) or ""}
	if active_only:
		filters["is_active"] = 1
	return frappe.get_all(ITEM, filters, ["name", "item_name", "points", "image", "is_active"],
						  order_by="is_active desc, points asc, item_name asc", ignore_permissions=True)


def _requests(filters, limit=200):
	rows = frappe.get_all(REQ, filters, ["name", "student", "student_name", "gift", "gift_name", "points", "status",
										 "for_student", "creation", "handled_on", "note"],
						  order_by="creation desc", limit=limit, ignore_permissions=True)
	images = dict(frappe.get_all(ITEM, {"name": ["in", list({r.gift for r in rows}) or [""]]}, ["name", "image"],
								 as_list=True, ignore_permissions=True))
	for r in rows:
		r.image = images.get(r.gift)
		r.day = formatdate(r.creation)
	return rows


@frappe.whitelist()
def get_gifts(klass):
	"""The servants' Gifts tab: the listings, what is waiting, what was done, and the students with their points."""
	_class_doc(klass)
	students = frappe.db.sql("""select e.student, s.full_name, s.student_image as image
		from `tabStudent Enrollment` e join `tabSunday School Student` s on s.name = e.student
		where e.class = %s and e.status = 'Active' order by s.full_name""", klass, as_dict=True)
	pts = dict(frappe.db.sql("""select student, coalesce(sum(points), 0) from `tabPoints Transaction`
		where `class` = %s group by student""", klass))
	for s in students:
		s.points = int(pts.get(s.student, 0))
	return {
		"items": _items(klass),
		"waiting": _requests({"class": klass, "status": "Requested"}, limit=500),
		"history": _requests({"class": klass, "status": ["!=", "Requested"]}),
		"students": students,
		"can": {"manage": can_handle(klass), "give": can_give(klass), "handle": can_handle(klass)},
	}


def for_student(student, klass):
	"""The student page's Gifts tab (student_page.py): None when the class has gifts switched off."""
	if not klass or not features.on(klass, "gifts"):
		return None
	return {
		"items": _items(klass, active_only=True),
		"mine": _requests({"class": klass, "student": student}),
		"total": int(balance(student, klass)),
	}


# ---- listings ----

def _public(url):
	"""The photo is for the students too: a private upload is made public."""
	if not url or not url.startswith("/private/"):
		return url
	name = frappe.db.get_value("File", {"file_url": url}, "name")
	if not name:
		return url
	f = frappe.get_doc("File", name)
	f.is_private = 0
	f.flags.ignore_permissions = True
	f.save()
	return f.file_url


@frappe.whitelist(methods=["POST"])
def save_item(klass, item_name, points, image=None, is_active=1, name=None):
	_class_doc(klass)
	_check_on(klass)
	if not can_handle(klass):
		frappe.throw(_("Only the servants chosen in the service settings can do this."), frappe.PermissionError)
	points = cint(points)
	if points <= 0:
		frappe.throw(_("The points must be more than zero."))
	if not (item_name or "").strip():
		frappe.throw(_("Write the gift's name."))
	doc = frappe.get_doc(ITEM, name) if name else frappe.new_doc(ITEM)
	if name and doc.service != _service(klass):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if not name:
		doc.update({"class": klass, "service": _service(klass)})
	doc.update({"item_name": item_name.strip(), "points": points, "image": _public(image) or None,
				"is_active": cint(is_active)})
	doc.flags.ignore_permissions = True
	doc.save()
	return doc.name


@frappe.whitelist(methods=["POST"])
def delete_item(name, klass):
	"""Gone if nobody ever asked for it; otherwise only hidden, so the history keeps its name. `klass`: the class it is
	removed from (any class of its service)."""
	doc = frappe.get_doc(ITEM, name)
	_class_doc(klass)
	if doc.service != _service(klass) or not can_handle(klass):
		frappe.throw(_("Only the servants chosen in the service settings can do this."), frappe.PermissionError)
	if frappe.db.exists(REQ, {"gift": name}):
		doc.db_set("is_active", 0)
		return "hidden"
	frappe.delete_doc(ITEM, name, ignore_permissions=True)
	return "deleted"


# ---- getting one ----

def _points_row(req, points, reverses=None):
	t = frappe.get_doc({
		"doctype": "Points Transaction", "student": req.student, "class": req.get("class"), "points": points,
		"source": "Correction" if reverses else "Gift", "reverses": reverses,
		"reason": (_("Gift given back: {0}") if reverses else _("Gift: {0}")).format(req.gift_name),
		"reference_doctype": REQ, "reference_name": req.name,
	})
	t.flags.ignore_permissions = True  # who may was checked here
	t.insert()
	return t.name


@frappe.whitelist(methods=["POST"])
def request_gift(gift, klass, student=None):
	"""A student asks for a gift (no `student`), or a servant gets it for one (`student`), in `klass` (his points
	there pay for it): the points are taken now, and it waits to be handed over."""
	item = frappe.get_doc(ITEM, gift)
	if item.service != _service(klass):
		frappe.throw(_("This gift isn't offered any more."))
	_check_on(klass)
	if not item.is_active:
		frappe.throw(_("This gift isn't offered any more."))
	by_servant = bool(student)
	if by_servant:
		_class_doc(klass)
		if not can_give(klass):
			frappe.throw(_("Not permitted"), frappe.PermissionError)
	else:
		student = student_of()
		if not student:
			frappe.throw(_("Not permitted"), frappe.PermissionError)
	if not active_enrollment(student, klass):
		frappe.throw(_("{0} is not an active student of this class.").format(
			frappe.db.get_value("Sunday School Student", student, "full_name") or student))
	have = balance(student, klass, for_update=True)
	if have < item.points:
		frappe.throw(_("Not enough points: this gift needs {0} and there are {1}.").format(item.points, int(have)))
	req = frappe.get_doc({"doctype": REQ, "class": klass, "student": student, "gift": item.name, "gift_name": item.item_name,
						  "points": item.points, "status": "Requested", "for_student": cint(by_servant),
						  "requested_by": frappe.session.user})
	req.flags.ignore_permissions = True
	req.insert()
	req.db_set("transaction", _points_row(req, -item.points))
	return req.name  # waits under Requested until it is handed over (asked for on 2026-11-20), even when a servant got it


@frappe.whitelist(methods=["POST"])
def act(name, action, note=None):
	"""deliver / refuse (waiting), return (delivered), redo (returned: delivered again, his points taken again), cancel
	(waiting: the student himself, or one who may hand it over). Refused, cancelled or returned: the points come back."""
	req = frappe.get_doc(REQ, name)
	klass = req.get("class")
	own = req.student == student_of()
	allowed = {
		"deliver": ("Requested", "Delivered"),
		"refuse": ("Requested", "Refused"),
		"cancel": ("Requested", "Cancelled"),
		"return": ("Delivered", "Returned"),
		"redo": ("Returned", "Delivered"),  # taken back by mistake: his points are taken again, if he still has them
	}
	if action not in allowed:
		frappe.throw(_("Invalid"))
	if not (own and action == "cancel"):
		_class_doc(klass)
		if not can_handle(klass):
			frappe.throw(_("Only the servants chosen in the service settings can do this."), frappe.PermissionError)
	frm, to = allowed[action]
	if req.status != frm:
		frappe.throw(_("This request is already {0}.").format(_(req.status)))
	values = {"status": to, "handled_by": frappe.session.user, "handled_on": now_datetime()}
	if action == "redo":
		have = balance(req.student, klass, for_update=True)
		if have < req.points:
			frappe.throw(_("Not enough points: this gift needs {0} and there are {1}.").format(req.points, int(have)))
		values.update({"transaction": _points_row(req, -req.points), "refund": None})
	if note:
		values["note"] = note
	if to in REFUNDED and req.transaction and not req.refund:
		values["refund"] = _points_row(req, req.points, reverses=req.transaction)
	req.db_set(values)
	return to
