# -*- coding: utf-8 -*-
"""Ensure Size Inch/MM, No of Sheets, Grams/Sheet on SO / Planning / PP Assembly.

Reuses existing fields when present:
- Sales Order Item / Production Plan Item: ``custom_no_of_sheets_pcs``
- Planning Table: ``custom_no_of_sheets`` (sheets) + adds size/grams (+ sheets pcs alias)
Matches Quotation Item fieldnames for Size / Grams / Sheets Pcs.
"""

from __future__ import annotations

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

SIZE_INCH = "custom_size_in_inch"
SIZE_MM = "custom_size_in_mm"
SHEETS_PCS = "custom_no_of_sheets_pcs"
GRAMS = "custom_grams_per_sheet_kgs"
PLAN_SHEETS = "custom_no_of_sheets"


def _has_field(dt: str, fn: str) -> bool:
	if frappe.db.exists("Custom Field", {"dt": dt, "fieldname": fn}):
		return True
	try:
		return bool(frappe.get_meta(dt).has_field(fn))
	except Exception:
		return False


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
	# --- Sales Order Item (reuse sheets pcs) ---
	soi_anchor = "item_code"
	for cand in ("custom_design_image", "item_name", "item_code"):
		if _has_field("Sales Order Item", cand):
			soi_anchor = cand
			break
	_ensure(
		"Sales Order Item",
		[
			{"fieldname": SIZE_INCH, "label": "Size (in Inch)", "fieldtype": "Data", "insert_after": soi_anchor},
			{"fieldname": SIZE_MM, "label": "Size (in MM)", "fieldtype": "Data", "insert_after": SIZE_INCH},
			{
				"fieldname": SHEETS_PCS,
				"label": "No of Sheets (Pcs)",
				"fieldtype": "Data",
				"insert_after": SIZE_MM,
			},
			{
				"fieldname": GRAMS,
				"label": "Grams per Sheet (Kgs)",
				"fieldtype": "Float",
				"precision": "2",
				"insert_after": SHEETS_PCS,
			},
		],
	)

	# --- Planning Table (reuse custom_no_of_sheets) ---
	pt_anchor = PLAN_SHEETS if _has_field("Planning Table", PLAN_SHEETS) else "item_code"
	_ensure(
		"Planning Table",
		[
			{"fieldname": SIZE_INCH, "label": "Size (in Inch)", "fieldtype": "Data", "insert_after": pt_anchor},
			{"fieldname": SIZE_MM, "label": "Size (in MM)", "fieldtype": "Data", "insert_after": SIZE_INCH},
			{
				"fieldname": SHEETS_PCS,
				"label": "No of Sheets (Pcs)",
				"fieldtype": "Data",
				"insert_after": SIZE_MM,
			},
			{
				"fieldname": GRAMS,
				"label": "Grams per Sheet (Kgs)",
				"fieldtype": "Float",
				"precision": "2",
				"insert_after": SHEETS_PCS,
			},
		],
	)

	# --- Planning sheet Item ---
	_ensure(
		"Planning sheet Item",
		[
			{"fieldname": SIZE_INCH, "label": "Size (in Inch)", "fieldtype": "Data", "insert_after": "item_code"},
			{"fieldname": SIZE_MM, "label": "Size (in MM)", "fieldtype": "Data", "insert_after": SIZE_INCH},
			{
				"fieldname": SHEETS_PCS,
				"label": "No of Sheets (Pcs)",
				"fieldtype": "Data",
				"insert_after": SIZE_MM,
			},
			{
				"fieldname": PLAN_SHEETS,
				"label": "No Of Sheets",
				"fieldtype": "Data",
				"insert_after": SHEETS_PCS,
			},
			{
				"fieldname": GRAMS,
				"label": "Grams per Sheet (Kgs)",
				"fieldtype": "Float",
				"precision": "2",
				"insert_after": PLAN_SHEETS,
			},
		],
	)

	# --- Production Plan Item = Assembly Items (reuse sheets pcs) ---
	ppi_anchor = SHEETS_PCS if _has_field("Production Plan Item", SHEETS_PCS) else "item_code"
	# If sheets exists, put size before grams after sheets
	if _has_field("Production Plan Item", SHEETS_PCS):
		_ensure(
			"Production Plan Item",
			[
				{
					"fieldname": SIZE_INCH,
					"label": "Size (in Inch)",
					"fieldtype": "Data",
					"insert_after": "item_code",
				},
				{"fieldname": SIZE_MM, "label": "Size (in MM)", "fieldtype": "Data", "insert_after": SIZE_INCH},
				{
					"fieldname": GRAMS,
					"label": "Grams per Sheet (Kgs)",
					"fieldtype": "Float",
					"precision": "2",
					"insert_after": SHEETS_PCS,
				},
			],
		)
	else:
		_ensure(
			"Production Plan Item",
			[
				{"fieldname": SIZE_INCH, "label": "Size (in Inch)", "fieldtype": "Data", "insert_after": ppi_anchor},
				{"fieldname": SIZE_MM, "label": "Size (in MM)", "fieldtype": "Data", "insert_after": SIZE_INCH},
				{
					"fieldname": SHEETS_PCS,
					"label": "No of Sheets (Pcs)",
					"fieldtype": "Data",
					"insert_after": SIZE_MM,
				},
				{
					"fieldname": GRAMS,
					"label": "Grams per Sheet (Kgs)",
					"fieldtype": "Float",
					"precision": "2",
					"insert_after": SHEETS_PCS,
				},
			],
		)

	frappe.db.commit()
