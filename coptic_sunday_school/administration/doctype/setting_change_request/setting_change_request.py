# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class SettingChangeRequest(Document):
	"""A class supervisor's change to a setting its service chose, waiting for the service supervisor (features.py)."""
