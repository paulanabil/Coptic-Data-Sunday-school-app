// Copyright (c) 2026, Paul Joachim and contributors
// For license information, please see license.txt

// People: every student and servant the user can see (directory.py). Search by name or mobile (forgiving: see
// fuzzy.py); Filter narrows to a church, service or class, and to those in no class or the inactive ones; tap a person for his sheet (call, WhatsApp, every class he is in with
// Move / End / Add, his details); + adds one to a class. The Structure page opens it on a church or service.
const DIR = "coptic_sunday_school.directory.";
const SORTS = [{ value: "name", label: __("Name A–Z") }, { value: "name_desc", label: __("Name Z–A") },
	{ value: "newest", label: __("Newest first") }, { value: "oldest", label: __("Oldest first") }];
const FILTERS = [{ value: "all", label: __("Everyone") }, { value: "no_class", label: __("In no class") }, { value: "inactive", label: __("Inactive") }];

frappe.pages["people"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("People"), single_column: true });
	wrapper.people = new People(page);
};
frappe.pages["people"].on_page_show = (wrapper) => wrapper.people && wrapper.people.show();

class People {
	constructor(page) {
		this.page = page;
		this.kind = ss.store("people_kind") || "Students";
		this.filter = "all";
		this.sort = ss.store("people_sort") || "name";
		this.$root = $(`<div class="ss-hub">
			<md-tabs class="ss-tabs" style="margin-top:4px"></md-tabs>
			<div class="ss-toolbar"><input class="form-control ss-search" type="search" placeholder="${__("Name or mobile")}">
				<md-filled-tonal-button type="button" class="ss-filter-btn" style="min-height:40px">⚙ ${__("Filter")}</md-filled-tonal-button>
					<md-filled-tonal-button type="button" class="ss-sort-btn" style="min-height:40px">⇅ ${__("Sort by")}</md-filled-tonal-button></div>
			<div class="ss-note ss-place"></div>
			<div class="ss-rows ss-list ss-people"></div>
			<div style="text-align:center;margin:12px 0"><md-filled-tonal-button type="button" class="sm ss-more" style="display:none">${__("More")}</md-filled-tonal-button></div>
			<md-fab class="ss-fab" style="display:none" aria-label="${__("Add")}">${ss.icons.plus.replace("<svg", '<svg slot="icon"')}</md-fab>
		</div>`).appendTo(page.body);
		this.$tabs = this.$root.find(".ss-tabs").html([["Students", __("Students")], ["Servants", __("Servants")]]
			.map(([k, l]) => `<md-primary-tab class="ss-tab" data-kind="${k}">${l}</md-primary-tab>`).join(""));
		this.$tabs.on("click", ".ss-tab", (e) => { this.kind = $(e.currentTarget).data("kind"); ss.store("people_kind", this.kind); this.load(); });
		this.$root.find(".ss-filter-btn").on("click", () => this.filter_sheet());
		this.$root.find(".ss-sort-btn").on("click", () => this.sort_sheet());
		let timer;
		this.$root.find(".ss-search").on("input", () => { clearTimeout(timer); timer = setTimeout(() => this.load(), 300); });
		this.$root.find(".ss-more").on("click", () => this.load(true));
		this.$root.find(".ss-place").on("click", ".ss-clear", () => { this.place = null; this.filter = "all"; this.load(); });
		this.$list = ss.guard_links(this.$root.find(".ss-list"));
		const open = (name) => (this.kind === "Students" ? ss.student_sheet : ss.servant_sheet)(name, { done: () => this.load() });
		this.$list.on("click", ".ss-fu-btn", (e) => {  // WhatsApp | call | ⋮ (opens his sheet, with everything else)
			e.stopPropagation();
			e.preventDefault();
			const $b = $(e.currentTarget), how = $b.attr("data-how");
			if (how === "more") return open($b.closest(".ss-row").attr("data-key"));
			const person = this.rows.find((r) => r.name === $b.closest(".ss-row").attr("data-key"));
			ss.contact_click(person.phones, how);  // asks which number (his, father's, mother's…) when there are several
		});
		this.$list.on("click", ".ss-row[data-key]", (e) => {
			if (!$(e.target).closest(".ss-fu-btn").length) open($(e.currentTarget).attr("data-key"));
		});
		this.$fab = this.$root.find(".ss-fab").on("click", () => this.add());
	}

