columns = [
    {"fieldname": "item_code", "label": "Item Code", "fieldtype": "Link", "options": "Item", "width": 140},
    {"fieldname": "item_name", "label": "Item Name", "fieldtype": "Data", "width": 160},
    {"fieldname": "quality", "label": "Quality", "fieldtype": "Data", "width": 110},
    {"fieldname": "color", "label": "Color", "fieldtype": "Data", "width": 110},
    {"fieldname": "custom_gsm", "label": "GSM", "fieldtype": "Data", "width": 90},
    {"fieldname": "custom_width", "label": "Width", "fieldtype": "Data", "width": 90},
    {"fieldname": "stock_uom", "label": "UOM", "fieldtype": "Link", "options": "UOM", "width": 80},
    {"fieldname": "custom_unit", "label": "Unit", "fieldtype": "Data", "width": 90},
    {"fieldname": "customer_name", "label": "Customer Name", "fieldtype": "Data", "width": 140},
    {"fieldname": "batch_no", "label": "Batch", "fieldtype": "Link", "options": "Batch", "width": 140},
    {"fieldname": "custom_party_code_text", "label": "Order Code", "fieldtype": "Data", "width": 110},
    {"fieldname": "custom_net_weight", "label": "Net Weight", "fieldtype": "Float", "width": 110},
    {"fieldname": "custom_gross_weight", "label": "Gross Weight", "fieldtype": "Float", "width": 110},
    {"fieldname": "custom_meter", "label": "Meters", "fieldtype": "Float", "width": 110},
    {"fieldname": "available_qty", "label": "Available Qty", "fieldtype": "Float", "width": 110},
    {"fieldname": "warehouse", "label": "Warehouse", "fieldtype": "Link", "options": "Warehouse", "width": 140},
    {"fieldname": "status", "label": "Status", "fieldtype": "Data", "width": 110}
]

# Ensure filters is a dict without importing restricted json modules
if isinstance(filters, str):
    try:
        filters = frappe.parse_json(filters)
    except Exception:
        filters = {}
filters = filters or {}

conditions = []
values = {}

# Company Filter
company_val = (filters.get("company") or "").strip()
company_condition = ""
if company_val and company_val != "All":
    company_condition = " AND sle.company = %(company)s "
    values["company"] = company_val

# Warehouse Filter
wh_val = (filters.get("warehouse") or "").strip()
if wh_val and wh_val != "All":
    conditions.append("stock.warehouse = %(warehouse)s")
    values["warehouse"] = wh_val

# Unit Filter (case-insensitive: Unit 1 == UNIT 1)
# Note: Frappe report safe_exec forbids names starting with "_"
unit_expr = (
	"COALESCE(NULLIF(pp.custom_unit, ''), NULLIF(se.custom_unit, ''), NULLIF(wo.custom_unit, ''), "
	"NULLIF(wo.custom_unit_, ''), CASE "
	"WHEN stock.warehouse LIKE '%%Unit 1%%' OR stock.warehouse LIKE '%%UNIT 1%%' THEN 'Unit 1' "
	"WHEN stock.warehouse LIKE '%%Unit 2%%' OR stock.warehouse LIKE '%%UNIT 2%%' THEN 'Unit 2' "
	"WHEN stock.warehouse LIKE '%%Unit 3%%' OR stock.warehouse LIKE '%%UNIT 3%%' THEN 'Unit 3' "
	"WHEN stock.warehouse LIKE '%%Unit 4%%' OR stock.warehouse LIKE '%%UNIT 4%%' THEN 'Unit 4' "
	"ELSE NULL END)"
)
unit_val = (filters.get("unit") or "").strip()
if unit_val and unit_val != "All":
	conditions.append(
		"UPPER(REPLACE(IFNULL(" + unit_expr + ", ''), ' ', '')) = UPPER(REPLACE(%(unit)s, ' ', ''))"
	)
	values["unit"] = unit_val

cust_val = (filters.get("customer_name") or "").strip()
if cust_val and cust_val != "All":
	conditions.append(
		"(cust.customer_name = %(customer_name)s OR cust.name = %(customer_name)s OR "
		"wo.custom_customer = %(customer_name)s OR so_party.customer_name = %(customer_name)s OR "
		"so_party.customer = %(customer_name)s)"
	)
	values["customer_name"] = cust_val

