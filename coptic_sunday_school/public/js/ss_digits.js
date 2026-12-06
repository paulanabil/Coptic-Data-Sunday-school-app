// Numbers are English everywhere in the system (asked 2026-11-06): whatever is typed or pasted with Arabic-Indic (٠١٢٣٤٥٦٧٨٩)
// or Persian (۰۱۲۳۴۵۶۷۸۹) digits becomes 0-9 as it goes in, in every input, text area and rich-text box. The server does the same on
// save (arabic.normalize), so a value that never went through a browser is also clean.
(() => {
	const RE = /[٠-٩۰-۹]/g;
	const fix = (s) => s.replace(RE, (c) => String.fromCharCode(48 + (c.charCodeAt(0) & 0xf)));
	const SKIP = new Set(["checkbox", "radio", "file", "button", "submit", "range", "color"]);
	document.addEventListener("input", (e) => {
		const t = e.target;
		if (!t || !(t instanceof HTMLInputElement || t instanceof HTMLTextAreaElement) || SKIP.has(t.type)) return;
		const v = t.value;
		if (typeof v !== "string" || !RE.test(v)) return;
		RE.lastIndex = 0;
		let a = null, b = null;
		try { a = t.selectionStart; b = t.selectionEnd; } catch (_e) { /* inputs without a caret (number, email) */ }
		t.value = fix(v);
		if (a !== null) try { t.setSelectionRange(a, b); } catch (_e) { /* ignore */ }
	}, true);
	// rich-text boxes (contenteditable): the typed or pasted text is inserted already converted
	document.addEventListener("beforeinput", (e) => {
		const t = e.target;
		if (!t || !t.isContentEditable || e.inputType !== "insertText" && e.inputType !== "insertFromPaste") return;
		const text = e.data || (e.dataTransfer && e.dataTransfer.getData("text/plain")) || "";
		RE.lastIndex = 0;
		if (!RE.test(text)) return;
		RE.lastIndex = 0;
		e.preventDefault();
		document.execCommand("insertText", false, fix(text));
	}, true);
})();
