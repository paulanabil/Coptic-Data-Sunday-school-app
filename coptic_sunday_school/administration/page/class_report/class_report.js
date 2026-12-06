// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// One of the class's reports, opened from My class → Reports: /desk/class-report/<class>/<report>.
// Everything is drawn by ss.report.Page (public/js/ss_report.js) from class_report.get_report.
frappe.pages["class-report"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Class report"), single_column: true });
	wrapper.report = new ss.report.Page(page);
};
frappe.pages["class-report"].on_page_show = (wrapper) => wrapper.report && wrapper.report.show();
