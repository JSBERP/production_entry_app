// =============================================================
// SHAFT PRODUCTION RUN — CORE AUTOMATION (FINAL)
// =============================================================

// MOCK MISSING FUNCTION TO PREVENT FRAPPE REFRESH CRASH
window.spr_sync_total_planned_qty_from_jobs = window.spr_sync_total_planned_qty_from_jobs || function() {
    console.log("Mocked missing function to prevent form crash.");
};

var _core_aggregate_timer = null;
var _core_agg_running = false;   // re-entrancy guard
var CORE_CACHE = {};
var CORE_CACHE_FULL = {};

const BAG_MAKING_MACHINES = [
    'VTP-L1 LEADER OYANG MACHINE',
    'VTP-L2 LEADER ZX MACHINE',
    'JVE-L3 B700 BAG MAKING MACHINE',
    'JVE-L2 B700 BAG MAKING MACHINE',
    'JVE-L1 B700 BAG MAKING MACHINE',
    'TTT- L3 - OYANG C900 BAG MAKING LINE',
    'TTT- L2 - OYANG C700 BAG MAKING LINE',
    'TTT- L1 - OYANG C700 BAG MAKING LINE'
];

// Clean inch symbols strictly
function clean_inch(val) {
    return (val || "").toString().replace(/[^\d.]/g, "");
}

// Load cache from Core Size (incl. types → item_code) via GSM API
function load_core_cache(callback) {
    frappe.call({
        method: "production_entry.production_planning.unified_production_entry_api.get_gsm_core_width_options",
        callback: function(r) {
            CORE_CACHE = {};
            CORE_CACHE_FULL = {};
            (r.message || []).forEach(function(rec) {
                var name = rec.core_size || rec.value || rec.name || "";
                if (!name) return;
                CORE_CACHE_FULL[name] = {
                    name: name,
                    core_inch: rec.core_inch,
                    item_code: rec.item_code || "",
                    item_name: rec.label || name,
                    base_weight: flt(rec.base_weight_kgs),
                    types: rec.types || []
                };
                var num_key = clean_inch(rec.core_inch || name);
                if (num_key) CORE_CACHE[num_key] = name;
                var name_key = clean_inch(name);
                if (name_key && !CORE_CACHE[name_key]) CORE_CACHE[name_key] = name;
            });
            console.log("CORE DEBUG: Cache Loaded", CORE_CACHE);
            if (callback) callback();
        },
        error: function() {
            // Fallback: header fields only
            frappe.call({
                method: "frappe.client.get_list",
                args: {
                    doctype: "Core Size",
                    // item_name/item_code may exist as DB columns but are not DocFields —
                    // client.get_list rejects them ("Field not permitted in query").
                    fields: ["name", "core_inch"],
                    limit_page_length: 500
                },
                callback: function(r2) {
                    CORE_CACHE = {};
                    CORE_CACHE_FULL = {};
                    (r2.message || []).forEach(function(rec) {
                        CORE_CACHE_FULL[rec.name] = {
                            name: rec.name,
                            core_inch: rec.core_inch,
                            item_name: rec.name,
                            item_code: ""
                        };
                        var num_key = clean_inch(rec.core_inch);
                        if (num_key) CORE_CACHE[num_key] = rec.name;
                        var name_key = clean_inch(rec.name);
                        if (name_key && !CORE_CACHE[name_key]) CORE_CACHE[name_key] = rec.name;
                    });
                    if (callback) callback();
                }
            });
        }
    });
}

/** Resolve core Item from Core Size + selected type (not hardcoded PC- codes). */
function resolve_core_item_for_row(row) {
    if (row.core_item_code) {
        return {
            item_code: row.core_item_code,
            item_name: row.core_item_name || row.custom_core_width_mm || ""
        };
    }
    var core_id = row.custom_core_width_mm || get_core_name_for_width(flt(row.width_inch));
    var cached = core_id ? CORE_CACHE_FULL[core_id] : null;
    var type_key = String(row.custom_core_type || row.core_type || "").trim().toUpperCase();

    if (cached && (cached.types || []).length && type_key) {
        for (var i = 0; i < cached.types.length; i++) {
            var t = cached.types[i] || {};
            var label = String(t.label || "").trim().toUpperCase();
            var value = String(t.value || "").trim().toUpperCase();
            var diaType = (String(t.dia || "") + " - " + String(t.core_type || "")).trim().toUpperCase();
            if (type_key === label || type_key === value || type_key === diaType ||
                label.indexOf(type_key) >= 0 || type_key.indexOf(label) >= 0) {
                if (t.item_code) {
                    return {
                        item_code: t.item_code,
                        item_name: t.item_name || cached.item_name || core_id,
                        base_weight: flt(t.base_weight_kgs) || null
                    };
                }
            }
        }
    }
    if (cached && cached.item_code) {
        return {
            item_code: cached.item_code,
            item_name: cached.item_name || core_id,
            base_weight: flt(cached.base_weight) || null
        };
    }
    return { item_code: "", item_name: core_id || "" };
}

