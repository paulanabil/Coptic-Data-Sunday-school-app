// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// My class: the servant's home on the phone. Choose a class, then a tab for each thing done with it: the report
// first (the class at a glance and its report pages, public/js/ss_report.js), attendance, points (and competitions),
// follow-up (and who follows up whom), students (adding, moving, the whole class's move), servants (adding, roles,
// lesson-leader turns) and announcements. Every action is a bottom sheet that saves through hub.py, which writes
// the real records (the shared pieces are in public/js/ss_ui.js and ss_people.js).
// A Service Supervisor or Church Admin also opens his service or church here, with its own tabs: all its classes at
// once (scope_report.py, drawn by ss.report.place).
// Route: /desk/my-class/<class, service or church>/<tab>.
const HUB = "coptic_sunday_school.hub.";
const ANNOUNCE = "coptic_sunday_school.announce.";
const TABS = [
	{ key: "reports", label: __("Home") },
	{ key: "attendance", label: __("Attendance") },
	{ key: "points", label: __("Points") },
	{ key: "followup", label: __("Follow-up") },
	{ key: "people", label: __("Servants and Students") },
	{ key: "rota", label: __("Lesson Rota and Follow-up") },
	{ key: "news", label: __("Announcements") },
	{ key: "approvals", label: __("Approval list") },
	{ key: "settings", label: __("Class settings") },
];
// the tabs a class setting (features.py) switches off
// the old tabs, now inside one: a link or a notification still opens the right one
const TAB_ALIAS = { students: ["people", "students"], leaders: ["people", "leaders"], lessons: ["rota", "lessons"] };
// the settings section each tab's gear opens (features.py GROUPS)
const TAB_GROUP = { attendance: "Attendance", points: "Points", followup: "Follow-up", rota: "Lesson leader", news: "Communication", approvals: "Communication" };
// each settings section has its own color, so they are easy to tell apart
const GROUP_COLOR = { "Follow-up": "#00677d", "Lesson leader": "#7b4fb3", Attendance: "#1a7f4b", Points: "#b35a00", Communication: "#c2335a" };
const TAB_FEATURE = { followup: "followup", attendance: "attendance", points: "points", rota: "rota", news: "news", approvals: "approvals" };
const FEATURES = "coptic_sunday_school.features.";
const GIFTS = "coptic_sunday_school.gifts.";
const BADGES = "coptic_sunday_school.badges.";
const LESSONS = "coptic_sunday_school.lessons.";
const VISITS = "coptic_sunday_school.follow_up.visit_plan.";
const STUDENT = "Sunday School Student";
const STUDENT_POINTS = "Points Transaction";
const signed = (n) => (n > 0 ? `+${n}` : `${n}`).replace("-", "−");

frappe.pages["my-class"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("My class"), single_column: true });
	wrapper.hub = new MyClass(page);
};
frappe.pages["my-class"].on_page_show = (wrapper) => wrapper.hub && wrapper.hub.route();

class MyClass {
	constructor(page) {
		this.page = page;
		this.panes = {};
		this.$root = $(`<div class="ss-hub">
			${ss.profile_dock()}
			<div class="ss-head"></div>
			<md-tabs class="ss-tabs"></md-tabs>
			<div class="ss-panes" style="position:relative"></div>
			<md-fab class="ss-fab" style="display:none" aria-label="${__("Add")}">${ss.icons.plus.replace("<svg", '<svg slot="icon"')}</md-fab>
		</div>`).appendTo(page.body);
		this.$head = ss.guard_links(this.$root.find(".ss-head")).on("click", () => this.pick_class());
		this.$tabs = this.$root.find(".ss-tabs");
		// a swipe (ss_ui.js) moves the tab on show and, beside it, the one it is bringing in (built now if not yet)
		this.$tabs[0].ss_pager = {
			current: () => this.panes[this.tab] && this.panes[this.tab].$el[0],
			peek: (t) => {
				const tab = $(t).data("tab");
				this.swiped = true;  // from now on the tabs beside the one on show are built ahead (build_beside)
				if (!tab || !this.tab_allowed(tab)) return null;
				if (!this.panes[tab]) this.make_pane(tab).$el.hide();
				return this.panes[tab].$el[0];
			},
		};
		this.set_tabs(TABS);
		this.$tabs.on("click", ".ss-tab", (e) => {
			this.by_tab = true;  // its own button: no guided arrival (show_tab)
			this.go(this.klass, $(e.currentTarget).data("tab"));
		});
		this.$fab = this.$root.find(".ss-fab").on("click", () => this.fab && this.fab());
		// the changes made offline were sent: the class as it is now
		$(document).on("ss-synced", () => this.klass && !this.place && this.open_class(this.klass, this.tab));
		Promise.all([ss.call(HUB + "get_classes"), ss.call("coptic_sunday_school.scope_report.get_places")]).then(([list, places]) => {
			this.classes = list;
			this.places = [...places.churches, ...places.services];
			this.route();
		});
	}

	set_tabs(tabs) {
		if (this.tabs === tabs) return;
		this.tabs = tabs;
		this.$tabs.html(tabs.map((t) => `<md-primary-tab class="ss-tab" data-tab="${t.key}">${t.label}</md-primary-tab>`).join(""));
	}

	find_place(name) {
		return (this.places || []).find((p) => p.name === name);
	}

	// /desk/my-class/<class>/<tab>: the last ones used when not given
	route() {
		if (!this.classes) return;
		if (!this.classes.length && !this.places.length) {
			this.$head.html(`<div class="ss-head-title">${__("No classes")}</div>`);
			this.$tabs.hide();
			return this.$root.find(".ss-panes").html(ss.empty(__("You don't serve in any class yet.")));
		}
		let [, k, t] = frappe.get_route();
		// a student a follow-up widget was tapped on (ss_report.js fu_person): the Follow-up tab shows his row
		const fu = (frappe.route_options && frappe.route_options.fu) || new URLSearchParams(location.search).get("fu");
		if (fu) {
			ss.fu_student = fu;
			if (frappe.route_options) delete frappe.route_options.fu;
			if (location.search.includes("fu=")) history.replaceState(history.state, "", location.pathname);
		}
		const known = (x) => this.classes.some((c) => c.name === x) || !!this.find_place(x);
		const klass = [k, ss.store("class"), (this.classes.find((c) => c.mine) || {}).name, (this.classes[0] || {}).name,
			(this.places[0] || {}).name].find(known);
		const p = this.find_place(klass);
		if (!p && TAB_ALIAS[t]) [t, this.want_view] = TAB_ALIAS[t];
		const tabs = p ? ss.report.PLACE_TABS[p.level] : TABS;
		// opened without a tab: the report, always first (2026-11-02)
		const tab = [t, "reports"].find((x) => tabs.some((tb) => tb.key === x) && (klass !== this.klass || this.tab_allowed(x)));
		if (k !== klass || t !== tab) return this.go(klass, tab);  // comes back here
		if (klass !== this.klass) return p ? this.open_place(p, tab) : this.open_class(klass, tab);
		this.show_tab(tab);
	}

	// the class and tab replace the current history entry: Back leaves the hub for the page before it
	go(klass, tab) {
		frappe.route_flags.replace_route = true;
		frappe.set_route("my-class", klass, tab || this.tab);
	}

	open_class(klass, tab) {
		this.klass = klass;
		this.place = null;
		this.set_tabs(TABS);
		this.tab = null;
		this.panes = {};
		this.$root.find(".ss-panes").empty();
		ss.store("class", klass);
		ss.keep_class_offline(klass);
		ss.call(HUB + "get_class", { klass }).then((c) => {
			if (klass !== this.klass) return;
			this.c = c;
			this.render_head();
			if (!this.tab_allowed(tab)) return this.go(klass, "reports");
			this.show_tab(tab);
		});
	}

	// a service or a church: its tabs read one summary of all its classes
	open_place(p, tab) {
		this.klass = p.name;
		this.place = p;
		this.c = null;
		this.set_tabs(ss.report.PLACE_TABS[p.level]);
		this.tab = null;
		this.refresh_tabs();
		this.panes = {};
		this.$root.find(".ss-panes").empty();
		ss.store("class", p.name);
		const at = (route, label) => `<a href="/desk/church-structure/${route.map(encodeURIComponent).join("/")}">${ss.esc(label)}</a>`;
		const path = p.level === "Service" ? [p.church, p.name] : [p.name];
		this.page.set_title(p.title);
		this.$head.html(`<div style="flex:1;min-width:0">
			<div class="ss-head-title">${ss.esc(p.title)} ${ss.switch_pill()}</div>
			<div class="ss-head-sub">${ss.esc(p.level === "Service" ? __("The whole service") : __("The whole church"))}
				${p.level === "Service" ? ` · ${at([p.church], p.church_title)}` : ""} · ${at(path, p.level === "Service" ? __("Service page") : __("Church page"))}</div>
		</div>`);
		this.show_tab(tab);
	}

	// the Announcements tab is for those who may send (a supervisor, over what he supervises); the others never see it
	tab_allowed(tab) {
		const f = (this.place ? this.place.features : this.c && this.c.features) || {};
		if (TAB_FEATURE[tab] && f[TAB_FEATURE[tab]] === false) return false;
		if (tab === "settings") return this.place ? !!this.place.can_settings : !!(this.c && this.c.can.settings);
		if (tab !== "news") return true;
		if (this.place) return !!this.place.can_announce;
		return !!(this.c && this.c.can.publish_announcement);
	}

	refresh_tabs() {
		this.$tabs.find(".ss-tab").each((i, t) => $(t).toggle(this.tab_allowed($(t).data("tab"))));
	}

	render_head() {
		const c = this.c;
		this.refresh_tabs();
		// its service and church open on the Structure page (the way back when the class was opened from there)
		const place = (route, label) => `<a href="/desk/church-structure/${route.map(encodeURIComponent).join("/")}">${ss.esc(label)}</a>`;
		this.page.set_title(c.title);
		this.$head.html(`
			<div style="flex:1;min-width:0">
				<div class="ss-head-title">${ss.esc(c.title)} ${ss.switch_pill()}</div>
				<div class="ss-head-sub">${place([c.church, c.service], c.service_title)} · ${place([c.church], c.church_title)}
					· ${place([c.church, c.service, c.name], __("Class page"))}</div>
			</div>
			${c.features && c.features.class_points === false ? "" : `<a href="/desk/class-report/${encodeURIComponent(c.name)}/class-points" class="ss-badge blue" title="${__("Class points")}">${__("{0} pts", [c.points])}</a>`}`);
	}

	make_pane(tab) {
		const $el = this.shell().appendTo(this.$root.find(".ss-panes"));
		const pane = (this.panes[tab] = { $el, want_view: this.want_view });
		this.want_view = null;
		this.build_into(tab, $el, pane);
		return pane;
	}

	// a pane is a shell (what the pager and the slides move) holding the tab's own body, which its builder redraws freely
	shell() {
		return $(`<div class="ss-pane"></div>`);
	}

	// one place that builds a tab (make_pane and refresh), so the gear and the class/place dispatch never differ
	build_into(tab, $el, pane, again) {
		const $body = $(`<div class="ss-pane-body"></div>`).appendTo($el);
		if (tab === "settings") this.build_settings($body, pane);
		else if (this.place && tab === "approvals") this.build_approvals($body, pane);
		else if (this.place && tab !== "news") pane.refresh = ss.report.place($body, this.place, tab, again);
		else this["build_" + tab]($body, pane);
		this.add_gear(tab, $el, $body);
	}

	// the gear to this tab's own section of the class settings: a Service Supervisor and above, only on a tab that has one.
	// It belongs to its pane (the section is fixed when the pane is built), so it can never point at another tab's section.
	add_gear(tab, $el, $body) {
		const group = TAB_GROUP[tab];
		const may = group && this.tab_allowed("settings") && (this.place ? !!this.place.can_settings_gear : !!(this.c && this.c.can.settings_gear));
		if (!may) return;
		const $tools = $(`<div class="ss-pane-tools"></div>`).prependTo($el);
		const $gear = $(`<button type="button" class="ss-gear" title="${__("Settings")}" aria-label="${__("Settings")}">${frappe.utils.icon("setting-gear", "md")}</button>`)
			.appendTo($tools).on("click", (e) => {
				e.stopPropagation();
				this.settings_focus = group;
				this.by_tab = true;  // no guided glide: the section's flash shows where it went
				this.go(this.klass, "settings");
			});
		// a tab with a chip row on top: the gear sits at the row's end, not in a row of its own
		const scope = $body.children(".ss-scope")[0];
		if (scope && scope.style.display !== "none") {
			$(scope).addClass("ss-scope-gear").append($gear);
			$tools.remove();
		}
	}

