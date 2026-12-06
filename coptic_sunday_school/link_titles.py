"""What a link menu shows under each title: where the record belongs (its church, service, class), by name.

Frappe puts the record's code (SVC-00003, CLS-00014 …) under every title; nobody using the app works with
those, so for the app's own doctypes the line under the title becomes its place instead (arabic.search_link)."""

import frappe

# doctype → the links whose names describe it, most specific first
PLACE = {
	"Governorate": ("diocese",),
	"Church": ("governorate",),
	"Sunday School Service": ("church",),
	"Sunday School Class": ("service", "church"),
	"Sunday School Student": ("classes", "churches"),
	"Sunday School Servant": ("classes", "churches"),
	"Point Category": ("service", "church"),
	"Achievement": ("service",),
	"Sunday School Meeting": ("class", "meeting_date"),
	"Class Competition": ("service",),
	"Sunday School Announcement": ("class", "service", "church"),
	"Lesson Leader Rotation": ("church",),
}
CHURCH_FIELDS = ("church", "churches")
APP_MODULES = ("Church Structure", "People", "Attendance", "Points", "Follow-up", "Communication", "Administration")


def describe(doctype, results):
	"""Rewrite the descriptions of link-search results (list of {value, label, description})."""
	if not results or frappe.get_meta(doctype).module not in APP_MODULES:
		return results
	fields = PLACE.get(doctype, ())
	meta = frappe.get_meta(doctype)
	names = [r["value"] for r in results]
	plain = [fn for fn in fields if meta.get_field(fn).fieldtype != "Table MultiSelect"]
	rows = {}
	if fields:
		rows = {r.name: r for r in frappe.get_all(doctype, {"name": ["in", names]}, ["name", *plain],
												  ignore_permissions=True)}
	for fn in set(fields) - set(plain):  # a servant's classes / churches: their rows' links
		df = meta.get_field(fn)
		link = next(c for c in frappe.get_meta(df.options).fields if c.fieldtype == "Link")
		for c in frappe.get_all(df.options, {"parent": ["in", names], "parenttype": doctype, "parentfield": fn},
								["parent", link.fieldname], order_by="idx asc", ignore_permissions=True):
			if c.parent in rows:
				rows[c.parent].setdefault(fn, []).append(c[link.fieldname])
	titles = {}
	for r in results:
		row = rows.get(r["value"])
		parts = []
		for field in fields:
			value = row and row.get(field)
			if not value:
				continue
			df = meta.get_field(field)
			if df and df.fieldtype == "Link":
				value = _title(titles, df.options, value)
			elif df and df.fieldtype == "Table MultiSelect":
				link_dt = next(c.options for c in frappe.get_meta(df.options).fields if c.fieldtype == "Link")
				value = "، ".join(_title(titles, link_dt, v) for v in value)
			elif df and df.fieldtype == "Date":
				value = frappe.format(value, "Date")
			parts.append(str(value))
			if field in CHURCH_FIELDS:
				r["bold"] = str(value)  # public/js/link_menus.js shows the church in bold
		r["description"] = " · ".join(dict.fromkeys(parts))
	return results


def _title(cache, doctype, name):
	if (doctype, name) not in cache:
		field = frappe.get_meta(doctype).title_field
		cache[doctype, name] = (field and frappe.db.get_value(doctype, name, field)) or name
	return cache[doctype, name]
