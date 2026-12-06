"""Connections tabs, profile tabs and the servant's Sunday School tab."""

import frappe
from frappe.tests import IntegrationTestCase

from coptic_sunday_school.tests.test_scope_permissions import P, _ins


def _has_link_field(doctype, fieldname, target):
	meta = frappe.get_meta(doctype)
	metas = [meta] + [frappe.get_meta(df.options) for df in meta.get_table_fields()]
	return any(df.fieldtype == "Link" and df.options == target for m in metas for df in m.fields if df.fieldname == fieldname)


class TestConnections(IntegrationTestCase):
	def dashboards(self):
		from coptic_sunday_school.audit import MODULES

		for dt in frappe.get_all("DocType", {"module": ["in", MODULES], "istable": 0}, pluck="name"):
			data = frappe.get_meta(dt).get_dashboard_data()
			if data.get("transactions"):
				yield dt, data

	def test_every_connection_points_at_a_real_link(self):
		seen = 0
		for dt, data in self.dashboards():
			for group in data.transactions:
				for item in group["items"]:
					fieldname = (data.get("non_standard_fieldnames") or {}).get(item, data.fieldname)
					self.assertTrue(_has_link_field(item, fieldname, dt), f"{dt} → {item}.{fieldname}")
					seen += 1
		self.assertGreater(seen, 40)

	def test_counts_load_for_every_page_with_records(self):
		from frappe.desk.notifications import get_open_count

		frappe.set_user("Administrator")
		for dt, _data in self.dashboards():
			name = frappe.db.get_value(dt, {}, "name")
			if name:
				out = get_open_count(dt, name)
				self.assertIn("external_links_found", out["count"], dt)

	def test_profiles_open_on_tabs(self):
		for dt in ("Sunday School Student", "Sunday School Servant", "Sunday School Class", "Church"):
			fields = frappe.get_meta(dt).fields
			self.assertEqual(fields[0].fieldtype, "Tab Break", dt)
			last_tab = [f for f in fields if f.fieldtype == "Tab Break"][-1]  # the Student's has Activity and Stats
			self.assertEqual((last_tab.label, last_tab.show_dashboard), ("Connections", 1), dt)
		blocks = ["sb_activity", "activity_html", "sb_stats", "stats_html", "cb_stats", "competitions_html", "sb_links", "links_html"]
		for dt in ("Sunday School Student", "Sunday School Servant"):  # every block movable in Customize Form
			self.assertEqual([f.fieldname for f in frappe.get_meta(dt).fields][-8:], blocks, dt)

	def test_servant_sunday_school_tab_summary(self):
		from coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant import (
			get_profile_summary,
			get_timeline_data,
		)

		frappe.set_user("Administrator")
		dio = _ins({"doctype": "Diocese", "diocese_name": f"{P}Conn Diocese"}).name
		gov = _ins({"doctype": "Governorate", "governorate_name": f"{P}Conn Gov", "diocese": dio}).name
		ch = _ins({"doctype": "Church", "church_name": f"{P}Conn Church", "governorate": gov}).name
		svc = _ins({"doctype": "Sunday School Service", "service_name": f"{P}Conn Service", "church": ch}).name
		klass = _ins({"doctype": "Sunday School Class", "class_name": f"{P}Conn Class", "service": svc,
					  "grade": "Primary 1"}).name
		sv = _ins({"doctype": "Sunday School Servant", "full_name": f"{P}Conn Servant", "classes": [{"class": klass}]}).name
		m = get_profile_summary(sv)
		self.assertEqual(sorted((a.assignment_role, a.scope_name, a.scope_title) for a in m["assignments"]),
						 [("Church Servant", ch, f"{P}Conn Church"), ("Class Servant", klass, f"{P}Conn Class"),
						  ("Service Servant", svc, f"{P}Conn Service")])  # the class brings its church and service
		self.assertEqual((m["in_churches"], m["in_services"]), ([ch], [svc]))
		self.assertEqual(m["role_scope"]["Church Admin"], "Church")
		self.assertTrue(m["can_assign"])
		self.assertEqual(get_timeline_data("Sunday School Servant", sv), {})
