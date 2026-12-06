"""A servant who already serves in another service can't just be added by someone elsewhere (asked for on 2026-11-07):
the supervisor of the service he serves in approves it first. Adding him (hub.add_class_servant / add_servant_at) makes a
Servant Join Request for each such service instead, the supervisors get a notification in the bell, and the requests
wait in the "Approval list" tab of that service's page. When every one is approved he is given the role, as the
person who asked (so it is never more than that person could give); a rejection ends the whole ask.

Who approves a service's requests: its Service Supervisor, anyone above him over it (church admin …) and administrators."""

import frappe
from frappe import _
from frappe.utils import now_datetime

from coptic_sunday_school.permissions import ROLE_RANK, best_rank, clear_scope_cache, is_admin

DOCTYPE = "Servant Join Request"


def may_approve(service, user=None):
	user = user or frappe.session.user
	return is_admin(user) or best_rank(service=service, user=user) >= ROLE_RANK["Service Supervisor"]


def homes_needing_approval(servant, target_service):
	"""The services he serves in (other than the one he joins) whose supervisor hasn't said yes: those the user can't approve."""
	from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import current_places

	return [s for s in current_places(servant)["services"] if s != target_service and not may_approve(s)]


def ask(servant, role, node, target_service, homes, klass=None):
	"""Make (once) a request to each of `homes`, and tell their supervisors. Returns what the app shows."""
	batch = frappe.generate_hash(length=10)
	made = []
	for home in homes:
		if frappe.db.exists(DOCTYPE, {"servant": servant, "role": role, "node": node, "home_service": home, "status": "Pending"}):
			continue
		made.append(frappe.get_doc({"doctype": DOCTYPE, "servant": servant, "role": role, "node": node, "class_name": klass,
									"target_service": target_service, "home_service": home, "batch": batch,
									"requested_by": frappe.session.user}).insert(ignore_permissions=True))
	for req in made:
		_tell_supervisors(req)
	title = lambda s: frappe.db.get_value("Sunday School Service", s, "service_name")  # noqa: E731
	return {"pending": True, "services": [title(h) for h in homes]}


def _notify(users, title, body, req):
	from coptic_sunday_school import push

	users = [u for u in dict.fromkeys(users) if u and u != frappe.session.user]
	for user in users:
		frappe.get_doc({"doctype": "SS Notification", "user": user, "title": title, "body": body, "ref_doctype": DOCTYPE,
						"ref_name": req.name}).insert(ignore_permissions=True)
	if users:
		frappe.enqueue("coptic_sunday_school.join_requests.push_out", users=users, title=title, body=body, request=req.name,
					   enqueue_after_commit=True, queue="short")


def push_out(users, title, body, request):
	from coptic_sunday_school import push

	for user in users:
		n = push.unread_of(user)
		frappe.publish_realtime("ss_notification", {"unread": n}, user=user)
		push.send_to_user(user, title, body[:180], n, {"join_request": request})


def _names(req):
	return (frappe.db.get_value("Sunday School Servant", req.servant, "display_name"),
			frappe.db.get_value("Sunday School Service", req.target_service, "service_name"))


def _tell_supervisors(req):
	servant, target = _names(req)
	users = frappe.get_all("Servant Assignment", {"assignment_role": "Service Supervisor", "scope_name": req.home_service,
												  "is_active": 1}, pluck="user", ignore_permissions=True)
	_notify(users, _("Approval needed: {0}").format(servant),
			_("{0} wants {1} to serve in {2} as {3}.").format(frappe.get_value("User", req.requested_by, "full_name"), servant,
															 target, _(req.role)), req)


def _row(r):
	servant = frappe.db.get_value("Sunday School Servant", r.servant, ["display_name as full_name", "servant_image"], as_dict=True) or {}
	return {"name": r.name, "servant": r.servant, "full_name": servant.get("full_name"), "image": servant.get("servant_image"),
			"role": r.role, "target_service": frappe.db.get_value("Sunday School Service", r.target_service, "service_name"),
			"status": r.status, "requested_by": frappe.db.get_value("User", r.requested_by, "full_name"),
			"decided_by": r.decided_by and frappe.db.get_value("User", r.decided_by, "full_name"), "at": str(r.creation)}


