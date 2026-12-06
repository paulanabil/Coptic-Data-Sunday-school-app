// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// Audience: choose the level (Class, Service, Church…), then pick the place itself from that list.
const AUDIENCE_DOCTYPE = { Class: "Sunday School Class", Service: "Sunday School Service", Church: "Church",
	Governorate: "Governorate", Diocese: "Diocese" };

frappe.ui.form.on("Sunday School Announcement", {
	setup(frm) {
		frm.set_query("scope_name", () => (frm.doc.scope_type === "Class" ? { filters: { is_active: 1 } } : {}));
	},
	onload(frm) {
		set_audience_level(frm, false);
	},
	scope_type(frm) {
		set_audience_level(frm, true);
	},
});

// the Audience picker lists the chosen level's records; a new level clears the old pick
function set_audience_level(frm, clear) {
	const doctype = AUDIENCE_DOCTYPE[frm.doc.scope_type];
	if (!doctype) return;
	if (frm.doc.scope_doctype !== doctype) frm.doc.scope_doctype = doctype;
	frm.set_df_property("scope_name", "label", __("Audience ({0})", [__(frm.doc.scope_type)]));
	if (clear) frm.set_value("scope_name", "");
}
