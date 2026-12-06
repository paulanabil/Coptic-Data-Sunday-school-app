import frappe

LABEL = "الاشخاص"


def execute():
	"""The People page (2026-10-26) joins the "New ui pages" section, after the Structure page. Added to the sidebar
	as it is now, so any change made from the desk stays."""
	if not (frappe.db.exists("Page", "people") and frappe.db.exists("Sidebar", "Sunday School")):
		return
	sb = frappe.get_doc("Sidebar", "Sunday School")
	if any(i.link_to == "people" for i in sb.items):
		return
	after = next((k for k, i in enumerate(sb.items) if i.link_to == "church-structure"), None)
	if after is None:  # no section: after the first heading
		after = next((k for k, i in enumerate(sb.items) if i.type == "Section Break"), len(sb.items) - 1)
	row = sb.append("items", {"type": "Link", "label": LABEL, "link_type": "Page", "link_to": "people", "icon": "👥",
							  "child": 1, "collapsible": 1, "is_default_module": 1})
	sb.items.remove(row)
	sb.items.insert(after + 1, row)
	for idx, i in enumerate(sb.items, 1):
		i.idx = idx
	sb.flags.ignore_permissions = True
	sb.save()
