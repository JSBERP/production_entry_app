# -*- coding: utf-8 -*-
"""Return unused transferred RM and stop the Work Order (WO desk button)."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint, flt


def _cstr(v) -> str:
	return str(v or "").strip()


@frappe.whitelist()
def return_unused_material(work_order=None):
	"""Return unused WIP material for a Work Order, then stop it.

	Expected by work_order_start_production_v2.js (fully-qualified path).
	"""
	wo_name = _cstr(work_order)
	if not wo_name or not frappe.db.exists("Work Order", wo_name):
		frappe.throw(_("Work Order not found."))

	wo = frappe.get_doc("Work Order", wo_name)
	if cint(wo.docstatus) != 1:
		frappe.throw(_("Work Order must be submitted."))
	if _cstr(wo.status) in ("Completed", "Stopped", "Closed", "Cancelled"):
		frappe.throw(_("Work Order is already {0}.").format(wo.status))

	transferred = flt(wo.material_transferred_for_manufacturing)
	produced = flt(wo.produced_qty)
	unused = flt(transferred - produced)
	if unused <= 0:
		# Still allow stop when nothing to return.
		_stop_work_order(wo)
		return {
			"success": True,
			"message": _("No unused material to return. Work Order {0} stopped.").format(wo_name),
			"stock_entry": None,
		}

	se_name = None
	# Prefer ERPNext helper when available.
	try:
		from erpnext.manufacturing.doctype.work_order.work_order import (
			make_stock_return_materials,
		)

		se = make_stock_return_materials(wo_name)
		if isinstance(se, str):
			se = frappe.get_doc("Stock Entry", se)
		if se and getattr(se, "items", None):
			if not se.name:
				se.insert(ignore_permissions=True)
			if cint(se.docstatus) == 0:
				se.submit()
			se_name = se.name
	except Exception:
		frappe.log_error(frappe.get_traceback(), f"return_unused_material helper:{wo_name}")
		se_name = _manual_return_stock_entry(wo, unused)

	_stop_work_order(wo)
	msg = _("Unused material returned")
	if se_name:
		msg += _(" via {0}").format(se_name)
	msg += _(". Work Order {0} stopped.").format(wo_name)
	return {"success": True, "message": msg, "stock_entry": se_name}


def _stop_work_order(wo):
	wo.reload()
	if hasattr(wo, "update_status"):
		wo.update_status("Stopped")
	else:
		frappe.db.set_value("Work Order", wo.name, "status", "Stopped")
	frappe.db.commit()


def _manual_return_stock_entry(wo, unused_qty: float) -> str | None:
	"""Fallback: Material Transfer WIP -> source for remaining transferred qty share."""
	wip = _cstr(wo.wip_warehouse)
	if not wip:
		frappe.throw(_("WIP Warehouse missing on Work Order {0}.").format(wo.name))

	# Build from required items with remaining qty.
	rows = []
	for row in wo.required_items or []:
		transferred = flt(getattr(row, "transferred_qty", None) or 0)
		consumed = flt(getattr(row, "consumed_qty", None) or 0)
		# Approximate unused share when consumed not tracked: scale by FG unused ratio.
		fg_transferred = flt(wo.material_transferred_for_manufacturing) or 0
		fg_produced = flt(wo.produced_qty) or 0
		ratio = 0.0
		if fg_transferred > 0:
			ratio = max((fg_transferred - fg_produced) / fg_transferred, 0.0)
		qty = flt(transferred - consumed)
		if qty <= 0 and transferred > 0 and ratio > 0:
			qty = flt(transferred * ratio)
		if qty <= 0:
			continue
		src = _cstr(getattr(row, "source_warehouse", None) or wo.source_warehouse)
		if not src:
			continue
		rows.append(
			{
				"item_code": _cstr(row.item_code),
				"qty": qty,
				"s_warehouse": wip,
				"t_warehouse": src,
				"uom": _cstr(getattr(row, "stock_uom", None) or getattr(row, "uom", None) or ""),
			}
		)
	if not rows:
		return None

	se = frappe.new_doc("Stock Entry")
	se.company = wo.company
	se.work_order = wo.name
	se.stock_entry_type = "Material Transfer"
	se.purpose = "Material Transfer"
	se.from_warehouse = wip
	for r in rows:
		se.append(
			"items",
			{
				"item_code": r["item_code"],
				"qty": r["qty"],
				"s_warehouse": r["s_warehouse"],
				"t_warehouse": r["t_warehouse"],
				"uom": r["uom"] or None,
				"stock_uom": r["uom"] or None,
				"conversion_factor": 1,
			},
		)
	se.insert(ignore_permissions=True)
	se.submit()
	return se.name
