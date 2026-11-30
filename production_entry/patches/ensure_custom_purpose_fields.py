# -*- coding: utf-8 -*-
"""Add custom_purpose (next process / Despatch) on Planning + PP item rows.

Also adds Label Template checkbox show_job_work_type for roll labels.
"""

from __future__ import annotations

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

PURPOSE_FIELD = "custom_purpose"
PURPOSE_OPTIONS = "\n".join(
	[
		"Fabric",
		"Lamination",
		"Slitting",
		"Rewinding",
		"Printing",
		"Sheet Cutting",
		"Despatch",
	]
)
PURPOSE_LABEL = "Purpose"


def _has_field(dt: str, fn: str) -> bool:
	if frappe.db.exists("Custom Field", {"dt": dt, "fieldname": fn}):
		return True
	try:
		return bool(frappe.get_meta(dt).has_field(fn))
	except Exception:
		return False


def _anchor(dt: str, candidates: tuple[str, ...], fallback: str = "item_code") -> str:
	for cand in candidates:
		if _has_field(dt, cand):
			return cand
	return fallback


def _ensure(dt: str, fields: list[dict]) -> list[str]:
	if not frappe.db.exists("DocType", dt):
		print("skip missing", dt)
		return []
	to_create = []
	for f in fields:
		fn = f["fieldname"]
		if _has_field(dt, fn):
			continue
		to_create.append(f)
	if to_create:
		create_custom_fields({dt: to_create}, ignore_validate=True, update=False)
		frappe.clear_cache(doctype=dt)
	print(dt, "added", [f["fieldname"] for f in to_create] or [])
	return [f["fieldname"] for f in to_create]


def execute():
	purpose_df = {
		"fieldname": PURPOSE_FIELD,
		"label": PURPOSE_LABEL,
		"fieldtype": "Select",
		"options": PURPOSE_OPTIONS,
		"in_list_view": 1,
	}

	pt_after = _anchor(
		"Planning Table",
		("custom_movement_type", "custom_process", "item_code"),
	)
	_ensure(
		"Planning Table",
		[{**purpose_df, "insert_after": pt_after}],
	)

	psi_after = _anchor(
		"Planning sheet Item",
		("custom_movement_type", "custom_process", "item_code"),
	)
	_ensure(
		"Planning sheet Item",
		[{**purpose_df, "insert_after": psi_after}],
	)

	ppi_after = _anchor(
		"Production Plan Item",
		("custom_process", "custom_movement_type", "item_code"),
	)
	_ensure(
		"Production Plan Item",
		[{**purpose_df, "insert_after": ppi_after}],
	)

	if frappe.db.exists("DocType", "Label Template"):
		lt_after = _anchor(
			"Label Template",
			("show_process", "show_quality", "show_company"),
			fallback="show_process",
		)
		_ensure(
			"Label Template",
			[
				{
					"fieldname": "show_job_work_type",
					"label": "Show Movement Type",
					"fieldtype": "Check",
					"default": "0",
					"insert_after": lt_after,
				}
			],
		)
