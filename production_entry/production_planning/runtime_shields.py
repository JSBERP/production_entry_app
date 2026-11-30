# -*- coding: utf-8 -*-
"""
Permanent runtime shields — prevent recurring Desk/production failures without
touching in-progress documents.

1) Assets: keep production_entry.bundle.js (and legacy scheduler.bundle.js) mapped
   to production_entry hashed files that contain GsmProductionEntryController.
2) Work Order: do not auto-Complete while Production Plan still has remaining qty.
3) Work Order create: never insert empty/duplicate WOs for SPR manual flow.
4) Despatch workspace: Production-style link cards (no green shortcut letter tiles).
"""
from __future__ import annotations

import glob
import json
import os
import time

import frappe
from frappe.utils import cstr, flt

_ASSETS_SHIELD_LAST_RUN = 0.0
_ASSETS_SHIELD_INTERVAL_SEC = 30.0


def _bench_assets_json_paths() -> list[str]:
	bench = frappe.utils.get_bench_path()
	# Docker layouts: sites/assets may symlink to bench/assets — write both if distinct.
	paths = [
		os.path.join(bench, "sites", "assets", "assets.json"),
		os.path.join(bench, "assets", "assets.json"),
	]
	seen = set()
	out = []
	for p in paths:
		try:
			rp = os.path.realpath(p)
		except Exception:
			rp = p
		if rp in seen:
			continue
		if os.path.isfile(p) or os.path.isfile(rp):
			seen.add(rp)
			out.append(p if os.path.isfile(p) else rp)
	return out


def _pe_bundle_candidates(bench: str, patterns: list[str]) -> list[str]:
	found = []
	for pat in patterns:
		found.extend(glob.glob(os.path.join(bench, "sites", "assets", "production_entry", "dist", "js", pat)))
		found.extend(glob.glob(os.path.join(bench, "assets", "production_entry", "dist", "js", pat)))
		found.extend(
			glob.glob(
				os.path.join(
					bench,
					"apps",
					"production_entry",
					"production_entry",
					"public",
					"dist",
					"js",
					pat,
				)
			)
		)
	return [p for p in found if not p.endswith(".map") and os.path.isfile(p)]


def _rel_asset_url(abs_path: str) -> str:
	norm = abs_path.replace("\\", "/")
	for marker in ("/sites/assets/", "/assets/"):
		if marker in norm:
			tail = norm.split(marker, 1)[-1]
			return "/assets/" + tail.lstrip("/")
	# public/dist fallback
	if "/production_entry/public/dist/" in norm:
		tail = norm.split("/production_entry/public/", 1)[-1]
		return "/assets/production_entry/" + tail.lstrip("/")
	return "/assets/production_entry/dist/js/" + os.path.basename(abs_path)


def _pick_gsm_bundle(candidates: list[str]) -> str | None:
	if not candidates:
		return None

	def _has_gsm(p: str) -> bool:
		try:
			with open(p, "rb") as f:
				return b"GsmProductionEntryController" in f.read()
		except Exception:
			return False

	candidates = sorted(set(candidates), key=os.path.getmtime)
	for p in reversed(candidates):
		if _has_gsm(p):
			return p
	return candidates[-1]


