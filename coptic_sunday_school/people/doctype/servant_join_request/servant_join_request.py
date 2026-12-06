# Copyright (c) 2026, Paul Joachim and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class ServantJoinRequest(Document):
	"""A servant who already serves in another service was asked for by someone in this one (2026-11-07). The supervisor
	of the service he serves in (`home_service`) approves or rejects it from that service's approval list; see
	join_requests.py. Approving gives him the role in the new place."""
