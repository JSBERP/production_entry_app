# -*- coding: utf-8 -*-
"""Planning Sheet bag-process stock check: batch inquiry, preview, apply Stock movement."""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import cint, flt

from production_entry.production_planning.scheduler_api import (
	ALL_BAG_FG_PROCESS_CODES,
	MOVEMENT_DESPATCH,
	MOVEMENT_STOCK,
	MOVEMENT_TRANSFER,
	PLANNING_MOVEMENT_TYPE_FIELD,
	_bom_item_process_code,
	_is_printed_bopp_item_code,
	_item_process_prefix,
	_planning_row_sort_key,
	_production_sort_rank,
	_same_fg_design_family,
	_so_line_order_and_fg_map,
)

# Operator can cover these from warehouse stock.
# 100 is the base fabric: stock there skips fabric production and the next process stays open.
# Oeko-Tex non woven is never offered. Printed BOPP rolls can be covered from stock.
STOCK_CHECK_PROCESSES = frozenset(
	{
		"100",
		"102",
		"103",
		"104",
		"105",
		"106",
		"107",
		"108",
		"109",
		"113",
		"200",
		"201",
		"202",
		"203",
		"204",
		"205",
		"211",
		"212",
		"213",
		"214",
		"216",
		"217",
		"221",
		"222",
		"223",
		"224",
		"231",
		"232",
		"233",
		"241",
		"242",
		"243",
		"251",
		"252",
		"253",
		"254",
		"255",
		"256",
		"325",
		"326",
	}
)


def _cstr(v) -> str:
	return str(v).strip() if v is not None else ""


def is_stock_movement(movement_type) -> bool:
	from production_entry.production_planning.scheduler_api import normalize_movement_type

	return normalize_movement_type(movement_type) == MOVEMENT_STOCK


def planning_row_hidden_from_board(item) -> bool:
	"""True when row uses Stock movement and must not appear on production boards."""
	if not item:
		return False
	if not frappe.db.has_column("Planning Table", PLANNING_MOVEMENT_TYPE_FIELD):
		return False
	from production_entry.production_planning.scheduler_api import normalize_movement_type

	mt = normalize_movement_type(item.get(PLANNING_MOVEMENT_TYPE_FIELD) or "")
	return is_stock_movement(mt)


def should_skip_movement_restamp(row_name: str, doctype: str = "Planning Table") -> bool:
	if not row_name:
		return False
	if frappe.db.has_column(doctype, "custom_stock_locked"):
		if cint(frappe.db.get_value(doctype, row_name, "custom_stock_locked") or 0):
			return True
	if frappe.db.has_column(doctype, PLANNING_MOVEMENT_TYPE_FIELD):
		mt = frappe.db.get_value(doctype, row_name, PLANNING_MOVEMENT_TYPE_FIELD)
		if is_stock_movement(mt):
			return True
	return False


def _soi_key(row) -> str:
	return _cstr(row.get("sales_order_item") or row.get("so_item"))


def _is_oekotex_nonwoven(row) -> bool:
	blob = " ".join(
		[
			_cstr(row.get("item_name")),
			_cstr(row.get("item_code")),
			_cstr(row.get("quality")),
		]
	).upper().replace("-", "").replace(" ", "")
	return "OEKOTEX" in blob


def _stock_check_excluded(row) -> bool:
	ic = _cstr(row.get("item_code"))
	if not ic:
		return True
	if _is_oekotex_nonwoven(row):
		return True
	return False


def _stock_check_process(row) -> str:
	ic = _cstr(row.get("item_code"))
	return _cstr(_item_process_prefix(ic) or _bom_item_process_code(ic))


def _stock_check_row_allowed(row) -> bool:
	if _stock_check_excluded(row):
		return False
	ic = _cstr(row.get("item_code"))
	if _is_printed_bopp_item_code(ic) or ic.upper().startswith("PB"):
		return True
	return _stock_check_process(row) in STOCK_CHECK_PROCESSES


