# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class VisitPlanServant(Document):
	"""A servant on a planned visit, and whether he wants a reminder."""
