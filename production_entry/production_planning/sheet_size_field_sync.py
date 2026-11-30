# -*- coding: utf-8 -*-
"""Copy Quotation Item sheet-size + process + article fields → Sales Order / Planning / PP Assembly.

Canonical Quotation Item fields:
  custom_size_in_inch, custom_size_in_mm, custom_no_of_sheets_pcs, custom_grams_per_sheet_kgs,
  custom_process, custom_purchase_no, custom_purchase_quality_name
"""

from __future__ import annotations

import frappe
from frappe.utils import flt

SIZE_INCH = "custom_size_in_inch"
SIZE_MM = "custom_size_in_mm"
SHEETS_PCS = "custom_no_of_sheets_pcs"
GRAMS = "custom_grams_per_sheet_kgs"
PLAN_SHEETS = "custom_no_of_sheets"
PROCESS = "custom_process"
PURCHASE_NO = "custom_purchase_no"
PURCHASE_QUALITY = "custom_purchase_quality_name"

CANONICAL = (SIZE_INCH, SIZE_MM, SHEETS_PCS, GRAMS, PROCESS, PURCHASE_NO, PURCHASE_QUALITY)


def _cstr(v) -> str:
	return (str(v).strip() if v is not None else "") or ""


def _has(dt: str, fn: str) -> bool:
	try:
		return bool(frappe.db.has_column(dt, fn))
	except Exception:
		return False


def read_quotation_item_sheet_fields(quotation_item: str | None) -> dict:
	"""Return non-empty sheet-size values from a Quotation Item row."""
	qi = _cstr(quotation_item)
	if not qi or not frappe.db.exists("Quotation Item", qi):
		return {}
	cols = [c for c in CANONICAL if _has("Quotation Item", c)]
	if not cols:
		return {}
	row = frappe.db.get_value("Quotation Item", qi, cols, as_dict=True) or {}
	out = {}
	for c in cols:
		val = row.get(c)
		if c == GRAMS:
			if flt(val) != 0:
				out[c] = flt(val)
		else:
			s = _cstr(val)
			if s and s != "0":
				out[c] = s
	return out


def read_sales_order_item_sheet_fields(so_item_name: str | None) -> dict:
	"""Read sheet-size fields from Sales Order Item (after QI→SO sync)."""
	soi = _cstr(so_item_name)
	if not soi or not frappe.db.exists("Sales Order Item", soi):
		return {}
	cols = [c for c in CANONICAL if _has("Sales Order Item", c)]
	if not cols:
		return {}
	row = frappe.db.get_value("Sales Order Item", soi, cols, as_dict=True) or {}
	out = {}
	for c in cols:
		val = row.get(c)
		if c == GRAMS:
			if flt(val) != 0:
				out[c] = flt(val)
		else:
			s = _cstr(val)
			if s and s != "0":
				out[c] = s
	# Fallback: pull from linked Quotation Item when SOI empty
	qi = _cstr(frappe.db.get_value("Sales Order Item", soi, "quotation_item"))
	if qi:
		qi_vals = read_quotation_item_sheet_fields(qi)
		for k, v in qi_vals.items():
			if k not in out:
				out[k] = v
	return out


def apply_sheet_fields_to_row(target, values: dict, target_doctype: str | None = None) -> None:
	"""Set sheet-size attributes on a doc/row dict if the target supports them."""
	if not values:
		return
	dt = target_doctype
	if not dt and hasattr(target, "doctype"):
		dt = target.doctype
	is_dict = isinstance(target, dict)

	def _set(fn, val):
		if dt and not _has(dt, fn):
			return
		if is_dict:
			target[fn] = val
		else:
			setattr(target, fn, val)

	if SIZE_INCH in values:
		_set(SIZE_INCH, values[SIZE_INCH])
	if SIZE_MM in values:
		_set(SIZE_MM, values[SIZE_MM])
	if SHEETS_PCS in values:
		_set(SHEETS_PCS, values[SHEETS_PCS])
		# Planning Table legacy sheets field
		_set(PLAN_SHEETS, values[SHEETS_PCS])
	if GRAMS in values:
		_set(GRAMS, values[GRAMS])
	if PROCESS in values:
		_set(PROCESS, values[PROCESS])
	if PURCHASE_NO in values:
		_set(PURCHASE_NO, values[PURCHASE_NO])
	if PURCHASE_QUALITY in values:
		_set(PURCHASE_QUALITY, values[PURCHASE_QUALITY])


def sync_sales_order_items_from_quotation(doc) -> int:
	"""Copy Quotation Item sheet/article fields onto Sales Order Item rows (in-memory)."""
	updated = 0
	for item in doc.get("items") or []:
		qi = _cstr(getattr(item, "quotation_item", None))
		if not qi:
			continue
		vals = read_quotation_item_sheet_fields(qi)
		if not vals:
			continue
		changed = False
		for fn, val in vals.items():
			if not _has("Sales Order Item", fn):
				continue
			cur = getattr(item, fn, None)
			if fn == GRAMS:
				if flt(cur) == 0 and flt(val) != 0:
					setattr(item, fn, flt(val))
					changed = True
			else:
				if not _cstr(cur) or _cstr(cur) == "0":
					setattr(item, fn, val)
					changed = True
		if changed:
			updated += 1
	return updated


