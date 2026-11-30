// ===== CUSTOM PRINT STICKER FLOW =====

// Overwrite the print button behavior
/* v20261114-lam-gsm — overrides scheduler.bundle.js inlined sticker print */
frappe.generate_sticker_flow = function (row_name, frm) {
    var f = frm || cur_frm;
    // Drop stale Label Template field flags (e.g. missing show_job_work_type from older boot).
    _label_template_spec_cache = {};
    if (f && f.doc) {
        f.doc._label_template = null;
    }
    var row = (locals['Shaft Production Run Item'] || {})[row_name] || (f.doc.items || []).find(function (r) { return r.name === row_name; }) || (f.doc.roll_wise_entry || []).find(function (r) { return r.name === row_name; });
    if (!row) return;
    var go = function () {
        trigger_print_with_details(row_name, String(row.item_name || "").trim(), f);
    };
    // Lamination SPR / 107 items: always resolve formatted GSM from server before print.
    // (Desk locals / cached doctype_js can miss fabric+lam+BOPP and print plain "95".)
    var unit = String(((f.doc || {}).custom_unit || (f.doc || {}).unit || "")).toUpperCase();
    var ic = String(row.item_code || "").toUpperCase();
    var isLam =
        cint((f.doc || {}).custom_is_lamination) ||
        unit.indexOf("LAMINATION") >= 0 ||
        ic.indexOf("-107") >= 0 ||
        ic.indexOf("-104") >= 0 ||
        /^107\d/.test(ic.replace(/\s+/g, "")) ||
        /^104\d/.test(ic.replace(/\s+/g, "")) ||
        (typeof spr_is_lamination_label_row === "function" && spr_is_lamination_label_row(row, f));
    if (isLam) {
        frappe.call({
            method:
                "production_entry.production_planning.doctype.shaft_production_run.shaft_production_run.resolve_lamination_gsm_parts_for_label",
            args: {
                item_code: row.item_code || "",
                item_name: row.item_name || "",
                total_gsm: cint(row.gsm) || 0,
                row_name: row_name,
            },
            callback: function (res) {
                var p = (res && res.message) || {};
                if (cint(p.fabric_gsm)) {
                    row.custom_fabric_gsm = cint(p.fabric_gsm);
                    row.fabric_gsm = cint(p.fabric_gsm);
                }
                if (cint(p.lam_gsm)) {
                    row.custom_lam_gsm = cint(p.lam_gsm);
                    row.lam_gsm = cint(p.lam_gsm);
                }
                if (cint(p.bopp_gsm)) {
                    row.custom_bopp_gsm = cint(p.bopp_gsm);
                    row.bopp_gsm = cint(p.bopp_gsm);
                }
                if (cint(p.total_gsm)) row.gsm = cint(p.total_gsm);
                // Server-authored string — print path must use this, not plain Int gsm.
                if (p.formatted_gsm) {
                    row._lamination_gsm_label = String(p.formatted_gsm);
                }
                go();
            },
            error: function () {
                go();
            },
        });
        return;
    }
    go();
};
frappe.generate_sticker_flow.__peJwtVer = "20261128bundle3";
// Keep a stable handle — SPR Client Script "label format" used to overwrite generate_sticker_flow.
window.__pe_app_generate_sticker_flow = frappe.generate_sticker_flow;

/** Scandinavian 6x4: skip "Select Fields to Print" and open label directly. */
function is_scandinavian_skip_custom_dialog(row, frm) {
    var f = frm || cur_frm;
    var lt = String(((f.doc || {}).custom_label || "Default")).toLowerCase();
    var customer_id = String(
        row.custom_customer ||
        row.custom_custom_customer ||
        row.customer ||
        ((f.doc || {}).custom_customer) ||
        ((f.doc || {}).customer) ||
        ""
    ).trim();
    return (
        lt.includes("customer 4x6") ||
        lt.includes("scandinavian") ||
        customer_id === "EXP-0071"
    );
}

var _label_template_spec_cache = {};
var _LABEL_TEMPLATE_SPEC_VER = "20261124move2";

function resolve_label_template_spec(raw_label, doc, callback) {
    if (
        doc &&
        doc._label_template &&
        doc._label_template.from_template &&
        doc._label_template._pe_ver === _LABEL_TEMPLATE_SPEC_VER
    ) {
        callback(doc._label_template);
        return;
    }
    if (doc) {
        doc._label_template = null;
    }
    var key = String(raw_label || "").trim() + "|" + _LABEL_TEMPLATE_SPEC_VER;
    if (!String(raw_label || "").trim()) {
        callback(null);
        return;
    }
    if (_label_template_spec_cache[key]) {
        callback(_label_template_spec_cache[key]);
        return;
    }
    frappe.call({
        method: "production_entry.production_planning.unified_production_entry_api.get_label_template_print_spec",
        args: { name: String(raw_label || "").trim() },
        callback: function (r) {
            var spec = r && r.message && r.message.from_template ? r.message : null;
            if (spec) {
                spec._pe_ver = _LABEL_TEMPLATE_SPEC_VER;
                _label_template_spec_cache[key] = spec;
                if (doc) {
                    doc._label_template = spec;
                }
            }
            callback(spec);
        },
        error: function () {
            callback(null);
        }
    });
}

function trigger_print_with_details(row_name, item_name, frm) {
    var doc = frm.doc;
    var raw_label = (doc && doc.custom_label) || "Default";
    resolve_label_template_spec(raw_label, doc, function (spec) {
        continue_print_with_details(row_name, item_name, frm, spec);
    });
}

/** True for BOPP / lamination FG rows (legacy helpers). Design is NEVER written into COLOR —
 *  it only appears as its own line when Label Template "Design Code & Name" is checked. */
function spr_is_bopp_lamination_row(row, frm) {
    var ic = String((row && row.item_code) || "").toUpperCase().replace(/\s+/g, "");
    if (ic.indexOf("-105") >= 0 || /^105\d/.test(ic) || /^[A-Z0-9]+-105/.test(ic)) return false;
    if (ic.indexOf("-106") >= 0 || /^106\d/.test(ic) || /^[A-Z0-9]+-106/.test(ic)) return false;
    if (ic.indexOf("-107") >= 0) return true;
    if (/^107[A-Z0-9]/.test(ic)) return true;
    if (/^[A-Z0-9]+-107/.test(ic)) return true;
    if (frm && frm.doc && cint(frm.doc.custom_is_lamination)) return true;
    var unit = String(
        (frm && frm.doc && (frm.doc.custom_unit || frm.doc.unit)) ||
            (row && row.custom_unit) ||
            ""
    ).toUpperCase();
    if (unit.indexOf("LAMINATION") >= 0) return true;
    return false;
}

function spr_label_show_design(fields) {
    return !!(lt_flag(fields, "show_design_code_and_name") || lt_flag(fields, "design_code_and_name"));
}

/** Lamination PE / SPR only — used to expand GSM as "90 ( 60 + 20 )". */
function spr_is_lamination_label_row(row, frm) {
    var doc = (frm && frm.doc) || {};
    if (cint(doc.custom_is_lamination)) return true;
    var unit = String(doc.custom_unit || doc.unit || (row && row.custom_unit) || "").toUpperCase();
    if (unit.indexOf("LAMINATION") >= 0) return true;
    var ic = String((row && row.item_code) || "").toUpperCase().replace(/\s+/g, "");
    // Process prefixes 104 (lam) / 107 (BOPP lam) on FG item codes
    if (/^104\d/.test(ic) || ic.indexOf("-104") >= 0) return true;
    if (/^107\d/.test(ic) || ic.indexOf("-107") >= 0) return true;
    if (/^[A-Z0-9]+-107/.test(ic)) return true;
    // SPI fabric+lam split alone is NOT enough — plain GSM rows can carry those
    // fields after Create SPR / PE grid copy. Require unit or 104/107 process.
    return false;
}

function spr_parse_fabric_gsm_from_item(itemName, itemCode) {
    var src = String(itemName || itemCode || "");
    // "F-70", "F - 70", "F 70", or "90 ( F 70 + L 20 )"
    var m =
        src.match(/\bF\s*[-–]?\s*(\d+)\b/i) ||
        src.match(/\(\s*F\s*[-–]?\s*(\d+)\s*\+/i);
    return m ? cint(m[1]) : 0;
}

var _LAM_GSM_SUFFIX_MAP = { A: 10, B: 12, B1: 13, C: 15, D: 20, E: 30, F: 13 };

function spr_parse_lam_gsm_from_item(itemName, itemCode) {
    var name = String(itemName || "");
    // "L-20 GSM", "L 20 GSM", "L- 20 GSM", or "( F 70 + L 20 )"
    var m =
        name.match(/\bL\s*[-–]?\s*(\d+)\s*GSM\b/i) ||
        name.match(/\+\s*L\s*[-–]?\s*(\d+)\s*\)/i) ||
        name.match(/\bL\s*[-–]?\s*(\d+)\b/i);
    if (m) return cint(m[1]);
    var code = String(itemCode || "").trim().toUpperCase();
    if (code) {
        var parts = code.split("-");
        if (parts.length >= 2) {
            var suffix = parts[parts.length - 1].trim();
            if (_LAM_GSM_SUFFIX_MAP[suffix] != null) return cint(_LAM_GSM_SUFFIX_MAP[suffix]);
        }
    }
    return 0;
}

/** Parse "90 ( F 70 + L 20 )" / "90 ( F 70 + B 15 + L 20 )" from item name. */
function spr_parse_combined_gsm_breakdown(itemName) {
    var src = String(itemName || "");
    var m = src.match(
        /(\d+)\s*\(\s*F\s*[-–]?\s*(\d+)(?:\s*\+\s*B(?:OPP)?\s*[-–]?\s*(\d+))?\s*\+\s*L\s*[-–]?\s*(\d+)\s*\)/i
    );
    if (!m) return null;
    return {
        total: cint(m[1]),
        fabric: cint(m[2]),
        bopp: cint(m[3] || 0),
        lam: cint(m[4]),
    };
}

/**
 * Lamination label GSM: "90 ( 70 + 20 )" = total ( fabric + lam ).
 * With BOPP: "95 ( 60 + 20 + 15 )" = total ( fabric + lam + BOPP ).
 * Non-lamination rows keep the plain total.
 */
