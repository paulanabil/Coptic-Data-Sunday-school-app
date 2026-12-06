import frappe

DOCTYPES = ("Student Achievement", "Achievement", "Point Category")
SECTION = ("المسابقات والانجازات", "المسابقات")
TOOLS = ("student_achievements", "achievements", "point_categories")


def execute():
	"""Point categories and achievements are no longer used (asked for on 2026-10-26): their sidebar links and phone
	menu entries go. The records and doctypes stay; the phone entries are only switched off."""
	if frappe.db.exists("Sidebar", "Sunday School"):
		sb = frappe.get_doc("Sidebar", "Sunday School")
		keep = [i for i in sb.items if not (i.type == "Link" and i.link_to in DOCTYPES)]
		renamed = False
		for i in keep:
			if i.type == "Section Break" and i.label == SECTION[0]:
				i.label, renamed = SECTION[1], True
		if len(keep) != len(sb.items) or renamed:
			sb.set("items", keep)
			for idx, i in enumerate(sb.items, 1):
				i.idx = idx
			sb.flags.ignore_permissions = True
			sb.save()
	for key in TOOLS:
		if frappe.db.exists("SS Mobile Tool", key):
			frappe.db.set_value("SS Mobile Tool", key, "enabled", 0)