def _planning_sheet_has_bag_fg(planning_sheet_name: str) -> bool:
	rows = frappe.get_all(
		"Planning Table",
		filters={"parent": planning_sheet_name},
		fields=["item_code"],
		limit_page_length=0,
	) or []
	for r in rows:
		if _item_process_prefix(r.get("item_code")) in ALL_BAG_FG_PROCESS_CODES:
			return True
	return False


def _is_despatch_fg_row(row, so_fg_by_soi) -> bool:
	ic = _cstr(row.get("item_code"))
	soik = _soi_key(row)
	if not ic or not soik:
		return False
	so_it = so_fg_by_soi.get(soik)
	if not so_it:
		return False
	so_ic = _cstr(getattr(so_it, "item_code", None) or (so_it.get("item_code") if isinstance(so_it, dict) else ""))
	return bool(so_ic and (ic == so_ic or _same_fg_design_family(ic, so_ic)))


def _load_planning_table_rows(planning_sheet_name: str) -> list[dict]:
	fields = ["name", "item_code", "item_name", "qty", "uom", "idx", "parent"]
	for col in (
		"sales_order_item",
		"so_item",
		PLANNING_MOVEMENT_TYPE_FIELD,
		"custom_stock_locked",
		"custom_stock_batch_no",
		"custom_stock_warehouse",
		"custom_stock_company",
	):
		if frappe.db.has_column("Planning Table", col):
			fields.append(col)
	return frappe.get_all(
		"Planning Table",
		filters={"parent": planning_sheet_name},
		fields=fields,
		order_by="idx asc",
		limit_page_length=0,
	) or []


def _warehouse_company_map() -> dict[str, str]:
	out = {}
	for r in frappe.get_all("Warehouse", fields=["name", "company"], limit_page_length=0) or []:
		out[_cstr(r.name)] = _cstr(r.company)
	return out


