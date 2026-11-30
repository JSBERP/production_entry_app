"""Ensure Batch has Sheet Cutting packing/size fields for SPR submit sync.

Never change fieldtype on an existing Custom Field.
"""

from __future__ import annotations

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	if not frappe.db.table_exists("Batch"):
		return

	wanted = [
		{
			"fieldname": "custom_sheet_size",
			"label": "Sheet Size",
			"fieldtype": "Data",
			"insert_after": "custom_width",
			"read_only": 0,
		},
		{
			"fieldname": "custom_pcs_per_bundle",
			"label": "Pcs per Bundle",
			"fieldtype": "Int",
			"insert_after": "custom_sheet_size",
			"read_only": 0,
		},
		{
			"fieldname": "custom_bundle_per_bora",
			"label": "Bundle per Bora",
			"fieldtype": "Int",
			"insert_after": "custom_pcs_per_bundle",
			"read_only": 0,
		},
		{
			"fieldname": "custom_total_pcs",
			"label": "Total Pcs",
			"fieldtype": "Float",
			"precision": "0",
			"insert_after": "custom_bundle_per_bora",
			"read_only": 0,
		},
		{
			"fieldname": "custom_pieces",
			"label": "Pieces",
			"fieldtype": "Data",
			"insert_after": "custom_total_pcs",
			"read_only": 1,
			"description": "pcs/bundle * bundle/bora = total pcs",
		},
		{
			"fieldname": "custom_bora",
			"label": "Bora",
			"fieldtype": "Link",
			"options": "Bora Packing",
			"insert_after": "custom_pieces",
			"read_only": 0,
		},
		{
			"fieldname": "custom_bora_size",
			"label": "Bora Size",
			"fieldtype": "Data",
			"insert_after": "custom_bora",
			"read_only": 1,
			"fetch_from": "custom_bora.bora_size",
		},
		{
			"fieldname": "custom_weight_per_bora",
			"label": "Weight per Bora",
			"fieldtype": "Float",
			"precision": "3",
			"insert_after": "custom_bora_size",
			"read_only": 1,
			"fetch_from": "custom_bora.weight_per_bora",
		},
	]

	to_create = []
	for df in wanted:
		existing = frappe.db.get_value(
			"Custom Field",
			{"dt": "Batch", "fieldname": df["fieldname"]},
			"name",
		)
		if existing:
			continue
		if frappe.db.has_column("Batch", df["fieldname"]):
			continue
		# Skip insert_after if target missing
		after = df.get("insert_after")
		if after and not frappe.db.has_column("Batch", after):
			df = dict(df)
			df.pop("insert_after", None)
		to_create.append(df)

	if not to_create:
		return

	create_custom_fields({"Batch": to_create}, update=False)
	frappe.clear_cache(doctype="Batch")
	frappe.db.commit()
