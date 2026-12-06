// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// The Sunday School tab shows the servant's assignments (managed here, stored as Servant Assignment so
// who-may-assign rules still apply) and the login's roles, which stay on the User's Roles & Permissions.
const SERVANT = "coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant.";
const TITLE_DOCTYPE = { class_title: ["Sunday School Class", "class"], service_title: ["Sunday School Service", "service"],
	church_title: ["Church", "church"] };
// a record's name as a link to its form (every record shown in the system links to its page)
const doc_link = (doctype, name, text, new_tab) => name
	? `<a href="/desk/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}"${new_tab ? ' target="_blank" rel="noopener"' : ""}>${frappe.utils.escape_html(text || name)}</a>`
	: frappe.utils.escape_html(text || "");

frappe.ui.form.on("Sunday School Servant", {
	refresh(frm) {
		frm.fields_dict.assignments_html.$wrapper.empty();
		frm.fields_dict.roles_html.$wrapper.empty();
		if (frm.is_new()) return;
		frappe.call(SERVANT + "get_activity", { name: frm.doc.name }).then(({ message: m }) =>
			ss.show_activity(frm, m, __("Meetings over the last year, on his service's meeting days")));
		frappe.call(SERVANT + "get_profile_summary", { name: frm.doc.name }).then(({ message: m }) => {
			if (!m) return;
			render_assignments(frm, m);
			render_roles(frm, m);
			const active = m.assignments.filter((a) => a.is_active && !a.is_membership).length;
			const stats = [{ label: __("{0} active assignments", [active]), color: active ? "green" : "gray" }];
			if (m.recorded) {
				stats.push({ label: __("Attendance (12 weeks): {0}/{1}", [m.attended, m.recorded]),
					color: m.attended / m.recorded >= 0.75 ? "green" : "orange" });
			}
			ss.show_stats(frm, stats);
		});
		ss.show_competitions(frm);
	},
});

// one table per level, top-down: churches, services, classes (then any governorate / diocese role); each
// shows the place and the places above it, so a class row says which service and church it is in
const LEVELS = [
	{ label: "Churches", types: ["Church"], cols: [["Church", "church_title"]] },
	{ label: "Services", types: ["Service"], cols: [["Service", "service_title"], ["Church", "church_title"]] },
	{ label: "Classes", types: ["Class"], cols: [["Class", "class_title"], ["Service", "service_title"], ["Church", "church_title"]] },
	{ label: "Governorate and diocese", types: ["Governorate", "Diocese"], cols: [["Where", "scope_title"]] },
];

function render_assignments(frm, m) {
	const esc = frappe.utils.escape_html;
	const date = (d) => (d ? frappe.datetime.str_to_user(d) : "");
	const table = (level) => {
		// only where he serves now (and from a coming date); the ended ones are in the Activity below
		const list = m.assignments.filter((a) => level.types.includes(a.scope_type) && ["Active", "Scheduled"].includes(a.status) && !a.is_membership);
		if (!list.length && level.types.length > 1) return ""; // governorate / diocese: only when he has one
		const head = [__("Role"), ...level.cols.map(([l]) => __(l)), __("From"), __("To"), __("Status"), __("Reason"), ""];
		const rows = list.map((a) => `<tr>
			<td><a href="/desk/servant-assignment/${encodeURIComponent(a.name)}">${esc(__(a.assignment_role))}</a>${a.granted === false ? ` <span class="indicator-pill orange">${__("Not granted")}</span>` : ""}</td>
			${level.cols.map(([, f], i) => `<td>${i ? "" : "<b>"}${f === "scope_title" ? doc_link(a.scope_doctype, a.scope_name, a.scope_title)
				: doc_link(TITLE_DOCTYPE[f][0], a[TITLE_DOCTYPE[f][1]], a[f])}${i ? "" : "</b>"}</td>`).join("")}
			<td>${date(a.start_date)}</td><td>${date(a.end_date)}</td>
			<td><span class="indicator-pill ${STATUS_COLOR[a.status] || "gray"}">${__(a.status || "")}</span></td>
			<td class="text-muted small">${esc(a.end_reason || "")}</td>
			<td style="white-space:nowrap">${a.can_move ? `<button class="btn btn-xs btn-default ss-move" data-name="${esc(a.name)}">${__("Move")}</button> ` : ""}${
				a.can_end ? `<button class="btn btn-xs btn-default ss-end" data-name="${esc(a.name)}">${__("End")}</button>` : ""}</td>
		</tr>`).join("");
		return `<h6 style="margin:16px 0 6px">${__(level.label)}</h6>
			<div class="table-responsive"><table class="table table-bordered table-sm" style="margin-bottom:0">
				<thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead>
				<tbody>${rows || `<tr><td colspan="${head.length}" class="text-muted">${__("None")}</td></tr>`}</tbody>
			</table></div>`;
	};
	// where the servant serves today, in one line, before the tables
	const now = m.assignments.filter((a) => a.status === "Active" && !a.is_membership);
	const serving = now.length
		? `${__("Serves now")}: ` + now.map((a) => `<b>${esc(__(a.assignment_role))}</b> ${doc_link(a.scope_doctype, a.scope_name, a.scope_title)}`).join(" · ")
		: __("Not serving anywhere now");
	const $w = frm.fields_dict.assignments_html.$wrapper.html(`
		<p style="margin-bottom:4px">${serving}</p>
		${LEVELS.map(table).join("")}
		${m.can_assign ? `<button class="btn btn-sm btn-default ss-add" style="margin-top:12px">${__("Add assignment")}</button>` : ""}`);
	$w.find(".ss-add").on("click", () => add_assignment(frm, m));
	$w.find(".ss-end").on("click", (e) => end_assignment_dialog(frm, $(e.currentTarget).data("name")));
	const by_name = Object.fromEntries(m.assignments.map((a) => [a.name, a]));
	$w.find(".ss-move").on("click", (e) => move_assignment_dialog(frm, by_name[$(e.currentTarget).data("name")]));
}