def query_batches_all_warehouses(item_code: str) -> list[dict]:
	"""Batch stock across all warehouses with company names."""
	item_code = _cstr(item_code)
	if not item_code:
		return []
	wh_company = _warehouse_company_map()
	acc: dict[tuple, float] = {}

	for r in frappe.db.sql(
		"""
		SELECT batch_no, warehouse, SUM(actual_qty) AS qty
		FROM `tabStock Ledger Entry`
		WHERE IFNULL(is_cancelled, 0) = 0
		  AND IFNULL(item_code, '') = %s
		  AND IFNULL(batch_no, '') != ''
		GROUP BY batch_no, warehouse
		HAVING SUM(actual_qty) > 0
		""",
		(item_code,),
		as_dict=True,
	):
		bn = _cstr(r.get("batch_no"))
		wh = _cstr(r.get("warehouse"))
		q = flt(r.get("qty") or 0)
		if bn and wh and q > 0:
			key = (bn, wh)
			acc[key] = acc.get(key, 0.0) + q

	if frappe.db.has_column("Stock Ledger Entry", "serial_and_batch_bundle"):
		try:
			if frappe.db.exists("DocType", "Serial and Batch Entry"):
				sb_meta = frappe.get_meta("Serial and Batch Entry")
				batch_field = next(
					(fn for fn in ("batch_no", "batch", "batch_id") if sb_meta.has_field(fn)),
					"",
				)
				qty_field = next((fn for fn in ("qty", "quantity") if sb_meta.has_field(fn)), "")
				if batch_field and qty_field:
					rows = frappe.db.sql(
						f"""
						SELECT
							sbe.`{batch_field}` AS batch_no,
							sle.warehouse,
							SUM(
								CASE
									WHEN IFNULL(sle.actual_qty, 0) < 0
										THEN -ABS(IFNULL(sbe.`{qty_field}`, 0))
									ELSE ABS(IFNULL(sbe.`{qty_field}`, 0))
								END
							) AS qty
						FROM `tabStock Ledger Entry` sle
						INNER JOIN `tabSerial and Batch Entry` sbe
							ON sbe.parent = sle.serial_and_batch_bundle
						WHERE IFNULL(sle.is_cancelled, 0) = 0
						  AND IFNULL(sle.item_code, '') = %s
						  AND IFNULL(sle.serial_and_batch_bundle, '') != ''
						  AND IFNULL(sbe.`{batch_field}`, '') != ''
						GROUP BY sbe.`{batch_field}`, sle.warehouse
						HAVING SUM(
							CASE
								WHEN IFNULL(sle.actual_qty, 0) < 0
									THEN -ABS(IFNULL(sbe.`{qty_field}`, 0))
								ELSE ABS(IFNULL(sbe.`{qty_field}`, 0))
							END
						) > 0
						""",
						(item_code,),
						as_dict=True,
					)
					for r in rows or []:
						bn = _cstr(r.get("batch_no"))
						wh = _cstr(r.get("warehouse"))
						q = flt(r.get("qty") or 0)
						if bn and wh and q > 0:
							key = (bn, wh)
							acc[key] = max(acc.get(key, 0.0), q)
		except Exception:
			pass

	# Length (Mtrs) from Batch.custom_meter — used to refresh Planned Items meter/roll.
	meter_by_batch = {}
	batch_names = sorted({bn for (bn, _wh) in acc.keys() if bn})
	if batch_names and frappe.db.has_column("Batch", "custom_meter"):
		for br in frappe.get_all(
			"Batch",
			filters={"name": ["in", batch_names]},
			fields=["name", "custom_meter"],
			limit_page_length=0,
		) or []:
			meter_by_batch[_cstr(br.get("name"))] = flt(br.get("custom_meter") or 0)

	out = []
	for (bn, wh), q in acc.items():
		co = wh_company.get(wh) or ""
		out.append(
			{
				"batch_no": bn,
				"warehouse": wh,
				"company": co,
				"company_name": frappe.db.get_value("Company", co, "company_name") if co else co,
				"qty": flt(q, 3),
				"meter_per_roll": flt(meter_by_batch.get(bn) or 0),
				"custom_meter": flt(meter_by_batch.get(bn) or 0),
			}
		)
	out.sort(key=lambda x: flt(x.get("qty") or 0), reverse=True)
	return out


def _meters_from_selected_batches(batches: list[dict]) -> tuple[float, int]:
	"""Return (total_meters, roll_count) from selected stock batches."""
	picks = list(batches or [])
	n = len(picks)
	if n <= 0:
		return 0.0, 0
	total = 0.0
	for b in picks:
		m = flt(b.get("meter_per_roll") or b.get("custom_meter") or 0)
		if m <= 0:
			bn = _cstr(b.get("batch_no"))
			if bn and frappe.db.exists("Batch", bn) and frappe.db.has_column("Batch", "custom_meter"):
				m = flt(frappe.db.get_value("Batch", bn, "custom_meter") or 0)
		total += m
	return flt(total), n


def _pick_best_batch(batches: list[dict], required_qty: float) -> dict | None:
	covering = _pick_covering_batches(batches, required_qty)
	return covering[0] if len(covering) == 1 else None


def _pick_covering_batches(batches: list[dict], required_qty: float) -> list[dict]:
	"""Largest rolls first, until the selected quantity covers the requirement."""
	need = flt(required_qty)
	if need <= 0 or not batches:
		return []
	picked = []
	total = 0.0
	for b in batches:
		if total + 1e-9 >= need:
			break
		picked.append(b)
		total += flt(b.get("qty") or 0)
	if total + 1e-9 < need:
		return []
	return picked


def _resolve_selected_batches(selection, batches: list[dict]) -> list[dict]:
	sel = selection or {}
	raw = sel.get("batches")
	if raw is None and sel.get("batch_no"):
		raw = [sel]
	if isinstance(raw, str):
		try:
			raw = json.loads(raw or "[]")
		except Exception:
			raw = []
	if not isinstance(raw, list):
		return []
	found = []
	used = set()
	for choice in raw:
		if not isinstance(choice, dict):
			continue
		bn = _cstr(choice.get("batch_no"))
		wh = _cstr(choice.get("warehouse"))
		if not bn or not wh:
			continue
		for b in batches:
			key = (_cstr(b.get("batch_no")), _cstr(b.get("warehouse")))
			if key in used:
				continue
			if key == (bn, wh):
				found.append(b)
				used.add(key)
				break
	return found