def ensure_scheduler_bundle_maps_to_production_entry() -> dict:
	"""
	Ensure Desk loads production_entry's Vue controllers.

	Primary key: production_entry.bundle.js (unique — no clash with production_scheduler).
	Legacy key: scheduler.bundle.js — remap to production_entry file if it still points
	at production_scheduler (older caches / other app rebuilds).
	Safe: only rewrites assets.json mapping; never deletes files.
	"""
	out = {"ok": False, "changed": False, "paths": [], "message": ""}
	paths = _bench_assets_json_paths()
	out["paths"] = paths
	if not paths:
		out["message"] = "assets.json missing"
		return out

	bench = frappe.utils.get_bench_path()
	pe_primary = _pick_gsm_bundle(
		_pe_bundle_candidates(bench, ["production_entry.bundle.*.js", "scheduler.bundle.*.js"])
	)
	# Prefer production_entry.bundle.* when present
	pe_named = _pick_gsm_bundle(_pe_bundle_candidates(bench, ["production_entry.bundle.*.js"]))
	if pe_named:
		pe_primary = pe_named
	if not pe_primary:
		out["message"] = "no production_entry *.bundle.*.js with GSM controller"
		return out

	rel_primary = _rel_asset_url(pe_primary).replace("/assets/assets/", "/assets/")
	changed_any = False
	last_data = {}

	for path in paths:
		try:
			with open(path, encoding="utf-8") as f:
				data = json.load(f)
		except Exception as e:
			out["message"] = f"assets.json read failed ({path}): {e}"
			continue

		changed = False
		# Always set unique key used by hooks.py
		if cstr(data.get("production_entry.bundle.js")) != rel_primary:
			data["production_entry.bundle.js"] = rel_primary
			changed = True

		# Legacy: if scheduler.bundle.js points at production_scheduler (or missing),
		# point it at production_entry so old HTML caches still work.
		cur_sched = cstr(data.get("scheduler.bundle.js"))
		if (not cur_sched) or ("production_scheduler/" in cur_sched) or (
			"production_entry/" not in cur_sched and "GsmProductionEntry" not in cur_sched
		):
			# Only force when current target is clearly not pe, or empty
			if "production_entry/" not in cur_sched:
				# Prefer a pe scheduler.* file if still on disk; else pe primary
				pe_sched = _pick_gsm_bundle(_pe_bundle_candidates(bench, ["scheduler.bundle.*.js"]))
				rel_sched = _rel_asset_url(pe_sched) if pe_sched else rel_primary
				rel_sched = rel_sched.replace("/assets/assets/", "/assets/")
				if cur_sched != rel_sched:
					data["scheduler.bundle.js"] = rel_sched
					changed = True

		if changed:
			try:
				with open(path, "w", encoding="utf-8") as f:
					json.dump(data, f, indent=1)
				changed_any = True
			except Exception as e:
				out["message"] = f"assets.json write failed ({path}): {e}"
				continue
		last_data = data

	out["ok"] = True
	out["changed"] = changed_any
	out["production_entry.bundle.js"] = last_data.get("production_entry.bundle.js") or rel_primary
	out["scheduler.bundle.js"] = last_data.get("scheduler.bundle.js")
	out["message"] = "remapped" if changed_any else "already mapped to production_entry"
	return out


def ensure_assets_shield_before_request():
	"""Throttled assets.json remap — runs from before_request (max once / 30s)."""
	global _ASSETS_SHIELD_LAST_RUN
	now = time.time()
	if now - _ASSETS_SHIELD_LAST_RUN < _ASSETS_SHIELD_INTERVAL_SEC:
		return
	_ASSETS_SHIELD_LAST_RUN = now
	try:
		ensure_scheduler_bundle_maps_to_production_entry()
	except Exception:
		# Never break Desk requests
		pass


def pp_remaining_qty_for_work_order(wo_doc) -> float:
	"""Remaining planned FG qty on the Production Plan for this WO's item (kg)."""
	pp = cstr(getattr(wo_doc, "production_plan", None))
	item = cstr(getattr(wo_doc, "production_item", None))
	if not pp or not item or not frappe.db.exists("Production Plan", pp):
		return 0.0
	# Sum planned qty on PP po_items for this item
	planned = flt(
		frappe.db.sql(
			"""
			SELECT IFNULL(SUM(IFNULL(planned_qty, 0)), 0)
			FROM `tabProduction Plan Item`
			WHERE parent = %s AND item_code = %s
			""",
			(pp, item),
		)[0][0]
	)
	if planned <= 0:
		# fallback: header / alternate field names
		planned = flt(
			frappe.db.sql(
				"""
				SELECT IFNULL(SUM(IFNULL(qty, 0)), 0)
				FROM `tabProduction Plan Item`
				WHERE parent = %s AND item_code = %s
				""",
				(pp, item),
			)[0][0]
		)
	# Produced across all non-cancelled WOs for same PP+item
	produced = flt(
		frappe.db.sql(
			"""
			SELECT IFNULL(SUM(IFNULL(produced_qty, 0)), 0)
			FROM `tabWork Order`
			WHERE production_plan = %s
			  AND production_item = %s
			  AND docstatus < 2
			  AND IFNULL(status, '') != 'Cancelled'
			""",
			(pp, item),
		)[0][0]
	)
	return max(0.0, planned - produced)


