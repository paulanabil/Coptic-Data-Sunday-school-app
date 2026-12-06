// On every page of the site (desk and website): the offline copy (/sw.js, offline.py), a banner while offline, the
// changes made offline sent once online again (a student's profile, a follow-up: ss_sw.js QUEUED), and
// inside the phone app (lib/khidma/site_view.dart, which names itself in the user agent) no top bar of its own: the
// page head floats under the app's capsule instead.
(() => {
	const in_app = /CopticDataApp/.test(navigator.userAgent);
	if (in_app) {
		document.documentElement.classList.add("ss-in-app");
		// the app shows the site under the status bar and the home indicator and says how tall they are
		for (const [edge, name] of [["Top", "--ss-app-top"], ["Bottom", "--ss-app-bottom"]]) {
			const m = navigator.userAgent.match(new RegExp(`CopticData${edge}/(\\d+)`));
			if (m) document.documentElement.style.setProperty(name, `${m[1]}px`);
		}
	}
	// the desk; the website's pages (sign-in, the student's page) have no page head, so the app's capsule needs room.
	// In the app the page head floats as a mini program's does (WeChat): its title in the middle, the capsule on the right.
	// The desk is known by its .main-section (drawn before this script) as much as by its address: the site's home "/"
	// (the account page's Home) is the desk too, and with a website page's room above it the page sat low.
	const is_desk = /^\/(desk|app)(\/|$)/.test(location.pathname) || !!document.querySelector(".main-section");
	if (is_desk) document.documentElement.classList.add("ss-desk");
	// In the app, light or dark as the app is (it sets its web view's appearance, site_view.dart): the desk on Frappe's
	// automatic theme whatever the user chose on the web, and the site's own pages marked the same way (2026-11-04)
	if (in_app) {
		const root = document.documentElement, dark = matchMedia("(prefers-color-scheme: dark)");
		const theme = () => {
			root.setAttribute("data-theme-mode", "automatic");
			// the app's own word (site_view.dart sets it when its theme changes) wins over the media query, which a
			// web view that was out of sight can report late or stale
			root.setAttribute("data-theme", window.ss_app_theme || (dark.matches ? "dark" : "light"));
		};
		window.ss_apply_theme = theme;
		// whatever sets the theme on the page afterwards (Frappe's own switcher), the app's stays
		new MutationObserver(() => {
			if (window.ss_app_theme && root.getAttribute("data-theme") !== window.ss_app_theme) root.setAttribute("data-theme", window.ss_app_theme);
		}).observe(root, { attributes: true, attributeFilter: ["data-theme"] });
		theme();
		dark.addEventListener("change", theme);
	}
	const lang = () => (window.frappe && frappe.boot && frappe.boot.lang) || document.documentElement.lang || "ar";
	const user = () => window.frappe && frappe.session && frappe.session.user !== "Guest" && frappe.session.user;

	// Frappe's own "Connection Lost" toast: the banner below says it already, and the toast covered the tab bar
	if (window.frappe && frappe.ui && frappe.ui.toast && !frappe.ui.toast._ss_quiet) {
		const toast = frappe.ui.toast;
		frappe.ui.toast = function (opts) {
			if (opts && opts.id === "connection-status") return;
			return toast.apply(this, arguments);
		};
		frappe.ui.toast._ss_quiet = true;
	}

	// A desk page opened from its saved copy (ss_sw.js) carries the CSRF token of the session it was saved in. Before
	// the desk starts it takes this session's; a session that ended (they last 12 hours) is started again behind it,
	// by the phone app with its device token (mobile.open_site quiet), or in a browser on the sign-in page. Offline,
	// or with no answer in a few seconds, it starts as it is.
	const reopened = [];
	window.ss_reopen = (token) => (token ? fetch("/api/method/coptic_sunday_school.mobile.open_site", { method: "POST", credentials: "same-origin",
		headers: { "Content-Type": "application/x-www-form-urlencoded", Accept: "application/json", "X-SS-Sync": "1" },
		body: new URLSearchParams({ token, quiet: 1 }) }).then((r) => r.json()).then((r) => {
		const m = r.message || {};
		if (m.csrf_token) frappe.csrf_token = m.csrf_token;
		else location.href = "/login?ss_unlinked=1";
	}) : Promise.resolve(location.assign("/login"))).catch(() => {}).finally(() => reopened.splice(0).forEach((ok) => ok()));
	const session = async () => {
		if (!navigator.onLine) return;
		const r = await fetch("/api/method/coptic_sunday_school.mobile.session_info", { credentials: "same-origin",
			headers: { Accept: "application/json", "X-SS-Sync": "1" } });
		const m = (await r.json()).message || {};
		const me = frappe.boot && frappe.boot.user && frappe.boot.user.name;
		if (m.user && m.user !== "Guest") {
			if (m.user === me) return (frappe.csrf_token = m.csrf_token);
			location.replace(`${location.pathname}?ss_fresh=${Date.now()}`);  // someone else signed in here: the page as the server has it
			return new Promise(() => {});
		}
		if (in_app && window.CopticData) return new Promise((ok) => { reopened.push(ok); app({ reopen: true }); });
		location.href = `/login?redirect-to=${encodeURIComponent(location.pathname + location.search)}`;
		return new Promise(() => {});
	};
	if (window.ss_from_copy && window.frappe && frappe.start_app) {
		const start = frappe.start_app;
		let started = false;
		const go = () => {
			if (started) return;
			started = true;
			start();
		};
		frappe.start_app = () => {
			setTimeout(go, 6000);
			session().then(go, go);
			// a copy the desk could not start from (saved before a big change): the page from the server instead
			setTimeout(() => {
				if (!navigator.onLine || (frappe.container && frappe.container.page) || !navigator.serviceWorker.controller) return;
				window.ss_reload();
			}, 9000);
		};
	}

	// Load the page again from the server, never from its saved copy: the app's refresh (its menu, site_view.dart) and
	// any reload asked for. A reload alone isn't enough: WebKit doesn't tell the service worker it is one, so the copy
	// came back and a new version showed only on the next opening (2026-11-04). The worker says it knows, then we go.
	window.ss_reload = () => {
		const sw = navigator.serviceWorker && navigator.serviceWorker.controller;
		let gone = false;
		const go = () => { if (!gone) { gone = true; location.reload(); } };
		if (!sw) return go();
		const ch = new MessageChannel();
		ch.port1.onmessage = go;
		sw.postMessage({ fresh: location.pathname + location.search }, [ch.port2]);
		setTimeout(go, 500);
	};

	// The app's تحديث (its ⋯ menu, site_view.dart; asked for on 2026-11-05): a hard refresh. Everything the site keeps
	// to show itself goes (its saved copies and the worker that serves them; the app empties the web view's own cache
	// first), and the page loads from the server as on a first visit. The sign-in and what is being written stay
	// (cookies, local storage). Offline, nothing is thrown away: there would be nothing to show.
	window.ss_hard_reload = async () => {
		if (!navigator.onLine) return window.ss_reload();
		const wait = (p) => Promise.race([p, new Promise((ok) => setTimeout(ok, 1500))]).catch(() => {});
		await wait((async () => {
			if (window.caches) await Promise.all((await caches.keys()).map((k) => caches.delete(k)));
			if (navigator.serviceWorker) await Promise.all((await navigator.serviceWorker.getRegistrations()).map((r) => r.unregister()));
		})());
		location.reload();
	};

	if ("serviceWorker" in navigator) {
		navigator.serviceWorker.register("/sw.js", { scope: "/" }).then(() => navigator.serviceWorker.ready)
			.then((reg) => reg.active && reg.active.postMessage({ lang: lang(), user: user() || undefined })).catch(() => {});
		navigator.serviceWorker.addEventListener("message", (e) => e.data && e.data.queued && banner());
	}

	// ---- the changes made offline (ss_sw.js keeps them in IndexedDB), sent in order once online ----
	const done = (r) => new Promise((ok, fail) => { r.onsuccess = () => ok(r.result); r.onerror = () => fail(r.error); });
	const queue = async (mode) => {
		const r = indexedDB.open("ss-offline", 1);
		r.onupgradeneeded = () => r.result.createObjectStore("queue", { keyPath: "id", autoIncrement: true });
		return (await done(r)).transaction("queue", mode).objectStore("queue");
	};
	const waiting = () => (window.indexedDB ? queue("readonly").then((q) => done(q.getAll())).catch(() => []) : Promise.resolve([]));
	let syncing = null;
	const sync = () => (syncing = syncing || send().finally(() => (syncing = null)));
	const send = async () => {
		if (!navigator.onLine || !user() || !frappe.csrf_token) return;
		let sent = 0;
		const failed = [];
		for (const c of await waiting()) {
			if (c.user && c.user !== user()) {  // someone else's, who signed in here before: not sent as this user
				await queue("readwrite").then((q) => done(q.delete(c.id)));
				continue;
			}
			let r, body;
			try {
				r = await fetch(`/api/method/${c.method}`, { method: "POST", credentials: "same-origin", body: JSON.stringify(c.args),
					headers: { "Content-Type": "application/json", Accept: "application/json", "X-Frappe-CSRF-Token": frappe.csrf_token, "X-SS-Sync": "1" } });
				body = await r.json().catch(() => ({}));
			} catch (err) {
				break;  // the network went again: the rest later
			}
			// not signed in (yet): the rest later, when the app has signed in again
			if (body.session_expired || r.status === 401 || body.exc_type === "CSRFTokenError") break;
			if (!r.ok) {
				let why = "";
				try { why = JSON.parse(JSON.parse(body._server_messages)[0]).message; } catch (err) { why = body.exception || r.statusText; }
				failed.push({ c, why });
			} else sent++;
			await queue("readwrite").then((q) => done(q.delete(c.id)));
		}
		banner();
		if (sent) {
			frappe.show_alert({ message: __("{0} changes made offline were saved", [sent]), indicator: "green" });
			window.jQuery && jQuery(document).trigger("ss-synced");
		}
		if (failed.length) {
			const who = (c) => (window.ss && ss.link ? ss.link("Sunday School Student", c.args.student, c.label || c.args.student)
				: frappe.utils.escape_html(c.label || c.args.student));
			frappe.msgprint({ title: __("Not saved"), indicator: "red", message: `<p>${__("These changes made offline were not saved:")}</p><ul>${failed.map(({ c, why }) =>
				`<li>${c.method.endsWith(".save_student") ? __("Profile of {0}", [who(c)]) : __("Follow-up of {0}", [who(c)])}: ${frappe.utils.escape_html(String(why || ""))}</li>`).join("")}</ul>` });
		}
	};

	// Frappe's desk takes a missing user_id cookie for a signed-out session and shows "Your session has expired". That
	// cookie lasts only while the browser runs, so the phone app loses it each time it is reopened, while the sign-in
	// itself (sid) stays: offline, the saved desk then says the session expired. It is put back from the page's own
	// user; a session that really ended is still reported, as the server says so itself (session_expired).
	const keep_user_cookie = () => {
		const user = window.frappe && frappe.boot && frappe.boot.user && frappe.boot.user.name;
		if (!user || user === "Guest" || /(^|;\s*)user_id=/.test(document.cookie)) return;
		document.cookie = `user_id=${encodeURIComponent(user)}; path=/; SameSite=Lax`;
	};
	keep_user_cookie();
	document.addEventListener("DOMContentLoaded", keep_user_cookie);

	// The phone app's own sign-in, which never expires (mobile.link_device / open_site): the app asks for a device
	// token once it shows a signed-in page, and is told when the user signs out here, so that it forgets it.
	const app = (message) => window.CopticData && window.CopticData.postMessage(JSON.stringify(message));
	if (in_app) {
		window.ss_link_device = (info) => {
			const csrf = (window.frappe && frappe.csrf_token) || "";
			return fetch("/api/method/coptic_sunday_school.mobile.link_device", {
				method: "POST", credentials: "same-origin",
				headers: { "Content-Type": "application/json", "X-Frappe-CSRF-Token": csrf, Accept: "application/json" },
				body: JSON.stringify(info || {}),
			}).then((r) => (r.ok ? r.json() : null)).then((r) => r && r.message && app({ token: r.message.token })).catch(() => {});
		};
		if (window.jQuery) {
			jQuery(document).ajaxComplete((e, xhr, settings) => {
				if (xhr.status === 200 && /(^|[/.=])logout(\b|$)/.test(`${settings.url || ""} ${typeof settings.data === "string" ? settings.data : ""}`)) {
					app({ signed_out: true });
				}
			});
		}
		// the desk's "Your session has expired" box: the app signs in again by itself, so straight on to it; offline
		// nothing is asked of the server, so the saved copy stays
		if (window.frappe && frappe.Application) {
			frappe.Application.prototype.handle_session_expired = function () {
				if (navigator.onLine) this.redirect_to_login();
			};
		}
	}

	// the page head turns into a bar once the page scrolls under it (the CSS below): the page itself, or the screen
	// moved up over the keyboard
	// (the desk scrolls inside .main-section, not the window: ss_top)
	const main = () => document.querySelector(".main-section");
	const page_top = () => Math.max(window.scrollY, (main() || {}).scrollTop || 0);
	if (in_app) {
		const vv = window.visualViewport;
		let scrolled_at = 0;
		const scrolled = () => {  // at most once a frame: it reads the scroll position, which lays the page out if it was touched
			if (scrolled_at) return;
			scrolled_at = requestAnimationFrame(() => {
				scrolled_at = 0;
				document.documentElement.classList.toggle("ss-scrolled", page_top() > 4 || !!(vv && vv.offsetTop > 4));
			});
		};
		// the keyboard covers the page, as in Safari (site_view.dart): how much of the screen it takes (--ss-kb) lifts
		// what is fixed to the bottom (a sheet) over it. Only as the keyboard comes and goes (not at every scroll, which
		// laid the whole page out again and again), and only when it changed.
		let kb = -1;
		const keyboard = () => {
			const h = Math.max(0, Math.round(window.innerHeight - vv.height));
			if (h === kb) return;
			kb = h;
			document.documentElement.style.setProperty("--ss-kb", `${h > 80 ? h : 0}px`);
		};
		vv && vv.addEventListener("resize", keyboard);
		document.addEventListener("scroll", scrolled, { passive: true, capture: true });
		window.visualViewport && window.visualViewport.addEventListener("scroll", scrolled);
		window.visualViewport && window.visualViewport.addEventListener("resize", scrolled);
		window.jQuery && jQuery(document).on("page-change", () => setTimeout(scrolled, 0));
		scrolled();
	}

	// back to the top of the page (a tap on the status bar in the phone app, as on an iPhone: site_view.dart), or of
	// the sheet on show
	window.ss_scroll_top = () => {
		const sheet = document.querySelector(".modal.show .modal-body");
		const els = (sheet ? [sheet] : [main(), document.scrollingElement]).filter(Boolean);
		els.forEach((el) => el.scrollTo({ top: 0, behavior: "smooth" }));
		setTimeout(() => els.forEach((el) => el.scrollTop > 0 && el.scrollTo({ top: 0 })), 700);  // where smooth scrolling is not
	};
	// الخدمات closed or the phone app left (site_view.dart): the page stays alive behind, so what was half done lets go
	// (arranging Home: ss_report.js listens for "ss-hidden"); a browser tab hidden is the same
	window.ss_hidden = () => document.dispatchEvent(new Event("ss-hidden"));
	// الخدمات opened again (site_view.dart): it starts on فصلى, on its Home tab (the class last chosen; my_class.js
	// route), as an app opens on its first screen (asked for on 2026-11-05). Not on the sign-in page.
	window.ss_home = () => {
		if (!window.frappe || !frappe.set_route || !frappe.session || frappe.session.user === "Guest") return;
		document.dispatchEvent(new Event("ss-home"));
		if (window.cur_dialog && cur_dialog.hide) cur_dialog.hide();
		window.jQuery && jQuery(".modal.show").modal("hide");
		const [page, klass] = frappe.get_route();
		frappe.set_route(page === "my-class" && klass ? ["my-class", klass, "reports"] : ["my-class"]);
	};
	document.addEventListener("visibilitychange", () => document.hidden && window.ss_hidden());

	// ---- the phone app as a native app (asked for on 2026-11-03: "100% app friendly") ----
	if (in_app) {
		const html = document.documentElement;
		// no pinch or double-tap zoom, and no zoom into a field being typed in
		const viewport = () => {
			let m = document.querySelector('meta[name="viewport"]');
			if (!m) {
				m = document.createElement("meta");
				m.name = "viewport";
				(document.head || html).appendChild(m);
			}
			m.content = "width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover";
		};
		viewport();
		document.addEventListener("DOMContentLoaded", viewport);

		// typing: the tab bar, the + button and the offline line stay under the keyboard, not on top of it, and a
		// tap anywhere else puts the keyboard away (there is no "Done" bar over it: AppDelegate.swift)
		const typing_in = (el) => !!(el && el.matches && el.matches('input:not([type=checkbox]):not([type=radio]):not([type=button]):not([type=submit]):not([type=file]), textarea, select, [contenteditable=""], [contenteditable="true"]'));
		document.addEventListener("focusin", (e) => typing_in(e.target) && html.classList.add("ss-typing"));
		document.addEventListener("focusout", () => setTimeout(() => html.classList.toggle("ss-typing", typing_in(document.activeElement)), 50));
		// The keyboard goes away only once the tap is over: put away as the finger lands, the page moved under it and the
		// tap landed on what came up there (Continue on the sign-in page became "Forgot password?", asked on 2026-11-04).
		let tap = null;  // the tap that began with the keyboard up: what it began on, and where that was
		const put_away = (el) => setTimeout(() => document.activeElement === el && el.blur(), 0);
		document.addEventListener("touchstart", (e) => {
			const el = document.activeElement;
			tap = null;
			if (!typing_in(el) || typing_in(e.target) || el.contains(e.target)) return;
			tap = { target: e.target, top: e.target.getBoundingClientRect().top, el };
			// a suggestion list, a date picker, a menu or the field's own control: tapping it must not close it
			if (e.target.closest && e.target.closest(".awesomplete, [role=listbox], [role=option], .datepicker, .air-datepicker, .dropdown-menu, .frappe-control, label")) tap.el = null;
		}, { passive: true });
		document.addEventListener("touchend", () => {
			const el = tap && tap.el;
			if (!el) return;
			// after the click that follows the tap (none comes on a scroll or a tap on plain text)
			const later = setTimeout(() => put_away(el), 400);
			document.addEventListener("click", () => { clearTimeout(later); put_away(el); }, { once: true, capture: true });
		}, { passive: true });
		// whatever moved the page as the tap went on (the keyboard closing by itself, a scroll into view): a click on
		// something other than what the finger came down on, which moved, is not what was meant
		document.addEventListener("click", (e) => {
			const t = tap;
			tap = null;
			if (!t || !t.target.isConnected || t.target.contains(e.target) || e.target.contains(t.target)) return;
			if (Math.abs(t.target.getBoundingClientRect().top - t.top) < 8) return;
			e.preventDefault();
			e.stopImmediatePropagation();
		}, true);

		// pull the page down at its top and let go: it loads again, as in a phone's browser
		(() => {
			const READY = 80;  // ≈ 200px of finger travel: only a long, meant pull reloads (asked for on 2026-11-03)
			let start = null, pulled = 0, el = null;
			const spinner = () => {
				if (el) return el;
				el = document.createElement("div");
				el.className = "ss-ptr";
				el.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M20 12a8 8 0 1 1-2.3-5.7"/><path d="M20 4v4.5h-4.5"/></svg>';
				document.body.appendChild(el);
				return el;
			};
			const reset = () => {
				pulled = 0;
				if (el) el.removeAttribute("style"), el.classList.remove("ready");
			};
			document.addEventListener("touchstart", (e) => {
				start = null;
				if (e.touches.length !== 1 || page_top() > 0 || document.querySelector(".modal.show") || html.classList.contains("ss-typing") || html.classList.contains("ss-composing")) return;
				// nor a drag that is not a pull: Home's pieces while arranging (moved, or sized by their corner, down as well as across)
				if (e.target.closest && e.target.closest(".ss-heatmap-scroll, .ss-handle, input, textarea, select, .ssr-pieces.editing .ssr-piece")) return;
				start = e.touches[0].clientY;
				pulled = 0;
			}, { passive: true });
			document.addEventListener("touchmove", (e) => {
				if (start == null) return;
				const dy = e.touches[0].clientY - start;
				if (dy <= 0 || page_top() > 0) {
					start = null;
					return reset();
				}
				pulled = Math.min(120, dy * 0.4);
				const s = spinner();
				s.style.opacity = String(Math.min(1, pulled / READY));
				s.style.transform = `translateY(${pulled}px) rotate(${pulled * 4}deg)`;
				if (pulled >= READY && !s.classList.contains("ready")) app({ haptic: true });
				s.classList.toggle("ready", pulled >= READY);
			}, { passive: true });
			const end = () => {
				if (start == null) return;
				start = null;
				if (pulled < READY) return reset();
				const s = spinner();
				s.classList.add("spin");
				s.style.transition = "transform .2s ease-out";
				s.style.transform = `translateY(${READY}px)`;
				// the screen's data again, in place (ss_ui.js ss.refresh_page); a page that cannot is loaded again whole
				if (!(window.ss && ss.refresh_page && ss.refresh_page())) return setTimeout(window.ss_reload, 120);
				ss.idle(500).then(() => {
					s.style.transition = "transform .25s ease-in, opacity .25s ease-in";
					s.style.transform = `translateY(${READY}px) scale(.4)`;
					s.style.opacity = "0";
					setTimeout(() => { s.classList.remove("spin"); reset(); }, 260);
				});
			};
			document.addEventListener("touchend", end);
			document.addEventListener("touchcancel", () => { start = null; reset(); });
		})();

		// a tab of the tab bar ticks under the finger, as a native one does
		document.addEventListener("click", (e) => e.target.closest && e.target.closest(".ss-tabbar-item") && app({ haptic: true }), true);

		// a link or window that would open a new tab (there are none in the app) opens here; another site's or an
		// app's link (WhatsApp, a call) goes out to its app (site_view.dart)
		document.addEventListener("click", (e) => {
			const a = e.target.closest && e.target.closest("a[target]");
			if (a && a.target !== "_self") a.removeAttribute("target");
		}, true);
		const open = window.open;
		window.open = function (url) {
			if (!url) return open.apply(window, arguments);
			location.assign(new URL(url, location.href).href);
			return null;
		};

		// the app's Back (its swipe from the edge, and its menu) goes back only within the desk: the screen it opened
		// first is marked, so the sign-in page before it is never gone back to (site_view.dart)
		if (is_desk) {
			const as_object = (x) => (x && typeof x === "object" ? x : {});
			const replace = history.replaceState.bind(history);
			history.replaceState = (state, ...rest) => replace(history.state && history.state.ss_root ? { ...as_object(state), ss_root: true } : state, ...rest);
			// a full load of the desk is the first screen, unless it is one gone back to (it is marked already)
			if (!(history.state && history.state.ss_root) && !document.referrer.includes("/desk")) replace({ ...as_object(history.state), ss_root: true }, "");
			const tell = () => setTimeout(() => app({ root: !!(history.state && history.state.ss_root) }), 0);
			const push = history.pushState.bind(history);
			history.pushState = (state, ...rest) => {
				if (window.ss_tab_root) { window.ss_tab_root = false; state = { ...as_object(state), ss_root: true }; }
				push(state, ...rest);
				tell();
			};
			window.addEventListener("popstate", tell);
			tell();
		}
	}

	// back online the waiting changes go first; a page opened offline is the saved copy, so it is then opened again
	const opened_offline = !navigator.onLine;
	window.addEventListener("online", () => sync().catch(() => {}).then(() => opened_offline && location.reload()));
	window.addEventListener("load", () => setTimeout(() => window.frappe && sync().catch(() => {}), 1500));

	const banner = async () => {
		const n = navigator.onLine ? 0 : (await waiting()).filter((c) => !c.user || c.user === user()).length;
		let el = document.querySelector(".ss-offline");
		document.documentElement.classList.toggle("ss-is-offline", !navigator.onLine);
		if (navigator.onLine) return el && el.remove();
		if (!el) {
			el = document.createElement("div");
			el.className = "ss-offline";
			el.setAttribute("role", "status");
			document.body.prepend(el);
		}
		const ar = lang().startsWith("ar");
		el.textContent = (ar ? "لا يوجد اتصال: اخر نسخه محفوظه" : "Offline: the last saved copy")
			+ (n ? (ar ? ` · ${n} تغيير ينتظر الاتصال` : ` · ${n} waiting to be sent`) : (ar ? "، والتغييرات تحتاج الى الانترنت" : ". Changes need the internet."));
	};
	window.addEventListener("online", banner);
	window.addEventListener("offline", banner);
	document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", banner) : banner();

	// the style is here so that every page has it (the website pages don't load the desk's CSS)
	const css = document.createElement("style");
	css.textContent = `.ss-offline { position: fixed; top: 0; left: 0; right: 0; z-index: 1100; height: 28px; line-height: 28px;
		background: #f9e8c8; color: #5c3b00; text-align: center; font-size: 12px; padding: 0 12px; white-space: nowrap;
		pointer-events: none;
		overflow: hidden; text-overflow: ellipsis; }
	html:not(.ss-in-app).ss-is-offline body { padding-top: 28px !important; }
	html.ss-in-app .navbar, html.ss-in-app header.navbar, html.ss-in-app .web-footer, html.ss-in-app footer.web-footer { display: none !important; }
	html.ss-in-app { --navbar-height: 0px; }
	html.ss-in-app body { padding-top: 0 !important; }
	/* the page head as a WeChat mini program's: nothing behind its title and the capsule while the page is at the top,
	   the page's own top showing under the status bar; once the page scrolls under it, a light frosted bar */
	html.ss-in-app .page-head { top: 0 !important; padding-top: var(--ss-app-top, 0px); background: transparent !important;
		border-bottom: 0 !important; box-shadow: none !important; transition: background-color .2s, box-shadow .2s; }
	html.ss-in-app.ss-scrolled .page-head { background: color-mix(in srgb, var(--bg-color, #fff) 88%, transparent) !important;
		backdrop-filter: saturate(180%) blur(20px); -webkit-backdrop-filter: saturate(180%) blur(20px);
		box-shadow: 0 0.5px 0 rgba(0, 0, 0, 0.12) !important; }
	html.ss-in-app .page-head .es-breadcrumbs, html.ss-in-app .page-head .es-breadcrumbs * { font-size: 17px !important;
		font-weight: 600 !important; }
	html.ss-in-app .page-head .page-head-content { padding: 0 104px; height: 48px; min-height: 48px; }
	html.ss-in-app .page-head .page-title { flex: 1 1 auto; min-width: 0; justify-content: center; text-align: center; }
	html.ss-in-app .page-head .title-area { justify-content: center; margin: 0 auto; }
	html.ss-in-app .page-head .sidebar-toggle-btn { display: none !important; }
	html.ss-in-app .navbar-modal-search-mobile { display: none !important; }
	/* what sticks while the page scrolls (a page's tabs, a form's tabs) sticks under the floating page head, not behind it */
	html.ss-in-app.ss-desk md-tabs.ss-tabs, html.ss-in-app.ss-desk .form-tabs-list { top: calc(var(--ss-app-top, 0px) + 48px) !important; }
	/* pinned under the page head, a page's tabs are part of the same frosted bar */
	html.ss-in-app.ss-scrolled md-tabs.ss-tabs { --md-primary-tab-container-color: transparent;
		background: color-mix(in srgb, var(--bg-color, #fff) 88%, transparent); backdrop-filter: saturate(180%) blur(20px);
		-webkit-backdrop-filter: saturate(180%) blur(20px); }
	/* a list's save bar ("3 selected · Give points", attendance) sits on the tab bar, always in reach */
	html.ss-in-app body.ss-has-tabbar .ss-bar { bottom: calc(64px + var(--ss-app-bottom, 0px)) !important; padding-bottom: 10px !important; }
	html.ss-in-app:not(.ss-typing) body.ss-has-tabbar:has(.ss-bar:not(.hidden)) .ss-fab { bottom: calc(144px + var(--ss-app-bottom, 0px)) !important; }
	/* pull to refresh */
	.ss-ptr { position: fixed; z-index: 1030; top: calc(var(--ss-app-top, 0px) + 12px); left: calc(50% - 18px); width: 36px; height: 36px;
		border-radius: 50%; background: var(--bg-color, #fff); box-shadow: 0 2px 8px rgba(0, 0, 0, .18); color: var(--ss-on-variant, #777);
		display: flex; align-items: center; justify-content: center; opacity: 0; pointer-events: none; }
	.ss-ptr svg { width: 20px; height: 20px; }
	.ss-ptr.ready { color: var(--ss-primary, #27885a); }
	.ss-ptr.spin svg { animation: ss-ptr-spin .8s linear infinite; }
	@keyframes ss-ptr-spin { to { transform: rotate(360deg); } }
	html.ss-in-app:not(.ss-desk) body { padding-top: calc(var(--ss-app-top, 0px) + 48px) !important; }
	/* the tab bar reaches the bottom edge, above the home indicator, white as a mini program's */
	html.ss-in-app .ss-tabbar { padding-bottom: calc(6px + var(--ss-app-bottom, 0px)) !important;
		background: var(--bg-color, #fff) !important; backdrop-filter: none; -webkit-backdrop-filter: none; }
	html.ss-in-app body.ss-has-tabbar { padding-bottom: calc(64px + var(--ss-app-bottom, 0px)) !important; }
	html.ss-in-app body.ss-has-tabbar .ss-fab { bottom: calc(80px + var(--ss-app-bottom, 0px)) !important; }
	html.ss-in-app body:not(.ss-has-tabbar) { padding-bottom: var(--ss-app-bottom, 0px) !important; }
	html.ss-in-app .ss-offline { top: auto; bottom: calc(64px + var(--ss-app-bottom, 0px)); }
	/* typing: what is fixed to the bottom stays under the keyboard; the page head is a bar over what scrolled up */
	html.ss-in-app.ss-typing .ss-tabbar, html.ss-in-app.ss-typing .ss-fab, html.ss-in-app.ss-typing .ss-offline { display: none !important; }
	html.ss-in-app.ss-typing body.ss-has-tabbar { padding-bottom: 0 !important; }
	html.ss-in-app.ss-typing .page-head { background: color-mix(in srgb, var(--bg-color, #fff) 88%, transparent) !important;
		backdrop-filter: saturate(180%) blur(20px); -webkit-backdrop-filter: saturate(180%) blur(20px);
		box-shadow: 0 0.5px 0 rgba(0, 0, 0, 0.12) !important; }
	/* a tap is a tap: no grey flash, no "copy / look up" on a long press of a button, a link or a picture */
	html.ss-in-app { -webkit-tap-highlight-color: transparent; -webkit-text-size-adjust: 100%; }
	html.ss-in-app a, html.ss-in-app img, html.ss-in-app button, html.ss-in-app .btn { -webkit-touch-callout: none; }
	html.ss-in-app .ss-tabbar, html.ss-in-app .page-head, html.ss-in-app button, html.ss-in-app .btn, html.ss-in-app .ss-tab,
	html.ss-in-app .ss-chips, html.ss-in-app .ss-card, html.ss-in-app .ss-fab, html.ss-in-app .modal-header,
	html.ss-in-app .ss-phones { -webkit-user-select: none; user-select: none; }
	/* every dialog is a bottom sheet as the app's own are (ss_ui.css .ss-sheet), clear of the capsule at the top and
	   pulled down to close (ss_ui.js) */
	html.ss-in-app .modal { padding: 0 !important; overscroll-behavior: contain; }
	html.ss-in-app .modal .modal-dialog { position: fixed; inset-inline: 0; bottom: 0; margin: 0 !important; max-width: none !important;
		width: 100% !important; transform: translateY(100%); transition: transform .22s ease-out; }
	html.ss-in-app .modal.show .modal-dialog { transform: none; }
	html.ss-in-app .modal .modal-content { border: 0; border-radius: 18px 18px 0 0; display: flex; flex-direction: column;
		max-height: calc(100vh - var(--ss-app-top, 0px) - 56px) !important; padding-bottom: var(--ss-app-bottom, 0px) !important; }
	html.ss-in-app.ss-typing .modal .modal-content { padding-bottom: 0 !important;
		max-height: calc(100vh - var(--ss-kb, 0px) - var(--ss-app-top, 0px) - 56px) !important; }
	html.ss-in-app.ss-typing .modal .modal-dialog { bottom: var(--ss-kb, 0px); }
	html.ss-in-app .modal .modal-body { overflow-y: auto; overscroll-behavior: contain; }
	html.ss-in-app .modal .modal-header { position: relative; padding-top: 18px; }
	html.ss-in-app .modal .modal-header::before { content: ""; position: absolute; top: 6px; inset-inline-start: calc(50% - 20px);
		width: 40px; height: 4px; border-radius: 2px; background: var(--gray-400, #ccc); }
	/* the desk's little messages ("Saved") under the page head, not over the tab bar */
	html.ss-in-app #alert-container { top: calc(var(--ss-app-top, 0px) + 56px) !important; bottom: auto !important;
		inset-inline: 12px !important; width: auto !important; }
	html.ss-in-app body:not(.ss-has-tabbar) .ss-offline { bottom: var(--ss-app-bottom, 0px); }`;
	document.head.appendChild(css);
})();
