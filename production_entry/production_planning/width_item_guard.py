# -*- coding: utf-8 -*-
"""Hard gates for roll cut width ↔ FG item_code width (SPR + Delivery Note).

Prevents the recurring Despatch / DN "item mismatch" when combo-shaft cuts keep the
parent FG item (e.g. 16\" cut stamped as 23\" item).
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint, flt


def _cstr(v) -> str:
	return "" if v is None else str(v).strip()


def _parse_item_width(item_code: str) -> float:
	from production_entry.production_planning.doctype.shaft_production_run.shaft_production_run import (
		parse_item_code,
	)

	_g, w = parse_item_code(_cstr(item_code))
	return flt(w)


def _widths_disagree(cut_w: float, item_w: float, tol: float = 0.75) -> bool:
	cut_w = flt(cut_w)
	item_w = flt(item_w)
	if cut_w <= 0 or item_w <= 0:
		return False
	# Tiny corrupt widths are ignored only when item is a real fabric width.
	if cut_w < 5 and item_w >= 20:
		return False
	return abs(item_w - cut_w) > tol


def collect_spr_width_item_mismatches(spr_name: str | None = None, only_submitted: int = 0) -> list[dict]:
	"""Return SPR item rows where width_inch disagrees with item_code width."""
	from production_entry.production_planning.doctype.shaft_production_run.shaft_production_run import (
		parse_item_code,
	)

	rows = frappe.db.sql(
		"""
		select
			spi.name as row_name,
			spi.parent as spr_name,
			spi.idx,
			spi.item_code,
			spi.item_name,
			spi.width_inch,
			spi.batch_no,
			spi.gsm,
			spi.quality,
			spi.color,
			spr.docstatus as spr_docstatus
		from `tabShaft Production Run Item` spi
		inner join `tabShaft Production Run` spr on spr.name = spi.parent
		where ifnull(spi.item_code,'') != ''
		  and ifnull(spi.width_inch, 0) > 0
		  {spr_filter}
		  {ds_filter}
		order by spi.parent, spi.idx
		""".format(
			spr_filter=(" and spi.parent=%(spr)s" if spr_name else ""),
			ds_filter=(" and spr.docstatus=1" if cint(only_submitted) else ""),
		),
		{"spr": spr_name} if spr_name else {},
		as_dict=True,
	)
	bad = []
	for r in rows or []:
		ic = _cstr(r.get("item_code"))
		width = flt(r.get("width_inch") or 0)
		_g, item_w = parse_item_code(ic)
		if not _widths_disagree(width, item_w):
			continue
		bad.append(
			{
				"spr": r.get("spr_name"),
				"docstatus": cint(r.get("spr_docstatus") or 0),
				"idx": cint(r.get("idx") or 0),
				"row": r.get("row_name"),
				"batch_no": r.get("batch_no"),
				"item_code": ic,
				"item_name": r.get("item_name"),
				"width_inch": width,
				"item_width": flt(item_w),
				"gsm": r.get("gsm"),
				"quality": r.get("quality"),
				"color": r.get("color"),
				"delta": round(abs(flt(item_w) - width), 2),
			}
		)
	return bad


@frappe.whitelist()
def scan_spr_width_item_mismatches(spr_name=None, only_submitted=0):
	"""Desk/API: list current width↔item mismatches."""
	bad = collect_spr_width_item_mismatches(
		spr_name=_cstr(spr_name) or None,
		only_submitted=cint(only_submitted),
	)
	by_spr: dict[str, int] = {}
	for b in bad:
		by_spr[b["spr"]] = by_spr.get(b["spr"], 0) + 1
	return {
		"ok": True,
		"mismatch_rows": len(bad),
		"mismatch_sprs": len(by_spr),
		"by_spr": by_spr,
		"bad": bad[:500],
	}


@frappe.whitelist()
def sync_batch_item_names_from_item(spr_name=None, dry_run=0):
	"""Fix Batch.item_name / design fields that still show the old FG after item repoint."""
	dry_run = cint(dry_run)
	spr = _cstr(spr_name)
	if spr:
		rows = frappe.db.sql(
			"""
			select distinct b.name, b.item, b.item_name, i.item_name as true_item_name
			from `tabShaft Production Run Item` spi
			inner join tabBatch b on b.name = spi.batch_no
			inner join tabItem i on i.name = b.item
			where spi.parent=%s
			  and ifnull(b.item,'')!=''
			  and ifnull(b.item_name,'') != ifnull(i.item_name,'')
			""",
			spr,
			as_dict=True,
		)
	else:
		rows = frappe.db.sql(
			"""
			select b.name, b.item, b.item_name, i.item_name as true_item_name
			from tabBatch b
			inner join tabItem i on i.name = b.item
			where ifnull(b.item,'')!=''
			  and ifnull(b.item_name,'') != ifnull(i.item_name,'')
			  and ifnull(b.item_name,'') != ''
			limit 5000
			""",
			as_dict=True,
		)
	fixed = []
	for b in rows or []:
		true_name = _cstr(b.get("true_item_name") or "")
		updates = {"item_name": true_name}
		if " - " in true_name:
			code, name = true_name.split(" - ", 1)
			if frappe.db.has_column("Batch", "custom_design_code"):
				updates["custom_design_code"] = code.strip()
			if frappe.db.has_column("Batch", "custom_design_name"):
				updates["custom_design_name"] = name.strip()
		try:
			_ng, new_w = _parse_item_width(b.get("item"))
			if new_w > 0 and frappe.db.has_column("Batch", "custom_width"):
				# Only overwrite when Batch width clearly disagrees with item width.
				cur_w = flt(frappe.db.get_value("Batch", b.get("name"), "custom_width") or 0)
				if cur_w <= 0 or _widths_disagree(cur_w, new_w):
					# Keep cut width if SPR cut differs intentionally; prefer SPR width when present.
					spr_w = flt(
						frappe.db.get_value(
							"Shaft Production Run Item",
							{"batch_no": b.get("name")},
							"width_inch",
						)
						or 0
					)
					updates["custom_width"] = flt(spr_w or new_w)
		except Exception:
			pass
		if not dry_run:
			frappe.db.set_value("Batch", b.get("name"), updates, update_modified=False)
		fixed.append({"batch": b.get("name"), "item": b.get("item"), "item_name": true_name})
	if not dry_run and fixed:
		frappe.db.commit()
	return {"ok": True, "dry_run": dry_run, "fixed": len(fixed), "batches": fixed[:200]}


@frappe.whitelist()
def repair_all_spr_width_item_mismatches(dry_run=0, delivery_note=None):
	"""Heal every SPR with width↔item drift; optionally rebuild a draft DN."""
	from production_entry.production_planning.doctype.shaft_production_run.shaft_production_run import (
		repair_spr_roll_width_item_mismatch,
	)

	dry_run = cint(dry_run)
	dn = _cstr(delivery_note)
	bad = collect_spr_width_item_mismatches()
	sprs = sorted({b["spr"] for b in bad})
	results = []
	for sname in sprs:
		out = repair_spr_roll_width_item_mismatch(
			spr_name=sname,
			delivery_note=dn if dn and sname else None,
			dry_run=dry_run,
		)
		results.append(out)
	if not dry_run and dn and frappe.db.exists("Delivery Note", dn):
		results.append(
			repair_spr_roll_width_item_mismatch(spr_name=None, delivery_note=dn, dry_run=0)
		)
	if not dry_run:
		frappe.db.commit()
	left = collect_spr_width_item_mismatches()
	return {
		"ok": True,
		"dry_run": dry_run,
		"sprs": sprs,
		"fixed_sprs": len(sprs),
		"remaining_mismatches": len(left),
		"results": results,
	}


def assert_spr_doc_width_item_aligned(spr_doc, title: str | None = None):
	"""Throw if any real roll row still has cut width ≠ item width."""
	from production_entry.production_planning.doctype.shaft_production_run.shaft_production_run import (
		_spr_is_real_roll_item_row,
		_spr_row_width_item_mismatch,
	)

	bad = []
	for row in spr_doc.items or []:
		if not _spr_is_real_roll_item_row(row):
			continue
		mismatch = _spr_row_width_item_mismatch(row)
		if not mismatch:
			continue
		if not _widths_disagree(mismatch.get("width_inch"), mismatch.get("item_width")):
			continue
		bad.append(
			_("row {0}: width {1}\" vs item {2} ({3}\")").format(
				cint(getattr(row, "idx", 0) or 0),
				flt(mismatch["width_inch"]),
				mismatch["old_item"],
				flt(mismatch["item_width"]),
			)
		)
	if bad:
		frappe.throw(
			_(
				"Roll line width does not match item code width: {0}. "
				"Each combination cut must use its own FG item "
				"(e.g. 23\"+16\" cannot both use the 23\" item)."
			).format("; ".join(bad[:12])),
			title=title or _("Width / item mismatch"),
		)


def _batch_item_for(batch_no: str) -> str:
	bn = _cstr(batch_no)
	if not bn:
		return ""
	if frappe.db.exists("Batch", bn):
		return _cstr(frappe.db.get_value("Batch", bn, "item") or "")
	found = frappe.get_all("Batch", filters={"batch_id": bn}, pluck="item", limit_page_length=1) or []
	return _cstr(found[0] if found else "")


def _dn_roll_batches(dn_item) -> list[str]:
	"""Batch numbers attached to one Delivery Note item (JSON + serial/batch bundle)."""
	import json as _json

	out = []
	raw = _cstr(getattr(dn_item, "custom_despatch_rolls_json", None) or "")
	if raw:
		try:
			arr = _json.loads(raw)
			if isinstance(arr, list):
				for r in arr:
					bn = _cstr((r or {}).get("batch_no") or "")
					if bn:
						out.append(bn)
		except Exception:
			pass
	bundle = _cstr(getattr(dn_item, "serial_and_batch_bundle", None) or "")
	if bundle and frappe.db.exists("DocType", "Serial and Batch Entry"):
		for e in (
			frappe.get_all(
				"Serial and Batch Entry",
				filters={"parent": bundle},
				pluck="batch_no",
				limit_page_length=500,
			)
			or []
		):
			if _cstr(e):
				out.append(_cstr(e))
	bn = _cstr(getattr(dn_item, "batch_no", None) or "")
	if bn:
		out.append(bn)
	# unique preserve order
	seen = set()
	uniq = []
	for b in out:
		if b not in seen:
			seen.add(b)
			uniq.append(b)
	return uniq


def delivery_note_before_submit(doc, method=None):
	"""Block DN submit when Batch.item / SPR cut width disagrees with DN item_code."""
	bad = []
	for it in doc.items or []:
		ic = _cstr(getattr(it, "item_code", None) or "")
		if not ic:
			continue
		item_w = _parse_item_width(ic)
		batches = _dn_roll_batches(it)
		for bn in batches:
			batch_item = _batch_item_for(bn)
			if batch_item and batch_item != ic:
				bad.append(
					_("batch {0}: Batch.item={1} but DN line={2}").format(bn, batch_item, ic)
				)
				continue
			# SPR cut width vs DN item width
			spr_w = flt(
				frappe.db.get_value(
					"Shaft Production Run Item",
					{"batch_no": bn},
					"width_inch",
				)
				or 0
			)
			if spr_w <= 0 and frappe.db.has_column("Batch", "custom_width"):
				spr_w = flt(frappe.db.get_value("Batch", bn, "custom_width") or 0)
			if _widths_disagree(spr_w, item_w):
				bad.append(
					_("batch {0}: cut width {1}\" vs DN item {2} ({3}\")").format(
						bn, spr_w, ic, item_w
					)
				)
	if bad:
		frappe.throw(
			_(
				"Cannot submit Delivery Note — item / width mismatch on rolls: {0}. "
				"Repair the Shaft Production Run (combo cut must use matching FG item), "
				"then recreate the draft Delivery Note."
			).format("; ".join(bad[:15])),
			title=_("Width / item mismatch"),
		)


def despatch_lines_width_item_guard(lines) -> None:
	"""Call from Despatch Approval create/approve with line dicts containing batch_no + item_code."""
	bad = []
	for ln in lines or []:
		bn = _cstr((ln or {}).get("batch_no") or "")
		ic = _cstr((ln or {}).get("item_code") or "")
		if not bn or not ic:
			continue
		batch_item = _batch_item_for(bn)
		if batch_item and batch_item != ic:
			bad.append(_("batch {0}: Batch.item={1} vs line item={2}").format(bn, batch_item, ic))
			continue
		item_w = _parse_item_width(ic)
		spr_w = flt(
			frappe.db.get_value("Shaft Production Run Item", {"batch_no": bn}, "width_inch") or 0
		)
		if _widths_disagree(spr_w, item_w):
			bad.append(
				_("batch {0}: cut {1}\" vs item {2} ({3}\")").format(bn, spr_w, ic, item_w)
			)
	if bad:
		frappe.throw(
			_(
				"Despatch blocked — roll width does not match FG item: {0}. "
				"Fix the SPR combination cut item first."
			).format("; ".join(bad[:12])),
			title=_("Width / item mismatch"),
		)
