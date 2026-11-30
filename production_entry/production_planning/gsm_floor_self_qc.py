# -*- coding: utf-8 -*-
"""GSM floor self-QC — guards against the recurring live failures.

Run via:
  frappe.call("production_entry.production_planning.gsm_floor_self_qc.run_gsm_floor_self_qc")
or bench execute the same path.
"""
from __future__ import annotations

import inspect
import os

import frappe
from frappe.utils import cint, cstr, flt, getdate, nowdate


def _ok(name: str, detail: str = "") -> dict:
	return {"name": name, "ok": True, "detail": detail}


def _fail(name: str, detail: str) -> dict:
	return {"name": name, "ok": False, "detail": detail}


def _check_code_guards() -> list[dict]:
	out = []
	# Save Row stamps WO/item from cut width (combo shaft safe).
	try:
		from production_entry.production_planning.doctype.shaft_production_run import (
			shaft_production_run as spr_mod,
		)

		src = inspect.getsource(spr_mod._gsm_apply_payload_to_item_row)
		if "_gsm_stamp_wo_item_for_cut_width" in src:
			out.append(_ok("save_row_width_stamp", "apply payload calls width→WO stamp"))
		else:
			out.append(_fail("save_row_width_stamp", "missing _gsm_stamp_wo_item_for_cut_width call"))
		if hasattr(spr_mod, "_gsm_stamp_wo_item_for_cut_width"):
			out.append(_ok("stamp_fn_exists", "_gsm_stamp_wo_item_for_cut_width defined"))
		else:
			out.append(_fail("stamp_fn_exists", "stamp helper missing"))
		up_src = inspect.getsource(spr_mod._gsm_upsert_roll_line_on_spr)
		if "already_on_other_spr" in up_src:
			out.append(_ok("upsert_skip_other_spr", "upsert skips batches on other SPRs"))
		else:
			out.append(_fail("upsert_skip_other_spr", "upsert missing already_on_other_spr skip"))
	except Exception as e:
		out.append(_fail("spr_module", cstr(e)))

	try:
		from production_entry.production_planning import unified_production_entry_api as api

		sub_src = inspect.getsource(api.submit_gsm_production_entry)
		needed = (
			"already_submitted_row",
			"already_on_other_spr",
			"repair_spr_roll_width_item_mismatch",
			"mix_zero_kg",
			"empty_draft",
		)
		missing = [k for k in needed if k not in sub_src]
		if missing:
			out.append(_fail("submit_gates", f"missing markers: {', '.join(missing)}"))
		else:
			out.append(_ok("submit_gates", "posted/empty/0kg/width-repair gates present"))

		# Resume stamps spr_docstatus on roll lines
		# Locate resume serialization by scanning for spr_submitted stamp
		mod_src = inspect.getsource(api)
		if 'line["spr_submitted"]' in mod_src or "line['spr_submitted']" in mod_src:
			out.append(_ok("resume_spr_flags", "resume stamps spr_submitted on roll lines"))
		else:
			out.append(_fail("resume_spr_flags", "resume missing spr_submitted stamp"))
	except Exception as e:
		out.append(_fail("api_module", cstr(e)))

	# Unique PE bundle key (no clash with production_scheduler).
	# Live layout: hooks may live under apps/production_entry/hooks.py OR nested package.
	try:
		includes = []
		hook_src = ""
		try:
			from production_entry import hooks as pe_hooks

			includes = list(getattr(pe_hooks, "app_include_js", []) or [])
			hook_src = getattr(pe_hooks, "__file__", "") or ""
		except Exception:
			pass
		if not includes:
			# Flat app root hooks.py (jsberp live)
			for cand in (
				os.path.join(frappe.get_app_path("production_entry"), "hooks.py"),
				"/home/frappe/frappe-bench/apps/production_entry/hooks.py",
				"/home/frappe/frappe-bench/apps/production_entry/production_entry/hooks.py",
			):
				if os.path.isfile(cand):
					hook_src = cand
					includes = []
					txt = open(cand, encoding="utf-8").read()
					# crude but durable — string presence of the unique bundle key
					if "production_entry.bundle.js" in txt:
						includes = ["production_entry.bundle.js"]
					if "app_include_js" in txt and "scheduler.bundle.js" in txt:
						# keep raw text for clash check below
						hook_src = cand
						joined_file = txt
						break
					joined_file = txt
					break
			else:
				joined_file = ""
		else:
			joined_file = " ".join(cstr(x) for x in includes)
		joined = joined_file or " ".join(cstr(x) for x in includes)
		if "production_entry.bundle.js" in joined:
			out.append(_ok("bundle_key", f"hooks use production_entry.bundle.js ({hook_src})"))
		else:
			out.append(_fail("bundle_key", f"hooks missing production_entry.bundle.js ({hook_src})"))
		# Clash = scheduler.bundle.js present WITHOUT production_entry.bundle.js
		if "scheduler.bundle.js" in joined and "production_entry.bundle.js" not in joined:
			out.append(_fail("bundle_clash", "hooks still load bare scheduler.bundle.js"))
		else:
			out.append(_ok("bundle_no_clash", "PE not sharing scheduler.bundle.js alone"))
	except Exception as e:
		out.append(_fail("hooks", cstr(e)))

	# Vue client gates — prefer nested public (bench build source), then flat.
	try:
		vue_candidates = [
			os.path.join(
				frappe.get_app_path("production_entry"),
				"public",
				"js",
				"GsmProductionEntry.vue",
			),
			"/home/frappe/frappe-bench/apps/production_entry/production_entry/public/js/GsmProductionEntry.vue",
			"/home/frappe/frappe-bench/apps/production_entry/public/js/GsmProductionEntry.vue",
		]
		vue_path = next((p for p in vue_candidates if os.path.isfile(p)), None)
		if not vue_path:
			out.append(_fail("vue_file", "GsmProductionEntry.vue not found"))
		else:
			vue = open(vue_path, encoding="utf-8").read()
			checks = [
				("rollsPendingSubmit", "spr_docstatus"),
				("applyResumePayload", "spr_submitted"),
				("sprCreatedForSession", "sprCreatedForSession"),
			]
			for label, marker in checks:
				if marker in vue:
					out.append(_ok(f"vue_{label}", f"found {marker} in {vue_path}"))
				else:
					out.append(_fail(f"vue_{label}", f"missing {marker} in {vue_path}"))
	except Exception as e:
		out.append(_fail("vue_file", cstr(e)))

	return out