code_val = (filters.get("order_code") or "").strip()
if code_val and code_val != "All":
	# Case-insensitive contains so "hdp" matches Batch order code "HDP"
	conditions.append("LOWER(IFNULL(b.custom_party_code_text, '')) LIKE %(order_code)s")
	values["order_code"] = "%" + code_val.lower() + "%"

quality_val = (filters.get("quality") or "").strip()
if quality_val and quality_val != "All":
	conditions.append("UPPER(TRIM(COALESCE(b.custom_quality, ''))) = UPPER(TRIM(%(quality)s))")
	values["quality"] = quality_val

color_val = (filters.get("color") or "").strip()
if color_val and color_val != "All":
	conditions.append("UPPER(TRIM(COALESCE(b.custom_colour, ''))) = UPPER(TRIM(%(color)s))")
	values["color"] = color_val

# Exclude wastage batches
conditions.append("stock.batch_no NOT LIKE '%%W/%%'")
conditions.append("stock.batch_no NOT LIKE '%%w/%%'")
conditions.append("stock.batch_no NOT LIKE '%%-W%%'")
conditions.append("stock.batch_no NOT LIKE '%%W_%%'")

condition_str = ""
if conditions:
    condition_str = " AND " + " AND ".join(conditions)

width_label_sql = (
    "b.custom_width_label"
    if frappe.get_meta("Batch").has_field("custom_width_label")
    else "NULL as custom_width_label"
)

query = f"""
    SELECT
        stock.item_code,
        i.item_name,
        i.stock_uom,
        COALESCE(NULLIF(pp.custom_unit, ''), NULLIF(se.custom_unit, ''), NULLIF(wo.custom_unit, ''), NULLIF(wo.custom_unit_, ''), CASE WHEN stock.warehouse LIKE '%%Unit 1%%' OR stock.warehouse LIKE '%%UNIT 1%%' THEN 'Unit 1' WHEN stock.warehouse LIKE '%%Unit 2%%' OR stock.warehouse LIKE '%%UNIT 2%%' THEN 'Unit 2' WHEN stock.warehouse LIKE '%%Unit 3%%' OR stock.warehouse LIKE '%%UNIT 3%%' THEN 'Unit 3' WHEN stock.warehouse LIKE '%%Unit 4%%' OR stock.warehouse LIKE '%%UNIT 4%%' THEN 'Unit 4' ELSE NULL END) as custom_unit,
        COALESCE(NULLIF(cust.customer_name, ''), NULLIF(so_party.customer_name, '')) as customer_name,
        stock.batch_no,
        b.custom_party_code_text,
        b.custom_net_weight,
        b.custom_gross_weight,
        b.custom_meter,
        b.custom_quality,
        b.custom_colour,
        b.custom_gsm,
        b.custom_width,
        {width_label_sql},
        stock.available_qty,
        stock.warehouse
    FROM (
        SELECT
            sle.item_code,
            COALESCE(sbbe.batch_no, sle.batch_no) as batch_no,
            sle.warehouse,
            SUM(COALESCE(sbbe.qty, sle.actual_qty)) as available_qty
        FROM
            `tabStock Ledger Entry` sle
        LEFT JOIN
            `tabSerial and Batch Entry` sbbe
            ON sbbe.parent = sle.serial_and_batch_bundle
            AND sle.serial_and_batch_bundle IS NOT NULL
            AND sle.serial_and_batch_bundle != ''
        WHERE
            sle.is_cancelled = 0
            {company_condition}
            AND COALESCE(sbbe.batch_no, sle.batch_no) IS NOT NULL
            AND COALESCE(sbbe.batch_no, sle.batch_no) != ''
        GROUP BY
            sle.item_code,
            COALESCE(sbbe.batch_no, sle.batch_no),
            sle.warehouse
        HAVING
            SUM(COALESCE(sbbe.qty, sle.actual_qty)) > 0
    ) stock
    INNER JOIN `tabItem` i ON i.name = stock.item_code AND i.item_group = 'Products'
    LEFT JOIN `tabBatch` b ON b.name = stock.batch_no
    LEFT JOIN `tabStock Entry Detail` sed ON sed.batch_no = stock.batch_no AND sed.is_finished_item = 1
    LEFT JOIN `tabStock Entry` se ON se.name = sed.parent
    LEFT JOIN `tabWork Order` wo ON wo.name = COALESCE(NULLIF(se.work_order, ''), NULLIF(b.custom_work_order_, ''))
    LEFT JOIN `tabProduction Plan` pp ON pp.name = wo.production_plan
    LEFT JOIN `tabSales Order` so_party ON so_party.name = (
        SELECT so.name FROM `tabSales Order` so
        WHERE so.custom_party_code = b.custom_party_code_text
          AND so.docstatus < 2
          AND IFNULL(so.custom_party_code, '') != ''
        ORDER BY so.modified DESC
        LIMIT 1
    )
    LEFT JOIN `tabCustomer` cust ON cust.name = COALESCE(NULLIF(pp.customer, ''), NULLIF(wo.custom_customer, ''), NULLIF(so_party.customer, ''))
    WHERE 1=1
        {condition_str}
    GROUP BY
        stock.item_code,
        stock.batch_no,
        stock.warehouse
    ORDER BY
        stock.item_code ASC,
        stock.batch_no ASC
"""

