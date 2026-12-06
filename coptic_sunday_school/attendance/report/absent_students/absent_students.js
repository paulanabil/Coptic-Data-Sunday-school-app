// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

frappe.query_reports["Absent Students"] = {
	filters: [
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", reqd: 1, default: frappe.datetime.add_days(frappe.datetime.get_today(), -7) },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", reqd: 1, default: frappe.datetime.get_today() },
		{ fieldname: "class", label: __("Class"), fieldtype: "Link", options: "Sunday School Class" },
		{ fieldname: "service", label: __("Service"), fieldtype: "Link", options: "Sunday School Service" },
		{ fieldname: "church", label: __("Church"), fieldtype: "Link", options: "Church" },
		{ fieldname: "include_excused", label: __("Include excused"), fieldtype: "Check", default: 0 },
	],
};