def backfill_sales_order_article_fields_from_quotation(sales_order: str | None = None) -> dict:
	"""DB backfill Article No/Name on SO Items from linked Quotation Item (all or one SO)."""
	if not _has("Sales Order Item", PURCHASE_NO) and not _has("Sales Order Item", PURCHASE_QUALITY):
		return {"ok": False, "updated": 0, "message": "SOI article fields missing"}
	conds = [
		"ifnull(soi.quotation_item, '') != ''",
	]
	params: list = []
	so = _cstr(sales_order)
	if so:
		conds.append("soi.parent = %s")
		params.append(so)
	# Only rows still empty on either article field
	empty_bits = []
	if _has("Sales Order Item", PURCHASE_NO):
		empty_bits.append(f"ifnull(soi.{PURCHASE_NO}, '') = ''")
	if _has("Sales Order Item", PURCHASE_QUALITY):
		empty_bits.append(f"ifnull(soi.{PURCHASE_QUALITY}, '') = ''")
	if empty_bits:
		conds.append("(" + " or ".join(empty_bits) + ")")
	rows = frappe.db.sql(
		f"""
		select soi.name as soi, soi.quotation_item as qi,
		       soi.{PURCHASE_NO} as soi_no, soi.{PURCHASE_QUALITY} as soi_qn
		from `tabSales Order Item` soi
		where {" and ".join(conds)}
		""",
		tuple(params),
		as_dict=1,
	) or []
	updated = 0
	for r in rows:
		vals = read_quotation_item_sheet_fields(r.qi)
		updates = {}
		if _has("Sales Order Item", PURCHASE_NO) and not _cstr(r.soi_no) and vals.get(PURCHASE_NO):
			updates[PURCHASE_NO] = vals[PURCHASE_NO]
		if _has("Sales Order Item", PURCHASE_QUALITY) and not _cstr(r.soi_qn) and vals.get(PURCHASE_QUALITY):
			updates[PURCHASE_QUALITY] = vals[PURCHASE_QUALITY]
		if not updates:
			continue
		frappe.db.set_value("Sales Order Item", r.soi, updates, update_modified=False)
		updated += 1
	frappe.db.commit()
	return {"ok": True, "updated": updated, "scanned": len(rows)}


def planning_payload_from_so_item(so_item_name: str | None) -> dict:
	"""Dict suitable for Planning Table / Planning sheet Item row creation."""
	vals = read_sales_order_item_sheet_fields(so_item_name)
	out = {}
	apply_sheet_fields_to_row(out, vals, target_doctype=None)
	# Always mirror sheets into both names when present in values
	if SHEETS_PCS in vals:
		out[SHEETS_PCS] = vals[SHEETS_PCS]
		out[PLAN_SHEETS] = vals[SHEETS_PCS]
	if PROCESS in vals:
		out[PROCESS] = vals[PROCESS]
	return {k: v for k, v in out.items() if v is not None and v != ""}


def _apply_sales_order_dispatch_through_to_production_plan(doc) -> bool:
	"""Copy Sales Order.custom_dispatch_through onto Production Plan header."""
	if not doc or not _has("Production Plan", "custom_dispatch_through"):
		return False
	if not _has("Sales Order", "custom_dispatch_through"):
		return False
	so_name = ""
	for row in doc.get("po_items") or []:
		so_name = _cstr(getattr(row, "sales_order", None))
		if so_name:
			break
	if not so_name:
		so_name = _cstr(getattr(doc, "sales_order", None))
	if not so_name:
		return False
	val = _cstr(frappe.db.get_value("Sales Order", so_name, "custom_dispatch_through"))
	cur = _cstr(getattr(doc, "custom_dispatch_through", None))
	if cur == val:
		return False
	doc.custom_dispatch_through = val
	return True


def sync_production_plan_assembly_from_so(doc, method=None) -> int:
	"""Fill Production Plan po_items (Assembly Items) from SO Item / Quotation Item.

	Also mirrors Sales Order Dispatch through onto the Production Plan header.
	"""
	updated = 0
	if _apply_sales_order_dispatch_through_to_production_plan(doc):
		updated += 1
	for row in doc.get("po_items") or []:
		soi = _cstr(getattr(row, "sales_order_item", None))
		vals = read_sales_order_item_sheet_fields(soi) if soi else {}
		if not vals:
			continue
		before = updated
		for fn, val in vals.items():
			if not _has("Production Plan Item", fn):
				continue
			cur = getattr(row, fn, None)
			if fn == GRAMS:
				if flt(cur) == 0 and flt(val) != 0:
					setattr(row, fn, flt(val))
					updated += 1
			else:
				if not _cstr(cur) or _cstr(cur) == "0":
					setattr(row, fn, val)
					updated += 1
		if updated > before:
			pass
	return updated


def backfill_sales_orders_from_quotation(limit: int = 500) -> int:
	"""One-shot: copy QI sheet fields onto linked SO Items where SOI is empty."""
	n = 0
	rows = frappe.db.sql(
		"""
		select soi.name as soi, soi.quotation_item as qi
		from `tabSales Order Item` soi
		inner join `tabSales Order` so on so.name = soi.parent
		where ifnull(soi.quotation_item, '') != ''
		  and so.docstatus < 2
		order by soi.modified desc
		limit %s
		""",
		(cint_limit(limit),),
		as_dict=True,
	)
	for r in rows or []:
		vals = read_quotation_item_sheet_fields(r.qi)
		if not vals:
			continue
		updates = {}
		for fn, val in vals.items():
			if not _has("Sales Order Item", fn):
				continue
			cur = frappe.db.get_value("Sales Order Item", r.soi, fn)
			if fn == GRAMS:
				if flt(cur) == 0 and flt(val) != 0:
					updates[fn] = flt(val)
			else:
				if not _cstr(cur) or _cstr(cur) == "0":
					updates[fn] = val
		if updates:
			for fn, val in updates.items():
				frappe.db.set_value("Sales Order Item", r.soi, fn, val, update_modified=False)
			n += 1
	if n:
		frappe.db.commit()
	return n


def cint_limit(v):
	try:
		return max(1, min(int(v or 500), 5000))
	except Exception:
		return 500