	// a church or service from the Structure page (route options), else whatever was shown last
	show() {
		const o = frappe.route_options;
		if (o && o.place) {
			this.place = { type: o.place_type, name: o.place, label: o.label };
			if (o.kind) this.kind = o.kind;
			frappe.route_options = null;
		}
		const want = ss.take_new();
		this.load();
		if (want) this.add();
	}

	refresh() {
		this.load();
	}

	load(more) {
		ss.activate_tab(this.$tabs, ($t) => $t.data("kind") === this.kind);
		this.page.set_title(this.kind === "Students" ? __("Students") : __("Servants"));
		const shown = [this.place && __("In {0}", [`<b>${ss.esc(this.place.label || this.place.name)}</b>`]),
			this.filter !== "all" && `<b>${FILTERS.find((f) => f.value === this.filter).label}</b>`].filter(Boolean);
		this.$root.find(".ss-place").html(shown.length ? `${shown.join(" · ")} <md-filled-tonal-button type="button" class="ss-clear sm">✕</md-filled-tonal-button>` : "");
		this.$root.find(".ss-filter-btn").toggleClass("on", shown.length > 0);
		this.$root.find(".ss-sort-btn").toggleClass("on", this.sort !== "name");
		const start = more ? this.rows.length : 0;
		const args = { kind: this.kind, txt: this.$root.find(".ss-search").val(), start,
			no_class: this.filter === "no_class" ? 1 : 0, inactive: this.filter === "inactive" ? 1 : 0, sort: this.sort,
			place_type: this.place && this.place.type, place: this.place && this.place.name };
		const key = JSON.stringify(args);
		this.key = key;
		// the last answer to the same search, shown at once, then refreshed in place when the server answers
		const seen = !more && People.cache(key);
		if (seen) this.render(seen, false);
		ss.call(DIR + "search", args).then((r) => {
			if (key !== this.key) return;
			if (!more) People.cache(key, r);
			this.render(r, more);
		});
	}

	// kept for this browser session only (sessionStorage), the last few searches
	static cache(key, r) {
		const at = "ss_people_seen";
		try {
			const all = JSON.parse(sessionStorage.getItem(at) || "{}");
			if (r === undefined) return all[key];
			delete all[key];
			all[key] = r;
			const keys = Object.keys(all);
			for (const k of keys.slice(0, Math.max(0, keys.length - 6))) delete all[k];
			sessionStorage.setItem(at, JSON.stringify(all));
		} catch (e) { /* storage blocked or full */ }
	}

	render(r, more) {
		this.rows = more ? [...this.rows, ...r.people] : r.people;
		const doctype = this.kind === "Students" ? "Sunday School Student" : "Sunday School Servant";
		ss.morph(this.$list, this.rows.map((p) => ss.row({
			key: p.name, image: p.image, name: p.full_name, title: ss.link(doctype, p.name, p.full_name),
			sub: p.classes.map((c) => ss.link("Sunday School Class", c.name, c.title)).join(" · ")
				|| `<span class="ss-note warn" style="margin:0">${__("In no class")}</span>`,
			end: `<div class="ss-fu-actions" style="margin:0">${p.phones.length ? `<button type="button" class="ss-ibtn ss-fu-btn wa" data-how="wa" aria-label="${__("WhatsApp")}">${ss.icons.wa}</button>
				<button type="button" class="ss-ibtn ss-fu-btn call" data-how="call" aria-label="${__("Call")}">${ss.icons.call}</button>` : ""}
				<button type="button" class="ss-ibtn ss-fu-btn more" data-how="more" aria-label="${__("More")}">${ss.icons.more}</button></div>`,
		})).join("") || ss.empty(__("No one found.")));
		this.$root.find(".ss-more").toggle(r.more);
		this.$fab.toggle(!!r.can_add || this.kind === "Students");
	}