function spr_format_lamination_gsm_label(row, frm, fallbackGsm) {
    var plain = String(fallbackGsm != null && fallbackGsm !== "" ? fallbackGsm : (row && row.gsm) || "").trim();
    // If fallback is already expanded ("95 ( 60 + 20 + 15 )"), keep it.
    if (/\(\s*\d+\s*\+/.test(plain)) return plain;
    if (!spr_is_lamination_label_row(row, frm)) return plain;
    var breakdown = spr_parse_combined_gsm_breakdown(row && row.item_name);
    var fabric = cint((row && (row.custom_fabric_gsm || row.fabric_gsm)) || 0);
    var lam = cint((row && (row.custom_lam_gsm || row.lam_gsm || row.lamination_gsm)) || 0);
    var bopp = cint((row && (row.custom_bopp_gsm || row.bopp_gsm)) || 0);
    if (breakdown) {
        if (fabric <= 0) fabric = breakdown.fabric;
        if (lam <= 0) lam = breakdown.lam;
        if (bopp <= 0) bopp = breakdown.bopp;
    }
    if (fabric <= 0) {
        fabric = spr_parse_fabric_gsm_from_item(row && row.item_name, row && row.item_code);
    }
    if (lam <= 0) {
        lam = spr_parse_lam_gsm_from_item(row && row.item_name, row && row.item_code);
    }
    var total = cint(plain) || cint((row && row.gsm) || 0) || (breakdown && breakdown.total) || 0;
    // Chart total is finished GSM; derive fabric when lam (and optional BOPP) are known.
    if (fabric <= 0 && total > 0 && lam > 0) {
        var rem = total - lam - (bopp > 0 ? bopp : 0);
        if (rem > 0) fabric = rem;
    }
    var partsSum = fabric + lam + bopp;
    if (total <= 0) total = partsSum;
    // Order matches shop talk: fabric + lam + BOPP → "60 + 20 + 15"
    var parts = [];
    if (fabric > 0) parts.push(String(fabric));
    if (lam > 0) parts.push(String(lam));
    if (bopp > 0) parts.push(String(bopp));
    if (!total || parts.length < 2) return plain || (total ? String(total) : "");
    return String(total) + " ( " + parts.join(" + ") + " )";
}
frappe.spr_format_lamination_gsm_label = spr_format_lamination_gsm_label;

function spr_label_design_pair(row, frm) {
    var code = String(
        (row && (row.custom_design_code || row.design_code)) ||
            (frm && frm.doc && frm.doc.custom_design_code) ||
            ""
    ).trim();
    var name = String(
        (row && (row.custom_design_name || row.design_name)) ||
            (frm && frm.doc && frm.doc.custom_design_name) ||
            ""
    ).trim();
    // Same format as Label Template preview: "D-101 - FLORAL PRINT"
    if (code && name) return code + " - " + name;
    return code || name || "";
}

/** Always fabric / item colour — never design. Design uses its own label line. */
function spr_label_color_value(row, details, frm) {
    return (row && row.color) || (details && details.color) || "";
}

function continue_print_with_details(row_name, item_name, frm, spec) {
    var doc = frm.doc;
    var raw_label = ((spec && spec.name) || (doc && doc.custom_label) || "Default");
    var label_type = String(raw_label).trim().toLowerCase();
    var row = (locals['Shaft Production Run Item'] || {})[row_name] || (doc.items || []).find(function (r) { return r.name === row_name; }) || (doc.roll_wise_entry || []).find(function (r) { return r.name === row_name; });
    if (!row) return;

    var details = extract_details_enhanced(item_name, row.item_code);
    var final_gsm =
        String(row._lamination_gsm_label || "").trim() ||
        spr_format_lamination_gsm_label(row, frm, row.gsm || details.gsm || "");
    var final_color = spr_label_color_value(row, details, frm);
    var final_quality = row.quality || details.quality || "";
    var template_fields = spec && spec.fields ? spec.fields : null;
    var is_template = !!(spec && spec.from_template);

    if (is_template) {
        print_from_label_template(row, frm, spec, {
            gsm: final_gsm,
            color: final_color,
            quality: final_quality
        });
        return;
    }

    if (label_type.includes("reliance") || label_type.includes("relience")) {
        flow_reliance_cm(row_name, final_gsm, final_color, final_quality, frm);
    } else if (!is_template && label_type.includes("custom")) {
        var w_custom = row.width_inch || details.width_inch || "0";
        if (is_scandinavian_skip_custom_dialog(row, frm)) {
            frappe.run_print_logic(row_name, w_custom + " Inches", final_gsm, final_color, final_quality, frm);
        } else {
            flow_customized_label(row_name, final_gsm, final_color, final_quality, frm, w_custom);
        }
    } else {
        var w = row.width_inch || details.width_inch || "0";
        frappe.run_print_logic(row_name, w + " Inches", final_gsm, final_color, final_quality, frm, template_fields);
    }
}

function lt_flag(fields, name) {
    if (!fields || fields[name] === undefined || fields[name] === null || fields[name] === "") {
        return 0;
    }
    return cint(fields[name]) ? 1 : 0;
}

function lt_esc(value) {
    return frappe.utils.escape_html(String(value == null ? "" : value));
}

function lt_operator_employee_id(frm) {
    var doc = (frm && frm.doc) || {};
    var values = [
        doc._print_operator_id,
        doc.custom_operator1,
        doc.operator,
        doc.custom_shift_operator,
        doc.shift_operator,
        doc.custom_operator
    ].map(function (value) {
        return String(value || "").trim();
    }).filter(Boolean);
    var i;
    for (i = 0; i < values.length; i++) {
        if (/emp/i.test(values[i]) || /^[A-Z0-9]+-[A-Z0-9-]+$/i.test(values[i])) {
            return values[i];
        }
    }
    for (i = 0; i < values.length; i++) {
        if (values[i].indexOf(" ") === -1) {
            return values[i];
        }
    }
    return values[0] || "";
}

function lt_signature_box(caption, above) {
    var idLine = above
        ? "<div class=\"sig-operator\">" + lt_esc(above) + "</div>"
        : "";
    return "<div class=\"sig-col\"><div class=\"sig-sign\"></div>" + idLine + "<div class=\"sig-box\">" + caption + "</div></div>";
}

function lt_print_type(spec) {
    var bt = String((spec && (spec.base_template || spec.label_name || spec.name)) || "default").trim().toLowerCase();
    if (bt.indexOf("pp fabric") !== -1 || bt.indexOf("polypropylene") !== -1 || bt.indexOf("fabric/netting") !== -1 || bt.indexOf("fabric / netting") !== -1 || bt.indexOf("raha") !== -1) return "pp_fabric";
    if (bt.indexOf("reliance") !== -1 || bt.indexOf("relience") !== -1) return "reliance";
    if (bt.indexOf("perfect") !== -1) return "perfect";
    if (bt.indexOf("plain cc") !== -1) return "plain_cc";
    if (bt.indexOf("plain") !== -1) return "plain";
    if (bt.indexOf("bopp") !== -1) return "bopp";
    if (bt.indexOf("customer") !== -1 || bt.indexOf("scandinavian") !== -1) return "customer_4x6";
    return "default";
}

function lt_print_css(size, totalLines) {
    totalLines = totalLines || 6;
    var density = totalLines / (size.h || 4);
    // Keep the classic 4x4 look: even body rows, batch above barcode, signatures at bottom.
    // With Job Work Type (~1 extra line) only nudge fonts down slightly — no huge empty gap.
    var fontBody = "13px";
    var paddingTd = "2px 2px";
    var fontCompany = "22px";
    var fontEmail = "12px";
    var fontCust = "14px";
    var fontQuality = "15px";
    var fontFooter = "14px";
    var fontProcess = "16px";
    var padBox = "8px 14px 6px 14px";
    var sigH = "20px";
    var sigFont = "10px";
    var headerMb = "4px";
    var batchMb = "6px";
    if (density >= 4.2) {
        fontBody = "12px"; paddingTd = "1px 2px"; fontCompany = "20px"; fontEmail = "11px";
        fontCust = "13px"; fontQuality = "14px"; fontFooter = "13px"; fontProcess = "15px";
        padBox = "7px 12px 5px 12px"; sigH = "16px"; sigFont = "9px"; headerMb = "3px"; batchMb = "5px";
    }
    if (density >= 4.8) {
        fontBody = "11px"; paddingTd = "1px 2px"; fontCompany = "18px"; fontEmail = "10px";
        fontCust = "12px"; fontQuality = "13px"; fontFooter = "12px"; fontProcess = "14px";
        padBox = "6px 12px 4px 12px"; sigH = "14px"; sigFont = "9px"; headerMb = "2px"; batchMb = "4px";
    }
    return [
        "body { font-family: Arial, sans-serif; margin: 0; padding: 0; background: #f5f5f5; color: #000; }",
        ".btn-panel { padding: 10px; background: #f5f5f5; text-align: center; }",
        ".btn-panel button { padding: 10px 20px; margin: 0 5px; font-weight: bold; cursor: pointer; }",
        ".label-container { line-height: 1.1; width: " + size.w + "in; height: " + size.h + "in; margin: 12px auto;",
        "  background: white; border: 2px solid #000; box-sizing: border-box; padding: " + padBox + ";",
        "  display: flex; flex-direction: column; justify-content: space-between; overflow: hidden; }",
        ".label-container * { box-sizing: border-box; }",
        ".header { text-align: center; margin-bottom: " + headerMb + "; flex-shrink: 0; }",
        ".company { font-family: 'Times New Roman', Times, serif; font-size: " + fontCompany + "; font-weight: 900; letter-spacing: 0.5px; margin: 0 0 1px 0; }",
        ".process-name { font-size: " + fontProcess + "; font-weight: 900; margin: 0 0 1px 0; text-transform: uppercase; }",
        ".email { font-size: " + fontEmail + "; font-weight: 900; margin: 0 0 1px 0; }",
        ".customer-name { font-size: " + fontCust + "; font-weight: 900; margin: 0 0 1px 0; text-transform: uppercase; }",
        ".quality { font-size: " + fontQuality + "; font-weight: 900; text-transform: uppercase; margin: 2px 0 0 0; }",
        ".body-table { flex: 1 1 auto; display: flex; align-items: stretch; padding: 2px 0; min-height: 0; overflow: hidden; }",
        ".body-table table { width: 100%; height: 100%; border-collapse: collapse; table-layout: fixed; margin: 0; }",
        ".body-table td { padding: " + paddingTd + "; border: none; vertical-align: middle; line-height: 1.15; }",
        ".label { width: 40%; font-size: " + fontBody + "; font-weight: 900; text-align: left; padding-left: 5px; text-transform: uppercase; white-space: nowrap; }",
        ".colon { width: 5%; text-align: center; font-weight: 900; font-size: " + fontBody + "; }",
        ".value { width: 55%; font-size: " + fontBody + "; font-weight: 900; text-align: left; padding-left: 6px; text-transform: uppercase; white-space: nowrap; overflow: hidden; text-overflow: clip; }",
        ".value.gsm-breakdown { font-size: " + (density >= 4.5 ? "10px" : "11px") + "; letter-spacing: -0.2px; }",
        ".bottom-block { flex: 0 0 auto; width: 100%; padding-top: 2px; }",
        ".footer-row { text-align: center; font-size: " + fontFooter + "; font-weight: 900; margin: 0 0 " + batchMb + " 0; white-space: nowrap; text-transform: uppercase; }",
        ".barcode-section { text-align: center; padding: 0; margin: 0 0 2px 0; overflow: visible; line-height: 1; }",
        "#barcode { max-width: 92%; height: auto; display: inline-block; margin: 0; }",
        ".signatures-row { display: flex; justify-content: space-around; align-items: flex-end; padding-top: 4px; padding-bottom: 1px; }",
        ".sig-col { width: 40%; text-align: center; }",
        ".sig-operator { font-size: " + sigFont + "; font-weight: 400; line-height: 1.1; margin-bottom: 2px; }",
        ".sig-sign { height: " + sigH + "; }",
        ".sig-box { font-size: " + sigFont + "; font-weight: 900; text-align: center; border-top: 1px solid #000; padding-top: 2px; }",
        "@media print { .btn-panel { display: none !important; } @page { size: " + size.w + "in " + size.h + "in; margin: 0; } body { margin: 0; background: #fff; } .label-container { margin: 0; } }"
    ].join("\n");
}

/** Export-style PP fabric / netting label (matches POLYPROPYLENE FABRIC/ NETTING sample). */
function pp_fabric_width_cm(row, details) {
    var inch = parseFloat((row && (row.width_inch || row.custom_width_inch)) || (details && details.width_inch) || 0) || 0;
    if (inch > 0) return Math.round(inch * 2.54);
    var code = String((row && row.item_code) || "");
    if (code.length >= 4 && /^\d+$/.test(code.slice(-4))) {
        var mm = parseFloat(code.slice(-4)) || 0;
        if (mm > 0) return Math.round(mm / 10);
    }
    return "";
}

/** Exposed for GSM / spr_label — do not rely only on generate_sticker_flow override. */
frappe.print_pp_fabric_netting_label = function (row, frm, spec, details, fields) {
	print_pp_fabric_netting_label(row, frm, spec, details, fields);
};

frappe.is_pp_fabric_label_spec = function (spec, doc) {
	var bt = String(
		(spec && (spec.base_template || spec.label_name || spec.name)) ||
			(doc && (doc.custom_label || doc.label_name)) ||
			""
	)
		.trim()
		.toLowerCase();
	return (
		bt.indexOf("pp fabric") !== -1 ||
		bt.indexOf("polypropylene") !== -1 ||
		bt.indexOf("fabric/netting") !== -1 ||
		bt.indexOf("fabric / netting") !== -1 ||
		bt.indexOf("raha") !== -1
	);
};

function print_pp_fabric_netting_label(row, frm, spec, details, fields) {
    var f = frm || cur_frm;
    var doc = (f && f.doc) || {};
    var size = {
        w: flt(fields && fields.width_in) || flt(spec && spec.width_in) || 4,
        h: flt(fields && fields.height_in) || flt(spec && spec.height_in) || 4
    };
    var length = String(row.custom_produced_length_mtrs || row.produced_length_mtrs || "0").trim();
    var gsm = String(
        spr_format_lamination_gsm_label(row, f, (details && details.gsm) || row.gsm || "")
    ).trim();
    var color = String(spr_label_color_value(row, details, f) || row.color || "").trim().toUpperCase();
    var widthCm = pp_fabric_width_cm(row, details);
    var gw = (flt(row.gross_weight) || flt(row.net_weight) || 0).toFixed(2);
    var nw = (flt(row.net_weight) || 0).toFixed(2);
    var batch = String(row.batch_no || "").trim();
    var rollNo = String(row.roll_no || "").trim();
    var party = String(row.party_code || row.order_code || doc.custom_order_code || doc.order_code || "").trim();
    var itemCode = String(row.item_code || "").trim();
    var barcodeData = batch || itemCode || party;

    var fld = fields || (spec && spec.fields) || {};
    var headerTitle = String(fld.header_title || (spec && spec.fields && spec.fields.header_title) || "POLYPROPYLENE FABRIC/ NETTING")
        .trim()
        .replace(/\s*\/\s*/g, "/ ");
    var hsDefault = String(fld.default_hs_code || "56039200").trim() || "56039200";
    var madeIn = String(fld.made_in_text || "MADE IN INDIA").trim() || "MADE IN INDIA";
    var widthUnit = String(fld.width_unit || "CM").trim().toUpperCase() || "CM";
    var widthDisp =
        widthUnit === "INCHES"
            ? String(parseFloat((row && (row.width_inch || row.custom_width_inch)) || (details && details.width_inch) || 0) || "") + " INCHES"
            : widthCm
              ? String(widthCm) + "CM"
              : "";

    function openPp(poNumber, hsCode) {
        var d = {
            title: headerTitle,
            po: poNumber || party || "",
            hs: hsCode || hsDefault,
            gsm: gsm,
            color: color || "WHITE",
            mtr: length,
            width_disp: widthDisp,
            gw: gw,
            nw: nw,
            batch: batch,
            roll: rollNo,
            barcode: barcodeData,
            made_in: madeIn
        };
        var show = function (key, fallback) {
            if (!fld) return fallback;
            if (fld[key] === undefined || fld[key] === null || fld[key] === "") return fallback;
            return cint(fld[key]) ? 1 : 0;
        };
        var lines = [];
        if (d.title) lines.push('<div class="pp-title">' + lt_esc(d.title) + '</div>');
        if (show("show_po_number", 1) || show("show_order_code", 1)) {
            lines.push('<div class="pp-line"><span class="pp-k">P.O NUMBER</span><span class="pp-c">:</span><span class="pp-v">' + lt_esc(d.po) + '</span></div>');
        }
        if (show("show_hs_code", 1)) {
            lines.push('<div class="pp-line"><span class="pp-k">HS CODE</span><span class="pp-c">:</span><span class="pp-v">' + lt_esc(d.hs) + '</span></div>');
        }
        if (show("show_gsm", 1)) {
            lines.push('<div class="pp-line"><span class="pp-k">GSM</span><span class="pp-c">:</span><span class="pp-v">' + lt_esc(d.gsm) + '</span></div>');
        }
        if (show("show_color", 1)) {
            lines.push('<div class="pp-line"><span class="pp-k">COLOR</span><span class="pp-c">:</span><span class="pp-v">' + lt_esc(d.color) + '</span></div>');
        }
        if (show("show_length", 1)) {
            lines.push('<div class="pp-line"><span class="pp-k">MTR</span><span class="pp-c">:</span><span class="pp-v">' + lt_esc(d.mtr) + '</span></div>');
        }
        if (show("show_width", 1)) {
            lines.push('<div class="pp-line"><span class="pp-k">WIDTH</span><span class="pp-c">:</span><span class="pp-v">' + lt_esc(d.width_disp) + '</span></div>');
        }
        if (show("show_gw", 1)) {
            lines.push('<div class="pp-line"><span class="pp-k">G. WT</span><span class="pp-c">:</span><span class="pp-v">' + lt_esc(d.gw) + ' KG</span></div>');
        }
        if (show("show_nw", 1)) {
            lines.push('<div class="pp-line"><span class="pp-k">N. WT</span><span class="pp-c">:</span><span class="pp-v">' + lt_esc(d.nw) + ' KG</span></div>');
        }
        if (show("show_batch", 1)) {
            lines.push('<div class="pp-line"><span class="pp-k">BATCH NO</span><span class="pp-c">:</span><span class="pp-v">' + lt_esc(d.batch) + '</span></div>');
        }
        if (show("show_roll_no", 0)) {
            lines.push('<div class="pp-line"><span class="pp-k">ROLL NO</span><span class="pp-c">:</span><span class="pp-v">' + lt_esc(d.roll) + '</span></div>');
        }
        var barcodeHtml = show("show_barcode", 1)
            ? '<div class="pp-barcode"><svg id="pp_barcode"></svg></div>'
            : "";
        var madeHtml = show("show_made_in", 1)
            ? '<div class="pp-made">' + lt_esc(d.made_in) + '</div>'
            : "";
        var html = [
            "<html><head><title>Export Label</title><style>",
            "@media print { .btn-panel { display:none !important; } @page { size: " + size.w + "in " + size.h + "in; margin: 0; } body { margin: 0; } }",
            "body { margin:0; background:#eee; font-family: 'Times New Roman', Times, serif; }",
            ".btn-panel { padding:10px; text-align:center; background:#eee; }",
            ".btn-panel button { padding:10px 20px; margin:0 5px; font-weight:bold; cursor:pointer; }",
            ".pp-label { width:" + size.w + "in; height:" + size.h + "in; margin:12px auto; background:#fff; box-sizing:border-box;",
            " border:2px solid #000; padding:10px 10px 8px; display:flex; flex-direction:column; overflow:hidden; }",
            ".pp-title { font-family:'Times New Roman',Times,serif; font-size:16px; font-weight:900; text-align:center; text-transform:uppercase; white-space:nowrap; letter-spacing:-0.2px; line-height:1.15; margin:0 0 8px 0; width:100%; }",
            ".pp-body { flex:1 1 auto; display:flex; flex-direction:column; justify-content:flex-start; gap:3px; min-width:0; }",
            ".pp-line { font-size:15px; font-weight:700; display:flex; align-items:baseline; gap:4px; line-height:1.25; }",
            ".pp-k { min-width: 7.2em; text-transform:uppercase; }",
            ".pp-c { width:0.6em; }",
            ".pp-v { flex:1 1 auto; font-weight:700; }",
            ".pp-barcode { text-align:center; margin-top:6px; }",
            "#pp_barcode { max-width:95%; height:auto; }",
            ".pp-made { text-align:center; font-size:16px; font-weight:900; margin-top:6px; letter-spacing:0.5px; }",
            "</style></head><body>",
            '<div class="btn-panel"><button onclick="window.print()">PRINT</button><button onclick="window.close()" style="margin-left:8px;">CLOSE</button></div>',
            '<div class="pp-label"><div class="pp-body">',
            lines.join(""),
            barcodeHtml,
            madeHtml,
            "</div></div>",
            '<script src="https://cdn.jsdelivr.net/npm/jsbarcode@3.11.0/dist/JsBarcode.all.min.js"><\/script>',
            "<script>if('" + String(d.barcode).replace(/\\/g, "").replace(/'/g, "") + "'){JsBarcode('#pp_barcode','" +
                String(d.barcode).replace(/\\/g, "").replace(/'/g, "") +
                "',{format:'CODE128',displayValue:true,fontSize:13,textMargin:4,height:42,width:1.6,margin:2});}<\/script>",
            "</body></html>"
        ].join("");
        var pw = window.open("", "_blank", "width=900,height=650");
        if (pw) {
            pw.document.write(html);
            pw.document.close();
        }
    }

    var soName = String(row.sales_order || row.custom_sales_order || doc.sales_order || doc.custom_sales_order || "").trim();
    frappe.call({
        method: "production_entry.production_planning.unified_production_entry_api.get_pp_fabric_label_extras",
        args: { item_code: itemCode, party_code: party, sales_order: soName },
        callback: function (r) {
            var msg = (r && r.message) || {};
            // Prefer Label Template default HS when configured on the template.
            var hs = fld.default_hs_code ? hsDefault : String(msg.hs_code || "").trim() || hsDefault;
            openPp(String(msg.po_number || party || "").trim(), hs || hsDefault);
        },
        error: function () {
            openPp(party, hsDefault);
        }
    });
}

/** Same sticker as Label Template live preview. Values come from the roll. */
function print_from_label_template(row, frm, spec, details) {
    var saved = (spec && spec.fields) || {};
    var type = lt_print_type(spec);
    var typePreset = {
        plain: { show_company: 0, show_process: 1, show_job_work_type: 0, show_quality: 1, show_order_code: 1, show_gsm: 1, show_color: 1, show_length: 1, show_width: 1, show_gw: 1, show_nw: 1, show_batch: 1, show_barcode: 1, entered_by: 1, despatch_by: 1 },
        plain_cc: { show_company: 0, show_process: 1, show_job_work_type: 0, show_quality: 1, show_order_code: 1, show_gsm: 1, show_color: 1, show_length: 1, show_width: 1, show_gw: 1, show_nw: 1, show_batch: 1, show_barcode: 1, entered_by: 1, despatch_by: 1 },
        pp_fabric: { show_company: 0, show_process: 0, show_job_work_type: 0, show_quality: 0, show_order_code: 1, show_gsm: 1, show_color: 1, show_length: 1, show_width: 1, show_gw: 1, show_nw: 1, show_batch: 1, show_roll_no: 0, show_barcode: 1, entered_by: 0, despatch_by: 0 }
    }[type] || {};
    var fields = Object.assign({}, typePreset);
    Object.keys(saved).forEach(function (key) {
        if (key === "width_in" || key === "height_in") {
            fields[key] = saved[key];
            return;
        }
        // Keep Label Template text settings (header, HS default, units, made-in).
        if (
            key === "header_title" ||
            key === "default_hs_code" ||
            key === "made_in_text" ||
            key === "width_unit"
        ) {
            if (saved[key] === undefined || saved[key] === null || saved[key] === "") return;
            fields[key] = saved[key];
            return;
        }
        // Allow explicit 0 (unchecked) — do not treat 0 as "missing".
        if (saved[key] === undefined || saved[key] === null || saved[key] === "") return;
        fields[key] = cint(saved[key]) ? 1 : 0;
    });
    // Label Template "Show Movement Type" checkbox is the only source of truth.
    if (Object.prototype.hasOwnProperty.call(saved, "show_job_work_type")) {
        fields.show_job_work_type = cint(saved.show_job_work_type) ? 1 : 0;
    } else {
        fields.show_job_work_type = 0;
    }
    var f = frm || cur_frm;
    var doc = (f && f.doc) || {};
    var customerId = String(
        row.customer ||
        doc.customer ||
        row.custom_customer ||
        doc.custom_customer ||
        ""
    ).trim();
    var directName = String(row.customer_name || doc.customer_name || "").trim();
    // Scandinavian / Customer 4x6 Label Template must use the Article No layout
    // (same as Label Template form preview) — not the generic GSM table.
    if (type === "customer_4x6") {
        var d4 = {
            gsm: (function () {
                var pre = String(
                    (row && row._lamination_gsm_label) || (details && details.gsm) || ""
                ).trim();
                if (pre && /\(\s*\d+\s*\+/.test(pre)) return pre;
                return spr_format_lamination_gsm_label(row, f, row.gsm || (details && details.gsm) || "");
            })(),
            nw: (flt(row.net_weight) || 0).toFixed(2),
            quality: (details && details.quality) || row.quality || ""
        };
        build_customer_4x6_data(row, d4, function (label_data) {
            var html4x6 = get_customer_4x6_format(label_data);
            var pw = window.open("", "_blank", "width=920,height=520");
            if (pw) {
                pw.document.write(html4x6);
                pw.document.close();
            }
        });
        return;
    }
    var exportLayout =
        type === "pp_fabric" ||
        cint((spec && spec.export_layout) || fields.export_layout) ||
        (typeof frappe.is_pp_fabric_label_spec === "function" && frappe.is_pp_fabric_label_spec(spec, doc));
    if (exportLayout) {
        print_pp_fabric_netting_label(row, frm, spec, details, fields);
        return;
    }
    var widthNum = parseFloat(row.width_inch || details.width_inch || 0) || 0;
    // Never take width_label / item-name overrides that already contain "( NNN MM )" —
    // those leak onto GSM fabric labels. Combination / multi-width (*) is OK.
    var widthOverrideRaw = String(
        (details && (details.width_display || details.width_val || details.width_label)) ||
            row.width_label ||
            row.combination ||
            ""
    ).trim();
    var widthOverride = /\(\s*\d+(?:\.\d+)?\s*MM\s*\)/i.test(widthOverrideRaw)
        ? ""
        : widthOverrideRaw;
    var widthVal = widthOverride
        ? widthOverride
        : type === "reliance"
          ? (widthNum * 2.54).toFixed(2)
          : String(widthNum || "");
    function openLabel(customerName, jobWorkType) {
    var d = {
        company: "Jayashree Spun Bond",
        process: "Non Woven Fabrics",
        email: "enquiry@jayashreespunbond.com",
        quality: details.quality || row.quality || "",
        color: spr_label_color_value(row, details, f) || details.color || row.color || "",
        design: spr_label_design_pair(row, f) || "",
        job_work_type: String(
            jobWorkType ||
                row.custom_purpose ||
                row.job_work_type ||
                (details && (details.job_work_type || details.custom_purpose)) ||
                ""
        ).trim(),
        gsm: (function () {
            var pre = String(
                (row && row._lamination_gsm_label) || (details && details.gsm) || ""
            ).trim();
            if (pre && /\(\s*\d+\s*\+/.test(pre)) return pre;
            return spr_format_lamination_gsm_label(row, f, row.gsm || (details && details.gsm) || "");
        })(),
        width_val: widthVal,
        length: row.custom_produced_length_mtrs || row.produced_length_mtrs || "0",
        sheet_size: String(
            row.custom_sheet_size ||
                details.sheet_size ||
                details.custom_sheet_size ||
                row.sheet_size ||
                ""
        ).trim(),
        pcs_per_bundle: String(
            row.custom_pcs_per_bundle != null && row.custom_pcs_per_bundle !== ""
                ? row.custom_pcs_per_bundle
                : details.pcs_per_bundle || details.custom_pcs_per_bundle || ""
        ).trim(),
        bundle_per_bora: String(
            row.custom_bundle_per_bora != null && row.custom_bundle_per_bora !== ""
                ? row.custom_bundle_per_bora
                : details.bundle_per_bora || details.custom_bundle_per_bora || ""
        ).trim(),
        gw: (flt(row.gross_weight) || flt(row.net_weight) || 0).toFixed(2),
        nw: (flt(row.net_weight) || 0).toFixed(2),
        batch_no: row.batch_no || "",
        roll_no: row.roll_no || row.roll_numbers || "",
        order_code: row.party_code || row.order_code || doc.custom_order_code || doc.order_code || "",
        customer_name: String(customerName || directName || "").trim()
    };
    var size = {
        w: flt(fields.width_in) || flt(spec.width_in) || 4,
        h: flt(fields.height_in) || flt(spec.height_in) || 4
    };
    var tr = function (label, value) {
        var valueClass = "value";
        if (label === "GSM" && String(value || "").indexOf("(") >= 0) {
            valueClass += " gsm-breakdown";
        }
        return (
            "<tr><td class=\"label\">" +
            label +
            "</td><td class=\"colon\">:</td><td class=\"" +
            valueClass +
            "\">" +
            lt_esc(value) +
            "</td></tr>"
        );
    };
    var rows = [];
    if (lt_flag(fields, "show_job_work_type")) {
        rows.push(tr("MOVEMENT TYPE", d.job_work_type || "—"));
    }
    if (lt_flag(fields, "show_gsm")) rows.push(tr("GSM", d.gsm));
    // Only when Label Template checkbox "Design Code & Name" is checked
    if (spr_label_show_design(fields)) {
        rows.push(tr("DESIGN CODE & NAME", d.design || "—"));
    }
    if (lt_flag(fields, "show_color")) rows.push(tr("COLOR", d.color));
    var widthDisplay = String(d.width_val).replace(/ inches/ig, "").replace(/ inch/ig, "").replace(/"/g, "").trim();
    var valWidth;
    if (type === "reliance") {
        valWidth = (parseFloat(widthDisplay) || 0).toFixed(2) + " Cms";
    } else if (/inche?s?\b/i.test(String(d.width_val || "")) || /\*/.test(widthDisplay)) {
        // Bundle / preformatted width (e.g. "13 * 2.25 Inches") — keep as-is, uppercase.
        valWidth = String(d.width_val || widthDisplay).toUpperCase();
        if (!/inche?s?\b/i.test(valWidth)) {
            valWidth = widthDisplay + " INCHES";
        }
    } else {
        valWidth = widthDisplay + " INCHES";
    }
    // WIDTH: GSM / fabric = "N INCHES" only. MM only for lamination PE.
    if (type === "reliance") {
        /* keep cms already set above */
    } else {
        var _inchOnly =
            parseFloat(row.width_inch || (details && details.width_inch) || widthNum || 0) || 0;
        if (!_inchOnly) {
            var _m = String(valWidth || "").match(/(\d+(?:\.\d+)?)/);
            _inchOnly = _m ? parseFloat(_m[1]) : 0;
        }
        // Always rebuild from inches — never keep width_label / item-name MM noise.
        valWidth = _inchOnly ? String(_inchOnly) + " INCHES" : spr_strip_width_mm(valWidth);
        if (spr_is_lamination_label_row(row, f)) {
            valWidth = spr_append_width_mm_from_item(row, valWidth);
        }
    }
    var sheetCuttingLayout =
        lt_flag(fields, "show_sheet_size") ||
        lt_flag(fields, "show_pcs_per_bundle") ||
        lt_flag(fields, "show_bundle_per_bora") ||
        lt_flag(fields, "show_total_sheets");
    if (!sheetCuttingLayout) {
        if (lt_flag(fields, "show_length")) rows.push(tr("LENGTH", d.length + " Mtrs"));
        if (lt_flag(fields, "show_width") && type !== "perfect") {
            rows.push(tr("WIDTH", valWidth));
        }
    } else {
        // Sheet Cutting Label Template: Sheet Size + pcs fields from roll (not hardcoded).
        // When sheet-size layout is on, always emit pcs/bundle lines (flags may be missing
        // on older template meta / cached print specs).
        if (lt_flag(fields, "show_sheet_size")) {
            rows.push(tr("SHEET SIZE", d.sheet_size || "—"));
        }
        // Single line: Pieces = pcs/bundle * bundle/bora = total
        // e.g. PIECES : 500 * 5 = 2500
        var showPcsLine =
            lt_flag(fields, "show_pcs_per_bundle") ||
            lt_flag(fields, "show_bundle_per_bora") ||
            lt_flag(fields, "show_sheet_size") ||
            !!d.pcs_per_bundle ||
            !!d.bundle_per_bora;
        if (showPcsLine) {
            var pcsN = cint(d.pcs_per_bundle) || 0;
            var bunN = cint(d.bundle_per_bora) || 0;
            var totalPcs =
                cint(
                    details.total_sheets ||
                        row.custom_total_pcs ||
                        row.custom_total_produced_sheets ||
                        0
                ) || (pcsN > 0 && bunN > 0 ? pcsN * bunN : 0);
            var piecesVal =
                pcsN > 0 && bunN > 0
                    ? pcsN + " * " + bunN + " = " + (totalPcs || pcsN * bunN)
                    : pcsN || bunN || totalPcs || "—";
            rows.push(tr("PIECES", piecesVal));
        } else if (lt_flag(fields, "show_total_sheets")) {
            var totalSheetsOnly =
                details.total_sheets ||
                row.custom_total_pcs ||
                row.custom_total_produced_sheets ||
                "";
            rows.push(tr("TOTAL PCS", totalSheetsOnly || "—"));
        }
    }
    if (lt_flag(fields, "show_gw")) rows.push(tr("GROSS WEIGHT", d.gw + " Kgs"));
    if (lt_flag(fields, "show_nw")) rows.push(tr("NET WEIGHT", d.nw + " Kgs"));
    if (lt_flag(fields, "show_roll_no")) rows.push(tr("ROLL NO", d.roll_no));
    if (lt_flag(fields, "show_order_code") && !lt_flag(fields, "show_quality")) rows.push(tr("ORDER CODE", d.order_code));

    var header = "";
    if (lt_flag(fields, "show_company") || lt_flag(fields, "show_process") || lt_flag(fields, "show_email") || lt_flag(fields, "show_quality") || lt_flag(fields, "show_customer")) {
        header = "<div class=\"header\">";
        if (lt_flag(fields, "show_company")) header += "<div class=\"company\">" + lt_esc(d.company) + "</div>";
        if (lt_flag(fields, "show_process")) header += "<div class=\"process-name\">" + lt_esc(d.process) + "</div>";
        if (lt_flag(fields, "show_email")) header += "<div class=\"email\">" + lt_esc(d.email) + "</div>";
        if (lt_flag(fields, "show_customer") && d.customer_name) header += "<div class=\"customer-name\">" + lt_esc(d.customer_name) + "</div>";
        if (lt_flag(fields, "show_quality")) {
            var qText = lt_esc(d.quality);
            if (lt_flag(fields, "show_order_code") && d.order_code) {
                qText += " &nbsp;&nbsp;|&nbsp;&nbsp; " + lt_esc(d.order_code);
            }
            header += "<div class=\"quality\">" + qText + "</div>";
        }
        header += "</div>";
    }
    var footer = lt_flag(fields, "show_batch") ? "<div class=\"footer-row\">BATCH No : " + lt_esc(d.batch_no) + "</div>" : "";
    var barcode = lt_flag(fields, "show_barcode") ? "<div class=\"barcode-section\"><svg id=\"barcode\"></svg></div>" : "";
    var signs = "";
    if (lt_flag(fields, "entered_by") || lt_flag(fields, "despatch_by")) {
        var operatorId = lt_flag(fields, "entered_by") ? lt_operator_employee_id(f) : "";
        signs = "<div class=\"signatures-row\">";
        if (lt_flag(fields, "entered_by")) signs += lt_signature_box("ENTERED BY", operatorId);
        if (lt_flag(fields, "despatch_by")) signs += lt_signature_box("DESPATCH BY", "");
        signs += "</div>";
    }
    // rows already includes JOB WORK TYPE — do not count it again.
    var total = rows.length;
    if (lt_flag(fields, "show_company")) total++;
    if (lt_flag(fields, "show_process")) total++;
    if (lt_flag(fields, "show_quality")) total++;
    if (lt_flag(fields, "show_customer") && d.customer_name) total++;
    if (lt_flag(fields, "show_batch")) total++;
    if (lt_flag(fields, "show_barcode")) total += 2.0;
    if (lt_flag(fields, "entered_by") || lt_flag(fields, "despatch_by")) total += 1.3;
    var density = total / (size.h || 4);
    // Compact barcode so BATCH line never collides with the bars.
    var barcodeHeight = 32;
    var barcodeFont = 11;
    var barcodeTextMargin = 4;
    if (density >= 4.8) {
        barcodeHeight = 22; barcodeFont = 10; barcodeTextMargin = 3;
    } else if (density >= 4.2) {
        barcodeHeight = 26; barcodeFont = 10; barcodeTextMargin = 3;
    }
    var barcodeData = String(d.batch_no || "").replace(/\\/g, "").replace(/'/g, "");
    var html = [
        "<html><head><title>Label Preview — ", lt_esc(spec.label_name || spec.name || "Template"), "</title><style>",
        lt_print_css(size, total),
        "</style></head><body>",
        "<div class=\"btn-panel\"><button onclick=\"window.print()\">PRINT</button><button onclick=\"window.close()\" style=\"margin-left:8px;\">CLOSE</button></div>",
        "<div class=\"label-container\">",
        header,
        "<div class=\"body-table\"><table>", rows.join(""), "</table></div>",
        "<div class=\"bottom-block\">", footer, barcode, signs, "</div>",
        "</div>",
        "<script src=\"https://cdn.jsdelivr.net/npm/jsbarcode@3.11.0/dist/JsBarcode.all.min.js\"><\/script>",
        "<script>if('", barcodeData, "'){JsBarcode('#barcode','", barcodeData, "',{format:'CODE128',displayValue:true,text:'", barcodeData, "',fontSize:", String(barcodeFont), ",textMargin:", String(barcodeTextMargin), ",height:", String(barcodeHeight), ",width:1.6,margin:2});}<\/script>",
        "</body></html>"
    ].join("");
    var pw = window.open("", "_blank", "width=900,height=650");
    if (pw) {
        pw.document.write(html);
        pw.document.close();
    }
    }
    function finishWithJobWork(customerName) {
        var localPurpose = String(
            row.custom_purpose || row.job_work_type || (details && (details.job_work_type || details.custom_purpose)) || ""
        ).trim();
        // Always resolve purpose when the row should show — do not open without the API value.
        if (!lt_flag(fields, "show_job_work_type")) {
            openLabel(customerName, localPurpose);
            return;
        }
        if (localPurpose) {
            openLabel(customerName, localPurpose);
            return;
        }
        frappe.call({
            method: "production_entry.production_planning.unified_production_entry_api.get_job_work_type_for_label",
            args: {
                production_plan: doc.production_plan || doc.custom_production_plan || row.production_plan || "",
                item_code: row.item_code || "",
                planning_sheet: doc.custom_planning_sheet || row.planning_sheet || "",
                sales_order_item: row.sales_order_item || row.so_item || ""
            },
            callback: function (r) {
                var jwt = String((r && r.message && (r.message.job_work_type || r.message.custom_purpose)) || "").trim();
                openLabel(customerName, jwt || "—");
            },
            error: function () {
                openLabel(customerName, "—");
            }
        });
    }
    if (lt_flag(fields, "show_customer") && customerId) {
        fetch_customer_display_name(customerId, finishWithJobWork);
    } else {
        finishWithJobWork(directName);
    }
}

var QUALITY_MASTER = {
    "100": "PREMIUM", "101": "PLATINUM", "102": "SUPER PLATINUM",
    "103": "GOLD", "104": "SILVER", "105": "BRONZE",
    "106": "CLASSIC", "107": "SUPER CLASSIC", "108": "LIFE STYLE",
    "109": "ECO SPECIAL", "110": "ECO GREEN", "111": "SUPER ECO",
    "112": "ULTRA", "113": "DELUXE", "114": "UV"
};

function extract_details_enhanced(name, code) {
    var res = { gsm: null, color: null, width_inch: null, quality: null };
    var name_upper = (name || "").toUpperCase();

    if (code && code.length === 16 && /^\d+$/.test(code)) {
        var qual_code = code.substring(3, 6);
        if (QUALITY_MASTER[qual_code]) res.quality = QUALITY_MASTER[qual_code];
        var code_gsm = parseInt(code.substring(9, 12));
        if (code_gsm > 0) res.gsm = String(code_gsm);
        var code_width_mm = parseFloat(code.substring(12, 16));
        if (code_width_mm > 0) res.width_inch = Math.round(code_width_mm / 25.4);
        if (res.quality && name) {
            var qual_pos = name_upper.indexOf(res.quality.toUpperCase());
            if (qual_pos !== -1) {
                var after_qual = name.substring(qual_pos + res.quality.length).trim();
                after_qual = after_qual.replace(/\s*\d+\s*GSM.*/i, "").trim();
                if (after_qual) res.color = after_qual;
            }
        }
    } else if (name) {
        var known_qualities = ["SUPER PLATINUM", "SUPER CLASSIC", "LIFE STYLE", "ECO SPECIAL", "ECO GREEN", "SUPER ECO", "DELUXE", "PREMIUM", "PLATINUM", "GOLD", "SILVER", "BRONZE", "CLASSIC", "ULTRA", "UV"];
        known_qualities.sort(function (a, b) { return b.length - a.length; });
        for (var i = 0; i < known_qualities.length; i++) {
            var q = known_qualities[i];
            if (new RegExp('\\b' + q + '\\b', 'i').test(name_upper)) { res.quality = q; break; }
        }
        if (res.quality) {
            var qp = name_upper.indexOf(res.quality.toUpperCase());
            if (qp !== -1) {
                var aq = name.substring(qp + res.quality.length).trim();
                aq = aq.split(/\s*\d+\s*GSM/i)[0].trim();
                aq = aq.replace(/^[\s,:-]+|[\s,:-]+$/g, "");
                if (aq) res.color = aq;
            }
        }
        var mg = name.match(/(\d+)\s*GSM/i);
        if (mg) res.gsm = mg[1];
        var mw = name.match(/(\d+(\.\d+)?)\s*("|inch|in|'')/i);
        if (mw) res.width_inch = mw[1];
    }
    return res;
}

function flow_reliance_cm(row_name, gsm, color, quality, frm) {
    var f = frm || cur_frm;
    var row = (locals['Shaft Production Run Item'] || {})[row_name] || (f.doc.items || []).find(function(r) { return r.name === row_name; }) || (f.doc.roll_wise_entry || []).find(function(r) { return r.name === row_name; });
    var item_code = row ? (row.item_code || "") : "";
    var width_mm = (item_code.length >= 4) ? parseFloat(item_code.slice(-4)) : 0;
    var width_cm = (width_mm > 0) ? (width_mm / 10) : 0;

    frappe.prompt([{
        label: 'Verify Width (CM) for ' + (item_code || 'this row'),
        fieldname: 'width_cm',
        fieldtype: 'Float',
        default: width_cm,
        reqd: 1
    }], function (values) {
        frappe.run_print_logic(row_name, values.width_cm + " CM", gsm, color, quality, frm);
    }, 'Confirm Reliance Size (' + row.roll_no + ')', 'Preview Label');
}

function flow_customized_label(row_name, gsm, color, quality, frm, width_inch) {
    var dialog = new frappe.ui.Dialog({
        title: 'Select Fields to Print',
        fields: [
            { fieldtype: 'Section Break', label: 'Header Fields' },
            { fieldtype: 'Check', fieldname: 'show_company', label: 'Company Name', default: 1 },
            { fieldtype: 'Check', fieldname: 'show_email', label: 'Company Email', default: 1 },
            { fieldtype: 'Check', fieldname: 'show_customer', label: 'Customer Name', default: 1 },
            { fieldtype: 'Check', fieldname: 'show_quality', label: 'Quality', default: 1 },
            { fieldtype: 'Check', fieldname: 'show_order_code', label: 'Order Code', default: 1 },
            { fieldtype: 'Section Break', label: 'Body Fields' },
            { fieldtype: 'Check', fieldname: 'show_gsm', label: 'GSM', default: 1 },
            { fieldtype: 'Check', fieldname: 'show_width', label: 'Width', default: 1 },
            { fieldtype: 'Check', fieldname: 'show_length', label: 'Length', default: 1 },
            { fieldtype: 'Check', fieldname: 'show_gw', label: 'Gross Weight', default: 1 },
            { fieldtype: 'Check', fieldname: 'show_nw', label: 'Net Weight', default: 1 },
            { fieldtype: 'Section Break', label: 'Bottom Fields' },
            { fieldtype: 'Check', fieldname: 'show_batch', label: 'Batch No (Bottom)', default: 1 },
            { fieldtype: 'Check', fieldname: 'show_barcode', label: 'Barcode', default: 1 }
        ],
        primary_action_label: 'Print Label',
        primary_action: function(values) {
            dialog.hide();
            frappe.run_print_logic(row_name, width_inch + " Inches", gsm, color, quality, frm, values);
        }
    });
    dialog.show();
}

frappe.run_print_logic = function (row_name, final_width_display, final_gsm, final_color, final_quality, frm, custom_fields) {
    var f = frm || cur_frm;
    var row = (locals['Shaft Production Run Item'] || {})[row_name] || (f.doc.items || []).find(function(r) { return r.name === row_name; }) || (f.doc.roll_wise_entry || []).find(function(r) { return r.name === row_name; });
    if (!row) return;
    var normalized_custom_fields = normalize_custom_fields(custom_fields);
    var label_type = String(((f.doc || {}).custom_label || "Default")).toLowerCase();
    var customer_id_for_4x6 = String(
        row.custom_customer ||
        row.custom_custom_customer ||
        row.customer ||
        ((f.doc || {}).custom_customer) ||
        ((f.doc || {}).customer) ||
        ""
    ).trim();
    var is_customer_4x6 = (
        label_type.includes("customer 4x6") ||
        label_type.includes("scandinavian") ||
        customer_id_for_4x6 === "EXP-0071"
    );

    var proceed_run = function(customer_name) {
        var d = {
            company: "JAYASHREE SPUN BOND",
            quality: final_quality || "NON WOVEN FABRIC",
            gsm: final_gsm,
            color: final_color,
            design: spr_label_design_pair(row, f) || "",
            job_work_type: String(
                row.custom_purpose ||
                    row.job_work_type ||
                    (normalized_custom_fields && normalized_custom_fields.job_work_type) ||
                    ""
            ).trim(),
            width_val: final_width_display,
            item_code: row.item_code || "",
            barcode_data: row.batch_no || "",
            length: row.custom_produced_length_mtrs || row.produced_length_mtrs || "0",
            gw: (flt(row.gross_weight) || flt(row.net_weight)).toFixed(2),
            nw: flt(row.net_weight).toFixed(2),
            batch_no: row.batch_no || "",
            roll_no: row.roll_no || "",
            party_code: row.party_code || "",
            customer_name: customer_name || ""
        };

        var openGrid = function () {
            if (is_customer_4x6) {
                build_customer_4x6_data(row, d, function (label_data) {
                    var html4x6 = get_customer_4x6_format(label_data);
                    var pw = window.open('', '_blank', 'width=920,height=520');
                    if (pw) {
                        pw.document.write(html4x6);
                        pw.document.close();
                    }
                });
                return;
            }

            var htmlContent = get_grid_format(d, label_type, normalized_custom_fields);
            var printWindow = window.open('', '_blank', 'height=650,width=500');
            if (printWindow) {
                printWindow.document.write(htmlContent);
                printWindow.document.close();
            }
        };

        if (cint((normalized_custom_fields || {}).show_job_work_type) && !d.job_work_type) {
            frappe.call({
                method: "production_entry.production_planning.unified_production_entry_api.get_job_work_type_for_label",
                args: {
                    production_plan: (f.doc || {}).production_plan || (f.doc || {}).custom_production_plan || row.production_plan || "",
                    item_code: row.item_code || "",
                    planning_sheet: (f.doc || {}).custom_planning_sheet || row.planning_sheet || "",
                    sales_order_item: row.sales_order_item || row.so_item || ""
                },
                callback: function (r) {
                    d.job_work_type = String(
                        (r && r.message && (r.message.job_work_type || r.message.custom_purpose)) || ""
                    ).trim();
                    openGrid();
                },
                error: function () {
                    openGrid();
                }
            });
            return;
        }
        openGrid();
    };

    var custom_customer_id = String(
        row.custom_customer ||
        row.custom_custom_customer ||
        row.customer ||
        ((f.doc || {}).custom_customer) ||
        ((f.doc || {}).customer) ||
        ""
    ).trim();
    if (custom_customer_id) {
        fetch_customer_display_name(custom_customer_id, function (name) {
            proceed_run(name);
        });
    } else if (row.party_code) {
        frappe.call({
            method: 'frappe.client.get_value',
            args: {
                doctype: 'Customer',
                filters: { name: String(row.party_code).trim() },
                fieldname: 'customer_name'
            },
            callback: function(r) {
                if (r && r.message && r.message.customer_name) {
                    proceed_run(r.message.customer_name);
                } else {
                    frappe.call({
                        method: 'frappe.client.get_value',
                        args: {
                            doctype: 'Sales Order',
                            filters: { name: row.party_code },
                            fieldname: ['customer_name', 'customer']
                        },
                        callback: function(r2) {
                            if (r2 && r2.message && r2.message.customer_name) {
                                proceed_run(r2.message.customer_name);
                            } else if (r2 && r2.message && r2.message.customer) {
                                fetch_customer_display_name(r2.message.customer, function (name) {
                                    proceed_run(name);
                                });
                            } else {
                                proceed_run(String(row.party_code || "").trim());
                            }
                        }
                    });
                }
            }
        });
    } else {
        proceed_run("");
    }
};

function fetch_customer_display_name(customer_id, callback) {
    customer_id = String(customer_id || "").trim();
    if (!customer_id) {
        callback("");
        return;
    }
    function finish(display) {
        callback(String(display || "").trim() || customer_id);
    }
    frappe.call({
        method: 'frappe.client.get_value',
        args: {
            doctype: 'Customer',
            filters: { name: customer_id },
            fieldname: ['customer_name']
        },
        callback: function (r) {
            var msg = (r && r.message) || {};
            var nm = String(msg.customer_name || "").trim();
            if (nm) {
                finish(nm);
                return;
            }
            frappe.call({
                method: 'frappe.client.get',
                args: { doctype: 'Customer', name: customer_id },
                callback: function (r2) {
                    var doc = (r2 && r2.message) || {};
                    var from_doc = String(doc.customer_name || "").trim();
                    finish(from_doc || customer_id);
                },
                error: function () {
                    finish(customer_id);
                }
            });
        },
        error: function () {
            finish(customer_id);
        }
    });
}

/** Remove trailing / embedded "( NNN MM )" from a WIDTH display string. */
function spr_strip_width_mm(valWidth) {
    return String(valWidth || "")
        .replace(/\s*\(\s*\d+(?:\.\d+)?\s*MM\s*\)/gi, "")
        .replace(/\s+$/, "")
        .trim();
}

/** Parse "( 1020 MM )" from item name — last MM paren wins. */
function spr_width_mm_from_item_name(itemName) {
    var src = String(itemName || "");
    var mm = "";
    var re = /\(\s*(\d+(?:\.\d+)?)\s*MM\s*\)/gi;
    var m;
    while ((m = re.exec(src)) !== null) {
        mm = m[1];
    }
    return mm;
}

/** JSB item codes encode fabric width mm in the last 4 digits (e.g. …0815 → 815). */
function spr_width_mm_from_item_code(itemCode) {
    var digits = String(itemCode || "").replace(/\D/g, "");
    if (digits.length < 4) return "";
    var mm = parseInt(digits.slice(-4), 10);
    if (!mm || mm < 50 || mm > 5000) return "";
    return String(mm);
}

function spr_width_mm_from_width_inch(widthInch) {
    var inch = parseFloat(widthInch);
    if (!inch || inch <= 0) return "";
    var mm = Math.round(inch * 25.4);
    if (!mm || mm < 50) return "";
    return String(mm);
}

/**
 * Append " ( NNN MM )" to WIDTH — call only for lamination labels.
 * Falls back to item_code / width_inch when SPI.item_name is empty (Admin/GSM path).
 */
function spr_append_width_mm_from_item(row, valWidth) {
    var text = spr_strip_width_mm(valWidth);
    // Caller must only invoke for lamination; refuse silent double-append.
    var mm = spr_width_mm_from_item_name(row && row.item_name);
    if (!mm && row && row.item_code) {
        try {
            var it =
                (typeof locals !== "undefined" && locals.Item && locals.Item[row.item_code]) ||
                null;
            if (it && it.item_name) mm = spr_width_mm_from_item_name(it.item_name);
        } catch (e) {
            /* ignore */
        }
    }
    if (!mm && row && row.item_code) {
        mm = spr_width_mm_from_item_code(row.item_code);
    }
    if (!mm && row) {
        mm = spr_width_mm_from_width_inch(row.width_inch || row.custom_width_inch);
    }
    if (!mm) return text;
    return text.replace(/\s+$/, "") + " ( " + mm + " MM )";
}

function round_width_mm_to_5(wmm) {
    var n = flt(wmm);
    if (n <= 0) return 0;
    return Math.round(n / 5) * 5;
}

function scandinavian_raw_width_mm(row) {
    var wmm = flt(row.width);
    if (wmm > 0) return wmm;
    var win = flt(row.width_inch);
    if (win > 0) return win * 25.4;
    return 0;
}

function compute_scandinavian_m2(row, length_m_str) {
    var L = flt(length_m_str);
    if (L <= 0) return "";
    var width_mm_r = round_width_mm_to_5(scandinavian_raw_width_mm(row));
    if (width_mm_r <= 0) return "";
    var width_m = width_mm_r / 1000;
    var m2 = width_m * L;
    return String(Math.round(m2));
}

function scandinavian_width_mm_display(row) {
    var w = round_width_mm_to_5(scandinavian_raw_width_mm(row));
    return w > 0 ? String(w) : "";
}

function scandinavian_order_code(row) {
    return String(
        row.party_code ||
        row.custom_party_code ||
        row.sales_order ||
        row.order_code ||
        ""
    ).trim();
}

function resolve_sales_order_docname(order_code, callback) {
    var code = String(order_code || "").trim();
    if (!code) {
        callback(null);
        return;
    }
    frappe.call({
        method: 'frappe.client.get_list',
        args: {
            doctype: 'Sales Order',
            filters: { custom_party_code: code },
            fields: ['name'],
            limit_page_length: 1
        },
        callback: function (r) {
            var msg = (r && r.message) || [];
            if (msg.length > 0 && msg[0].name) {
                callback(msg[0].name);
                return;
            }
            frappe.call({
                method: 'frappe.client.get_list',
                args: {
                    doctype: 'Sales Order',
                    filters: { name: code },
                    fields: ['name'],
                    limit_page_length: 1
                },
                callback: function (r2) {
                    var msg2 = (r2 && r2.message) || [];
                    if (msg2.length > 0 && msg2[0].name) {
                        callback(msg2[0].name);
                    } else {
                        callback(null);
                    }
                },
                error: function () {
                    callback(null);
                }
            });
        },
        error: function () {
            callback(null);
        }
    });
}

function strip_html_simple(s) {
    return String(s || "")
        .replace(/<[^>]+>/g, " ")
        .replace(/\s+/g, " ")
        .trim();
}

function scandinavian_treatment_display(raw) {
    var s = String(raw || "").toLowerCase().replace(/\s+/g, " ").trim();
    if (!s) return "";
    if (s === "hi" || s === "ho" || s === "fr" || s === "uv") return s.toUpperCase();
    if (s.indexOf("hydrophilic") !== -1) return "HI";
    // Premium (and hydrophobic) → HO on Scandinavian labels
    if (s.indexOf("hydrophobic") !== -1 || s.indexOf("premium") !== -1) return "HO";
    if (s.indexOf("fire retardant") !== -1 || s.indexOf("fire-retardant") !== -1) return "FR";
    if (/\buv\b/.test(s)) return "UV";
    return String(raw || "").trim();
}

function scandinavian_from_so_line(line, so_doc, fallbacks) {
    line = line || {};
    var article_no = String(
        line.custom_purchase_no ||
        line.item_code ||
        ""
    ).trim();
    var article_name = String(
        line.custom_purchase_quality_name ||
        strip_html_simple(line.description) ||
        line.item_name ||
        ""
    ).trim();
    var tracking = "";
    if (so_doc) {
        tracking = String(so_doc.po_no || "").trim();
    }
    if (!tracking) {
        tracking = fallbacks.tracking_no;
    }
    return {
        article_no: article_no,
        article_name: article_name,
        tracking_no: tracking,
        basis_weight: fallbacks.basis_weight,
        rolls_in_package: fallbacks.rolls_in_package,
        length_per_roll: fallbacks.length_per_roll,
        width_mm: fallbacks.width_mm,
        m2_in_package: fallbacks.m2_in_package,
        kg_per_package: fallbacks.kg_per_package,
        treatment: fallbacks.treatment,
        customer_company: fallbacks.customer_company,
        customer_address: fallbacks.customer_address,
        customer_contact: fallbacks.customer_contact
    };
}

function build_customer_4x6_data(row, base_data, callback) {
    var order_code = scandinavian_order_code(row);
    var length_per_roll = String(row.custom_produced_length_mtrs || row.produced_length_mtrs || "").trim();
    var width_mm_disp = scandinavian_width_mm_display(row);
    var m2_calc = compute_scandinavian_m2(row, length_per_roll);
    var fallbacks = {
        article_no: "",
        article_name: "",
        tracking_no: String(row.po_no || "").trim(),
        basis_weight: String(base_data.gsm || "").trim(),
        rolls_in_package: "1",
        length_per_roll: length_per_roll,
        width_mm: width_mm_disp,
        m2_in_package: m2_calc,
        kg_per_package: String(base_data.nw || "").trim(),
        treatment: String(base_data.quality || "").trim(),
        customer_company: "Scandinavian Nonwoven AB",
        customer_address: "Alevagen 1 - S-291 62 Kristianstad - Sweden",
        customer_contact: "Tel: +46 44 203960 - info@nonwoven.se - www.nonwoven.se"
    };

    if (!order_code) {
        callback(fallbacks);
        return;
    }

    // Operators often cannot list Sales Orders (company User Permission). Prefer
    // whitelist API that returns only Article No / Article / Tracking (read-only).
    frappe.call({
        method: "production_entry.production_planning.scandinavian_label_api.get_scandinavian_label_so_fields",
        args: {
            party_code: order_code,
            item_code: row.item_code || ""
        },
        callback: function (r) {
            var msg = (r && r.message) || {};
            if (msg.article_no || msg.article_name || msg.tracking_no) {
                callback({
                    article_no: String(msg.article_no || "").trim(),
                    article_name: String(msg.article_name || "").trim(),
                    tracking_no: String(msg.tracking_no || fallbacks.tracking_no || "").trim(),
                    basis_weight: fallbacks.basis_weight,
                    rolls_in_package: fallbacks.rolls_in_package,
                    length_per_roll: fallbacks.length_per_roll,
                    width_mm: fallbacks.width_mm,
                    m2_in_package: fallbacks.m2_in_package,
                    kg_per_package: fallbacks.kg_per_package,
                    treatment: fallbacks.treatment,
                    customer_company: fallbacks.customer_company,
                    customer_address: fallbacks.customer_address,
                    customer_contact: fallbacks.customer_contact
                });
                return;
            }
            resolve_sales_order_docname_fallback(order_code, row, fallbacks, callback);
        },
        error: function () {
            resolve_sales_order_docname_fallback(order_code, row, fallbacks, callback);
        }
    });
}

function resolve_sales_order_docname_fallback(order_code, row, fallbacks, callback) {
    resolve_sales_order_docname(order_code, function (so_name) {
        if (!so_name) {
            callback(fallbacks);
            return;
        }

        function finish_from_list(so_items) {
            var match = null;
            var list = so_items || [];
            for (var i = 0; i < list.length; i++) {
                if (String(list[i].item_code || "") === String(row.item_code || "")) {
                    match = list[i];
                    break;
                }
            }
            if (!match && list.length > 0) {
                match = list[0];
            }
            frappe.call({
                method: 'frappe.client.get_value',
                args: { doctype: 'Sales Order', filters: { name: so_name }, fieldname: 'po_no' },
                callback: function (gv) {
                    var pseudoSo = { po_no: (gv && gv.message && gv.message.po_no) || '' };
                    callback(scandinavian_from_so_line(match, pseudoSo, fallbacks));
                },
                error: function () {
                    callback(scandinavian_from_so_line(match, null, fallbacks));
                }
            });
        }

        frappe.call({
            method: 'frappe.client.get',
            args: { doctype: 'Sales Order', name: so_name },
            callback: function (r) {
                var so = r && r.message;
                if (!so) {
                    frappe.call({
                        method: 'frappe.client.get_list',
                        args: {
                            doctype: 'Sales Order Item',
                            filters: { parent: so_name },
                            fields: [
                                'item_code', 'item_name', 'description',
                                'custom_purchase_no', 'custom_purchase_quality_name'
                            ],
                            limit_page_length: 200
                        },
                        callback: function (r2) {
                            finish_from_list((r2 && r2.message) || []);
                        },
                        error: function () {
                            callback(fallbacks);
                        }
                    });
                    return;
                }
                var items = so.items || [];
                var match = null;
                for (var j = 0; j < items.length; j++) {
                    if (String(items[j].item_code || "") === String(row.item_code || "")) {
                        match = items[j];
                        break;
                    }
                }
                if (!match && items.length > 0) {
                    match = items[0];
                }
                callback(scandinavian_from_so_line(match, so, fallbacks));
            },
            error: function () {
                frappe.call({
                    method: 'frappe.client.get_list',
                    args: {
                        doctype: 'Sales Order Item',
                        filters: { parent: so_name },
                        fields: [
                            'item_code', 'item_name', 'description',
                            'custom_purchase_no', 'custom_purchase_quality_name'
                        ],
                        limit_page_length: 200
                    },
                    callback: function (r2) {
                        finish_from_list((r2 && r2.message) || []);
                    },
                    error: function () {
                        callback(fallbacks);
                    }
                });
            }
        });
    });
}

function get_grid_format(d, type, custom_fields) {
    type = (type || "default").trim().toLowerCase();
    var isReliance = type.includes("reliance") || type.includes("relience");
    var isPerfect = type.includes("perfect");
    var isPlainCC = type.includes("plain cc");
    var isPlain = type.includes("plain") && !isPlainCC;
    var isCustom = type.includes("custom");
    var isDefault = !isReliance && !isPerfect && !isPlainCC && !isPlain && !isCustom;

    var header = "";
    var sub1 = "";
    var sub2 = "";

    var fields = custom_fields || {
        show_company: 1, show_email: 1, show_customer: 1, show_quality: 1, show_order_code: 1,
        show_gsm: 1, show_color: 1, show_width: 1, show_length: 1, show_gw: 1, show_nw: 1,
        show_batch: 1, show_barcode: 1, width_in: 4, height_in: 4
    };
    var labelW = flt(fields.width_in) || 4;
    var labelH = flt(fields.height_in) || 4;
    var is4x2 = labelH <= 2.5;

    var qualityText = fields.show_quality ? String(d.quality || "").trim() : "";
    var orderCodeText = fields.show_order_code ? String(d.party_code || "").trim() : "";
    var joinSep = (isPlain || isPlainCC || isDefault) ? " | " : " / ";
    var qualityAndOrder = [qualityText, orderCodeText].filter(function (s) { return !!s; }).join(joinSep);

    if (isDefault || isCustom) {
        header = fields.show_company ? "JayaShree Spun Bond" : "";
        sub1 = fields.show_email ? "enquiry@jayashreespunbond.com" : "";
        sub2 = qualityAndOrder;
    } else if (isPlainCC) {
        header = fields.show_company ? "NON WOVEN FABRICS" : "";
        sub1 = qualityAndOrder;
        sub2 = "";
    } else {
        header = fields.show_company ? "NON WOVEN FABRICS" : "";
        sub1 = qualityAndOrder;
        sub2 = "";
    }

    var rows = [];
    var customer_header_row = "";
    if (isCustom && fields.show_customer && d.customer_name) {
        customer_header_row = '<div class="customer-sub">' + escape_html(d.customer_name) + '</div>';
    }
    if (fields.show_job_work_type) {
        rows.push(
            '<tr><td><span class="lbl">MOVEMENT TYPE</span></td><td class="colon">:</td><td><span class="val">' +
                escape_html(d.job_work_type || "—") +
                "</span></td></tr>"
        );
    }
    if (fields.show_gsm) {
        rows.push('<tr><td><span class="lbl">GSM</span></td><td class="colon">:</td><td><span class="val">' + d.gsm + '</span></td></tr>');
    }
    if (spr_label_show_design(fields) && d.design) {
        rows.push('<tr><td><span class="lbl">DESIGN CODE & NAME</span></td><td class="colon">:</td><td><span class="val">' + escape_html(d.design) + '</span></td></tr>');
    }
    if (d.color && fields.show_color) {
        rows.push('<tr><td><span class="lbl">COLOR</span></td><td class="colon">:</td><td><span class="val">' + escape_html(d.color) + '</span></td></tr>');
    }

    var widthUnit = " Inches";
    var wValLower = String(d.width_val || "").toLowerCase();
    if (wValLower.includes("inches") || wValLower.includes("inch") || wValLower.includes("cm") || wValLower.includes('"')) {
        widthUnit = ""; 
    }

    var lengthUnit = " Mtrs";
    var lValStr = String(d.length || "");
    if (lValStr.toLowerCase().includes("mtr")) lengthUnit = "";
    if (fields.show_length) {
        rows.push('<tr><td><span class="lbl">LENGTH</span></td><td class="colon">:</td><td><span class="val">' + d.length + lengthUnit + '</span></td></tr>');
    }
    if (fields.show_width) {
        rows.push('<tr><td><span class="lbl">WIDTH</span></td><td class="colon">:</td><td><span class="val">' + d.width_val + widthUnit + '</span></td></tr>');
    }

    if (fields.show_gw) {
        rows.push('<tr><td><span class="lbl">Gross Weight</span></td><td class="colon">:</td><td><span class="val">' + d.gw + ' Kgs</span></td></tr>');
    }
    if (fields.show_nw) {
        rows.push('<tr><td><span class="lbl">Net Weight</span></td><td class="colon">:</td><td><span class="val">' + d.nw + ' Kgs</span></td></tr>');
    }

    var btmRow = "";
    if (fields.show_batch) {
        btmRow = '<div class="btm-row"><span class="lbl">BATCH No : <span class="batch-val">' + d.batch_no + '</span></span></div>';
    }

    var rowCount = rows.length;
    var isCompact = is4x2 || (!isCustom && rowCount > 5);
    var hasCustomerHeader = !!customer_header_row;
    var hasHeaderContent = !!(header || sub1 || sub2 || customer_header_row);
    var hasBatch = !!(fields.show_batch && d.batch_no);
    var hasBarcode = !!fields.show_barcode;

    var labelStyle, headerSize, tdPad, lblSize, valSize, batchLblSize, batchValSize, barcodeH, barcodeFontSize, barcodeWidth, headerPadBot, subheaderSize, emailSize, innerMargin, innerPad, headerMarginBot, barcodeContPad, btmPadTop, btmMargin, colonSize, customerSubSize, customerSubMarginTop, customerSubMarginBottom, tableMarginY, tableJustify, headerBorderStyle, headerDisplay, btmDisplay, barcodeDisplay, tableHeight;

    if (isCompact) {
        labelStyle = 'font-size: 0.95em;';
        headerSize = 'font-size: 22px;';
        emailSize = '11px';
        subheaderSize = '15px';
        headerPadBot = '3px';
        headerMarginBot = '3px';
        innerMargin = '5px';
        innerPad = '5px 8px';
        tdPad = '3px 0';
        colonSize = '14px';
        lblSize = '15px';
        valSize = '15px';
        btmPadTop = '4px';
        btmMargin = '1px 0';
        batchLblSize = '14px';
        batchValSize = '16px';
        barcodeContPad = '2px 0 1px 0';
        barcodeH = '50px';
        barcodeFontSize = 11;
        barcodeWidth = 1.9;
        customerSubSize = '13px';
        customerSubMarginTop = '1px';
        customerSubMarginBottom = '0px';
        tableMarginY = '1px';
        tableJustify = rowCount <= 2 ? 'center' : 'flex-start';
        tableHeight = '100%';
    } else {
        labelStyle = 'font-size: 1.05em;';
        headerSize = 'font-size: 24px;';
        emailSize = '12px';
        subheaderSize = (isCustom && hasCustomerHeader) ? '15px' : '17px';
        headerPadBot = (isCustom && hasCustomerHeader) ? '3px' : '4px';
        headerMarginBot = (isCustom && hasCustomerHeader) ? '3px' : '4px';
        innerMargin = '6px';
        innerPad = (isCustom && hasCustomerHeader) ? '5px 9px' : '6px 10px';
        tdPad = (isCustom && hasCustomerHeader) ? '4px 0' : '5px 0';
        colonSize = '15px';
        lblSize = (isCustom && hasCustomerHeader) ? '15px' : '16px';
        valSize = (isCustom && hasCustomerHeader) ? '15px' : '16px';
        btmPadTop = (isCustom && hasCustomerHeader) ? '5px' : '6px';
        btmMargin = '2px 0';
        batchLblSize = (isCustom && hasCustomerHeader) ? '15px' : '16px';
        batchValSize = (isCustom && hasCustomerHeader) ? '17px' : '18px';
        barcodeContPad = (isCustom && hasCustomerHeader) ? '2px 0 1px 0' : '3px 0 2px 0';
        barcodeH = (isCustom && hasCustomerHeader) ? '52px' : '55px';
        barcodeFontSize = 12;
        barcodeWidth = 2.0;
        customerSubSize = (isCustom && hasCustomerHeader) ? '14px' : '15px';
        customerSubMarginTop = '1px';
        customerSubMarginBottom = '1px';
        tableMarginY = (isCustom && hasCustomerHeader) ? '1px' : '2px';
        tableJustify = rowCount <= 2 ? 'center' : 'flex-start';
        tableHeight = 'auto';
    }
    headerBorderStyle = hasHeaderContent ? '2px solid #333' : 'none';
    headerDisplay = hasHeaderContent ? 'block' : 'none';
    btmDisplay = hasBatch ? 'flex' : 'none';
    barcodeDisplay = hasBarcode ? 'flex' : 'none';

    var missingSections = (hasHeaderContent ? 0 : 1) + (hasBatch ? 0 : 1) + (hasBarcode ? 0 : 1);
    if (missingSections > 0) {
        tdPad = (parseInt(tdPad, 10) + missingSections) + 'px 0';
        lblSize = (parseInt(lblSize, 10) + (missingSections > 1 ? 1 : 0)) + 'px';
        valSize = (parseInt(valSize, 10) + (missingSections > 1 ? 1 : 0)) + 'px';
        tableJustify = 'center';
        tableHeight = '100%';
    }

    var pageSize = labelW + 'in ' + labelH + 'in';
    var stickerBox = 'width: ' + labelW + 'in; height: ' + labelH + 'in;';
    if (is4x2) {
        labelStyle = 'font-size: 0.82em;';
        headerSize = 'font-size: 16px;';
        emailSize = '9px';
        subheaderSize = '12px';
        headerPadBot = '2px';
        headerMarginBot = '2px';
        innerMargin = '4px';
        innerPad = '3px 6px';
        tdPad = '1px 0';
        colonSize = '12px';
        lblSize = '12px';
        valSize = '12px';
        btmPadTop = '2px';
        btmMargin = '1px 0';
        batchLblSize = '11px';
        batchValSize = '12px';
        barcodeContPad = '1px 0 0 0';
        barcodeH = '28px';
        barcodeFontSize = 9;
        barcodeWidth = 1.4;
        tableMarginY = '0px';
        tableJustify = 'center';
        tableHeight = '100%';
    }
    return '<html><head><title>Label Preview</title><style>' +
        '@media print { .btn-panel { display: none !important; } @page { size: ' + pageSize + '; margin: 0; } body { margin: 0; } }' +
        'body { font-family: "Arial", sans-serif; margin: 0; padding: 0; text-align: center; background: #eee; ' + labelStyle + ' }' +
        '.btn-panel { padding: 10px; background: #eee; }' +
        '.sticker { ' + stickerBox + ' margin: 20px auto; border: 2px solid black; background: white; box-sizing: border-box; display: flex; flex-direction: column; overflow: hidden; }' +
        '.inner-border { border: 2px solid black; margin: ' + innerMargin + '; padding: ' + innerPad + '; flex-grow: 1; display: flex; flex-direction: column; justify-content: space-between; overflow: hidden; }' +
        '.header { text-align: center; display: ' + headerDisplay + '; border-bottom: ' + headerBorderStyle + '; padding-bottom: ' + headerPadBot + '; margin-bottom: ' + headerMarginBot + '; }' +
        '.company { ' + headerSize + ' font-weight: 900; letter-spacing: 0.5px; margin-bottom: 1px; }' +
        '.email { font-size: ' + emailSize + '; font-weight: bold; color: #444; margin-bottom: 1px; }' +
        '.customer-sub { font-size: ' + customerSubSize + '; font-weight: 900; color: #111; letter-spacing: 0.3px; margin-top: ' + customerSubMarginTop + '; margin-bottom: ' + customerSubMarginBottom + '; }' +
        '.subheader { font-size: ' + subheaderSize + '; font-weight: 900; color: black; letter-spacing: 0.5px; margin-top: 1px; }' +
        '.table-container { flex-grow: 1; display: flex; flex-direction: column; justify-content: ' + tableJustify + '; margin: ' + tableMarginY + ' 0; }' +
        'table { width: 100%; height: ' + tableHeight + '; border-collapse: collapse; margin: 0 auto; }' +
        'td { padding: ' + tdPad + '; vertical-align: middle; border: none; text-align: left; }' +
        'td:nth-child(1) { width: 44%; padding-left: 8px; }' +
        'td.colon { width: 5%; text-align: center; font-weight: bold; font-size: ' + colonSize + '; }' +
        'td:nth-child(3) { width: 51%; padding-left: 4px; }' +
        '.lbl { font-size: ' + lblSize + '; font-weight: 900; color: #333; }' +
        '.val { font-size: ' + valSize + '; font-weight: 900; color: #000; }' +
        '.btm-row { display: ' + btmDisplay + '; justify-content: center; align-items: center; border-top: 2px dashed #666; padding-top: ' + btmPadTop + '; margin: ' + btmMargin + '; }' +
        '.btm-row .lbl { font-size: ' + batchLblSize + '; }' +
        '.btm-row .batch-val { font-weight: 900; color: #000; font-size: ' + batchValSize + '; }' +
        '.barcode-container { display: ' + barcodeDisplay + '; justify-content: center; align-items: center; padding: ' + barcodeContPad + '; }' +
        '#barcode { max-width: 100%; height: ' + barcodeH + '; }' +
        '</style></head><body>' +
        '<div class="btn-panel"><button onclick="window.print()" style="padding:10px 20px; font-weight:bold; cursor:pointer;">PRINT</button><button onclick="window.close()" style="padding:10px 20px; margin-left:10px;">CLOSE</button></div>' +
        '<div class="sticker"><div class="inner-border">' +
        '<div class="header">' +
            (header ? '<div class="company">' + header + '</div>' : '') +
            (sub1 ? '<div class="email">' + sub1 + '</div>' : '') +
            customer_header_row +
            (sub2 ? '<div class="subheader">' + sub2 + '</div>' : '') +
        '</div>' +
        '<div class="table-container"><table>' + rows.join('') + '</table></div>' +
        btmRow +
        '<div class="barcode-container"><svg id="barcode"></svg></div>' +
        '</div></div>' +
        '<script src="https://cdn.jsdelivr.net/npm/jsbarcode@3.11.0/dist/JsBarcode.all.min.js"><\/script>' +
        (hasBarcode ? ('<script>JsBarcode("#barcode", "' + d.barcode_data + '", { format: "CODE128", displayValue: true, fontSize: ' + barcodeFontSize + ', textMargin: 1, height: ' + parseInt(barcodeH) + ', width: ' + barcodeWidth + ', margin: 0 });<\/script>') : '') +
        '</body></html>';
}

function get_customer_4x6_format(d) {
    return '<html><head><title>Customer Label 6x4</title><style>' +
        '@media print { .btn-panel { display:none !important; } @page { size: 6in 4in; margin: 0; } body { margin: 0; } }' +
        'html, body { font-family: Arial, Helvetica, sans-serif; margin: 0; padding: 0; background: #eee; }' +
        'body { min-height: 100vh; box-sizing: border-box; }' +
        '.btn-panel { padding: 10px; background: #eee; text-align: center; }' +
        '.label { width: 6in; height: 4in; min-width: 6in; min-height: 4in; max-width: 6in; max-height: 4in; margin: 14px auto; background: #fff; box-sizing: border-box; border: none; padding: 8px 12px 6px; display: flex; flex-direction: column; justify-content: space-between; overflow: hidden; flex-shrink: 0; }' +
        '.top-block { flex: 0 0 auto; }' +
        '.top-block > p:nth-child(1) { margin: 0 0 2px; }' +
        '.top-block > p:nth-child(2) { margin: 0 0 6px; }' +
        '.top-block > p:nth-child(3) { margin: 5px 0 3px; }' +
        '.top-block > p:nth-child(4) { margin: 0 0 8px; }' +
        '.line-label { font-size: 14px; font-weight: 400; margin: 0; }' +
        '.line-value { font-size: 40px; font-weight: 700; margin: 0; line-height: 0.98; letter-spacing: -0.5px; }' +
        '.line-caption { font-size: 14px; margin: 0; }' +
        '.line-text { font-size: 18px; font-weight: 700; margin: 0; line-height: 1.1; }' +
        '.mid-wrap { flex: 1 1 0; min-height: 0; width: 100%; display: flex; flex-direction: column; justify-content: stretch; align-items: stretch; }' +
        '.row-dual { display: grid; grid-template-columns: 1fr 1fr; column-gap: 16px; width: 100%; margin-top: 2px; margin-bottom: 4px; align-items: start; }' +
        '.row-dual .cell-right .k, .row-dual .cell-right .v { text-align: right; }' +
        '.grid-spec { flex: 1 1 auto; width: 100%; min-height: 0; display: grid; grid-template-columns: 1fr 1fr 1fr; grid-template-rows: 1fr 1fr; column-gap: 16px; row-gap: 2px; align-content: stretch; justify-items: stretch; }' +
        '.cell { display: flex; flex-direction: column; justify-content: center; padding: 3px 0; min-height: 0; }' +
        '.cell .k { font-size: 13px; font-weight: 400; margin: 0; line-height: 1.1; }' +
        '.cell .v { font-size: 23px; font-weight: 700; line-height: 1.05; margin-top: 2px; min-height: 1.05em; }' +
        '.cell-mid { text-align: center; align-items: center; }' +
        '.cell-mid .k, .cell-mid .v { text-align: center; }' +
        '.cell-right { text-align: right; align-items: flex-end; }' +
        '.cell-right .k, .cell-right .v { text-align: right; }' +
        '.footer { flex: 0 0 auto; padding-top: 2px; }' +
        '.cust-name { text-align: center; font-size: 22px; font-weight: 700; margin: 0; }' +
        '.cust-addr { text-align: center; font-size: 15px; margin-top: 3px; text-decoration: underline; }' +
        '.cust-contact { text-align: center; font-size: 14px; margin-top: 3px; line-height: 1.25; }' +
        '</style></head><body>' +
        '<div class="btn-panel"><button onclick="window.print()" style="padding:10px 20px; font-weight:bold; cursor:pointer;">PRINT</button><button onclick="window.close()" style="padding:10px 20px; margin-left:10px;">CLOSE</button></div>' +
        '<div class="label">' +
        '<div class="top-block">' +
        '<p class="line-label">Article No</p>' +
        '<p class="line-value">' + escape_html(d.article_no) + '</p>' +
        '<p class="line-caption">Article</p>' +
        '<p class="line-text">' + escape_html(d.article_name) + '</p>' +
        '</div>' +
        '<div class="mid-wrap">' +
        '<div class="row-dual">' +
        '<div class="cell"><div class="k">Tracking No</div><div class="v">' + escape_html(d.tracking_no) + '</div></div>' +
        '<div class="cell cell-right"><div class="k">Length per roll (m)</div><div class="v">' + escape_html(d.length_per_roll) + '</div></div>' +
        '</div>' +
        '<div class="grid-spec">' +
        '<div class="cell"><div class="k">Basis Weight (g/m²)</div><div class="v">' + escape_html(d.basis_weight) + '</div></div>' +
        '<div class="cell cell-mid"><div class="k">Rolls in package</div><div class="v">' + escape_html(d.rolls_in_package) + '</div></div>' +
        '<div class="cell cell-right"><div class="k">Width (mm)</div><div class="v">' + escape_html(d.width_mm) + '</div></div>' +
        '<div class="cell"><div class="k">m² in package</div><div class="v">' + escape_html(d.m2_in_package) + '</div></div>' +
        '<div class="cell cell-mid"><div class="k">Kg per package</div><div class="v">' + escape_html(d.kg_per_package) + '</div></div>' +
        '<div class="cell cell-right"><div class="k">Treatment</div><div class="v">' + escape_html(scandinavian_treatment_display(d.treatment)) + '</div></div>' +
        '</div>' +
        '</div>' +
        '<div class="footer">' +
        '<div class="cust-name">' + escape_html(d.customer_company) + '</div>' +
        '<div class="cust-addr">' + escape_html(d.customer_address) + '</div>' +
        '<div class="cust-contact">' + escape_html(d.customer_contact) + '</div>' +
        '</div>' +
        '</div>' +
        '</body></html>';
}

function escape_html(s) {
    if (s === null || s === undefined) return "";
    return String(s)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

function normalize_custom_fields(custom_fields) {
    var defaults = {
        show_company: 1, show_email: 1, show_customer: 1, show_quality: 1, show_order_code: 1,
        show_gsm: 1, show_color: 1, show_width: 1, show_length: 1, show_gw: 1, show_nw: 1,
        show_batch: 1, show_barcode: 1, show_design_code_and_name: 0, design_code_and_name: 0,
        width_in: 4, height_in: 4
    };
    if (!custom_fields) return defaults;

    var as_bool = function(v, default_value) {
        if (v === undefined || v === null || v === "") return !!default_value;
        if (typeof v === "boolean") return v;
        if (typeof v === "number") return v === 1;
        var s = String(v).trim().toLowerCase();
        return s === "1" || s === "true" || s === "yes" || s === "on";
    };

    var showDesign = as_bool(
        custom_fields.show_design_code_and_name != null && custom_fields.show_design_code_and_name !== ""
            ? custom_fields.show_design_code_and_name
            : custom_fields.design_code_and_name,
        0
    );

    return {
        show_company: as_bool(custom_fields.show_company, 1),
        show_email: as_bool(custom_fields.show_email, 1),
        show_customer: as_bool(custom_fields.show_customer, 1),
        show_quality: as_bool(custom_fields.show_quality, 1),
        show_order_code: as_bool(custom_fields.show_order_code, 1),
        show_gsm: as_bool(custom_fields.show_gsm, 1),
        show_color: as_bool(custom_fields.show_color, 1),
        show_width: as_bool(custom_fields.show_width, 1),
        show_length: as_bool(custom_fields.show_length, 1),
        show_gw: as_bool(custom_fields.show_gw, 1),
        show_nw: as_bool(custom_fields.show_nw, 1),
        show_batch: as_bool(custom_fields.show_batch, 1),
        show_barcode: as_bool(custom_fields.show_barcode, 1),
        show_design_code_and_name: showDesign,
        design_code_and_name: showDesign,
        width_in: flt(custom_fields.width_in) || 4,
        height_in: flt(custom_fields.height_in) || 4
    };
}

/** Bundle sticker label (desk Bundle Stickers → Print Label). */
frappe.generate_bundle_sticker_flow = function (sticker_row, frm, gridRow) {
    var f = frm || cur_frm;
    var doc = (f && f.doc) || {};
    var sticker = sticker_row || {};
    var row = gridRow || {};
    var combination = String(sticker.combination || row.combination || row.width_label || "").trim();
    var packCount = parseInt(sticker.rolls_per_bundle || row.pack_count || 0, 10) || 0;
    var segW = flt(row.segment_width || row.width_inch || 0);
    if (!segW && combination) {
        var cm = combination.match(/(\d+(?:\.\d+)?)\s*(?:\*|x)/i);
        if (cm) {
            // Prefer the segment width after "*" when format is "13 * 2.25"
            var cm2 = combination.match(/\*\s*(\d+(?:\.\d+)?)/);
            segW = flt((cm2 && cm2[1]) || cm[1]);
        }
    }
    var widthDisplay = combination;
    if (!widthDisplay && packCount > 0 && segW > 0) {
        widthDisplay = packCount + " * " + segW + " Inches";
    }
    var rollNumbers = String(sticker.roll_numbers || row.roll_numbers || row.roll_no || "").trim();
    var lengthVal = sticker.produced_length_mtrs || sticker.custom_produced_length_mtrs
        || row.produced_length_mtrs || row.meter_roll || "0";
    var gw = flt(sticker.sticker_bundle_gross_weight_kg || row.gross_weight || 0);
    var nw = flt(sticker.sticker_bundle_weight || row.net_weight || 0);
    var batchNo = String(sticker.batch_no || row.batch_no || "").trim();
    var quality = String(row.quality || "").trim();
    var color = String(spr_label_color_value(row, {}, frm) || row.color || "").trim();
    var gsm = String(row.gsm || sticker.gsm || "").trim();
    var partyCode = String(row.party_code || doc.custom_order_code || "").trim();
    var qualityAndOrder = [quality, partyCode].filter(function (s) { return !!s; }).join(" | ");

    var d = {
        company: "JAYASHREE SPUN BOND",
        email: "enquiry@jayashreespunbond.com",
        quality_order: qualityAndOrder,
        gsm: gsm,
        color: color,
        width_val: widthDisplay,
        length: lengthVal,
        gw: gw.toFixed(2),
        nw: nw.toFixed(2),
        batch_no: batchNo,
        roll_numbers: rollNumbers,
        barcode_data: batchNo
    };

    function openDefaultBundleLabel() {
        // Same path as single-roll Plain/Default labels: template printer with
        // ENTERED BY / DESPATCH BY signature rows (not legacy Bundle Label Preview).
        var synthetic = {
            quality: quality || "NON WOVEN FABRIC",
            color: color,
            gsm: gsm,
            width_inch: segW || row.width_inch || 0,
            width_label: widthDisplay,
            combination: combination || widthDisplay,
            produced_length_mtrs: lengthVal,
            custom_produced_length_mtrs: lengthVal,
            gross_weight: gw,
            net_weight: nw,
            batch_no: batchNo,
            roll_no: rollNumbers,
            roll_numbers: rollNumbers,
            party_code: partyCode,
            order_code: partyCode,
            item_name: row.item_name || "",
            item_code: row.item_code || "",
            customer: row.customer || doc.customer || doc.custom_customer || "",
            customer_name: row.customer_name || doc.customer_name || "",
        };
        var spec = {
            from_template: true,
            label_name: "Default",
            name: "Default",
            base_template: "default",
            fields: {
                show_company: 1,
                show_email: 1,
                show_customer: 0,
                show_quality: 1,
                show_order_code: 1,
                show_gsm: 1,
                show_color: 1,
                show_width: 1,
                show_length: 1,
                show_gw: 1,
                show_nw: 1,
                show_batch: 1,
                show_roll_no: 1,
                show_barcode: 1,
                entered_by: 1,
                despatch_by: 1,
                width_in: 4,
                height_in: 4,
            },
        };
        print_from_label_template(synthetic, f, spec, {
            gsm: gsm,
            color: color,
            quality: quality || "NON WOVEN FABRIC",
            width_display: widthDisplay,
            width_label: widthDisplay,
        });
    }

    // Honor SPR / PP Label Template (e.g. Prawin) — same path as single-roll print.
    var raw_label = String(
        (doc && doc.custom_label) ||
            row.label_type ||
            (f && f._bundle_label_type) ||
            "Default"
    ).trim() || "Default";
    if (!raw_label || raw_label.toLowerCase() === "default") {
        openDefaultBundleLabel();
        return;
    }

    resolve_label_template_spec(raw_label, doc, function (spec) {
        if (!(spec && spec.from_template)) {
            openDefaultBundleLabel();
            return;
        }
        var synthetic = {
            quality: quality,
            color: color,
            gsm: gsm,
            width_inch: segW || row.width_inch || 0,
            width_label: widthDisplay,
            combination: combination || widthDisplay,
            produced_length_mtrs: lengthVal,
            custom_produced_length_mtrs: lengthVal,
            gross_weight: gw,
            net_weight: nw,
            batch_no: batchNo,
            roll_no: rollNumbers,
            roll_numbers: rollNumbers,
            party_code: partyCode,
            order_code: partyCode,
            item_name: row.item_name || "",
            item_code: row.item_code || "",
            customer: row.customer || doc.customer || doc.custom_customer || "",
            customer_name: row.customer_name || doc.customer_name || "",
        };
        print_from_label_template(synthetic, f, spec, {
            gsm: gsm,
            color: color,
            quality: quality,
            width_display: widthDisplay,
            width_label: widthDisplay,
        });
    });
};
frappe.generate_bundle_sticker_flow.__peJwtVer = "20261128bundle3";
// Stable handle so pe_force_jwt can re-assert after webpack overwrites.
window.__pe_app_generate_bundle_sticker_flow = frappe.generate_bundle_sticker_flow;

/** Legacy name kept for webpack-inlined callers — same layout as single-roll Default. */
function get_bundle_label_format(d) {
    var qo = String((d && d.quality_order) || "").trim();
    var parts = qo ? qo.split("|") : [];
    var quality = String((parts[0] || "").trim() || "NON WOVEN FABRIC");
    var partyCode = String((parts[1] || "").trim());
    return get_grid_format(
        {
            company: (d && d.company) || "JayaShree Spun Bond",
            quality: quality,
            gsm: (d && d.gsm) || "",
            color: (d && d.color) || "",
            design: "",
            job_work_type: "",
            width_val: (d && d.width_val) || "",
            item_code: "",
            barcode_data: (d && (d.barcode_data || d.batch_no)) || "",
            length: (d && d.length) || "",
            gw: (d && d.gw) || "",
            nw: (d && d.nw) || "",
            batch_no: (d && d.batch_no) || "",
            roll_no: (d && (d.roll_numbers || d.roll_no)) || "",
            party_code: partyCode,
            customer_name: "",
        },
        "default",
        null
    );
}

// ===== WASTAGE / PATTY LABEL (desk SPR + GSM Production Entry) =====

function _wastage_row_from_frm(row_name, frm, table_field) {
    var f = frm || (typeof cur_frm !== "undefined" ? cur_frm : null);
    if (!f || !f.doc) return null;
    table_field = table_field || "custom_running_patty_wastage";
    var rows = f.doc[table_field] || [];
    var row = (rows || []).find(function (r) { return r.name === row_name; });
    if (!row && typeof locals !== "undefined" && locals) {
        var cdt = table_field === "custom_roll_waste" ? "Roll Waste Row" : "Running Patty Wastage Row";
        row = (locals[cdt] || {})[row_name];
    }
    if (!row && f.doc) {
        var tableFields = [table_field, "custom_running_patty_wastage", "custom_roll_waste"];
        for (var i = 0; i < tableFields.length; i++) {
            var tf = tableFields[i];
            var altRows = f.doc[tf] || [];
            row = (altRows || []).find(function (r) { return r && r.name === row_name; });
            if (row) break;
        }
    }
    return row || null;
}

frappe.print_wastage_row_direct = function (row, frm, table_field) {
    if (!row) {
        frappe.msgprint(__("Wastage row not found."));
        return;
    }
    var html = _wastage_label_html(row, frm, table_field);
    var pw = window.open("", "_blank", "height=650,width=500");
    if (pw) {
        pw.document.write(html);
        pw.document.close();
    }
};

frappe.print_wastage_label_flow = function (row_name, frm, table_field) {
    var row = _wastage_row_from_frm(row_name, frm, table_field);
    if (!row) {
        frappe.msgprint(__("Wastage row not found."));
        return;
    }
    frappe.print_wastage_row_direct(row, frm, table_field);
};

function _patty_batch_from_roll_batch(rollBatch) {
    var s = String(rollBatch || "").trim();
    var idx = s.lastIndexOf("/");
    if (idx <= 0) {
        return "";
    }
    return s.slice(0, idx) + "W" + s.slice(idx);
}

function _wastage_label_date(doc) {
    var raw = (doc && (doc.run_date || doc.posting_date)) || "";
    if (!raw && typeof frappe !== "undefined" && frappe.datetime && frappe.datetime.get_today) {
        raw = frappe.datetime.get_today();
    }
    raw = String(raw || "").trim();
    if (!raw) {
        return "";
    }
    var parts = raw.split(/[-/]/);
    if (parts.length === 3 && parts[0].length === 4) {
        return String(parts[2]).padStart(2, "0") + "-" + String(parts[1]).padStart(2, "0") + "-" + parts[0];
    }
    return raw;
}

function _wastage_width_display(row) {
    var w = row.width_inch != null && row.width_inch !== ""
        ? row.width_inch
        : (row.width != null && row.width !== "" ? row.width : row.width_inches);
    var ws = String(w == null ? "" : w).trim();
    if (!ws) {
        return "";
    }
    var lower = ws.toLowerCase();
    if (lower.indexOf("inch") !== -1) {
        return ws;
    }
    var n = parseFloat(ws);
    if (Number.isFinite(n) && n === Math.round(n)) {
        ws = String(Math.round(n));
    }
    return ws + " Inches";
}

function _wastage_resolve_order(row, doc) {
    doc = doc || {};
    var order = String(
        doc.custom_order_code || doc.order_code || row.order_code || row.party_code || ""
    ).trim();
    if (order) {
        return order;
    }
    var job = String(row.job_id || row.job || "").trim();
    var items = doc.items || [];
    for (var i = 0; i < items.length; i++) {
        var it = items[i];
        if (job && String(it.job || it.job_id || "") !== job) {
            continue;
        }
        var pc = String(it.party_code || it.custom_party_code || "").trim();
        if (pc) {
            return pc;
        }
    }
    return "";
}

function _wastage_resolve_batch(row, doc, table_field) {
    var batch = String(row.batch_no || row.patty_batch || row.source_roll || "").trim();
    if (batch) {
        return batch;
    }
    doc = doc || {};
    var job = String(row.job_id || row.job || "").trim();
    var items = doc.items || [];
    if (table_field === "custom_roll_waste") {
        for (var i = 0; i < items.length; i++) {
            var rollIt = items[i];
            if (job && String(rollIt.job || "") !== job) {
                continue;
            }
            var rollBn = String(rollIt.batch_no || "").trim();
            if (rollBn) {
                return rollBn;
            }
        }
        return "";
    }
    for (var j = 0; j < items.length; j++) {
        var pattyIt = items[j];
        if (job && String(pattyIt.job || "") !== job) {
            continue;
        }
        var pattyBn = String(pattyIt.batch_no || "").trim();
        if (pattyBn.indexOf("W/") !== -1) {
            return pattyBn;
        }
    }
    for (var k = 0; k < items.length; k++) {
        var srcIt = items[k];
        if (job && String(srcIt.job || "") !== job) {
            continue;
        }
        var rb = String(srcIt.batch_no || "").trim();
        if (rb) {
            return _patty_batch_from_roll_batch(rb);
        }
    }
    return "";
}

function _wastage_label_html(row, frm, table_field) {
    var f = frm || {};
    var doc = f.doc || {};
    table_field = table_field || row.parentfield || "custom_running_patty_wastage";
    var title =
        table_field === "custom_roll_waste"
            ? "ROLL WASTE"
            : table_field === "custom_running_patty_wastage"
              ? "PATTY WASTE"
              : "WASTE";

    var item_code = String(row.item_code || "").trim();
    var item_name = String(row.item_name || "").trim();
    var quality = String(row.quality || "").trim();
    var color = String(spr_label_color_value(row, {}, frm) || row.color || "").trim();
    var gsm = row.gsm != null && row.gsm !== "" ? String(row.gsm) : "";
    if ((!quality || !color || !gsm) && (item_code || item_name)) {
        var specs = extract_details_enhanced(item_name, item_code);
        if (!quality && specs.quality) quality = specs.quality;
        if (!color) color = String(spr_label_color_value(row, specs, frm) || specs.color || "").trim();
        if (!gsm && specs.gsm) gsm = String(specs.gsm);
    }
    if (!quality || !color || !gsm) {
        var job = String(row.job_id || row.job || "").trim();
        var items = doc.items || [];
        for (var si = 0; si < items.length; si++) {
            var it = items[si];
            if (job && String(it.job || it.job_id || "") !== job) {
                continue;
            }
            if (!quality) quality = String(it.quality || "").trim();
            if (!color) color = String(it.color || "").trim();
            if (!gsm && it.gsm != null && it.gsm !== "") gsm = String(it.gsm);
            if (quality && color && gsm) break;
        }
    }
    if (!quality) quality = "NON WOVEN FABRIC";

    var runDate = _wastage_label_date(doc);
    var widthDisplay = _wastage_width_display(row);
    if (!widthDisplay) {
        var jobW = String(row.job_id || row.job || "").trim();
        var itemsW = doc.items || [];
        for (var wi = 0; wi < itemsW.length; wi++) {
            var itW = itemsW[wi];
            if (jobW && String(itW.job || itW.job_id || "") !== jobW) {
                continue;
            }
            widthDisplay = _wastage_width_display(itW);
            if (widthDisplay) break;
        }
    }
    var netRaw =
        row.net_wastage != null && row.net_wastage !== ""
            ? row.net_wastage
            : row.wastage != null && row.wastage !== ""
              ? row.wastage
              : row.wastage_qty;
    var netKg = parseFloat(netRaw);
    if (!Number.isFinite(netKg)) {
        netKg = 0;
    }
    var batch = _wastage_resolve_batch(row, doc, table_field);
    var orderCode = _wastage_resolve_order(row, doc);
    var barcode = String(batch || "").trim();

    function esc(s) { return frappe.utils.escape_html(String(s == null ? "" : s)); }
    function rowHtml(lbl, val) {
        if (val === "" || val === null || val === undefined) return "";
        return '<tr><td><span class="lbl">' + esc(lbl) + '</span></td><td class="colon">:</td><td><span class="val">' + esc(val) + "</span></td></tr>";
    }

    var body = [
        rowHtml("Date", runDate),
        rowHtml("Quality", quality),
        rowHtml("Color", color),
        rowHtml("GSM", gsm),
        rowHtml("Width", widthDisplay),
        rowHtml("Net Weight", netKg.toFixed(2) + " Kgs"),
    ].join("");

    var btmHtml = '<div class="btm-info-row">' +
        '<span class="lbl">BATCH No: </span><span class="val-large">' + esc(batch) + '</span>';
    if (orderCode) {
        btmHtml += '<span class="lbl" style="margin-left:24px;">Order: </span><span class="val-large">' + esc(orderCode) + '</span>';
    }
    btmHtml += '</div>';

    return '<html><head><title>Wastage Label Preview</title><style>' +
        '@media print { .btn-panel { display: none !important; } @page { size: 4in 4in; margin: 0; } body { margin: 0; } }' +
        'body { font-family: "Arial", sans-serif; margin: 0; padding: 0; text-align: center; background: #eee; font-size: 1.05em; }' +
        '.btn-panel { padding: 10px; background: #eee; }' +
        '.sticker { width: 4in; height: 4in; margin: 20px auto; border: 1px solid black; background: white; box-sizing: border-box; display: flex; flex-direction: column; overflow: hidden; }' +
        '.inner-border { border: 2px solid black; margin: 6px; padding: 6px; flex-grow: 1; display: flex; flex-direction: column; justify-content: space-between; overflow: hidden; }' +
        '.header { text-align: center; border-bottom: 2px solid #333; padding-bottom: 4px; margin-bottom: 4px; margin-top: 10px; }' +
        '.wastage-header { font-size: 24px; font-weight: 900; color: #d32f2f; letter-spacing: 1px; margin-top: 2px; }' +
        '.table-container { flex-grow: 1; display: flex; flex-direction: column; justify-content: center; margin: 4px 0; }' +
        'table { width: 95%; border-collapse: collapse; margin: 0 auto; }' +
        'td { padding: 6px 0; vertical-align: middle; border: none; text-align: left; }' +
        'td:nth-child(1) { width: 42%; padding-left: 15px; }' +
        'td.colon { width: 6%; text-align: center; font-weight: bold; font-size: 15px; }' +
        'td:nth-child(3) { width: 52%; }' +
        '.lbl { font-size: 13px; font-weight: 900; color: #333; }' +
        '.val { font-size: 14px; font-weight: 900; color: #000; margin-left: 2px; }' +
        '.val-large { font-size: 14px; font-weight: 900; color: #000; }' +
        '.btm-info-row { border-top: 2px dashed #666; padding-top: 8px; padding-bottom: 6px; margin: 0 10px; text-align: center; white-space: nowrap; overflow: hidden; }' +
        '.barcode-container { display: flex; justify-content: center; align-items: center; padding: 6px 0 4px 0; }' +
        '#barcode { max-width: 95%; height: auto; }' +
        '</style></head><body>' +
        '<div class="btn-panel"><button onclick="window.print()" style="padding:10px 20px; font-weight:bold; cursor:pointer;">PRINT</button>' +
        '<button onclick="window.close()" style="padding:10px 20px; margin-left:10px;">CLOSE</button></div>' +
        '<div class="sticker"><div class="inner-border">' +
        '<div class="header"><div class="wastage-header">' + esc(title) + '</div></div>' +
        '<div class="table-container"><table>' + body + '</table></div>' +
        btmHtml +
        '<div class="barcode-container">' + (barcode ? '<svg id="barcode"></svg>' : '') + '</div>' +
        '</div></div>' +
        '<script src="https://cdn.jsdelivr.net/npm/jsbarcode@3.11.0/dist/JsBarcode.all.min.js"><\/script>' +
        (barcode
            ? ('<script>try{JsBarcode("#barcode",' + JSON.stringify(barcode) + ',{format:"CODE128",displayValue:true,fontSize:12,textMargin:1,height:28,width:1.6,margin:0});}catch(e){}<\/script>')
            : '') +
        '</body></html>';
}

frappe.generate_wastage_sticker_flow = frappe.print_wastage_label_flow;
frappe.print_patty_wastage_label = frappe.print_wastage_label_flow;

// ===== QC / APPROVAL LABEL (desk SPR + GSM Production Entry) =====

function _approval_operator_ids(frm, options) {
    var f = frm || {};
    var doc = f.doc || {};
    options = options || {};
    var operatorId = String(
        options.operator || doc.custom_operator || doc.operator || doc.custom_shift_operator || ""
    ).trim();
    var supervisorId = String(
        options.supervisor || doc.custom_supervisor || doc.supervisor || doc.custom_shift_supervisor || ""
    ).trim();
    return { operatorId: operatorId, supervisorId: supervisorId };
}

function _approval_label_html(d) {
    function esc(s) { return frappe.utils.escape_html(String(s == null ? "" : s)); }
    return '<html><head><title>Approval Label</title><style>' +
        '@media print { .btn-panel { display: none !important; } @page { size: 4in 4in; margin: 0; } body { margin: 0; } }' +
        'body { font-family: "Arial", sans-serif; margin: 0; padding: 0; text-align: center; background: #eee; }' +
        '.btn-panel { padding: 10px; background: #eee; }' +
        '.sticker { width: 4in; height: 4in; margin: 20px auto; border: 1px solid black; background: white; box-sizing: border-box; display: flex; flex-direction: column; overflow: hidden; }' +
        '.inner-border { border: 2px solid black; margin: 6px; padding: 6px; flex-grow: 1; display: flex; flex-direction: column; justify-content: space-between; overflow: hidden; }' +
        '.batch-row { display: flex; justify-content: center; align-items: center; border-bottom: 2px dashed #666; padding-bottom: 6px; margin: 15px 10px 4px 10px; }' +
        '.batch-no { font-size: 18px; font-weight: 900; color: #000; }' +
        '.table-container { flex-grow: 1; display: flex; flex-direction: column; justify-content: center; margin: 4px 0; }' +
        'table { width: 95%; border-collapse: collapse; margin: 0 auto; }' +
        'td { padding: 18px 0; vertical-align: middle; border: 1px solid #ddd; text-align: left; }' +
        'td:nth-child(1) { width: 42%; padding-left: 10px; font-weight: 900; color: #333; font-size: 14px; background: #f9f9f9; }' +
        'td:nth-child(2) { width: 58%; padding-left: 10px; font-weight: 900; color: #000; font-size: 14px; }' +
        '.footer { font-size: 10px; color: #999; margin-top: auto; padding-bottom: 2px; }' +
        '</style></head><body>' +
        '<div class="btn-panel"><button onclick="window.print()" style="padding:10px 20px; font-weight:bold; cursor:pointer;">PRINT</button>' +
        '<button onclick="window.close()" style="padding:10px 20px; margin-left:10px;">CLOSE</button></div>' +
        '<div class="sticker"><div class="inner-border">' +
        '<div class="batch-row"><span class="batch-no">BATCH No : ' + esc(d.batch_no) + '</span></div>' +
        '<div class="table-container"><table>' +
        '<tr><td>Entered By</td><td>' + esc(d.entered_by) + '</td></tr>' +
        '<tr><td>Checked By</td><td>' + esc(d.checked_by) + '</td></tr>' +
        '<tr><td>Verified By</td><td>' + esc(d.verified_by) + '</td></tr>' +
        '<tr><td>Despatched By</td><td>' + esc(d.despatched_by) + '</td></tr>' +
        '</table></div>' +
        '<div class="footer">Approval Label - System Generated</div>' +
        '</div></div></body></html>';
}

function _open_approval_label_window(html) {
    var printWindow = window.open("", "_blank", "height=500,width=500");
    if (printWindow) {
        printWindow.document.write(html);
        printWindow.document.close();
    }
}

frappe.generate_approval_label = function (row_name, frm, options) {
    var f = frm || (typeof cur_frm !== "undefined" ? cur_frm : null);
    options = options || {};
    if (!f || !f.doc) {
        return;
    }

    var row = null;
    if (row_name) {
        row = (typeof locals !== "undefined" && locals && (locals["Shaft Production Run Item"] || {})[row_name])
            || (f.doc.items || []).find(function (r) { return r && r.name === row_name; });
    }
    var raw_batch = String(options.batch_no || (row && row.batch_no) || "").trim();
    if (!raw_batch) {
        frappe.msgprint(__("Batch No is required for the QC label."));
        return;
    }

    var ids = _approval_operator_ids(f, options);
    var emp_ids = [];
    if (ids.operatorId) emp_ids.push(ids.operatorId);
    if (ids.supervisorId && ids.supervisorId !== ids.operatorId) emp_ids.push(ids.supervisorId);

    function finish_generation(names_map) {
        var entered = names_map[ids.operatorId] || ids.operatorId || "";
        var htmlContent = _approval_label_html({
            company: "JAYASHREE SPUN BOND",
            batch_no: raw_batch,
            entered_by: String(entered || "").toUpperCase(),
            checked_by: "",
            verified_by: "",
            despatched_by: ""
        });
        _open_approval_label_window(htmlContent);
    }

    if (emp_ids.length > 0) {
        frappe.call({
            method: "frappe.client.get_list",
            args: {
                doctype: "Employee",
                filters: { name: ["in", emp_ids] },
                fields: ["name", "employee_name"]
            },
            callback: function (r) {
                var names_map = {};
                (r.message || []).forEach(function (emp) {
                    names_map[emp.name] = emp.employee_name;
                });
                finish_generation(names_map);
            }
        });
    } else {
        finish_generation({});
    }
};