function get_core_name_for_width(width) {
    if (!width || width <= 0) return null;
    var bracket = "";
    if      (width <= 63)  bracket = "63";
    else if (width <= 85)  bracket = "85";
    else if (width <= 90)  bracket = "90";
    else if (width <= 118) bracket = "118";
    else                   bracket = "126";

    // Strict fallback: If cache fails, use exact bracket exact name (which has an inch quote)
    return CORE_CACHE[bracket] || CORE_CACHE[width.toString()] || (bracket + '"');
}

// Unit max width families (same brackets as get_core_name_for_width):
// <=63 → 63 | <=90 (85/90) → 90 | else (118/126) → 126
function get_unit_max_width(inch) {
    if (!inch || inch <= 0) return 0;
    if (inch <= 63) return 63;
    if (inch <= 90) return 90;
    return 126;
}

// Prefer "2.44 KGS/PC" (full piece weight). Do NOT use "(1.3KGS / 1.6M)" — that is linear density.
function parse_core_pc_base_weight(item_name) {
    var desc = item_name || "";
    var pc_match = desc.match(/([\d.]+)\s*KGS\s*\/\s*PC/i);
    if (pc_match) return parseFloat(pc_match[1]);
    return null;
}

function resolve_core_base_weight_from_cache(core_id) {
    if (!core_id) return null;
    var cached = CORE_CACHE_FULL[core_id];
    if (!cached) return null;
    if (flt(cached.base_weight) > 0) return flt(cached.base_weight);
    return parse_core_pc_base_weight(cached.item_name);
}

function get_unit_max_base_weight(unit_max_inch) {
    if (!unit_max_inch) return null;
    var core_id = CORE_CACHE[String(unit_max_inch)] || (unit_max_inch + '"');
    return resolve_core_base_weight_from_cache(core_id);
}

function get_selected_core_base_weight(row, item_name) {
    // 0) Matched Core Size type base weight (e.g. 3" Normal → 1.1)
    var resolved = resolve_core_item_for_row(row);
    if (resolved && resolved.base_weight != null && flt(resolved.base_weight) > 0) {
        return flt(resolved.base_weight);
    }

    // 1) Cached Core Size — base_weight if already loaded, else "2.44 KGS/PC" from item_name
    var from_link = resolve_core_base_weight_from_cache(row.custom_core_width_mm);
    if (from_link != null) return from_link;

    // 2) KGS/PC from whatever item_name we have on the row
    var from_name = parse_core_pc_base_weight(item_name);
    if (from_name != null) return from_name;

    // 3) Lookup by selected inch bracket
    var inch = resolve_selected_core_inch(row, flt(row.width_inch));
    if (inch) {
        var core_id = CORE_CACHE[String(inch)] || (inch + '"');
        return resolve_core_base_weight_from_cache(core_id);
    }
    return null;
}

function resolve_selected_core_inch(row, width) {
    var selected = parseFloat(clean_inch(row.core_inch));
    if (!selected || isNaN(selected)) {
        var cached = CORE_CACHE_FULL[row.custom_core_width_mm];
        if (cached) selected = parseFloat(clean_inch(cached.core_inch));
    }
    if (!selected || isNaN(selected)) {
        selected = parseFloat(clean_inch(row.custom_core_width_mm));
    }
    if (!selected || isNaN(selected)) {
        selected = width;
    }
    return selected;
}

function show_bag_packing_dialog(frm, packing_type) {
    let title = packing_type === 'Box Packing' ? 'Calculate Box' : 'Calculate Bora';
    let item_prefix = packing_type === 'Box Packing' ? 'cs - 2005' : 'bb - 1006';
    let weight_field = packing_type === 'Box Packing' ? 'custom_box_weight_kgs' : 'custom_bora_weight_kgs';

    let d = new frappe.ui.Dialog({
        title: title,
        fields: [
            {
                label: 'Item',
                fieldname: 'item',
                fieldtype: 'Link',
                options: 'Item',
                reqd: 1,
                get_query: function() {
                    return {
                        filters: [
                            ['name', 'like', item_prefix + '%']
                        ]
                    };
                }
            },
            {
                label: 'Weight Per Piece (Kgs)',
                fieldname: 'weight_per_piece',
                fieldtype: 'Float',
                reqd: 1
            }
        ],
        primary_action_label: 'Apply',  
        primary_action(values) {
            let weight = flt(values.weight_per_piece);
            let selected_item = values.item;
            
            if (packing_type === 'Box Packing') frm.__box_weight = weight;
            else frm.__bora_weight_bag = weight;

            let row_count = 0;
            if (frm.doc.items && frm.doc.items.length > 0) {
                row_count = frm.doc.items.length;
                frm.doc.items.forEach(row => {
                    frappe.model.set_value(row.doctype, row.name, weight_field, weight);
                });
                frm.refresh_field("items");
            }
            
            let total_qty = weight * row_count;
            
            frappe.db.get_value('Item', selected_item, 'stock_uom', function(r) {
                let uom = (r && r.stock_uom) ? r.stock_uom : ((r && r.message && r.message.stock_uom) ? r.message.stock_uom : 'Nos');
                
                frappe.model.clear_table(frm.doc, "custom_bag_packing_details");
                
                let child = frappe.model.add_child(frm.doc, "Bag Packing Detail", "custom_bag_packing_details");
                child.item = selected_item;
                child.quantity_kgs = total_qty;
                child.uom = uom;
                
                frm.refresh_field("custom_bag_packing_details");
            });

            d.hide();
        }
    });
    d.show();
}

