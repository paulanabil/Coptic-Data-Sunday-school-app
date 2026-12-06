# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from coptic_sunday_school.permissions import SCOPE_DOCTYPE, check_capability, is_admin
from coptic_sunday_school.utils import resolve_scope

APP_USERS = "App Users"


class SundaySchoolAnnouncement(Document):
	"""Read-only for students; each announcement carries its own audience level. Like an invoice: Save keeps a
	draft only servants see, Submit publishes it to students, Cancel withdraws it, Amend copies it to edit again."""

	def _validate_links(self):
		# the Audience link points into the level's doctype: set it first (insert checks links before validate)
		self.scope_doctype = SCOPE_DOCTYPE.get(self.scope_type)
		if not self.scope_doctype:
			self.scope_name = None
		super()._validate_links()

	def validate(self):
		if self.scope_type == APP_USERS:
			# everyone with the Coptic Data app, signed in to الخدمات or not (asked for on 2026-11-05): an administrator's
			if not is_admin():
				frappe.throw(_("Only administrators can send to all app users."), frappe.PermissionError)
			self.scope_doctype = self.scope_name = None
			self.update(resolve_scope(None, None))
			self._check_dates()
			return
		self.scope_doctype = SCOPE_DOCTYPE[self.scope_type]
		self.update(resolve_scope(self.scope_type, self.scope_name))
		if not is_admin():
			if self.scope_type in ("Governorate", "Diocese"):
				frappe.throw(_("Only administrators can publish to a whole governorate or diocese."), frappe.PermissionError)
			self._check_can_publish()
		self._check_dates()

	def _check_dates(self):
		if self.expires_on and self.publish_on and self.expires_on < self.publish_on:
			frappe.throw(_("Expiry can't be before publishing time."))

	def before_submit(self):
		self.published_by = frappe.session.user

	def before_cancel(self):
		if self.scope_type == APP_USERS and not is_admin():
			frappe.throw(_("Only administrators can send to all app users."), frappe.PermissionError)
		if not is_admin():
			self._check_can_publish()

	def _check_can_publish(self):
		check_capability("publish_announcement", class_name=self.get("class"), service=self.service, church=self.church)
