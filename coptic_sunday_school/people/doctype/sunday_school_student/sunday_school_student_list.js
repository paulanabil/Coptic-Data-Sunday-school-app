// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// Filter by where students are enrolled now: the profile's Church / Service / Class lists (one student can be in
// several), so a student in two classes shows under both.
frappe.listview_settings["Sunday School Student"] = {
	custom_filter_configs: [
		["church", "Church", "Student Church", "Church"],
		["service", "Sunday School Service", "Student Service", "Service"],
		["class", "Sunday School Class", "Student Class", "Class"],
	].map(([fieldname, options, doctype, label]) => ({
		fieldname, fieldtype: "Link", options, doctype, label: __(label), condition: "=", is_filter: 1,
	})),
};
