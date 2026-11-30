/**
 * Live proper-case while typing — aggressive desk capture.
 * Matches by data-fieldname whitelist (no doctype resolve required).
 * Also covers Quick Entry "New Customer" by label text.
 *
 * Console check: window.__pe_live_proper_case
 * Kill: localStorage.pe_disable_live_proper_case = "1"
 */
(function () {
	"use strict";

	var VERSION = "20261130proper4";
	var KILL_KEY = "pe_disable_live_proper_case";

	var FIELDS_BY_DT = {
		Customer: ["customer_name", "alias", "customer_details"],
		Supplier: ["supplier_name", "alias", "supplier_details"],
		Address: ["address_title", "address_line1", "address_line2", "city", "county", "state"],
		Contact: ["first_name", "middle_name", "last_name", "company_name", "designation", "department"],
		Bank: ["bank_name"],
		Lead: ["first_name", "middle_name", "last_name", "lead_name", "company_name", "job_title", "city", "state"],
		Opportunity: ["title", "customer_name", "opportunity_owner"],
		Prospect: ["company_name", "prospect_name"],
		Employee: ["first_name", "middle_name", "last_name", "employee_name", "prefered_name"],
		Item: ["item_name", "description"],
		"Design Master": ["design_name", "design_code_name", "customer_name", "party_name", "description", "remarks", "notes"],
		"DESIGN MASTER": ["design_name", "design_code_name", "customer_name", "party_name", "description", "remarks", "notes"],
		"Colour Master": ["colour_name", "color_name", "description", "remarks"],
		"Quality Master": ["quality_name", "description", "remarks"],
		"Clubbing Sheet": ["driver_name", "transporter_name", "vehicle_owner", "remarks", "notes", "description"],
		Batch: ["custom_quality", "custom_colour", "description"],
		"Planning sheet": ["remarks", "description", "notes"],
		"Planning Table": ["quality", "color", "custom_quality"],
		"Planning sheet Item": ["quality", "color", "custom_quality"],
		Quotation: ["customer_name", "title", "order_lost_reason", "enq_det"],
		"Sales Order": ["customer_name", "title", "po_no", "named_place"],
		"Sales Invoice": ["customer_name", "title", "remarks", "po_no"],
		"Delivery Note": ["customer_name", "title", "remarks", "po_no"],
		"Purchase Receipt": ["supplier_name", "title", "remarks", "supplier_delivery_note"],
		"Purchase Invoice": ["supplier_name", "title", "remarks", "bill_no"],
		"Supplier Quotation": ["supplier_name", "title", "remarks"],
	};

	var ALL_FIELDS = {};
	Object.keys(FIELDS_BY_DT).forEach(function (dt) {
		FIELDS_BY_DT[dt].forEach(function (fn) {
			ALL_FIELDS[fn] = 1;
		});
	});

	// Label text → treat as these fields (Quick Entry fallback)
	var LABEL_MAP = {
		"customer name": "customer_name",
		"supplier name": "supplier_name",
		"address title": "address_title",
		"address line 1": "address_line1",
		"address line 2": "address_line2",
		"first name": "first_name",
		"last name": "last_name",
		"middle name": "middle_name",
		"company name": "company_name",
		"bank name": "bank_name",
		"item name": "item_name",
		"lead name": "lead_name",
		"design name": "design_name",
		"colour name": "colour_name",
		"color name": "color_name",
		"quality name": "quality_name",
		"driver name": "driver_name",
		"transporter name": "transporter_name",
		quality: "quality",
		color: "color",
		colour: "color",
	};

	function enabled() {
		try {
			if (window.localStorage && localStorage.getItem(KILL_KEY) === "1") return false;
		} catch (e) {}
		return true;
	}

	function properWord(w) {
		if (!w) return w;
		if (w.indexOf("@") >= 0 || w.indexOf("://") >= 0 || w.toLowerCase().indexOf("www.") === 0) return w;
		return w
			.split("-")
			.map(function (p) {
				if (!p) return p;
				return p.charAt(0).toUpperCase() + p.slice(1).toLowerCase();
			})
			.join("-");
	}

	function toProperCase(s) {
		var str = String(s == null ? "" : s);
		if (!str) return str;
		var trailing = str.match(/(\s+)$/);
		var core = trailing ? str.slice(0, -trailing[1].length) : str;
		var out = core
			.split(/(\s+)/)
			.map(function (part) {
				return /^\s+$/.test(part) ? part : properWord(part);
			})
			.join("");
		return trailing ? out + trailing[1] : out;
	}

	function getFieldname(el) {
		if (!el || !el.getAttribute) return "";
		var n = (el.getAttribute("data-fieldname") || "").trim();
		if (n) return n;
		var ctrl = el.closest ? el.closest("[data-fieldname]") : null;
		if (ctrl) {
			n = (ctrl.getAttribute("data-fieldname") || "").trim();
			if (n) return n;
		}
		// Label fallback (Quick Entry)
		var group = el.closest ? el.closest(".frappe-control, .form-group, .form-field") : null;
		if (group) {
			var lab = group.querySelector(".control-label, label, .label-area");
			if (lab) {
				var t = (lab.textContent || "").replace(/\*/g, "").replace(/\s+/g, " ").trim().toLowerCase();
				if (LABEL_MAP[t]) return LABEL_MAP[t];
			}
		}
		return "";
	}

	function shouldConvert(el) {
		if (!enabled() || !el || el.disabled || el.readOnly) return false;
		var tag = (el.tagName || "").toLowerCase();
		if (tag !== "input" && tag !== "textarea") return false;
		var type = (el.getAttribute("type") || "text").toLowerCase();
		if (type && type !== "text" && type !== "search" && type !== "tel" && type !== "") return false;
		var fn = getFieldname(el);
		if (!fn) return false;
		return !!ALL_FIELDS[fn];
	}

	function applyToInput(el) {
		if (!shouldConvert(el)) return;
		var before = el.value;
		var after = toProperCase(before);
		if (after === before) return;
		var start = el.selectionStart;
		var end = el.selectionEnd;
		el.value = after;
		try {
			if (typeof start === "number") el.setSelectionRange(start, end);
		} catch (e) {}
		// sync frm.doc if present
		try {
			var fn = getFieldname(el);
			if (typeof cur_frm !== "undefined" && cur_frm && cur_frm.doc && fn) {
				cur_frm.doc[fn] = after;
			}
			// trigger input for frameworks that listen
			el.dispatchEvent(new Event("change", { bubbles: true }));
		} catch (e2) {}
	}

	function onInput(ev) {
		applyToInput(ev.target);
	}

	function install() {
		if (window.__pe_live_proper_case && window.__pe_live_proper_case.version === VERSION) return;
		document.addEventListener("input", onInput, true);
		document.addEventListener("blur", onInput, true);
		window.__pe_live_proper_case = {
			version: VERSION,
			allFields: Object.keys(ALL_FIELDS),
			toProperCase: toProperCase,
		};
		try {
			console.info("[pe_live_proper_case]", VERSION, "installed");
		} catch (e) {}
	}

	if (document.readyState === "loading") {
		document.addEventListener("DOMContentLoaded", install);
	} else {
		install();
	}
	// Desk SPA: install again after frappe boot
	try {
		if (typeof frappe !== "undefined" && frappe.ready) {
			frappe.ready(install);
		}
	} catch (e) {}
})();
