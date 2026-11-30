"""One-shot repair for SPR width≠item mismatch + draft DN rebuild.

Run on the site after deploying the code fix:

  bench --site jsberp.com execute \\
    production_entry.production_planning.repair_width_item_mismatch_run.run

Optional kwargs:
  dry_run=1  — preview only
  spr_name='SPR-2026-01369'
  delivery_note='JSB/2627/PL/0007'
"""

from __future__ import annotations


def run(dry_run=0, spr_name="SPR-2026-01369", delivery_note="JSB/2627/PL/0007"):
	import frappe
	from production_entry.production_planning.doctype.shaft_production_run.shaft_production_run import (
		repair_spr_roll_width_item_mismatch,
	)

	result = repair_spr_roll_width_item_mismatch(
		spr_name=spr_name or None,
		delivery_note=delivery_note or None,
		dry_run=dry_run,
	)
	frappe.errprint(frappe.as_json(result, indent=2))
	return result