def _stock_batches_text(batches: list[dict]) -> str:
	lines = []
	for b in batches or []:
		lines.append(
			"{0} | {1} | {2} | {3}".format(
				_cstr(b.get("batch_no")),
				flt(b.get("qty") or 0, 3),
				_cstr(b.get("warehouse")),
				_cstr(b.get("company_name") or b.get("company")),
			)
		)
	return "\n".join(lines)


def _ensure_stock_batches_field():
	"""Store every selected roll. The batch Link field can hold only one."""
	if frappe.db.has_column("Planning Table", "custom_stock_batches") and frappe.db.has_column(
		"Planning sheet Item", "custom_stock_batches"
	):
		return
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields(
		{
			dt: [
				{
					"fieldname": "custom_stock_batches",
					"label": "Stock Rolls",
					"fieldtype": "Small Text",
					"insert_after": "custom_stock_company",
					"read_only": 1,
					"in_list_view": 0,
				}
			]
			for dt in ("Planning Table", "Planning sheet Item")
		},
		ignore_validate=True,
		update=True,
	)
	frappe.clear_cache(doctype="Planning Table")
	frappe.clear_cache(doctype="Planning sheet Item")


def _board_label_for_process(proc: str) -> str:
	proc = _cstr(proc)
	mapping = {
		"100": _("Fabric board"),
		"103": _("Slitting board"),
		"104": _("Lamination board"),
		"105": _("Printing board"),
		"106": _("Printing board"),
		"107": _("Lamination board"),
		"102": _("Rewinding board"),
	}
	if proc in ALL_BAG_FG_PROCESS_CODES:
		return _("Box Bag / W-D-CUT board")
	return mapping.get(proc, _("Production board"))


def _build_stock_row_context(row, so_fg_by_soi, so_line_order, parent_first=False) -> dict | None:
	if not _stock_check_row_allowed(row):
		return None
	ic = _cstr(row.get("item_code"))
	if not ic:
		return None
	proc = _stock_check_process(row)
	required = flt(row.get("qty") or 0)
	batches = query_batches_all_warehouses(ic)
	total_avail = flt(sum(flt(b.get("qty") or 0) for b in batches), 3)
	sufficient = total_avail + 1e-9 >= required if required > 0 else False
	covering = _pick_covering_batches(batches, required)
	best = covering[0] if covering else None
	return {
		"planning_table_row": row.get("name"),
		"item_code": ic,
		"item_name": _cstr(row.get("item_name")),
		"process": proc,
		"sales_order_item": _soi_key(row),
		"required_qty": flt(required, 3),
		"uom": _cstr(row.get("uom")),
		"available_qty": total_avail,
		"sufficient": sufficient,
		"movement_type": _cstr(row.get(PLANNING_MOVEMENT_TYPE_FIELD)),
		"stock_locked": cint(row.get("custom_stock_locked") or 0),
		"batches": batches,
		"proposed_batch": best,
		"proposed_batches": covering,
		"sort_key": _planning_row_sort_key(row, so_line_order, parent_first, so_fg_by_soi),
		"production_rank": _production_sort_rank(ic),
	}


def _group_rows_by_soi(rows_ctx: list[dict]) -> list[dict]:
	groups: dict[str, list] = {}
	for r in rows_ctx:
		k = _cstr(r.get("sales_order_item")) or "__none__"
		groups.setdefault(k, []).append(r)
	out = []
	for soi, lines in groups.items():
		lines.sort(key=lambda x: x.get("sort_key") or (99999, 999, 0, ""))
		out.append({"sales_order_item": soi, "lines": lines})
	return out


