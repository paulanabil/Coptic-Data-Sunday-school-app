import frappe

PAGES = ("my-class", "church-structure", "people")  # فصلى, الكنائس والفصول, الاشخاص (public/js/ss_ui.js)


def execute():
	"""The sidebar shows only the three easy pages, first and top level (asked for on 2026-11-02). Every other
	row is hidden, not deleted, so it can be shown again from the desk; the pages keep their labels and icons."""
	if not frappe.db.exists("Sidebar", "Sunday School"):
		return
	sb = frappe.get_doc("Sidebar", "Sunday School")
	pages = sorted((i for i in sb.items if i.type == "Link" and i.link_type == "Page" and i.link_to in PAGES),
				   key=lambda p: PAGES.index(p.link_to))
	if not pages:
		return
	rest = [i for i in sb.items if i not in pages]
	for p in pages:
		p.child, p.hidden = 0, 0
	for i in rest:
		i.hidden = 1
	sb.set("items", pages + rest)
	for idx, i in enumerate(sb.items, 1):
		i.idx = idx
	sb.flags.ignore_permissions = True
	sb.save()
