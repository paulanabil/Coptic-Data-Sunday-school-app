# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, getdate, today

from coptic_sunday_school.accounts import drop_login, ensure_login, link_assignments, sync_login
from coptic_sunday_school.person import check_person, set_person_name, with_title
from coptic_sunday_school.utils import ensure_role, places_from, write_place_lists


PLACES = (("churches", "Servant Church", "church"), ("services", "Servant Service", "service"),
		  ("classes", "Servant Class", "class"))


# the rows that copy a servant's name (fetch_from …display_name): (doctype, link field, name field)
NAME_COPIES = (("Sunday School Meeting", "lesson_leader", "lesson_leader_name"), ("Meeting Servant Attendance", "servant", "servant_name"),
			   ("Lesson Leader Rotation Servant", "servant", "servant_name"), ("Lesson Leader Excuse Ask", "servant", "servant_name"),
			   ("Follow-up Assignment", "servant", "servant_name"), ("Follow-up Review", "servant", "servant_name"),
			   ("Servant Assignment", "servant", "servant_name"), ("Servant Join Request", "servant", "servant_name"))


class SundaySchoolServant(Document):
	def validate(self):
		set_person_name(self)  # four names → the full name (or an import's full name → four)
		check_person(self)
		if not self.title and self.gender:
			self.title = "Mrs" if self.gender == "Female" else "Mr"  # until someone sets another
		self.display_name = with_title(self.title, self.full_name)  # a priest's name with his title (person.py)
		if self.status == "Active":
			self.inactive_since = None
		elif not self.inactive_since:
			self.inactive_since = today()
		if self.is_new():
			# filled by an import (church, service, class columns): placed after insert, then kept from assignments
			self.flags.place_in = {fn: [r.get(link) for r in self.get(fn) or [] if r.get(link)] for fn, _dt, link in PLACES}
			self.check_place_in()
		else:
			self.set_places()  # read-only: always what his assignments say, whatever the form sent
		ensure_login(self)  # last: only a profile that passed every check gets its login

	def check_place_in(self):
		"""The import's class must be in its service, the service in its church."""
		want = self.flags.place_in
		for klass in want["classes"]:
			c = frappe.db.get_value("Sunday School Class", klass, ["service", "church"], as_dict=True)
			if not c:
				continue  # Frappe reports the unknown class
			if want["services"] and c.service not in want["services"] or want["churches"] and c.church not in want["churches"]:
				frappe.throw(_("Class {0} is not in the service / church given for {1}.").format(klass, self.full_name))
		for service in want["services"]:
			church = frappe.db.get_value("Sunday School Service", service, "church")
			if want["churches"] and church not in want["churches"]:
				frappe.throw(_("Service {0} is not in the church given for {1}.").format(service, self.full_name))

	def set_places(self):
		for fn, dt, link in PLACES:
			self.set(fn, [{link: v} for v in current_places(self.name)[fn]])

	def on_update(self):
		sync_login(self)
		link_assignments(self.name, self.user)
		if self.user:
			ensure_role(self.user, "SS Servant")
		if self.flags.place_in:
			place, self.flags.place_in = self.flags.place_in, None
			self.place(place)
		if self.status == "Inactive" and self.has_value_changed("status"):
			# leaving service ends every assignment, history stays
			for name in frappe.get_all("Servant Assignment", {"servant": self.name, "status": ["in", ("Active", "Scheduled")]},
									   pluck="name", ignore_permissions=True):
				if frappe.db.get_value("Servant Assignment", name, "status") not in ("Active", "Scheduled"):
					continue  # already ended with the church / service it was in
				finish_assignment(frappe.get_doc("Servant Assignment", name), "Withdrawn",
								  _("Servant marked inactive"), ignore_permissions=True)
		sync_places(self.name)
		if not self.is_new() and self.has_value_changed("display_name"):
			# a new title or name: the rows that copy it show it too (a priest with his title, 2026-11-20)
			for dt, link, field in NAME_COPIES:
				frappe.db.sql(f"update `tab{dt}` set `{field}` = %s where `{link}` = %s", (self.display_name, self.name))

	def on_trash(self):
		from coptic_sunday_school import delete_account

		delete_account.check(self)  # who may delete his account
		from coptic_sunday_school.sol_sync import instead_of_delete

		instead_of_delete(self)  # a Deleted accounts class set: moved there instead (Sons of Light sync)
		delete_account.purge(self)  # and everything about him goes with it

	def after_delete(self):
		drop_login(self)

	def place(self, want):
		"""A new servant's first assignments, church → service → class. Who may place him is checked as usual."""
		from coptic_sunday_school.people.doctype.servant_assignment.servant_assignment import belongs_to

		if self.status != "Active":
			return
		for klass in want["classes"]:
			join_class_places(self.name, klass, self.flags.ignore_permissions)
			_assign(self.name, "Class Servant", klass, self.flags.ignore_permissions, for_class=klass)
		for service in want["services"]:
			church = frappe.db.get_value("Sunday School Service", service, "church")
			if not belongs_to(self.name, "Church", church):
				_assign(self.name, "Church Servant", church, self.flags.ignore_permissions)
			if not belongs_to(self.name, "Service", service):
				_assign(self.name, "Service Servant", service, self.flags.ignore_permissions)
		for church in want["churches"]:
			if not belongs_to(self.name, "Church", church):
				_assign(self.name, "Church Servant", church, self.flags.ignore_permissions)