function show_jve_packing_dialog(frm) {
    let d = new frappe.ui.Dialog({
        title: 'Enter Packing Details',
        fields: [
            {
                label: 'Bora Size',
                fieldname: 'bora_size',
                fieldtype: 'Link',
                options: 'Item'
            },
            {
                fieldtype: 'Column Break'
            },
            {
                label: 'Bora Weight (Kgs)',
                fieldname: 'bora_weight',
                fieldtype: 'Float',
                reqd: 1
            },
            {
                fieldtype: 'Section Break'
            },
            {
                label: 'Polycover Size',
                fieldname: 'polycover_size',
                fieldtype: 'Link',
                options: 'Item'
            }
        ],
        primary_action_label: 'Apply',  
        primary_action(values) {
            let weight = flt(values.bora_weight);
            frm.__bora_weight = weight;
            if (frm.doc.items && frm.doc.items.length > 0) {
                frm.doc.items.forEach(row => {
                    frappe.model.set_value(row.doctype, row.name, 'custom_polybag_kgs', weight);
                });
                frm.refresh_field("items");
            }
            d.hide();
        }
    });
    d.show();
}

// Force-unhide custom_core_details + its parent Section Break at the META level.
// frm.set_df_property is temporary — Frappe's refresh_depends cycle can override it.
// frappe.meta.get_docfield modifies the actual definition so Frappe stops re-hiding.
function force_unhide_core_table(frm) {
    var docname = frm.doc.name;

    // 1. Unhide the table field itself at meta level
    var df = frappe.meta.get_docfield("Shaft Production Run", "custom_core_details", docname);
    if (df) {
        df.hidden = 0;
        df.depends_on = "";
        console.log("CORE DEBUG: Meta-level unhide custom_core_details — hidden:", df.hidden, "depends_on:", df.depends_on);
    }

    // 2. Find the parent Section Break and unhide it too
    if (frm.meta && frm.meta.fields) {
        var section_fieldname = null;
        for (var i = 0; i < frm.meta.fields.length; i++) {
            var f = frm.meta.fields[i];
            if (f.fieldtype === 'Section Break' || f.fieldtype === 'Tab Break') {
                section_fieldname = f.fieldname;
            }
            if (f.fieldname === 'custom_core_details') {
                break;
            }
        }
        if (section_fieldname) {
            var sdf = frappe.meta.get_docfield("Shaft Production Run", section_fieldname, docname);
            if (sdf) {
                sdf.hidden = 0;
                sdf.depends_on = "";
                console.log("CORE DEBUG: Meta-level unhide section:", section_fieldname);
            }
            // Also set via set_df_property for immediate visual effect
            frm.set_df_property(section_fieldname, "hidden", 0);
            frm.set_df_property(section_fieldname, "depends_on", "");
        }
    }

    // 3. Also set via set_df_property for immediate visual effect
    frm.set_df_property("custom_core_details", "hidden", 0);
    frm.set_df_property("custom_core_details", "depends_on", "");

    // 4. Force the wrapper to be visible via DOM as a last resort
    if (frm.fields_dict.custom_core_details && frm.fields_dict.custom_core_details.wrapper) {
        var $w = $(frm.fields_dict.custom_core_details.wrapper);
        
        // DIAGNOSTIC: Find which ancestor is hiding us
        var hidden_ancestors = [];
        $w.parents().each(function() {
            if ($(this).css('display') === 'none') {
                hidden_ancestors.push({
                    tag: this.tagName,
                    id: this.id,
                    className: this.className,
                    style: this.style.cssText
                });
            }
        });
        if (hidden_ancestors.length > 0) {
            console.log("CORE DEBUG: HIDDEN ANCESTORS found:", JSON.stringify(hidden_ancestors));
        }
        console.log("CORE DEBUG: wrapper display:", $w.css('display'), 
                     "wrapper visible:", $w.is(':visible'),
                     "wrapper classes:", $w.attr('class'));

        // Force show the wrapper and ALL ancestors
        $w.show();
        $w.parents().each(function() {
            if ($(this).css('display') === 'none') {
                $(this).show();
                console.log("CORE DEBUG: Force-showing hidden ancestor:", this.tagName, this.className);
            }
        });
    } else {
        console.log("CORE DEBUG: WARNING — frm.fields_dict.custom_core_details NOT FOUND!");
    }
}