	// ---- Class settings / Service settings (features.py): every feature that is not global, switched on or off, with its
	// own few options. A class follows its service until it changes one ----
	build_settings($el, pane) {
		const level = this.place ? this.place.level : "Class", name = this.klass;
		const PRESETS = [["simple", __("Simple")], ["standard", __("Standard")], ["full", __("Full")]];
		const sw = (on, cls, attrs = "") => `<label class="ss-sw ${cls}"><input type="checkbox" ${on ? "checked" : ""} ${attrs}><span></span></label>`;
		const shown = (o, item) => {
			if (!o.show) return true;
			const [k, vals] = o.show.split("=");
			const cur = (item.options.find((x) => x.key === k) || {}).value;
			return vals.split("|").includes(String(cur));
		};
		const pick_choices = {};
		const control = (o) => {
			if (o.type === "switch") return `<div class="ss-opt ss-opt-row"><span>${ss.esc(o.label)}${o.hint ? `<small>${ss.esc(o.hint)}</small>` : ""}</span>${sw(o.value, "sm", `data-opt="${o.key}"`)}</div>`;
			// several servants: chosen by typing a name and tapping it, each shown as a chip with × (2026-11-20)
			if (o.type === "servants") {
				pick_choices[o.key] = o.choices;
				const names = Object.fromEntries(o.choices);
				return `<div class="ss-opt ss-pick-many" data-many="${o.key}" data-value="${ss.esc(JSON.stringify(o.value || []))}">
					<div class="ss-opt-label">${ss.esc(o.label)}${o.hint ? `<small>${ss.esc(o.hint)}</small>` : ""}</div>
					<div class="ss-segs">${(o.value || []).map((v) => o.locked ? `<span class="ss-seg on">${ss.esc(names[v] || v)}</span>`
						: `<button type="button" class="ss-seg on" data-unpick="${ss.esc(v)}">${ss.esc(names[v] || v)} ✕</button>`).join("")}</div>
					${o.locked ? `<p class="ss-note" style="margin:6px 0 0">${(o.value || []).length ? "" : __("Every servant who can give points.") + " "}${__("Only the service admin chooses these servants.")}</p>` : `<input type="search" class="form-control ss-pick-search" placeholder="${__("Type a servant's name")}" autocomplete="off" style="margin-top:8px">
					<div class="ss-rows ss-pick-results"></div>`}</div>`;
			}
			if (o.type === "number") return `<div class="ss-opt ss-opt-row"><span>${ss.esc(o.label)}${o.hint ? `<small>${ss.esc(o.hint)}</small>` : ""}</span>
				<input type="number" min="0" class="ss-num" data-opt="${o.key}" value="${o.value}"></div>`;
			return `<div class="ss-opt"><div class="ss-opt-label">${ss.esc(o.label)}${o.hint ? `<small>${ss.esc(o.hint)}</small>` : ""}</div>
				<div class="ss-segs">${o.choices.map((c) => `<button type="button" class="ss-seg ${String(c[0]) === String(o.value) ? "on" : ""}" data-opt="${o.key}" data-val="${ss.esc(String(c[0]))}">${ss.esc(c[1])}</button>`).join("")}</div></div>`;
		};
		const card = (it) => `<div class="ss-feature ${it.on ? "on" : ""} ${it.needs_off ? "locked" : ""}" data-key="${it.key}">
			<div class="ss-feature-head"><div class="ss-feature-main"><div class="ss-feature-title">${ss.esc(it.label)}
				${it.from_service ? `<span class="ss-badge">${__("From the service")}</span>` : ""}</div>
				${it.hint ? `<div class="ss-feature-hint">${ss.esc(it.hint)}</div>` : ""}</div>
				${sw(it.on, "", it.needs_off ? "disabled" : "")}</div>
			${it.pending ? `<div class="ss-note" style="margin:8px 0 0;color:#8a5a00">⏳ ${__("Waiting for the service supervisor's approval")}: ${ss.esc(it.pending)}</div>` : ""}
			${it.on && it.options.length ? `<div class="ss-feature-opts">${it.options.filter((o) => shown(o, it)).map(control).join("")}</div>` : ""}
			${level === "Class" && it.own ? `<a class="ss-reset" data-key="${it.key}">${__("Use the service setting")}</a>` : ""}</div>`;
		const draw = (r) => {
			const top = $el.closest(".ss-panes").length ? 0 : 0;
			// a service's: what its classes asked to change, to approve or refuse (2026-11-20)
			const asks = (r.requests || []).length ? `<div class="ss-section-title">${__("Changes asked by the classes")}</div>
				<div class="ss-rows">${r.requests.map((q) => ss.row({ key: q.name, static: true,
					title: `${ss.esc(q.class_title || q.class)} · ${ss.esc(q.feature)}`,
					sub: [q.change, __("asked by {0}", [q.by])].map(ss.esc).join(" · "),
					end: `<md-filled-button type="button" class="sm" data-decide="1" data-req="${q.name}">${__("Approve")}</md-filled-button>
						<md-filled-tonal-button type="button" class="sm" data-decide="0" data-req="${q.name}">${__("Refuse")}</md-filled-tonal-button>` })).join("")}</div>` : "";
			$el.html(`<div class="ss-settings">${asks}
				<div class="ss-presets"><span>${__("Start from")}</span>${PRESETS.map(([k, l]) => `<button type="button" class="ss-seg" data-preset="${k}">${ss.esc(l)}</button>`).join("")}</div>
				${r.groups.map((g) => `<div class="ss-group" data-group="${ss.esc(g.key)}" style="--gc:${GROUP_COLOR[g.key] || "#5c5c5c"}">
					<div class="ss-group-title">${ss.esc(g.label)}</div>${g.items.map(card).join("")}</div>`).join("")}
				${r.needs_approval ? `<p class="ss-note">${__("A change to what the service set is sent to the service supervisor for approval first.")}</p>` : ""}
				<p class="ss-note">${level === "Class" ? __("These settings are for this class only. A class follows its service until you change one here.")
					: __("These are the defaults of every class in this service. A class can still change its own.")}</p></div>`);
			// the tabs follow the switches
			const f = Object.fromEntries(r.groups.flatMap((g) => g.items.map((i) => [i.key, i.on])));
			if (this.place) this.place.features = f; else if (this.c) this.c.features = f;
			this.refresh_tabs();
			// a tab's gear brought him here: that section, scrolled to and flashed
			if (this.settings_focus && this.tab === "settings" && $el.is(":visible")) {
				const g = $el.find(".ss-group").filter((i, x) => $(x).attr("data-group") === this.settings_focus)[0];
				this.settings_focus = null;
				if (g) {
					const main = document.querySelector(".main-section");
					const scroller = main && main.scrollHeight > main.clientHeight ? main : document.scrollingElement;
					const head = document.querySelector(".page-head");
					const off = head ? Math.max(0, head.getBoundingClientRect().bottom) : 0;
					scroller.scrollBy({ top: g.getBoundingClientRect().top - off - 8, behavior: "smooth" });
					g.classList.remove("ss-group-flash");
					void g.offsetWidth;
					g.classList.add("ss-group-flash");
				}
			}
		};
		const call = (method, args) => ss.call(FEATURES + method, { level, name, ...args }).then((r) => {
			if (!r) return;
			draw(r);
			if (r.asked) frappe.show_alert({ message: __("Sent to the service supervisor for approval."), indicator: "orange" });
		});
		$el.on("click", "[data-decide]", (e) => {
			const $b = $(e.currentTarget);
			ss.call(FEATURES + "decide_request", { name: $b.attr("data-req"), approve: $b.attr("data-decide") }).then((r) => r && draw(r));
		});
		pane.refresh = () => call("get_settings", {});
		$el.on("click", ".ss-feature-head .ss-sw", (e) => {
			e.preventDefault();
			const $f = $(e.currentTarget).closest(".ss-feature");
			if ($f.hasClass("locked")) return;
			call("save_setting", { key: $f.data("key"), enabled: $f.hasClass("on") ? 0 : 1 });
		});
		$el.on("click", ".ss-opt .ss-sw", (e) => {
			e.preventDefault();
			const $i = $(e.currentTarget).find("input");
			call("save_setting", { key: $(e.currentTarget).closest(".ss-feature").data("key"), options: JSON.stringify({ [$i.data("opt")]: $i.prop("checked") ? 0 : 1 }) });
		});
		$el.on("click", ".ss-seg[data-opt]", (e) => call("save_setting", { key: $(e.currentTarget).closest(".ss-feature").data("key"),
			options: JSON.stringify({ [$(e.currentTarget).data("opt")]: $(e.currentTarget).data("val") }) }));
		// several servants: typing finds them, a tap on one adds him, ✕ on a chip removes him
		const picked = ($w) => JSON.parse($w.attr("data-value") || "[]");
		const save_many = ($w, list) => call("save_setting", { key: $w.closest(".ss-feature").data("key"),
			options: JSON.stringify({ [$w.data("many")]: list }) });
		$el.on("input", ".ss-pick-search", (e) => {
			const $w = $(e.currentTarget).closest(".ss-pick-many"), q = $(e.currentTarget).val().trim(), have = picked($w);
			const found = q ? ss.fuzzy_filter(q, pick_choices[$w.data("many")].filter((c) => !have.includes(c[0])), (c) => c[1]).slice(0, 8) : [];
			$w.find(".ss-pick-results").html(found.map((c) => ss.row({ key: c[0], name: c[1], title: ss.esc(c[1]) })).join("")
				|| (q ? ss.empty(__("No match.")) : ""));
		});
		$el.on("click", ".ss-pick-results .ss-row", (e) => {
			const $w = $(e.currentTarget).closest(".ss-pick-many");
			save_many($w, [...picked($w), String($(e.currentTarget).attr("data-key"))]);
		});
		$el.on("click", "[data-unpick]", (e) => {
			const $w = $(e.currentTarget).closest(".ss-pick-many"), v = String($(e.currentTarget).attr("data-unpick"));
			save_many($w, picked($w).filter((x) => x !== v));
		});
		$el.on("change", ".ss-num", (e) => call("save_setting", { key: $(e.currentTarget).closest(".ss-feature").data("key"),
			options: JSON.stringify({ [$(e.currentTarget).data("opt")]: $(e.currentTarget).val() }) }));
		$el.on("click", ".ss-reset", (e) => call("reset_setting", { key: $(e.currentTarget).data("key") }));
		$el.on("click", "[data-preset]", (e) => ss.confirm({ title: __("Start from {0}?", [$(e.currentTarget).text()]),
			message: __("This switches the features on or off for everything below. Your options stay."), yes: __("Apply") })
			.then((ok) => ok && call("apply_preset", { preset: $(e.currentTarget).data("preset") })));
		call("get_settings", {});
	}

	// ---- Approval list (a service's tab, for every servant): servants other services asked for, who serve here. An
	// approver says yes or no; the others follow what they asked (join_requests.py) ----
	build_approvals($el, pane) {
		const JOIN = "coptic_sunday_school.join_requests.";
		const row = (q) => ss.row({
			static: true, image: q.image, name: q.full_name, title: ss.link("Sunday School Servant", q.servant, q.full_name),
			sub: ss.esc(__("{0} in {1} · asked by {2}", [__(q.role), q.target_service, q.requested_by || ""]))
				+ (this.place && this.place.level === "Service" ? "" : " · " + ss.esc(__("serves in {0}", [q.home_title]))),
			end: q.status === "Pending" && q.can_decide ? `<md-filled-tonal-button type="button" class="ss-decide sm" data-name="${ss.esc(q.name)}" data-approve="1">${__("Approve")}</md-filled-tonal-button>
				<md-filled-tonal-button type="button" class="ss-decide sm" data-name="${ss.esc(q.name)}" data-approve="0">${__("Reject")}</md-filled-tonal-button>`
				: `<span class="ss-badge ${q.status === "Approved" ? "green" : ""}">${__(q.status)}</span>`,
		});
		const section = (title, rows, empty) => `<div class="ss-section-title">${ss.esc(title)}</div><div class="ss-rows">${rows || ss.empty(empty)}</div>`;
		const load = () => ss.call(JOIN + "get_requests", this.place ? { level: this.place.level, name: this.place.name } : { level: "Class", name: this.klass }).then((r) => {
			$el.html(section(__("Waiting for approval"), r.pending.map(row).join(""), __("Nothing is waiting."))
				+ section(__("Decided"), r.decided.map(row).join(""), __("Nothing decided yet.")));
		});
		pane.refresh = load;
		$el.on("click", ".ss-decide", (e) => {
			const $b = $(e.currentTarget), approve = +$b.attr("data-approve");
			ss.call(JOIN + "decide", { name: $b.attr("data-name"), approve }, { btn: $b[0] }).then(() => {
				frappe.show_alert({ message: approve ? __("Approved") : __("Rejected"), indicator: approve ? "green" : "orange" });
				load();
			});
		});
		load();
	}

	// once a tab has been swiped to here: the tabs either side of the one on show, built out of sight while nothing
	// else happens, so a swipe finds them ready and moves at once
	build_beside(tab) {
		if (!this.swiped) return;
		const order = this.$tabs.find(".ss-tab:visible").map((i, t) => $(t).data("tab")).get(), i = order.indexOf(tab);
		ss.idle(400).then(() => {
			if (this.tab !== tab) return;
			for (const t of [order[i - 1], order[i + 1]]) if (t && !this.panes[t] && this.tab_allowed(t)) this.make_pane(t).$el.hide();
		});
	}

