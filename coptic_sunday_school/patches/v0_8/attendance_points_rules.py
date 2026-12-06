"""Attendance points are two independent rules now (points for each meeting, a bonus for N in a row), no longer one mode.
A class keeps only what its old mode used, so nothing starts paying that did not before."""

import frappe


def execute():
	if not frappe.db.has_column("Sunday School Class", "attendance_points_mode"):
		return
	frappe.db.sql("""update `tabSunday School Class` set points_per_attendance = 0, streak_length = 0, streak_bonus_points = 0
		where coalesce(attendance_points_mode, 'None') = 'None'""")
	frappe.db.sql("""update `tabSunday School Class` set streak_length = 0, streak_bonus_points = 0
		where attendance_points_mode = 'Per meeting'""")
	frappe.db.sql("""update `tabSunday School Class` set points_per_attendance = 0 where attendance_points_mode = 'Streak'""")