frappe.ui.form.on("Shaft Production Run", {
    refresh: function(frm) {

        // Force-unhide the core details table at the META level so Frappe's
        // refresh_depends cycle cannot re-hide it. This must happen early.
        force_unhide_core_table(frm);

        if (frm.doc.custom_unit === 'JVE - SHEET CUTTING MACHINE' && frm.doc.docstatus === 0) {
            frm.add_custom_button(__('Bora Weight'), function() {
                show_jve_packing_dialog(frm);
            });
        }

        if (BAG_MAKING_MACHINES.includes(frm.doc.custom_unit) && frm.doc.production_plan && frm.doc.docstatus === 0) {
            frappe.db.get_value("Production Plan", frm.doc.production_plan, "custom_packing", function(r) {
                let packing_type = r && r.custom_packing ? r.custom_packing : null;
                if (packing_type === 'Box Packing') {
                    frm.add_custom_button(__('Calculate Box'), function() {
                        show_bag_packing_dialog(frm, 'Box Packing');
                    });
                } else if (packing_type === 'Bora Packing') {
                    frm.add_custom_button(__('Calculate Bora'), function() {
                        show_bag_packing_dialog(frm, 'Bora Packing');
                    });
                }
            });
        }

        load_core_cache(function() {
            if (cint(frm.doc.docstatus) > 0) {
                force_unhide_core_table(frm);
                return;
            }
            // Auto-fill custom_core_width_mm for rows that already have width_inch but no core width set
            if (frm.doc.items && frm.doc.items.length) {
                frm.doc.items.forEach(function(row) {
                    var width = flt(row.width_inch);
                    if (width > 0 && !row.custom_core_width_mm) {
                        var target = get_core_name_for_width(width);
                        console.log("CORE DEBUG: Auto-filling core width for row", row.idx, "->", target);
                        if (target) {
                            frappe.model.set_value(row.doctype, row.name, "custom_core_width_mm", target);
                        }
                    }
                });
                frm.fields_dict.items.grid.refresh();
            }
            setTimeout(function() { calculate_aggregate_totals(frm); }, 600);
        }); 
    },
    items_add: function(frm, cdt, cdn) {
        if (cint(frm.doc.docstatus) > 0) return;
        if (frm.doc.custom_unit === 'JVE - SHEET CUTTING MACHINE' && frm.__bora_weight) {
            frappe.model.set_value(cdt, cdn, 'custom_polybag_kgs', frm.__bora_weight);
        }
        if (BAG_MAKING_MACHINES.includes(frm.doc.custom_unit)) {
            if (frm.__box_weight) {
                frappe.model.set_value(cdt, cdn, 'custom_box_weight_kgs', frm.__box_weight);
            }
            if (frm.__bora_weight_bag) {
                frappe.model.set_value(cdt, cdn, 'custom_bora_weight_kgs', frm.__bora_weight_bag);
            }
        }
        if (_core_aggregate_timer) clearTimeout(_core_aggregate_timer);
        _core_aggregate_timer = setTimeout(function() { calculate_aggregate_totals(frm); }, 300);
    },
    items_remove: function(frm) {
        if (_core_aggregate_timer) clearTimeout(_core_aggregate_timer);
        _core_aggregate_timer = setTimeout(function() { calculate_aggregate_totals(frm); }, 300);
    }
});

frappe.ui.form.on("Shaft Production Run Item", {
    width_inch: function(frm, cdt, cdn) {
        if (cint(frm.doc.docstatus) > 0) return;
        var row = frappe.get_doc(cdt, cdn);
        if (frm.doc.custom_unit === 'JVE - SHEET CUTTING MACHINE' && frm.__bora_weight && !flt(row.custom_polybag_kgs)) {
            frappe.model.set_value(cdt, cdn, 'custom_polybag_kgs', frm.__bora_weight);
        }
        if (BAG_MAKING_MACHINES.includes(frm.doc.custom_unit)) {
            if (frm.__box_weight && !flt(row.custom_box_weight_kgs)) {
                frappe.model.set_value(cdt, cdn, 'custom_box_weight_kgs', frm.__box_weight);
            }
            if (frm.__bora_weight_bag && !flt(row.custom_bora_weight_kgs)) {
                frappe.model.set_value(cdt, cdn, 'custom_bora_weight_kgs', frm.__bora_weight_bag);
            }
        }
        console.log("CORE DEBUG: width_inch trigger fired for row " + row.idx + "! Value is: " + row.width_inch);
        var target = get_core_name_for_width(flt(row.width_inch));
        console.log("CORE DEBUG: fetch target ->", target);
        
        if (target) {
            console.log("CORE DEBUG: Setting custom_core_width_mm for row", row.idx, "to ->", target);
            frappe.model.set_value(cdt, cdn, "custom_core_width_mm", target);
            frm.fields_dict.items.grid.refresh();
        }
        calculate_net_weight(frm, cdt, cdn);
    },
    gross_weight: function(frm, cdt, cdn) { calculate_net_weight(frm, cdt, cdn); },
    custom_core_width_mm: function(frm, cdt, cdn) { calculate_net_weight(frm, cdt, cdn); },
    custom_polybag_kgs: function(frm, cdt, cdn) { calculate_net_weight(frm, cdt, cdn); },
    custom_box_weight_kgs: function(frm, cdt, cdn) { calculate_net_weight(frm, cdt, cdn); },
    custom_bora_weight_kgs: function(frm, cdt, cdn) { calculate_net_weight(frm, cdt, cdn); },
    custom_insert_core: function(frm, cdt, cdn) { calculate_net_weight(frm, cdt, cdn); },
    custom_insert_core_width_mm: function(frm, cdt, cdn) { calculate_net_weight(frm, cdt, cdn); },
    custom_insert_core_type: function(frm, cdt, cdn) { calculate_net_weight(frm, cdt, cdn); },
    custom_insert_core_base_weight_kgs: function(frm, cdt, cdn) { calculate_net_weight(frm, cdt, cdn); }
});

