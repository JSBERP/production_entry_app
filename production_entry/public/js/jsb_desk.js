/* Jayashree Spun Bond — Desk logo + reliable shortcut icons */
(function () {
	const LOGO = "/assets/production_entry/images/jsb_secondary_logo.png?v=20261110logo3";
	const FAVICON = "/assets/production_entry/images/jsb_favicon.png?v=20261110logo3";

	const SHORTCUT_ICONS = {
		"Credit Note": "file",
		"Debit Note": "file",
		"Delivery Note": "truck",
		"Journal Entry": "accounting",
		"Payment Entry": "income",
		"Purchase Invoice": "buying",
		"Sales Invoice": "sell",
		"Security Cheque": "quality",
		"Vehicle Loan": "expenses",
		"Logistics Kanban": "list",
		Employee: "hr",
		Interview: "hr",
		"Interview Feedback": "comment",
		"Interview Type": "list",
		"Job Applicant": "hr",
		"Job Offer": "hr",
		"Job Opening": "hr",
		"Staffing Plan": "hr",
		Lead: "crm",
		Opportunity: "crm",
		Prospect: "crm",
		Quotation: "sell",
		"Clubbing Sheet": "stock",
		"Colour Master": "image-view",
		"Core Size": "setting",
		"Fabric Type": "stock",
		Item: "stock",
		"Planning Sheet": "calendar",
		"Process Master": "setting",
		"Production Plan": "organization",
		"Quality Master": "quality",
		"Work Order": "organization",
		"Production Table": "list",
		"Production Board": "project",
		"Color Chart": "image-view",
		"Fabric - Shift Report": "calendar",
		"Lamination - Shift Report": "calendar",
		"Slitting - Shift Report": "calendar",
		"Flexo Printing - Shift Report": "calendar",
		"Rewinding - Shift Report": "calendar",
		"Sheet Cutting - Shift Report": "calendar",
		"Shift Wise Production Entry": "calendar",
		"GSM Production Entry": "organization",
		"Gate Pass": "restriction",
		"Internal Stock Consumption": "stock",
		"Purchase Receipt": "buying",
		"Stock Entry": "stock",
		"Purchase Order": "buying",
		Supplier: "customer",
		"Supplier Quotation": "buying",
		"Request for Quotation": "buying",
		"Material Request": "stock",
		Address: "location",
		"Bag Series": "list",
		Contact: "customer",
		Customer: "customer",
		"Customer Group": "customer",
		"Existing Deals": "crm",
		"Existing Opportunity": "crm",
		"Sales Order": "sell",
		"DESIGN MASTER": "image-view",
	};

	const DESK_ICON_VER = "20261121desk1";
	const DESK_ICON_URLS = {
		Accounts: "/assets/production_entry/images/desk_icons/accounts.svg",
		Despatch: "/assets/production_entry/images/desk_icons/despatch.svg",
		Dispatch: "/assets/production_entry/images/desk_icons/despatch.svg",
		"Desk Despatch": "/assets/production_entry/images/desk_icons/despatch.svg",
		HR: "/assets/production_entry/images/desk_icons/hr.svg",
		Marketing: "/assets/production_entry/images/desk_icons/marketing.svg",
		Planning: "/assets/production_entry/images/desk_icons/planning.svg",
		Production: "/assets/production_entry/images/desk_icons/production.svg",
		Security: "/assets/production_entry/images/desk_icons/security.svg",
		Stores: "/assets/production_entry/images/desk_icons/stores.svg",
		Buying: "/assets/production_entry/images/desk_icons/buying.svg",
		Selling: "/assets/production_entry/images/desk_icons/selling.svg",
		Reports: "/assets/production_entry/images/desk_icons/reports.svg",
	};
	/* Inline fallback so Despatch never reverts to grey letter-D if SVG 404s. */
	const DESPATCH_SVG_DATA =
		"data:image/svg+xml," +
		encodeURIComponent(
			'<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 56 56">' +
				'<rect width="56" height="56" rx="14" fill="#0F3D2E"/>' +
				'<rect x="10" y="20" width="24" height="16" rx="2" fill="none" stroke="#fff" stroke-width="3"/>' +
				'<path d="M34 26h8l4 6v4h-12" fill="none" stroke="#fff" stroke-width="3" stroke-linejoin="round"/>' +
				'<circle cx="18" cy="40" r="3.5" fill="#fff"/><circle cx="38" cy="40" r="3.5" fill="#fff"/>' +
				"</svg>"
		);

	function isDespatchLabel(label) {
		const lower = String(label || "")
			.trim()
			.toLowerCase();
		return lower.indexOf("despatch") !== -1 || lower.indexOf("dispatch") !== -1;
	}

	function deskIconUrl(label) {
		const raw = String(label || "").trim();
		if (!raw) return "";
		let url = DESK_ICON_URLS[raw] || "";
		if (!url && isDespatchLabel(raw)) {
			url = DESK_ICON_URLS.Despatch;
		}
		if (!url) return "";
		return url + (url.indexOf("?") === -1 ? "?v=" + DESK_ICON_VER : "");
	}

	function setFavicon() {
		document
			.querySelectorAll("link[rel='icon'], link[rel='shortcut icon']")
			.forEach(function (link) {
				link.setAttribute("href", FAVICON);
				link.setAttribute("type", "image/png");
				link.setAttribute("sizes", "64x64");
			});
		if (!document.querySelector("link[rel='icon']")) {
			const link = document.createElement("link");
			link.rel = "icon";
			link.type = "image/png";
			link.sizes = "64x64";
			link.href = FAVICON;
			document.head.appendChild(link);
		}
	}

	function ensureLogoAlignStyle() {
		if (document.getElementById("jsb-logo-align-style")) return;
		const style = document.createElement("style");
		style.id = "jsb-logo-align-style";
		style.textContent = [
			".sidebar-header{height:var(--navbar-height,48px)!important;min-height:var(--navbar-height,48px)!important;max-height:var(--navbar-height,48px)!important;padding:0 4px!important;margin:0!important;display:flex!important;align-items:center!important;justify-content:center!important;overflow:hidden!important;box-sizing:border-box!important;}",
			".sidebar-header .sidebar-item-icon,.sidebar-header .header-logo{width:40px!important;height:40px!important;min-width:40px!important;min-height:40px!important;max-width:40px!important;max-height:40px!important;padding:0!important;margin:0!important;display:flex!important;align-items:center!important;justify-content:center!important;overflow:hidden!important;background:transparent!important;}",
			".sidebar-header .header-logo img,.sidebar-header img.jsb-brand-logo{width:40px!important;height:40px!important;max-width:40px!important;max-height:40px!important;object-fit:contain!important;object-position:center!important;display:block!important;margin:0!important;padding:0!important;border:0!important;transform:none!important;position:static!important;}",
			".body-sidebar-container.expanded .sidebar-header{justify-content:flex-start!important;padding-left:8px!important;}",
		].join("");
		document.head.appendChild(style);
	}

	function forceHeaderLogo() {
		ensureLogoAlignStyle();

		document.querySelectorAll(".sidebar-header .header-logo").forEach(function (el) {
			let img = el.querySelector("img.jsb-brand-logo");
			if (!img) {
				el.innerHTML = "";
				img = document.createElement("img");
				img.className = "jsb-brand-logo";
				el.appendChild(img);
			}
			if (img.getAttribute("src") !== LOGO) {
				img.setAttribute("src", LOGO);
			}
			img.setAttribute("alt", "Jayashree Spun Bond");
			img.setAttribute("width", "40");
			img.setAttribute("height", "40");
			img.removeAttribute("style");
		});

		document
			.querySelectorAll(".navbar-brand img, .navbar-home img, .app-switcher-menu img")
			.forEach(function (img) {
				if (img.closest(".desktop-icon") || img.closest(".sidebar-header")) {
					return;
				}
				if (img.getAttribute("src") !== LOGO) {
					img.setAttribute("src", LOGO);
					img.setAttribute("alt", "Jayashree Spun Bond");
				}
			});
	}

	function iconHtml(name) {
		try {
			if (window.frappe && frappe.utils && frappe.utils.icon) {
				const html = frappe.utils.icon(name, "md");
				if (html && String(html).indexOf("<svg") !== -1) return html;
			}
		} catch (e) {
			/* ignore */
		}
		return (
			'<svg class="icon icon-md" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">' +
			'<rect x="5" y="3" width="14" height="18" rx="2"></rect>' +
			'<path d="M9 7h6M9 11h6M9 15h4"></path></svg>'
		);
	}

	function desktopIconLabel(el) {
		const dataId = (el.getAttribute("data-id") || "").trim();
		if (dataId) return dataId;
		const title =
			el.querySelector(".icon-title, .desktop-icon-title, .title, span") || null;
		return ((title && (title.getAttribute("title") || title.textContent)) || "")
			.trim();
	}

	function applyDesktopIconImages() {
		document.querySelectorAll("a.desktop-icon, .desktop-icon").forEach(function (el) {
			const label = desktopIconLabel(el);
			let url = deskIconUrl(label);
			// Despatch alone often falls back to grey letter-D when logo_url/img 404s.
			if (!url && isDespatchLabel(label || el.getAttribute("data-id") || el.textContent)) {
				url = DESK_ICON_URLS.Despatch + "?v=" + DESK_ICON_VER;
			}
			if (!url) return;
			el.setAttribute("data-logo", url);
			el.classList.add("jsb-has-desk-icon");
			if (isDespatchLabel(label)) el.classList.add("jsb-despatch-icon");
			let container = el.querySelector(".icon-container");
			if (!container) {
				container = document.createElement("div");
				container.className = "icon-container";
				el.insertBefore(container, el.firstChild);
			}
			const existing = container.querySelector("img.app-icon.jsb-desk-icon");
			if (existing && existing.getAttribute("src") === url) return;
			// Replace ERPNext letter tiles / blue pack icons with JSB green SVGs
			container.innerHTML = "";
			const img = document.createElement("img");
			img.className = "app-icon jsb-desk-icon";
			img.alt = label || "Desk icon";
			img.setAttribute("data-jsb-url", url);
			img.onerror = function () {
				if (img.getAttribute("data-jsb-fallback") === "1") return;
				img.setAttribute("data-jsb-fallback", "1");
				img.src = isDespatchLabel(label) ? DESPATCH_SVG_DATA : url;
			};
			img.src = url;
			container.appendChild(img);
		});
	}

	function shortcutLabel(box) {
		const titleEl = box.querySelector(".widget-title .ellipsis, .widget-title");
		if (!titleEl) return "";
		return (titleEl.getAttribute("title") || titleEl.textContent || "").trim();
	}

	function injectShortcutIcons() {
		document.querySelectorAll(".widget.shortcut-widget-box").forEach(function (box) {
			if (box.querySelector(".jsb-shortcut-icon")) return;
			const label = shortcutLabel(box);
			if (!label) return;
			const iconName = SHORTCUT_ICONS[label] || "file";
			const wrap = document.createElement("div");
			wrap.className = "jsb-shortcut-icon";
			wrap.setAttribute("data-jsb-label", label);
			wrap.innerHTML = iconHtml(iconName);
			const head = box.querySelector(".widget-head");
			if (head && head.parentNode === box) {
				box.insertBefore(wrap, head);
			} else {
				box.insertBefore(wrap, box.firstChild);
			}
		});
	}

	function patchBoot() {
		if (!(window.frappe && frappe.boot)) return;
		try {
			frappe.boot.app_logo_url = LOGO;
			if (Array.isArray(frappe.boot.app_data)) {
				frappe.boot.app_data.forEach(function (app) {
					if (app) app.app_logo_url = LOGO;
				});
			}
			if (frappe.boot.navbar_settings) {
				frappe.boot.navbar_settings.app_logo = LOGO;
			}
			if (Array.isArray(frappe.boot.desktop_icons)) {
				frappe.boot.desktop_icons.forEach(function (di) {
					if (!di) return;
					const url = deskIconUrl(di.label || di.name || "");
					if (!url) return;
					di.logo_url = url;
					di.icon_image = url;
				});
			}
		} catch (e) {
			/* ignore */
		}
	}

	function refreshAll() {
		setFavicon();
		forceHeaderLogo();
		applyDesktopIconImages();
		injectShortcutIcons();
		patchBoot();
	}

	let scheduled = null;
	function scheduleRefresh() {
		if (scheduled) return;
		scheduled = setTimeout(function () {
			scheduled = null;
			refreshAll();
		}, 50);
	}

	function startObserver() {
		if (!document.body || window.__jsbDeskObserver) return;
		window.__jsbDeskObserver = new MutationObserver(function () {
			scheduleRefresh();
		});
		window.__jsbDeskObserver.observe(document.body, {
			childList: true,
			subtree: true,
		});
	}

	function boot() {
		refreshAll();
		startObserver();
	}

	if (document.readyState === "loading") {
		document.addEventListener("DOMContentLoaded", boot);
	} else {
		boot();
	}

	document.addEventListener("toolbar_setup", refreshAll);
	document.addEventListener("page-change", function () {
		refreshAll();
		setTimeout(refreshAll, 100);
		setTimeout(refreshAll, 400);
		setTimeout(refreshAll, 1000);
	});

	// Frappe workspace widgets often mount after route change
	if (window.frappe && frappe.router && frappe.router.on) {
		try {
			frappe.router.on("change", function () {
				setTimeout(refreshAll, 150);
				setTimeout(refreshAll, 600);
			});
		} catch (e) {
			/* ignore */
		}
	}

	// Ensure live proper-case script is present (Quick Entry / desk typing).
	(function ensureLiveProperCase() {
		if (window.__pe_live_proper_case) return;
		var s = document.createElement("script");
		s.src = "/assets/production_entry/js/pe_live_proper_case.js?v=20261116proper3";
		s.async = true;
		document.head.appendChild(s);
	})();
})();
