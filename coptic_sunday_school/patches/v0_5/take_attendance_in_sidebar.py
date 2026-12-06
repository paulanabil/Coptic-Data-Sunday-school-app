import frappe


def execute():
	"""The Take Attendance page (2026-10-23) goes in the Sunday School sidebar, before Meetings. Added to the
	sidebar as it is now, so any change made to it from the desk stays."""
	if not frappe.db.exists("Sidebar", "Sunday School") or not frappe.db.exists("Page", "take-attendance"):
		return
	sb = frappe.get_doc("Sidebar", "Sunday School")
	if any(i.link_to == "take-attendance" for i in sb.items):
		return
	at = next((k for k, i in enumerate(sb.items) if i.link_to == "Sunday School Meeting"), len(sb.items))
	row = sb.append("items", {"type": "Link", "label": "تسجيل الحضور", "link_type": "Page", "link_to": "take-attendance",
							  "icon": "☑️", "child": 1, "collapsible": 1, "is_default_module": 1})
	sb.items.remove(row)
	sb.items.insert(at, row)
	for idx, i in enumerate(sb.items, 1):
		i.idx = idx
	sb.flags.ignore_permissions = True
	sb.save()
