# -*- coding: utf-8 -*-
"""Workstation child table for Die / Mesh 1 / Mesh 2 tonnage intervals + seed Units 1–4."""

from __future__ import annotations

import os

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.modules.import_file import import_file_by_path

DEFAULT_CYCLE = (
	("Die Change", 30.0),
	("Mesh 1 Change", 30.0),
	("Mesh 2 Change", 30.0),
)

MAINT_TYPE_OPTIONS = (
	"Die Change\nMesh 1 Change\nMesh 2 Change\nMesh Change\n"
	"Breakdown - Partial\nBreakdown - Full\nEB Shutdown\nMachine Off"
)

ACK_TYPE_OPTIONS = "Die Change\nMesh 1 Change\nMesh 2 Change\nMesh Change"


def _import_child_doctype():
	if frappe.db.exists("DocType", "Workstation Maintenance Interval"):
		return
	app_path = frappe.get_app_path("production_entry")
	json_path = os.path.join(
		app_path,
		"production_planning",
		"doctype",
		"workstation_maintenance_interval",
		"workstation_maintenance_interval.json",
	)
	if not os.path.isfile(json_path):
		frappe.throw(f"Missing DocType JSON: {json_path}")
	import_file_by_path(json_path, force=True, ignore_version=True)
	frappe.clear_cache(doctype="Workstation Maintenance Interval")


def _ensure_workstation_table_field():
	if not frappe.db.exists("DocType", "Workstation"):
		return
	existing = frappe.db.get_value(
		"Custom Field",
		{"dt": "Workstation", "fieldname": "custom_maintenance_intervals"},
		"name",
	)
	if existing:
		return
	ws_meta = frappe.get_meta("Workstation")
	insert_after = None
	for candidate in ("holiday_list", "hour_rate", "working_hours", "description", "warehouse"):
		if ws_meta.has_field(candidate):
			insert_after = candidate
			break
	section_df = {
		"fieldname": "custom_maintenance_section",
		"label": "Mesh / Die Change Intervals",
		"fieldtype": "Section Break",
		"collapsible": 1,
	}
	table_df = {
		"fieldname": "custom_maintenance_intervals",
		"label": "Maintenance Intervals",
		"fieldtype": "Table",
		"options": "Workstation Maintenance Interval",
		"insert_after": "custom_maintenance_section",
		"description": (
			"Ordered cycle for Production Table reminders. "
			"Each row's Interval Tons is added after the previous step "
			"(e.g. Die 30 → Mesh 1 30 → Mesh 2 30 → Die again…)."
		),
	}
	if insert_after:
		section_df["insert_after"] = insert_after
	create_custom_fields({"Workstation": [section_df, table_df]}, update=True)
	frappe.clear_cache(doctype="Workstation")


def _set_select_options(doctype: str, fieldname: str, options: str):
	if not frappe.db.exists("DocType", doctype):
		return
	# DocField (standard)
	frappe.db.sql(
		"""
		UPDATE `tabDocField`
		SET options=%s
		WHERE parent=%s AND fieldname=%s
		""",
		(options, doctype, fieldname),
	)
	# Custom Field if any
	frappe.db.sql(
		"""
		UPDATE `tabCustom Field`
		SET options=%s
		WHERE dt=%s AND fieldname=%s
		""",
		(options, doctype, fieldname),
	)
	frappe.clear_cache(doctype=doctype)


def _seed_unit_defaults():
	for unit in ("Unit 1", "Unit 2", "Unit 3", "Unit 4"):
		if not frappe.db.exists("Workstation", unit):
			continue
		ws = frappe.get_doc("Workstation", unit)
		rows = ws.get("custom_maintenance_intervals") or []
		if rows:
			continue
		for maint_type, tons in DEFAULT_CYCLE:
			ws.append(
				"custom_maintenance_intervals",
				{"maintenance_type": maint_type, "interval_tons": tons},
			)
		ws.save(ignore_permissions=True)


def execute():
	_import_child_doctype()
	_ensure_workstation_table_field()
	_set_select_options("Equipment Maintenance", "maintenance_type", MAINT_TYPE_OPTIONS)
	_set_select_options("Maintenance Reminder Ack", "reminder_type", ACK_TYPE_OPTIONS)
	# Shift breakdown child (if present) — keep Mesh Change for legacy + add Mesh 1/2
	if frappe.db.exists("DocType", "Shift Breakdown Row"):
		_set_select_options(
			"Shift Breakdown Row",
			"maintenance_type",
			"\nDie Change\nMesh 1 Change\nMesh 2 Change\nMesh Change\nMesh Clean\n"
			"Die Clean\nBreakdown - Partial\nBreakdown - Full\nEB Shutdown\nMachine Off\nOther",
		)
	_seed_unit_defaults()
	frappe.db.commit()
