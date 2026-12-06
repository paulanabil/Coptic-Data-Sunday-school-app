// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

frappe.ui.form.on("Sunday School Class", {
	refresh(frm) {
		frm.fields_dict.lesson_leaders_html.$wrapper.empty();
		if (frm.is_new()) return;
		show_class_points(frm, frm.doc.name);
		ss.show_competitions(frm);
		// the Lesson leaders and follow-up table (public/js/ss_ui.js; the My class hub shows the same)
		new ss.LessonLeaders({ parent: frm.fields_dict.lesson_leaders_html.$wrapper, klass: frm.doc.name });
	},
});

// "Class points: N" in the Connections tab; opens the class's entries
function show_class_points(frm, class_name) {
	frappe.call("coptic_sunday_school.ledger.get_class_points", { class_name }).then(({ message: total }) => {
		if (total === undefined) return;
		frm.dashboard
			.add_indicator(__("Class points: {0}", [total]), total > 0 ? "blue" : "gray")
			.css("cursor", "pointer")
			.on("click", () => frappe.set_route("List", "Class Points", { class: class_name }));
	});
}
