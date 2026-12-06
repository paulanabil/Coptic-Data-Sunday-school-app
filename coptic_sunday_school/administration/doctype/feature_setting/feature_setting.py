# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class FeatureSetting(Document):
	"""One change to a class's or service's settings (features.py): a feature switched on or off, with its options."""