def _check_assets_mapping() -> list[dict]:
	out = []
	try:
		try:
			from production_entry.production_planning.runtime_shields import ensure_gsm_assets_mapping
		except Exception:
			# Flat vs nested package layouts
			import importlib.util

			cand = "/home/frappe/frappe-bench/apps/production_entry/production_entry/production_planning/runtime_shields.py"
			if not os.path.isfile(cand):
				cand = os.path.join(
					os.path.dirname(__file__),
					"runtime_shields.py",
				)
			spec = importlib.util.spec_from_file_location("pe_runtime_shields_qc", cand)
			mod = importlib.util.module_from_spec(spec)
			spec.loader.exec_module(mod)
			ensure_gsm_assets_mapping = mod.ensure_gsm_assets_mapping

		res = ensure_gsm_assets_mapping()
		pe_key = cstr((res or {}).get("production_entry.bundle.js") or "")
		msg = cstr((res or {}).get("message") or "")
		if pe_key and "production_entry/" in pe_key.replace("\\", "/"):
			out.append(_ok("assets_pe_bundle", f"{msg} → {pe_key}"))
		elif pe_key:
			out.append(_fail("assets_pe_bundle", f"mapped outside production_entry: {pe_key}"))
		else:
			out.append(_ok("assets_pe_bundle", msg or "assets remap ran"))
	except Exception as e:
		# Fallback: inspect assets.json directly
		try:
			import json

			aj = "/home/frappe/frappe-bench/sites/assets/assets.json"
			data = json.loads(open(aj, encoding="utf-8").read())
			pe = cstr(data.get("production_entry.bundle.js") or "")
			if pe and "production_entry/" in pe.replace("\\", "/"):
				out.append(_ok("assets_pe_bundle", f"assets.json → {pe} (shields import skipped: {e})"))
			else:
				out.append(_fail("assets_pe_bundle", f"{e}; assets.json pe={pe!r}"))
		except Exception as e2:
			out.append(_fail("assets_pe_bundle", f"{e} / {e2}"))
	return out


