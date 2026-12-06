"""Normalise Arabic in every existing text value of the app (see arabic.py).
Direct updates (no modified bump, no re-validation); records named after a text field are renamed.
SS Audit Log is left untouched: it is append-only history."""

import frappe

from coptic_sunday_school.arabic import _text_fields, normalize
from coptic_sunday_school.audit import MODULES

SKIP = {"SS Audit Log"}


def execute():
	doctypes = frappe.get_all("DocType", filters={"module": ["in", list(MODULES)], "name": ["not in", list(SKIP)]},
							  fields=["name", "issingle", "autoname"])
	changed = 0
	for dt in doctypes:
		meta = frappe.get_meta(dt.name)
		fields = list(_text_fields(meta))
		if not fields:
			continue
		if dt.issingle:
			for fn in fields:
				v = frappe.db.get_single_value(dt.name, fn)
				if isinstance(v, str) and normalize(v) != v:
					frappe.db.set_single_value(dt.name, fn, normalize(v))
					changed += 1
			continue
		name_field = dt.autoname[6:] if (dt.autoname or "").startswith("field:") else None
		for row in frappe.get_all(dt.name, fields=["name", *fields]):
			updates = {fn: normalize(row[fn]) for fn in fields if isinstance(row[fn], str) and normalize(row[fn]) != row[fn]}
			if updates:
				frappe.db.set_value(dt.name, row.name, updates, update_modified=False)
				changed += 1
			if name_field and isinstance(row.name, str) and normalize(row.name) != row.name:
				frappe.rename_doc(dt.name, row.name, normalize(row.name), force=True)
				changed += 1
	frappe.db.commit()
	print(f"Arabic normalisation: {changed} records updated")
