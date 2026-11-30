# Fix: SPR Wastage Before Save — `name 'doc' is not defined`

**Do not auto-apply.** Live site is untouched until you paste/disable deliberately.

## Cause

Error Log title **`SPR Wastage Before Save`** (~5.5k / 7 days) comes from a **Server Script** on DocType **Shaft Production Run** / **Before Save**.

On the site it appears as:

- `shaft_production_run_wastage_before_save` (DocType Event → Before Save)

The script body references `doc` incorrectly (or is obsolete). App code already owns wastage backfill in:

`ShaftProductionRun.before_save` → `_spr_backfill_zero_patty_rows` / prune recycled.

## Safe fix (recommended)

1. Desk → **Server Script** → open `shaft_production_run_wastage_before_save` (and any script literally named `SPR Wastage Before Save`).
2. Tick **Disabled**.
3. Save.

Wastage continues via the app `before_save` hooks. Error Log flood stops.

## Optional replacement script (if you must keep a Server Script)

Script Type: **DocType Event**  
Reference DocType: **Shaft Production Run**  
DocType Event: **Before Save**

```python
# Intentionally empty: wastage is handled in
# production_entry...shaft_production_run.ShaftProductionRun.before_save
# Do not reference undefined names (that caused: name 'doc' is not defined).
pass
```

## Related local code fix (bin sync #3)

Already patched in the repo only (not deployed):

- `_spr_recalc_bin_qty()` replaces broken `from erpnext.stock.utils import update_bin_qty`
- Used by SPR force bin sync / width-item bin repair

Deploy that file to live only when you are ready.
