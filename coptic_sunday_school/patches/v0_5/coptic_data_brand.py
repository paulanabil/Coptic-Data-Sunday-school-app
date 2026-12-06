import frappe

NAME = "Coptic Data"
LOGO = "/assets/coptic_sunday_school/images/coptic-data-logo.png"
FAVICON = "/assets/coptic_sunday_school/images/coptic-data-favicon.png"
OLD_NAME, OLD_LOGO = "Coptic Sunday School", "/files/sunday-school-logo.png"


def execute():
	"""The app is now Coptic Data with its own logo; only the old defaults are replaced, not values set since."""
	for field, value in (("app_name", NAME), ("app_logo", LOGO), ("favicon", FAVICON), ("splash_image", LOGO)):
		if frappe.db.get_single_value("Website Settings", field) in (None, "", OLD_NAME, OLD_LOGO):
			frappe.db.set_single_value("Website Settings", field, value)
	if frappe.db.get_single_value("System Settings", "app_name") in (None, "", OLD_NAME, "Frappe"):
		frappe.db.set_single_value("System Settings", "app_name", NAME)
	frappe.clear_cache()
