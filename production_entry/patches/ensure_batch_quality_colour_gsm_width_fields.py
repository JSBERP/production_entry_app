"""Ensure Batch has Quality, Colour, GSM, Width for SPR submit sync.

Never change fieldtype on an existing Custom Field.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	if not frappe.db.table_exists("Batch"):
		return

	wanted = [
		{
			"fieldname": "custom_quality",
			"label": "Quality",
			"fieldtype": "Data",
			"insert_after": "batch_qty",
			"read_only": 0,
		},
		{
			"fieldname": "custom_colour",
			"label": "Colour",
			"fieldtype": "Data",
			"insert_after": "custom_quality",
			"read_only": 0,
		},
		{
			"fieldname": "custom_gsm",
			"label": "GSM",
			"fieldtype": "Float",
			"insert_after": "custom_colour",
			"precision": "2",
			"read_only": 0,
		},
		{
			"fieldname": "custom_width",
			"label": "Width",
			"fieldtype": "Float",
			"insert_after": "custom_gsm",
			"precision": "3",
			"read_only": 0,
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
		# Also skip if a non-custom field with same logical name already exists on Batch
		if frappe.db.has_column("Batch", df["fieldname"]):
			continue
		to_create.append(df)

	if not to_create:
		return

	create_custom_fields({"Batch": to_create}, update=False)
	frappe.clear_cache(doctype="Batch")
	frappe.db.commit()
