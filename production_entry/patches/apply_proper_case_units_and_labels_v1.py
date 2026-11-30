# -*- coding: utf-8 -*-
"""Proper-case Unit 1–4 + human labels; merge duplicate UNIT N Workstations.

Safe for scripts: normalizers already map UNIT N ↔ Unit N case-insensitively.
Does NOT rename machine Workstations (TNSPL - LAMINATION UNIT, etc.).
Does NOT rename Warehouse/Company document names (stock keys).
"""

from __future__ import annotations

import frappe
from frappe.model.rename_doc import rename_doc
from frappe.utils import cstr

from production_entry.production_planning.text_case_validation import to_proper_case

_UNIT_SWAPS = (
	("UNIT 1", "Unit 1"),
	("UNIT 2", "Unit 2"),
	("UNIT 3", "Unit 3"),
	("UNIT 4", "Unit 4"),
	("unit 1", "Unit 1"),
	("unit 2", "Unit 2"),
	("unit 3", "Unit 3"),
	("unit 4", "Unit 4"),
)

# Tables/fields that store planning/production unit labels
_UNIT_FIELDS = (
	("tabPlanning Table", "unit"),
	("tabPlanning sheet Item", "unit"),
	("tabEquipment Maintenance", "unit"),
	("tabColor Sequence Approval", "unit"),
	("tabShaft Production Run", "custom_unit"),
	("tabProduction Plan", "custom_unit"),
	("tabWork Order", "custom_unit"),
	("tabWork Order", "custom_unit_"),
	("tabStock Entry", "custom_unit"),
	("tabBatch", "custom_unit"),
)

_LABEL_FIELDS = (
	("tabPlanning Table", ("quality", "color", "custom_quality")),
	("tabPlanning sheet Item", ("quality", "color", "custom_quality")),
	("tabBatch", ("custom_quality", "custom_colour")),
	("tabQuality Master", ("quality_name", "description", "remarks")),
	("tabColour Master", ("colour_name", "color_name", "description", "remarks")),
	("tabCustomer", ("customer_name", "alias", "customer_details")),
	("tabSupplier", ("supplier_name", "alias", "supplier_details")),
	("tabItem", ("item_name", "description")),
)


def _table_exists(table: str) -> bool:
	try:
		return bool(frappe.db.sql("SHOW TABLES LIKE %s", (table,)))
	except Exception:
		return False


def _has_column(table: str, field: str) -> bool:
	try:
		return bool(frappe.db.sql(f"SHOW COLUMNS FROM `{table}` LIKE %s", (field,)))
	except Exception:
		return False


def _swap_unit_column(table: str, field: str):
	if not _table_exists(table) or not _has_column(table, field):
		return
	for old, new in _UNIT_SWAPS:
		frappe.db.sql(
			f"UPDATE `{table}` SET `{field}`=%s WHERE `{field}`=%s",
			(new, old),
		)


def _merge_unit_workstations():
	"""Ensure canonical Workstation names are Unit 1–4; merge UNIT N duplicates."""
	for old, new in (("UNIT 1", "Unit 1"), ("UNIT 2", "Unit 2"), ("UNIT 3", "Unit 3"), ("UNIT 4", "Unit 4")):
		old_exists = frappe.db.exists("Workstation", old)
		new_exists = frappe.db.exists("Workstation", new)
		if old_exists and new_exists and old != new:
			# Point any leftover links then delete duplicate
			for table, field in _UNIT_FIELDS:
				if _table_exists(table) and _has_column(table, field):
					frappe.db.sql(
						f"UPDATE `{table}` SET `{field}`=%s WHERE `{field}`=%s",
						(new, old),
					)
			try:
				frappe.delete_doc("Workstation", old, force=1, ignore_permissions=True)
			except Exception:
				frappe.log_error(frappe.get_traceback(), f"proper_case:delete_ws:{old}")
		elif old_exists and not new_exists:
			try:
				rename_doc("Workstation", old, new, force=True, merge=False)
			except Exception:
				frappe.log_error(frappe.get_traceback(), f"proper_case:rename_ws:{old}->{new}")
		elif not new_exists:
			# Ensure canonical Unit N exists for planners
			try:
				from production_entry.production_planning.planning_doctypes import (
					ensure_planning_workstation_record,
				)

				ensure_planning_workstation_record(new)
			except Exception:
				frappe.log_error(frappe.get_traceback(), f"proper_case:ensure_ws:{new}")


def _proper_case_column(table: str, field: str, limit: int = 5000):
	if not _table_exists(table) or not _has_column(table, field):
		return
	rows = frappe.db.sql(
		f"""
		SELECT name, `{field}` AS val
		FROM `{table}`
		WHERE IFNULL(`{field}`, '') != ''
		LIMIT %s
		""",
		(limit,),
		as_dict=True,
	)
	for row in rows or []:
		raw = cstr(row.get("val"))
		nxt = to_proper_case(raw)
		if nxt and nxt != raw:
			frappe.db.set_value(table[3:] if table.startswith("tab") else table, row.name, field, nxt, update_modified=False)


def _proper_case_doctype_fields(doctype: str, fields: tuple[str, ...], limit: int = 8000):
	if not frappe.db.exists("DocType", doctype):
		return
	meta = frappe.get_meta(doctype)
	for field in fields:
		if not meta.has_field(field):
			continue
		rows = frappe.get_all(doctype, fields=["name", field], filters={field: ["!=", ""]}, limit=limit)
		for row in rows or []:
			raw = cstr(row.get(field))
			nxt = to_proper_case(raw)
			if nxt and nxt != raw:
				frappe.db.set_value(doctype, row.name, field, nxt, update_modified=False)


def _sync_fg_stock_report_script():
	"""Push Proper-Case Unit display into live FG Stock Report script."""
	path = frappe.get_app_path(
		"production_entry",
		"production_planning",
		"reports",
		"fg_stock_report_script.py",
	)
	try:
		with open(path, encoding="utf-8") as f:
			script = f.read()
	except Exception:
		frappe.log_error(frappe.get_traceback(), "proper_case:read_fg_script")
		return
	# Skip placeholder stub
	if "columns" not in script or len(script) < 500:
		return
	if not frappe.db.exists("Report", "FG Stock Report"):
		return
	frappe.db.set_value("Report", "FG Stock Report", "report_script", script, update_modified=False)


def execute():
	_merge_unit_workstations()
	for table, field in _UNIT_FIELDS:
		try:
			_swap_unit_column(table, field)
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"proper_case:unit:{table}.{field}")

	for doctype, fields in (
		("Quality Master", ("quality_name", "description", "remarks")),
		("Colour Master", ("colour_name", "color_name", "description", "remarks")),
		("Customer", ("customer_name", "alias", "customer_details")),
		("Supplier", ("supplier_name", "alias", "supplier_details")),
		("Item", ("item_name", "description")),
		("Batch", ("custom_quality", "custom_colour")),
		("Planning Table", ("quality", "color", "custom_quality")),
		("Planning sheet Item", ("quality", "color", "custom_quality")),
		("Design Master", ("design_name", "description", "remarks", "notes", "customer_name", "party_name")),
		("DESIGN MASTER", ("design_name", "description", "remarks", "notes", "customer_name", "party_name")),
		("Address", ("address_title", "address_line1", "address_line2", "city", "county", "state")),
	):
		try:
			_proper_case_doctype_fields(doctype, fields)
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"proper_case:labels:{doctype}")

	try:
		_sync_fg_stock_report_script()
	except Exception:
		frappe.log_error(frappe.get_traceback(), "proper_case:fg_report")

	frappe.clear_cache()
	frappe.db.commit()
