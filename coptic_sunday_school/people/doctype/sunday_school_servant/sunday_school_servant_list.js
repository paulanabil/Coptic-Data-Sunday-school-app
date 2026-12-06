// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// Filter by where servants serve now: the profile's Church / Service / Class lists (one servant can be in
// several), so a servant in class 3 and class 6 shows under both.
frappe.listview_settings["Sunday School Servant"] = {
	custom_filter_configs: [
		["church", "Church", "Servant Church", "Church"],
		["service", "Sunday School Service", "Servant Service", "Service"],
		["class", "Sunday School Class", "Servant Class", "Class"],
	].map(([fieldname, options, doctype, label]) => ({
		fieldname, fieldtype: "Link", options, doctype, label: __(label), condition: "=", is_filter: 1,
	})),
};
