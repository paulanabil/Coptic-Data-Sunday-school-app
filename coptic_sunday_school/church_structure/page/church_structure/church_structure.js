// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// Structure: churches → services → classes, one level per screen (structure.py). Tap a row to go down a level
// (a class has its own screen: counts, settings, meeting days, its servants and roles, competitions); the pencil or + opens a sheet that adds or edits it, with the service's
// meeting days as day/time rows. Each church and service shows who leads it (+ to give the role) and everyone
// who serves or studies there (the People page); a service also has its competitions. The top level has the
// academic years, grades, governorates and dioceses, and the administrator's settings.
// Route: /desk/church-structure/<church>/<service>/<class>.
const ST = "coptic_sunday_school.structure.";
const WEEKDAYS = ["Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];
const hm = (t) => (t ? ss.moment(t, "HH:mm:ss").format("h:mm A") : "");
const count = (n, one, many) => (n === 1 ? one : __(many, [n]));
const day_text = (d) => `${__(d.weekday)} ${[hm(d.start_time), hm(d.end_time)].filter(Boolean).join("–")}`.trim();

frappe.pages["church-structure"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Structure"), single_column: true });
	wrapper.tree = new Structure(page);
};
frappe.pages["church-structure"].on_page_show = (wrapper) => wrapper.tree && wrapper.tree.route();

class Structure {
	constructor(page) {
		this.page = page;
		this.$root = $(`<div class="ss-hub">
			<div class="ss-note ss-crumbs" style="margin-top:12px"></div>
			<div class="ss-level"></div>
			<md-fab class="ss-fab" style="display:none" aria-label="${__("Add")}">${ss.icons.plus.replace("<svg", '<svg slot="icon"')}</md-fab>
		</div>`).appendTo(page.body);
		this.$level = ss.guard_links(this.$root.find(".ss-level"));
		this.$root.find(".ss-crumbs").on("click", "a[data-route]", (e) => {
			e.preventDefault();
			frappe.set_route(...JSON.parse($(e.currentTarget).attr("data-route")));
		});
		this.$fab = this.$root.find(".ss-fab").on("click", () => this.fab && this.fab());
		// a row goes down a level; its pencil edits it
		this.$level.on("click", ".ss-tab", (e) => {  // a service's tabs: its page, and the approval list
			this.tab = $(e.currentTarget).attr("data-tab");
			this.load();
		});
		this.$level.on("click", ".ss-decide", (e) => {  // a servant from another service asked for: yes or no
			e.stopPropagation();
			const $b = $(e.currentTarget), approve = +$b.attr("data-approve");
			ss.call("coptic_sunday_school.join_requests.decide", { name: $b.attr("data-name"), approve }, { btn: $b[0] })
				.then(() => { frappe.show_alert({ message: approve ? __("Approved") : __("Rejected"), indicator: approve ? "green" : "orange" }); this.load(); });
		});
		this.$level.on("click", ".ss-edit", (e) => {
			e.stopPropagation();
			const $b = $(e.currentTarget);
			this.edit($b.attr("data-doctype"), $b.attr("data-name"));
		});
		this.$level.on("click", ".ss-add", (e) => {
			const doctype = $(e.currentTarget).attr("data-doctype");
			doctype === "Meeting Day" ? this.add_day() : doctype === "Class Competition" ? this.competition() : doctype === "leader" ? this.add_leader()
				: doctype === "class-servant" ? ss.add_servant_sheet(this.klass, this.m.class.title, { roles: this.m.servants.roles, can_create: this.m.servants.can_create, done: () => this.load() })
				: this.edit(doctype);
		});
		this.$level.on("click", ".ss-md-edit", (e) => {
			e.stopPropagation();
			this.add_day(+$(e.currentTarget).attr("data-i"));
		});
		this.$level.on("click", ".ss-md-del", (e) => {
			e.stopPropagation();
			const days = this.m.service.days, i = +$(e.currentTarget).attr("data-i");
			frappe.confirm(__("Remove {0} from the meeting days?", [ss.esc(day_text(days[i]))]),
				() => this.save_days(days.filter((x, j) => j !== i)));
		});
		this.$level.on("click", ".ss-set-role", (e) => {  // a class's servant ↔ its supervisor
			e.stopPropagation();
			const $b = $(e.currentTarget), servant = $b.attr("data-servant"), role = $b.attr("data-role");
			const p = this.m.servants.servants.find((x) => x.servant === servant);
			frappe.confirm(__("Make {0} {1} of {2}?", [ss.esc(p.full_name), ss.esc(__(role)), ss.esc(this.m.class.title)]),
				() => ss.call("coptic_sunday_school.hub.set_servant_role", { klass: this.klass, servant, role }, { freeze: true })
					.then(() => { frappe.show_alert({ message: __("Saved"), indicator: "green" }); this.load(); }));
		});
		this.$level.on("click", ".ss-set-level-role", (e) => {  // church servant ↔ church admin, service servant ↔ supervisor
			e.stopPropagation();
			const $b = $(e.currentTarget), servant = $b.attr("data-servant"), role = $b.attr("data-role");
			const sv = this.m.servants, p = sv.leaders.find((x) => x.servant === servant) || sv.members.find((x) => x.servant === servant);
			const level = this.service ? "Service" : "Church", node = this.service || this.church;
			const place = this.service ? this.m.service.title : this.m.church.title;
			frappe.confirm(__("Make {0} {1} of {2}?", [ss.esc(p.full_name), ss.esc(__(role)), ss.esc(place)]),
				() => ss.call(ST + "set_level_role", { level, node, servant, role }, { freeze: true })
					.then(() => { frappe.show_alert({ message: __("Saved"), indicator: "green" }); this.load(); }));
		});
		this.$level.on("click", ".ss-move-role", (e) => {  // the same role in another church / service, from today
			e.stopPropagation();
			const l = this.m.servants.leaders.find((x) => x.assignment === $(e.currentTarget).attr("data-a"));
			const doctype = this.service ? "Sunday School Service" : "Church", here = this.service || this.church;
			ss.sheet({
				title: __("Move {0} from {1}", [l.full_name, this.service ? this.m.service.title : this.m.church.title]),
				fields: [{ fieldname: "to", fieldtype: "Link", options: doctype, label: __("To"), reqd: 1,
					get_query: () => ({ filters: { name: ["!=", here] } }),
					description: __("He stays {0} there, from today.", [__(l.role)]) }],
				primary_label: __("Move"),
				primary: (v, sd) => ss.call("coptic_sunday_school.people.doctype.sunday_school_servant.sunday_school_servant.move_assignment",
					{ name: l.assignment, scope_name: v.to }, { btn: sd.get_primary_btn() })
					.then(() => { sd.hide(); frappe.show_alert({ message: __("Moved"), indicator: "green" }); this.load(); }),
			});
		});
		this.$level.on("click", ".ss-end-role", (e) => {
			e.stopPropagation();
			const l = this.m.servants.leaders.find((x) => x.assignment === $(e.currentTarget).attr("data-a"));
			frappe.confirm(__("End {0} as {1}?", [ss.esc(l.full_name), ss.esc(__(l.role))]),
				() => ss.call(ST + "end_level_servant", { assignment: l.assignment }, { freeze: true }).then(() => this.load()));
		});
		this.$level.on("click", ".ss-row[data-key]", (e) => {
			const [kind, name] = $(e.currentTarget).attr("data-key").split("|");
			if (kind === "church") frappe.set_route("church-structure", name);
			else if (kind === "service") frappe.set_route("church-structure", this.church, name);
			else if (kind === "class") frappe.set_route("church-structure", this.church, this.service, name);
			else if (kind === "hub") frappe.set_route("my-class", name);
			else if (kind === "class-servant") {
				const sv = this.m.servants, p = sv.servants.find((x) => x.servant === name);
				ss.servant_sheet(name, { klass: this.klass, roles: sv.can_set_role && p && p.above !== false ? sv.roles : [], can_end: p && p.can_end, done: () => this.load() });
			} else if (kind === "member") {
				ss.servant_sheet(name, { done: () => this.load() });
			} else if (kind === "leader") {
				const l = this.m.servants.leaders.find((x) => x.assignment === name);
				ss.servant_sheet(l.servant, { done: () => this.load() });
			} else if (kind === "people") {
				const [, type, place, label] = $(e.currentTarget).attr("data-key").split("|");
				frappe.route_options = { place_type: place.split(":")[0], place: place.split(":")[1], label, kind: type };
				frappe.set_route("people");
			} else if (kind === "Class Competition") this.competition(name);
			else this.edit(kind, name);
		});
	}

	route() {
		const [, church, service, klass] = frappe.get_route();
		this.church = church || null;
		this.service = service || null;
		this.klass = klass || null;
		this.tab = window.ss_show_approvals ? "approvals" : "main";  // the bell opens a service on its approval list
		window.ss_show_approvals = false;
		const open = ss.open_next;  // a record to show in its sheet once the level is in (ss_ui.js open_on_structure)
		ss.open_next = null;
		this.load(ss.take_new(), open);
	}

	// a competition in its sheet (its service's classes come with the service's level), anything else in the edit sheet
	open_record(doctype, name) {
		if (doctype === "Class Competition" && this.service && !this.klass) return this.competition(name);
		this.edit(doctype, name);
	}

	refresh() {
		this.load();
	}

	// want: a doctype to add (from a "+ Add" elsewhere); its sheet opens when this level is where it goes
	load(want, open) {
		const key = `${this.church}|${this.service}|${this.klass}`;
		this.key = key;
		ss.call(ST + "get_level", { church: this.church, service: this.service, class_name: this.klass }).then((m) => {
			if (key !== this.key) return;
			this.m = m;
			this.klass ? this.render_class(m) : this.service ? this.render_service(m) : this.church ? this.render_church(m) : this.render_root(m);
			if (open) this.open_record(...open.split("|"));
			if (!want) return;
			const level = { "Sunday School Service": "church", "Sunday School Class": "service", "Class Competition": "service" }[want];
			if (want === "Class Competition" && this.service) this.competition();
			else if (!level || this[level]) this.edit(want);
			else frappe.show_alert({ message: __("Open the {0} it belongs to, then tap +", [__(level === "church" ? "church" : "service")]) }, 8);
		});
	}

	crumbs(parts) {
		this.$root.find(".ss-crumbs").toggle(parts.length > 1).html(parts.map(([label, route]) => route
			? `<a href="#" data-route="${ss.esc(JSON.stringify(route))}">${ss.esc(label)}</a>` : `<b>${ss.esc(label)}</b>`).join(" › "));
	}

	edit_btn(doctype, name) {
		return `<md-filled-tonal-button type="button" class="ss-edit sm" data-doctype="${ss.esc(doctype)}" data-name="${ss.esc(name)}" title="${__("Edit")}">✎</md-filled-tonal-button>`;
	}

	section(title, doctype, can, rows, empty) {
		return `<div class="ss-section-title">${ss.esc(title)}${can ? `<md-filled-tonal-button type="button" class="ss-add sm" data-doctype="${ss.esc(doctype)}">+ ${__("Add")}</md-filled-tonal-button>` : ""}</div>
			<div class="ss-rows">${rows || ss.empty(empty)}</div>`;
	}

	inactive(x) {
		return x.is_active ? "" : ` <span class="ss-badge">${__("Inactive")}</span>`;
	}

	// who leads this church or service (tap: his sheet; ✕ ends the role), and everyone there on the People page
	leaders(m, level, node, title) {
		const sv = m.servants;
		const [leader, member] = level === "church" ? ["Church Admin", "Church Servant"] : ["Service Supervisor", "Service Servant"];
		const switch_btn = (servant, role, label, above) => sv.can_set_role && above !== false ? `<md-filled-tonal-button type="button" class="ss-set-level-role sm"
			data-servant="${ss.esc(servant)}" data-role="${role}">${label}</md-filled-tonal-button>` : "";
		const rows = sv.leaders.map((l) => ss.row({
			key: `leader|${l.assignment}`, image: l.image, name: l.full_name,
			title: ss.link("Sunday School Servant", l.servant, l.full_name), sub: ss.esc(__(l.role)),
			end: `${l.role === leader ? switch_btn(l.servant, member, level === "church" ? __("Make church servant") : __("Make service servant"), l.above) : ""}
				${l.mobile ? `${ss.tel_button(l.mobile)}` : ""}
				${l.can_end ? `<md-filled-tonal-button type="button" class="ss-move-role sm" data-a="${ss.esc(l.assignment)}">${__("Move")}</md-filled-tonal-button>` : ""}
				${l.can_end && !sv.can_set_role ? `<md-filled-tonal-button type="button" class="ss-end-role sm" data-a="${ss.esc(l.assignment)}">✕</md-filled-tonal-button>` : ""}`,
		})).join("");
		// everyone else who belongs here, each with the button that makes him its leader
		const members = sv.members.map((p) => ss.row({
			key: `member|${p.servant}`, image: p.image, name: p.full_name,
			title: ss.link("Sunday School Servant", p.servant, p.full_name), sub: ss.esc(__(member)),
			end: `${switch_btn(p.servant, leader, level === "church" ? __("Make church admin") : __("Make service supervisor"), p.above)}
				${p.mobile ? ss.tel_button(p.mobile) : ""} <span class="ss-note">›</span>`,
		})).join("");
		const place = `${level}:${node}`;
		const people = ss.row({ key: `people|Servants|${place}|${title}`, title: `🙋 ${__("All servants")}`, sub: count(sv.count, __("1 servant"), "{0} servants"), end: "›" })
			+ ss.row({ key: `people|Students|${place}|${title}`, title: `🧒 ${__("All students")}`, end: "›" });
		return this.section(level === "church" ? __("Church admins") : __("Service supervisors"), "leader", sv.roles.length > 0, rows,
			level === "church" ? __("No church admin yet.") : __("No service supervisor yet."))
			+ (members ? `<details style="margin-top:12px"${sv.members.length <= 15 ? " open" : ""}><summary class="ss-section-title">${level === "church"
				? __("Church servants ({0})", [sv.members.length]) : __("Service servants ({0})", [sv.members.length])}</summary>
				<div class="ss-rows">${members}</div></details>` : "")
			+ `<div class="ss-rows" style="margin-top:8px">${people}</div>`;
	}

	add_leader() {
		const level = this.service ? "Service" : "Church", node = this.service || this.church;
		const roles = this.m.servants.roles;
		const d = ss.sheet({
			title: level === "Service" ? __("A role in this service") : __("A role in this church"),
			fields: [
				{ fieldname: "role", fieldtype: "Chips", label: __("Role"), reqd: 1, default: roles[0], options: roles.map((r) => ({ value: r, label: __(r) })) },
				{ fieldname: "find", fieldtype: "HTML" },
			],
		});
		ss.finder(d.fields_dict.find.$wrapper, {
			placeholder: __("Search servants by name or mobile"), button: __("Give"),
			search: (txt) => ss.call("coptic_sunday_school.directory.search", { kind: "Servants", txt })
				.then((r) => r.people.map((p) => ({ ...p, doctype: "Sunday School Servant" }))),
			on_pick: (p) => ss.call(ST + "add_level_servant", { level, node, servant: p.name, role: d.chips.role.get() || roles[0] }, { freeze: true })
				.then(() => { d.hide(); frappe.show_alert({ message: __("Saved"), indicator: "green" }); this.load(); }),
		});
	}

	set_fab(fn) {
		this.fab = fn;
		this.$fab.toggle(!!fn);
	}

	render_root(m) {
		this.page.set_title(__("Structure"));
		this.crumbs([]);
		const churches = m.churches.map((c) => ss.row({
			key: `church|${c.name}`, title: ss.link("Church", c.name, c.church_name) + this.inactive(c),
			sub: [c.city, count(c.services, __("1 service"), "{0} services")].filter(Boolean).map(ss.esc).join(" · "),
			end: `${m.can.church ? this.edit_btn("Church", c.name) : ""} <span class="ss-note">›</span>`,
		})).join("");
		const years = m.years.map((y) => ss.row({
			key: `SS Academic Year|${y.name}`, title: ss.link("SS Academic Year", y.name, y.year_name),
			sub: `${ss.date(y.start_date)} – ${ss.date(y.end_date)}`,
			end: (y.is_current ? `<span class="ss-badge green">${__("Current")}</span> ` : "") + (m.can.year ? this.edit_btn("SS Academic Year", y.name) : ""),
		})).join("");
		const govs = m.governorates.map((g) => ss.row({
			key: `Governorate|${g.name}`, title: ss.link("Governorate", g.name, g.governorate_name) + this.inactive(g),
			sub: ss.esc(g.diocese || ""),
		})).join("");
		const dioceses = m.dioceses.map((d) => ss.row({
			key: `Diocese|${d.name}`, title: ss.link("Diocese", d.name, d.diocese_name) + this.inactive(d),
		})).join("");
		const grades = m.grades.map((g) => ss.row({
			key: `Grade|${g.name}`, title: ss.link("Grade", g.name, g.grade_name_ar || g.name),
			sub: ss.esc([g.stage, g.grade_name_en].filter(Boolean).join(" · ")), end: `<span class="ss-note">${g.sequence || ""}</span>`,
		})).join("");
		const admin = [["⚙️", __("Settings: who may do what, edit windows, points"), "/desk/sunday-school-settings"],
			["👤", __("Users and logins"), "/desk/user"], ["📜", __("Change log"), "/desk/ss-audit-log"],
			["📱", __("Phones signed in"), "/desk/ss-device"], ["🧰", __("Phone app tools"), "/desk/ss-mobile-tool"],
			["📥", __("Import data"), "/desk/data-import"]].map(([icon, title, href]) => ss.row({ title: `<a href="${href}">${icon} ${ss.esc(title)}</a>`, end: "›" })).join("");
		this.$level.html(this.section(__("Churches"), "Church", m.can.church, churches, __("No churches yet."))
			+ (years || m.can.year ? this.section(__("Academic years"), "SS Academic Year", m.can.year, years, __("No academic years yet.")) : "")
			+ (m.can.governorate ? this.section(__("Governorates"), "Governorate", true, govs, __("None")) : "")
			+ (m.can.diocese ? this.section(__("Dioceses"), "Diocese", true, dioceses, __("None")) : "")
			+ (grades || m.can.grade ? `<details${m.can.grade ? "" : ""}><summary class="ss-section-title">${__("Grades ({0})", [m.grades.length])}</summary>`
				+ this.section("", "Grade", m.can.grade, grades, __("No grades yet.")) + "</details>" : "")
			+ (m.is_admin ? `<div class="ss-section-title">${__("Administration")}</div><div class="ss-rows ss-admin">${admin}</div>` : ""));
		this.$level.find(".ss-admin").on("click", ".ss-row", (e) => { if (!$(e.target).closest("a").length) $(e.currentTarget).find("a")[0].click(); });
		this.set_fab(m.can.church ? () => this.edit("Church") : null);
	}

	render_church(m) {
		const c = m.church;
		this.page.set_title(c.title);
		this.crumbs([[__("Churches"), ["church-structure"]], [c.title]]);
		const services = m.services.map((s) => ss.row({
			key: `service|${s.name}`, title: ss.link("Sunday School Service", s.name, s.service_name) + this.inactive(s),
			sub: `<div class="ss-pills">${s.days.map((d) => `<span class="indicator-pill gray">${ss.esc(day_text(d))}</span>`).join("")
				|| `<span class="ss-note warn" style="margin:0">${__("No meeting days")}</span>`}</div>${count(s.classes, __("1 class"), "{0} classes")}`,
			end: `${m.can.service ? this.edit_btn("Sunday School Service", s.name) : ""} <span class="ss-note">›</span>`,
		})).join("");
		this.$level.html(`<div class="ss-head" style="cursor:default">
				<div style="flex:1;min-width:0"><div class="ss-head-title">${ss.link("Church", c.name, c.title)}${this.inactive(c)}</div>
				<div class="ss-head-sub">${ss.link("Governorate", c.governorate, c.governorate_title)}</div></div>
				${m.can.church ? this.edit_btn("Church", c.name) : ""}</div>`
			+ this.section(__("Services"), "Sunday School Service", m.can.service, services, __("No services yet."))
			+ this.leaders(m, "church", c.name, c.title));
		this.set_fab(m.can.service ? () => this.edit("Sunday School Service") : null);
	}

	render_service(m) {
		const s = m.service;
		this.page.set_title(s.title);
		this.crumbs([[__("Churches"), ["church-structure"]], [s.church_title, ["church-structure", s.church]], [s.title]]);
		const classes = m.classes.map((c) => ss.row({
			key: `class|${c.name}`, title: ss.link("Sunday School Class", c.name, c.class_name) + this.inactive(c),
			sub: [c.grade, c.academic_year, `${count(c.students, __("1 student"), "{0} students")} · ${count(c.servants, __("1 servant"), "{0} servants")}`].filter(Boolean).map(ss.esc).join(" · "),
			end: `${m.can.class ? this.edit_btn("Sunday School Class", c.name) : ""} <span class="ss-note">›</span>`,
		})).join("");
		const color = { Active: "green", Upcoming: "blue", Completed: "" };
		const comps = m.competitions.map((c) => ss.row({
			key: `Class Competition|${c.name}`, title: ss.link("Class Competition", c.name, c.title),
			sub: ss.esc(`${__(c.metric)} · ${ss.date(c.start_date)} – ${ss.date(c.end_date)}`),
			end: `<span class="ss-badge ${color[c.status] || ""}">${__(c.status)}</span>`,
		})).join("");
		const meeting_days = s.days.map((d, i) => ss.row({
			static: true, title: ss.esc(day_text(d)),
			end: m.can.service ? `<md-filled-tonal-button type="button" class="ss-md-edit sm" data-i="${i}" aria-label="${__("Edit")}">✎</md-filled-tonal-button>
				<md-filled-tonal-button type="button" class="ss-md-del sm" data-i="${i}" aria-label="${__("Remove")}">✕</md-filled-tonal-button>` : "",
		})).join("");
		if (this.tab === "approvals" && m.approvals !== null) return this.render_approvals(m);
		this.$level.html(this.tabs(m) + `<div class="ss-head" style="cursor:default">
				<div style="flex:1;min-width:0"><div class="ss-head-title">${ss.link("Sunday School Service", s.name, s.title)}${this.inactive(s)}</div>
				<div class="ss-pills">${s.days.map((d) => `<span class="indicator-pill gray">${ss.esc(day_text(d))}</span>`).join("")
					|| `<span class="ss-note warn" style="margin:0">${__("No meeting days: attendance can't be taken yet.")}</span>`}</div></div>
				${m.can.service ? this.edit_btn("Sunday School Service", s.name) : ""}</div>`
			+ this.section(__("Meeting days"), "Meeting Day", m.can.service, meeting_days, __("No meeting days: attendance can't be taken yet."))
			+ this.section(__("Classes"), "Sunday School Class", m.can.class, classes, __("No classes yet."))
			+ this.section(__("Competitions"), "Class Competition", m.can.competition, comps, __("No competitions yet."))
			+ this.leaders(m, "service", s.name, s.title));
		this.set_fab(m.can.class ? () => this.edit("Sunday School Class") : null);
	}

	// the tabs of a service, for every servant (m.approvals: how many wait; null: not a servant)
	tabs(m) {
		if (m.approvals === null) return "";
		const on = (t) => (this.tab || "main") === t ? "filled" : "filled-tonal";
		return `<div class="ss-pills" style="margin:8px 0">
			<md-${on("main")}-button type="button" class="ss-tab sm" data-tab="main">${__("Service")}</md-${on("main")}-button>
			<md-${on("approvals")}-button type="button" class="ss-tab sm" data-tab="approvals">${__("Approval list")}${m.approvals ? ` (${m.approvals})` : ""}</md-${on("approvals")}-button></div>`;
	}

	// servants other services asked for, who serve here: approve to let them in, reject to refuse
	render_approvals(m) {
		const s = m.service;
		this.page.set_title(s.title);
		this.crumbs([[__("Churches"), ["church-structure"]], [s.church_title, ["church-structure", s.church]], [s.title]]);
		this.set_fab(null);
		ss.call("coptic_sunday_school.join_requests.get_requests", { level: "Service", name: s.name }).then((r) => {
			if (this.tab !== "approvals") return;
			const row = (q, buttons) => ss.row({
				static: true, image: q.image, name: q.full_name, title: ss.link("Sunday School Servant", q.servant, q.full_name),
				sub: ss.esc(__("{0} in {1} · asked by {2}", [__(q.role), q.target_service, q.requested_by || ""])),
				end: buttons && q.can_decide ? `<md-filled-tonal-button type="button" class="ss-decide sm" data-name="${ss.esc(q.name)}" data-approve="1">${__("Approve")}</md-filled-tonal-button>
					<md-filled-tonal-button type="button" class="ss-decide sm" data-name="${ss.esc(q.name)}" data-approve="0">${__("Reject")}</md-filled-tonal-button>`
					: `<span class="ss-badge ${q.status === "Approved" ? "green" : ""}">${__(q.status)}</span>`,
			});
			this.$level.html(this.tabs(m)
				+ this.section(__("Waiting for approval"), "", false, r.message.pending.map((q) => row(q, true)).join(""), __("Nothing is waiting."))
				+ this.section(__("Decided"), "", false, r.message.decided.map((q) => row(q, false)).join(""), __("Nothing decided yet.")));
		});
	}

	// one class: where it is, its counts and settings, the service's meeting days, who serves in it (supervisors first;
	// + adds one, a tap changes his role or removes him) and its competitions
	render_class(m) {
		const k = m.class, sv = m.servants;
		this.page.set_title(k.title);
		this.crumbs([[__("Churches"), ["church-structure"]], [k.church_title, ["church-structure", k.church]],
			[k.service_title, ["church-structure", k.church, k.service]], [k.title]]);
		const stat = (n, label) => `<span class="ss-badge green" style="font-size:14px">${n} ${label}</span>`;
		const people = ss.row({ key: `people|Students|class:${k.name}|${k.title}`, title: `🧒 ${__("All students")}`, sub: count(k.students, __("1 student"), "{0} students"), end: "›" })
			+ ss.row({ key: `people|Servants|class:${k.name}|${k.title}`, title: `🙋 ${__("All servants")}`, sub: count(k.servants, __("1 servant"), "{0} servants"), end: "›" })
			+ ss.row({ key: `hub|${k.name}`, title: `🏫 ${__("Open in My class")}`, sub: __("Attendance, points, follow-up and reports"), end: "›" });
		// supervisors in their own section, the rest under Servants; beside each, the button that switches him
		// (a service supervisor's or above: sv.can_set_role)
		const is_sup = (p) => p.roles.some((r) => r.role === "Class Supervisor");
		const person = (p) => ss.row({
			key: `class-servant|${p.servant}`, image: p.image, name: p.full_name,
			title: ss.link("Sunday School Servant", p.servant, p.full_name),
			sub: p.roles.map((r) => ss.esc(__(r.role)) + (r.status === "Scheduled" ? ` (${__("from {0}", [ss.date(r.since)])})` : "")).join(" · "),
			end: `${sv.can_set_role && p.above !== false ? `<md-filled-tonal-button type="button" class="ss-set-role sm" data-servant="${ss.esc(p.servant)}"
					data-role="${is_sup(p) ? "Class Servant" : "Class Supervisor"}">${is_sup(p) ? __("Make class servant") : __("Make class supervisor")}</md-filled-tonal-button>` : ""}
				${p.mobile ? ss.tel_button(p.mobile) : ""} <span class="ss-note">›</span>`,
		});
		const supervisors = sv.servants.filter(is_sup);
		const servants = sv.servants.filter((p) => !is_sup(p)).map(person).join("");
		const days = k.days.map((d) => ss.row({ static: true, title: ss.esc(day_text(d)) })).join("");
		const mode = [k.points_per_attendance ? __("{0} points per meeting attended", [k.points_per_attendance]) : "",
			k.streak_length && k.streak_bonus_points ? __("{0} bonus points every {1} meetings in a row", [k.streak_bonus_points, k.streak_length]) : ""]
			.filter(Boolean).join(" · ") || __("No points for attendance");
		const settings = [
			k.grade && [__("Grade"), ss.link("Grade", k.grade, k.grade)],
			k.academic_year && [__("Academic year"), ss.link("SS Academic Year", k.academic_year, k.academic_year)],
			[__("Weekly points limit"), k.weekly_points_limit ? __("{0} a week for the whole class", [k.weekly_points_limit]) : __("No limit")],
			[__("Attendance points"), ss.esc(mode)],
		].filter(Boolean).map(([l, v]) => ss.row({ static: true, title: v, sub: ss.esc(l) })).join("");
		const color = { Active: "green", Upcoming: "blue", Completed: "" };
		const comps = m.competitions.map((c) => ss.row({
			key: `Class Competition|${c.name}`, title: ss.link("Class Competition", c.name, c.title),
			sub: ss.esc(`${__(c.metric)} · ${ss.date(c.start_date)} – ${ss.date(c.end_date)}`) + (c.rank ? ` · ${__("Rank {0} of {1}", [c.rank, c.of])}` : ""),
			end: `<span class="ss-badge ${color[c.status] || ""}">${__(c.status)}</span>`,
		})).join("");
		this.$level.html(`<div class="ss-head" style="cursor:default">
				<div style="flex:1;min-width:0"><div class="ss-head-title">${ss.link("Sunday School Class", k.name, k.title)}${this.inactive(k)}</div>
				<div class="ss-head-sub">${ss.link("Sunday School Service", k.service, k.service_title)} · ${ss.link("Church", k.church, k.church_title)}</div>
				<div class="ss-pills" style="margin-top:8px">${stat(k.students, __("students"))} ${stat(k.servants, __("servants"))} ${stat(k.class_points, __("pts"))}</div></div>
				${m.can.class ? this.edit_btn("Sunday School Class", k.name) : ""}</div>`
			+ `<div class="ss-rows" style="margin-top:12px">${people}</div>`
			+ `<div class="ss-section-title">${__("Class supervisor")}</div><div class="ss-rows">${supervisors.map(person).join("")
				|| ss.empty(sv.can_set_role ? __("No class supervisor yet: tap Make class supervisor beside a servant below.") : __("No class supervisor yet."))}</div>`
			+ this.section(__("Servants"), "class-servant", sv.roles.length > 0, servants, __("No servants serve in this class yet."))
			+ `<div class="ss-section-title">${__("Meeting days")}${m.can.service ? `<a class="ss-note" style="margin-inline-start:8px" href="/desk/church-structure/${encodeURIComponent(k.church)}/${encodeURIComponent(k.service)}">${__("Change them in the service")}</a>` : ""}</div>
				<div class="ss-rows">${days || ss.empty(__("No meeting days: attendance can't be taken yet."))}</div>`
			+ `<div class="ss-section-title">${__("Settings")}${m.can.class ? this.edit_btn("Sunday School Class", k.name) : ""}</div><div class="ss-rows">${settings}</div>`
			+ `<div class="ss-section-title">${__("Competitions")}</div><div class="ss-rows">${comps || ss.empty(__("Not in a competition now."))}</div>`);
		this.set_fab(sv.roles.length ? () => ss.add_servant_sheet(k.name, k.title, { roles: sv.roles, can_create: sv.can_create, done: () => this.load() }) : null);
	}

	// ---- the service's meeting days: add one in a small sheet, or take one out ----
	save_days(days) {
		const s = this.m.service;
		ss.call(ST + "save", { doctype: "Sunday School Service", name: s.name, values: { meeting_days: days } }, { freeze: true })
			.then(() => { frappe.show_alert({ message: __("Saved"), indicator: "green" }); this.load(); });
	}

	// a new day, or (given its index) the one to change
	add_day(i) {
		const days = this.m.service.days, cur = i != null ? days[i] : {};
		const hm = (v) => (v ? String(v).slice(0, 8) : "");
		ss.sheet({
			title: i != null ? __("Edit the meeting day") : __("Add a meeting day"),
			fields: [
				{ fieldname: "weekday", fieldtype: "Select", label: __("Day"), reqd: 1, default: cur.weekday || "Friday",
					options: WEEKDAYS.map((w) => ({ value: w, label: __(w) })) },
				{ fieldname: "start_time", fieldtype: "Time", label: __("From"), default: hm(cur.start_time) },
				{ fieldname: "end_time", fieldtype: "Time", label: __("To"), default: hm(cur.end_time) },
			],
			primary_label: i != null ? __("Save") : __("Add"),
			primary: (v, d) => {
				d.hide();
				const day = { weekday: v.weekday, start_time: v.start_time || null, end_time: v.end_time || null };
				this.save_days(i != null ? days.map((x, j) => (j === i ? day : x)) : [...days, day]);
			},
		});
	}

	// ---- a competition: the service's classes as chips, the metric, the dates; scores by hand when it says so ----
	competition(name) {
		const classes = this.m.classes.filter((c) => c.is_active);
		const open = (c) => {
			const ro = name && !c.can_write;
			const metrics = ["Points", "Attendance rate", "Follow-up completion", "Manual score"];
			const unit = { "Attendance rate": "%", "Follow-up completion": "%" };
			const d = ss.sheet({
				title: name ? c.title : __("New competition"),
				fields: [
					{ fieldname: "standings", fieldtype: "HTML" },
					{ fieldname: "title", fieldtype: "Data", label: __("Title"), reqd: 1, default: c.title, read_only: ro },
					{ fieldname: "metric", fieldtype: "Chips", label: __("They compete on"), reqd: 1, default: c.metric || "Points",
					  options: metrics.map((x) => ({ value: x, label: __(x) })), change: (v, d) => scores(v) },
					{ fieldname: "classes", fieldtype: "Chips", label: __("Classes"), multi: 1,
					  default: (c.classes || []).map((x) => x.class).length ? c.classes.map((x) => x.class) : classes.map((x) => x.name),
					  options: classes.map((x) => ({ value: x.name, label: x.class_name })) },
					{ fieldname: "scores", fieldtype: "HTML" },
					{ fieldname: "start_date", fieldtype: "Date", label: __("From"), reqd: 1, default: c.start_date || frappe.datetime.get_today(), read_only: ro },
					{ fieldname: "end_date", fieldtype: "Date", label: __("To"), reqd: 1, default: c.end_date, read_only: ro },
					{ fieldname: "show_to_students", fieldtype: "Check", label: __("Students see the standings"), default: c.show_to_students, read_only: ro },
					{ fieldname: "description", fieldtype: "Small Text", label: __("Description"), default: c.description, read_only: ro },
					...(name ? [{ fieldname: "open", fieldtype: "HTML", options: `<p>${ss.link("Class Competition", name, __("Open the full form"), true)}</p>` }] : []),
				],
				primary_label: ro ? undefined : __("Save"),
				primary: ro ? undefined : (v, d) => {
					const manual = {};
					d.$wrapper.find(".ss-score").each((i, el) => (manual[el.dataset.class] = el.value));
					const values = { title: v.title, metric: v.metric, start_date: v.start_date, end_date: v.end_date,
						show_to_students: v.show_to_students, description: v.description, service: this.service };
					ss.call(ST + "save_competition", { name, values, classes: (v.classes || []).map((k) => ({ class: k, manual_score: manual[k] || 0 })) },
						{ btn: d.get_primary_btn() }).then(() => { d.hide(); frappe.show_alert({ message: __("Saved"), indicator: "green" }); this.load(); });
				},
			});
			const before = Object.fromEntries((c.classes || []).map((x) => [x.class, x.manual_score]));
			const scores = (metric) => d.fields_dict.scores.$wrapper.html(metric !== "Manual score" ? "" : `<div class="ss-chips-label">${__("Scores")}</div>
				<div class="ss-rows" style="margin-bottom:14px">${classes.map((x) => ss.row({ static: true, title: ss.esc(x.class_name),
					end: `<input type="number" class="form-control ss-score" data-class="${ss.esc(x.name)}" value="${before[x.name] || 0}" style="width:90px" ${ro ? "disabled" : ""}>` })).join("")}</div>`);
			scores(c.metric || "Points");
			if (c.standings && c.standings.rows && c.standings.rows.length) {
				d.fields_dict.standings.$wrapper.html(`<div class="ss-chips-label">${__("Standings")}</div><div class="ss-rows" style="margin-bottom:14px">${c.standings.rows.map((r, i) =>
					ss.row({ static: true, title: `${r.rank || i + 1}. ${ss.link(r.doctype, r.name, r.title, true)}`, end: `<b>${r.score}${unit[c.metric] || ""}</b>` })).join("")}</div>`);
			}
		};
		name ? ss.call(ST + "get_competition", { name }).then(open) : open({});
	}

	// ---- the add / edit sheet ----
	fields(doctype) {
		const active = { fieldname: "is_active", fieldtype: "Check", label: __("Active"), default: 1 };
		return {
			"Church": [
				{ fieldname: "church_name", fieldtype: "Data", label: __("Church name"), reqd: 1 },
				{ fieldname: "governorate", fieldtype: "Link", options: "Governorate", label: __("Governorate"), reqd: 1 },
				{ fieldname: "church_code", fieldtype: "Data", label: __("Code") },
				{ fieldname: "city", fieldtype: "Data", label: __("City") },
				{ fieldname: "phone", fieldtype: "Data", options: "Phone", label: __("Phone") },
				{ fieldname: "address", fieldtype: "Small Text", label: __("Address") },
				active,
			],
			"Sunday School Service": [
				{ fieldname: "service_name", fieldtype: "Data", label: __("Service name"), reqd: 1 },
				{ fieldname: "days", fieldtype: "HTML" },
				{ fieldname: "sequence", fieldtype: "Int", label: __("Order"), description: __("Smaller comes first") },
				{ fieldname: "description", fieldtype: "Small Text", label: __("Description") },
				active,
			],
			"Sunday School Class": [
				{ fieldname: "class_name", fieldtype: "Data", label: __("Class name"), reqd: 1 },
				{ fieldname: "grade", fieldtype: "Link", options: "Grade", label: __("Grade"), reqd: 1 },
				{ fieldname: "academic_year", fieldtype: "Link", options: "SS Academic Year", label: __("Academic year") },
				active,
				{ fieldtype: "Section Break", label: __("Points rules"), collapsible: 1 },
				{ fieldname: "weekly_points_limit", fieldtype: "Int", label: __("Most points the class can give in a week"), description: __("0 = no limit") },
				{ fieldname: "points_per_attendance", fieldtype: "Int", label: __("Points per meeting") },
				{ fieldname: "streak_length", fieldtype: "Int", label: __("Streak length (meetings)") },
				{ fieldname: "streak_bonus_points", fieldtype: "Int", label: __("Streak bonus points") },
			],
			"SS Academic Year": [
				{ fieldname: "year_name", fieldtype: "Data", label: __("Year"), reqd: 1 },
				{ fieldname: "start_date", fieldtype: "Date", label: __("From"), reqd: 1 },
				{ fieldname: "end_date", fieldtype: "Date", label: __("To"), reqd: 1 },
				{ fieldname: "is_current", fieldtype: "Check", label: __("Current year") },
			],
			"Governorate": [
				{ fieldname: "governorate_name", fieldtype: "Data", label: __("Governorate"), reqd: 1 },
				{ fieldname: "diocese", fieldtype: "Link", options: "Diocese", label: __("Diocese"), reqd: 1 },
				active,
			],
			"Grade": [
				{ fieldname: "grade_name_ar", fieldtype: "Data", label: __("Name (Arabic)"), reqd: 1 },
				{ fieldname: "grade_name_en", fieldtype: "Data", label: __("Name (English)"), reqd: 1 },
				{ fieldname: "stage", fieldtype: "Data", label: __("Stage"), reqd: 1, description: __("e.g. Primary, Preparatory") },
				{ fieldname: "sequence", fieldtype: "Int", label: __("Order"), reqd: 1, description: __("Smaller comes first; moving a class to a higher one counts as a promotion") },
			],
			"Diocese": [
				{ fieldname: "diocese_name", fieldtype: "Data", label: __("Diocese"), reqd: 1 },
				{ fieldname: "bishop_name", fieldtype: "Data", label: __("Bishop") },
				{ fieldname: "description", fieldtype: "Small Text", label: __("Description") },
				active,
			],
		}[doctype];
	}

	// the parent a new record goes under, from the level shown
	parent(doctype) {
		return { "Sunday School Service": { church: this.church }, "Sunday School Class": { service: this.service } }[doctype] || {};
	}

	edit(doctype, name) {
		const open = (values) => {
			const ro = name && !values.can_write;
			const fields = this.fields(doctype).map((df) => ({ ...df, default: name ? values[df.fieldname] ?? df.default : df.default,
				read_only: ro || df.read_only }));
			const d = ss.sheet({
				title: ro ? __(doctype) : `${name ? __("Edit") : __("New")}: ${__(doctype)}`,
				fields: [...(name ? [{ fieldname: "open", fieldtype: "HTML" }] : []), ...fields],
				primary_label: ro ? undefined : __("Save"),
				primary: ro ? undefined : (v, d) => {
					delete v.open;
					delete v.days;
					if (d.days) v.meeting_days = d.days.get();
					ss.call(ST + "save", { doctype, name, values: { ...v, ...(name ? {} : this.parent(doctype)) } }, { btn: d.get_primary_btn() })
						.then(() => { d.hide(); frappe.show_alert({ message: __("Saved"), indicator: "green" }); this.load(); });
				},
			});
			if (name) d.fields_dict.open.$wrapper.html(`<p>${ss.link(doctype, name, __("Open the full form"), true)}</p>`);
			if (d.fields_dict.days) d.days = new Days(d.fields_dict.days.$wrapper, values.meeting_days || [], ro);
		};
		name ? ss.call(ST + "get_values", { doctype, name }).then(open) : open({});
	}
}

// The service's meeting days: a row per day with its start and end time (the phone's own pickers).
class Days {
	constructor($parent, days, ro) {
		this.ro = ro;
		this.$el = $(`<div style="margin-bottom:14px">
			<div class="ss-chips-label">${__("Meeting days")}</div>
			<div class="ss-days"></div>
			${ro ? "" : `<md-filled-tonal-button type="button" class="ss-day-add sm">+ ${__("Add a day")}</md-filled-tonal-button>`}
		</div>`).appendTo($parent);
		this.$list = this.$el.find(".ss-days");
		for (const d of days) this.add(d);
		this.$el.on("click", ".ss-day-add", () => this.add({ weekday: "Friday" }));
		this.$el.on("click", ".ss-day-del", (e) => $(e.currentTarget).closest(".ss-day").remove());
	}

	add(d) {
		const t = (v) => (v ? String(v).slice(0, 5) : "");
		this.$list.append(`<div class="ss-day">
			<select class="form-control" ${this.ro ? "disabled" : ""}>${WEEKDAYS.map((w) =>
				`<option value="${w}" ${w === d.weekday ? "selected" : ""}>${__(w)}</option>`).join("")}</select>
			<input type="time" class="form-control ss-from" value="${t(d.start_time)}" ${this.ro ? "disabled" : ""}>
			<input type="time" class="form-control ss-to" value="${t(d.end_time)}" ${this.ro ? "disabled" : ""}>
			${this.ro ? "" : `<md-filled-tonal-button type="button" class="ss-day-del sm" aria-label="${__("Remove")}">✕</md-filled-tonal-button>`}
		</div>`);
	}

	get() {
		return this.$list.find(".ss-day").map((i, el) => ({
			weekday: $(el).find("select").val(), start_time: $(el).find(".ss-from").val() || null, end_time: $(el).find(".ss-to").val() || null,
		})).get();
	}
}
