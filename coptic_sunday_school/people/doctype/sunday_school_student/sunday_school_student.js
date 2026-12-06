// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

const STUDENT = "coptic_sunday_school.people.doctype.sunday_school_student.sunday_school_student.";

frappe.ui.form.on("Sunday School Student", {
	// his e-mail / mobile already signs someone in (asked for on 2026-11-10): offer to merge him into that login
	// (one e-mail and password, a profile to choose at sign-in) or to change it, before the server refuses the save
	async validate(frm) {
		const d = frm.doc;
		if (d.merge_into_login) return;
		const [email, mobile] = frm._ss_contact || [];
		if (frm.is_new() ? (d.user || !d.email) : (!d.email && !d.mobile) || (d.email === email && d.mobile === mobile)) return;
		// a new student about to get a login, or a saved one whose e-mail / mobile was just changed
		const { message: m } = await frappe.call({ method: "coptic_sunday_school.accounts.check_contact",
			args: { doctype: d.doctype, email: d.email, mobile: d.mobile, name: frm.is_new() ? null : d.name } });
		if (m && m.split && !(await ss.split_prompt(d.full_name || d.first_name, m.split))) {
			frappe.validated = false;  // taken off the login he shares: asked first
			return;
		}
		if (!m || !m.conflicts.length) return;
		if (await ss.merge_prompt(d.full_name || d.first_name, d.email, m)) {
			frm.doc.merge_into_login = 1;  // the server links him to that login (accounts.login_for)
		} else {
			frappe.validated = false;
			frm.scroll_to_field(m.conflicts.some((c) => c.by.includes("email")) ? "email" : "mobile");
		}
	},
	refresh(frm) {
		frm._ss_contact = [frm.doc.email, frm.doc.mobile];  // as saved: an edit to either is checked on save (validate)
		frm.fields_dict.enrollments_html.$wrapper.empty();
		if (frm.fields_dict.places_html) frm.fields_dict.places_html.$wrapper.empty();
		if (frm.is_new()) return;
		frappe.call(STUDENT + "get_enrollments", { name: frm.doc.name }).then(({ message: m }) => {
			if (!m) return;
			render_enrollments(frm, m);
			render_places(frm, m);
		});
		ss.show_competitions(frm);
		frappe.call(STUDENT + "get_activity", { name: frm.doc.name }).then(({ message: m }) =>
			ss.show_activity(frm, m, __("Meetings over the last year, on his service's meeting days")));
		frappe
			.call(STUDENT + "get_profile_summary", {
				name: frm.doc.name,
			})
			.then(({ message: m }) => {
				if (!m) return;
				const stats = [];
				// his points in each class, apart: current classes, then the ones he left; each opens that class's entries
				for (const p of m.points) {
					stats.push({ label: __(p.current ? "Points in {0}: {1}" : "Points in {0} (earlier): {1}",
						[`<bdi style="padding:0 3px">${frappe.utils.escape_html(p.class_title)}</bdi>`, p.points]),
						color: p.current ? (p.points > 0 ? "blue" : "gray") : "gray",
						open: () => frappe.set_route("List", "Points Transaction", { student: frm.doc.name, class: p.class }) });
				}
				if (m.class_points !== null) {
					// his class's own score; opens that class's entries
					stats.push({ label: __("Class points: {0}", [m.class_points]), color: m.class_points > 0 ? "blue" : "gray",
						open: () => frappe.set_route("List", "Class Points", { class: m.class }) });
				}
				if (m.recorded) {
					stats.push({ label: __("Attendance (12 weeks): {0}/{1}", [m.attended, m.recorded]),
						color: m.attended / m.recorded >= 0.75 ? "green" : "orange" });
				}
				ss.show_stats(frm, stats);
			});
	},
});

// The Enrollments tab, like a servant's assignments: one table per level, top-down (churches, services,
// classes); each row shows the place and the places above it. Stored as Student Enrollment (written here only);
// the profile's Church / Service / Class lists follow.
const LEVELS = [
	{ label: "Churches", level: "Church", cols: [["Church", "church_title"]] },
	{ label: "Services", level: "Service", cols: [["Service", "service_title"], ["Church", "church_title"]] },
	{ label: "Classes", level: "Class", cols: [["Class", "class_title"], ["Service", "service_title"], ["Church", "church_title"]] },
];
// one color per church (theme-aware: Frappe redefines these for the dark desk), in the order of his churches
const CHURCH_COLORS = ["blue", "green", "purple", "orange", "pink", "cyan", "yellow", "red"];
const STATUS_COLOR = { Active: "green", Promoted: "blue", Transferred: "orange", Completed: "gray", Withdrawn: "red" };
const LEVEL_DOCTYPE = { Church: "Church", Service: "Sunday School Service", Class: "Sunday School Class" };
const TITLE_DOCTYPE = { class_title: ["Sunday School Class", "class"], service_title: ["Sunday School Service", "service"],
	church_title: ["Church", "church"] };
