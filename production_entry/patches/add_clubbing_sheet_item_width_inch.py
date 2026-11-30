# -*- coding: utf-8 -*-
"""Add Width (Inch) on Clubbing Sheet Item and backfill from Planning Table."""

from __future__ import annotations

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cint, flt


def _resolve_pt_width(pt_name):
	"""Mirror clubbing_api width cascade for a single Planning Table row."""
	if not pt_name or not frappe.db.exists("Planning Table", pt_name):
		return 0.0

	pt = frappe.db.get_value(
		"Planning Table",
		pt_name,
		["item_code"]
		+ [
			c
			for c in (
				"width_inch",
				"width",
				"custom_width_inch",
				"size_inch",
				"width_in_inches",
				"custom_width_in_inches",
				"size",
				"custom_size",
				"width_mm",
				"custom_width_mm",
				"width_in_mm",
			)
			if frappe.db.has_column("Planning Table", c)
		],
		as_dict=True,
	)
	if not pt:
		return 0.0

	width_inch = 0.0
	for key in (
		"width_inch",
		"width",
		"custom_width_inch",
		"size_inch",
		"width_in_inches",
		"custom_width_in_inches",
		"size",
		"custom_size",
	):
		if key not in pt:
			continue
		val = flt(pt.get(key))
		if val <= 0:
			raw = str(pt.get(key) or "").strip()
			if raw:
				try:
					val = flt("".join(ch for ch in raw if ch.isdigit() or ch == "."))
				except Exception:
					val = 0
		if val > 0:
			width_inch = val
			break

	if width_inch <= 0:
		for key in ("width_mm", "custom_width_mm", "width_in_mm"):
			if key not in pt:
				continue
			wmm = flt(pt.get(key))
			if wmm > 0:
				width_inch = round(wmm / 25.4, 2)
				break

	if width_inch <= 0:
		ic = str(pt.get("item_code") or "")
		digits = "".join(ch for ch in ic if ch.isdigit())
		if len(digits) >= 3:
			code = cint(digits[-3:])
			if 20 <= code <= 500:
				width_inch = round(code / 10.0, 2)

	return flt(width_inch)


def execute():
	if not frappe.db.exists("DocType", "Clubbing Sheet Item"):
		return

	meta = frappe.get_meta("Clubbing Sheet Item")
	wanted = [
		{
			"fieldname": "custom_width_inch",
			"label": "Width (Inch)",
			"fieldtype": "Float",
			"precision": "2",
			"read_only": 1,
			"in_list_view": 1,
			"insert_after": "custom_gsm",
		},
	]
	fields = []
	for f in wanted:
		fn = f["fieldname"]
		if frappe.db.exists("Custom Field", {"dt": "Clubbing Sheet Item", "fieldname": fn}):
			continue
		if meta.has_field(fn):
			continue
		fields.append(f)

	if fields:
		create_custom_fields({"Clubbing Sheet Item": fields}, ignore_validate=True, update=False)
		frappe.clear_cache(doctype="Clubbing Sheet Item")

	# Ensure list-view flag even if field already existed without it
	cf = frappe.db.exists("Custom Field", {"dt": "Clubbing Sheet Item", "fieldname": "custom_width_inch"})
	if cf:
		frappe.db.set_value(
			"Custom Field",
			cf,
			{"in_list_view": 1, "read_only": 1, "label": "Width (Inch)"},
			update_modified=False,
		)

	if not frappe.db.has_column("Clubbing Sheet Item", "custom_width_inch"):
		frappe.db.commit()
		return

	has_ptr = frappe.db.has_column("Clubbing Sheet Item", "custom_planning_table_row")
	rows = frappe.db.sql(
		"""
		select name, ifnull(custom_planning_table_row, '') as ptr,
		       ifnull(custom_width_inch, 0) as w
		from `tabClubbing Sheet Item`
		where ifnull(custom_width_inch, 0) = 0
		"""
		+ (" and ifnull(custom_planning_table_row, '') != ''" if has_ptr else " and 1=0"),
		as_dict=True,
	) or []

	updated = 0
	for r in rows:
		w = _resolve_pt_width(r.ptr)
		if w <= 0:
			continue
		frappe.db.set_value(
			"Clubbing Sheet Item",
			r.name,
			"custom_width_inch",
			w,
			update_modified=False,
		)
		updated += 1

	frappe.db.commit()
	frappe.logger("production_entry").info(
		f"add_clubbing_sheet_item_width_inch: backfilled {updated} rows"
	)
