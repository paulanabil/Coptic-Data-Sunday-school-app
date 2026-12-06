"""Grades became one common list (Grade); classes link service + grade directly.
Drops the per-service Sunday School Grade records/table and the old School Grade master
(re-seeded as Grade by after_migrate). Production had no classes yet, so nothing points at them."""

import frappe


def execute():
	if frappe.db.table_exists("Sunday School Class") and frappe.db.count("Sunday School Class"):
		frappe.throw("Classes exist; map their grades before dropping Sunday School Grade.")
	for dt in ("Sunday School Grade", "School Grade"):
		if frappe.db.exists("DocType", dt):
			frappe.db.delete(dt)
			frappe.delete_doc("DocType", dt, force=True, ignore_permissions=True, ignore_missing=True)
		frappe.db.sql_ddl(f"drop table if exists `tab{dt}`")
