"""Who controls the gifts is the service's choice now, not a class's (2026-11-20): a class's choice moves to its service
(when the service has none yet) and leaves the class."""

import frappe


def execute():
	from coptic_sunday_school import features

	for r in frappe.get_all("Feature Setting", {"level": "Class", "feature": "gifts"}, ["name", "scope", "options"]):
		opts = frappe.parse_json(r.options) if r.options else {}
		if "handlers" not in opts:
			continue
		chosen = opts.pop("handlers")
		service = frappe.db.get_value("Sunday School Class", r.scope, "service")
		if service and chosen and not features._service_effective(service)["gifts"]["options"].get("handlers"):
			features._upsert("Service", service, "gifts", None, {"handlers": chosen})
		frappe.db.set_value("Feature Setting", r.name, "options", frappe.as_json(opts) if opts else None)
	features.forget()