query_data = frappe.db.sql(query, values, as_dict=True)

# One row per batch: prefer warehouse matching custom_unit (never count same roll twice).
deduped_rows = {}
for row in query_data:
    batch_key = str(row.get("batch_no") or "").strip()
    if not batch_key:
        continue
    wh_name = str(row.get("warehouse") or "")
    unit_name = str(row.get("custom_unit") or "").upper().replace(" ", "")
    score = float(row.get("available_qty") or 0)
    unit_num = "".join(ch for ch in unit_name if ch.isdigit())
    if unit_num and ("Unit " + unit_num) in wh_name:
        score += 1000000
    prev_row = deduped_rows.get(batch_key)
    if (not prev_row) or score > float(prev_row.get("dedupe_score") or 0):
        row_copy = dict(row)
        row_copy["dedupe_score"] = score
        deduped_rows[batch_key] = row_copy
query_data = []
for batch_key in sorted(deduped_rows.keys()):
    row_copy = deduped_rows[batch_key]
    row_copy.pop("dedupe_score", None)
    query_data.append(row_copy)

# Hide slitted child PREFIX/N only when that roll is listed on Bundle Stickers for a …-Bn.
# Do NOT hide every slash child just because some -Bn exists for the shaft — the same
# shaft can have bundled rolls (e.g. K26081) and loose rolls (e.g. HDP) still in FG.
# Stickers hide packed children even if the parent bundle is already qty 0 (delivered),
# so ghost restores of packed children never reappear.
# Do NOT call frappe.db.table_exists (blocked in safe_exec).
packed_child_hide = set()
try:
    stock_batches = [str(r.get("batch_no") or "").strip() for r in query_data if r.get("batch_no")]
    stock_set = set(stock_batches)
    slash_batches = [b for b in stock_batches if "/" in b]
    if slash_batches:
        prefixes = list(set(b.split("/", 1)[0] for b in slash_batches))
        stickers = frappe.db.sql(
            """
            select batch_no, roll_numbers
            from `tabBundle Stickers`
            where ifnull(batch_no, '') != ''
              and ifnull(roll_numbers, '') != ''
            """,
            as_dict=True,
        ) or []
        for st in stickers:
            parent = str(st.get("batch_no") or "").strip()
            pi = parent.rfind("-B")
            if pi < 0:
                continue
            prefix = parent[:pi]
            if prefix not in prefixes:
                continue
            raw = str(st.get("roll_numbers") or "")
            parts = []
            cur = ""
            for ch in raw:
                if ch == "," or ch == ";" or ch == " " or ch == "\t" or ch == "\n" or ch == "\r":
                    if cur.strip():
                        parts.append(cur.strip())
                    cur = ""
                else:
                    cur = cur + ch
            if cur.strip():
                parts.append(cur.strip())
            for rn in parts:
                child = prefix + "/" + rn
                if child in stock_set:
                    packed_child_hide.add(child)
                if rn.isdigit():
                    child2 = prefix + "/" + str(int(rn))
                    if child2 in stock_set:
                        packed_child_hide.add(child2)
    if packed_child_hide:
        kept = []
        for r in query_data:
            bn = str(r.get("batch_no") or "").strip()
            if bn not in packed_child_hide:
                kept.append(r)
        query_data = kept
except Exception:
    pass