@frappe.whitelist()
def get_planning_sheet_stock_check_context(planning_sheet_name: str | None = None):
	planning_sheet_name = _cstr(planning_sheet_name)
	if not planning_sheet_name or not frappe.db.exists("Planning sheet", planning_sheet_name):
		frappe.throw(_("Planning Sheet not found."), title=_("Stock Check"))
	if not any(_stock_check_row_allowed(row) for row in _load_planning_table_rows(planning_sheet_name)):
		frappe.throw(
			_("This Planning Sheet has no rows that can be covered from stock."),
			title=_("Stock Check"),
		)
	so_name = frappe.db.get_value("Planning sheet", planning_sheet_name, "sales_order")
	so_line_order, so_fg_by_soi = _so_line_order_and_fg_map(so_name)
	from production_entry.production_planning.scheduler_api import _planning_sheet_uses_parent_first_sort

	parent_first = _planning_sheet_uses_parent_first_sort(planning_sheet_name)
	rows = _load_planning_table_rows(planning_sheet_name)
	ctx_rows = []
	for row in rows:
		built = _build_stock_row_context(row, so_fg_by_soi, so_line_order, parent_first)
		if built:
			ctx_rows.append(built)
	mode = _cstr(frappe.db.get_value("Planning sheet", planning_sheet_name, "custom_stock_check_mode") or "Manual")
	if mode not in ("Manual", "Auto"):
		mode = "Manual"
	return {
		"planning_sheet": planning_sheet_name,
		"stock_check_mode": mode,
		"groups": _group_rows_by_soi(ctx_rows),
		"eligible_count": len(ctx_rows),
		"sufficient_count": sum(1 for r in ctx_rows if r.get("sufficient")),
	}


def _parse_selections(selections_json):
	if isinstance(selections_json, str):
		selections_json = json.loads(selections_json or "[]")
	if not isinstance(selections_json, list):
		frappe.throw(_("Invalid selections payload."))
	return selections_json


def _row_map(planning_sheet_name: str) -> dict[str, dict]:
	return {r["name"]: r for r in _load_planning_table_rows(planning_sheet_name)}


def _cascade_descendant_row_names(parent_row: dict, all_rows: list[dict]) -> list[str]:
	"""Downstream BOM rows on same SO line (lower production rank = fabric-first chain)."""
	parent_soi = _soi_key(parent_row)
	parent_rank = _production_sort_rank(parent_row.get("item_code"))
	out = []
	for r in all_rows:
		if _soi_key(r) != parent_soi:
			continue
		if _cstr(r.get("name")) == _cstr(parent_row.get("name")):
			continue
		if _production_sort_rank(r.get("item_code")) >= parent_rank:
			continue
		if not _stock_check_row_allowed(r):
			continue
		out.append(r.get("name"))
	return out


def _preview_one_selection(row, all_rows, selection=None) -> dict:
	sel = selection or {}
	required = flt(row.get("qty") or 0)
	batches = query_batches_all_warehouses(_cstr(row.get("item_code")))
	picks = _resolve_selected_batches(sel, batches)
	selected_qty = flt(sum(flt(b.get("qty") or 0) for b in picks), 3)
	pick = picks[0] if picks else None
	can_apply = bool(picks)
	proc = _item_process_prefix(row.get("item_code"))
	cascade = []
	for cn in _cascade_descendant_row_names(row, all_rows):
		cr = next((x for x in all_rows if x.get("name") == cn), None)
		if not cr:
			continue
		cproc = _item_process_prefix(cr.get("item_code"))
		cascade.append(
			{
				"planning_table_row": cn,
				"item_code": _cstr(cr.get("item_code")),
				"process": cproc,
				"cascade_reason": _("Hidden from {0} because parent {1} is covered by stock").format(
					_board_label_for_process(cproc),
					proc or "—",
				),
			}
		)
	return {
		"planning_table_row": row.get("name"),
		"item_code": _cstr(row.get("item_code")),
		"item_name": _cstr(row.get("item_name")),
		"process": proc,
		"required_qty": flt(required, 3),
		"uom": _cstr(row.get("uom")),
		"can_apply": can_apply,
		"selected_qty": selected_qty,
		"proposed_batch": pick,
		"proposed_batches": picks,
		"batches": batches,
		"cascade": cascade,
	}


