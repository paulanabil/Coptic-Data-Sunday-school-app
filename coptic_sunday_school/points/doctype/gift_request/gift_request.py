# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class GiftRequest(Document):
	"""A student getting a gift for his points; his points are taken at once and given back if it is refused, cancelled or returned (gifts.py)."""