def should_auto_complete_work_order(wo_doc, manufacture_qty_on_wo: float) -> bool:
	"""
	Only auto-Complete when:
	- Manufacture SE qty covers this WO.qty, AND
	- Production Plan has no meaningful remaining qty for the same item.
	Shield: night shift finishing 10/20 shafts must NOT close the WO for day shift.
	"""
	target = flt(getattr(wo_doc, "qty", 0))
	if target <= 0 or flt(manufacture_qty_on_wo) + 1e-6 < target:
		return False
	remaining = pp_remaining_qty_for_work_order(wo_doc)
	# Allow tiny float noise; if PP still has > 1 kg remaining, keep WO open
	if remaining > 1.0:
		return False
	return True


def reopen_work_order_for_remaining(wo_name: str, extra_qty: float = 0) -> bool:
	"""
	If WO is Completed/Closed but PP still has remaining, reopen for day shift.
	Does not cancel anything. Safe for live.
	"""
	wo_name = cstr(wo_name)
	if not wo_name or not frappe.db.exists("Work Order", wo_name):
		return False
	wo = frappe.get_doc("Work Order", wo_name)
	status = cstr(getattr(wo, "status", ""))
	remaining = pp_remaining_qty_for_work_order(wo)
	if remaining <= 1.0 and status not in ("Completed", "Closed", "Stopped"):
		return False
	if status in ("Cancelled",):
		return False
	changed = False
	produced = flt(getattr(wo, "produced_qty", 0))
	need = max(flt(extra_qty), remaining)
	new_qty = max(flt(wo.qty), produced + need)
	if new_qty > flt(wo.qty) + 1e-6:
		wo.db_set("qty", new_qty, update_modified=False)
		changed = True
	if status in ("Completed", "Closed", "Stopped"):
		# ERPNext open statuses
		wo.db_set("status", "In Process", update_modified=False)
		changed = True
	return changed


def guard_manual_work_order_qty(qty: float) -> float:
	"""Never allow empty/dummy WO create."""
	q = flt(qty)
	if q <= 0:
		frappe.throw(
			frappe._(
				"Cannot create Work Order with zero qty. "
				"Enter roll weights / planned qty first, or reuse an existing Work Order."
			)
		)
	return q


@frappe.whitelist()
def run_runtime_shields(dry_run=0):
	"""Desk/ops: apply asset remap + despatch workspace sync. No SPR/WO data rewrite."""
	dry = cint_safe(dry_run)
	results = {}
	if not dry:
		results["assets"] = ensure_scheduler_bundle_maps_to_production_entry()
		try:
			from production_entry.patches.ensure_despatch_workspace import execute as _ensure_despatch

			_ensure_despatch()
			results["despatch"] = {"ok": True}
		except Exception as e:
			results["despatch"] = {"ok": False, "error": cstr(e)}
		frappe.clear_cache()
	else:
		results["dry_run"] = True
	return results


def cint_safe(v):
	try:
		return int(v)
	except Exception:
		return 0


def apply_after_migrate_shields():
	"""Called from install.after_migrate — never raises into migrate."""
	try:
		ensure_scheduler_bundle_maps_to_production_entry()
	except Exception:
		frappe.log_error(frappe.get_traceback(), "runtime_shields.assets")
	try:
		from production_entry.patches.ensure_despatch_workspace import execute as _ensure_despatch

		_ensure_despatch()
	except Exception:
		frappe.log_error(frappe.get_traceback(), "runtime_shields.despatch")
