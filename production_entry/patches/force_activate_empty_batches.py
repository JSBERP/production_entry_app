"""Flip every Batch with status Empty → Active and refresh qty from stock ledger.

SPR roll batches must never remain Empty after create/manufacture. This one-shot
migrate clears existing Empty rows without cancelling Stock Entries.
"""

import frappe


def execute():
	if not frappe.db.table_exists("Batch"):
		return
	if not frappe.db.has_column("Batch", "status"):
		return

	try:
		from production_entry.production_planning.doctype.shaft_production_run.shaft_production_run import (
			spr_force_activate_all_empty_batches,
		)

		spr_force_activate_all_empty_batches()
	except Exception:
		# Fallback: status-only flip if helper import/path fails on site.
		frappe.log_error(frappe.get_traceback(), "force_activate_empty_batches patch")
		frappe.db.sql(
			"""
			UPDATE `tabBatch`
			SET status = 'Active'
			WHERE IFNULL(status, '') = 'Empty'
			"""
		)
