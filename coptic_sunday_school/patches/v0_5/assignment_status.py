"""Servant Assignment gets a Status and Reason like enrollments (2026-10-22): fill the status from the dates."""

from coptic_sunday_school.tasks import refresh_assignment_status


def execute():
	refresh_assignment_status()