// a record's name as a link to its form (every record shown in the system links to its page)
const doc_link = (doctype, name, text, new_tab) => name
	? `<a href="/desk/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}"${new_tab ? ' target="_blank" rel="noopener"' : ""}>${frappe.utils.escape_html(text || name)}</a>`
	: frappe.utils.escape_html(text || "");

function render_enrollments(frm, m) {
	const esc = frappe.utils.escape_html;
	const date = (d) => (d ? frappe.datetime.str_to_user(d) : "");
	// only where he is now; the ended ones (promoted, completed, transferred…) are in the activity below
	const active = m.enrollments.filter((e) => e.status === "Active");
	const churches = [...new Set(active.map((e) => e.church_title || e.church || ""))].sort((a, b) => a.localeCompare(b));
	const color = (e) => CHURCH_COLORS[churches.indexOf(e.church_title || e.church || "") % CHURCH_COLORS.length];
	const key = (e) => [e.church_title || e.church || "", e.service_title || e.service || "", e.class_title || e.class || ""];
	const table = (level) => {
		// grouped by church, then service: a stripe in the church's color, a line where the church or service changes
		const list = active.filter((e) => e.level === level.level).sort((a, b) => {
			const [x, y] = [key(a), key(b)];
			return x[0].localeCompare(y[0]) || x[1].localeCompare(y[1]) || x[2].localeCompare(y[2]);
		});
		const sep = (e, i) => !i ? "" : key(e)[0] !== key(list[i - 1])[0] ? "ss-sep-church" : key(e)[1] !== key(list[i - 1])[1] ? "ss-sep-service" : "";
		const points = level.level === "Class";  // his points in that class (on its latest row)
		const head = [...level.cols.map(([l]) => __(l)), __("From"), __("To"), __("Status"), ...(points ? [__("Points")] : []), __("Reason"), ""];
		const rows = list.map((e, n) => `<tr class="ss-church ${sep(e, n)}" style="--ss-c:var(--text-on-${color(e)});--ss-bg:var(--bg-${color(e)})">
			${level.cols.map(([, f], i) => `<td${f === "church_title" ? ' class="ss-church-name"' : ""}>${i ? "" : "<b>"}${doc_link(TITLE_DOCTYPE[f][0], e[TITLE_DOCTYPE[f][1]], e[f])}${i ? "" : "</b>"}</td>`).join("")}
			<td>${date(e.start_date)}</td><td>${date(e.end_date)}</td>
			<td><a href="/desk/student-enrollment/${encodeURIComponent(e.name)}" title="${__("Open the enrollment")}"><span class="indicator-pill ${STATUS_COLOR[e.status] || "gray"}">${__(e.status || "")}</span></a></td>
			${points ? `<td>${e.points === undefined ? "" : `<a href="/desk/points-transaction?student=${encodeURIComponent(frm.doc.name)}&class=${encodeURIComponent(e.class)}">${e.points}</a>`}</td>` : ""}
			<td class="text-muted small">${esc(e.end_reason || "")}</td>
			<td style="white-space:nowrap">${e.can_move ? `<button class="btn btn-xs btn-default ss-move" data-name="${esc(e.name)}">${__("Move")}</button> ` : ""}${
				e.can_end ? `<button class="btn btn-xs btn-default ss-end" data-name="${esc(e.name)}">${__("End")}</button>` : ""}</td>
		</tr>`).join("");
		return `<h6 style="margin:16px 0 6px">${__(level.label)}</h6>
			<div class="table-responsive"><table class="table table-bordered table-sm" style="margin-bottom:0">
				<thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead>
				<tbody>${rows || `<tr><td colspan="${head.length}" class="text-muted">${__("None")}</td></tr>`}</tbody>
			</table></div>`;
	};
	// where he is today, in one line, before the tables
	const now = active.filter((e) => e.level === "Class");
	const line = now.length
		? `${__("In class now")}: ` + now.map((e) => `<b>${doc_link("Sunday School Class", e.class, e.class_title)}</b> (${doc_link("Sunday School Service", e.service, e.service_title)})`).join(" · ")
		: __("Not in any class now");
	if (!$("#ss-church-style").length) {
		$("head").append(`<style id="ss-church-style">
			tr.ss-church > td:first-child { border-inline-start: 4px solid var(--ss-c); }
			tr.ss-church > td.ss-church-name { background: var(--ss-bg); }
			tr.ss-church > td.ss-church-name a { color: var(--ss-c); font-weight: 600; }
			tr.ss-sep-service > td { border-top: 2px solid var(--text-muted); }
			tr.ss-sep-church > td { border-top: 3px solid var(--ss-c); }
		</style>`);
	}
	const $w = frm.fields_dict.enrollments_html.$wrapper.html(`
		<p style="margin-bottom:4px">${line}</p>
		${LEVELS.map(table).join("")}
		${m.can_add ? `<button class="btn btn-sm btn-default ss-add" style="margin-top:12px">${__("Add enrollment")}</button>` : ""}`);
	const by_name = Object.fromEntries(m.enrollments.map((e) => [e.name, e]));
	$w.find(".ss-move").on("click", (e) => move_dialog(frm, by_name[$(e.currentTarget).data("name")]));
	$w.find(".ss-add").on("click", () => add_enrollment(frm, m));
	$w.find(".ss-end").on("click", (e) => end_dialog(frm, by_name[$(e.currentTarget).data("name")]));
}

