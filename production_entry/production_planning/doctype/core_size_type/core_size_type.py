# Copyright (c) 2026, Production Entry and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import cint


class CoreSizeType(Document):
	pass


def ensure_core_size_type_fields():
	"""Install the Core Size child table and the SPR field that stores the chosen variant.

	On Custom DocType "Core Size", prefer a native DocField so Form Builder shows
	the Core Types table (Custom Fields are hidden from that canvas).
	"""
	if frappe.db.exists("DocType", "Core Size"):
		meta = frappe.get_meta("Core Size")
		has_table = meta.has_field("custom_core_types")
		is_custom_dt = cint(frappe.db.get_value("DocType", "Core Size", "custom") or 0)

		if not has_table and is_custom_dt:
			dt = frappe.get_doc("DocType", "Core Size")
			max_idx = max((f.idx or 0) for f in dt.fields) if dt.fields else 0
			if not any(f.fieldname == "section_break_core_types" for f in dt.fields):
				max_idx += 1
				dt.append(
					"fields",
					{
						"fieldname": "section_break_core_types",
						"fieldtype": "Section Break",
						"label": "Core Types",
						"idx": max_idx,
					},
				)
			max_idx += 1
			dt.append(
				"fields",
				{
					"fieldname": "custom_core_types",
					"label": "Core Types",
					"fieldtype": "Table",
					"options": "Core Size Type",
					"idx": max_idx,
				},
			)
			dt.save(ignore_permissions=True)
		elif not has_table and not frappe.db.exists(
			"Custom Field", {"dt": "Core Size", "fieldname": "custom_core_types"}
		):
			insert_after = meta.fields[-1].fieldname if meta.fields else None
			frappe.get_doc(
				{
					"doctype": "Custom Field",
					"dt": "Core Size",
					"fieldname": "custom_core_types",
					"label": "Core Types",
					"fieldtype": "Table",
					"options": "Core Size Type",
					"insert_after": insert_after,
				}
			).insert(ignore_permissions=True)
		elif (
			has_table
			and is_custom_dt
			and frappe.db.exists("Custom Field", {"dt": "Core Size", "fieldname": "custom_core_types"})
		):
			# Prefer DocField — drop duplicate Custom Field if both exist
			frappe.delete_doc(
				"Custom Field",
				"Core Size-custom_core_types",
				ignore_permissions=True,
				force=1,
			)

	if frappe.db.exists("DocType", "Shaft Production Run Item"):
		if not frappe.db.exists(
			"Custom Field", {"dt": "Shaft Production Run Item", "fieldname": "custom_core_type"}
		):
			spi = frappe.get_meta("Shaft Production Run Item")
			insert_after = "custom_core_width_mm" if spi.has_field("custom_core_width_mm") else None
			frappe.get_doc(
				{
					"doctype": "Custom Field",
					"dt": "Shaft Production Run Item",
					"fieldname": "custom_core_type",
					"label": "Core Type",
					"fieldtype": "Data",
					"insert_after": insert_after,
					"in_list_view": 1,
					"columns": 2,
					"read_only": 1,
					"no_copy": 1,
					"description": 'GSM core variant, for example 1" - NORMAL',
				}
			).insert(ignore_permissions=True)

	frappe.clear_cache(doctype="Core Size")
	frappe.clear_cache(doctype="Shaft Production Run Item")
	frappe.db.commit()
