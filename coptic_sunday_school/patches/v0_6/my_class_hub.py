import frappe


def execute():
	"""The My class hub (2026-10-26) goes first in the Sunday School sidebar's daily section and first among the
	workspace shortcuts. Added to them as they are now, so any change made from the desk stays."""
	if not frappe.db.exists("Page", "my-class"):
		return
	if frappe.db.exists("Sidebar", "Sunday School"):
		sb = frappe.get_doc("Sidebar", "Sunday School")
		if not any(i.link_to == "my-class" for i in sb.items):
			# right after the daily section's heading (before Take Attendance)
			at = next((k + 1 for k, i in enumerate(sb.items) if i.type == "Section Break"), len(sb.items))
			row = sb.append("items", {"type": "Link", "label": "فصلى", "link_type": "Page", "link_to": "my-class",
									  "icon": "🧒", "child": 1, "collapsible": 1, "is_default_module": 1})
			sb.items.remove(row)
			sb.items.insert(at, row)
			for idx, i in enumerate(sb.items, 1):
				i.idx = idx
			sb.flags.ignore_permissions = True
			sb.save()
	if frappe.db.exists("Workspace", "Sunday School"):
		ws = frappe.get_doc("Workspace", "Sunday School")
		if not any(s.link_to == "my-class" for s in ws.shortcuts):
			ws.append("shortcuts", {"type": "Page", "link_to": "my-class", "label": "فصلى", "color": "Green"})
			content = frappe.parse_json(ws.content or "[]")
			at = next((k + 1 for k, b in enumerate(content) if b.get("id") == "hdr_short"), len(content))
			content.insert(at, {"id": "sc_hub", "type": "shortcut", "data": {"shortcut_name": "فصلى", "col": 4}})
			ws.content = frappe.as_json(content)
			ws.flags.ignore_permissions = True
			ws.save()