function move_dialog(frm, e) {
	if (e.level !== "Class") return move_place_dialog(frm, e);
	const d = new frappe.ui.Dialog({
		title: __("Move {0} out of {1}", [frm.doc.full_name, e.class_title || e.class]),
		fields: [
			{ fieldname: "new_class", fieldtype: "Link", options: "Sunday School Class", label: __("New class"), reqd: 1,
			  get_query: () => ({ filters: { is_active: 1, name: ["!=", e.class] } }) },
			{ fieldname: "date", fieldtype: "Date", label: __("From"), reqd: 1, default: frappe.datetime.get_today() },
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"),
			  description: __("A higher grade ends the old class as Promoted, otherwise as Transferred. He joins the new class's service and church too if he isn't in them.") },
		],
		primary_action_label: __("Move"),
		primary_action(v) {
			frappe.call(STUDENT + "move_enrollment", { enrollment: e.name, ...v }).then(() => {
				d.hide();
				frappe.show_alert({ message: __("Moved"), indicator: "green" });
				frm.reload_doc();
			});
		},
	});
	d.show();
}

// out of a church / service into another from today; what he had inside the old one ends too
function move_place_dialog(frm, e) {
	const title = e.level === "Church" ? e.church_title : e.service_title;
	const d = new frappe.ui.Dialog({
		title: __("Move {0} out of {1}", [frm.doc.full_name, title]),
		fields: [
			{ fieldname: "node", fieldtype: "Link", options: LEVEL_DOCTYPE[e.level], label: __("To"), reqd: 1,
			  get_query: () => ({ filters: { name: ["!=", e.level === "Church" ? e.church : e.service] } }),
			  description: e.level === "Church" ? __("His services and classes in this church end too.") : __("His class in this service ends too.") },
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason") },
		],
		primary_action_label: __("Move"),
		primary_action(v) {
			frappe.call(STUDENT + "move_place", { enrollment: e.name, ...v }).then(() => {
				d.hide();
				frappe.show_alert({ message: __("Moved"), indicator: "green" });
				frm.reload_doc();
			});
		},
	});
	d.show();
}