function calculate_net_weight(frm, cdt, cdn) {
    if (cint(frm.doc.docstatus) > 0) return;
    var row = frappe.get_doc(cdt, cdn);
    var width = flt(row.width_inch);
    
    if (flt(row.gross_weight) <= 0) return;
    if (frm.doc.custom_unit !== 'JVE - SHEET CUTTING MACHINE' && !BAG_MAKING_MACHINES.includes(frm.doc.custom_unit) && width <= 0) return;

    var core_id = row.custom_core_width_mm;
    var cached_core = CORE_CACHE_FULL[core_id];
    var item_name = row.core_item_name || (cached_core ? cached_core.item_name : "");

    var process_calculation = function(desc) {
        var base_weight = 1.3;
        var base_inch = parseFloat(clean_inch(row.core_inch));
        
        // Regex exactly matching "(1.8 KGS/ 1.6M)" to extract 1.8 and 1.6
        var match = (desc || "").match(/\(\s*([\d.]+)\s*KGS\s*\/\s*([\d.]+)\s*M\s*\)/i);
        if (match) {
            base_weight = parseFloat(match[1]); // e.g. 1.8
            var base_m = parseFloat(match[2]);  // e.g. 1.6
            base_inch = Math.round(base_m * 39.3701); // 1.6 * 39.3701 = 63
        }
        
        if (!base_inch || isNaN(base_inch)) {
            base_inch = (width <= 63 ? 63 : (width <= 85 ? 85 : (width <= 90 ? 90 : (width <= 118 ? 118 : 126))));
        }

        var core_weight = width * (base_weight / base_inch);
        if (frm.doc.custom_unit === 'JVE - SHEET CUTTING MACHINE' || BAG_MAKING_MACHINES.includes(frm.doc.custom_unit)) {
            core_weight = 0;
        }

        var polybag_weight = flt(row.custom_polybag_kgs) || 0;
        var box_weight = flt(row.custom_box_weight_kgs) || 0;
        var bora_weight = flt(row.custom_bora_weight_kgs) || 0;
        var insert_core_weight = 0;
        if (cint(row.custom_insert_core)) {
            var ic_base = flt(row.custom_insert_core_base_weight_kgs) || 0;
            var ic_label = String(row.custom_insert_core_width_mm || "");
            var ic_inch = 0;
            var ic_mm = 0;
            var mInch = ic_label.match(/(\d+(?:\.\d+)?)\s*["”]/);
            if (mInch) ic_inch = flt(mInch[1]);
            var mMm = ic_label.match(/(\d+(?:\.\d+)?)\s*MM\b/i);
            if (mMm) ic_mm = flt(mMm[1]);
            var ic_raw = 0;
            if (ic_inch > 0 && ic_base > 0) ic_raw = (ic_inch / 63) * ic_base;
            else if (ic_mm > 0 && ic_base > 0) ic_raw = (ic_mm / 1600) * ic_base;
            if (ic_raw > 0) insert_core_weight = ic_raw * 2;
        }
        var calculated_net_weight = flt(
            flt(row.gross_weight) - core_weight - polybag_weight - box_weight - bora_weight - insert_core_weight,
            2
        );
        
        if (flt(row.net_weight, 2) !== calculated_net_weight) {
            frappe.model.set_value(cdt, cdn, "net_weight", calculated_net_weight);
        }
        
        if (_core_aggregate_timer) clearTimeout(_core_aggregate_timer);
        _core_aggregate_timer = setTimeout(function() { calculate_aggregate_totals(frm); }, 300);
    };

    if (!item_name && core_id) {
        // Core Size has no DocField `item_name` — do not frappe.db.get_value it
        // (client API throws "Field not permitted in query: item_name").
        var fetched = core_id;
        if (!CORE_CACHE_FULL[core_id]) CORE_CACHE_FULL[core_id] = {};
        CORE_CACHE_FULL[core_id].item_name = fetched;
        process_calculation(fetched);
    } else {
        process_calculation(item_name);
    }
}

function calculate_aggregate_totals(frm) {
    if (cint(frm.doc.docstatus) > 0) {
        force_unhide_core_table(frm);
        return;
    }
    if (!frm.doc.items) {
        console.log("CORE DEBUG: No items, returning.");
        return;
    }

    console.log("CORE DEBUG: calculate_aggregate_totals started for unit:", frm.doc.custom_unit);

    if (frm.doc.custom_unit === 'JVE - SHEET CUTTING MACHINE' || BAG_MAKING_MACHINES.includes(frm.doc.custom_unit)) {
        console.log("CORE DEBUG: Skipping core calculation for JVE/Bag Making machine.");
        if (frm.doc.custom_core_details && frm.doc.custom_core_details.length > 0) {
            frm.doc.custom_core_details.forEach(function(r) {
                frappe.model.get_doc(r.doctype, r.name).parent = "";
            });
            frm.doc.custom_core_details = [];
            frm.refresh_field("custom_core_details");
        }
        return;
    }

    var rewinding_machines = [
        'TSNPL - L3 REWINDING MACHINE',
        'JSB - L4 REWINDING MACHINE',
        'JSB - L5 REWINDING MACHINE'
    ];
    if (rewinding_machines.includes(frm.doc.custom_unit)) {
        console.log("CORE DEBUG: Unit is a rewinding machine, fetching from BOM instead.");
        frm.set_df_property("custom_core_details", "hidden", 0);
        var wos = [];
        // ... (rest of the block is unmodified below, this replace block will just merge)
        
        // Scan parent
        if (frm.doc.work_order && !wos.includes(frm.doc.work_order)) wos.push(frm.doc.work_order);
        
        // Scan all child tables dynamically
        Object.keys(frm.doc).forEach(function(key) {
            if (Array.isArray(frm.doc[key])) {
                frm.doc[key].forEach(function(row) {
                    if (row.work_order && typeof row.work_order === 'string' && !wos.includes(row.work_order)) {
                        wos.push(row.work_order);
                    }
                    if (row.job_id && typeof row.job_id === 'string' && row.job_id.startsWith("MFG-") && !wos.includes(row.job_id)) {
                        wos.push(row.job_id);
                    }
                });
            }
        });
        
        if (wos.length === 0) {
            if (!frm.__no_wo_msg_shown) {
                frappe.show_alert({message: "No Work Order found in document to fetch BOM cores.", indicator: 'orange'});
                frm.__no_wo_msg_shown = true;
            }
            if (frm.doc.custom_core_details && frm.doc.custom_core_details.length > 0) {
                frm.doc.custom_core_details = [];
                frm.refresh_field("custom_core_details");
            }
            return;
        }
        
        var cache_key = wos.sort().join(",");
        if (frm.__bom_cores_fetched_for === cache_key) return;
        
        var promises = wos.map(function(wo) {
            return new Promise(function(resolve) {
                frappe.call({
                    method: "frappe.client.get_value",
                    args: { doctype: "Work Order", filters: { name: wo }, fieldname: "bom_no" },
                    callback: function(r) {
                        if (r.message && r.message.bom_no) {
                            frappe.call({
                                method: "frappe.client.get",
                                args: {
                                    doctype: "BOM",
                                    name: r.message.bom_no
                                },
                                callback: function(res) {
                                    if (res.message && res.message.items) {
                                        resolve(res.message.items);
                                    } else {
                                        resolve([]);
                                    }
                                },
                                error: function(err) { resolve([]); }
                            });
                        } else {
                            resolve([]);
                        }
                    },
                    error: function(err) { resolve([]); }
                });
            });
        });

        Promise.all(promises).then(function(results) {
            var all_core_items = [];
            var total_items_scanned = 0;
            results.forEach(function(bom_items) {
                total_items_scanned += bom_items.length;
                var cores = bom_items.filter(function(i) {
                    var ic = i.item_code || "";
                    var iname = i.item_name || "";
                    return ic.indexOf("PC -") !== -1 ||
                           ic.indexOf("NC -") !== -1 ||
                           iname.indexOf("KGS/") !== -1 ||
                           iname.indexOf("KGS /") !== -1 ||
                           iname.toLowerCase().indexOf("core") !== -1;
                });
                all_core_items = all_core_items.concat(cores);
            });

            frm.doc.custom_core_details = [];
            if (all_core_items.length > 0) {
                var aggregated = {};
                all_core_items.forEach(function(ci) {
                    if (!aggregated[ci.item_code]) {
                        aggregated[ci.item_code] = Object.assign({}, ci);
                    } else {
                        aggregated[ci.item_code].qty += ci.qty;
                        aggregated[ci.item_code].stock_qty = (aggregated[ci.item_code].stock_qty || aggregated[ci.item_code].qty) + (ci.stock_qty || ci.qty);
                    }
                });

                Object.values(aggregated).forEach(function(ci) {
                    var child = frappe.model.add_child(frm.doc, "Shaft Core Detail", "custom_core_details");
                    child.core_item = ci.item_code;
                    child.item_name = ci.item_name;
                    child.core_nos = Math.ceil(ci.qty);
                    child.quantity_kgs = ci.stock_qty || ci.qty;
                    child.uom = ci.uom || "Kg";
                    child.conversion_factor = 1;
                });
            } else {
                if (!frm.__no_core_msg_shown) {
                    var scanned_names = [];
                    results.forEach(function(bom_items) {
                        bom_items.forEach(function(i) {
                            scanned_names.push("<b>RAW:</b> " + JSON.stringify(i));
                        });
                    });
                    
                    frappe.msgprint({
                        title: 'Core Identification Failed',
                        indicator: 'red',
                        message: "Scanned " + total_items_scanned + " BOM items from " + wos.join(", ") + " but found no cores matching our filters ('PC -', 'KGS/', 'core'). <br><br><b>Items found in BOM:</b><br><br>" + scanned_names.join("<br><br>") + "<br><br>Please share this screenshot with the developer!"
                    });
                    frm.__no_core_msg_shown = true;
                }
            }
            frm.__bom_cores_fetched_for = cache_key;
            frm.refresh_field("custom_core_details");
        });
        
        return; // Skip standard aggregation
    }

    // Force-unhide the core details table (meta + DOM level)
    force_unhide_core_table(frm);

    var unit_txt = String(frm.doc.custom_unit || frm.doc.unit || "").toUpperCase();
    function cores_per_shaft_for(core_inch) {
        // Unit 1: 1 core. Unit 2/3: ≤63" → 2 cores/shaft, >63" → 1. Unit 4: 1.
        if (unit_txt.includes("UNIT 1") || unit_txt.includes("UNIT 4")) return 1;
        if (unit_txt.includes("UNIT 2") || unit_txt.includes("UNIT 3")) {
            return flt(core_inch) <= 63 ? 2 : 1;
        }
        return 1;
    }
    function roll_shaft_key(row) {
        var sn = row.custom_no_of_shaft || row.no_of_shaft || row.custom_shaft_no || row.shaft_no || "";
        if (sn !== "" && sn !== null && sn !== undefined) return String(sn);
        // Fallback: one shaft identity per roll if shaft no missing
        return "row:" + (row.name || row.idx);
    }

    var totals = {};
    frm.doc.items.forEach(function(row) {
        var width = flt(row.width_inch);
        console.log("CORE DEBUG: Checking row", row.idx, "width=", width, "gross_weight=", flt(row.gross_weight));
        
        if (width <= 0) {
            console.log("CORE DEBUG: Skipping row", row.idx, "because width <= 0");
            return;
        }
        
        var core_id = row.custom_core_width_mm;
        var cached_core = CORE_CACHE_FULL[core_id];
        var item_name = row.core_item_name || (cached_core ? cached_core.item_name : "");
        
        var base_inch = parseFloat(clean_inch(row.core_inch));
        var match = (item_name || "").match(/\(\s*([\d.]+)\s*KGS\s*\/\s*([\d.]+)\s*M\s*\)/i);
        if (match) {
            var base_m = parseFloat(match[2]);
            base_inch = Math.round(base_m * 39.3701); 
        }
        
        if (!base_inch || isNaN(base_inch)) {
            base_inch = (width <= 63 ? 63 : (width <= 85 ? 85 : (width <= 90 ? 90 : (width <= 118 ? 118 : 126))));
        }
        
        var selected_inch = resolve_selected_core_inch(row, width);

        // Prefer Core Size header / type item (NC - …), never hardcoded PC - legacy codes
        var resolved = resolve_core_item_for_row(row);
        var ic = resolved.item_code || row.core_item_code || "";
        var name = resolved.item_name || row.core_item_name || row.custom_core_width_mm || "";
        if (ic && !row.core_item_code) {
            row.core_item_code = ic;
            row.core_item_name = name;
        }
        
        if (ic) {
            if (!totals[ic]) totals[ic] = { code: ic, name: name, nos: 0, kgs: 0, wastage: 0, _shafts: {} };

            // Count unique shafts (not roll rows). 2 shafts with 3 rolls → nos 2 for 118" core.
            var sk = roll_shaft_key(row);
            if (!totals[ic]._shafts[sk]) {
                totals[ic]._shafts[sk] = true;
                var cps = cores_per_shaft_for(selected_inch || base_inch || width);
                totals[ic].nos += cps;
                console.log("CORE DEBUG: Added core for shaft", sk, "row", row.idx, "ic=", ic, "cps=", cps, "nos=", totals[ic].nos);
            } else {
                console.log("CORE DEBUG: Skip duplicate shaft", sk, "row", row.idx);
            }

            var selected_base_weight = get_selected_core_base_weight(row, item_name);
            var shaft_core_kgs = flt(row.gross_weight) - flt(row.net_weight);

            // Shaft width shorter than selected core → used + wastage from selected core base weight
            // e.g. width 112", core 118" @ 2.44 → qty 2.32, wastage 0.12
            if (selected_base_weight != null && selected_inch > 0 && width < selected_inch) {
                var used_kgs = (width / selected_inch) * selected_base_weight;
                var waste_kgs = Math.max(selected_base_weight - used_kgs, 0);
                totals[ic].kgs += used_kgs;
                totals[ic].wastage += waste_kgs;
            } else if (selected_base_weight != null && selected_inch > 0 && width === selected_inch) {
                totals[ic].kgs += selected_base_weight;
            } else {
                totals[ic].kgs += shaft_core_kgs;
            }
        }
    });

    var existing_details = frm.doc.custom_core_details || [];
    var changed = false;

    // Drop legacy / invalid PC- core rows (Item may no longer exist) so submit is not blocked
    var cleaned = [];
    (existing_details || []).forEach(function(row) {
        var ci = String(row.core_item || "");
        if (ci.indexOf("PC -") === 0 || ci.indexOf("PC-") === 0) {
            changed = true;
            return;
        }
        cleaned.push(row);
    });
    if (cleaned.length !== (existing_details || []).length) {
        frm.doc.custom_core_details = cleaned;
        existing_details = cleaned;
    }

    var existing_map = {};
    existing_details.forEach(function(row) {
        existing_map[row.core_item] = row;
    });
    
    // 1. Process matching and new rows
    Object.keys(totals).forEach(function(ic) {
        var new_data = totals[ic];
        var exist_data = existing_map[ic];
        
        if (exist_data) {
            var core_nos = new_data.nos;
            if (flt(exist_data.quantity_kgs, 2) !== flt(new_data.kgs, 2) || 
                flt(exist_data.wastage_quantity_kgs, 2) !== flt(new_data.wastage, 2) ||
                exist_data.core_nos !== core_nos ||
                exist_data.item_name !== new_data.name) {
                
                frappe.model.set_value(exist_data.doctype, exist_data.name, "quantity_kgs", flt(new_data.kgs, 2));
                frappe.model.set_value(exist_data.doctype, exist_data.name, "wastage_quantity_kgs", flt(new_data.wastage, 2));
                frappe.model.set_value(exist_data.doctype, exist_data.name, "core_nos", core_nos);
                frappe.model.set_value(exist_data.doctype, exist_data.name, "item_name", new_data.name);
                changed = true;
            }
            existing_map[ic] = null; // Mark as processed
        } else {
            // Add row if it does not exist at all
            var child = frappe.model.add_child(frm.doc, "Shaft Core Detail", "custom_core_details");
            child.core_item = new_data.code;
            child.item_name = new_data.name;
            child.quantity_kgs = flt(new_data.kgs, 2);
            child.wastage_quantity_kgs = flt(new_data.wastage, 2);
            child.core_nos = new_data.nos;
            child.uom = "Kg";
            child.conversion_factor = 1;
            changed = true;
        }
    });

    // 2. Remove rows that are no longer referenced natively
    var rows_to_remove = [];
    Object.keys(existing_map).forEach(function(ic) {
        if (existing_map[ic] !== null) {
            rows_to_remove.push(existing_map[ic]);
        }
    });

    if (rows_to_remove.length > 0) {
        rows_to_remove.forEach(function(r) {
            frappe.model.get_doc(r.doctype, r.name).parent = ""; // detach
            frm.doc.custom_core_details = frm.doc.custom_core_details.filter(row => row.name !== r.name);
        });
        changed = true;
    }

    // Always refresh the field to ensure grid renders (even if data didn't change)
    console.log("CORE DEBUG: Totals computed:", JSON.stringify(totals));
    console.log("CORE DEBUG: custom_core_details rows:", (frm.doc.custom_core_details || []).length, "changed:", changed);
    frm.refresh_field("custom_core_details");

    // Re-force visibility after refresh (Frappe can re-hide during refresh_field)
    force_unhide_core_table(frm);
    if (changed && cint(frm.doc.docstatus) === 0) {
        if (typeof spr_auto_save_draft_if_dirty === 'function') {
            spr_auto_save_draft_if_dirty(frm, { delay: 1600, quiet: true, silentFail: true });
        } else if (window.production_entry && typeof window.production_entry.spr_auto_save_draft_if_dirty === 'function') {
            window.production_entry.spr_auto_save_draft_if_dirty(frm, { delay: 1600, quiet: true, silentFail: true });
        }
    }
}