@frappe.whitelist()
def preview_planning_sheet_stock_apply(
	planning_sheet_name: str | None = None,
	selections_json=None,
	mode: str = "manual",
):
	planning_sheet_name = _cstr(planning_sheet_name)
	if not planning_sheet_name:
		frappe.throw(_("Planning Sheet is required."))
	all_rows = _load_planning_table_rows(planning_sheet_name)
	by_name = _row_map(planning_sheet_name)
	mode = _cstr(mode).lower() or "manual"
	preview_lines = []

	if mode == "auto":
		so_name = frappe.db.get_value("Planning sheet", planning_sheet_name, "sales_order")
		so_line_order, so_fg_by_soi = _so_line_order_and_fg_map(so_name)
		from production_entry.production_planning.scheduler_api import _planning_sheet_uses_parent_first_sort

		parent_first = _planning_sheet_uses_parent_first_sort(planning_sheet_name)
		for row in all_rows:
			built = _build_stock_row_context(row, so_fg_by_soi, so_line_order, parent_first)
			if built and built.get("sufficient"):
				preview_lines.append(
					_preview_one_selection(row, all_rows, {"batches": built.get("proposed_batches") or []})
				)
	else:
		for sel in _parse_selections(selections_json):
			rn = _cstr(sel.get("planning_table_row") or sel.get("name"))
			row = by_name.get(rn)
			if not row:
				continue
			preview_lines.append(_preview_one_selection(row, all_rows, sel))

	seen_cascade = set()
	cascade_all = []
	for pl in preview_lines:
		for c in pl.get("cascade") or []:
			cn = _cstr(c.get("planning_table_row"))
			if cn and cn not in seen_cascade:
				seen_cascade.add(cn)
				cascade_all.append(c)

	return {
		"planning_sheet": planning_sheet_name,
		"mode": mode,
		"preview_lines": preview_lines,
		"cascade_lines": cascade_all,
		"can_apply_any": any(pl.get("can_apply") for pl in preview_lines),
	}


def _mirror_stock_to_psi(planning_sheet_name: str, pt_row: dict, values: dict):
	if not frappe.db.table_exists("Planning sheet Item"):
		return
	soi = _soi_key(pt_row)
	ic = _cstr(pt_row.get("item_code"))
	filters = {"parent": planning_sheet_name, "item_code": ic}
	if frappe.db.has_column("Planning sheet Item", "sales_order_item") and soi:
		filters["sales_order_item"] = soi
	elif frappe.db.has_column("Planning sheet Item", "so_item") and soi:
		filters["so_item"] = soi
	names = frappe.get_all("Planning sheet Item", filters=filters, pluck="name", limit=1)
	if not names:
		return
	frappe.db.set_value("Planning sheet Item", names[0], values, update_modified=False)


def _meter_values_from_batches(batches: list[dict]) -> dict:
	"""Build meter / meter_per_roll / no_of_rolls from selected Batch.custom_meter values."""
	out = {}
	total_m, n_rolls = _meters_from_selected_batches(batches)
	if n_rolls <= 0:
		return out
	if frappe.db.has_column("Planning Table", "no_of_rolls"):
		out["no_of_rolls"] = n_rolls
	if total_m > 0:
		if frappe.db.has_column("Planning Table", "meter"):
			out["meter"] = cint(round(total_m)) if abs(total_m - round(total_m)) < 1e-6 else flt(total_m)
		if frappe.db.has_column("Planning Table", "meter_per_roll"):
			avg_m = flt(total_m) / float(n_rolls)
			out["meter_per_roll"] = (
				cint(round(avg_m)) if abs(avg_m - round(avg_m)) < 1e-6 else flt(avg_m)
			)
	return out


