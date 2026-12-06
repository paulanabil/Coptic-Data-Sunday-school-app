# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class StudentProfileChange(Document):
	"""A student's own edit of his details (the student page, student_page.py), waiting for one of his class's servants
	or an administrator to approve it (2026-11-03). Approving writes the changes to his profile."""
