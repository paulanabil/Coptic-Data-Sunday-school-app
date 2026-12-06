# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class StudentFaceSample(Document):
	"""128 numbers describing one confirmed face of a student (never the photo). Written only by face_attendance.py."""
