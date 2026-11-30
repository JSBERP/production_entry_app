# SCRIPT: SYNC PRODUCTION PLAN - ITEM LEVEL MAPPING
# TYPE: API (Server Script)
# METHOD NAME: create_production_plan_from_planning_sheet
#
# One Production Plan per (unit + quality + color) group. Multiple Planning sheet Item rows in the
# same group share one PP. Within each PP: one po_items line per planning row — same item_code is
# NOT merged; each row keeps its own planned_qty.
#
# safe_exec: no frappe.db.has_column; no for-loop tuple unpacking; no names starting with _.
# get_all returns dicts — use row.get("field") not row.field.

planning_sheet = frappe.form_dict.get("planning_sheet")
if not planning_sheet:
    frappe.throw("Planning Sheet not provided")

ps = frappe.get_doc("Planning sheet", planning_sheet)

party_code = str(ps.party_code).strip() if ps.party_code else ""
sales_order = str(ps.sales_order).strip() if ps.sales_order else ""
industry = str(ps.get("custom_industry") or "").strip()
industry_type = str(ps.get("custom_industry_type") or "").strip()
# Fall back to Sales Order industry when Planning Sheet fields are blank
if (not industry or not industry_type) and sales_order and frappe.db.exists("Sales Order", sales_order):
	so_ind = frappe.db.get_value(
		"Sales Order",
		sales_order,
		["custom_industry", "custom_industry_type"],
		as_dict=True,
	) or {}
	if not industry:
		industry = str(so_ind.get("custom_industry") or "").strip()
	if not industry_type:
		industry_type = str(so_ind.get("custom_industry_type") or "").strip()
	ps_fix = {}
	if industry and not str(ps.get("custom_industry") or "").strip():
		ps_fix["custom_industry"] = industry
	if industry_type and not str(ps.get("custom_industry_type") or "").strip():
		ps_fix["custom_industry_type"] = industry_type
	if ps_fix:
		frappe.db.set_value("Planning sheet", ps.name, ps_fix, update_modified=False)
		if "custom_industry" in ps_fix:
			ps.set("custom_industry", ps_fix["custom_industry"])
		if "custom_industry_type" in ps_fix:
			ps.set("custom_industry_type", ps_fix["custom_industry_type"])
company = frappe.db.get_default("company") or frappe.db.get_value("Global Defaults", None, "default_company")
today = frappe.utils.nowdate()

# ========== GROUP FROM OLD TABLE ONLY (ps.items) — unit || quality || color ==========
group_map = {}
row_to_pp_map = {}

for r in ps.items:
    if not r.unit:
        continue
    units_list = [u.strip() for u in str(r.unit).split(",") if u.strip()]
    quality = (r.custom_quality or "").strip().upper() or "NO_QUALITY"
    color = (r.color or "").strip().upper() or "NO_COLOR"
    for unit in units_list:
        key = f"{unit}||{quality}||{color}"
        group_map.setdefault(key, []).append(r)

# ========== FETCH EXISTING PLANS ==========
existing_pp = frappe.get_all(
    "Production Plan",
    filters={"custom_planning_sheet": ps.name, "docstatus": 0},
    fields=["name", "custom_unit", "custom_quality", "custom_color"],
)

existing_map = {}
for row in existing_pp:
    ex_unit = (row.get("custom_unit") or "").strip()
    ex_quality = (row.get("custom_quality") or "").strip().upper() or "NO_QUALITY"
    ex_color = (row.get("custom_color") or "").strip().upper() or "NO_COLOR"
    existing_map[f"{ex_unit}||{ex_quality}||{ex_color}"] = row.get("name")

created = []
updated = []
all_pp_list = []