# Find dispatched batches from Delivery Notes (Draft or Submitted: docstatus IN (0, 1))
dispatched_batches = set()
all_batches = [r.get("batch_no") for r in query_data if r.get("batch_no")]
if all_batches:
    try:
        dn_direct = frappe.db.sql("""
            SELECT DISTINCT dni.batch_no
            FROM `tabDelivery Note Item` dni
            INNER JOIN `tabDelivery Note` dn ON dn.name = dni.parent
            WHERE dn.docstatus IN (0, 1)
              AND dni.batch_no IN %(batches)s
        """, {"batches": all_batches}, as_dict=True)
        for d in dn_direct:
            if d.get("batch_no"):
                dispatched_batches.add(str(d.get("batch_no")).strip())
    except Exception:
        pass

    try:
        dn_bundle = frappe.db.sql("""
            SELECT DISTINCT sbe.batch_no
            FROM `tabDelivery Note Item` dni
            INNER JOIN `tabDelivery Note` dn ON dn.name = dni.parent
            INNER JOIN `tabSerial and Batch Entry` sbe ON sbe.parent = dni.serial_and_batch_bundle
            WHERE dn.docstatus IN (0, 1)
              AND dni.serial_and_batch_bundle IS NOT NULL
              AND dni.serial_and_batch_bundle != ''
              AND sbe.batch_no IN %(batches)s
        """, {"batches": all_batches}, as_dict=True)
        for d in dn_bundle:
            if d.get("batch_no"):
                dispatched_batches.add(str(d.get("batch_no")).strip())
    except Exception:
        pass

    try:
        dn_sbb = frappe.db.sql("""
            SELECT DISTINCT sbe.batch_no
            FROM `tabSerial and Batch Bundle` sbb
            INNER JOIN `tabSerial and Batch Entry` sbe ON sbe.parent = sbb.name
            WHERE sbb.voucher_type = 'Delivery Note'
              AND sbb.docstatus IN (0, 1)
              AND sbe.batch_no IN %(batches)s
        """, {"batches": all_batches}, as_dict=True)
        for d in dn_sbb:
            if d.get("batch_no"):
                dispatched_batches.add(str(d.get("batch_no")).strip())
    except Exception:
        pass

def dash_text(v):
    s = "" if v is None else str(v).strip()
    return s if s else "-"

def to_proper_case(v):
	"""Display Proper Case for people-readable labels (not codes/batches)."""
	s = "" if v is None else str(v).strip()
	if not s or s == "-":
		return s
	# Keep short all-caps tokens with digits (codes) unchanged
	compact = "".join(ch for ch in s if ch.isalnum())
	if compact and any(ch.isdigit() for ch in compact) and s.upper() == s and " " not in s:
		return s
	keep_upper = {
		"GSM", "MM", "CM", "KG", "KGS", "MTR", "UV", "MB", "PP", "BOM", "FG", "RM", "WO", "SPR", "DN", "SO",
	}
	parts = []
	for word in s.split():
		hyphen_bits = []
		for bit in word.split("-"):
			if not bit:
				hyphen_bits.append(bit)
				continue
			core = bit
			if core.upper() in keep_upper:
				hyphen_bits.append(core.upper())
			else:
				hyphen_bits.append(core[:1].upper() + core[1:].lower())
		parts.append("-".join(hyphen_bits))
	return " ".join(parts)

def normalize_unit_label(v):
	s = "" if v is None else str(v).strip()
	if not s:
		return s
	u = s.upper().replace(" ", "").replace("_", "")
	for i in (1, 2, 3, 4):
		if u == ("UNIT" + str(i)) or u == str(i):
			return "Unit " + str(i)
	return to_proper_case(s)

def dash_num(v, precision=3):
    try:
        n = float(v or 0)
    except (TypeError, ValueError):
        return "-"
    if n == 0:
        return "-"
    return round(n, precision)

def norm_spec(v):
    if v is None:
        return ""
    s = str(v).strip()
    if not s or s == "-":
        return ""
    try:
        f = float(s)
        return str(int(f)) if f.is_integer() else str(f)
    except (TypeError, ValueError):
        return s

# Filter values from request
gsm_filter = (filters.get("gsm") or "").strip()
width_filter = (filters.get("width") or "").strip()
status_filter = (filters.get("status") or "").strip()

