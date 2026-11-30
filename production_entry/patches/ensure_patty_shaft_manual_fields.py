# -*- coding: utf-8 -*-
"""Add shaft_no + manual_wastage_kg on Running Patty / Recycled child DocTypes."""

from __future__ import annotations

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


# Live Customize Form child (preferred). Scaffold "Running Patty Wastage Row" may be broken on site.
PATTY_CHILD_CANDIDATES = ("Shaft Production Run Wastage",)
RECYCLE_CHILD_CANDIDATES = ("Recycled Wastage Details",)


def _ensure_fields(dt: str, fields: list[dict]) -> None:
	if not frappe.db.exists("DocType", dt):
		return
	meta = frappe.get_meta(dt)
	to_add = []
	for f in fields:
		fn = f["fieldname"]
		if meta.has_field(fn):
			continue
		if frappe.db.exists("Custom Field", {"dt": dt, "fieldname": fn}):
			continue
		to_add.append(f)
	if to_add:
		create_custom_fields({dt: to_add}, update=True)
	frappe.clear_cache(doctype=dt)


def execute():
	# entry_pass_no — avoid names containing "gsm" or "shaft" (live field-map discovery
	# remaps gsm→*gsm* and shafts→*shaft*).
	patty_fields = [
		{
			"fieldname": "entry_pass_no",
			"label": "Shaft No",
			"fieldtype": "Int",
			"insert_after": "job_id",
			"in_list_view": 1,
		},
		{
			"fieldname": "manual_wastage_kg",
			"label": "Manual Wastage (Kg)",
			"fieldtype": "Float",
			"insert_after": "one_shaft_gross",
			"in_list_view": 1,
		},
	]
	# Scaffold child may not have one_shaft_gross — fall back insert_after wastage
	for dt in PATTY_CHILD_CANDIDATES:
		fields = list(patty_fields)
		if frappe.db.exists("DocType", dt):
			meta = frappe.get_meta(dt)
			if not meta.has_field("one_shaft_gross"):
				fields[1] = {
					**fields[1],
					"insert_after": "wastage_qty_kgs"
					if meta.has_field("wastage_qty_kgs")
					else ("wastage" if meta.has_field("wastage") else "job_id"),
				}
		_ensure_fields(dt, fields)

	recycle_fields = [
		{
			"fieldname": "entry_pass_no",
			"label": "Shaft No",
			"fieldtype": "Int",
			"insert_after": "job_id",
			"in_list_view": 1,
		},
	]
	for dt in RECYCLE_CHILD_CANDIDATES:
		_ensure_fields(dt, recycle_fields)
