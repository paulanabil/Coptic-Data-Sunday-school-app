import frappe

LABEL = "الكنائس والفصول"


def execute():
	"""The Structure page (2026-10-26) heads the sidebar's structure section. Added to the sidebar as it is now,
	so any change made from the desk stays."""
	if not (frappe.db.exists("Page", "church-structure") and frappe.db.exists("Sidebar", "Sunday School")):
		return
	sb = frappe.get_doc("Sidebar", "Sunday School")
	if any(i.link_to == "church-structure" for i in sb.items):
		return
	# right after the structure section's heading (before the Classes list)
	heads = [k for k, i in enumerate(sb.items) if i.type == "Section Break"]
	classes = next((k for k, i in enumerate(sb.items) if i.link_to == "Sunday School Class"), None)
	at = max((k for k in heads if classes is None or k < classes), default=len(sb.items) - 1) + 1
	row = sb.append("items", {"type": "Link", "label": LABEL, "link_type": "Page", "link_to": "church-structure",
							  "icon": "🌳", "child": 1, "collapsible": 1, "is_default_module": 1})
	sb.items.remove(row)
	sb.items.insert(at, row)
	for idx, i in enumerate(sb.items, 1):
		i.idx = idx
	sb.flags.ignore_permissions = True
	sb.save()