// the same role somewhere else from today (with the church and service above it); this one ends as Moved
function move_assignment_dialog(frm, a) {
	const member = ["Church Servant", "Service Servant"].includes(a.assignment_role);
	const d = new frappe.ui.Dialog({
		title: __("Move {0} out of {1}", [frm.doc.full_name, a.scope_title || a.scope_name]),
		fields: [
			{ fieldname: "scope_name", fieldtype: "Link", options: a.scope_doctype, label: __("To"), reqd: 1,
			  get_query: () => ({ filters: { name: ["!=", a.scope_name], ...(a.scope_type === "Class" ? { is_active: 1 } : {}) } }),
			  description: member ? __("What he has inside {0} ends too.", [a.scope_title || a.scope_name])
				: __("He stays {0} there, from today.", [__(a.assignment_role)]) },
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason") },
		],
		primary_action_label: __("Move"),
		primary_action(v) {
			frappe.call(SERVANT + "move_assignment", { name: a.name, ...v }).then(() => {
				d.hide();
				frappe.show_alert({ message: __("Moved"), indicator: "green" });
				frm.reload_doc();
			});
		},
	});
	d.show();
}

const STATUS_COLOR = { Active: "green", Scheduled: "blue", Completed: "gray", Moved: "orange", Withdrawn: "red" };

// like ending an enrollment: how it ended and why; it stays in the history
function end_assignment_dialog(frm, name) {
	const d = new frappe.ui.Dialog({
		title: __("End this assignment"),
		fields: [
			{ fieldname: "status", fieldtype: "Select", label: __("Ended as"), reqd: 1,
			  options: ["Completed", "Moved", "Withdrawn"], default: "Completed" },
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason") },
			{ fieldname: "note", fieldtype: "HTML",
			  options: `<p class="text-muted small">${__("It ends now (last day: yesterday). One that started today is removed as a correction.")}</p>` },
		],
		primary_action_label: __("End"),
		primary_action(v) {
			frappe.call(SERVANT + "end_assignment", { name, status: v.status, reason: v.reason }).then(() => {
				d.hide();
				frm.reload_doc();
			});
		},
	});
	d.show();
}

function render_roles(frm, m) {
	const esc = frappe.utils.escape_html;
	let html;
	if (!m.user) {
		html = `<p class="text-muted">${__("No login account yet.")}</p>`;
	} else {
		const pills = (m.roles || []).map((r) => `<span class="indicator-pill blue" style="margin:2px">${esc(__(r))}</span>`).join("");
		html = `<p>${pills || `<span class="text-muted">${__("Roles are visible to administrators only.")}</span>`}</p>
			<p class="text-muted small">${__("Roles and permissions are managed on the user:")}
			<a href="/desk/user/${encodeURIComponent(m.user)}">${esc(m.user)} → ${__("Roles & Permissions")}</a></p>`;
	}
	frm.fields_dict.roles_html.$wrapper.html(html);
}

// church → service → class: a service is offered only in a church he belongs to, a class only in a service
// he belongs to (the server checks the same; see ServantAssignment.check_parent)
function add_assignment(frm, m) {
	const role_scope = m.role_scope;
	const roles = Object.keys(role_scope);
	const target = () => role_scope[d.get_value("assignment_role")];
	const hint = () => "";  // his church and service come with the role
	const d = new frappe.ui.Dialog({
		title: __("Add assignment for {0}", [frm.doc.full_name]),
		fields: [
			{
				fieldname: "assignment_role", fieldtype: "Select", label: __("Role"), reqd: 1,
				options: roles, default: roles[0],
				onchange: () => {
					d.set_df_property("scope_name", "options", target());
					d.set_df_property("scope_name", "label", __({ "Sunday School Class": "Class", "Sunday School Service": "Service",
						Church: "Church", Governorate: "Governorate", Diocese: "Diocese" }[target()]));
					d.set_value("scope_name", "");
					d.fields_dict.hint.$wrapper.html(hint());
				},
			},
			{
				fieldname: "scope_name", fieldtype: "Link", label: __("Where"), reqd: 1, options: role_scope[roles[0]],
				get_query: () => ({ "Sunday School Class": { filters: { is_active: 1 } } }[target()] || {}),
			},
			{ fieldname: "hint", fieldtype: "HTML" },
			{ fieldname: "start_date", fieldtype: "Date", label: __("From"), reqd: 1, default: frappe.datetime.get_today() },
			{ fieldname: "end_date", fieldtype: "Date", label: __("To") },
		],
		primary_action_label: __("Assign"),
		primary_action(values) {
			frappe
				.call(SERVANT + "add_assignment", { servant: frm.doc.name, ...values })
				.then(() => {
					d.hide();
					frappe.show_alert({ message: __("Assigned"), indicator: "green" });
					frm.reload_doc();
				});
		},
	});
	d.fields_dict.assignment_role.df.onchange();
	d.show();
}