def _assign(servant, role, scope_name, ignore_permissions=False, for_class=None):
	a = frappe.get_doc({"doctype": "Servant Assignment", "servant": servant, "assignment_role": role,
						"scope_name": scope_name, "start_date": today()})  # defaults are skipped during imports
	a.flags.ignore_permissions = ignore_permissions
	a.flags.for_class = for_class  # a new servant is placed by whoever may create servants in that class
	return a.insert()


def current_places(servant):
	"""{churches, services, classes} he is in today, from his active assignments (a class brings its service and
	church; a role over a church covers just that church)."""
	rows = frappe.get_all("Servant Assignment", {"servant": servant, "status": "Active"}, ["church", "service", "class"],
						  order_by="start_date asc", ignore_permissions=True) if servant else []
	return places_from(rows, PLACES)


def sync_places(servant):
	"""Rewrite the profile's Church / Service / Class lists from his assignments, without saving the profile
	(called whenever an assignment changes, and daily when they start or end by date)."""
	if frappe.db.exists("Sunday School Servant", servant):
		write_place_lists("Sunday School Servant", servant, PLACES, current_places(servant))


def get_timeline_data(doctype, name):
	from coptic_sunday_school.utils import attendance_timeline

	return attendance_timeline("Meeting Servant Attendance", "servant", name)


@frappe.whitelist()
def get_activity(name):
	"""The Activity block: his scheduled meeting days over the last year and whether he attended each."""
	frappe.get_doc("Sunday School Servant", name).check_permission("read")
	from coptic_sunday_school.utils import meeting_activity

	now = set(current_places(name)["services"])
	past = frappe.db.sql("""select distinct c.service from `tabMeeting Servant Attendance` a
		join `tabSunday School Meeting` m on m.name = a.parent join `tabSunday School Class` c on c.name = m.class
		where a.servant = %s and m.meeting_date > date_sub(curdate(), interval 1 year)""", name)
	return meeting_activity("Meeting Servant Attendance", "servant", name, now | {r[0] for r in past if r[0]})


def join_class_places(servant, klass, ignore_permissions=False):
	"""A class brings the church and service memberships it needs (church first)."""
	from coptic_sunday_school.people.doctype.servant_assignment.servant_assignment import belongs_to

	c = frappe.db.get_value("Sunday School Class", klass, ["service", "church"], as_dict=True)
	for role, level, node in (("Church Servant", "Church", c.church), ("Service Servant", "Service", c.service)):
		if not belongs_to(servant, level, node):
			_assign(servant, role, node, ignore_permissions, for_class=klass)


def finish_assignment(a, status, reason, ignore_permissions=False):
	"""End `a` now: its last day becomes yesterday (an assignment is active through its end date), with how it
	ended and why. One that started today or hasn't started yet is removed instead, as a correction.
	Leaving a church or service also ends what he had inside it."""
	from coptic_sunday_school.permissions import MEMBER_SCOPE

	if a.assignment_role in MEMBER_SCOPE:
		inside = {"service": a.scope_name, "scope_type": "Class"} if a.scope_type == "Service" else \
			{"church": a.scope_name, "scope_type": ["in", ("Service", "Class")]}
		for name in frappe.get_all("Servant Assignment", {"servant": a.servant, "status": ["in", ("Active", "Scheduled")],
														  "name": ["!=", a.name], **inside},
								   pluck="name", order_by="scope_type asc", ignore_permissions=True):
			if frappe.db.get_value("Servant Assignment", name, "status") in ("Active", "Scheduled"):
				finish_assignment(frappe.get_doc("Servant Assignment", name), status,
								  reason or _("Left the {0}").format(_(a.scope_type).lower()), ignore_permissions=True)
	if getdate(a.start_date) >= getdate(today()):
		frappe.delete_doc("Servant Assignment", a.name, ignore_permissions=ignore_permissions)
	else:
		a.end_date, a.status, a.end_reason = add_days(today(), -1), status, reason
		a.flags.ignore_permissions = ignore_permissions
		a.save()


