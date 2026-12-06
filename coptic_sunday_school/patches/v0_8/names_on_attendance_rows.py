"""Every meeting's attendance rows and the follow-up assignments had no names (written straight to the database by the
Sons of Light import), so the meeting page listed STU-… and SVT-… (2026-11-16). Filled from the people."""


def execute():
	from coptic_sunday_school.sol_import import fill_names

	fill_names()
