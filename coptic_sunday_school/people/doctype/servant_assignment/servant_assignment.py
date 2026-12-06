# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, today

from coptic_sunday_school.permissions import (
	ASSIGNMENT_SCOPE,
	above_servant,
	MEMBER_SCOPE,
	ROLE_RANK,
	SCOPE_DOCTYPE,
	_target_chain,
	best_rank,
	check_capability,
	get_assignments,
	get_minimum_role,
	has_capability,
	is_admin,
)
from coptic_sunday_school.utils import ensure_role, resolve_scope


ENDED = ("Completed", "Moved", "Withdrawn")
# a class is given inside a service the servant belongs to, a service inside a church he belongs to
PARENT_LEVEL = {"Class": "Service", "Service": "Church"}
LEVELS = ("Class", "Service", "Church", "Governorate", "Diocese")


def assignment_status(start_date, end_date, current=None, on=None):
	"""Scheduled / Active follow the dates; once over, it keeps how it was ended (Completed by default).
	tasks.refresh_assignment_status applies the same rule in SQL every day."""
	on = getdate(on or today())
	if getdate(start_date) > on:
		return "Scheduled"
	if not end_date or getdate(end_date) >= on:
		return "Active"
	return current if current in ENDED else "Completed"


class ServantAssignment(Document):
	def validate(self):
		self.scope_type = ASSIGNMENT_SCOPE[self.assignment_role]
		self.scope_doctype = SCOPE_DOCTYPE[self.scope_type]
		self.update(resolve_scope(self.scope_type, self.scope_name))
		if self.end_date and getdate(self.end_date) < getdate(self.start_date):
			frappe.throw(_("End date can't be before start date"))
		self.is_active = int(getdate(self.start_date) <= getdate(today())
							 and (not self.end_date or getdate(self.end_date) >= getdate(today())))
		self.status = assignment_status(self.start_date, self.end_date, self.status)
		self.check_who_assigns()  # first: someone who may not assign here learns nothing about who already is
		self.check_overlap()
		self.check_parent()

	def check_parent(self):
		"""Church → service → class: a servant joins a church, then a service in it, then a class in that."""
		need = PARENT_LEVEL.get(self.scope_type)
		before = self.get_doc_before_save()
		if not need or (before and before.scope_name == self.scope_name and before.start_date == self.start_date):
			return
		node = self.service if need == "Service" else self.church
		if not belongs_to(self.servant, need, node, self.start_date):
			# church / service membership is not something anyone picks: a role in a class or service brings it
			from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import join_class_places, _assign
			if self.scope_type == "Class":
				join_class_places(self.servant, self.get("class"), True)
			else:
				_assign(self.servant, "Church Servant", node, True)

	def check_overlap(self):
		"""One servant can't hold the same role in the same place twice at the same time."""
		far = "9999-12-31"
		clash = frappe.db.sql("""select name, start_date from `tabServant Assignment`
			where servant = %(servant)s and assignment_role = %(role)s and scope_name = %(scope)s and name != %(name)s
			and start_date <= %(end)s and coalesce(end_date, %(far)s) >= %(start)s limit 1""",
			{"servant": self.servant, "role": self.assignment_role, "scope": self.scope_name, "name": self.name or "",
			 "start": self.start_date, "end": self.end_date or far, "far": far}, as_dict=True)
		if clash:
			frappe.throw(_("{0} is already {1} there since {2} ({3}).").format(
				self.get("servant_name") or self.servant, _(self.assignment_role),
				frappe.format(clash[0].start_date, "Date"), clash[0].name))

	def check_who_assigns(self):
		"""Memberships: see check_who_moves. Roles: needs `create_servant_account` over the target (default: Service Supervisor+), and you may only
		grant roles strictly below your own rank there — no self-promotion, no peer creation."""
		if is_admin():
			return
		# nobody changes the places of someone at or above his own level there (asked 2026-11-04)
		node = {"class_name": self.get("class")} if self.get("class") else \
			{"service": self.service} if self.service else {"church": self.church}
		if any(node.values()) and not (above_servant(self.servant, **node) and self.above_his_roles_inside()):
			frappe.throw(_("Only someone above {0} here can change his roles.").format(self.get("servant_name") or self.servant),
						 frappe.PermissionError)
		if self.assignment_role in MEMBER_SCOPE:
			return self.check_who_moves()
		if self.scope_type == "Diocese":
			frappe.throw(_("Only administrators can assign diocese roles."), frappe.PermissionError)
		if self.scope_type == "Governorate":  # a Diocese Admin appoints the governorate supervisors of his diocese
			diocese = frappe.db.get_value("Governorate", self.scope_name, "diocese")
			if not any(a.assignment_role == "Diocese Admin" and a.scope_name == diocese for a in get_assignments()):
				frappe.throw(_("Only administrators or the diocese admin can assign governorate roles."), frappe.PermissionError)
			return
		target = {k: v for k, v in (("class_name", self.get("class")), ("service", self.service),
									("church", self.church)) if v}
		# most specific node first, so the chain matches the assigner's scope
		node = {"class_name": target["class_name"]} if "class_name" in target else \
			{"service": target["service"]} if "service" in target else {"church": target.get("church")}
		check_capability("create_servant_account", **node)
		if best_rank(**node) <= ROLE_RANK[self.assignment_role]:
			frappe.throw(_("You can only assign roles below your own."), frappe.PermissionError)

	def above_his_roles_inside(self):
		"""A church or service membership holds his roles inside it: taking him out of it (or into it) is for someone
		above him in each of them (a service supervisor never moves his peer, nor his church admin)."""
		if self.assignment_role not in MEMBER_SCOPE:
			return True
		key = "service" if self.scope_type == "Service" else "church"
		for a in frappe.get_all("Servant Assignment", {"servant": self.servant, "is_active": 1, key: self.get(key),
														"assignment_role": ["not in", list(MEMBER_SCOPE)]},
								["class", "service", "church"], ignore_permissions=True):
			node = {"class_name": a["class"]} if a["class"] else {"service": a.service} if a.service else {"church": a.church}
			if not above_servant(self.servant, **node):
				return False
		return True

	def check_who_moves(self):
		"""Adding a servant to (or taking him out of) a church or service moves him: `move_servants` over a
		service or church he serves in now (default: his Service Supervisor or above). Someone new to the
		Sunday School (or not serving in any service yet) is placed by whoever may create servants there."""
		if frappe.flags.ss_join_approved:  # his service's supervisor said yes (join_requests.py)
			return
		# where he serves now: a service (or a class in one); church membership alone isn't serving yet
		current = frappe.get_all("Servant Assignment", {"servant": self.servant, "status": "Active", "service": ["is", "set"],
														 "name": ["!=", self.name if self.is_new() else ""]},
								 ["service", "church"], ignore_permissions=True)
		if not current:
			if self.flags.for_class:  # placed through the profile's class
				return check_capability("create_servant_account", class_name=self.flags.for_class)
			if not self.may_create_servants_inside():
				frappe.throw(_("You are not allowed to do this here ({0}).").format("create_servant_account"),
							 frappe.PermissionError)
			return
		if not any(has_capability("move_servants", service=a.service) for a in current):
			frappe.throw(_("Only the servant's service supervisor (or above) can move him to another church or service."),
						 frappe.PermissionError)

	def may_create_servants_inside(self):
		"""create_servant_account over this church / service, or over a service or class inside it."""
		node = {"service": self.service} if self.service else {"church": self.church}
		if has_capability("create_servant_account", **node):
			return True
		minimum = get_minimum_role("create_servant_account")
		return bool(minimum) and any(
			ROLE_RANK.get(a.assignment_role, 0) >= ROLE_RANK[minimum] and a.church == self.church
			and (not self.service or a.service == self.service) for a in get_assignments())

	def on_update(self):
		if self.user and self.is_active:
			ensure_role(self.user, "SS Servant")
		self.sync_places()

	def after_delete(self):
		self.sync_places()

	def sync_places(self):
		from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import sync_places

		sync_places(self.servant)  # the profile's Church / Service / Class lists


def belongs_to(servant, level, node, on=None):
	"""Is the servant in this service / church on that day: a membership or any role at that level,
	or a supervising role above it (a church admin is in all its services). Church membership alone
	doesn't put him in its services."""
	chain = _target_chain(service=node) if level == "Service" else _target_chain(church=node)
	if not chain:
		return False
	on = getdate(on or today())
	for a in frappe.get_all("Servant Assignment", {"servant": servant, "status": ["in", ("Active", "Scheduled")]},
							["assignment_role", "scope_type", "scope_name", "start_date", "end_date"], ignore_permissions=True):
		if getdate(a.start_date) > on or (a.end_date and getdate(a.end_date) < on):
			continue
		if a.scope_type == level and a.scope_name == node:
			return True
		if a.assignment_role not in MEMBER_SCOPE and LEVELS.index(a.scope_type) > LEVELS.index(level) \
				and chain.get(a.scope_type) == a.scope_name:
			return True
	return False
