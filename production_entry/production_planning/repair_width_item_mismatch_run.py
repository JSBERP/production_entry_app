"""Repair SPR width≠item mismatch (+ optional draft DN rebuild).

Scan / heal all SPRs:

  bench --site jsberp.com execute \\
    production_entry.production_planning.width_item_guard.repair_all_spr_width_item_mismatches \\
    --kwargs '{"dry_run":0}'

Legacy single-SPR helper (still works):

  bench --site jsberp.com execute \\
    production_entry.production_planning.repair_width_item_mismatch_run.run
"""

from __future__ import annotations


def run(dry_run=0, spr_name=None, delivery_note=None):
	import frappe
	from production_entry.production_planning.doctype.shaft_production_run.shaft_production_run import (
		repair_spr_roll_width_item_mismatch,
	)
	from production_entry.production_planning.width_item_guard import (
		collect_spr_width_item_mismatches,
		repair_all_spr_width_item_mismatches,
	)

	# Default: heal every mismatched SPR (and rebuild DN when provided).
	if not spr_name:
		result = repair_all_spr_width_item_mismatches(
			dry_run=dry_run,
			delivery_note=delivery_note,
		)
		frappe.errprint(frappe.as_json(result, indent=2))
		return result

	result = repair_spr_roll_width_item_mismatch(
		spr_name=spr_name or None,
		delivery_note=delivery_note or None,
		dry_run=dry_run,
	)
	left = collect_spr_width_item_mismatches(spr_name=spr_name)
	result["remaining_mismatches"] = len(left)
	frappe.errprint(frappe.as_json(result, indent=2))
	return result
