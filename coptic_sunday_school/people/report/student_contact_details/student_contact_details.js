// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

frappe.query_reports["Student Contact Details"] = {
	filters: [
		{ fieldname: "class", label: __("Class"), fieldtype: "Link", options: "Sunday School Class" },
		{ fieldname: "service", label: __("Service"), fieldtype: "Link", options: "Sunday School Service" },
		{ fieldname: "church", label: __("Church"), fieldtype: "Link", options: "Church" },
		{ fieldname: "grade", label: __("Grade"), fieldtype: "Link", options: "Grade" },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "\nActive\nInactive", default: "Active" },
	],
};