	// Sort by: a tap on one is enough
	sort_sheet() {
		const d = ss.sheet({
			title: __("Sort by"),
			fields: [{ fieldname: "sort", fieldtype: "Chips", label: __("Sort by"), default: this.sort, options: SORTS }],
			primary_label: __("Show"),
			primary: (v) => {
				this.sort = v.sort || "name";
				ss.store("people_sort", this.sort);
				d.hide();
				this.load();
			},
		});
	}

	// Filter: church → service → class (each list narrowed by the one above), and who to show
	filter_sheet() {
		(this.places = this.places || ss.call(DIR + "places")).then((p) => {
			const opts = (rows) => [{ value: "", label: __("All") }, ...rows.map((r) => ({ value: r.name, label: r.title }))];
			const at = this.place || {};
			const k = at.type === "class" && p.classes.find((c) => c.name === at.name);
			const sv = at.type === "service" ? p.services.find((x) => x.name === at.name) : k && p.services.find((x) => x.name === k.service);
			const now = { church: at.type === "church" ? at.name : (sv || k || {}).church || "", service: (sv || {}).name || "", class: (k || {}).name || "" };
			const narrow = () => {
				const church = d.get_value("church"), service = d.get_value("service");
				const services = p.services.filter((x) => !church || x.church === church);
				d.set_df_property("service", "options", opts(services));
				if (service && !services.some((x) => x.name === service)) d.set_value("service", "");
				const svc = d.get_value("service");
				const classes = p.classes.filter((c) => svc ? c.service === svc : !church || c.church === church);
				d.set_df_property("class", "options", opts(classes));
				if (d.get_value("class") && !classes.some((c) => c.name === d.get_value("class"))) d.set_value("class", "");
			};
			const d = ss.sheet({
				title: __("Filter"),
				fields: [
					{ fieldname: "church", fieldtype: "Select", label: __("Church"), options: opts(p.churches), default: now.church, onchange: () => narrow() },
					{ fieldname: "service", fieldtype: "Select", label: __("Service"), options: opts(p.services), default: now.service, onchange: () => narrow() },
					{ fieldname: "class", fieldtype: "Select", label: __("Class"), options: opts(p.classes), default: now.class },
					{ fieldname: "show", fieldtype: "Chips", label: __("Show"), default: this.filter, options: FILTERS },
				],
				primary_label: __("Show"),
				primary: (v, d) => {
					const [type, rows] = v.class ? ["class", p.classes] : v.service ? ["service", p.services] : v.church ? ["church", p.churches] : [];
					const row = type && rows.find((x) => x.name === v[type]);
					this.place = row ? { type, name: row.name, label: row.title } : null;
					this.filter = v.show || "all";
					d.hide();
					this.load();
				},
				secondary_label: __("Clear"),
				secondary: (v, d) => { this.place = null; this.filter = "all"; d.hide(); this.load(); },
			});
			narrow();
		});
	}

	// + : choose the class first, then the same sheet as in My class (an existing person is found there too)
	add() {
		const students = this.kind === "Students";
		if (!students) return ss.add_servant_anywhere(() => this.load());  // a church, a service or a class, as far as his rights reach
		ss.pick_class(students ? __("Add a student to which class?") : __("Add a servant to which class?"), (c) => {
			if (students) return ss.add_student_sheet(c.name, c.title, () => this.load());
			ss.call("coptic_sunday_school.hub.get_servants", { klass: c.name }).then((m) => m.roles.length
				? ss.add_servant_sheet(c.name, c.title, { roles: m.roles, can_create: m.can_create, done: () => this.load() })
				: frappe.msgprint(__("You can't add servants to {0}.", [ss.esc(c.title)])));
		});
	}
}
