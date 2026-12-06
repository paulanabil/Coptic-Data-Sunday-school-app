# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class OpeningLessonRotation(Document):
	"""The order the service's servants (all of them, from every class) take turns giving the opening lesson. One per
	service; read and saved through follow_up/opening_rota.py."""