def _check_open_draft_width_mismatches(run_date=None, limit: int = 40) -> list[dict]:
	"""Scan today's (or given) draft SPRs for width↔item mismatches that would block submit."""
	out = []
	try:
		from production_entry.production_planning.doctype.shaft_production_run.shaft_production_run import (
			_spr_row_width_item_mismatch,
		)
	except Exception as e:
		return [_fail("width_scan_import", cstr(e))]

	rd = getdate(run_date) if run_date else getdate(nowdate())
	spr_names = frappe.get_all(
		"Shaft Production Run",
		filters={"docstatus": 0, "run_date": rd},
		pluck="name",
		limit_page_length=200,
	) or []
	mismatches = []
	for name in spr_names:
		spr = frappe.get_doc("Shaft Production Run", name)
		for row in spr.items or []:
			m = _spr_row_width_item_mismatch(row)
			if not m:
				continue
			# Ignore garbage tiny widths
			if flt(m.get("width_inch")) < 5 and flt(m.get("item_width")) >= 20:
				continue
			mismatches.append(
				{
					"spr": name,
					"batch_no": cstr(getattr(row, "batch_no", "")),
					"width_inch": m.get("width_inch"),
					"item_width": m.get("item_width"),
					"item_code": cstr(getattr(row, "item_code", "")),
				}
			)
			if len(mismatches) >= limit:
				break
		if len(mismatches) >= limit:
			break

	if mismatches:
		sample = "; ".join(
			f"{r['spr']} {r['batch_no']} {r['width_inch']}\"→item{r['item_width']}\""
			for r in mismatches[:8]
		)
		out.append(
			_fail(
				"draft_width_mismatches",
				f"{len(mismatches)} open mismatch(es) on {rd}: {sample}",
			)
		)
	else:
		out.append(_ok("draft_width_mismatches", f"no real width mismatches on draft SPRs for {rd}"))
	return out


def _check_duplicate_open_batches(run_date=None) -> list[dict]:
	"""Same batch_no on two different SPRs (resume re-import symptom)."""
	rd = getdate(run_date) if run_date else getdate(nowdate())
	rows = frappe.db.sql(
		"""
		select i.batch_no, group_concat(distinct i.parent order by i.parent separator ',') as parents, count(distinct i.parent) as n
		from `tabShaft Production Run Item` i
		inner join `tabShaft Production Run` s on s.name = i.parent
		where s.run_date = %s
		  and ifnull(i.batch_no, '') != ''
		group by i.batch_no
		having n > 1
		limit 30
		""",
		(rd,),
		as_dict=True,
	) or []
	if rows:
		sample = "; ".join(f"{r.batch_no}→{r.parents}" for r in rows[:8])
		return [_fail("dup_batches", f"{len(rows)} batch(es) on multiple SPRs for {rd}: {sample}")]
	return [_ok("dup_batches", f"no cross-SPR duplicate batches for {rd}")]


@frappe.whitelist()
def run_gsm_floor_self_qc(run_date=None, repair_mismatches=0):
	"""Run floor self-QC. Optionally auto-repair draft width mismatches (does not submit)."""
	frappe.only_for(("System Manager", "Manufacturing Manager", "Administrator"))
	checks: list[dict] = []
	checks.extend(_check_code_guards())
	checks.extend(_check_assets_mapping())
	checks.extend(_check_duplicate_open_batches(run_date))
	checks.extend(_check_open_draft_width_mismatches(run_date))

	repaired = []
	if cint(repair_mismatches):
		from production_entry.production_planning.doctype.shaft_production_run.shaft_production_run import (
			repair_spr_roll_width_item_mismatch,
		)

		rd = getdate(run_date) if run_date else getdate(nowdate())
		for name in frappe.get_all(
			"Shaft Production Run",
			filters={"docstatus": 0, "run_date": rd},
			pluck="name",
			limit_page_length=200,
		) or []:
			try:
				res = repair_spr_roll_width_item_mismatch(spr_name=name, dry_run=0)
				if res and (res.get("applied") or res.get("planned")):
					repaired.append({"spr": name, "result": res})
			except Exception as e:
				repaired.append({"spr": name, "error": cstr(e)})
		# Re-scan after repair
		checks = [c for c in checks if c.get("name") != "draft_width_mismatches"]
		checks.extend(_check_open_draft_width_mismatches(run_date))

	failed = [c for c in checks if not c.get("ok")]
	return {
		"status": "ok" if not failed else "failed",
		"passed": len(checks) - len(failed),
		"failed": len(failed),
		"checks": checks,
		"repaired": repaired,
		"run_date": cstr(getdate(run_date) if run_date else getdate(nowdate())),
	}