def _may_assign(a):
	"""Would the current user be allowed to grant (or end) assignment `a`? Same rule as on save."""
	try:
		a.check_who_assigns()
		return True
	except frappe.PermissionError:
		frappe.clear_messages()  # frappe.throw already queued its message: a "no" here is silent (the button just isn't shown)
		return False


def _grantable_roles():
	"""Roles the current user may hand out somewhere: admins all; others the memberships if they may move
	servants, and the roles below their best rank if they hold create_servant_account's minimum role
	(governorate/diocese: admins). Where exactly is checked on save."""
	from coptic_sunday_school.permissions import (MEMBER_SCOPE, ROLE_RANK, ROLE_SCOPE, get_assignments,
												  get_minimum_role, is_admin)

	if is_admin():
		return [*ROLE_SCOPE]
	best = max((ROLE_RANK.get(a.assignment_role, 0) for a in get_assignments()), default=0)
	reaches = lambda cap: (m := get_minimum_role(cap)) and best >= ROLE_RANK[m]
	roles = []  # church / service membership is never chosen: it comes with the role
	if reaches("create_servant_account"):
		roles += [r for r in ROLE_SCOPE if ROLE_RANK[r] < best and ROLE_SCOPE[r] not in ("Governorate", "Diocese")]
	return roles


def _is_granted(user, a):
	"""Does his login really give this role over this place (the role and the place both set up for him)? None: he has no
	login, so there is nothing to give. An administrator holds everything."""
	from coptic_sunday_school.frappe_grants import granted
	from coptic_sunday_school.permissions import SCOPE_DOCTYPE, is_admin

	if not user:
		return None
	if is_admin(user):
		return True
	roles, nodes = granted(user)
	return a.assignment_role in roles and (SCOPE_DOCTYPE[a.scope_type], a.scope_name) in nodes