def _apply_stock_to_row(planning_sheet_name: str, pt_name: str, batch_info: dict, cascade: bool = False, batches=None):
	if cascade:
		# Cascade only locks movement=Stock (hide from board). Do NOT copy another
		# item's batch meters/rolls onto this row — each stocked item uses its own picks.
		batch_info = {}
		batches = []
	batches = list(batches or ([] if not batch_info else [batch_info]))
	first = batches[0] if batches else (batch_info or {})
	values = {
		PLANNING_MOVEMENT_TYPE_FIELD: MOVEMENT_STOCK,
		"custom_stock_locked": 1,
		"custom_stock_batch_no": _cstr(first.get("batch_no")),
		"custom_stock_warehouse": _cstr(first.get("warehouse")),
		"custom_stock_company": _cstr(first.get("company")),
	}
	if frappe.db.has_column("Planning Table", "custom_stock_batches"):
		values["custom_stock_batches"] = _stock_batches_text(batches)
	if not cascade and batches:
		selected_qty = flt(sum(flt(b.get("qty") or 0) for b in batches), 3)
		if selected_qty > 0:
			values["qty"] = selected_qty
		# Refresh Length / Length-per-roll / No of Rolls from THIS row's selected batches.
		meter_vals = _meter_values_from_batches(batches)
		if meter_vals:
			values.update(meter_vals)
	frappe.db.set_value("Planning Table", pt_name, values, update_modified=False)
	row = frappe.db.get_value(
		"Planning Table",
		pt_name,
		["item_code", "sales_order_item", "so_item"],
		as_dict=True,
	)
	if row:
		_mirror_stock_to_psi(planning_sheet_name, row, values)


@frappe.whitelist()
def apply_planning_sheet_stock_selections(
	planning_sheet_name: str | None = None,
	selections_json=None,
	confirmed=0,
):
	if not cint(confirmed):
		frappe.throw(_("Confirm stock assignment before applying."), title=_("Confirmation required"))
	planning_sheet_name = _cstr(planning_sheet_name)
	if not planning_sheet_name:
		frappe.throw(_("Planning Sheet is required."))
	_ensure_stock_batches_field()
	preview = preview_planning_sheet_stock_apply(planning_sheet_name, selections_json, mode="manual")
	applied = []
	for pl in preview.get("preview_lines") or []:
		if not pl.get("can_apply"):
			continue
		picks = pl.get("proposed_batches") or []
		pick = picks[0] if picks else (pl.get("proposed_batch") or {})
		pt_name = _cstr(pl.get("planning_table_row"))
		_apply_stock_to_row(planning_sheet_name, pt_name, pick, batches=picks)
		applied.append(pt_name)
		for c in pl.get("cascade") or []:
			cn = _cstr(c.get("planning_table_row"))
			if cn and cn not in applied:
				_apply_stock_to_row(planning_sheet_name, cn, pick, cascade=True, batches=picks)
				applied.append(cn)
	frappe.db.commit()
	return {"status": "ok", "applied_rows": applied, "count": len(applied)}


@frappe.whitelist()
def apply_planning_sheet_stock_auto(planning_sheet_name: str | None = None, confirmed=0):
	if not cint(confirmed):
		frappe.throw(_("Confirm stock assignment before applying."), title=_("Confirmation required"))
	planning_sheet_name = _cstr(planning_sheet_name)
	_ensure_stock_batches_field()
	preview = preview_planning_sheet_stock_apply(planning_sheet_name, selections_json="[]", mode="auto")
	applied = []
	for pl in preview.get("preview_lines") or []:
		if not pl.get("can_apply"):
			continue
		picks = pl.get("proposed_batches") or []
		pick = picks[0] if picks else (pl.get("proposed_batch") or {})
		pt_name = _cstr(pl.get("planning_table_row"))
		_apply_stock_to_row(planning_sheet_name, pt_name, pick, batches=picks)
		applied.append(pt_name)
		for c in pl.get("cascade") or []:
			cn = _cstr(c.get("planning_table_row"))
			if cn and cn not in applied:
				_apply_stock_to_row(planning_sheet_name, cn, pick, cascade=True, batches=picks)
				applied.append(cn)
	frappe.db.commit()
	return {"status": "ok", "applied_rows": applied, "count": len(applied)}


