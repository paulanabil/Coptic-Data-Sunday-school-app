"""Group points are the class's own score, not points for each student (decision 2026-10-22).
Each Group Points Award becomes one Class Points entry; the per-student points it paid are reversed
(kept in the ledger as corrections), then the old DocTypes go."""

import frappe

GONE = ("Group Points Award", "Group Points Award Student")


def execute():
	if not frappe.db.exists("DocType", "Group Points Award"):
		return
	from coptic_sunday_school.ledger import award

	frappe.set_user("Administrator")
	cols = set(frappe.db.get_table_columns("Group Points Award"))
	for g in frappe.db.sql("select * from `tabGroup Points Award` order by creation", as_dict=True):
		awarded = g.docstatus == 1 or (g.docstatus == 0 and g.get("status") == "Awarded")
		if not awarded:
			continue  # drafts / cancelled awards never left points behind
		cp = frappe.get_doc({"doctype": "Class Points", "class": g["class"], "points": g.points, "category": g.category,
							 "transaction_date": g.award_date, "reason": g.reason or f"Group award {g.name}"})
		cp.flags.ignore_permissions = True
		cp.insert()
		cp.db_set({"awarded_by": g.get("awarded_by") if "awarded_by" in cols and g.get("awarded_by") else g.owner,
				   "owner": g.owner, "creation": g.creation}, update_modified=False)
		for t in frappe.get_all("Points Transaction", {"reference_doctype": "Group Points Award", "reference_name": g.name,
													   "source": "Group Award", "reversed_by": ["is", "not set"]},
								["name", "student", "class", "points", "category"]):
			award(t.student, t["class"], -t.points, source="Correction", category=t.category,
				  reason=f"Group award {g.name} became class points {cp.name}", reverses=t.name, ignore_permissions=True)
	for dt in GONE:
		frappe.db.delete(dt)
	for dt in GONE:
		frappe.delete_doc("DocType", dt, force=True, ignore_permissions=True)
