# -*- coding: utf-8 -*-
"""Standalone lamination GSM label helper (avoids stale shaft_production_run module cache)."""
from __future__ import annotations

import frappe
from frappe.utils import cint


@frappe.whitelist()
def resolve_for_label(
	item_code: str = "",
	item_name: str = "",
	total_gsm: int | float | None = 0,
	row_name: str = "",
) -> dict:
	"""Return fabric/lam/BOPP + formatted_gsm for sticker print."""
	from production_entry.production_planning.doctype.shaft_production_run.shaft_production_run import (
		resolve_lamination_gsm_parts_for_label,
	)

	return resolve_lamination_gsm_parts_for_label(
		item_code=item_code,
		item_name=item_name,
		total_gsm=total_gsm,
		row_name=row_name,
	)


@frappe.whitelist()
def resolve_for_label_direct(
	item_code: str = "",
	item_name: str = "",
	total_gsm: int | float | None = 0,
	row_name: str = "",
) -> dict:
	"""Same as resolve_for_label but inlined — works even if SPR module is stale."""
	out = {
		"fabric_gsm": 0,
		"lam_gsm": 0,
		"bopp_gsm": 0,
		"total_gsm": cint(total_gsm or 0),
		"formatted_gsm": "",
	}
	rn = (row_name or "").strip()
	ic = (item_code or "").strip()
	inm = (item_name or "").strip()
	if rn and frappe.db.exists("Shaft Production Run Item", rn):
		parent = frappe.db.get_value("Shaft Production Run Item", rn, "parent")
		if parent:
			frappe.has_permission("Shaft Production Run", "read", parent, throw=True)
		row = frappe.db.get_value(
			"Shaft Production Run Item",
			rn,
			[
				"item_code",
				"item_name",
				"gsm",
				"custom_fabric_gsm",
				"custom_lam_gsm",
				"custom_bopp_gsm",
			],
			as_dict=True,
		) or {}
		ic = ic or (row.get("item_code") or "")
		inm = inm or (row.get("item_name") or "")
		out["total_gsm"] = cint(total_gsm or row.get("gsm") or 0)
		out["fabric_gsm"] = cint(row.get("custom_fabric_gsm") or 0)
		out["lam_gsm"] = cint(row.get("custom_lam_gsm") or 0)
		out["bopp_gsm"] = cint(row.get("custom_bopp_gsm") or 0)

	# Fallback resolve from SPR helpers if parts missing
	if out["fabric_gsm"] <= 0 or out["lam_gsm"] <= 0:
		try:
			from production_entry.production_planning.doctype.shaft_production_run.shaft_production_run import (
				_resolve_lamination_gsm_parts,
			)

			parts = _resolve_lamination_gsm_parts(
				item_code=ic,
				item_name=inm,
				payload={
					"item_code": ic,
					"item_name": inm,
					"gsm": out["total_gsm"],
					"fabric_gsm": out["fabric_gsm"],
					"lam_gsm": out["lam_gsm"],
					"bopp_gsm": out["bopp_gsm"],
				},
				total_gsm=out["total_gsm"],
			)
			for k in ("fabric_gsm", "lam_gsm", "bopp_gsm", "total_gsm"):
				if cint(parts.get(k) or 0) > 0:
					out[k] = cint(parts.get(k) or 0)
		except Exception:
			frappe.log_error(frappe.get_traceback(), "lam_gsm_label.resolve_for_label_direct")

	parts_list = []
	if cint(out["fabric_gsm"]) > 0:
		parts_list.append(str(cint(out["fabric_gsm"])))
	if cint(out["lam_gsm"]) > 0:
		parts_list.append(str(cint(out["lam_gsm"])))
	if cint(out["bopp_gsm"]) > 0:
		parts_list.append(str(cint(out["bopp_gsm"])))
	total = cint(out["total_gsm"] or 0)
	if total <= 0:
		total = sum(cint(x) for x in parts_list)
		out["total_gsm"] = total
	if total and len(parts_list) >= 2:
		out["formatted_gsm"] = f"{total} ( {' + '.join(parts_list)} )"
	else:
		out["formatted_gsm"] = str(total or "")
	return out
