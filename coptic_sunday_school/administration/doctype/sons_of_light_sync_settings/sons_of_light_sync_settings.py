# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class SonsOfLightSyncSettings(Document):
	@frappe.whitelist()
	def test_connection(self):
		from coptic_sunday_school.sons_of_light import test_connection

		return test_connection(self)

	@frappe.whitelist()
	def preview_sync(self):
		from coptic_sunday_school.sons_of_light import preview_sync

		return preview_sync(self)