	show_tab(tab) {
		const before = this.tab, order = this.$tabs.find(".ss-tab").map((i, t) => $(t).data("tab")).get();
		this.tab = tab;
		ss.activate_tab(this.$tabs, ($t) => $t.data("tab") === tab);
		for (const [k, p] of Object.entries(this.panes)) p.$el.toggle(k === tab);
		if (!this.panes[tab]) {
			this.make_pane(tab);
		} else if (this.panes[tab].refresh) {
			this.panes[tab].refresh();
		}
		// another tab (by its own button or a link in a tab): it slides in from its side, from the tabs' top if below
		if (before && before !== tab) {
			ss.slide_in(this.panes[tab].$el, order.indexOf(tab) > order.indexOf(before));
			const gap = this.panes[tab].$el[0].getBoundingClientRect().top - this.$tabs[0].getBoundingClientRect().bottom;
			const main = document.querySelector(".main-section");
			const scroller = main && main.scrollHeight > main.clientHeight ? main : document.scrollingElement;
			// a widget or a link took him there (asked for on 2026-11-16: show where it is going): the page glides up
			// to the tabs and the tab it went to lights up, so he sees which one he is on now
			const guided = !this.by_tab;
			if (gap < 0) guided ? scroller.scrollBy({ top: gap, behavior: "smooth" }) : (scroller.scrollTop += gap);
			if (guided) {
				const t = this.$tabs.find(".ss-tab").filter((i, x) => $(x).data("tab") === tab)[0];
				if (t) {
					t.classList.remove("ss-tab-arrive");
					void t.offsetWidth;  // to play again
					t.classList.add("ss-tab-arrive");
					t.addEventListener("animationend", () => t.classList.remove("ss-tab-arrive"), { once: true });
					t.scrollIntoView && t.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "center" });
				}
				const el = this.panes[tab].$el[0];
				el.classList.remove("ss-pane-arrive");
				void el.offsetWidth;
				el.classList.add("ss-pane-arrive");
				clearTimeout(this.arrive_timer);
				this.arrive_timer = setTimeout(() => el.classList.remove("ss-pane-arrive"), 1800);
			}
		}
		this.by_tab = false;
		if (tab !== "settings") this.settings_focus = null;  // a gear tap that never got to the settings
		this.build_beside(tab);
		this.fab = this.panes[tab].fab;
		this.$fab.toggle(!!this.fab);
		this.want_new = ss.take_new();  // came from a "+ Add": open its sheet
		this.add_wanted();
	}

	// Pull to refresh: the class head and the tab on show loaded again. The tab is built anew out of sight and takes
	// the old one's place once its data is in, so nothing on screen empties or blinks.
	refresh() {
		const klass = this.klass, tab = this.tab, old = this.panes[tab];
		if (!klass || !old) return;
		if (!this.place) {
			ss.call(HUB + "get_class", { klass }).then((c) => {
				if (klass !== this.klass) return;
				this.c = c;
				this.render_head();
			});
		}
		const $el = this.shell().hide().insertAfter(old.$el);
		const pane = { $el, want_view: old.view };
		this.build_into(tab, $el, pane, true);
		ss.idle(300).then(() => {
			if (this.panes[tab] !== old) return $el.remove();
			old.$el.remove();
			this.panes[tab] = pane;
			$el.toggle(this.tab === tab);
			if (this.tab === tab) {
				this.fab = pane.fab;
				this.$fab.toggle(!!this.fab);
			}
		});
	}

	add_wanted() {
		const pane = this.panes[this.tab] || {};
		const fn = (pane.intents || {})[this.want_new] || this.fab;
		if (!this.want_new || !fn) return;
		this.want_new = null;
		fn();
	}

	// The picker (asked for on 2026-11-16): a tree from the top the user stands at, opened one level at a time, so a
	// church admin no longer gets every class of his church at once. A church opens to an "Open the whole church" button
	// (when he may open it whole) and its services; a service to "Open the whole service" and its classes. One church he
	// can't open whole is skipped (a service leader starts at his services), and so is one such service; a servant with
	// a few classes and nothing above them keeps the short list. Each kind has its own colour: churches green, services
	// amber, the "Open the whole…" buttons solid green, classes plain. A search finds any class by its name.
	pick_class() {
		const esc = ss.esc, I = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
		const ICON = {
			church: I('<path d="M12 2v4M10 4h4"/><path d="m6 10 6-4 6 4"/><path d="M6 10v11h12V10"/><path d="M10 21v-5a2 2 0 0 1 4 0v5"/>'),
			activity: I('<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>'),
			service: I('<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>'),
			klass: I('<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>'),
			open: I('<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>'),
			chev: I('<path d="m6 9 6 6 6-6"/>'),
		};
		const can_open = new Set(this.places.map((p) => p.name));
		const title_of = (name) => (this.find_place(name) || {}).title;
		// church → activity (Sons of Light's: Sunday School, Bible study…; asked for on 2026-11-28) → service → classes,
		// services and classes in the order the server gave, activities in Sons of Light's order
		const tree = new Map();
		const church = (name, title) => tree.get(name) || tree.set(name, { name, title: title || name, activities: new Map() }).get(name);
		const activity = (ch, x) => {
			const key = x.activity || "";
			return ch.activities.get(key) || ch.activities.set(key, { name: key, title: x.activity_title || __("Other"),
				order: x.activity ? (x.activity_order ?? 10 ** 6) : 10 ** 7, services: new Map() }).get(key);
		};
		for (const p of this.places) {
			if (p.level === "Church") church(p.name, p.title);
			if (p.level === "Service" && p.church) activity(church(p.church, p.church_title), p).services.set(p.name, { name: p.name, title: p.title, classes: [] });
		}
		for (const c of this.classes) {
			const ch = church(c.church || "", c.church_title || title_of(c.church) || __("Other"));
			const ac = [...ch.activities.values()].find((a) => a.services.has(c.service || "")) || activity(ch, c);
			if (!ac.services.has(c.service || "")) ac.services.set(c.service || "", { name: c.service || "", title: c.service_title || title_of(c.service) || __("Other"), classes: [] });
			ac.services.get(c.service || "").classes.push(c);
		}
		const activities_of = (ch) => [...ch.activities.values()].sort((a, b) => a.order - b.order);
		const services_of = (ch) => activities_of(ch).flatMap((a) => [...a.services.values()]);
		const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;
		const leaf = (c, sub) => `<div class="ss-tleaf ${c.name === this.klass ? "on" : ""}" data-key="${esc(c.name)}">
			<span class="ss-tic">${ICON.klass}</span><span class="ss-tname">${esc(c.title)}${sub ? `<span class="ss-tsub">${esc(sub)}</span>` : ""}</span>
			${c.mine ? `<span class="ss-badge ss-mine">${__("Your class")}</span>` : ""}${c.name === this.klass ? `<span class="ss-tcheck">✓</span>` : ""}</div>`;
		const open_btn = (name, label) => can_open.has(name)
			? `<button type="button" class="ss-topen ${name === this.klass ? "on" : ""}" data-key="${esc(name)}">${ICON.open}<span>${label}</span>${name === this.klass ? `<span class="ss-tcheck">✓</span>` : ""}</button>` : "";
		// closed at first: the top level only, opened by a tap (what is open now is marked ✓ inside)
		const opened = new Set();
		const service_node = (sv) => {
			const key = "s:" + sv.name, on = opened.has(key);
			return `<div class="ss-tbranch">
				<div class="ss-tnode service ${on ? "open" : ""}" data-toggle="${esc(key)}"><span class="ss-tic">${ICON.service}</span>
					<span class="ss-tname">${esc(sv.title)}</span><span class="ss-tcount">${esc(count(sv.classes.length, __("class"), __("classes")))}</span><span class="ss-tchev">${ICON.chev}</span></div>
				${on ? `<div class="ss-tchildren">${open_btn(sv.name, __("Open the whole service"))}${sv.classes.map((c) => leaf(c)).join("")}</div>` : ""}
			</div>`;
		};
		const activity_node = (ch, ac) => {
			const key = "a:" + ch.name + ":" + ac.name, on = opened.has(key);
			return `<div class="ss-tbranch">
				<div class="ss-tnode activity ${on ? "open" : ""}" data-toggle="${esc(key)}"><span class="ss-tic">${ICON.activity}</span>
					<span class="ss-tname">${esc(ac.title)}</span><span class="ss-tcount">${esc(count(ac.services.size, __("service"), __("services")))}</span><span class="ss-tchev">${ICON.chev}</span></div>
				${on ? `<div class="ss-tchildren">${[...ac.services.values()].map(service_node).join("")}</div>` : ""}
			</div>`;
		};
		const church_node = (ch) => {
			const key = "c:" + ch.name, on = opened.has(key);
			return `<div class="ss-tbranch">
				<div class="ss-tnode church ${on ? "open" : ""}" data-toggle="${esc(key)}"><span class="ss-tic">${ICON.church}</span>
					<span class="ss-tname">${esc(ch.title)}</span><span class="ss-tcount">${esc(count(ch.activities.size, __("activity"), __("activities")))}</span><span class="ss-tchev">${ICON.chev}</span></div>
				${on ? `<div class="ss-tchildren">${open_btn(ch.name, __("Open the whole church"))}${activities_of(ch).map((ac) => activity_node(ch, ac)).join("")}</div>` : ""}
			</div>`;
		};
		const top = () => {
			const churches = [...tree.values()];
			if (churches.length === 1 && !can_open.has(churches[0].name)) {
				const services = services_of(churches[0]);
				if (services.length === 1 && !can_open.has(services[0].name)) return services[0].classes.map((c) => leaf(c)).join("");
				const acts = activities_of(churches[0]);
				return acts.length > 1 ? acts.map((ac) => activity_node(churches[0], ac)).join("") : services.map(service_node).join("");
			}
			return churches.map(church_node).join("");
		};
		const found = (q) => {
			const hits = this.classes.filter((c) => (c.title || "").toLowerCase().includes(q));
			const places = this.places.filter((p) => (p.title || "").toLowerCase().includes(q));
			return places.map((p) => open_btn(p.name, p.title)).join("")
				+ hits.map((c) => leaf(c, [c.church_title, c.service_title].filter(Boolean).join(" · "))).join("")
				|| ss.empty(__("No class found."));
		};
		const html = `<div class="ss-tree">
			<input type="search" class="form-control ss-tree-search" placeholder="${esc(__("Search for a class"))}">
			<div class="ss-tree-body">${top()}</div></div>`;
		const d = ss.sheet({ title: this.places.length ? __("Choose a church, service or class") : __("Choose a class"), html });
		const $body = d.$wrapper.find(".ss-tree-body");
		const draw = () => {
			const q = (d.$wrapper.find(".ss-tree-search").val() || "").trim().toLowerCase();
			$body.html(q ? found(q) : top());
		};
		d.$wrapper.on("input", ".ss-tree-search", draw);
		d.$wrapper.on("click", "[data-toggle]", (e) => {
			const key = $(e.currentTarget).attr("data-toggle");
			if (opened.has(key)) opened.delete(key);
			else opened.add(key);
			draw();
		});
		d.$wrapper.on("click", "[data-key]", (e) => {
			d.hide();
			this.go($(e.currentTarget).attr("data-key"));
		});
	}

	note_cannot(text) {
		return `<p class="ss-note warn">${ss.esc(text)}</p>`;
	}

	// ---- Attendance ----
	build_attendance($el) {
		if (this.c.can.record_attendance) new ss.Attendance({ parent: $el, klass: this.klass });
		else $el.html(this.note_cannot(__("You can't record attendance in this class.")));
	}

	// ---- Points: each tap on a student is a point for him, − takes one back, a hold sets any amount; one Save gives
	// each his own (asked for on 2026-11-04: quicker than choosing students, then the points) ----
	// ---- Points: two views (2026-11-20): the students' points (opens first) and the gifts (Gifts, when the class has
	// them on); each is built the first time it is shown, and the + button follows the one on show ----
	build_points($el, pane) {
		const gifts_on = !(this.c.features && this.c.features.gifts === false);
		const badges_on = !(this.c.features && this.c.features.badges === false);  // Badges (2026-11-28)
		pane.view = "points";
		$el.html(`<div class="ss-scope ss-points-views" ${gifts_on || badges_on ? "" : 'style="display:none"'}></div><div class="ss-pv" data-v="points"></div><div class="ss-pv" data-v="gifts" style="display:none"></div><div class="ss-pv" data-v="badges" style="display:none"></div>`);
		const subs = {};
		const sub = (v) => {
			if (!subs[v]) {
				subs[v] = {};
				const $s = $el.find(`.ss-pv[data-v="${v}"]`);
				v === "points" ? this.build_student_points($s, subs[v]) : v === "gifts" ? this.build_gifts($s, subs[v], pane) : this.build_badges($s, subs[v], pane);
			}
			return subs[v];
		};
		const show = (v) => {
			pane.view = v;
			$el.find(".ss-pv").each((i, x) => $(x).toggle(x.dataset.v === v));
			const fresh = !subs[v], cur = sub(v);
			if (!fresh && cur.refresh) cur.refresh();
			pane.fab = cur.fab || null;
			if (this.tab === "points") { this.fab = pane.fab; this.$fab.toggle(!!this.fab); }
		};
		if (gifts_on || badges_on) new ss.Chips({ parent: $el.find(".ss-points-views"), value: "points",
			options: [{ value: "points", label: __("Student points") }, ...(gifts_on ? [{ value: "gifts", label: __("Gifts") }] : []),
				...(badges_on ? [{ value: "badges", label: __("Badges") }] : [])],
			on_change: function (v) { if (!v) return this.set(pane.view); show(v); } });
		pane.refresh = () => { const cur = subs[pane.view]; cur && cur.refresh && cur.refresh(); };
		show("points");
	}

	build_student_points($el, pane) {
		const can = this.c.can;
		pane.counts = new Map();  // student → points to give (minus: to take)
		const step = can.award_points ? 1 : -1;  // one who may only take points takes one a tap
		const ok = (n) => (n > 0 ? can.award_points : n < 0 ? can.deduct_points : true);
		$el.html(`
			${can.award_points || can.deduct_points ? `<div class="ss-toolbar">
				<md-filled-tonal-button type="button" class="ss-pick-all sm">${signed(step)} ${__("everyone")}</md-filled-tonal-button>
				<md-filled-tonal-button type="button" class="ss-pick-none sm">${__("Clear")}</md-filled-tonal-button>
				<span class="ss-note" style="margin:0">${__("Tap a student for a point, hold and slide for any amount")}</span>
			</div>` : ""}
			<div class="ss-grid ss-pts"></div>
			<div class="ss-bar hidden">
				<span class="ss-bar-text"></span>
				<md-filled-tonal-button type="button" class="ss-pick-none sm">${__("Clear")}</md-filled-tonal-button>
				<md-filled-button type="button" class="ss-give sm">${__("Save")}</md-filled-button>
			</div>
			<div class="ss-section-title" ${this.c.features && this.c.features.class_points === false ? 'style="display:none"' : ""}>${__("Class points")}: <span class="ss-class-total"></span>
				${can.manage_class_points ? `<md-filled-tonal-button type="button" class="ss-give-class sm">${__("Add")}</md-filled-tonal-button>` : ""}</div>
			<div class="ss-rows ss-class-recent"></div>
			<div class="ss-section-title">${__("Latest entries")}</div>
			<div class="ss-rows ss-recent"></div>
			<div class="ss-competitions"></div>`);
		const $grid = (pane.$grid = ss.guard_links($el.find(".ss-grid")));
		// iOS decides at the start of a touch whether the page may scroll under it: this listener has to exist before the
		// finger lands, and stops the scroll only while a fan is open
		if (!window.ss_fan_guard) {
			window.ss_fan_guard = true;
			document.addEventListener("touchmove", (e) => { if (window.ss_fan_open && e.cancelable) e.preventDefault(); }, { capture: true, passive: false });
		}
		const card = (s) => {
			const n = pane.counts.get(s.student) || 0;
			return ss.card({
				key: s.student, image: s.image, name: s.full_name, on: !!n,
				attrs: n ? `data-count="${signed(n)}"${n < 0 ? ' data-neg' : ""}` : "",
				title: ss.esc(s.full_name),  // plain: a tap on the name counts, it doesn't open his page (asked 2026-11-01)
				badge: `<span class="ss-badge ${s.points > 0 ? "blue" : ""}">${__("{0} pts", [s.points])}</span>`
					+ (n ? `<span class="ss-pt-dec" role="button" aria-label="${signed(-step)}">${step > 0 ? "−" : "+"}</span>` : ""),
			});
		};
		// the bar under the grid (cheap: runs on every tap)
		const bar = () => {
			const who = [...pane.counts.values()].filter(Boolean);
			const total = who.reduce((a, b) => a + b, 0);
			$el.find(".ss-bar").toggleClass("hidden", !who.length);
			$el.find(".ss-bar-text").text(`${who.length === 1 ? __("1 student") : __("{0} students", [who.length])} · ${__("{0} pts", [signed(total)])}`);
		};
		// a tap changes one card only: repaint it alone, so quick taps keep up (asked 2026-11-10)
		const touch = (k) => {
			const s = pane.m.students.find((x) => x.student === k), el = [...$grid[0].children].find((c) => c.dataset.key === k);
			if (!s || !el) return draw();
			// in place: no new elements, no photo reloaded, only the few things that changed
			const n = pane.counts.get(k) || 0, badge = el.lastElementChild, dec = badge.querySelector(".ss-pt-dec");
			el.classList.toggle("on", !!n);
			n ? el.setAttribute("data-count", signed(n)) : el.removeAttribute("data-count");
			n < 0 ? el.setAttribute("data-neg", "") : el.removeAttribute("data-neg");
			if (n && !dec) badge.insertAdjacentHTML("beforeend", `<span class="ss-pt-dec" role="button" aria-label="${signed(-step)}">${step > 0 ? "−" : "+"}</span>`);
			else if (!n && dec) dec.remove();
			bar();
		};
		const draw = () => {
			const m = pane.m;
			ss.morph($grid, m.students.length ? m.students.map(card).join("") : ss.empty(__("No active students in this class.")));
			bar();
			$el.find(".ss-class-total").text(m.class_points);
			const entry = (r, doctype) => {
				const struck = r.reversed_by ? "text-decoration:line-through;opacity:.6" : "";
				return ss.row({
					key: `${doctype}|${r.name}`,
					title: `<span style="${struck}">${doctype === STUDENT_POINTS ? ss.link(STUDENT, r.student, r.student_name) : ss.esc(r.reason || __("Class points"))}</span>`,
					sub: [doctype === STUDENT_POINTS ? r.reason : "", r.by, ss.date(r.transaction_date),
						r.reverses ? __("correction") : "", r.reversed_by ? __("reversed") : ""].filter(Boolean).map(ss.esc).join(" · "),
					end: `<span class="${r.points > 0 ? "ss-plus" : "ss-minus"}" style="${struck}">${signed(r.points)}</span>`,
				});
			};
			ss.morph($el.find(".ss-recent"), m.recent.map((r) => entry(r, STUDENT_POINTS)).join("") || ss.empty(__("No points yet.")));
			ss.morph($el.find(".ss-class-recent"), m.class_recent.map((r) => entry(r, "Class Points")).join("") || ss.empty(__("No class points yet.")))
				.toggle(this.c.features.class_points !== false && (m.class_recent.length > 0 || !!can.award_points));
		};
		const load = () => ss.call(HUB + "get_points", { klass: this.klass }).then((m) => {
			pane.m = m;
			const here = new Set(m.students.map((s) => s.student));
			for (const k of [...pane.counts.keys()]) if (!here.has(k)) pane.counts.delete(k);
			draw();
		});
		const unit = { "Attendance rate": "%", "Follow-up completion": "%" };
		const competitions = () => ss.call(HUB + "get_competitions", { klass: this.klass }).then((list) => {
			ss.morph($el.find(".ss-competitions"), list.length ? `<div class="ss-section-title">${__("Competitions")}</div><div class="ss-rows">${list.map((c) => {
				const ours = c.rows.filter((r) => r.mine);
				return ss.row({
					key: c.name, static: true, title: ss.link("Class Competition", c.name, c.title),
					sub: ss.esc([__(c.metric), __(c.status), __("until {0}", [ss.date(c.end_date)])].join(" · "))
						+ `<div class="ss-pills">${c.rows.slice(0, 5).map((r) => `<span class="indicator-pill ${r.mine ? "blue" : "gray"}">${r.rank}. ${ss.esc(r.title)} ${r.score}${unit[c.metric] || ""}</span>`).join("")}</div>`,
					end: ours.length ? `<span class="ss-badge blue">#${ours[0].rank}</span>` : "",
				});
			}).join("")}</div>` : "");
		});
		pane.refresh = () => { load(); competitions(); };
		competitions();
		const add = (k, by) => {
			const n = (pane.counts.get(k) || 0) + by;
			if (!ok(n)) return;
			n ? pane.counts.set(k, n) : pane.counts.delete(k);
			touch(k);
		};
		if (can.award_points || can.deduct_points) {
			// a tap: one point (− on the card: one back); a hold (half a second): the amount sheet
			let hold, held = false;
			$grid.on("click", ".ss-pt-dec", (e) => { e.stopPropagation(); add($(e.currentTarget).closest(".ss-card").attr("data-key"), -step); });
			$grid.on("click", ".ss-card", (e) => {
				if (held) return (held = false);
				add($(e.currentTarget).attr("data-key"), step);
				navigator.vibrate && navigator.vibrate(8);
			});
			$grid.on("pointerdown", ".ss-card", (e) => {
				clearTimeout(hold);
				held = false;  // a hold ends over the fan, so no click on the card comes to clear it
				if ($(e.target).closest(".ss-pt-dec").length) return;
				const k = $(e.currentTarget).attr("data-key"), at = { x: e.clientX, y: e.clientY };
				hold = setTimeout(() => { held = true; this.points_amount(pane, k, ok, touch, at); }, 500);
			});
			$grid.on("pointerup pointerleave pointercancel", ".ss-card", () => clearTimeout(hold));
			$grid.on("contextmenu", ".ss-card", (e) => e.preventDefault());
		}
		$el.find(".ss-pick-all").on("click", () => { pane.m.students.forEach((s) => add(s.student, step)); });
		$el.find(".ss-pick-none").on("click", () => { pane.counts.clear(); draw(); });
		$el.find(".ss-give").on("click", (e) => this.save_points(pane, $(e.currentTarget), load));
		$el.find(".ss-give-class").on("click", () => this.class_points_sheet(load));
		ss.guard_links($el.find(".ss-recent, .ss-class-recent")).on("click", ".ss-row", (e) => {
			const [doctype, name] = $(e.currentTarget).attr("data-key").split("|");
			const list = doctype === STUDENT_POINTS ? pane.m.recent : pane.m.class_recent;
			this.entry_sheet(doctype, list.find((r) => r.name === name), load);
		});
		load();
	}

	// one student's amount, from a hold on his card: a hand fan opens round the finger, + on its upper half and − on the
	// lower; while the finger stays down it points at a number, and lifting it chooses that one (asked 2026-11-10).
	// Lifting on the middle chooses zero. Touch events carry it (they are what iOS delivers reliably).
	points_amount(pane, key, ok, touch, at) {
		const can = this.c.can, now = pane.counts.get(key) || 0;
		const nums = [1, 2, 3, 5, 10, 15, 20], R = 104, B = 42, size = 2 * (R + B / 2) + 8, half = size / 2;
		const cx = Math.max(half + 4, Math.min(innerWidth - half - 4, at.x)), cy = Math.max(half + 4, Math.min(innerHeight - half - 4, at.y));
		const arc = (sign) => nums.map((n, i) => {
			const a = Math.PI - (Math.PI * (i + 0.5)) / nums.length, v = sign * n;  // left → right, small to big
			const x = half + R * Math.cos(a), y = half - sign * R * Math.sin(a);
			return `<button type="button" tabindex="-1" class="ss-fan-n ${sign > 0 ? "plus" : "minus"} ${v === now ? "sel" : ""}" data-n="${v}"
				style="left:${x - B / 2}px;top:${y - B / 2}px">${signed(v)}</button>`;
		}).join("");
		const $fan = $(`<div class="ss-fan-wrap"><div class="ss-fan" style="width:${size}px;height:${size}px;left:${cx - half}px;top:${cy - half}px">
			<div class="ss-fan-hub"></div>${can.award_points ? arc(1) : ""}${can.deduct_points ? arc(-1) : ""}</div></div>`).appendTo(document.body);
		const hub = $fan.find(".ss-fan-hub")[0];
		let pick = null;
		// the finger points by direction, not by landing on a button: above the middle is +, below is −, and how far round
		// the half circle it is says which number, near or far from the fan alike. The middle itself chooses nothing.
		const point = (x, y) => {
			const dx = x - cx, dy = y - cy;
			let v = 0;  // the middle is zero: lifting there clears his points
			if (Math.hypot(dx, dy) > 30) {
				const sign = can.award_points && can.deduct_points ? (dy < 0 ? 1 : -1) : can.award_points ? 1 : -1;
				const a = Math.atan2(-sign * Math.abs(dy), dx);  // 0 (right) … π (left)
				const i = Math.max(0, Math.min(nums.length - 1, Math.floor(((Math.PI - Math.abs(a)) / Math.PI) * nums.length)));
				v = sign * nums[i];
			}
			if (v === pick) return;
			$fan.find(".ss-fan-n.hot").removeClass("hot");
			pick = v;
			if (v) $fan.find(`.ss-fan-n[data-n="${v}"]`).addClass("hot");
			navigator.vibrate && navigator.vibrate(5);
			hub.textContent = v ? signed(v) : "0";
			hub.className = "ss-fan-hub" + (v > 0 ? " plus" : v < 0 ? " minus" : "");
		};
		const at_ = (e) => (e.changedTouches && e.changedTouches[0]) || e;
		const move = (e) => {
			if (e.type === "touchmove" && e.cancelable) e.preventDefault();  // the finger points: the page must not scroll
			if (e.type === "pointermove" && e.pointerType !== "mouse") return;  // a finger is followed by touchmove
			point(at_(e).clientX, at_(e).clientY);
		};
		const end = (e) => {
			if (e.type === "pointerup" && e.pointerType !== "mouse") return;
			if (e.type === "pointercancel") return;  // iOS cancels the pointer under a long press; touchend still comes
			if (e.type === "touchend" || e.type === "pointerup") {
				point(at_(e).clientX, at_(e).clientY);
				if (pick !== null) {
					pick === 0 || pick === now ? pane.counts.delete(key) : pane.counts.set(key, pick);
					touch(key);
				}
			}
			for (const t of ["pointermove", "pointerup", "pointercancel", "touchmove", "touchend", "touchcancel"]) document.removeEventListener(t, t.includes("move") ? move : end, true);
			window.ss_fan_open = false;
			$fan.remove();
		};
		for (const t of ["pointermove", "pointerup", "pointercancel", "touchmove", "touchend", "touchcancel"])
			document.addEventListener(t, t.includes("move") ? move : end, { capture: true, passive: false });
		window.ss_fan_open = true;
		point(at.x, at.y);
	}

	// one call per amount (give_points gives one amount to many), then the counts are cleared
	save_points(pane, $btn, done) {
		const by = {};
		for (const [k, n] of pane.counts) (by[n] = by[n] || []).push(k);
		$btn.prop("disabled", true);
		Promise.all(Object.entries(by).map(([n, students]) => ss.call(HUB + "give_points", { klass: this.klass, points: +n, students })))
			.then(() => {
				frappe.show_alert({ message: __("Saved"), indicator: "green" });
				pane.counts.clear();
				done();
				this.refresh_head();
			})
			.finally(() => $btn.prop("disabled", false));
	}

	// the class's own points (chips, or another amount)
	class_points_sheet(done) {
		const can = this.c.can;
		const amounts = [
			...(can.award_points ? [1, 2, 3, 5, 10].map((n) => ({ value: n, label: signed(n), cls: "plus" })) : []),
			...(can.deduct_points ? [-1, -2, -5].map((n) => ({ value: n, label: signed(n), cls: "minus" })) : []),
		];
		ss.sheet({
			title: __("Points for {0}", [this.c.title]),
			fields: [
				{ fieldname: "amount", fieldtype: "Chips", label: __("Points"), options: amounts },
				{ fieldname: "other", fieldtype: "Int", label: __("Or another amount"), description: __("Use a minus sign to deduct") },
			],
			primary_label: __("Save"),
			primary: (v, d) => {
				const points = v.other || v.amount;
				if (!points) return frappe.msgprint(__("Choose how many points."));
				// today, with no reason asked (2026-11-03)
				ss.call(HUB + "give_class_points", { klass: this.klass, points }, { btn: d.get_primary_btn() }).then(() => {
					d.hide();
					frappe.show_alert({ message: __("Saved"), indicator: "green" });
					done();
					this.refresh_head();
				});
			},
		});
	}

	// one entry: what it was, and Reverse (a correcting entry; the ledger is never edited)
	entry_sheet(doctype, r, done) {
		const can_reverse = (doctype === STUDENT_POINTS ? this.c.can.reverse_points : this.c.can.manage_class_points) && !r.reversed_by && !r.reverses;
		ss.sheet({
			title: `${signed(r.points)} · ${doctype === STUDENT_POINTS ? r.student_name : __("Class points")}`,
			fields: [
				{ fieldname: "info", fieldtype: "HTML" },
				...(can_reverse ? [{ fieldname: "reason", fieldtype: "Small Text", label: __("Why reverse it?") }] : []),
			],
			primary_label: can_reverse ? __("Reverse") : undefined,
			primary: can_reverse ? (v, d) => ss.call(HUB + "reverse_points", { doctype, name: r.name, reason: v.reason }, { btn: d.get_primary_btn() })
				.then(() => { d.hide(); frappe.show_alert({ message: __("Reversed"), indicator: "green" }); done(); this.refresh_head(); }) : undefined,
		}).fields_dict.info.$wrapper.html(`<div class="ss-history">
			<div>${__("Entry")}: ${ss.link(doctype, r.name)}</div>
			${r.reason ? `<div>${__("Reason")}: ${ss.esc(r.reason)}</div>` : ""}
			<div>${__("By")}: ${ss.esc(r.by || "")} · ${ss.date(r.transaction_date)}</div>
			${r.reverses ? `<div>${__("Corrects")}: ${ss.link(doctype, r.reverses)}</div>` : ""}
			${r.reversed_by ? `<div>${__("Reversed by")}: ${ss.link(doctype, r.reversed_by)}</div>` : ""}
		</div>`);
	}

	refresh_head() {
		ss.call(HUB + "get_class", { klass: this.klass }).then((c) => { this.c = c; this.render_head(); });
	}

	// ---- Gifts (gifts.py, asked for on 2026-11-20): what the students can get with their points in this class. Three
	// views: the listings (+ adds one), the requests waiting (deliver or refuse; then the history, where a delivered
	// gift can be taken back), and getting a gift for a student who has no app ----
	build_gifts($el, pane, outer) {
		pane.view = pane.view || "items";
		$el.html(`<div class="ss-scope"></div><div class="ss-gift-body"></div>`);
		const $body = ss.guard_links($el.find(".ss-gift-body"));
		const views = () => [{ value: "items", label: __("Listings") },
			{ value: "requested", label: pane.m && pane.m.waiting.length ? `${__("Requested")} (${pane.m.waiting.length})` : __("Requested") },
			{ value: "get", label: __("Get for a student") }];
		pane.switch = new ss.Chips({ parent: $el.find(".ss-scope"), value: pane.view, options: views(),
			on_change: (v) => { if (!v) return pane.switch.set(pane.view); pane.view = v; draw(); } });
		const pts = (n) => __("{0} pts", [n]);
		const STATUS = { Requested: ["orange", __("Waiting")], Delivered: ["green", __("Delivered")], Refused: ["red", __("Refused")],
			Cancelled: ["", __("Cancelled")], Returned: ["red", __("Returned")] };
		const badge = (st) => `<span class="ss-badge ${STATUS[st][0]}">${STATUS[st][1]}</span>`;
		const fab = () => {
			pane.fab = pane.view === "items" && pane.m && pane.m.can.manage ? () => this.gift_sheet(null, load) : null;
			if (outer && outer.view === "gifts") outer.fab = pane.fab;
			if (this.tab === "points" && outer && outer.view === "gifts") { this.fab = pane.fab; this.$fab.toggle(!!this.fab); }
		};
		const req_row = (r, end) => ss.row({ key: r.name, image: r.image || null, name: r.gift_name,
			title: `${ss.esc(r.gift_name)} · ${ss.link(STUDENT, r.student, r.student_name)}`,
			sub: [pts(r.points), r.day, r.for_student ? __("got by a servant") : "", r.note || ""].filter(Boolean).map((x) => ss.esc(x)).join(" · "),
			end });
		const draw = () => {
			const m = pane.m;
			if (!m) return;
			pane.switch.options = views().map((o) => ({ ...o }));
			pane.switch.render();
			fab();
			if (pane.view === "items") {
				ss.morph($body, `<p class="ss-note">${__("These gifts are for every class of the service.")}</p>` + (m.can.manage ? "" : `<p class="ss-note">${__("Only the servants chosen in the service settings add or change gifts.")}</p>`)
					+ (m.items.length ? `<div class="ss-grid ss-gift-grid">${m.items.map((g) => ss.card({ key: g.name, image: g.image, name: g.item_name,
						title: ss.esc(g.item_name), on: false,
						badge: `<span class="ss-badge blue">${pts(g.points)}</span>${g.is_active ? "" : ` <span class="ss-badge">${__("Hidden")}</span>`}` })).join("")}</div>`
					: ss.empty(__("No gifts yet. Add the first with +."))));
			} else if (pane.view === "requested") {
				const act = (r) => m.can.handle ? `<md-filled-button type="button" class="sm" data-act="deliver" data-req="${r.name}">${__("Hand over")}</md-filled-button>
					<md-filled-tonal-button type="button" class="sm" data-act="refuse" data-req="${r.name}">${__("Refuse")}</md-filled-tonal-button>` : badge(r.status);
				const back = (r) => r.status === "Delivered" && m.can.handle
					? `${badge(r.status)} <md-filled-tonal-button type="button" class="sm" data-act="return" data-req="${r.name}">${__("Take back")}</md-filled-tonal-button>`
					: r.status === "Returned" && m.can.handle  // taken back by mistake: hand it over again (2026-11-20)
					? `${badge(r.status)} <md-filled-tonal-button type="button" class="sm" data-act="redo" data-req="${r.name}">${__("Hand over again")}</md-filled-tonal-button>`
					: badge(r.status);
				ss.morph($body, `${m.can.handle ? "" : `<p class="ss-note">${__("Only the servants chosen in the service settings can hand over or refuse gifts.")}</p>`}
					<div class="ss-rows ss-gift-rows">${m.waiting.map((r) => req_row(r, act(r))).join("") || ss.empty(__("No requests waiting."))}</div>
					<div class="ss-section-title">${__("History")}</div>
					<div class="ss-rows ss-gift-rows">${m.history.map((r) => req_row(r, back(r))).join("") || ss.empty(__("Nothing yet."))}</div>`);
			} else {
				const q = ($el.find(".ss-gift-search").val() || "").trim();
				if (!$el.find(".ss-gift-search").length) {
					$body.html(`<div class="ss-toolbar"><input class="form-control ss-search ss-gift-search" type="search" placeholder="${__("Search")}"></div>
						<p class="ss-note">${__("For a student without the app: choose him, then the gift. His points are taken now and it waits under Requested until it is handed over.")}</p><div class="ss-rows ss-gift-students"></div>`);
					$el.find(".ss-gift-search").on("input", draw);
				}
				const list = ss.fuzzy_filter(q, m.students, (s) => s.full_name || "");
				ss.morph($el.find(".ss-gift-students"), list.map((s) => ss.row({ key: s.student, image: s.image, name: s.full_name,
					title: ss.esc(s.full_name), end: `<span class="ss-badge ${s.points > 0 ? "blue" : ""}">${pts(s.points)}</span>` })).join("")
					|| ss.empty(q ? __("No match.") : __("No active students in this class.")));
			}
		};
		const load = () => ss.call(GIFTS + "get_gifts", { klass: this.klass }).then((m) => { pane.m = m; if (pane.view !== "get") $body.empty(); draw(); });
		pane.refresh = load;
		$body.on("click", ".ss-card", (e) => {
			if (!pane.m.can.manage) return;
			this.gift_sheet(pane.m.items.find((g) => g.name === $(e.currentTarget).attr("data-key")), load);
		});
		$body.on("click", "[data-act]", (e) => {
			e.stopPropagation();
			const $b = $(e.currentTarget), r = [...pane.m.waiting, ...pane.m.history].find((x) => x.name === $b.attr("data-req"));
			const action = $b.attr("data-act");
			const ask = {
				deliver: [__("{0} got {1}?", [r.student_name, r.gift_name]), __("It is marked delivered. It can still be taken back later."), __("Hand over"), false],
				refuse: [__("Refuse {0}?", [r.gift_name]), __("{0} points go back to {1}.", [r.points, r.student_name]), __("Refuse"), true],
				return: [__("Take {0} back?", [r.gift_name]), __("{0} points go back to {1}.", [r.points, r.student_name]), __("Take back"), true],
				redo: [__("Hand {0} over again?", [r.gift_name]), __("{0} points are taken from {1} again, if he still has them.", [r.points, r.student_name]), __("Hand over again"), false],
			}[action];
			ss.confirm({ title: ask[0], message: ask[1], yes: ask[2], danger: ask[3] }).then((ok) => ok
				&& ss.call(GIFTS + "act", { name: r.name, action }).then(load));
		});
		$body.on("click", ".ss-gift-students .ss-row", (e) => {
			const s = pane.m.students.find((x) => x.student === $(e.currentTarget).attr("data-key"));
			const items = pane.m.items.filter((g) => g.is_active);
			const d = ss.sheet({ title: __("A gift for {0}", [s.full_name]),
				html: `<p class="ss-note">${__("{0} has {1} points in this class.", [ss.esc(s.full_name), s.points])}</p>
					<div class="ss-rows ss-gift-rows">${items.map((g) => ss.row({ key: g.name, image: g.image || null, name: g.item_name, title: ss.esc(g.item_name),
						sub: s.points < g.points ? __("{0} more points needed", [g.points - s.points]) : "",
						end: `<span class="ss-badge ${s.points >= g.points ? "blue" : ""}">${pts(g.points)}</span>` })).join("")
						|| ss.empty(__("No gifts yet. Add the first with +."))}</div>` });
			d.$wrapper.on("click", ".ss-row", (ev) => {
				const g = items.find((x) => x.name === $(ev.currentTarget).attr("data-key"));
				if (s.points < g.points) return frappe.show_alert({ message: __("Not enough points."), indicator: "orange" });
				ss.confirm({ title: __("{0} for {1}?", [g.item_name, s.full_name]),
					message: __("{0} of his {1} points are taken.", [g.points, s.points]), yes: __("Get it") })
					.then((ok) => ok && ss.call(GIFTS + "request_gift", { gift: g.name, klass: this.klass, student: s.student }).then(() => {
						d.hide();
						frappe.show_alert({ message: __("Waiting under Requested until it is handed over."), indicator: "green" });
						load();
					}));
			});
		});
		load();
	}

	// ---- Badges (badges.py, asked for on 2026-11-28): the service's badges (+ makes one, a tap edits it) and the
	// students (a tap shows every badge: tap one he hasn't got to give it, one he has to take it back) ----
	build_badges($el, pane, outer) {
		pane.view = pane.view || "badges";
		$el.html(`<div class="ss-scope"></div><div class="ss-badge-body"></div>`);
		const $body = ss.guard_links($el.find(".ss-badge-body"));
		pane.switch = new ss.Chips({ parent: $el.find(".ss-scope"), value: pane.view,
			options: [{ value: "badges", label: __("Badges") }, { value: "give", label: __("Give to a student") }],
			on_change: (v) => { if (!v) return pane.switch.set(pane.view); pane.view = v; draw(); } });
		const pic = (b, size = 48) => b.image ? `<img src="${ss.esc(b.image)}" style="width:${size}px;height:${size}px;border-radius:50%;object-fit:cover;box-shadow:0 0 0 2px #f2c94c">`
			: `<span style="width:${size}px;height:${size}px;border-radius:50%;display:inline-grid;place-items:center;font-size:${Math.round(size / 2)}px;background:var(--subtle-fg);box-shadow:0 0 0 2px #f2c94c">🏅</span>`;
		const fab = () => {
			pane.fab = pane.view === "badges" && pane.m && pane.m.can.manage ? () => this.badge_sheet(null, load) : null;
			if (outer && outer.view === "badges") outer.fab = pane.fab;
			if (this.tab === "points" && outer && outer.view === "badges") { this.fab = pane.fab; this.$fab.toggle(!!this.fab); }
		};
		const draw = () => {
			const m = pane.m;
			if (!m) return;
			fab();
			if (pane.view === "badges") {
				$body.html(`<p class="ss-note">${__("These badges are for every class of the service.")}</p>`
					+ (m.can.manage ? "" : `<p class="ss-note">${__("Only servants who can give points add or give badges.")}</p>`)
					+ (m.badges.length ? `<div class="ss-rows">${m.badges.map((b) => `<div class="ss-row ss-badge-item" data-key="${ss.esc(b.name)}" style="display:flex;align-items:center;gap:12px;cursor:pointer">
						${pic(b)}<div style="flex:1;min-width:0"><div style="font-weight:600">${ss.esc(b.badge_name)}</div>
						${b.description ? `<div class="text-muted small">${ss.esc(b.description)}</div>` : ""}</div>
						${b.is_active ? "" : `<span class="ss-badge">${__("Stopped")}</span>`}</div>`).join("")}</div>`
						: ss.empty(__("No badges yet. Add the first with +."))));
			} else {
				if (!$el.find(".ss-badge-search").length) {
					$body.html(`<div class="ss-toolbar"><input class="form-control ss-search ss-badge-search" type="search" placeholder="${__("Search")}"></div>
						<p class="ss-note">${__("Tap a student to give him a badge or take one back.")}</p><div class="ss-rows ss-badge-students"></div>`);
					$el.find(".ss-badge-search").on("input", draw);
				}
				const q = ($el.find(".ss-badge-search").val() || "").trim();
				const list = ss.fuzzy_filter(q, m.students, (s) => s.full_name || "");
				ss.morph($el.find(".ss-badge-students"), list.map((s) => ss.row({ key: s.student, image: s.image, name: s.full_name,
					title: ss.esc(s.full_name), end: `<span class="ss-badge ${s.badges.length ? "blue" : ""}">🏅 ${s.badges.length}</span>` })).join("")
					|| ss.empty(q ? __("No match.") : __("No active students in this class.")));
			}
		};
		const load = () => ss.call(BADGES + "get_badges", { klass: this.klass }).then((m) => {
			pane.m = m;
			if (pane.view !== "give") $body.empty();
			draw();
			if (pane.on_load) pane.on_load();
		});
		pane.refresh = load;
		$body.on("click", ".ss-badge-item", (e) => {
			if (!pane.m.can.manage) return;
			this.badge_sheet(pane.m.badges.find((b) => b.name === $(e.currentTarget).attr("data-key")), load);
		});
		$body.on("click", ".ss-badge-students .ss-row", (e) => {
			const key = $(e.currentTarget).attr("data-key");
			const s0 = pane.m.students.find((x) => x.student === key);
			const d = ss.sheet({ title: __("Badges of {0}", [s0.full_name]), html: `<div class="ss-rows ss-badge-pick"></div>` });
			const paint = () => {
				const s = pane.m.students.find((x) => x.student === key);
				const has = new Map(s.badges.map((g) => [g.badge, g]));
				const list = pane.m.badges.filter((b) => b.is_active || has.has(b.name));
				d.$wrapper.find(".ss-badge-pick").html(list.map((b) => {
					const g = has.get(b.name);
					return `<div class="ss-row" data-key="${ss.esc(b.name)}" style="display:flex;align-items:center;gap:12px;cursor:pointer">
						${pic(b, 40)}<div style="flex:1;min-width:0"><div style="font-weight:600">${ss.esc(b.badge_name)}</div>
						${g ? `<div class="text-muted small">${__("Given on {0}", [ss.esc(g.day)])}</div>` : ""}</div>
						${g ? `<span class="ss-badge green">✓ ${__("Has it")}</span>` : pane.m.can.manage ? `<md-filled-tonal-button type="button" class="sm">${__("Give")}</md-filled-tonal-button>` : ""}</div>`;
				}).join("") || ss.empty(__("No badges yet. Add the first with +.")));
			};
			pane.on_load = paint;
			d.$wrapper.on("hidden.bs.modal", () => { pane.on_load = null; });
			paint();
			d.$wrapper.on("click", ".ss-badge-pick .ss-row", (ev) => {
				if (!pane.m.can.manage) return;
				const s = pane.m.students.find((x) => x.student === key);
				const b = pane.m.badges.find((x) => x.name === $(ev.currentTarget).attr("data-key"));
				const g = s.badges.find((x) => x.badge === b.name);
				if (g) ss.confirm({ title: __("Take {0} back from {1}?", [b.badge_name, s.full_name]), danger: true, yes: __("Take back") })
					.then((ok) => ok && ss.call(BADGES + "take_back", { name: g.name, klass: this.klass }).then(load));
				else ss.call(BADGES + "give", { klass: this.klass, student: s.student, badge: b.name }).then(() => {
					frappe.show_alert({ message: __("{0} got {1}", [s.full_name, b.badge_name]), indicator: "green" });
					load();
				});
			});
		});
		load();
	}

	// a badge: its name, what it is for, and its picture; stopped (not given any more) or removed
	badge_sheet(b, done) {
		let image = b ? b.image : null;
		const d = ss.sheet({
			title: b ? b.badge_name : __("New badge"),
			fields: [
				{ fieldname: "photo", fieldtype: "HTML" },
				{ fieldname: "badge_name", fieldtype: "Data", label: __("Badge"), reqd: 1, default: b ? b.badge_name : "" },
				{ fieldname: "description", fieldtype: "Small Text", label: __("What it is for"), default: b ? b.description : "" },
				{ fieldname: "is_active", fieldtype: "Check", label: __("Can be given"), default: b ? b.is_active : 1 },
			],
			primary_label: __("Save"),
			primary: (v, d) => ss.call(BADGES + "save_badge", { klass: this.klass, name: b ? b.name : undefined, badge_name: v.badge_name,
				description: v.description, image, is_active: v.is_active }, { btn: d.get_primary_btn() }).then(() => { d.hide(); done(); }),
			secondary_label: b ? __("Remove") : undefined,
			secondary: b ? () => ss.confirm({ title: __("Remove {0}?", [b.badge_name]), danger: true, yes: __("Remove"),
				message: __("It is removed for every class of the service. Students who already have it keep it; it just can't be given any more.") })
				.then((ok) => ok && ss.call(BADGES + "delete_badge", { name: b.name, klass: this.klass }).then(() => { d.hide(); done(); })) : undefined,
		});
		const $p = d.fields_dict.photo.$wrapper;
		const paint = () => $p.html(`<div style="display:flex;align-items:center;gap:12px;margin-bottom:8px">
			${image ? `<img src="${ss.esc(image)}" style="width:72px;height:72px;border-radius:50%;object-fit:cover;box-shadow:0 0 0 3px #f2c94c">` : `<div style="width:72px;height:72px;border-radius:50%;display:grid;place-items:center;font-size:32px;background:var(--subtle-fg);box-shadow:0 0 0 3px #f2c94c">🏅</div>`}
			<md-filled-tonal-button type="button" class="sm ss-badge-photo">${image ? __("Change picture") : __("Add picture")}</md-filled-tonal-button></div>`);
		paint();
		$p.on("click", ".ss-badge-photo", () => {  // the phone's own picker, as for a gift's photo
			const input = Object.assign(document.createElement("input"), { type: "file", accept: "image/*" });
			input.addEventListener("change", () => {
				const file = input.files && input.files[0];
				if (!file) return;
				const $b = $p.find(".ss-badge-photo").prop("disabled", true);
				const fd = new FormData();
				fd.append("file", file, file.name || "badge.jpg");
				fd.append("is_private", 0);
				fd.append("folder", "Home/Attachments");
				fetch("/api/method/upload_file", { method: "POST", body: fd, headers: { "X-Frappe-CSRF-Token": frappe.csrf_token }, credentials: "same-origin" })
					.then((r) => r.json().then((j) => ({ ok: r.ok, j })))
					.then(({ ok, j }) => {
						if (!ok || !j.message) throw new Error("upload");
						image = j.message.file_url;
						paint();
					})
					.catch(() => { $b.prop("disabled", false); frappe.msgprint(__("The picture could not be uploaded. Try again.")); });
			});
			input.click();
		});
	}

	// a gift listing: its name, points and photo; shown to the students or hidden; removed (hidden if it was asked for)
	gift_sheet(g, done) {
		let image = g ? g.image : null;
		const d = ss.sheet({
			title: g ? g.item_name : __("New gift"),
			fields: [
				{ fieldname: "photo", fieldtype: "HTML" },
				{ fieldname: "item_name", fieldtype: "Data", label: __("Gift"), reqd: 1, default: g ? g.item_name : "" },
				{ fieldname: "points", fieldtype: "Int", label: __("Points"), reqd: 1, default: g ? g.points : null },
				{ fieldname: "is_active", fieldtype: "Check", label: __("Shown to the students"), default: g ? g.is_active : 1 },
			],
			primary_label: __("Save"),
			primary: (v, d) => ss.call(GIFTS + "save_item", { klass: this.klass, name: g ? g.name : undefined, item_name: v.item_name,
				points: v.points, image, is_active: v.is_active }, { btn: d.get_primary_btn() }).then(() => { d.hide(); done(); }),
			secondary_label: g ? __("Remove") : undefined,
			secondary: g ? () => ss.confirm({ title: __("Remove {0}?", [g.item_name]), danger: true, yes: __("Remove"),
				message: __("It is removed for every class of the service. If a student already asked for it, it is only hidden so the history keeps it.") })
				.then((ok) => ok && ss.call(GIFTS + "delete_item", { name: g.name, klass: this.klass }).then(() => { d.hide(); done(); })) : undefined,
		});
		const $p = d.fields_dict.photo.$wrapper;
		const paint = () => $p.html(`<div style="display:flex;align-items:center;gap:12px;margin-bottom:8px">
			${image ? `<img src="${ss.esc(image)}" style="width:72px;height:72px;border-radius:12px;object-fit:cover">` : `<div style="width:72px;height:72px;border-radius:12px;display:grid;place-items:center;font-size:32px;background:var(--subtle-fg)">🎁</div>`}
			<md-filled-tonal-button type="button" class="sm ss-gift-photo">${image ? __("Change photo") : __("Add photo")}</md-filled-tonal-button></div>`);
		paint();
		// the phone's own picker (camera or photos), sent straight to upload_file as the student photo is (ss_people.js):
		// Frappe's uploader failed in the app ("file_url or file_name must be set", 2026-11-20)
		$p.on("click", ".ss-gift-photo", () => {
			const input = Object.assign(document.createElement("input"), { type: "file", accept: "image/*" });
			input.addEventListener("change", () => {
				const file = input.files && input.files[0];
				if (!file) return;
				const $b = $p.find(".ss-gift-photo").prop("disabled", true);
				const fd = new FormData();
				fd.append("file", file, file.name || "gift.jpg");
				fd.append("is_private", 0);
				fd.append("folder", "Home/Attachments");
				fetch("/api/method/upload_file", { method: "POST", body: fd, headers: { "X-Frappe-CSRF-Token": frappe.csrf_token }, credentials: "same-origin" })
					.then((r) => r.json().then((j) => ({ ok: r.ok, j })))
					.then(({ ok, j }) => {
						if (!ok || !j.message) throw new Error("upload");
						image = j.message.file_url;
						paint();
					})
					.catch(() => { $b.prop("disabled", false); frappe.msgprint(__("The photo could not be uploaded. Try again.")); });
			});
			input.click();
		});
	}

	// ---- Follow-up: افتقادى (the students given to me) or باقى الفصل (the rest of the class, whom any servant may
	// follow up on his own). Each row has WhatsApp, call and ⋮. WhatsApp and call open the chat or the dialer and a
	// note row appears right under the student; ⋮ (or the row) opens a small menu. Everything for a follow-up is
	// written in that note row.
	build_followup($el, pane) {
		// the class setting "each servant follows up specific students" is off: no "My follow-up", the whole class opens
		const per_servant = !(this.c && this.c.features && this.c.features.servant_followup === false);
		// "Arrange a Visit" (ترتيب زيارة): for servants only (visit_plan.py)
		const visits = !!(this.c && this.c.servant);
		pane.scope = ss.visit_focus && visits ? "visits" : per_servant ? "mine" : "rest";
		const options = [...(per_servant ? [{ value: "mine", label: __("My Follow-up") }] : []), { value: "rest", label: __("Rest of the Class") },
			...(visits ? [{ value: "visits", label: __("Arrange a Visit") }] : [])];
		$el.html(`<div class="ss-scope" ${options.length > 1 ? "" : "style='display:none'"}></div><div class="ss-note ss-summary"></div><div class="ss-rows ss-list"></div>`);
		const $list = ss.guard_links($el.find(".ss-list"));
		pane.switch = new ss.Chips({ parent: $el.find(".ss-scope"), value: pane.scope, options,
			on_change: (v) => { if (!v) pane.switch.set(pane.scope); else { pane.scope = v; load(); } } });
		const load = () => pane.scope === "visits" ? this.load_visits(pane, $list, load) : ss.call(HUB + "get_followups", { klass: this.klass, scope: pane.scope }).then((m) => {
			pane.m = m;
			const done = m.students.filter((s) => s.done).length;
			$el.find(".ss-summary").text(m.students.length ? __("Followed up since the last meeting: {0} of {1}", [done, m.students.length]) : "");
			const rest = pane.scope === "rest";
			ss.morph($list, m.students.map((s) => ss.row({
				key: s.student, image: s.image, name: s.full_name,
				title: ss.link(STUDENT, s.student, s.full_name),
				sub: [s.last_review ? __("Last: {0}", [ss.ago(s.last_review)]) + (s.last_method ? ` · ${ss.esc(__(s.last_method))}` : "")
					: __("Not followed up yet"),
				rest && m.per_servant !== false ? (s.servant ? __("with {0}", [ss.link("Sunday School Servant", s.servant, s.servant_name)]) : __("No servant")) : ""]
					.filter(Boolean).join(" · "),
				end: `<div class="ss-fu-actions">
						<button type="button" class="ss-ibtn ss-fu-btn wa" data-how="wa" aria-label="${__("WhatsApp")}">${ss.icons.wa}</button>
						<button type="button" class="ss-ibtn ss-fu-btn call" data-how="call" aria-label="${__("Call")}">${ss.icons.call}</button>
						<button type="button" class="ss-ibtn ss-fu-btn more" data-how="more" aria-label="${__("More")}">${ss.icons.more}</button>
					</div><span class="ss-badge ${s.done ? "green" : "orange"}">${s.done ? __("Done") : __("Due")}</span>`,
			})).join("") || ss.empty(rest && m.per_servant === false ? __("This class has no students yet.")
				: rest ? __("Every student in this class is in your follow-up list.")
				: __("No students are given to you to follow up here. A supervisor chooses them on the Servants tab.")
					+ " " + __("The rest of the class is under {0}.", [__("Rest of the Class")])));
			this.point_at_student(pane, $list, load, per_servant);
		});
		pane.refresh = load;
		const student = (el) => pane.m.students.find((x) => x.student === $(el).closest(".ss-row").attr("data-key"));
		$list.on("click", ".ss-fu-btn", (e) => {
			e.stopPropagation();
			if (pane.scope === "visits") return;
			const s = student(e.currentTarget), how = $(e.currentTarget).attr("data-how");
			if (how === "more") return this.followup_menu(pane, s, load);
			if (!s.phones.length) return frappe.show_alert({ message: __("No phone numbers."), indicator: "orange" });
			ss.contact_click(s.phones, how, () => this.followup_note(pane, s, how === "wa" ? "WhatsApp" : "Phone Call", load));
		});
		$list.on("click", ".ss-row", (e) => {
			if (pane.scope === "visits") return this.visit_menu(pane, $(e.currentTarget).attr("data-key"), load);
			if (!$(e.target).closest(".ss-fu-btn").length) this.followup_menu(pane, student(e.currentTarget), load);
		});
		load();
	}

	// ---- Arrange a Visit (visit_plan.py): the class's students, each with the visit a servant arranged, if any ----
	load_visits(pane, $list, load) {
		return ss.call(VISITS + "get_visits", { klass: this.klass }).then((m) => {
			pane.v = m;
			const planned = m.students.filter((s) => s.plan).length;
			pane.$el.find(".ss-summary").text(m.students.length ? __("Visits arranged: {0}", [planned]) : "");
			const day = (dt) => `${ss.esc(frappe.datetime.str_to_user(String(dt).slice(0, 10)))} ${ss.esc(moment(dt).format("HH:mm"))}`;
			ss.morph($list, m.students.map((s) => {
				const p = s.plan;
				return ss.row({
					key: s.student, image: s.image, name: s.full_name, title: ss.link(STUDENT, s.student, s.full_name),
					sub: p ? [day(p.visit_on), __("with {0}", [p.visitors.map((x) => ss.esc(x.name)).join("، ")])].join(" · ") : __("No visit arranged"),
					end: p ? `<span class="ss-badge ${p.overdue ? "orange" : "green"}">${p.overdue ? __("Time passed") : p.joined ? __("You are going") : __("Arranged")}</span>` : "",
				});
			}).join("") || ss.empty(__("This class has no students yet.")));
			const want = ss.visit_focus;
			if (want) {
				ss.visit_focus = null;
				const $row = $list.find(".ss-row").filter((i, el) => $(el).attr("data-key") === want);
				if ($row.length) setTimeout(() => {
					$row[0].scrollIntoView({ behavior: "smooth", block: "center" });
					$row.addClass("ss-row-arrive");
					setTimeout(() => $row.removeClass("ss-row-arrive"), 2600);
				}, 350);
			}
		});
	}

	// after arranging or joining: "do you want a reminder?" (one hour before)
	visit_remind(plan, done) {
		return ss.confirm({ title: __("Reminder"), message: __("Do you want a reminder one hour before the visit?"), yes: __("Remind me"), no: __("No thanks") })
			.then((yes) => yes ? ss.call(VISITS + "set_remind", { name: plan, remind: 1 }).then(done) : done());
	}

	// the phone's own day and time pickers (native inputs: the time one has AM / PM). No minimum date on the input, so any
	// later day can be reached; a day that has passed is refused when OK is pressed.
	visit_time_sheet(title, defaults, go) {
		const hour = String(defaults.hour || "09:00").slice(0, 5);
		const d = ss.sheet({
			title,
			fields: [{ fieldname: "when", fieldtype: "HTML" }],
			primary_label: __("OK"),
			primary: (v, d) => {
				const day = d.$wrapper.find(".ss-v-day").val(), time = d.$wrapper.find(".ss-v-time").val();
				if (!day || !time) return frappe.msgprint(__("Choose the day and the time."));
				if (moment(`${day} ${time}`).isBefore(moment())) return frappe.msgprint(__("Choose a day and time that has not passed."));
				go(`${day} ${time}:00`, d);
			},
		});
		const st = "width:100%;box-sizing:border-box;font-size:18px;padding:10px;border:1px solid var(--border-color);border-radius:10px;background:var(--control-bg,#fff)";
		d.fields_dict.when.$wrapper.html(`<div class="ss-chips-label">${__("Day")}</div>
			<input type="date" class="ss-v-day" style="${st}" value="${ss.esc(defaults.day)}">
			<div class="ss-chips-label" style="margin-top:10px">${__("Time")}</div>
			<input type="time" class="ss-v-time" style="${st}" value="${hour}">`);
		return d;
	}

	// a student's row: nothing arranged yet → day and time; a visit → what can be done with it
	visit_menu(pane, student, load) {
		const s = pane.v.students.find((x) => x.student === student);
		const p = s.plan;
		if (!p) {
			return this.visit_time_sheet(__("Arrange a visit to {0}", [s.full_name]), { day: frappe.datetime.get_today() }, (when, d) =>
				ss.call(VISITS + "plan_visit", { klass: this.klass, student, visit_on: when }, { btn: d.get_primary_btn() }).then((plan) => {
					d.hide();
					frappe.show_alert({ message: __("The class's servants were told."), indicator: "green" });
					this.visit_remind(plan.name, load);
				}, () => { d.hide(); load(); }));
		}
		const item = (key, icon, label) => `<div class="ss-row" data-act="${key}" style="cursor:pointer"><div class="ss-row-main">${icon} ${label}</div></div>`;
		const acts = [
			...(!p.joined ? [["join", "🤝", __("I can join this visit")]] : []),
			...(p.joined ? [["done", "✅", __("The visit was made: write what happened")]] : []),
			...(p.joined ? [["remind", "🔔", p.remind ? __("Don't remind me") : __("Remind me one hour before")]] : []),
			...(p.mine ? [["change", "🕒", __("Change the day or time")], ["cancel", "✖️", __("Cancel the visit")]] : []),
			...(p.joined && !p.mine ? [["withdraw", "🚪", __("I can't come any more")]] : []),
		];
		const when = moment(p.visit_on);
		const d = ss.sheet({ title: s.full_name, fields: [{ fieldname: "menu", fieldtype: "HTML" }] });
		d.fields_dict.menu.$wrapper.html(`<div class="ss-note">${ss.esc(frappe.datetime.str_to_user(when.format("YYYY-MM-DD")))} ${ss.esc(when.format("HH:mm"))}
			· ${__("Arranged by {0}", [ss.esc(p.servant_name)])}<br>${__("Going: {0}", [p.visitors.map((x) => ss.esc(x.name)).join("، ")])}${p.overdue ? `<br>${__("The time has passed. Write what happened, or cancel it.")}` : ""}</div>
			<div class="ss-rows">${acts.map((a) => item(...a)).join("")}</div>`)
			.on("click", ".ss-row[data-act]", (e) => {
				const act = $(e.currentTarget).attr("data-act");
				d.hide();
				const call = (m, args) => ss.call(VISITS + m, { name: p.name, ...args });
				if (act === "join") return call("join").then((r) => this.visit_remind(r.name, load), load);
				if (act === "remind") return call("set_remind", { remind: p.remind ? 0 : 1 }).then(load);
				if (act === "withdraw") return ss.confirm({ title: __("Leave this visit?"), message: __("The other servants on it will be told."), yes: __("Leave"), danger: true })
					.then((ok) => ok && call("withdraw").then(load));
				if (act === "cancel") return ss.confirm({ title: __("Cancel the visit?"), message: p.visitors.length > 1 ? __("The servants who joined will be told.") : "",
					yes: __("Cancel the visit"), no: __("Keep it"), danger: true }).then((ok) => ok && call("cancel").then(load));
				if (act === "change") return this.visit_time_sheet(__("Change the visit to {0}", [s.full_name]), { day: when.format("YYYY-MM-DD"), hour: when.format("HH:mm") },
					(to, d2) => call("reschedule", { visit_on: to }).then(() => { d2.hide(); load(); }));
				if (act === "done") return this.visit_done_sheet(p, s, load);
			});
	}

	// the visit was made: what happened, saved as a follow-up for the one who writes it
	visit_done_sheet(p, s, done) {
		ss.sheet({
			title: __("Visit to {0}", [s.full_name]),
			fields: [{ fieldname: "review_notes", fieldtype: "Small Text", label: __("What happened"), reqd: 1 },
				{ fieldname: "contact_method", fieldtype: "Chips", label: __("How"), options: ["In Person", "WhatsApp", "Phone Call", "Other"], default: "In Person" }],
			primary_label: __("Save"),
			primary: (v, d) => ss.call(VISITS + "complete", { name: p.name, review_notes: v.review_notes, contact_method: v.contact_method || "In Person" }, { btn: d.get_primary_btn() })
				.then(() => { d.hide(); frappe.show_alert({ message: __("Follow-up saved"), indicator: "green" }); done(); }),
		});
	}

	// came from a follow-up widget's student: his row, scrolled to and lit up; in the other list (mine / the rest) if he
	// isn't in this one
	point_at_student(pane, $list, load, per_servant) {
		const want = ss.fu_student;
		if (!want) return;
		const $row = $list.find(".ss-row").filter((i, el) => $(el).attr("data-key") === want);
		if (!$row.length && per_servant && !pane.tried_other) {
			pane.tried_other = true;
			pane.scope = pane.scope === "mine" ? "rest" : "mine";
			pane.switch.set(pane.scope);
			return load();
		}
		ss.fu_student = null;
		pane.tried_other = false;
		if (!$row.length) return;
		setTimeout(() => {
			$row[0].scrollIntoView({ behavior: "smooth", block: "center" });
			$row.removeClass("ss-row-arrive");
			void $row[0].offsetWidth;
			$row.addClass("ss-row-arrive");
			setTimeout(() => $row.removeClass("ss-row-arrive"), 2600);
		}, 350);
	}

	// the note row under a student: how, what happened, Save (the one place a follow-up is written)
	followup_note(pane, s, method, done) {
		const m = pane.m;
		const $list = pane.$el.find(".ss-list");
		$list.find(".ss-fu-note").remove();
		const $row = $list.find(".ss-row").filter((i, el) => $(el).attr("data-key") === s.student);
		const $note = $(`<div class="ss-fu-note">
			<div class="ss-fu-how"></div>
			<textarea class="form-control" rows="3" placeholder="${__("What happened")}" style="font-size:16px"></textarea>
			<div class="ss-fu-by"></div>
			<div class="ss-fu-buttons"><md-filled-tonal-button type="button" class="ss-fu-cancel sm">${__("Cancel")}</md-filled-tonal-button>
				<md-filled-button type="button" class="ss-fu-save sm">${__("Save")}</md-filled-button></div></div>`).insertAfter($row);
		const how = new ss.Chips({ parent: $note.find(".ss-fu-how"), value: method, options: m.methods,
			on_change: (v) => { if (!v) how.set(method); else method = v; } });
		let by = null;
		// nobody follows him up and the user has no servant profile (an administrator): say who did it
		if (!m.servant && !s.servant) ss.call(HUB + "get_servants", { klass: this.klass }).then((sv) => {
			by = new ss.Chips({ parent: $note.find(".ss-fu-by"), label: __("This follow-up was done by"), value: "",
				options: sv.servants.map((x) => ({ value: x.servant, label: x.full_name })) });
		});
		$note.find(".ss-fu-cancel").on("click", () => $note.remove());
		$note.find(".ss-fu-save").on("click", (e) => {
			const notes = ($note.find("textarea").val() || "").trim();
			if (!notes) return $note.find("textarea").focus();
			ss.call(HUB + "record_followup", { klass: this.klass, student: s.student, review_notes: notes, contact_method: method,
				servant: (by && by.get()) || undefined }, { btn: $(e.currentTarget) })
				.then((m) => { frappe.show_alert({ message: ss.saved_msg(m, __("Follow-up saved")), indicator: "green" }); done(); });
		});
		$note[0].scrollIntoView({ block: "nearest" });
		$note.find("textarea").focus();
	}

	// ⋮ or the row: what can be done with this student's follow-up
	followup_menu(pane, s, done) {
		const m = pane.m;
		const item = (key, icon, label) => `<div class="ss-row" data-act="${key}" style="cursor:pointer"><div class="ss-row-main">${icon} ${label}</div></div>`;
		const d = ss.sheet({
			title: s.full_name,
			fields: [{ fieldname: "menu", fieldtype: "HTML" }, ...(m.can_all ? [{ fieldname: "owner", fieldtype: "HTML" }] : []), { fieldname: "history", fieldtype: "HTML" }],
		});
		d.fields_dict.menu.$wrapper.html(`<div class="ss-rows">
			${item("wa", "💬", __("WhatsApp"))}${item("call", "📞", __("Call"))}${item("visit", "✍️", __("Write a note (a visit or other)"))}</div>`)
			.on("click", ".ss-row[data-act]", (e) => {
				const act = $(e.currentTarget).attr("data-act");
				d.hide();
				if (act === "visit") return this.followup_note(pane, s, "In Person", done);
				if (!s.phones.length) return frappe.show_alert({ message: __("No phone numbers."), indicator: "orange" });
				ss.contact_click(s.phones, act, () => this.followup_note(pane, s, act === "wa" ? "WhatsApp" : "Phone Call", done));
			});
		// a supervisor chooses who follows him up (from today)
		if (m.can_all) ss.call(HUB + "get_servants", { klass: this.klass }).then((sv) => {
			const servants = sv.servants.map((x) => ({ value: x.servant, label: x.full_name }));
			new ss.Chips({
				parent: d.fields_dict.owner.$wrapper, label: __("Followed up by"), value: s.servant || "",
				options: [...servants, { value: "", label: __("Nobody") }],
				on_change: (v) => ss.call(HUB + "assign_followup", { klass: this.klass, student: s.student, servant: v || "" })
					.then(() => { s.servant = v; frappe.show_alert({ message: __("Saved"), indicator: "green" }); done(); }),
			});
		});
		ss.call(HUB + "get_reviews", { klass: this.klass, student: s.student }).then((rows) => {
			if (!rows.length) return;
			d.fields_dict.history.$wrapper.html(`<div class="ss-chips-label">${__("Earlier")}</div><div class="ss-history">${rows.map((r) =>
				`<div>${ss.link("Follow-up Review", r.name, frappe.datetime.str_to_user(r.review_date), true)} · ${ss.esc(__(r.contact_method || ""))}
				· ${ss.link("Sunday School Servant", r.servant, r.servant_name, true)}<br>${ss.esc(r.review_notes || "")}</div>`).join("")}</div>`);
		});
	}

	// ---- Students: the class's students; tap one to edit, + to add ----
	build_students($el, pane) {
		const can = this.c.can;
		$el.html(`<div class="ss-toolbar"><input class="form-control ss-search" type="search" placeholder="${__("Search")}">
			${can.change_student_class ? `<md-filled-tonal-button type="button" class="ss-move-all sm">${__("Move the class")}</md-filled-tonal-button>` : ""}</div>
			<div class="ss-note ss-count"></div><div class="ss-rows ss-list"></div>`);
		const age = (d) => (d ? __("{0} y", [moment().diff(moment(d), "years")]) : "");
		const draw = () => {
			const q = ($el.find(".ss-search").val() || "").trim();
			const list = ss.fuzzy_filter(q, pane.list, (s) => `${s.full_name || ""} ${s.mobile || ""}`);
			$el.find(".ss-count").text(__("{0} students", [pane.list.length]));
			ss.morph($el.find(".ss-list"), list.map((s) => ss.row({
				key: s.student, image: s.image, name: s.full_name, title: ss.link(STUDENT, s.student, s.full_name),
				sub: [age(s.date_of_birth), ss.esc(s.mobile || ""), s.servant ? __("with {0}", [ss.link("Sunday School Servant", s.servant, s.servant_name)]) : ""]
					.filter(Boolean).join(" · "),
				end: `<span class="ss-badge ${s.points > 0 ? "blue" : ""}">${__("{0} pts", [s.points])}</span>`,
			})).join("") || ss.empty(q ? __("No match.") : __("No active students in this class.")));
		};
		const load = () => ss.call(HUB + "get_students", { klass: this.klass }).then((list) => { pane.list = list; draw(); });
		pane.refresh = load;
		$el.find(".ss-search").on("input", draw);
		ss.guard_links($el.find(".ss-list")).on("click", ".ss-row", (e) =>
			ss.student_sheet($(e.currentTarget).attr("data-key"), { klass: this.klass, done: load }));
		$el.find(".ss-move-all").on("click", () => this.move_class_sheet(load));
		if (can.add_student || can.change_student_class) pane.fab = () => ss.add_student_sheet(this.klass, this.c.title, load);
		pane.intents = { "Student Enrollment Tool": can.change_student_class ? () => this.move_class_sheet(load) : null };
		load();
	}

	// the yearly promotion: tick who moves (all by default) and the class they go to
	move_class_sheet(done) {
		ss.call(HUB + "get_class_move", { klass: this.klass }).then((m) => ss.classes().then((all) => {
			const options = all.filter((c) => c.name !== this.klass).map((c) => ({ value: c.name,
				label: [c.title, c.service_title].filter(Boolean).join(" · ") }));
			const d = ss.sheet({
				title: __("Move {0}", [this.c.title]),
				fields: [
					{ fieldname: "to_class", fieldtype: "Select", label: __("To class"), options, reqd: 1, default: m.suggested },
					{ fieldname: "date", fieldtype: "Date", label: __("From"), default: frappe.datetime.get_today(), reqd: 1 },
					{ fieldname: "who", fieldtype: "HTML" },
				],
				primary_label: __("Move"),
				primary: (v, d) => {
					const students = d.$wrapper.find("input[type=checkbox]:checked").map((i, x) => x.value).get();
					if (!students.length) return frappe.msgprint(__("Tick the students who move."));
					ss.call(HUB + "move_class", { klass: this.klass, to_class: v.to_class, date: v.date, students }, { btn: d.get_primary_btn() })
						.then((n) => { d.hide(); frappe.show_alert({ message: __("{0} students moved", [n]), indicator: "green" }); done(); });
				},
			});
			d.fields_dict.who.$wrapper.html(`<p class="ss-note">${__("Untick anyone who stays. Their points and history stay with this class.")}</p>
				<div class="ss-rows">${m.students.map((s) => `<label class="ss-row" style="margin:0">
					<input type="checkbox" value="${ss.esc(s.student)}" checked style="width:20px;height:20px;margin:0">
					${ss.avatar(s.image, s.full_name, 36)}<span class="ss-row-main">${ss.esc(s.full_name)}</span></label>`).join("")
					|| ss.empty(__("No active students in this class."))}</div>`);
		}));
	}

	// ---- Servants: who serves here (+ to add one, tap to change his role or remove him), then the lesson-leader
	// turns and who follows up whom ----
	// one tab holding several views (chips on top): each is built at once, so its "+" and the notifications aimed at it work
	combo($el, pane, views) {
		$el.html(`<div class="ss-scope"></div>${views.map((v) => `<div class="ss-cv" data-v="${v.value}"></div>`).join("")}`);
		const subs = {};
		for (const v of views) { subs[v.value] = { outer: pane }; v.build($el.find(`.ss-cv[data-v="${v.value}"]`), subs[v.value]); }
		pane.view = views.some((v) => v.value === pane.want_view) ? pane.want_view : views[0].value;
		Object.defineProperty(pane, "fab", { configurable: true, get: () => subs[pane.view].fab });
		Object.defineProperty(pane, "intents", { configurable: true, get: () => Object.assign({}, ...Object.values(subs).map((x) => x.intents || {})) });
		pane.refresh = () => Object.values(subs).forEach((x) => x.refresh && x.refresh());
		const show = (v) => {
			pane.view = v;
			$el.find(".ss-cv").each((i, x) => $(x).toggle(x.dataset.v === v));
			if (this.panes[this.tab] === pane) { this.fab = pane.fab; this.$fab.toggle(!!this.fab); }
		};
		const chips = new ss.Chips({ parent: $el.find(".ss-scope"), value: pane.view, options: views.map((v) => ({ value: v.value, label: v.label })),
			on_change: (v) => v ? show(v) : chips.set(pane.view) });
		show(pane.view);
	}

	build_people($el, pane) {
		this.combo($el, pane, [
			{ value: "students", label: __("Students"), build: (e, p) => this.build_students(e, p) },
			{ value: "leaders", label: __("Servants"), build: (e, p) => this.build_leaders(e, p) },
		]);
	}

	build_leaders($el, pane) {
		$el.html(`<div class="ss-rows ss-list"></div>`);
		const load = () => ss.call(HUB + "get_servants", { klass: this.klass }).then((m) => {
			pane.m = m;
			ss.morph($el.find(".ss-list"), m.servants.map((s) => ss.row({
				key: s.servant, image: s.image, name: s.full_name, title: ss.link("Sunday School Servant", s.servant, s.full_name),
				sub: s.roles.map((r) => ss.esc(__(r.role)) + (r.status === "Scheduled" ? ` (${__("from {0}", [ss.date(r.since)])})` : "")).join(" · "),
				end: s.mobile ? `${ss.tel_button(s.mobile)}` : "",
			})).join("") || ss.empty(__("No servants serve in this class yet.")));
			pane.fab = m.roles.length ? () => ss.add_servant_sheet(this.klass, this.c.title, { roles: m.roles, can_create: m.can_create, done: changed }) : null;
			pane.intents = { "Sunday School Servant": pane.fab, "Servant Assignment": pane.fab };
			if (pane.outer ? this.tab === "people" && pane.outer.view === "leaders" : this.tab === "leaders") { this.fab = pane.fab; this.$fab.toggle(!!this.fab); this.add_wanted(); }
		});
		const changed = () => { load(); if (this.panes.rota) this.panes.rota.refresh(); };
		ss.guard_links($el.find(".ss-list")).on("click", ".ss-row[data-key]", (e) => {
			const s = pane.m.servants.find((x) => x.servant === $(e.currentTarget).attr("data-key"));
			ss.servant_sheet(s.servant, { klass: this.klass, roles: pane.m.roles, can_end: s.can_end, done: changed });
		});
		pane.refresh = changed;
		load();
	}

	// Lessons: each meeting's lesson (picture, verse, main points, PDF, Google Drive / YouTube links); it shows when its date
	// comes near. A class supervisor chooses the منهج and its lessons are laid over the class's meetings (lessons.py).
	build_lessons($el, pane) {
		// One lesson at a time, the whole width (asked for on 2026-11-20): a sideways strip of cards fought the swipe that
		// moves between the tabs. It opens on today's lesson (else the next one); ‹ › go to the one before / after, the
		// date in the middle lists them all, and «Today's lesson» comes back.
		$el.html(`<div class="ss-lesson-bar"></div><div class="ss-lesson-nav"></div><div class="ss-list"></div>`);
		const kind = { "Google Drive": "Google Drive", YouTube: "YouTube", Image: __("Image") };
		const tag = { done: [__("Done"), "#6b7280"], next: [__("Next meeting"), "#16a34a"], today: [__("Today's lesson"), "#16a34a"], later: [__("Upcoming ..."), "#2563eb"] };
		const card = (l, st) => `<div class="ss-lesson" data-name="${ss.esc(l.name)}" style="position:relative;box-sizing:border-box;padding:14px 12px 12px;border:1px solid var(--border-color);border-radius:14px;background:var(--card-bg);${st === "next" || st === "today" ? "box-shadow:0 2px 10px rgba(0,0,0,.15)" : ""}">
			<div style="display:flex;gap:12px;align-items:flex-start;direction:ltr">
				${l.photo ? `<img src="${ss.esc(l.photo)}" alt="" loading="lazy" style="flex:0 0 34%;max-width:140px;aspect-ratio:3/4;object-fit:cover;border-radius:10px">` : ""}
				<div style="flex:1;min-width:0;direction:${frappe.utils.is_rtl() ? "rtl" : "ltr"}">
					${l.scheduled || l.cancelled ? `<div class="ss-note">${[l.scheduled ? __("Scheduled") : "", l.cancelled ? __("Cancelled") : ""].filter(Boolean).join(" · ")}</div>` : ""}
					<div style="font-weight:600;font-size:1.05em">${ss.esc(l.title)}</div>
					<div class="ss-note">${ss.esc([l.curriculum, l.sub_curriculum].filter(Boolean).join(" · "))}</div>
					${l.replaced ? `<div class="ss-note" style="color:#b45309">${__("Replaced")}: ${ss.esc(l.replaced)} ← ${ss.esc(l.title)}</div>` : ""}
					${l.verse ? `<p style="margin:8px 0 0">${ss.esc(l.verse)} ${l.citation ? `<span class="ss-note">${ss.esc(l.citation)}</span>` : ""}</p>` : ""}
				</div>
			</div>
			${l.main_points ? `<div style="white-space:pre-wrap;margin-top:8px">${ss.esc(l.main_points)}</div>` : ""}
			${l.pdf ? `<div style="margin-top:14px;text-align:center"><a href="${ss.esc(l.pdf)}" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;justify-content:center;gap:8px;min-width:70%;padding:12px 22px;border-radius:12px;background:linear-gradient(135deg,var(--md-sys-color-primary,#27885a),var(--md-sys-color-primary,#27885a));color:var(--md-sys-color-on-primary,#fff);font-size:17px;font-weight:700;letter-spacing:.5px;text-decoration:none;box-shadow:0 3px 10px rgba(27,107,70,.35)"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M9 14h6M9 17h4"/></svg>PDF</a></div>` : ""}
			<div style="margin-top:10px;display:flex;flex-wrap:wrap;justify-content:center;gap:8px">
				${l.links.map((k) => `<a class="btn btn-default btn-xs" href="${ss.esc(k.url)}" target="_blank" rel="noopener">${ss.esc(k.title || kind[k.type] || __("Link"))} · ${ss.esc(kind[k.type] || __("Link"))}</a>`).join("")}
			</div></div>`;
		let list = [], home = 0, at = 0;
		const today = () => frappe.datetime.get_today();
		const state = (i) => {
			const l = list[i];
			if (l.date < today()) return "done";
			if (l.date === today()) return "today";
			return i === home ? "next" : "later";
		};
		const chev = (back) => `<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="${frappe.utils.is_rtl() ? "transform:scaleX(-1)" : ""}"><path d="${back ? "m15 18-6-6 6-6" : "m9 18 6-6-6-6"}"/></svg>`;
		const nav_btn = "display:flex;align-items:center;justify-content:center;width:44px;height:44px;border-radius:50%;border:1px solid var(--border-color);background:var(--card-bg);color:var(--text-color);flex:0 0 auto";
		const show = (i, how) => {
			if (!list.length) {
				$el.find(".ss-lesson-nav").empty();
				return $el.find(".ss-list").html(ss.empty(__("No lessons yet.")));
			}
			at = Math.max(0, Math.min(list.length - 1, i));
			const l = list[at], st = state(at);
			this.shown_lesson = l;
			$el.find(".ss-lesson-nav").html(`
				<div style="display:flex;align-items:center;gap:8px;margin:4px 0 10px">
					<button class="ss-lesson-go" data-go="-1" aria-label="${__("Previous lesson")}" style="${nav_btn};${at === 0 ? "opacity:.3;pointer-events:none" : ""}">${chev(true)}</button>
					<button class="ss-lesson-all" style="flex:1;min-width:0;border:0;background:none;padding:2px 4px;text-align:center;color:var(--text-color)">
						<span style="display:inline-block;background:${tag[st][1]};color:#fff;border-radius:999px;padding:2px 12px;font-size:12px;font-weight:600">${tag[st][0]}</span>
						<div style="font-weight:600;margin-top:3px">${ss.date(l.date)} <span class="ss-note">${at + 1} / ${list.length} ▾</span></div>
					</button>
					<button class="ss-lesson-go" data-go="1" aria-label="${__("Next lesson")}" style="${nav_btn};${at === list.length - 1 ? "opacity:.3;pointer-events:none" : ""}">${chev(false)}</button>
				</div>
				${at !== home ? `<div style="text-align:center;margin:-4px 0 10px"><button class="btn btn-default btn-xs ss-lesson-home">${list[home].date === today() ? __("Back to today's lesson") : __("Back to the next lesson")}</button></div>` : ""}`);
			const $c = $el.find(".ss-list").html(card(l, st)).children().first();
			if (how) $c.css({ opacity: 0, transform: `translateX(${(frappe.utils.is_rtl() ? -how : how) * 24}px)` }).animate({ opacity: 1 }, { duration: 160, step: (n) => $c.css("transform", `translateX(${(1 - n) * (frappe.utils.is_rtl() ? -how : how) * 24}px)`) });
		};
		$el.on("click", ".ss-lesson-go", (e) => { const d = +e.currentTarget.dataset.go; show(at + d, d); });
		$el.on("click", ".ss-lesson-home", () => show(home, home > at ? 1 : -1));
		$el.on("click", ".ss-lesson-all", () => {
			const rows = list.map((l, i) => { const st = state(i); return `<button class="ss-lesson-pick" data-i="${i}" style="display:flex;align-items:center;gap:10px;width:100%;text-align:start;padding:10px 6px;border:0;border-bottom:1px solid var(--border-color);background:${i === at ? "var(--control-bg)" : "none"};color:var(--text-color)">
				<span style="flex:0 0 10px;height:10px;border-radius:50%;background:${tag[st][1]}"></span>
				<span style="flex:1;min-width:0"><b>${ss.esc(l.title)}</b><div class="ss-note">${ss.date(l.date)}${st === "today" ? " · " + __("Today") : ""}${l.cancelled ? " · " + __("Cancelled") : ""}</div></span></button>`; }).join("");
			const d = ss.sheet({ title: __("All lessons"), fields: [{ fieldtype: "HTML", fieldname: "rows", options: `<div class="ss-lesson-picks">${rows}</div>` }] });
			const $w = $(d.$wrapper);
			$w.on("click", ".ss-lesson-pick", (e) => { const i = +e.currentTarget.dataset.i; d.hide(); show(i, i > at ? 1 : i < at ? -1 : 0); });
			setTimeout(() => $w.find(`.ss-lesson-pick[data-i='${at}']`)[0]?.scrollIntoView({ block: "center" }), 50);
		});
		const load = () => ss.call(LESSONS + "get_lessons", { klass: this.klass }).then((m) => {
			const was = list[at] && list[at].name;
			list = m.lessons.slice().reverse();  // oldest first: ‹ goes back in time, › forward
			const next = list.findIndex((l) => l.date >= today() && !l.cancelled);  // today's, else the next one
			home = next < 0 ? list.length - 1 : next;
			this.next_lesson = next < 0 ? null : list[next];
			const keep = was ? list.findIndex((l) => l.name === was) : -1;  // a refresh stays on the lesson on show
			show(keep < 0 ? home : keep);
			$el.find(".ss-lesson-bar").html(m.can_manage ? `<button class="btn btn-primary ss-choose"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5z"/><path d="M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5"/></svg>${__("Choose curriculum")}</button><button class="btn btn-default ss-swap"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m17 2 4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14"/><path d="m7 22-4-4 4-4"/><path d="M21 13v1a4 4 0 0 1-4 4H3"/></svg>${__("Change this lesson only")}</button>` : "");
		});
		$el.on("click", ".ss-swap", () => {
			// the lesson on show, if it is still to come; else the next one
			const cur = this.shown_lesson && this.shown_lesson.date >= frappe.datetime.get_today() ? this.shown_lesson : this.next_lesson;
			if (!cur) return frappe.show_alert({ message: __("No upcoming lesson to change."), indicator: "orange" });
			ss.call(LESSONS + "get_swap_options", { klass: this.klass, class_lesson: cur.name }).then((o) => {
				if (!o.options.length) return frappe.show_alert({ message: __("No other lesson fits this day."), indicator: "orange" });
				const opts = o.options.map((x) => `${x.title} — ${x.curriculum} · ${x.sub_curriculum}`);
				ss.sheet({
					title: __("Change this lesson only"),
					fields: [
						{ fieldtype: "HTML", fieldname: "now", options: `<div class="ss-note">${__("Now")}: <b>${ss.esc(o.current)}</b> · ${ss.date(cur.date)}${o.same_curriculum ? "<br>" + ss.esc(__("Suggested from the same curriculum: no other curriculum is set up for this grade.")) : ""}</div>` },
						{ fieldname: "choice", fieldtype: "Select", label: __("Lesson"), options: opts.join("\n"), default: opts[0], reqd: 1 },
					],
					primary_label: __("Change lesson"),
					primary: (v, d) => ss.call(LESSONS + "swap_lesson", { klass: this.klass, class_lesson: cur.name, lesson: o.options[opts.indexOf(v.choice)].lesson }, { btn: d.get_primary_btn() })
						.then((r) => { d.hide(); frappe.show_alert({ message: __("Replaced {0} by {1}", [r.replaced, r.lesson]), indicator: "green" }); load(); }),
				});
			});
		});
		$el.on("click", ".ss-choose", () => ss.call(LESSONS + "get_curricula", { klass: this.klass }).then((c) => {
			const opts = c.options.map((o) => `${o.curriculum} — ${o.sub_curriculum} (${o.lessons})`);
			const pick = c.options.findIndex((o) => c.grade && o.sub_curriculum.includes(c.grade));
			ss.sheet({
				title: __("Choose curriculum"),
				fields: [
					{ fieldname: "choice", fieldtype: "Select", label: __("Curriculum"), options: opts.join("\n"), default: opts[pick < 0 ? 0 : pick], reqd: 1 },
					{ fieldname: "start", fieldtype: "Date", label: __("Start from"), default: frappe.datetime.get_today() },
				],
				primary_label: __("Distribute lessons"),
				primary: (v, d) => {
					const o = c.options[opts.indexOf(v.choice)];
					return ss.call(LESSONS + "assign_curriculum", { klass: this.klass, curriculum: o.curriculum, sub_curriculum: o.sub_curriculum, start_date: v.start }, { btn: d.get_primary_btn() })
						.then((r) => { d.hide(); frappe.show_alert({ message: __("{0} lessons placed on the class's meetings", [r.lessons]), indicator: "green" }); load(); });
				},
			});
		}));
		pane.refresh = load;
		load();
	}

	// Lesson leaders (who explains next) and who follows up whom, in their own tab
	build_rota($el, pane) {
		const opening = !this.place && this.c && this.c.features && this.c.features.opening_rota;
		this.combo($el, pane, [
			{ value: "rota", label: __("Lesson Rota and Follow-up"), build: (e, p) => this.build_rota_view(e, p) },
			{ value: "lessons", label: __("Lessons"), build: (e, p) => this.build_lessons(e, p) },
			...(opening ? [{ value: "opening", label: __("Opening lesson rota"), build: (e, p) => this.build_opening(e, p) }] : []),
		]);
	}

	// The opening lesson rota (follow_up/opening_rota.py): every servant of the service in turn order, in groups of up to 4 who open
	// together, each group in its own color. Those who may change the order drag the rows, then Save.
	build_opening($el, pane) {
		const OPEN = "coptic_sunday_school.follow_up.opening_rota.";
		const COLORS = [[26, 127, 75], [0, 103, 125], [179, 90, 0], [120, 70, 160]];
		let m, order, changed = false;
		const day = (d) => ss.moment(d).format("ddd D MMM");
		const render = () => {
			const by = Object.fromEntries(m.servants.map((s) => [s.servant, s])), cols = m.columns;
			const rows = order.map((name, i) => {
				const s = by[name], g = Math.floor(i / cols), [R, G, B] = COLORS[g % COLORS.length];
				const first = i % cols === 0, last = i % cols === cols - 1 || i === order.length - 1;
				const dates = changed ? `<span class="ss-note">${__("Save to see the new dates")}</span>`
					: s.dates.length ? `<span class="indicator-pill ${g === 0 ? "green" : "gray"}">${day(s.dates[0])}</span>` : "—";
				return `<div class="ss-open-row" data-key="${ss.esc(name)}" style="border-inline-start:6px solid rgb(${R},${G},${B});background:rgba(${R},${G},${B},.14);
					border-radius:${first ? 14 : 0}px ${first ? 14 : 0}px ${last ? 14 : 0}px ${last ? 14 : 0}px;margin-top:${first && i ? 12 : 0}px;
					${last ? "" : `border-bottom:1px dashed rgba(${R},${G},${B},.45)`}">${ss.row({ key: name, static: true, image: s.image, name: s.full_name,
					lead: `<span class="ss-handle">${m.can_edit && order.length > 1 ? frappe.utils.icon("drag", "sm") : g + 1}</span>`,
					title: ss.link("Sunday School Servant", name, s.full_name), sub: `<div class="ss-pills">${dates}</div>` })}</div>`;
			}).join("");
			$el.html(`${m.has_schedule ? "" : `<p class="ss-note warn">${__("The service has no meeting days yet, so no dates are shown.")}</p>`}
				<div class="ss-rows ss-open-rows">${rows || ss.empty(__("No servants serve in this service yet."))}</div>
				<p class="ss-note">${m.can_edit && order.length > 1 ? __("Drag a row to change the order. ") : ""}${m.columns > 1
					? __("Every {0} servants open together, one group per meeting.", [m.columns]) : __("Each servant opens in turn, one per meeting.")}</p>
				<div class="ss-bar ${changed ? "" : "hidden"}"><span class="ss-bar-text"><span class="ss-note warn">${__("Not saved")}</span></span>
					<md-filled-tonal-button type="button" class="ss-undo sm">${__("Discard")}</md-filled-tonal-button>
					<md-filled-button type="button" class="ss-save sm">${__("Save")}</md-filled-button></div>`);
			$el.find(".ss-save").on("click", () => ss.call(OPEN + "save_opening_order", { klass: this.klass, order: JSON.stringify(order) }, { freeze: true })
				.then((r) => { if (r) { frappe.show_alert({ message: __("Saved"), indicator: "green" }); take(r); } }));
			$el.find(".ss-undo").on("click", load);
			if (!m.can_edit || order.length < 2) return;
			new Sortable($el.find(".ss-open-rows")[0], { handle: ".ss-handle", draggable: ".ss-open-row", animation: 150,
				onEnd: (e) => {
					if (e.oldIndex === e.newIndex) return;
					order = $el.find(".ss-open-row").map((i, r) => $(r).attr("data-key")).get();
					changed = true;
					render();
				} });
		};
		const take = (r) => { m = r; order = r.servants.map((s) => s.servant); changed = false; render(); };
		const load = () => ss.call(OPEN + "get_opening_rota", { klass: this.klass }).then((r) => r && take(r));
		pane.refresh = load;
		load();
	}

	build_rota_view($el, pane) {
		const draw = () => { $el.empty(); new ss.LessonLeaders({ parent: $el, klass: this.klass }); };
		pane.refresh = draw;
		draw();
	}

	// ---- Announcements: what is sent here (and from above); + to send one, to whom the user may (announce.py) ----
	where() {
		return this.place ? { level: this.place.level, name: this.place.name } : { level: "Class", name: this.klass };
	}

	build_news($el, pane) {
		$el.html(`<div class="ss-rows ss-list"></div>`);
		const state = (a) => (a.docstatus === 1 ? ["green", __("Published")] : a.docstatus === 2 ? ["red", __("Withdrawn")] : ["orange", __("Draft")]);
		const at = this.where();
		const load = () => ss.call(ANNOUNCE + "get_announcements", at).then((m) => {
			pane.m = m;
			ss.morph($el.find(".ss-list"), m.announcements.map((a) => ss.row({
				key: a.name, title: ss.esc(a.title),  // the row opens it (with Publish / Withdraw), not a link
				sub: [ss.esc(a.audience || __(a.scope_type)), ss.date(a.publish_on || a.creation), ss.esc((a.body || "").slice(0, 80))].filter(Boolean).join(" · "),
				end: `<span class="ss-badge ${state(a)[0]}">${state(a)[1]}</span>`,
			})).join("") || ss.empty(__("No announcements yet.")));
			pane.fab = m.audiences.length ? () => this.announce_sheet(pane, load) : null;
			if (this.tab === "news") { this.fab = pane.fab; this.$fab.toggle(!!this.fab); this.add_wanted(); }
		});
		pane.refresh = load;
		ss.guard_links($el.find(".ss-list")).on("click", ".ss-row", (e) => {
			const a = pane.m.announcements.find((x) => x.name === $(e.currentTarget).attr("data-key"));
			const action = a.can_publish ? "publish" : a.can_withdraw ? "withdraw" : null;
			ss.sheet({
				title: a.title,
				html: `<div class="ss-note">${ss.esc(a.audience || __(a.scope_type))} · ${ss.date(a.publish_on || a.creation)} · ${state(a)[1]}</div>
					<div style="white-space:pre-wrap">${ss.esc(a.body)}</div>
					${a.attachment ? `<p><a href="${ss.esc(a.attachment)}" target="_blank" rel="noopener">${__("Attachment")}</a></p>` : ""}`,
				primary_label: action === "publish" ? __("Publish") : action === "withdraw" ? __("Withdraw") : undefined,
				primary: action ? (v, d) => ss.call(HUB + "announcement_action", { name: a.name, action }, { btn: d.get_primary_btn() })
					.then(() => { d.hide(); load(); }) : undefined,
			});
		});
		load();
	}

	// ---- Report: the class at a glance (the last meeting, follow-up since it, who to reach) and its report pages ----
	build_reports($el, pane) {
		pane.refresh = ss.report.summary($el, this.c);
	}

	// a new announcement: a bottom sheet as the student's + is (2026-11-05), its own and not a Frappe dialog, which was
	// cramped with the keyboard up: it fits what the keyboard leaves (ss_ui.css .ss-compose). Publish at the top; who it is for on one
	// line that opens the choices; when, in the user's own language (no phone date picker, whose words are the phone's);
	// what is typed is kept if it is closed by mistake (this phone only).
	announce_sheet(pane, done) {
		const aud = pane.m.audiences, at = this.where();
		const key = `ss_compose:${at.level}:${at.name}`;
		const store = { get: () => { try { return JSON.parse(localStorage.getItem(key) || "null"); } catch (e) { return null; } },
			set: (v) => { try { v ? localStorage.setItem(key, JSON.stringify(v)) : localStorage.removeItem(key); } catch (e) { /* private mode */ } } };
		const kept = store.get() || {};
		const state = { audience: aud.some((a) => a.value === kept.audience) ? kept.audience : aud[0].value, picked: kept.picked || {}, attachment: null };
		const icon = (d) => `<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor"><path d="${d}"/></svg>`;

		// when: a day (now / today / tomorrow / the next two months) and a time, written as the user reads
		const lang = (frappe.boot.lang || "en").split("-")[0], locale = lang === "ar" ? "ar-u-nu-latn" : lang;
		const pad = (n) => String(n).padStart(2, "0");
		const ymd = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
		const day_label = new Intl.DateTimeFormat(locale, { weekday: "long", day: "numeric", month: "long" });
		const time_label = new Intl.DateTimeFormat(locale, { hour: "numeric", minute: "2-digit" });
		const days = (first) => {
			const out = [`<option value="">${first}</option>`], d = new Date();
			for (let i = 0; i < 62; i++, d.setDate(d.getDate() + 1)) {
				const label = i === 0 ? __("Today") : i === 1 ? __("Tomorrow") : day_label.format(d);
				out.push(`<option value="${ymd(d)}">${ss.esc(label)}</option>`);
			}
			return out.join("");
		};
		const times = (pick) => {
			const out = [];
			for (let m = 0; m < 24 * 60; m += 30) {
				const v = `${pad(Math.floor(m / 60))}:${pad(m % 60)}`;
				out.push(`<option value="${v}"${v === pick ? " selected" : ""}>${time_label.format(new Date(2000, 0, 1, m / 60, m % 60))}</option>`);
			}
			return out.join("");
		};
		const next_hour = `${pad((new Date().getHours() + 1) % 24)}:00`;

		const $c = $(`<div class="ss-compose" role="dialog" aria-label="${__("New announcement")}">
			<div class="ss-compose-top">
				<h3>${__("New announcement")}</h3>
				<div class="ss-compose-actions">
					<button type="button" class="ss-compose-x">${__("Cancel")}</button>
					<button type="button" class="ss-compose-send" disabled>${__("Publish")}</button>
				</div>
			</div>
			<button type="button" class="ss-compose-to"><b>${__("To")}:</b><span></span>${icon("M7 10l5 5 5-5z")}</button>
			<div class="ss-compose-pick" hidden></div>
			<input class="ss-compose-title" maxlength="140" placeholder="${__("Announcement title")}" enterkeyhint="next" autocomplete="off">
			<textarea placeholder="${__("Write the message…")}"></textarea>
			<div class="ss-compose-hint"></div>
			<div class="ss-compose-tools">
				<button type="button" class="ss-compose-tool ss-attach">${icon("M16.5 6v11.5a4 4 0 0 1-8 0V5a2.5 2.5 0 0 1 5 0v10.5a1 1 0 0 1-2 0V6H10v9.5a2.5 2.5 0 0 0 5 0V5a4 4 0 0 0-8 0v12.5a5.5 5.5 0 0 0 11 0V6z")}<span>${__("Attach")}</span></button>
				<button type="button" class="ss-compose-tool ss-when">${icon("M11.99 2C6.47 2 2 6.48 2 12s4.47 10 9.99 10C17.52 22 22 17.52 22 12S17.52 2 11.99 2M12 20c-4.42 0-8-3.58-8-8s3.58-8 8-8 8 3.58 8 8-3.58 8-8 8m.5-13H11v6l5.25 3.15.75-1.23-4.5-2.67z")}<span>${__("Publish now")}</span></button>
				<button type="button" class="ss-compose-tool ss-compose-draft">${__("Save draft")}</button>
			</div>
			<div class="ss-compose-when" hidden>
				<div class="ss-when-row"><label>${__("Publish")}</label>
					<select class="ss-on-day">${days(__("Now"))}</select><select class="ss-on-time ss-time" hidden>${times(next_hour)}</select></div>
				<div class="ss-when-row"><label>${__("Ends")}</label>
					<select class="ss-off-day">${days(__("Never"))}</select><select class="ss-off-time ss-time" hidden>${times("23:30")}</select></div>
			</div>
		</div>`);
		const $title = $c.find(".ss-compose-title").val(kept.title || ""), $text = $c.find("textarea").val(kept.body || "");

		// a bottom sheet over the page, dimmed behind it, as the student's + opens (ss_ui.css; asked for on 2026-11-05)
		const $back = $(`<div class="ss-compose-backdrop"></div>`).appendTo(document.body);
		$c.appendTo(document.body);
		document.documentElement.classList.add("ss-composing");

		// in what the keyboard leaves of the screen, under the status bar and the app's capsule: placed by the visual
		// viewport, which an iPhone moves under fixed things while typing
		const vv = window.visualViewport;
		const fit = () => {
			const h = vv ? vv.height : window.innerHeight, top = vv ? vv.offsetTop : 0;
			const app_top = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--ss-app-top")) || 0;
			const gap = Math.round(Math.max(window.innerHeight * 0.08, app_top ? app_top + 48 : 0));  // below the capsule (8px + 32px)
			$c[0].style.top = `${Math.round(top + gap)}px`;
			$c[0].style.height = `${Math.round(h - gap)}px`;
		};
		vv && vv.addEventListener("resize", fit);
		vv && vv.addEventListener("scroll", fit);
		fit();
		requestAnimationFrame(() => requestAnimationFrame(() => { $back.addClass("on"); $c.addClass("on"); }));
		$back.on("click", () => close());

		// who it is for: one line; a tap shows the choices (and, for "some classes", every class he may send to)
		const choice = () => aud.find((a) => a.value === state.audience);
		const picked = () => state.picked[state.audience] || [];
		const summary = () => {
			const a = choice();
			if (!a.pick) return a.label;
			const names = a.pick.filter((p) => picked().includes(p.value)).map((p) => p.label);
			return names.length ? names.join("، ") : `${a.label}: ${__("choose")}`;
		};
		const $pick = $c.find(".ss-compose-pick"), $to = $c.find(".ss-compose-to");
		const toggle_pick = (open) => {
			open = open ?? $pick.prop("hidden");
			$pick.prop("hidden", !open);
			$to.toggleClass("open", open);
		};
		const draw_pick = () => {
			const a = choice();
			$pick.find(".ss-compose-picks").remove();
			if (!a.pick) return;
			new ss.Chips({ parent: $(`<div class="ss-compose-picks"></div>`).appendTo($pick), label: a.label, multi: true, value: picked(),
				options: a.pick.map((p) => ({ value: p.value, label: p.label })),
				on_change: (v) => { state.picked[state.audience] = v; refresh(); } });
		};
		const main_chips = new ss.Chips({ parent: $pick, options: aud.map((a) => ({ value: a.value, label: a.label })), value: state.audience,
			on_change: (v) => {
				if (!v) return main_chips.set(state.audience);  // one audience is always chosen
				state.audience = v;
				draw_pick();
				refresh();
				if (!choice().pick) toggle_pick(false);  // chosen: back to writing
			} });
		$to.on("click", () => toggle_pick());
		draw_pick();

		// Publish once there is something to publish, to someone
		const $send = $c.find(".ss-compose-send"), $hint = $c.find(".ss-compose-hint");
		const ready = () => $title.val().trim() && $text.val().trim() && (!choice().pick || picked().length);
		const refresh = () => {
			$to.find("span").text(summary());
			$send.prop("disabled", !ready());
			$hint.text(choice().pick && !picked().length ? __("Choose at least one.") : "");
			store.set({ audience: state.audience, picked: state.picked, title: $title.val(), body: $text.val() });
		};
		$title.on("input", refresh).on("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); $text.trigger("focus"); } });
		$text.on("input", refresh);
		refresh();
		toggle_pick(true);  // who it is for comes first, and folds away to its line once writing starts
		$title.add($text).on("focus", () => { if (!choice().pick || picked().length) toggle_pick(false); });

		// attachment
		$c.find(".ss-attach").on("click", () => new frappe.ui.FileUploader({
			folder: "Home/Attachments", allow_take_photo: true,
			on_success: (file) => {
				state.attachment = file.file_url;
				$c.find(".ss-attach").addClass("on").find("span").text(file.file_name || file.file_url.split("/").pop());
			},
		}));
		// when: hidden until asked for; the button says what is chosen
		const $when = $c.find(".ss-compose-when");
		const when = (which) => {
			const day = $c.find(`.ss-${which}-day`).val();
			return day ? `${day} ${$c.find(`.ss-${which}-time`).val()}:00` : undefined;
		};
		const when_text = () => {
			const on = $c.find(".ss-on-day option:selected").text(), on_t = $c.find(".ss-on-time option:selected").text();
			return when("on") ? `${on} ${on_t}` : __("Publish now");
		};
		$c.find(".ss-on-day, .ss-off-day").on("change", function () {
			$(this).next(".ss-time").prop("hidden", !$(this).val());
			$c.find(".ss-when").toggleClass("on", !!(when("on") || when("off"))).find("span").text(when_text());
		});
		$c.find(".ss-on-time").on("change", () => $c.find(".ss-when span").text(when_text()));
		$c.find(".ss-when").on("click", () => $when.prop("hidden", !$when.prop("hidden")));

		const close = () => {
			$(window).off("popstate.ss_compose");
			$(document).off("ss-home.ss_compose");
			vv && vv.removeEventListener("resize", fit);
			vv && vv.removeEventListener("scroll", fit);
			document.activeElement && document.activeElement.blur && document.activeElement.blur();
			// slides down as it came (unless pulled down already), then is gone
			$c.removeClass("on");
			$back.removeClass("on");
			document.documentElement.classList.remove("ss-composing");
			setTimeout(() => { $c.remove(); $back.remove(); }, 240);
		};
		const send = (publish, $btn) => {
			if (!$title.val().trim() || !$text.val().trim()) return frappe.msgprint(__("Write a title and a message."));
			if (choice().pick && !picked().length) return toggle_pick(true);
			if (when("on") && when("off") && when("off") < when("on")) return frappe.msgprint(__("Expiry can't be before publishing time."));
			$btn.prop("disabled", true);
			ss.call(ANNOUNCE + "post", { ...at, audience: state.audience, title: $title.val().trim(), body: $text.val(),
				attachment: state.attachment || undefined, publish_on: when("on"), expires_on: when("off"),
				picked: choice().pick ? JSON.stringify(picked()) : undefined, publish: publish ? 1 : 0 })
				.then(() => {
					store.set(null);
					close();
					frappe.show_alert({ message: publish ? __("Published") : __("Draft saved"), indicator: "green" });
					done();
				})
				.catch(() => $btn.prop("disabled", !ready()));
		};
		$send.on("click", () => send(true, $send));
		$c.find(".ss-compose-draft").on("click", function () { send(false, $(this)); });
		$c.find(".ss-compose-x").on("click", close);
		// (a block: a handler that returns false in jQuery cancels the key, and no key typed at all on a phone)
		$c.on("keydown", (e) => { if (e.key === "Escape") close(); });
		// the app's Back (its swipe from the edge, its menu) closes it as it would a sheet; so does pulling it down
		// (ss_ui.js) and opening الخدمات again, which starts on فصلى (ss_offline.js ss_home); what was typed is kept
		$(window).one("popstate.ss_compose", close);
		$(document).one("ss-home.ss_compose", close);
		$c[0].ss_close = close;
	}
}
