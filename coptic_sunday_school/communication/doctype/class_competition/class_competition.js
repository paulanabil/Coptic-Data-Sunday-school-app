// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// Creating one: a title, the service (its active classes fill in) and the end date. The status follows the dates.
// The standings rank the classes, or on Follow-up completion the servants of those classes.
const doc_link = (doctype, name, text) => name
	? `<a href="/desk/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}">${frappe.utils.escape_html(text || name)}</a>`
	: frappe.utils.escape_html(text || "");

frappe.ui.form.on("Class Competition", {
	refresh(frm) {
		frm.set_query("class", "classes", () => ({ filters: { service: frm.doc.service, is_active: 1 } }));
		frm.fields_dict.standings_html.$wrapper.empty();
		if (!frm.is_new()) show_standings(frm);
	},
	service(frm) {
		fill_classes(frm);
	},
	metric(frm) {
		frm.fields_dict.classes.grid.refresh();
	},
});

// the service's active classes, in grade order; any rows from another service are replaced
function fill_classes(frm) {
	if (!frm.doc.service) return;
	frappe.db.get_list("Sunday School Class", { filters: { service: frm.doc.service, is_active: 1 }, fields: ["name", "class_name"],
		order_by: "sequence asc, class_name asc", limit: 0 }).then((rows) => {
		frm.clear_table("classes");
		rows.forEach((r) => frm.add_child("classes", { class: r.name, class_name: r.class_name }));
		frm.refresh_field("classes");
	});
}

function show_standings(frm) {
	const wrapper = frm.fields_dict.standings_html.$wrapper;
	frm.call("get_standings").then(({ message: m }) => {
		const unit = { "Attendance rate": "%", "Follow-up completion": "%" }[m.metric] || "";
		const servants = m.kind === "Servant";
		const rows = m.rows.map((r) => `<tr>
			<td>${r.rank}</td>
			<td>${doc_link(r.doctype, r.name, r.title)}</td>
			<td class="text-right">${r.score}${unit}</td>
			${servants ? `<td class="text-muted small">${frappe.utils.escape_html(r.detail || "")}</td>` : ""}
		</tr>`).join("");
		wrapper.html(rows
			? `<table class="table table-bordered"><thead><tr><th>${__("Rank")}</th><th>${__(servants ? "Servant" : "Class")}</th>
				<th class="text-right">${__(m.metric)}</th>${servants ? `<th>${__("Done / due")}</th>` : ""}</tr></thead><tbody>${rows}</tbody></table>
				${servants ? `<p class="text-muted small">${__("Each servant follows up the students ticked for him on the class's Lesson leaders and follow-up table, once a week.")}</p>` : ""}`
			: `<p class="text-muted">${__(servants ? "No servants serve in these classes yet." : "Add the competing classes.")}</p>`);
	});
}
