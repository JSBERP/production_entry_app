/* global frappe, cint, flt, __, $ */
/**
 * Capture Production Label clicks for lamination and print GSM as "95 ( 60 + 20 + 15 )".
 * Uses capture-phase click so cached print_sticker / sticker JS cannot win.
 */
(function () {
	"use strict";

	function esc(v) {
		return frappe.utils.escape_html(String(v == null ? "" : v));
	}

	/** From item name: "W - 40.2'' ( 1020 MM )" → { inch: "40.2", mm: "1020" } */
	function parseWidthFromItemName(itemName) {
		var src = String(itemName || "");
		var inch = null;
		var mm = null;
		var mInch = src.match(/W\s*[-–]?\s*(\d+(?:\.\d+)?)/i);
		if (mInch) inch = mInch[1];
		var mMm = src.match(/\(\s*(\d+(?:\.\d+)?)\s*MM\s*\)/i);
		if (mMm) mm = mMm[1];
		return { inch: inch, mm: mm };
	}

	function resolveItemName(row) {
		var n = String((row && row.item_name) || "").trim();
		if (n) return n;
		try {
			var code = row && row.item_code;
			var it = code && locals.Item && locals.Item[code];
			if (it && it.item_name) return String(it.item_name);
		} catch (e) {
			/* ignore */
		}
		return "";
	}

	function formatWidthDisplay(row) {
		var parsed = parseWidthFromItemName(resolveItemName(row));
		var inch = parsed.inch || (parseFloat(row.width_inch || 0) || 0);
		if (!inch && inch !== 0) inch = 0;
		var disp = String(inch) + " INCHES";
		if (parsed.mm) disp += " ( " + parsed.mm + " MM )";
		return { text: disp, hasMm: !!parsed.mm };
	}

	function openLamLabel(frm, row, formattedGsm) {
		var doc = (frm && frm.doc) || {};
		var quality = String(row.quality || "").trim();
		var orderCode = String(
			row.party_code || row.order_code || doc.custom_order_code || doc.order_code || ""
		).trim();
		var widthFmt = formatWidthDisplay(row);
		var length = String(row.custom_produced_length_mtrs || row.produced_length_mtrs || "0");
		var gw = (flt(row.gross_weight) || flt(row.net_weight) || 0).toFixed(2);
		var nw = (flt(row.net_weight) || 0).toFixed(2);
		var batch = String(row.batch_no || "").trim();
		var qText = esc(quality);
		if (orderCode) qText += " &nbsp;&nbsp;|&nbsp;&nbsp; " + esc(orderCode);
		var barcodeData = batch.replace(/\\/g, "").replace(/'/g, "");
		var tr = function (label, value, extraClass) {
			return (
				"<tr><td class=\"k\">" +
				esc(label) +
				"</td><td class=\"c\">:</td><td class=\"v" +
				(extraClass ? " " + extraClass : "") +
				'">' +
				esc(value) +
				"</td></tr>"
			);
		};
		var rowsHtml =
			tr("GSM", formattedGsm, "gsm") +
			tr("LENGTH", length + " Mtrs") +
			tr("WIDTH", widthFmt.text, widthFmt.hasMm ? "width-mm" : "") +
			tr("GROSS WEIGHT", gw + " Kgs") +
			tr("NET WEIGHT", nw + " Kgs");
		var html = [
			"<!DOCTYPE html><html><head><title>Label Preview</title><style>",
			"*{box-sizing:border-box}",
			"body{font-family:Arial,Helvetica,sans-serif;margin:0;padding:0;background:#eee;color:#000}",
			".btn-panel{padding:10px;text-align:center;background:#eee}",
			".btn-panel button{padding:10px 20px;margin:0 5px;font-weight:bold;cursor:pointer}",
			".label-container{width:4in;height:4in;margin:12px auto;background:#fff;border:2px solid #000;",
			"padding:10px 14px 8px;display:flex;flex-direction:column;justify-content:space-between;overflow:hidden;line-height:1.1}",
			".header{text-align:center;flex-shrink:0;margin:0 0 4px 0}",
			".company{font-family:'Times New Roman',Times,serif;font-size:22px;font-weight:900;letter-spacing:0.3px;margin:0}",
			".email{font-size:12px;font-weight:900;margin:1px 0 0 0}",
			".quality{font-size:15px;font-weight:900;text-transform:uppercase;margin:4px 0 0 0}",
			".body{flex:1 1 auto;min-height:0;display:flex;align-items:center;padding:2px 0}",
			".body table{width:100%;height:100%;border-collapse:collapse;table-layout:fixed;margin:0}",
			".body td{border:none;padding:3px 2px;vertical-align:middle;line-height:1.15}",
			".body td.k{width:38%;font-size:13px;font-weight:900;text-align:left;text-transform:uppercase;white-space:nowrap;padding-left:4px}",
			".body td.c{width:6%;font-size:13px;font-weight:900;text-align:center}",
			".body td.v{width:56%;font-size:13px;font-weight:900;text-align:left;text-transform:uppercase;padding-left:6px;",
			"white-space:nowrap;overflow:hidden;text-overflow:clip}",
			".body td.v.gsm{font-size:11px;letter-spacing:-0.3px;white-space:nowrap}",
			".body td.v.width-mm{font-size:11px;letter-spacing:-0.2px;white-space:nowrap}",
			".bottom{flex-shrink:0;width:100%;padding-top:2px}",
			".footer-row{text-align:center;font-size:14px;font-weight:900;margin:0 0 2px 0;text-transform:uppercase;white-space:nowrap}",
			".barcode-section{text-align:center;padding:1px 0 0 0}",
			"#barcode{max-width:95%;height:auto}",
			"@media print{.btn-panel{display:none!important}@page{size:4in 4in;margin:0}",
			"body{margin:0;background:#fff}.label-container{margin:0}}",
			"</style></head><body>",
			'<div class="btn-panel"><button onclick="window.print()">PRINT</button>',
			'<button onclick="window.close()" style="margin-left:8px">CLOSE</button></div>',
			'<div class="label-container">',
			'<div class="header">',
			'<div class="company">Jayashree Spun Bond</div>',
			'<div class="email">enquiry@jayashreespunbond.com</div>',
			'<div class="quality">' + qText + "</div>",
			"</div>",
			'<div class="body"><table><colgroup>',
			'<col style="width:38%"><col style="width:6%"><col style="width:56%">',
			"</colgroup><tbody>",
			rowsHtml,
			"</tbody></table></div>",
			'<div class="bottom">',
			'<div class="footer-row">BATCH No : ' + esc(batch) + "</div>",
			'<div class="barcode-section"><svg id="barcode"></svg></div>',
			"</div></div>",
			'<script src="https://cdn.jsdelivr.net/npm/jsbarcode@3.11.0/dist/JsBarcode.all.min.js"><\/script>',
			"<script>if('" +
				barcodeData +
				"'){JsBarcode('#barcode','" +
				barcodeData +
				"',{format:'CODE128',displayValue:true,text:'" +
				barcodeData +
				"',fontSize:12,textMargin:10,height:34,width:1.6,margin:2});}<\/script>",
			"</body></html>",
		].join("");
		var pw = window.open("", "_blank", "width=900,height=650");
		if (!pw) {
			frappe.msgprint(__("Please allow pop-ups to print the label."));
			return;
		}
		pw.document.write(html);
		pw.document.close();
		console.info("[lam-gsm-v4b] opened GSM=", formattedGsm);
	}

	function formatGsm(row, p) {
		p = p || {};
		var fabric = cint(p.fabric_gsm || row.custom_fabric_gsm || row.fabric_gsm || 0);
		var lam = cint(p.lam_gsm || row.custom_lam_gsm || row.lam_gsm || 0);
		var bopp = cint(p.bopp_gsm || row.custom_bopp_gsm || row.bopp_gsm || 0);
		var total = cint(p.total_gsm || row.gsm || 0);
		var parts = [];
		if (fabric) parts.push(String(fabric));
		if (lam) parts.push(String(lam));
		if (bopp) parts.push(String(bopp));
		if (!total && parts.length) total = fabric + lam + bopp;
		if (p.formatted_gsm) return String(p.formatted_gsm);
		if (total && parts.length >= 2) return total + " ( " + parts.join(" + ") + " )";
		return String(total || row.gsm || "");
	}

	function isLamDoc(frm) {
		if (!frm || !frm.doc) return false;
		var unit = String(frm.doc.custom_unit || frm.doc.unit || "").toUpperCase();
		return cint(frm.doc.custom_is_lamination) || unit.indexOf("LAMINATION") >= 0;
	}

	function isLamRow(frm, row) {
		if (isLamDoc(frm)) return true;
		var ic = String((row && row.item_code) || "").toUpperCase();
		return ic.indexOf("-107") >= 0 || ic.indexOf("-104") >= 0;
	}

	function findRowFromButton(btn) {
		var $btn = $(btn);
		var $row = $btn.closest(".grid-row, .form-in-grid, .grid-form-row");
		var name =
			$btn.closest("[data-name]").attr("data-name") ||
			$row.attr("data-name") ||
			$row.find("[data-name]").first().attr("data-name") ||
			"";
		var frm = cur_frm;
		if (!frm || !frm.doc) return null;
		var row =
			(name && locals["Shaft Production Run Item"] && locals["Shaft Production Run Item"][name]) ||
			(frm.doc.items || []).find(function (r) {
				return r && r.name === name;
			}) ||
			null;
		// Editing Row modal: use open grid form row
		if (!row && frm.cur_grid && frm.cur_grid.grid_form && frm.cur_grid.grid_form.row) {
			row = frm.cur_grid.grid_form.row.doc;
		}
		return row;
	}

	function handleLamPrint(frm, row) {
		if (!row || !isLamRow(frm, row)) return false;
		if (!cint(row.row_ready_for_print) || !cint(row.row_locked)) {
			frappe.msgprint(__("Save Row first to lock the line and enable the label."));
			return true;
		}

		var localFmt = formatGsm(row, {});
		if (/\(\s*\d+\s*\+/.test(localFmt)) {
			openLamLabel(frm, row, localFmt);
			return true;
		}

		frappe.call({
			method: "production_entry.production_planning.lam_gsm_label.resolve_for_label_direct",
			args: {
				item_code: row.item_code || "",
				item_name: row.item_name || "",
				total_gsm: cint(row.gsm) || 0,
				row_name: row.name,
			},
			callback: function (r) {
				var p = (r && r.message) || {};
				if (cint(p.fabric_gsm)) row.custom_fabric_gsm = cint(p.fabric_gsm);
				if (cint(p.lam_gsm)) row.custom_lam_gsm = cint(p.lam_gsm);
				if (cint(p.bopp_gsm)) row.custom_bopp_gsm = cint(p.bopp_gsm);
				if (cint(p.total_gsm)) row.gsm = cint(p.total_gsm);
				openLamLabel(frm, row, formatGsm(row, p));
			},
			error: function () {
				openLamLabel(frm, row, formatGsm(row, {}));
			},
		});
		return true;
	}

	// Capture phase: stop old sticker print from opening a plain-95 window.
	document.addEventListener(
		"click",
		function (e) {
			var t = e.target;
			if (!t || !t.closest) return;
			var btn = t.closest(
				'[data-fieldname="custom_production_label"] button, [data-fieldname="custom_production_label"] .btn, [data-fieldname="print_sticker"] button, [data-fieldname="print_sticker"] .btn, [data-fieldname="custom_production_label"] a, [data-fieldname="print_sticker"] a'
			);
			if (!btn) return;
			var frm = typeof cur_frm !== "undefined" ? cur_frm : null;
			if (!frm || frm.doctype !== "Shaft Production Run") return;
			var row = findRowFromButton(btn);
			if (!row) return;
			if (!handleLamPrint(frm, row)) return;
			e.preventDefault();
			e.stopImmediatePropagation();
			e.stopPropagation();
			return false;
		},
		true
	);

	console.info("[lam-gsm-v4b] capture binder installed");
})();