@frappe.whitelist()
def clear_planning_sheet_stock(planning_sheet_name: str | None = None, planning_table_rows_json=None, confirmed=0):
	if not cint(confirmed):
		frappe.throw(_("Confirm before clearing Stock movement."), title=_("Confirmation required"))
	planning_sheet_name = _cstr(planning_sheet_name)
	row_names = _parse_selections(planning_table_rows_json)
	if not row_names:
		rows = _load_planning_table_rows(planning_sheet_name)
		row_names = [
			{"planning_table_row": r.get("name")}
			for r in rows
			if is_stock_movement(r.get(PLANNING_MOVEMENT_TYPE_FIELD))
		]
	so_name = frappe.db.get_value("Planning sheet", planning_sheet_name, "sales_order")
	_, so_fg_by_soi = _so_line_order_and_fg_map(so_name)
	cleared = []
	for sel in row_names:
		rn = _cstr(sel.get("planning_table_row") or sel.get("name"))
		if not rn:
			continue
		row = frappe.db.get_value("Planning Table", rn, ["item_code", "sales_order_item", "so_item"], as_dict=True)
		if not row:
			continue
		mt = MOVEMENT_DESPATCH if _is_despatch_fg_row(row, so_fg_by_soi) else MOVEMENT_TRANSFER
		values = {
			PLANNING_MOVEMENT_TYPE_FIELD: mt,
			"custom_stock_locked": 0,
			"custom_stock_batch_no": "",
			"custom_stock_warehouse": "",
			"custom_stock_company": "",
		}
		if frappe.db.has_column("Planning Table", "custom_stock_batches"):
			values["custom_stock_batches"] = ""
		frappe.db.set_value("Planning Table", rn, values, update_modified=False)
		_mirror_stock_to_psi(planning_sheet_name, row, values)
		cleared.append(rn)
	frappe.db.commit()
	return {"status": "ok", "cleared_rows": cleared, "count": len(cleared)}


def revert_unconfirmed_stock_on_planning_sheet(doc):
	"""Stock movement may only be set via Check Stock (custom_stock_locked=1)."""
	if not doc:
		return
	so_name = _cstr(doc.get("sales_order"))
	_, so_fg_by_soi = _so_line_order_and_fg_map(so_name)
	reverted = []

	def _check_row(row, table_label):
		if not row:
			return
		mt = row.get(PLANNING_MOVEMENT_TYPE_FIELD)
		if not is_stock_movement(mt):
			return
		if cint(row.get("custom_stock_locked") or 0):
			return
		row[PLANNING_MOVEMENT_TYPE_FIELD] = (
			MOVEMENT_DESPATCH if _is_despatch_fg_row(row, so_fg_by_soi) else MOVEMENT_TRANSFER
		)
		row["custom_stock_locked"] = 0
		row["custom_stock_batch_no"] = ""
		row["custom_stock_warehouse"] = ""
		row["custom_stock_company"] = ""
		if "custom_stock_batches" in row:
			row["custom_stock_batches"] = ""
		reverted.append(_cstr(row.get("item_code")) or table_label)

	for row in doc.get("items") or []:
		_check_row(row, "items")
	for row in doc.get("planned_items") or []:
		_check_row(row, "planned_items")

	if reverted:
		frappe.msgprint(
			_("Movement Type Stock was removed on {0} — use Actions → Check Stock to confirm stock before applying.").format(
				", ".join(reverted[:8]) + ("…" if len(reverted) > 8 else "")
			),
			title=_("Stock confirmation required"),
			indicator="orange",
		)