# Format rows and assign status
prepared_data = []
for d in query_data:
    b_quality = d.get("custom_quality") or ""
    b_color = d.get("custom_colour") or ""

    item_str = str(d.get("item_name") or d.get("item_code") or "")
    if not b_color:
        for c in ["MILKY WHITE", "BRIGHT WHITE", "WHITE", "BLACK", "RED", "BLUE", "GREEN", "YELLOW", "ORANGE", "GREY", "GRAY", "BEIGE", "BROWN", "PURPLE", "PINK", "CREAM", "GOLD"]:
            if c in item_str.upper():
                b_color = c.title()
                break
    if not b_quality:
        for q in ["SUPER BRONZE", "PREMIUM", "SUPER", "GOLD", "DELUXE", "CLASSIC", "ECO"]:
            if q in item_str.upper():
                b_quality = q.title()
                break

    raw_batch = str(d.get("batch_no") or "").strip()
    status_label = "Dispatched" if raw_batch in dispatched_batches else "Pending"
    d["status"] = status_label

    d["quality"] = dash_text(to_proper_case(b_quality))
    d["color"] = dash_text(to_proper_case(b_color))

    raw_gsm = d.get("custom_gsm")
    raw_width = d.get("custom_width")
    raw_width_label = str(d.get("custom_width_label") or "").strip()

    d["custom_gsm"] = dash_text(raw_gsm)
    d["custom_width"] = dash_text(raw_width_label or raw_width)

    d["item_code"] = dash_text(d.get("item_code"))
    d["item_name"] = dash_text(to_proper_case(d.get("item_name")))
    d["stock_uom"] = dash_text(d.get("stock_uom"))
    d["custom_unit"] = dash_text(normalize_unit_label(d.get("custom_unit")))
    d["customer_name"] = dash_text(to_proper_case(d.get("customer_name")))
    d["batch_no"] = dash_text(d.get("batch_no"))
    d["custom_party_code_text"] = dash_text(d.get("custom_party_code_text"))
    d["warehouse"] = dash_text(d.get("warehouse"))

    d["custom_net_weight"] = dash_num(d.get("custom_net_weight"), 3)
    d["custom_gross_weight"] = dash_num(d.get("custom_gross_weight"), 3)
    d["custom_meter"] = dash_num(d.get("custom_meter"), 2)
    d["available_qty"] = dash_num(d.get("available_qty"), 3)

    # In-memory flexible match for GSM & Width
    if gsm_filter and gsm_filter != "All" and norm_spec(raw_gsm) != norm_spec(gsm_filter):
        continue

    if width_filter and width_filter != "All":
        wf = width_filter.strip()
        width_ok = (
            norm_spec(raw_width) == norm_spec(wf)
            or (raw_width_label and raw_width_label.strip().lower() == wf.lower())
            or (raw_width_label and wf.lower() in raw_width_label.lower())
        )
        if not width_ok and raw_width_label and "*" in raw_width_label:
            try:
                wf_num = float(wf)
                right = raw_width_label.split("*", 1)[1]
                num = "".join(ch if (ch.isdigit() or ch == ".") else " " for ch in right).split()
                if num and abs(float(num[0]) - wf_num) < 0.05:
                    width_ok = True
            except Exception:
                pass
        if not width_ok:
            continue

    if status_filter and status_filter != "All" and status_label != status_filter:
        continue

    prepared_data.append(d)

# Re-apply pack hide on final rows
try:
    if packed_child_hide:
        final_tmp = []
        for d in prepared_data:
            bn = str(d.get("batch_no") or "").strip()
            if bn not in packed_child_hide:
                final_tmp.append(d)
        prepared_data = final_tmp
except Exception:
    pass
final_rows = prepared_data

# Calculate summary totals based on the filtered rows
batch_keys = set()
for row in final_rows:
    batch_key = str(row.get("batch_no") or "").strip()
    if batch_key and batch_key != "-":
        batch_keys.add(batch_key)
total_rows_count = len(batch_keys) if batch_keys else len(final_rows)

seen_wt = set()
total_net_weight = 0.0
total_gross_weight = 0.0
total_meter = 0.0
for row in final_rows:
    batch_key = str(row.get("batch_no") or "").strip() or id(row)
    if batch_key in seen_wt:
        continue
    seen_wt.add(batch_key)
    try:
        total_net_weight += float(row.get("custom_net_weight") if row.get("custom_net_weight") != "-" else 0)
        total_gross_weight += float(row.get("custom_gross_weight") if row.get("custom_gross_weight") != "-" else 0)
        total_meter += float(row.get("custom_meter") if row.get("custom_meter") != "-" else 0)
    except Exception:
        pass

report_summary = [
    {"value": total_rows_count, "indicator": "Blue", "label": "Total Rolls", "datatype": "Int"},
    {"value": total_net_weight, "indicator": "Green", "label": "Total Net Wt", "datatype": "Float"},
    {"value": total_gross_weight, "indicator": "Purple", "label": "Total Gross Wt", "datatype": "Float"},
    {"value": total_meter, "indicator": "Orange", "label": "Total Meters", "datatype": "Float"}
]

data = columns, final_rows, None, None, report_summary