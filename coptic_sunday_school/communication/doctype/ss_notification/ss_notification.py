# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class SSNotification(Document):
	"""One notification of one user (the bell on every page, and the phone's notification): made by push.py, read and
	marked read only through push.py's methods, by its own user only."""
