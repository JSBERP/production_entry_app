/* global frappe, cint, flt, __, $ */
/**
 * Lamination sticker GSM: always print "95 ( 60 + 20 + 15 )" from server.
 * Self-contained label window — does not rely on cached custom_print_sticker.js.
 */
(function () {
	"use strict";

	function esc(v) {
		return frappe.utils.escape_html(String(v == null ? "" : v));
	}

	function is_lamination_print(row, frm) {
		var doc = (frm && frm.doc) || {};
		if (cint(doc.custom_is_lamination)) return true;
		var unit = String(doc.custom_unit || doc.unit || "").toUpperCase();
		if (unit.indexOf("LAMINATION") >= 0) return true;
		var ic = String((row && row.item_code) || "")
			.toUpperCase()
			.replace(/\s+/g, "");
		return (
			ic.indexOf("-107") >= 0 ||
			ic.indexOf("-104") >= 0 ||
			/^107\d/.test(ic) ||
			/^104\d/.test(ic)
		);
	}

	function resolve_row(row_name, frm) {
		var f = frm || cur_frm;
		var doc = (f && f.doc) || {};
		return (
			(locals["Shaft Production Run Item"] || {})[row_name] ||
			(doc.items || []).find(function (r) {
				return r && r.name === row_name;
			}) ||
			null
		);
	}

	function open_jayashree_label(row, frm, formattedGsm, spec) {
		var doc = (frm && frm.doc) || {};
		var fields = (spec && spec.fields) || {};
		var show = function (key, fallback) {
			if (fields[key] === undefined || fields[key] === null || fields[key] === "") {
				return fallback;
			}
			return cint(fields[key]) ? 1 : 0;
		};
		var quality = String(row.quality || "").trim();
		var orderCode = String(
			row.party_code || row.order_code || doc.custom_order_code || doc.order_code || ""
		).trim();
		var widthNum = parseFloat(row.width_inch || 0) || 0;
		var length = String(row.custom_produced_length_mtrs || row.produced_length_mtrs || "0");
		var gw = (flt(row.gross_weight) || flt(row.net_weight) || 0).toFixed(2);
		var nw = (flt(row.net_weight) || 0).toFixed(2);
		var batch = String(row.batch_no || "").trim();
		var sizeW = flt(fields.width_in) || flt(spec && spec.width_in) || 4;
		var sizeH = flt(fields.height_in) || flt(spec && spec.height_in) || 4;

		var rows = "";
		if (show("show_gsm", 1)) {
			rows +=
				"<tr><td class=\"label\">GSM</td><td class=\"colon\">:</td><td class=\"value gsm-breakdown\">" +
				esc(formattedGsm) +
				"</td></tr>";
		}
		if (show("show_design_code_and_name", 0) || show("design_code_and_name", 0)) {
			var design = String(
				row.custom_design_code || row.design_code || doc.custom_design_code || ""
			).trim();
			var dname = String(
				row.custom_design_name || row.design_name || doc.custom_design_name || ""
			).trim();
			var dline = design && dname ? design + " - " + dname : design || dname || "—";
			rows +=
				"<tr><td class=\"label\">DESIGN CODE & NAME</td><td class=\"colon\">:</td><td class=\"value\">" +
				esc(dline) +
				"</td></tr>";
		}
		if (show("show_color", 0)) {
			rows +=
				"<tr><td class=\"label\">COLOR</td><td class=\"colon\">:</td><td class=\"value\">" +
				esc(row.color || "") +
				"</td></tr>";
		}
		if (show("show_length", 1)) {
			rows +=
				"<tr><td class=\"label\">LENGTH</td><td class=\"colon\">:</td><td class=\"value\">" +
				esc(length) +
				" Mtrs</td></tr>";
		}
		if (show("show_width", 1)) {
			var widthDisp = String(widthNum) + " INCHES";
			var mmM = String(row.item_name || "").match(/\(\s*(\d+(?:\.\d+)?)\s*MM\s*\)/i);
			if (mmM && mmM[1]) widthDisp += " ( " + mmM[1] + " MM )";
			rows +=
				"<tr><td class=\"label\">WIDTH</td><td class=\"colon\">:</td><td class=\"value\">" +
				esc(widthDisp) +
				"</td></tr>";
		}
		if (show("show_gw", 1)) {
			rows +=
				"<tr><td class=\"label\">GROSS WEIGHT</td><td class=\"colon\">:</td><td class=\"value\">" +
				esc(gw) +
				" Kgs</td></tr>";
		}
		if (show("show_nw", 1)) {
			rows +=
				"<tr><td class=\"label\">NET WEIGHT</td><td class=\"colon\">:</td><td class=\"value\">" +
				esc(nw) +
				" Kgs</td></tr>";
		}

		var qText = esc(quality);
		if (show("show_order_code", 1) && orderCode) {
			qText += " &nbsp;&nbsp;|&nbsp;&nbsp; " + esc(orderCode);
		}

		var header = "<div class=\"header\">";
		if (show("show_company", 1)) {
			header += "<div class=\"company\">Jayashree Spun Bond</div>";
		}
		if (show("show_email", 1)) {
			header += "<div class=\"email\">enquiry@jayashreespunbond.com</div>";
		}
		if (show("show_quality", 1)) {
			header += "<div class=\"quality\">" + qText + "</div>";
		}
		header += "</div>";

		var footer = show("show_batch", 1)
			? "<div class=\"footer-row\">BATCH No : " + esc(batch) + "</div>"
			: "";
		var barcode = show("show_barcode", 1)
			? "<div class=\"barcode-section\"><svg id=\"barcode\"></svg></div>"
			: "";
		var barcodeData = String(batch || "").replace(/\\/g, "").replace(/'/g, "");

		var html = [
			"<!DOCTYPE html><html><head><title>Label Preview</title><style>",
			"body{font-family:Arial,sans-serif;margin:0;padding:0;background:#f5f5f5;color:#000}",
			".btn-panel{padding:10px;text-align:center}",
			".btn-panel button{padding:10px 20px;margin:0 5px;font-weight:bold;cursor:pointer}",
			".label-container{line-height:1.1;width:" +
				sizeW +
				"in;height:" +
				sizeH +
				"in;margin:12px auto;background:#fff;border:2px solid #000;box-sizing:border-box;padding:10px 15px;display:flex;flex-direction:column;justify-content:space-between;overflow:hidden}",
			".header{text-align:center;margin-bottom:6px}",
			".company{font-family:'Times New Roman',Times,serif;font-size:24px;font-weight:900;margin:0 0 1px 0}",
			".email{font-size:13px;font-weight:900;margin:0 0 1px 0}",
			".quality{font-size:17px;font-weight:900;text-transform:uppercase;margin:3px 0 0 0}",
			".body-table{flex:1;display:flex;align-items:stretch;padding:3px 0;min-height:0}",
			".body-table table{width:100%;height:100%;border-collapse:collapse;margin:0}",
			".body-table td{padding:2px;border:none;vertical-align:middle;line-height:1.15}",
			".label{width:39%;font-size:13px;font-weight:900;text-align:left;padding-left:5px;text-transform:uppercase;white-space:nowrap}",
			".colon{width:4%;text-align:center;font-weight:900;font-size:13px}",
			".value{width:57%;font-size:13px;font-weight:900;text-align:left;padding-left:8px;text-transform:uppercase;word-break:break-word}",
			".value.gsm-breakdown{font-size:12px;letter-spacing:-0.2px}",
			".footer-row{text-align:center;font-size:15px;font-weight:900;margin:0 0 3px 0;text-transform:uppercase}",
			".barcode-section{text-align:center;padding:2px 0}",
			"#barcode{max-width:95%;height:auto}",
			"@media print{.btn-panel{display:none!important}@page{size:" +
				sizeW +
				"in " +
				sizeH +
				"in;margin:0}body{margin:0;background:#fff}.label-container{margin:0}}",
			"</style></head><body>",
			'<div class="btn-panel"><button onclick="window.print()">PRINT</button><button onclick="window.close()" style="margin-left:8px">CLOSE</button></div>',
			'<div class="label-container">',
			header,
			'<div class="body-table"><table>',
			rows,
			"</table></div>",
			'<div class="bottom-block">',
			footer,
			barcode,
			"</div></div>",
			'<script src="https://cdn.jsdelivr.net/npm/jsbarcode@3.11.0/dist/JsBarcode.all.min.js"><\/script>',
			"<script>if('" +
				barcodeData +
				"'){JsBarcode('#barcode','" +
				barcodeData +
				"',{format:'CODE128',displayValue:true,text:'" +
				barcodeData +
				"',fontSize:12,textMargin:14,height:36,width:1.7,margin:2});}<\/script>",
			"</body></html>",
		].join("");

		var pw = window.open("", "_blank", "width=900,height=650");
		if (!pw) {
			frappe.msgprint(__("Please allow pop-ups to print the label."));
			return;
		}
		pw.document.write(html);
		pw.document.close();
	}

	function install() {
		if (frappe.generate_sticker_flow && frappe.generate_sticker_flow.__lamGsmV3b) {
			return;
		}
		var prev = frappe.generate_sticker_flow;

		frappe.generate_sticker_flow = function (row_name, frm) {
			var f = frm || cur_frm;
			var row = resolve_row(row_name, f);
			if (!row) {
				if (typeof prev === "function") prev(row_name, frm);
				return;
			}
			if (!is_lamination_print(row, f)) {
				if (typeof prev === "function") prev(row_name, f);
				return;
			}

			var run = function (formatted, spec) {
				open_jayashree_label(row, f, formatted, spec || {});
			};

			frappe.call({
				method:
					"production_entry.production_planning.doctype.shaft_production_run.shaft_production_run.resolve_lamination_gsm_parts_for_label",
				args: {
					item_code: row.item_code || "",
					item_name: row.item_name || "",
					total_gsm: cint(row.gsm) || 0,
					row_name: row_name,
				},
				callback: function (r) {
					var p = (r && r.message) || {};
					var formatted = String(p.formatted_gsm || "").trim();
					if (!formatted) {
						var parts = [];
						if (cint(p.fabric_gsm)) parts.push(String(cint(p.fabric_gsm)));
						if (cint(p.lam_gsm)) parts.push(String(cint(p.lam_gsm)));
						if (cint(p.bopp_gsm)) parts.push(String(cint(p.bopp_gsm)));
						var total = cint(p.total_gsm) || cint(row.gsm) || 0;
						formatted =
							total && parts.length >= 2
								? total + " ( " + parts.join(" + ") + " )"
								: String(total || row.gsm || "");
					}
					row._lamination_gsm_label = formatted;
					if (cint(p.fabric_gsm)) row.custom_fabric_gsm = cint(p.fabric_gsm);
					if (cint(p.lam_gsm)) row.custom_lam_gsm = cint(p.lam_gsm);
					if (cint(p.bopp_gsm)) row.custom_bopp_gsm = cint(p.bopp_gsm);

					var raw = String(((f.doc || {}).custom_label) || "Default").trim() || "Default";
					var cached = f.doc && f.doc._label_template;
					if (cached && cached.from_template) {
						run(formatted, cached);
						return;
					}
					frappe.call({
						method:
							"production_entry.production_planning.unified_production_entry_api.get_label_template_print_spec",
						args: { name: raw },
						callback: function (res) {
							var spec = (res && res.message) || {};
							if (spec.from_template && f.doc) f.doc._label_template = spec;
							run(formatted, spec);
						},
						error: function () {
							run(formatted, {});
						},
					});
				},
				error: function (err) {
					console.error("lam gsm resolve failed", err);
					frappe.msgprint({
						title: __("GSM Label"),
						indicator: "red",
						message: __(
							"Could not load lamination GSM breakdown. Showing plain GSM."
						),
					});
					if (typeof prev === "function") prev(row_name, f);
				},
			});
		};
		frappe.generate_sticker_flow.__lamGsmV3b = true;
		console.info("[lam-gsm-v3b] sticker override installed");
	}

	install();
	$(document).on("page-change", install);
})();