// church → service → class: a service is offered only in a church he belongs to, a class only in a service
// he belongs to and has no class in yet (the server checks the same; see StudentEnrollment.check_parent)
function add_enrollment(frm, m) {
	const busy = m.enrollments.filter((e) => e.status === "Active" && e.level === "Class").map((e) => e.service);
	const free = m.in_services.filter((s) => !busy.includes(s));
	const level = () => d.get_value("level");
	const hint = () => {
		const l = level();
		const empty = (l === "Class" && !free.length) || (l === "Service" && !m.in_churches.length);
		return empty ? `<p class="text-warning small">${l === "Class"
			? (m.in_services.length ? __("He already has a class in each of his services: use Move there, or add another service first.")
				: __("He isn't in any service yet: add the service first."))
			: __("He isn't in any church yet: add the church first.")}</p>` : "";
	};
	const d = new frappe.ui.Dialog({
		title: __("Add enrollment for {0}", [frm.doc.full_name]),
		fields: [
			{
				fieldname: "level", fieldtype: "Select", label: __("Level"), reqd: 1, default: "Church",
				options: LEVELS.map((l) => ({ value: l.level, label: __(l.level) })),
				onchange: () => {
					d.set_df_property("node", "options", LEVEL_DOCTYPE[level()]);
					d.set_df_property("node", "label", __(level()));
					d.set_value("node", "");
					d.fields_dict.hint.$wrapper.html(hint());
				},
			},
			{
				fieldname: "node", fieldtype: "Link", label: __("Church"), reqd: 1, options: "Church",
				get_query: () => ({
					Class: { filters: { is_active: 1, service: ["in", free.length ? free : [""]] } },
					Service: { filters: { church: ["in", m.in_churches.length ? m.in_churches : [""]] } },
					Church: { filters: { name: ["not in", m.in_churches.length ? m.in_churches : [""]] } },
				}[level()]),
			},
			{ fieldname: "hint", fieldtype: "HTML" },
			{ fieldname: "start_date", fieldtype: "Date", label: __("From"), reqd: 1, default: frappe.datetime.get_today() },
		],
		primary_action_label: __("Enroll"),
		primary_action(v) {
			frappe.call(STUDENT + "add_enrollment", { name: frm.doc.name, ...v }).then(() => {
				d.hide();
				frappe.show_alert({ message: __("Enrolled"), indicator: "green" });
				frm.reload_doc();
			});
		},
	});
	d.fields_dict.level.df.onchange();
	d.show();
}

// like ending a servant's assignment: how it ended and why; it stays in the history
function end_dialog(frm, e) {
	const inside = { Church: __("His services and classes in this church end too."), Service: __("His class in this service ends too.") }[e.level];
	const d = new frappe.ui.Dialog({
		title: __("End this enrollment"),
		fields: [
			{ fieldname: "status", fieldtype: "Select", label: __("Ended as"), reqd: 1,
			  options: ["Completed", "Transferred", "Withdrawn"], default: "Completed" },
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason") },
			{ fieldname: "note", fieldtype: "HTML",
			  options: `<p class="text-muted small">${__("It ends now (last day: yesterday). One that started today is removed as a correction.")}${inside ? " " + inside : ""}</p>` },
		],
		primary_action_label: __("End"),
		primary_action(v) {
			frappe.call(STUDENT + "end_enrollment", { enrollment: e.name, status: v.status, reason: v.reason }).then(() => {
				d.hide();
				frm.reload_doc();
			});
		},
	});
	d.show();
}

// Under his name: his church, service and class now (his active enrollments), read only; Edit opens the Enrollments
// tab, where they are changed
function render_places(frm, m) {
	const field = frm.fields_dict.places_html;
	if (!field) return;
	const active = m.enrollments.filter((r) => r.status === "Active");
	const places = (doctype, key, title_key, rows) => {
		const seen = new Set();
		return rows.filter((r) => r[key] && !seen.has(r[key]) && seen.add(r[key]))
			.map((r) => doc_link(doctype, r[key], r[title_key], frm.is_dirty())).join("، ") || "—";
	};
	const cols = [
		[__("Church"), places("Church", "church", "church_title", active)],
		[__("Service"), places("Sunday School Service", "service", "service_title", active.filter((r) => r.level !== "Church"))],
		[__("Class"), places("Sunday School Class", "class", "class_title", active.filter((r) => r.level === "Class"))],
	];
	field.$wrapper.html(`<div class="ss-places">
		${cols.map(([label, value]) => `<div class="ss-place"><label class="control-label">${label}</label>
			<div class="like-disabled-input ss-place-value">${value}</div></div>`).join("")}
		<button class="btn btn-default btn-sm ss-places-edit">${__("Edit")}</button></div>`);
	field.$wrapper.find(".ss-places-edit").on("click", () => {
		const tab = (frm.layout.tabs || []).find((t) => t.df.fieldname === "tab_enrollments");
		if (tab) tab.set_active();
		else frm.scroll_to_field("enrollments_html");
		window.scrollTo({ top: 0, behavior: "smooth" });
	});
}
