import frappe
from frappe.utils import cstr, flt

from erpnext.stock.doctype.stock_entry.stock_entry import StockEntry


class SPRStockEntryOverride(StockEntry):
	"""Stock Entry safeguards for Shaft Production Run generated entries."""

	def _is_spr_generated_entry(self) -> bool:
		meta = frappe.get_meta("Stock Entry")
		if meta.has_field("shaft_production_run") and (self.get("shaft_production_run") or "").strip():
			return True
		if frappe.db.has_column("Stock Entry", "custom_spr_reference"):
			ref = (self.get("custom_spr_reference") or "").strip()
			if not ref and self.name:
				ref = cstr(frappe.db.get_value("Stock Entry", self.name, "custom_spr_reference")).strip()
			return bool(ref)
		return False

	def _spr_wo_overproduction_cap(self, wo) -> float:
		allowance = flt(
			frappe.db.get_single_value("Manufacturing Settings", "overproduction_percentage_for_work_order")
		)
		if not allowance:
			allowance = flt(
				frappe.db.get_single_value("Manufacturing Settings", "transfer_extra_materials_percentage")
			)
		return flt(wo.qty) + (allowance / 100.0 * flt(wo.qty))

	def _spr_should_skip_wo_transfer_cap_on_cancel(self) -> bool:
		"""Skip WO cap validation when cancelling duplicate SPR entries or cleaning an over-posted WO."""
		purpose = (self.purpose or "").strip()
		if self._is_spr_generated_entry():
			return True
		wo_name = (self.work_order or "").strip()
		if not wo_name or not frappe.db.exists("Work Order", wo_name):
			return False
		wo = frappe.get_doc("Work Order", wo_name)
		if purpose == "Material Transfer for Manufacture":
			cap = self._spr_wo_overproduction_cap(wo)
			current = flt(wo.material_transferred_for_manufacturing)
			return current > cap + 1e-9
		if purpose == "Manufacture":
			cap = self._spr_wo_overproduction_cap(wo)
			return flt(wo.produced_qty) > cap + 1e-9
		return False

	def on_cancel(self):
		skip_cap = self._spr_should_skip_wo_transfer_cap_on_cancel()
		if skip_cap:
			frappe.flags.spr_skip_wo_transfer_qty_validation = True
		try:
			super().on_cancel()
		finally:
			if skip_cap:
				frappe.flags.spr_skip_wo_transfer_qty_validation = False

	def _manufacture_type_name(self) -> str:
		if frappe.db.exists("Stock Entry Type", "Manufacture"):
			purpose = (frappe.db.get_value("Stock Entry Type", "Manufacture", "purpose") or "").strip()
			if purpose == "Manufacture":
				return "Manufacture"
		return (
			frappe.db.get_value("Stock Entry Type", {"purpose": "Manufacture", "is_standard": 1}, "name")
			or frappe.db.get_value("Stock Entry Type", {"purpose": "Manufacture"}, "name")
			or "Manufacture"
		)

	def _normalize_spr_manufacture_context(self):
		if not self._is_spr_generated_entry():
			return
		self.purpose = "Manufacture"
		if self.meta.has_field("stock_entry_type"):
			self.stock_entry_type = self._manufacture_type_name()

	def _unit_finished_goods_warehouse(self) -> str:
		"""Finished-goods warehouse for this entry's production unit, when the unit is mapped."""
		from production_entry.production_planning.planning_doctypes import (
			MIX_ROLL_COMPANY_FG_BY_UNIT,
			normalize_planning_unit_for_select,
			resolve_mix_roll_company_and_fg_warehouse,
		)

		unit = ""
		for fn in ("custom_unit", "unit", "workstation", "custom_workstation"):
			if self.meta.has_field(fn):
				unit = cstr(self.get(fn)).strip()
				if unit:
					break
		spr = ""
		if not unit:
			if self.meta.has_field("shaft_production_run"):
				spr = cstr(self.get("shaft_production_run")).strip()
			if not spr and frappe.db.has_column("Stock Entry", "custom_spr_reference"):
				spr = cstr(self.get("custom_spr_reference")).strip()
			if spr and frappe.db.exists("Shaft Production Run", spr):
				spr_meta = frappe.get_meta("Shaft Production Run")
				for fn in ("custom_unit", "unit"):
					if spr_meta.has_field(fn):
						unit = cstr(frappe.db.get_value("Shaft Production Run", spr, fn)).strip()
						if unit:
							break
		if not unit and self.work_order and frappe.db.exists("Work Order", self.work_order):
			pp = frappe.db.get_value("Work Order", self.work_order, "production_plan")
			if pp and frappe.db.has_column("Production Plan", "custom_unit"):
				unit = cstr(frappe.db.get_value("Production Plan", pp, "custom_unit")).strip()
		if not unit:
			return ""
		key = normalize_planning_unit_for_select(unit)
		if key not in MIX_ROLL_COMPANY_FG_BY_UNIT:
			return ""
		_company, fg = resolve_mix_roll_company_and_fg_warehouse(unit)
		if fg and frappe.db.exists("Warehouse", fg):
			return fg
		return ""

	def _apply_unit_finished_goods_warehouse(self):
		purpose = (self.purpose or "").strip()
		if purpose not in ("Manufacture", "Material Receipt"):
			return
		fg = self._unit_finished_goods_warehouse()
		if not fg:
			return
		if purpose == "Manufacture" and "Finished" in cstr(self.to_warehouse):
			self.to_warehouse = fg
		for row in self.items or []:
			tw = cstr(row.get("t_warehouse"))
			if tw and "Finished" in tw:
				row.t_warehouse = fg
		if (
			purpose == "Manufacture"
			and self.work_order
			and frappe.db.exists("Work Order", self.work_order)
			and frappe.db.get_value("Work Order", self.work_order, "fg_warehouse") != fg
		):
			frappe.db.set_value("Work Order", self.work_order, "fg_warehouse", fg, update_modified=False)

	def validate(self):
		self._normalize_spr_manufacture_context()
		self._apply_unit_finished_goods_warehouse()
		if getattr(self.flags, "ignore_validate_work_order", False) or frappe.flags.get("spr_skip_wo_transfer_qty_validation"):
			_wo = self.work_order
			self.work_order = None
			try:
				super().validate()
			finally:
				self.work_order = _wo
			return
		super().validate()

	def validate_work_order(self):
		if getattr(self.flags, "ignore_validate_work_order", False) or frappe.flags.get("spr_skip_wo_transfer_qty_validation"):
			return
		if hasattr(super(), "validate_work_order"):
			return super().validate_work_order()

	def validate_work_order_qty(self):
		"""Allow whole-roll fabric transfers that exceed BOM remaining."""
		if getattr(self.flags, "ignore_validate_work_order", False) or frappe.flags.get("spr_skip_wo_transfer_qty_validation"):
			return
		if hasattr(super(), "validate_work_order_qty"):
			return super().validate_work_order_qty()

	def check_duplicate_entry_for_work_order(self):
		# Skipping this check does not change RM consumption: Manufacture lines still come from
		# get_items()/BOM; Stock Ledger posts whatever transfer_qty is on each RM row.
		# SPR submits Manufacture with work_order linked after submit; also allow repeated partial
		# manufacture for the same WO across multiple SPRs until cumulative FG reaches the limit.
		if getattr(self.flags, "ignore_duplicate_for_work_order", False):
			return
		# SPR can have prior MAT-STE transfers on WO; do not block Manufacture submit on this check.
		if self._is_spr_generated_entry():
			return
		return super().check_duplicate_entry_for_work_order()
