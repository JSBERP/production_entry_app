# -*- coding: utf-8 -*-
"""Ensure Dispatch through field on Planning sheet + Production Plan (from Sales Order)."""

from __future__ import annotations

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def _so_dispatch_fieldtype_and_options():
	"""Mirror Sales Order.custom_dispatch_through type/options when present."""
	fieldtype = "Data"
	options = None
	try:
		meta = frappe.get_meta("Sales Order")
		df = meta.get_field("custom_dispatch_through") if meta else None
		if df:
			fieldtype = df.fieldtype or "Data"
			options = df.options or None
	except Exception:
		pass
	if fieldtype not in ("Data", "Select", "Link", "Small Text"):
		fieldtype = "Data"
		options = None
	return fieldtype, options


def execute():
	fieldtype, options = _so_dispatch_fieldtype_and_options()
	defs = {
		"fieldname": "custom_dispatch_through",
		"label": "Dispatch through",
		"fieldtype": fieldtype,
		"insert_after": "dod",
		"in_list_view": 0,
		"in_standard_filter": 1,
	}
	if options and fieldtype in ("Select", "Link"):
		defs["options"] = options

	create_custom_fields(
		{
			"Planning sheet": [dict(defs)],
			"Production Plan": [
				{
					**dict(defs),
					"insert_after": "company",
				}
			],
		},
		update=True,
	)
	frappe.clear_cache(doctype="Planning sheet")
	frappe.clear_cache(doctype="Production Plan")