# ========== CREATE / UPDATE PPs ==========
for key in group_map:
    rows = group_map[key]
    parts = key.split("||")
    unit_val = parts[0]
    quality_val = parts[1] if len(parts) > 1 and parts[1] != "NO_QUALITY" else ""
    color_val = parts[2] if len(parts) > 2 and parts[2] != "NO_COLOR" else ""

    plan_codes = []
    for r in rows:
        if r.custom_plan_code:
            code = str(r.custom_plan_code).strip()
            if code and code not in plan_codes:
                plan_codes.append(code)

    if key in existing_map:
        pp = frappe.get_doc("Production Plan", existing_map[key])
        pp.flags.ignore_mandatory = True
        pp.set("po_items", [])
        pp.custom_plan_code = ", ".join(plan_codes)
        pp.custom_industry = industry
        pp.custom_industry_type = industry_type
        updated.append(pp.name)
        all_pp_list.append(pp.name)
    else:
        pp = frappe.new_doc("Production Plan")
        pp.flags.ignore_mandatory = True
        pp.company = company
        pp.posting_date = today
        pp.sales_order = sales_order
        pp.custom_planning_sheet = ps.name
        pp.custom_party_code = party_code
        pp.custom_unit = unit_val
        pp.custom_quality = quality_val
        pp.custom_color = color_val
        pp.custom_plan_code = ", ".join(plan_codes)
        pp.custom_industry = industry
        pp.custom_industry_type = industry_type
        pp.insert(ignore_permissions=True)
        created.append(pp.name)
        all_pp_list.append(pp.name)

    # One po_items line per Planning sheet Item row (no aggregation by item_code)
    for r in rows:
        planned_qty = float(r.qty or 0)
        if planned_qty <= 0:
            continue

        row_to_pp_map[r.name] = pp.name
        r.order_sheet = pp.name

        item_code = r.item_code
        bom = frappe.db.get_value("BOM", {"item": item_code, "is_active": 1, "is_default": 1}, "name")
        if not bom:
            bom = frappe.db.get_value("BOM", {"item": item_code, "is_active": 1}, "name")
        item_uom = frappe.db.get_value("Item", item_code, "stock_uom") or "Kg"

        soi = str(r.sales_order_item or "").strip()
        # Use .get() — getattr is blocked in Server Script safe_exec
        size_inch = str(r.get("custom_size_in_inch") or "").strip()
        size_mm = str(r.get("custom_size_in_mm") or "").strip()
        sheets_pcs = str(
            r.get("custom_no_of_sheets_pcs")
            or r.get("custom_no_of_sheets")
            or ""
        ).strip()
        grams = float(r.get("custom_grams_per_sheet_kgs") or 0)
        process = str(r.get("custom_process") or "").strip()
        purpose = str(r.get("custom_purpose") or "").strip()
        # Fallback from Sales Order Item (and its Quotation Item) — no app imports (Server Script safe)
        if soi and frappe.db.exists("Sales Order Item", soi):
            soi_row = frappe.db.get_value(
                "Sales Order Item",
                soi,
                [
                    "custom_size_in_inch",
                    "custom_size_in_mm",
                    "custom_no_of_sheets_pcs",
                    "custom_grams_per_sheet_kgs",
                    "custom_process",
                    "quotation_item",
                ],
                as_dict=True,
            ) or {}
            if not size_inch:
                size_inch = str(soi_row.get("custom_size_in_inch") or "").strip()
            if not size_mm:
                size_mm = str(soi_row.get("custom_size_in_mm") or "").strip()
            if not sheets_pcs:
                sheets_pcs = str(soi_row.get("custom_no_of_sheets_pcs") or "").strip()
            if grams <= 0:
                grams = float(soi_row.get("custom_grams_per_sheet_kgs") or 0)
            if not process:
                process = str(soi_row.get("custom_process") or "").strip()
            qi = str(soi_row.get("quotation_item") or "").strip()
            if qi and frappe.db.exists("Quotation Item", qi) and (
                not size_inch or not size_mm or not sheets_pcs or grams <= 0 or not process
            ):
                qi_row = frappe.db.get_value(
                    "Quotation Item",
                    qi,
                    [
                        "custom_size_in_inch",
                        "custom_size_in_mm",
                        "custom_no_of_sheets_pcs",
                        "custom_grams_per_sheet_kgs",
                        "custom_process",
                    ],
                    as_dict=True,
                ) or {}
                if not size_inch:
                    size_inch = str(qi_row.get("custom_size_in_inch") or "").strip()
                if not size_mm:
                    size_mm = str(qi_row.get("custom_size_in_mm") or "").strip()
                if not sheets_pcs:
                    sheets_pcs = str(qi_row.get("custom_no_of_sheets_pcs") or "").strip()
                if grams <= 0:
                    grams = float(qi_row.get("custom_grams_per_sheet_kgs") or 0)
                if not process:
                    process = str(qi_row.get("custom_process") or "").strip()

        poi = {
            "item_code": item_code,
            "bom_no": bom,
            "planned_qty": planned_qty,
            "uom": item_uom,
            "stock_uom": item_uom,
            "sales_order": sales_order,
            "sales_order_item": soi,
            "description": r.description or r.item_name,
            "custom_party_code": party_code,
            "custom_unit": unit_val,
            "custom_quality": quality_val,
            "custom_color": r.color or "",
            "custom_planning_sheet": ps.name,
            "custom_gsm": float(r.gsm or 0),
            "custom_width_": float(r.width_inch or 0),
            "custom_meterperroll": float(r.meter_per_roll or 0),
            "custom_weight_per_roll": float(r.weight_per_roll or 0),
            "custom_no_of_rolls": int(r.no_of_rolls or 0),
        }
        if size_inch:
            poi["custom_size_in_inch"] = size_inch
        if size_mm:
            poi["custom_size_in_mm"] = size_mm
        if sheets_pcs:
            poi["custom_no_of_sheets_pcs"] = sheets_pcs
        if grams > 0:
            poi["custom_grams_per_sheet_kgs"] = grams
        if process:
            poi["custom_process"] = process
        if purpose:
            poi["custom_purpose"] = purpose
        pp.append("po_items", poi)

    pp.save(ignore_permissions=True)

# ========== SET order_sheet ON PLANNED ITEMS (board) ==========
pt_items = ps.get("planned_items") or []
for pt in pt_items:
    src = str(pt.source_item or "").strip()
    if src and src in row_to_pp_map:
        pt.order_sheet = row_to_pp_map[src]

# ========== SAVE EVERYTHING ==========
ps.planning_status = "Finalized"
# order_sheet is Link → Production Plan (single). Do not write a CSV of all colour PPs —
# that breaks desk save / planned_date. Per-row order_sheet on planned_items is enough.
ps.order_sheet = None
ps.save(ignore_permissions=True)

frappe.db.commit()

frappe.response["message"] = {"success": True, "created": created, "updated": updated}