def sees_list(service=None):
	"""The approval list is every servant's (and administrator's): the approvers decide, the others follow what they asked."""
	from coptic_sunday_school.permissions import is_admin, servant_of

	return is_admin() or bool(servant_of())


def _visible(r):
	return r.requested_by == frappe.session.user or may_approve(r.home_service)


def pending_count(service):
	"""What the service tab shows: the requests waiting for him if he approves here, else the ones he asked that still wait."""
	f = {"home_service": service, "status": "Pending"}
	return frappe.db.count(DOCTYPE, f if may_approve(service) else {**f, "requested_by": frappe.session.user})


def _filters(level, name):
	"""A class: the requests to add someone to it; a service: those his servants' service must approve; a church: all of
	those over its services."""
	if level == "Class":
		return {"class_name": name}
	if level == "Church":
		return {"home_service": ["in", frappe.get_all("Sunday School Service", {"church": name}, pluck="name") or [""]]}
	return {"home_service": name}


@frappe.whitelist()
def get_requests(level="Service", name=None, service=None):
	"""The approval list of a class, service or church: waiting first, then the latest decided. Each request says whether he
	may decide it (`can_decide`: he supervises the service the servant serves in); an approver sees all of them, any
	other servant just the ones he asked."""
	if not sees_list():
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	level, name = (level, name) if name else ("Service", service)
	fields = ["name", "servant", "role", "target_service", "home_service", "status", "requested_by", "decided_by", "creation"]
	where = _filters(level, name)
	waiting = frappe.get_all(DOCTYPE, {**where, "status": "Pending"}, fields, order_by="creation asc", ignore_permissions=True)
	done = frappe.get_all(DOCTYPE, {**where, "status": ["!=", "Pending"]}, fields, order_by="modified desc", limit=60,
						  ignore_permissions=True)
	rows = lambda rs: [{**_row(r), "can_decide": may_approve(r.home_service),  # noqa: E731
						"home_title": frappe.db.get_value("Sunday School Service", r.home_service, "service_name")}
					   for r in rs if _visible(r)]
	return {"pending": rows(waiting), "decided": rows(done)[:20]}


@frappe.whitelist()
def where_is(name):
	"""[church, service] of a request: where the bell takes the supervisor (or the one who asked)."""
	req = frappe.get_doc(DOCTYPE, name)
	if not (may_approve(req.home_service) or req.requested_by == frappe.session.user):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	return [frappe.db.get_value("Sunday School Service", req.home_service, "church"), req.home_service]


@frappe.whitelist(methods=["POST"])
def decide(name, approve):
	"""Approve or reject. The last approval of a batch gives the servant his role."""
	req = frappe.get_doc(DOCTYPE, name)
	if not may_approve(req.home_service):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if req.status != "Pending":
		frappe.throw(_("This request has already been decided."))
	approve = frappe.utils.cint(approve)
	for r in frappe.get_all(DOCTYPE, {"batch": req.batch, "status": "Pending"}, pluck="name") if not approve else [req.name]:
		frappe.db.set_value(DOCTYPE, r, {"status": "Approved" if approve else "Rejected", "decided_by": frappe.session.user,
										 "decided_on": now_datetime()})
	req.reload()
	servant, target = _names(req)
	if approve and frappe.db.exists(DOCTYPE, {"batch": req.batch, "status": "Pending"}):
		return {"status": "Approved", "waiting_for_others": True}
	if approve:
		_give(req)
	_notify([req.requested_by], _("{0} in {1}: {2}").format(servant, target, _("approved") if approve else _("rejected")),
			_("{0} {1}.").format(frappe.get_value("User", frappe.session.user, "full_name"), _("approved") if approve else _("rejected")), req)
	return {"status": req.status}


def _give(req):
	"""Give the role as the person who asked, so it is never more than they could give."""
	from coptic_sunday_school.hub import place_servant

	me = frappe.session.user
	frappe.set_user(req.requested_by)
	clear_scope_cache()
	frappe.flags.ss_join_approved = True  # the move that needed his service's supervisor (check_who_moves) is what was approved
	try:
		place_servant(req.servant, req.role, req.node, req.class_name)
	finally:
		frappe.flags.ss_join_approved = False
		frappe.set_user(me)
		clear_scope_cache()
