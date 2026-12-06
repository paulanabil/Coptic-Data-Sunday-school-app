import frappe

SECTION = "New ui pages"
PAGES = ("my-class", "church-structure")  # the easy screens (public/js/ss_ui.js)


def execute():
	"""The new easy pages get their own collapsible section, right under Home (asked for on 2026-10-26). Moved
	within the sidebar as it is now, so any change made from the desk stays."""
	if not frappe.db.exists("Sidebar", "Sunday School"):
		return
	sb = frappe.get_doc("Sidebar", "Sunday School")
	if any(i.type == "Section Break" and i.label == SECTION for i in sb.items):
		return
	pages = [i for i in sb.items if i.type == "Link" and i.link_type == "Page" and i.link_to in PAGES]
	rest = [i for i in sb.items if i not in pages]
	head = sb.append("items", {"type": "Section Break", "label": SECTION, "icon": "✨", "collapsible": 1,
							   "keep_closed": 0, "child": 0})
	at = next((k + 1 for k, i in enumerate(rest) if i.link_type == "Workspace"), 0)  # after Home
	for p in pages:
		p.child = 1
	items = rest[:at] + [head, *sorted(pages, key=lambda p: PAGES.index(p.link_to))] + rest[at:]
	sb.set("items", items)
	for idx, i in enumerate(sb.items, 1):
		i.idx = idx
	sb.flags.ignore_permissions = True
	sb.save()
