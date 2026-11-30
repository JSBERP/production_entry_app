"""Ensure Batch.custom_width_label (Data) for bundle Combination display on FG report.

Never change fieldtype on an existing Custom Field.
"""

from __future__ import annotations

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	if not frappe.db.table_exists("Batch"):
		return

	df = {
		"fieldname": "custom_width_label",
		"label": "Width Label",
		"fieldtype": "Data",
		"insert_after": "custom_width",
		"read_only": 0,
		"description": "Bundle Stickers Combination (e.g. 6 * 2 Inches) for FG Stock Report width.",
	}
	existing = frappe.db.get_value(
		"Custom Field",
		{"dt": "Batch", "fieldname": "custom_width_label"},
		"name",
	)
	if existing or frappe.db.has_column("Batch", "custom_width_label"):
		return
	if not frappe.db.has_column("Batch", "custom_width"):
		df.pop("insert_after", None)

	create_custom_fields({"Batch": [df]}, update=False)
	frappe.clear_cache(doctype="Batch")
	frappe.db.commit()
