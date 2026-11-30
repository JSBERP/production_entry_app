"""Ensure Production Plan.custom_core_type Select after custom_core."""

from __future__ import annotations

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	if not frappe.db.table_exists("Production Plan"):
		return
	if frappe.db.exists("Custom Field", {"dt": "Production Plan", "fieldname": "custom_core_type"}):
		return
	if frappe.db.has_column("Production Plan", "custom_core_type"):
		return

	insert_after = "custom_core"
	if not frappe.db.has_column("Production Plan", insert_after):
		insert_after = "custom_printing_type"
		if not frappe.db.has_column("Production Plan", insert_after):
			insert_after = None

	df = {
		"fieldname": "custom_core_type",
		"label": "Core Type",
		"fieldtype": "Select",
		"options": "",
		"read_only": 0,
		"description": 'Variant from Core Size → Core Types (e.g. 3" - Normal)',
	}
	if insert_after:
		df["insert_after"] = insert_after

	create_custom_fields({"Production Plan": [df]}, update=False)
	frappe.clear_cache(doctype="Production Plan")
	frappe.db.commit()
	print("CREATED Production Plan.custom_core_type")
