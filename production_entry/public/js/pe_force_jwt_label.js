/* global frappe, $, __ */
/**
 * Last-load guard: webpack/GSM can re-import production_entry.bundle's older
 * custom_print_sticker and overwrite generate_sticker_flow / generate_bundle_sticker_flow.
 * Always route bundle prints through the desk sticker override handle.
 */
(function () {
	"use strict";

	var PE_JWT_VER = "20261128bundle3";
	var STICKER_SRC = "/assets/production_entry/js/custom_print_sticker.js?v=" + PE_JWT_VER;
	var reloading = false;

	function stickerMarker() {
		try {
			return String(
				(frappe.generate_sticker_flow && frappe.generate_sticker_flow.__peJwtVer) || ""
			);
		} catch (e) {
			return "";
		}
	}

	function applyHandles() {
		if (typeof window.__pe_app_generate_sticker_flow === "function") {
			frappe.generate_sticker_flow = window.__pe_app_generate_sticker_flow;
			frappe.generate_sticker_flow.__peJwtVer = PE_JWT_VER;
		}
		installBundleGuard();
	}

	function installBundleGuard() {
		var preferred = window.__pe_app_generate_bundle_sticker_flow;
		var current = frappe.generate_bundle_sticker_flow;
		if (typeof preferred === "function") {
			if (current !== preferred || !current || !current.__peBundleGuard) {
				frappe.generate_bundle_sticker_flow = function (sticker_row, frm, gridRow) {
					var fn = window.__pe_app_generate_bundle_sticker_flow || preferred;
					return fn.apply(this, arguments);
				};
				frappe.generate_bundle_sticker_flow.__peBundleGuard = true;
				frappe.generate_bundle_sticker_flow.__peJwtVer = PE_JWT_VER;
			}
			return;
		}
		if (typeof current === "function" && !current.__peBundleGuard) {
			var prev = current;
			frappe.generate_bundle_sticker_flow = function (sticker_row, frm, gridRow) {
				var fn = window.__pe_app_generate_bundle_sticker_flow || prev;
				return fn.apply(this, arguments);
			};
			frappe.generate_bundle_sticker_flow.__peBundleGuard = true;
			frappe.generate_bundle_sticker_flow.__peJwtVer = PE_JWT_VER;
		}
	}

	function ensureStickerOverride() {
		if (stickerMarker() === PE_JWT_VER && window.__pe_app_generate_bundle_sticker_flow) {
			applyHandles();
			return;
		}
		if (reloading) return;
		reloading = true;
		var s = document.createElement("script");
		s.src = STICKER_SRC + "&t=" + Date.now();
		s.onload = function () {
			reloading = false;
			applyHandles();
			console.info("[pe-jwt] sticker override reloaded", PE_JWT_VER);
		};
		s.onerror = function () {
			reloading = false;
		};
		document.head.appendChild(s);
	}

	function boot() {
		ensureStickerOverride();
		applyHandles();
	}

	window.__pe_reassert_jwt_label = boot;

	boot();
	$(document).on("page-change", function () {
		setTimeout(boot, 50);
		setTimeout(boot, 500);
		setTimeout(boot, 1500);
	});
	if (frappe.ui && frappe.ui.form && frappe.ui.form.on) {
		frappe.ui.form.on("Shaft Production Run", {
			refresh: function () {
				setTimeout(boot, 0);
				setTimeout(boot, 300);
			},
		});
	}
	setTimeout(boot, 2000);
	setTimeout(boot, 4000);
	setInterval(installBundleGuard, 2000);
})();
