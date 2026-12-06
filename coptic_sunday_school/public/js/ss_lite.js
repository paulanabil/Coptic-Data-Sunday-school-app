// Lite mode (asked for on 2026-11-18): the same site, with its effects off and less drawn at once, for old or slow phones
// (a 2019 phone with a 2020 web view took seconds to draw Home). Automatic by default: on for a phone that is old (its
// web view older than Chrome 100, 2 GB of memory or less, 2 cores or fewer) or that has been slow to start twice running;
// the person can set it on or off (the phone app's Settings: lib/khidma/site_view.dart calls ss_set_lite; the Me page
// in a browser). The offline copy (ss_sw.js) is untouched by it: lite changes what is drawn, never what is kept.
// Loaded first, on the desk and the website, so the page is drawn lite from its first frame.
(() => {
	const root = document.documentElement;
	const get = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };
	const put = (k, v) => { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (e) { /* kept for this page only */ } };
	const chrome = +((navigator.userAgent.match(/Chrome\/(\d+)/) || [])[1] || 0);
	const old = () => (chrome && chrome < 100) || (navigator.deviceMemory && navigator.deviceMemory <= 2)
		|| (navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 2);
	const slow = () => +(get("ss_lite_slow") || 0) >= 2;
	const pref = () => (["on", "off"].includes(get("ss_lite_pref")) ? get("ss_lite_pref") : "auto");
	const why = () => (pref() === "on" ? "set" : pref() === "off" ? "" : old() ? "old" : slow() ? "slow" : "");
	const apply = () => {
		const on = !!why();
		root.classList.toggle("ss-lite", on);
		window.ss_lite = on;
		window.ss_lite_pref = pref();
	};
	// the choice: "auto", "on" or "off"
	window.ss_set_lite = (p) => {
		const was = window.ss_lite;
		put("ss_lite_pref", ["on", "off"].includes(p) ? p : null);
		apply();
		if (was !== window.ss_lite) document.dispatchEvent(new CustomEvent("ss-lite"));
	};
	apply();

	// A web view before Chrome 105 drops every rule that uses :has() (the pages' own colours, ss_theme.css): the page and the
	// body that hold a hub are marked instead, for the same rules written with a class.
	if (!(window.CSS && CSS.supports && CSS.supports("selector(:has(*))"))) {
		let queued = 0;
		const mark = () => {
			queued = 0;
			document.querySelectorAll(".page-container").forEach((p) => p.classList.toggle("ss-has-hub", !!p.querySelector(".ss-hub")));
			if (document.body) document.body.classList.toggle("ss-has-hub", !!document.querySelector(".ss-hub"));
		};
		const watch = () => { if (!queued) queued = requestAnimationFrame(mark); };
		new MutationObserver(watch).observe(document.documentElement, { childList: true, subtree: true });
		document.addEventListener("DOMContentLoaded", watch);
	}

	// A phone that is not old on paper but is slow: the long tasks of its first seconds (over 2.5 s together) twice running
	// turn lite on for it, and a quick start puts the count back to nothing.
	if (window.ss_lite || pref() !== "auto" || !window.PerformanceObserver) return;
	let busy = 0;
	try {
		new PerformanceObserver((list) => list.getEntries().forEach((e) => { if (e.startTime < 9000) busy += e.duration; })).observe({ entryTypes: ["longtask"] });
	} catch (e) { return; }
	setTimeout(() => {
		const n = busy > 2500 ? +(get("ss_lite_slow") || 0) + 1 : 0;
		put("ss_lite_slow", n ? String(n) : null);
		if (n >= 2) { apply(); document.dispatchEvent(new CustomEvent("ss-lite")); }
	}, 10000);
})();
