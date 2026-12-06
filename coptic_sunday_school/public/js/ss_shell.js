// The desk as an app (asked for on 2026-11-03; desk_shell.py): on Sunday School's screens the sidebar and the app
// dock are gone and a bottom bar, as on a phone, holds the three pages and Me. Everyone but a System Manager stays in
// Sunday School: any other desk address goes back to فصلى. A System Manager keeps Frappe's sidebar on Frappe's own
// screens, and reaches them from Me → All apps, except in the phone app, where everyone stays in Sunday School.
(() => {
	const shell = () => frappe.boot && frappe.boot.ss_shell;
	// a login with several profiles (merged, 2026-11-10): asked which one at each sign-in / opening of the app; the
	// desk is the servant's, a student profile opens his own page. Asked live (Frappe keeps the start-up data cached);
	// the dock above the class header (ss.profile_dock) is filled from the same answer.
	if (shell()) {
		frappe.call({ method: "coptic_sunday_school.accounts.profile_state", type: "GET" }).then(({ message: m }) => {
			if (!m) return;
			const go = m.must_choose ? "/choose-profile" : m.chosen_kind === "student" ? "/student" : null;
			if (go) return location.replace(go);
			ss.profiles = m.profiles || [];
			ss.fill_profile_docks && ss.fill_profile_docks();
		});
	}
	// the pages' code kept in the browser by Frappe, dropped when the app's pages changed (desk_shell.py page_code):
	// a deploy doesn't clear it, so a page ran its old code
	const fresh_pages = () => {
		try {
			const code = shell() && shell().code;
			if (!code || localStorage.getItem("ss_page_code") === code) return;
			for (const k of Object.keys(localStorage)) if (k.startsWith("_page:")) localStorage.removeItem(k);
			localStorage.setItem("ss_page_code", code);
		} catch (e) { /* storage blocked */ }
	};
	fresh_pages();
	$(fresh_pages);
	const TABS = [
		{ route: "my-class", label: "My Class", icon: '<path d="M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-7 8a7 7 0 0 1 14 0"/>' },
		{ route: "church-structure", label: "Churches", icon: '<path d="M12 3v4m-2-2h4M5 21V11l7-4 7 4v10M9 21v-5h6v5"/>' },
		{ route: "people", label: "People", icon: '<path d="M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Zm-6 9a6 6 0 0 1 12 0m1-9a3 3 0 1 0-1-5.8M17 14a5 5 0 0 1 4 6"/>' },
		{ route: "me", label: "Me", icon: '<circle cx="12" cy="12" r="9"/><path d="M12 12.5a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm-5.5 5.6a7 7 0 0 1 11 0"/>' },
	];
	const ROUTED = new Set(["List", "Form", "Tree", "Report", "print", "Calendar", "Kanban", "Gantt", "Image", "dashboard-view"]);

	// a route on Sunday School's screens: its pages, its doctypes' forms / lists / reports, its query reports
	const ours = (r) => {
		const s = shell();
		const [a, b] = r || [];
		if (!s || !a) return false;
		if (s.pages.includes(a)) return true;
		if (ROUTED.has(a)) return s.doctypes.includes(b);
		if (a === "query-report") return s.reports.includes(b);
		return a === "Workspaces" && b === "Sunday School";
	};
	const on_ours = () => ours(frappe.get_route());

	// may leave Sunday School for Frappe's own screens: a System Manager, and not inside the phone app, where nothing
	// leads to a stock Frappe screen (asked for on 2026-11-05: a servant's login opened Frappe's User form)
	const free = () => !!(shell() && shell().free) && !document.documentElement.classList.contains("ss-in-app");
	window.ss_free = free;

	// a link to any other desk screen (a Link field's value, a User, Frappe's home) is not followed there: it says so
	// instead of opening it and bouncing back to فصلى. Read from the address itself (Frappe's router.parse is async,
	// and the tap has to be stopped now): /desk[/<workspace>]/<page or doctype>[/…]
	const ours_at = (pathname) => {
		const s = shell(), routes = (frappe.router && frappe.router.routes) || {};
		const parts = pathname.split("/").filter(Boolean).map((p) => { try { return decodeURIComponent(p); } catch (err) { return p; } }).slice(1);
		const at = (i) => {
			const seg = parts[i];
			if (!seg) return false;
			if (s.pages.includes(seg)) return true;
			if (seg === "query-report") return s.reports.includes(parts[i + 1]);
			return !!routes[seg] && s.doctypes.includes(routes[seg].doctype);
		};
		if (at(0)) return true;
		const ws = frappe.workspaces && frappe.workspaces[parts[0]];
		return !!ws && (parts.length === 1 ? ws.name === "Sunday School" : at(1));
	};
	document.addEventListener("click", (e) => {
		if (e.defaultPrevented || e.button || !shell() || free()) return;
		const a = e.target.closest && e.target.closest("a[href]");
		if (!a) return;
		const url = new URL(a.getAttribute("href"), location.href);
		if (url.origin !== location.origin || !/^\/(desk|app)(\/|$)/.test(url.pathname) || ours_at(url.pathname)) return;
		e.preventDefault();
		e.stopImmediatePropagation();
		frappe.show_alert({ message: __("This is open on the website only, not in the app"), indicator: "orange" });
	}, true);

	// the bar: drawn once, then found on the page each time
	const bar = () => {
		let $bar = $("body > .ss-tabbar");
		if ($bar.length > 1) $bar.slice(1).remove();
		if ($bar.length) return $bar.first();
		// the tabs this user has (desk_shell.py: Churches is a church admin's and above)
		const tabs = TABS.filter((t) => !shell().tabs || shell().tabs.includes(t.route));
		return $(`<nav class="ss-tabbar" aria-label="${__("Sunday School")}">${tabs.map((t) => `
			<a class="ss-tabbar-item" href="/desk/${t.route}" data-route="${t.route}">
				<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${t.icon}</svg>
				<span>${__(t.label)}</span></a>`).join("")}<span class="ss-tabbar-pill" aria-hidden="true"></span></nav>`).appendTo("body");
	};

	// the open tab's pill glides to the tab now open, so the move shows (asked for on 2026-11-05: a link from one tab to
	// another's page, a church from a class, changed the tab with nothing to see); a tab a link opened also pops
	const move_pill = ($bar, arrived) => {
		const pill = $bar.find(".ss-tabbar-pill")[0], item = $bar.find(".ss-tabbar-item.active")[0];
		if (!pill) return;
		const icon = item && item.querySelector("svg");
		if (!icon || !$bar.is(":visible")) return pill.classList.remove("on");
		const b = $bar[0].getBoundingClientRect(), r = icon.getBoundingClientRect();
		if (!r.width) return;
		const first = !pill.classList.contains("on");
		if (first) pill.style.transition = "none";
		pill.style.width = `${r.width}px`;
		pill.style.height = `${r.height}px`;
		pill.style.transform = `translate3d(${r.left - b.left}px, ${r.top - b.top}px, 0)`;
		pill.classList.add("on");
		if (first) {
			void pill.offsetWidth;
			pill.style.transition = "";
		}
		if (arrived && !first) {
			item.classList.remove("ss-arrive");
			void item.offsetWidth;
			item.classList.add("ss-arrive");
			item.addEventListener("animationend", () => item.classList.remove("ss-arrive"), { once: true });
		}
	};
	let tapped = "";  // the tab tapped on the bar: it needs no pop, the finger is on it
	window.addEventListener("resize", () => { const $b = $("body > .ss-tabbar"); $b.length && move_pill($b); });
	let last = "";  // the tab last opened: a record opened from it keeps it marked
	// caught on the way down (capture), before Frappe's own handler for links routes it first: that one ran alone, so
	// the tab came in sliding and the tap waited on the page (2026-11-05)
	document.addEventListener("click", (e) => {
		const item = e.target.closest && e.target.closest(".ss-tabbar-item");
		if (!item || e.button || e.metaKey || e.ctrlKey || e.shiftKey) return;
		e.preventDefault();
		e.stopPropagation();
		const route = item.getAttribute("data-route");
		if (frappe.get_route_str() === route) {  // tap again: to the top (the desk scrolls inside .main-section)
			for (const el of [document.querySelector(".main-section"), document.scrollingElement]) el && el.scrollTo({ top: 0, behavior: "smooth" });
			return;
		}
		// mark it now, not when the page has come: the tap answers at once
		$(item).addClass("active").siblings(".ss-tabbar-item").removeClass("active");
		last = route;
		tapped = route;
		move_pill($(item).closest(".ss-tabbar"));
		// the route once the mark is painted (the next frame), or in 60ms where frames wait (a page out of sight)
		let gone = false;
		const go = () => {
			if (gone) return;
			gone = true;
			ss.no_slide && ss.no_slide();
			// a bottom tab is a first page of its own (asked for on 2026-11-28): Back inside it stops at it, and the
			// app then closes the mini app instead of going back to the tab that was on before (ss_offline.js)
			window.ss_tab_root = true;
			setTimeout(() => { window.ss_tab_root = false; }, 1500);
			frappe.set_route(route);
		};
		requestAnimationFrame(() => setTimeout(go));
		setTimeout(go, 60);
	}, true);

	// each tab's page code, fetched quietly once the desk is idle. Frappe fetches a page on its first visit with the
	// screen frozen, the pause on first opening People (2026-11-05); fetched here, the visit finds it in memory.
	let fetched = false;
	const prefetch = () => {
		if (fetched || !shell() || !frappe.call) return;
		fetched = true;
		const idle = window.requestIdleCallback || ((f) => setTimeout(f, 1500));
		idle(() => frappe.model.with_doctype("Page", () => {
			for (const t of TABS) {
				const name = t.route;
				if ((shell().tabs && !shell().tabs.includes(name)) || (locals.Page && locals.Page[name] && locals.Page[name].script)) continue;
				if (localStorage["_page:" + name] && frappe.boot.developer_mode != 1) continue;
				frappe.call({ method: "frappe.desk.desk_page.getpage", args: { name }, freeze: false, quiet: true,
					callback: (r) => {
						if (!r || !r.docs) return;
						frappe.model.sync(r.docs);
						if (!r.docs._dynamic_page) try { localStorage["_page:" + name] = JSON.stringify(r.docs); } catch (e) { /* full */ }
					} });
			}
		}), { timeout: 4000 });
	};

	// the sidebar and the dock ask the page whether it allows them: not on our screens
	const patch_sidebar = () => {
		const sb = frappe.app && frappe.app.sidebar;
		if (!sb || sb._ss_tabbar || !sb.page_allows_sidebar) return;
		const sidebar = sb.page_allows_sidebar.bind(sb);
		const dock = sb.page_allows_dock.bind(sb);
		sb.page_allows_sidebar = () => !on_ours() && sidebar();
		sb.page_allows_dock = () => !on_ours() && dock();
		sb._ss_tabbar = true;
	};

	let rendered = "";
	const update = () => {
		const s = shell();
		const r = frappe.get_route && frappe.get_route();
		if (!s || !r) return;
		// the screen on show, not only the address: a form sent back from (a User's) still finished drawing after the
		// address had gone back, and stayed on show over فصلى. A page's key is its name, a form's its doctype, a
		// list's List/<doctype>/<view>
		const key = frappe.container && frappe.container.page && (frappe.container.page.id || "").replace(/^page-/, "");
		const k = (key || "").split("/");
		const shown = ROUTED.has(k[0]) || k[0] === "query-report" || k[0] === "Workspaces" || s.pages.includes(k[0]) ? k : ["Form", key];
		if (!free() && key && ours(r) && !ours(shown) && rendered !== frappe.get_route_str()) {
			rendered = frappe.get_route_str();  // once for an address: never a loop
			frappe.router.render();
			return;
		}
		rendered = "";
		if (!free() && r[0] && !ours(r)) {  // only Sunday School: back to فصلى
			frappe.route_flags.replace_route = true;
			frappe.set_route("my-class");
			return;
		}
		patch_sidebar();
		const $bar = bar();
		const show = ours(r);
		$("body").toggleClass("ss-has-tabbar", show);
		$bar.toggle(show);
		// the tab of the screen on show: a page by its route, and a record by where it was opened from
		const was = last;
		if (TABS.find((t) => t.route === r[0])) last = r[0];
		const here = show ? last : "";
		// (a block body: .each stops at the first callback that returns false, as toggle does when it unmarks)
		$bar.find(".ss-tabbar-item").each((i, el) => {
			el.classList.toggle("active", el.dataset.route === here);
		});
		move_pill($bar, here && here !== was && here !== tapped);
		tapped = "";
		frappe.app && frappe.app.sidebar && frappe.app.sidebar.apply_page_visibility && frappe.app.sidebar.apply_page_visibility();
		if (show) setTimeout(prefetch, 800);
	};

	// ---- the bell (asked for on 2026-11-05): on every page's head, with the number of unread notifications; a tap lists
	// them (push.py), and one tapped opens what it is about. The number follows as they come (realtime) ----
	const PUSH = "coptic_sunday_school.push.";
	const BELL = '<svg viewBox="0 0 24 24" width="24" height="24" fill="currentColor" aria-hidden="true"><path d="M12 22a2 2 0 0 0 2-2h-4a2 2 0 0 0 2 2Zm6-6v-5c0-3.07-1.64-5.64-4.5-6.32V4a1.5 1.5 0 0 0-3 0v.68C7.63 5.36 6 7.92 6 11v5l-2 2v1h16v-1l-2-2Zm-2 1H8v-6c0-2.48 1.51-4.5 4-4.5s4 2.02 4 4.5v6Z"/></svg>';
	let unread = 0, asked = 0;
	const show_count = (n) => {
		unread = Math.max(0, n | 0);
		$(".ss-bell-n").text(unread > 99 ? "99+" : unread).toggle(unread > 0);
		$(".ss-bell").attr("aria-label", unread ? __("Notifications ({0} unread)", [unread]) : __("Notifications"));
		// the app (push.dart): its icon's badge and the اليوم page's bell show the same number
		window.CopticData && window.CopticData.postMessage(JSON.stringify({ unread }));
	};
	const ask_count = (force) => {
		if (!force && Date.now() - asked < 60000) return;
		asked = Date.now();
		frappe.call({ method: PUSH + "unread", quiet: true }).then((r) => r && show_count(r.message));
	};
	const place_bell = () => {
		const page = frappe.container && frappe.container.page;
		const head = page && page.querySelector(".page-head .page-head-content");
		if (!head || head.querySelector(".ss-bell")) return;
		$(`<button type="button" class="ss-bell">${BELL}<span class="ss-bell-n"></span></button>`).prependTo(head);
		show_count(unread);
	};
	// ---- a way out of every screen entered (asked for on 2026-11-16: the swipe from the edge closes the app): a back
	// arrow on the head of every page but the bottom bar's own four. Back where he came from, else to فصلى ----
	const BACK = '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 12H5m6-6-6 6 6 6"/></svg>';
	const place_back = () => {
		const page = frappe.container && frappe.container.page;
		const head = page && page.querySelector(".page-head .page-head-content");
		if (!head) return;
		const root = TABS.some((t) => t.route === frappe.get_route()[0]);
		const own = page.querySelector(".ssr-back");  // the report pages draw their own
		let $b = $(head).children(".ss-page-back");
		if (root || own) return $b.remove() && head.classList.remove("ss-with-back");
		if (!$b.length) $b = $(`<button type="button" class="ss-page-back" aria-label="${__("Back")}">${BACK}</button>`).prependTo(head);
		head.classList.add("ss-with-back");
	};
	ss.go_back = (fallback) => {
		if ((frappe.route_history || []).length > 1) return window.history.back();
		frappe.route_flags.replace_route = true;
		fallback ? frappe.set_route(fallback) : frappe.set_route("my-class");
	};
	$(document).on("click", ".ss-page-back", (e) => {
		e.preventDefault();
		ss.go_back();
	});
	const open_about = (n) => {
		if (n.ref_doctype === "Sunday School Announcement" && ss.announcement_sheet) return ss.announcement_sheet(n.ref_name);
		if (n.ref_doctype === "Lesson Leader Excuse" && ss.excuse_sheet) return ss.excuse_sheet(n.ref_name);
		if (n.ref_doctype === "Lesson Preparation") {  // what the lesson leader prepared: the class's Lesson Rota tab
			return ss.prep_sheet(n.ref_name);
		}
		if (n.ref_doctype === "Visit Plan") {  // a visit a servant arranged: the class's Follow-up tab, on Arrange a Visit, at his student
			return frappe.db.get_value("Visit Plan", n.ref_name, ["class", "student"]).then((r) => {
				const v = r.message || {};
				if (!v.class) return;
				ss.visit_focus = v.student;
				frappe.set_route("my-class", v.class, "followup");
			});
		}
		if (n.ref_doctype === "Servant Join Request") {  // the approval list of the service he serves in
			return frappe.call({ method: "coptic_sunday_school.join_requests.where_is", args: { name: n.ref_name } }).then((r) => {
				frappe.set_route("my-class", r.message[1], "approvals");  // the service's tab in My class
			});
		}
		if (n.ref_doctype === "Setting Change Request") {  // a class's settings change: the service's settings (to answer) or the class's
			return frappe.call({ method: "coptic_sunday_school.features.where_is_request", args: { name: n.ref_name } })
				.then((r) => r.message && frappe.set_route("my-class", r.message, "settings"));
		}
		if (n.ref_doctype && n.ref_name) frappe.set_route("Form", n.ref_doctype, n.ref_name);
	};
	// buttons under a notification that asks for something: a request to lead (accept / refuse), a lesson reminder
	const abtn = (act, color, text) => `<md-filled-button type="button" class="sm ss-act" data-act="${act}" style="--md-filled-button-container-color:${color};--md-filled-button-label-text-color:#fff">${text}</md-filled-button>`;
	const actions_html = (n) => {
		const a = n.actions;
		if (!a) return "";
		const b = a.kind === "respond" ? [abtn("accept", "#1b7a45", __("Accept")), abtn("refuse", "#ba1a1a", __("Refuse")), abtn("details", "#5c5c5c", __("Details"))]
			: [a.lesson ? abtn("lesson", "#1a5fb4", __("Lesson prepared")) : "", a.aid ? abtn("aid", "#b35a00", __("Visual aid prepared")) : "",
				abtn("snooze", "#5c5c5c", __("Remind me after 2 days")), abtn("stop", "#8a1c1c", __("Don't remind me again"))];
		return `<div class="ss-act-row" style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px">${b.join("")}</div>`;
	};
	const act = (n, what, d) => {
		const PREPARE = "coptic_sunday_school.follow_up.lesson_prep.";
		const done = (msg) => { d.hide(); if (msg) frappe.show_alert({ message: msg, indicator: "green" }); list(); };
		if (what === "details") { d.hide(); return open_about(n); }
		if (what === "accept" || what === "refuse")
			return ss.call("coptic_sunday_school.follow_up.doctype.lesson_leader_excuse.lesson_leader_excuse.respond",
				{ name: n.ref_name, accept: what === "accept" ? 1 : 0 }, { freeze: true })
				.then(() => done(what === "accept" ? __("Accepted") : __("Refused")));
		if (what === "lesson") return ss.call(PREPARE + "set_prepared", { klass: n.actions.klass, what: "lesson" }, { freeze: true })
			.then(() => done(__("The supervisors were told.")));
		if (what === "aid") { d.hide(); return ss.prep_aid(n.actions.klass, () => list()); }
		if (what === "snooze") return ss.call(PREPARE + "snooze", { name: n.ref_name }, { freeze: true }).then(() => done(__("You will be reminded on {0}.", [ss.date(frappe.datetime.add_days(frappe.datetime.get_today(), 2))])));
		if (what === "stop") return ss.call(PREPARE + "stop_reminders", { name: n.ref_name }, { freeze: true }).then(() => done(__("You will not be reminded again.")));
	};
	const list = () => frappe.call({ method: PUSH + "get_notifications", quiet: true }).then((r) => {
		const rows = (r && r.message) || [];
		const d = ss.sheet({
			title: __("Notifications"),
			html: rows.length ? `<div class="ss-rows">${rows.map((n, i) => `<div class="ss-row ss-note-row${n.read ? "" : " unread"}" data-i="${i}">
				<div class="ss-row-main"><div class="ss-row-title">${ss.esc(n.title || "")}</div>
				<div class="ss-row-sub">${ss.esc((n.body || "").slice(0, 120))}</div>
				<div class="ss-row-sub">${ss.esc(ss.ago(n.creation))}</div>${actions_html(n)}</div></div>`).join("")}</div>`
				: ss.empty(__("No notifications yet.")),
			primary_label: unread ? __("Mark all as read") : undefined,
			primary: unread ? (v, dlg) => frappe.call({ method: PUSH + "mark_read", type: "POST" })
				.then((r) => { show_count(r.message); dlg.hide(); }) : undefined,
		});
		d.$wrapper.on("click", ".ss-act", (e) => {
			e.stopPropagation();
			const n = rows[+$(e.currentTarget).closest(".ss-note-row").attr("data-i")];
			if (!n.read) frappe.call({ method: PUSH + "mark_read", args: { name: n.name }, type: "POST", quiet: true }).then((r) => show_count(r.message));
			act(n, e.currentTarget.dataset.act, d);
		});
		d.$wrapper.on("click", ".ss-note-row", (e) => {
			if ($(e.target).closest(".ss-act-row").length) return;
			const n = rows[+e.currentTarget.dataset.i];
			d.hide();
			if (!n.read) frappe.call({ method: PUSH + "mark_read", args: { name: n.name }, type: "POST", quiet: true })
				.then((r) => show_count(r.message));
			open_about(n);
		});
	});
	$(document).on("click", ".ss-bell", (e) => {
		e.preventDefault();
		list();
	});
	// the app asks (push.dart) as soon as the page is loaded: wait for the desk to have started
	const when_started = (fn, tries = 40) => (frappe.container && frappe.container.page && window.ss && ss.sheet
		? fn() : tries > 0 && setTimeout(() => when_started(fn, tries - 1), 150));
	// the bell on the app's اليوم page (push.dart): the list, here
	window.ss_open_bell = () => when_started(list);
	// a notification tapped on the phone (the iOS app, push.dart): its announcement, marked read
	window.ss_open_note = (announcement) => announcement && when_started(() => {
		if (String(announcement).startsWith("excuse:") && ss.excuse_sheet) {  // a lesson leader request (lesson_leader_excuse.py)
			const name = announcement.slice(7);
			ss.excuse_sheet(name);
			frappe.call({ method: PUSH + "mark_read", args: { ref_name: name }, type: "POST", quiet: true }).then((r) => show_count(r.message));
			return;
		}
		if (String(announcement).startsWith("note:")) {  // any of the site's notifications: what it is about, in its own sheet
			const [doctype, name] = announcement.slice(5).split("|");
			open_about({ ref_doctype: doctype, ref_name: name });
			frappe.call({ method: PUSH + "mark_read", args: { ref_name: name }, type: "POST", quiet: true }).then((r) => show_count(r.message));
			return;
		}
		if (String(announcement).startsWith("prep:")) {  // what a lesson leader prepared (lesson_prep.py)
			const name = announcement.slice(5);
			ss.prep_sheet(name);
			frappe.call({ method: PUSH + "mark_read", args: { ref_name: name }, type: "POST", quiet: true }).then((r) => show_count(r.message));
			return;
		}
		if (!ss.announcement_sheet) return;
		ss.announcement_sheet(announcement);
		frappe.call({ method: PUSH + "mark_read", args: { ref_name: announcement }, type: "POST", quiet: true })
			.then((r) => show_count(r.message));
	});
	const from_address = () => {
		const note = new URLSearchParams(location.search).get("ss_note");
		if (!note) return;
		history.replaceState(history.state, "", location.pathname);
		setTimeout(() => window.ss_open_note(note), 300);
	};
	$(document).on("page-change", () => {
		if (!on_ours()) return;
		place_bell();
		place_back();
		ask_count();
	});
	$(() => {
		show_count((shell() && shell().unread) || 0);
		frappe.realtime && frappe.realtime.on && frappe.realtime.on("ss_notification", (d) => d && show_count(d.unread));
		document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && on_ours() && ask_count(true));
		from_address();
	});

	$(document).on("page-change", update);
	frappe.router && frappe.router.on && frappe.router.on("change", update);
	frappe.after_ajax && frappe.after_ajax(update);
})();
