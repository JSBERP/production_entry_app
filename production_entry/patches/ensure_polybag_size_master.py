"""Ensure Polybag Size master + SPI link field; seed from PB polytube items."""

from __future__ import annotations

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def _cstr(v):
	return "" if v is None else str(v).strip()


def _ensure_spi_polybag_size_field():
	if not frappe.db.table_exists("Shaft Production Run Item"):
		return
	if frappe.db.exists("Custom Field", {"dt": "Shaft Production Run Item", "fieldname": "custom_polybag_size"}):
		return
	if frappe.db.has_column("Shaft Production Run Item", "custom_polybag_size"):
		return
	insert_after = "custom_polybag_kgs"
	if not frappe.db.has_column("Shaft Production Run Item", insert_after):
		insert_after = None
	df = {
		"fieldname": "custom_polybag_size",
		"label": "Polybag Size",
		"fieldtype": "Link",
		"options": "Polybag Size",
		"read_only": 0,
	}
	if insert_after:
		df["insert_after"] = insert_after
	create_custom_fields({"Shaft Production Run Item": [df]}, update=False)
	frappe.clear_cache(doctype="Shaft Production Run Item")


def _seed_polybag_sizes():
	if not frappe.db.exists("DocType", "Polybag Size"):
		return 0
	rows = frappe.db.sql(
		"""
		select name, item_name
		from `tabItem`
		where disabled = 0
		  and name like 'PB - %%'
		  and upper(ifnull(item_name, '')) like '%%POLY%%'
		order by name
		""",
		as_dict=True,
	) or []
	created = 0
	for r in rows:
		ic = _cstr(r.name)
		if not ic or frappe.db.exists("Polybag Size", ic):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Polybag Size",
				"item_code": ic,
				"item_name": _cstr(r.item_name) or ic,
			}
		)
		doc.insert(ignore_permissions=True)
		created += 1
	return created


def execute():
	_ensure_spi_polybag_size_field()
	n = _seed_polybag_sizes()
	frappe.db.commit()
	print("POLYBAG_SIZE_SEEDED", n)
