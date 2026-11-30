/* global frappe, $ */
/**
 * Last-wins override for bundle Production Label.
 * Webpack keeps an inlined old "Bundle Label Preview" printer — reload desk
 * custom_print_sticker and keep generate_bundle_sticker_flow locked to it.
 */
(function () {
	"use strict";
	var VER = "20261128bundle3";
	var SRC = "/assets/production_entry/js/custom_print_sticker.js?v=" + VER;
	var lockedFn = null;

	function lockBundleFlow() {
		var preferred = window.__pe_app_generate_bundle_sticker_flow || lockedFn;
		if (typeof preferred !== "function") return false;
		lockedFn = preferred;
		if (
			frappe.generate_bundle_sticker_flow &&
			frappe.generate_bundle_sticker_flow.__peBundleLocked &&
			frappe.generate_bundle_sticker_flow.__peJwtVer === VER
		) {
			return true;
		}
		frappe.generate_bundle_sticker_flow = function (sticker_row, frm, gridRow) {
			var fn = window.__pe_app_generate_bundle_sticker_flow || lockedFn;
			return fn.apply(this, arguments);
		};
		frappe.generate_bundle_sticker_flow.__peJwtVer = VER;
		frappe.generate_bundle_sticker_flow.__peBundleLocked = true;
		return true;
	}

	function reloadSticker() {
		var s = document.createElement("script");
		s.src = SRC + "&t=" + Date.now();
		s.onload = function () {
			lockBundleFlow();
			console.info("[pe-bundle-fix] sticker loaded", VER);
		};
		document.head.appendChild(s);
	}

	function boot() {
		if (!lockBundleFlow()) reloadSticker();
		else lockBundleFlow();
	}

	reloadSticker();
	if (window.$) {
		$(document).on("page-change", function () {
			setTimeout(boot, 50);
			setTimeout(boot, 800);
		});
	}
	setInterval(lockBundleFlow, 1000);
})();
