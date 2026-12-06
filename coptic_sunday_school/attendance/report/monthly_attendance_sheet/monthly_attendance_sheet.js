// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

frappe.query_reports["Monthly Attendance Sheet"] = {
	filters: [
		{ fieldname: "class", label: __("Class"), fieldtype: "Link", options: "Sunday School Class", reqd: 1 },
		{
			fieldname: "month", label: __("Month"), fieldtype: "Select", reqd: 1,
			options: [...Array(12).keys()].map((i) => ({ value: String(i + 1), label: ss.moment().month(i).format("MMMM") })),
			default: String(moment().month() + 1),
		},
		{ fieldname: "year", label: __("Year"), fieldtype: "Int", reqd: 1, default: moment().year() },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		const colors = { A: "var(--red-600)", E: "var(--orange-600)", L: "var(--yellow-700)", P: "var(--green-600)" };
		if (/^m\d+$/.test(column.fieldname) && colors[data?.[column.fieldname]]) {
			value = `<b style="color:${colors[data[column.fieldname]]}">${value}</b>`;
		}
		return value;
	},
};