@frappe.whitelist()
def get_profile_summary(name):
	"""The Sunday School tab: assignments (active first) and the login's roles, which are edited on the User."""
	doc = frappe.get_doc("Sunday School Servant", name)
	doc.check_permission("read")
	from coptic_sunday_school.permissions import ASSIGNMENT_SCOPE, MEMBER_SCOPE, SCOPE_DOCTYPE
	from coptic_sunday_school.utils import attendance_rate

	rows = frappe.get_list("Servant Assignment", {"servant": name},
						   ["name", "assignment_role", "scope_type", "scope_doctype", "scope_name", "start_date", "end_date",
							"is_active", "status", "end_reason", "class", "service", "church"],
						   order_by="is_active desc, start_date desc", limit=0,
						   ignore_user_permissions=True)  # the scope rules above still apply; the viewer's own User Permissions must not hide a service role (a church admin viewing a service supervisor)
	titles = {}

	def title(doctype, value):
		if value and (doctype, value) not in titles:
			field = frappe.get_meta(doctype).title_field or "name"
			titles[doctype, value] = frappe.db.get_value(doctype, value, field) or value
		return titles.get((doctype, value))

	in_churches, in_services = set(), set()
	for r in rows:
		r.scope_title = title(r.scope_doctype, r.scope_name) if r.scope_doctype else r.scope_name
		r.class_title = title("Sunday School Class", r["class"])
		r.service_title = title("Sunday School Service", r.service)
		r.church_title = title("Church", r.church)
		r.is_membership = r.assignment_role in MEMBER_SCOPE
		r.granted = _is_granted(doc.user, r) if r.status == "Active" and not r.is_membership else None
		if r.status == "Active":
			if r.scope_type in ("Church", "Service"):
				in_churches.add(r.church)
			if r.scope_type == "Service":
				in_services.add(r.service)
			elif r.scope_type == "Church" and not r.is_membership:  # a church admin is in all its services
				in_services.update(frappe.get_all("Sunday School Service", {"church": r.church}, pluck="name"))
		r.can_end = r.status in ("Active", "Scheduled") and _may_assign(frappe.get_doc("Servant Assignment", r.name))
		r.can_move = r.can_end  # the same role somewhere else (checked again there, on save)
		from coptic_sunday_school.permissions import may_set_class_role

		from coptic_sunday_school.structure import LEVEL_ROLES, may_grant_leader

		r.can_set_role = r.status == "Active" and r.can_end and (may_set_class_role(r["class"]) if r.scope_type == "Class"
			else r.scope_type in LEVEL_ROLES and may_grant_leader(r.scope_type, r.scope_name))
	# current ones first, top-down church → service → class, then the history, newest first
	depth = {"Diocese": 0, "Governorate": 1, "Church": 2, "Service": 3, "Class": 4}
	rows.sort(key=lambda r: (r.status not in ("Active", "Scheduled"), depth.get(r.scope_type, 5) if r.status in ("Active", "Scheduled")
							 else 0))
	roles = None
	if doc.user and frappe.has_permission("User", "read", doc.user):
		roles = sorted(frappe.get_roles(doc.user))
		roles = [r for r in roles if r not in ("All", "Guest")]
	attended, recorded = attendance_rate("Meeting Servant Attendance", "servant", name)
	grantable = _grantable_roles()
	return {"assignments": rows, "user": doc.user, "roles": roles, "attended": attended, "recorded": recorded,
			"can_assign": bool(grantable),
			"role_scope": {role: SCOPE_DOCTYPE[ASSIGNMENT_SCOPE[role]] for role in grantable},
			"in_churches": sorted(in_churches - {None}), "in_services": sorted(in_services - {None})}


@frappe.whitelist()
def add_assignment(servant, assignment_role, scope_name, start_date=None, end_date=None):
	frappe.get_doc("Sunday School Servant", servant).check_permission("read")
	a = frappe.get_doc({"doctype": "Servant Assignment", "servant": servant, "assignment_role": assignment_role,
						"scope_name": scope_name, "start_date": start_date or today(), "end_date": end_date})
	a.flags.ignore_permissions = True  # who may assign what, where, is checked in validate()
	return a.insert().name


@frappe.whitelist()
def end_assignment(name, status="Completed", reason=None):
	"""Ends now, like ending an enrollment (see finish_assignment)."""
	from coptic_sunday_school.people.doctype.servant_assignment.servant_assignment import ENDED

	a = frappe.get_doc("Servant Assignment", name)
	a.check_who_assigns()
	if status not in ENDED:
		frappe.throw(_("Invalid status"))
	if a.status not in ("Active", "Scheduled"):
		frappe.throw(_("This assignment has already ended."))
	finish_assignment(a, status, reason, ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def move_assignment(name, scope_name, reason=None):
	"""The same role in another class / service / church from today, joining the church and service above it if
	he isn't in them yet; this one ends as Moved (leaving a church or service ends what he had inside it). Who
	may: whoever may end this one and give the new one (another service also needs move_servants, on save)."""
	from coptic_sunday_school.people.doctype.servant_assignment.servant_assignment import belongs_to

	a = frappe.get_doc("Servant Assignment", name)
	a.check_who_assigns()
	if a.status not in ("Active", "Scheduled"):
		frappe.throw(_("This assignment has already ended."))
	if scope_name == a.scope_name:
		frappe.throw(_("He is already {0} there.").format(_(a.assignment_role)))
	if a.scope_type == "Class":
		join_class_places(a.servant, scope_name, ignore_permissions=True)
	elif a.scope_type == "Service":
		church = frappe.db.get_value("Sunday School Service", scope_name, "church")
		if not belongs_to(a.servant, "Church", church):
			_assign(a.servant, "Church Servant", church, ignore_permissions=True)
	new = _assign(a.servant, a.assignment_role, scope_name, ignore_permissions=True)
	title = frappe.db.get_value(a.scope_doctype, scope_name, frappe.get_meta(a.scope_doctype).title_field or "name") or scope_name
	finish_assignment(frappe.get_doc("Servant Assignment", a.name), "Moved", reason or _("Moved to {0}").format(title),
					  ignore_permissions=True)
	return new.name
