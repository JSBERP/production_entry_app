/**
 * Jayashree Spun Bond — modern split login layout.
 * Retries + MutationObserver so Frappe's late login render cannot leave the old UI.
 * v20261104-login-persist
 */
(function () {
	var LOGO = "/files/JSb.jpg59172c.jpeg";
	var MAX_TRIES = 40;
	var TRY_MS = 150;
	var tries = 0;
	var observer = null;
	var scheduled = false;

	function isLoginPage() {
		if (document.querySelector(".for-login, .form-login, .login-content, #page-login, .page-card")) {
			return true;
		}
		var path = (window.location && window.location.pathname) || "";
		return path === "/login" || path.indexOf("/login") === 0;
	}

	function findPageContent() {
		return (
			document.querySelector("#page-login .page_content") ||
			document.querySelector("#page-login .page-content") ||
			document.querySelector(".for-login .page_content") ||
			document.querySelector(".page_content") ||
			document.querySelector("#page-login")
		);
	}

	function findLoginRoot(pageContent) {
		if (!pageContent) {
			return null;
		}
		// Prefer an existing direct child wrapper; avoid :scope for older browsers.
		var kids = pageContent.children || [];
		for (var i = 0; i < kids.length; i++) {
			var el = kids[i];
			if (el && el.nodeType === 1 && !el.classList.contains("jsb-login-shell")) {
				return el;
			}
		}
		return pageContent.firstElementChild || pageContent;
	}

	function ensureShell() {
		var existing = document.querySelector(".jsb-login-shell");
		if (existing) {
			return existing;
		}

		var pageContent = findPageContent();
		if (!pageContent) {
			return null;
		}

		var loginRoot = findLoginRoot(pageContent);
		if (!loginRoot) {
			return null;
		}

		// If loginRoot is pageContent itself and empty, wait for Frappe to paint.
		if (loginRoot === pageContent && !pageContent.querySelector(".for-login, .form-login, .page-card, form")) {
			return null;
		}

		var shell = document.createElement("div");
		shell.className = "jsb-login-shell";
		shell.setAttribute("data-jsb-login-shell", "1");

		var brand = document.createElement("aside");
		brand.className = "jsb-login-brand";
		brand.setAttribute("aria-label", "Jayashree Spun Bond");

		var brandInner = document.createElement("div");
		brandInner.className = "jsb-login-brand-inner";

		var img = document.createElement("img");
		img.className = "jsb-login-banner app-logo";
		img.src = LOGO;
		img.alt = "Jayashree Spun Bond";
		img.setAttribute("data-jsb-banner", "1");

		brandInner.appendChild(img);
		brand.appendChild(brandInner);

		var formWrap = document.createElement("div");
		formWrap.className = "jsb-login-form-wrap";

		// Move current login markup into the form column (not the shell itself).
		if (loginRoot === pageContent) {
			while (pageContent.firstChild) {
				formWrap.appendChild(pageContent.firstChild);
			}
			shell.appendChild(brand);
			shell.appendChild(formWrap);
			pageContent.appendChild(shell);
		} else {
			while (loginRoot.firstChild) {
				formWrap.appendChild(loginRoot.firstChild);
			}
			shell.appendChild(brand);
			shell.appendChild(formWrap);
			loginRoot.appendChild(shell);
		}

		return shell;
	}

	function polishLogin() {
		document.documentElement.classList.add("jsb-login-page");
		if (document.body) {
			document.body.classList.add("jsb-login-page");
		}

		document.querySelectorAll(".page-card-head .app-logo, img.app-logo").forEach(function (img) {
			img.setAttribute("data-jsb-banner", "1");
			img.src = LOGO;
			img.alt = "Jayashree Spun Bond";
			img.classList.add("jsb-login-banner");
			img.classList.remove("jsb-login-mark");
		});

		document.querySelectorAll(".jsb-login-brand img.jsb-login-banner").forEach(function (img) {
			img.src = LOGO;
			img.classList.remove("jsb-login-mark");
		});

		document.querySelectorAll(".jsb-login-brand-title, .jsb-login-brand-line").forEach(function (el) {
			el.remove();
		});

		document.querySelectorAll(".btn-login-with-email-link").forEach(function (el) {
			el.style.display = "none";
		});
	}

	function applyBanner() {
		if (!isLoginPage()) {
			return false;
		}
		var shell = ensureShell();
		polishLogin();
		return !!shell;
	}

	function scheduleApply() {
		if (scheduled) {
			return;
		}
		scheduled = true;
		requestAnimationFrame(function () {
			scheduled = false;
			boot();
		});
	}

	function boot() {
		if (!isLoginPage()) {
			return;
		}
		var ok = applyBanner();
		if (ok) {
			tries = 0;
			return;
		}
		tries += 1;
		if (tries <= MAX_TRIES) {
			setTimeout(boot, TRY_MS);
		}
	}

	function startObserver() {
		if (observer || typeof MutationObserver === "undefined") {
			return;
		}
		observer = new MutationObserver(function () {
			if (!isLoginPage()) {
				return;
			}
			// Frappe re-rendered login and wiped our shell — rebuild.
			if (!document.querySelector(".jsb-login-shell")) {
				scheduleApply();
				return;
			}
			// Shell exists but classes dropped (SPA navigation) — re-polish.
			if (!document.documentElement.classList.contains("jsb-login-page")) {
				polishLogin();
			}
		});
		var root = document.documentElement || document.body;
		if (root) {
			observer.observe(root, { childList: true, subtree: true });
		}
	}

	function start() {
		startObserver();
		boot();
	}

	if (document.readyState === "loading") {
		document.addEventListener("DOMContentLoaded", start);
	} else {
		start();
	}

	window.addEventListener("hashchange", function () {
		tries = 0;
		setTimeout(boot, 50);
	});
	window.addEventListener("popstate", function () {
		tries = 0;
		setTimeout(boot, 50);
	});
})();
