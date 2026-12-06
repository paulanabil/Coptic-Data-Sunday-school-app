// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// Once a form has a class, its pickers offer only that class's students and servants, and its
// service's point categories; table rows follow the parent's class. Loaded with each form in
// hooks.doctype_js (CLASS_FILTERED), so it registers once for all of them.
if (!frappe._ss_class_filters) {
	frappe._ss_class_filters = true;
	const Q = "coptic_sunday_school.queries.";

	const query_for = (frm, df) => {
		switch (df.options) {
			case "Sunday School Student":
				return () =>
					frm.doc.class
						? { query: Q + "students_of_class", filters: { class: frm.doc.class } }
						: { filters: { status: "Active" } };
			case "Sunday School Servant":
				return () =>
					frm.doc.class
						? { query: Q + "servants_of_class", filters: { class: frm.doc.class } }
						: { filters: { status: "Active" } };
			case "Sunday School Class": {
				// within the form's service only where the service is picked by hand, not fetched from the class
				const pick_service = frm.fields_dict.service && !frm.fields_dict.service.df.read_only;
				return () => ({
					filters: { is_active: 1, ...(pick_service && frm.doc.service ? { service: frm.doc.service } : {}) },
				});
			}
			case "Point Category":
				return () => ({ filters: { is_active: 1, ...(frm.doc.service ? { service: frm.doc.service } : {}) } });
		}
	};

	const setup = (frm) => {
		const links = (meta) => meta.fields.filter((df) => df.fieldtype === "Link" && !df.read_only);
		for (const df of links(frm.meta)) {
			const q = query_for(frm, df);
			q && frm.set_query(df.fieldname, q);
		}
		for (const table of frm.meta.fields.filter((df) => df.fieldtype === "Table")) {
			for (const df of links(frappe.get_meta(table.options))) {
				const q = query_for(frm, df);
				q && frm.set_query(df.fieldname, table.fieldname, q);
			}
		}
	};

	const handlers = {
		setup,
		student(frm) {
			// picked the student first: the class follows
			const f = frm.fields_dict.class;
			if (!frm.doc.student || frm.doc.class || !f || f.df.read_only) return;
			// his only class (with several, the user picks)
			frappe.db.get_list("Student Enrollment", { filters: { student: frm.doc.student, status: "Active", level: "Class" }, fields: ["class"], limit: 2 })
				.then((rows) => rows.length === 1 && frm.set_value("class", rows[0].class));
		},
	};
	for (const doctype of [
		"Class Competition", "Class Points", "Follow-up Assignment",
		"Follow-up Review", "Lesson Leader Rotation", "Points Transaction", "Student Achievement",
		"Sunday School Meeting", "Sunday School Servant", "Sunday School Student",
	]) {
		frappe.ui.form.on(doctype, handlers);
	}
}
