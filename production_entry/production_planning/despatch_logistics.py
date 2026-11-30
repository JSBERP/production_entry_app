# -*- coding: utf-8 -*-
"""Despatch logistics: approval workflow and Delivery Note creation (mirrors transfer approvals)."""

from __future__ import annotations

import json
import re

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, now_datetime

from production_entry.production_planning.loading_session import (
	LOAD_VALUE_FIELDS,
	ensure_loading_fields,
	log_removed_roll,
	public_session_from_row,
)
from production_entry.production_planning.scheduler_api import (
	MOVEMENT_DESPATCH,
	_expand_spr_name_tokens,
	get_color_chart_data,
	normalize_movement_type,
)
from production_entry.production_planning.transfer_logistics import (
	BOARD_KIND_TO_SCOPE,
	TRANSFER_WAREHOUSE_BY_COMPANY,
	_batch_match_key,
	_cstr,
	_chart_fetch_kwargs,
	_parse_chart_rows,
	_primary_submitted_spr_for_batch,
	_resolve_submitted_spr_ids,
	_roll_spec_dict,
	_spr_item_query_fields,
	_row_matches_filters,
	_transfer_date_in_scope,
	_transfer_row_unit_is_unassigned,
	_user_can_approve_transfer,
	get_logistics_companies,
	get_spr_produced_batches,
)

DESPATCH_APPROVER_ROLES = frozenset(
	{
		"System Manager",
		"Manufacturing Manager",
		"Administrator",
		"Co-ordinator",
		"Coordinator",
		"Despatch/Transfer Approver",
	}
)
DESPATCH_PENDING_ARRANGEMENT_HISTORY_KEY = "despatch_pending_arrangement_history"
DESPATCH_APPROVED_ARRANGEMENT_HISTORY_KEY = "despatch_approved_arrangement_history"
DESPATCH_QUEUE_DEFAULTS_PENDING = "despatch_queue_pending"
DESPATCH_QUEUE_DEFAULTS_APPROVED = "despatch_queue_approved"


def _user_can_approve_despatch():
	roles = set(frappe.get_roles(frappe.session.user) or [])
	return bool(roles & DESPATCH_APPROVER_ROLES) or _user_can_approve_transfer()


def _clubbing_sheet_transport_fields(club_names):
	"""Map Clubbing Sheet name → vehicle_no, driver, driver_ph_no, trip_id, remarks for kanban cards."""
	names = sorted({_cstr(n) for n in (club_names or []) if _cstr(n)})
	out = {}
	if not names or not frappe.db.exists("DocType", "Clubbing Sheet"):
		return out
	fields = ["name"]
	for fn in (
		"vehicle_no",
		"other_vehicle_no",
		"custom_other_vehicle_no",
		"driver",
		"drive_name",
		"driver_name",
		"driver_ph_no",
		"driver_phone",
		"driver_ph",
		"trip_id",
		"remarks",
	):
		if frappe.db.has_column("Clubbing Sheet", fn):
			fields.append(fn)
	if len(fields) == 1:
		return out
	rows = frappe.get_all(
		"Clubbing Sheet",
		filters={"name": ["in", names]},
		fields=fields,
		limit_page_length=len(names),
	)
	for r in rows or []:
		phone = _cstr(r.get("driver_ph_no") or r.get("driver_phone") or r.get("driver_ph"))
		# Vehicle Feet = Other → number typed in other_vehicle_no only.
		vehicle = _cstr(r.get("vehicle_no")) or _cstr(r.get("other_vehicle_no")) or _cstr(
			r.get("custom_other_vehicle_no")
		)
		out[_cstr(r.name)] = {
			"vehicle_no": vehicle,
			"driver": _cstr(r.get("driver")),
			"driver_name": _cstr(r.get("drive_name"))
			or _cstr(r.get("driver_name"))
			or _cstr(r.get("driver")),
			"driver_ph_no": phone,
			"trip_id": _cstr(r.get("trip_id")),
			"remarks": _cstr(r.get("remarks")),
		}
	return out


def _fg_warehouse_for_company(company):
	wh = TRANSFER_WAREHOUSE_BY_COMPANY.get(_cstr(company))
	if wh:
		return wh.get("s_warehouse")
	return frappe.db.get_value(
		"Warehouse",
		{"company": company, "is_group": 0},
		"name",
		order_by="modified desc",
	)


def _batches_reserved_on_despatch():
	# Request-local cache — Select batches / list annotate call this repeatedly.
	cached = getattr(frappe.local, "_despatch_reserved_batches", None)
	if cached is not None:
		return cached
	rows = frappe.db.sql(
		"""
		select dl.batch_no
		from `tabDespatch Approval Line` dl
		inner join `tabDespatch Approval` da on da.name = dl.parent
		where da.status != 'Rejected' and ifnull(dl.batch_no,'') != ''
		""",
		as_dict=1,
	)
	reserved = {r.batch_no for r in rows if r.batch_no}
	# If a Bundle Stickers …-Bn is reserved, also reserve its packed children so
	# Select batches never re-offers the slitted rolls for the same packaging.
	out = _expand_reserved_with_bundle_children(reserved)
	frappe.local._despatch_reserved_batches = out
	return out


def _chunked(seq, size=500):
	seq = list(seq or [])
	for i in range(0, len(seq), size):
		yield seq[i : i + size]


def _expand_reserved_with_bundle_children(reserved) -> set:
	"""Expand DA-reserved …-Bn stickers ↔ packed children without per-batch queries.

	Previously walked every reserved batch via get_value + full sticker payloads
	(~18s with thousands of DA lines). Now: one DA set + bulk Bundle Stickers /
	SPR item lookups, then one sticker payload pass per unique SPR.
	"""
	out = {_cstr(b) for b in (reserved or set()) if _cstr(b)}
	if not out or not frappe.db.exists("DocType", "Bundle Stickers"):
		return out

	parent_bns = {bn for bn in out if re.search(r"-B\d+(?:-\d+-\d+)?$", bn)}
	child_bns = {bn for bn in out if bn not in parent_bns}
	spr_ids: set[str] = set()

	# Stickers already on DA → their SPR parents.
	for chunk in _chunked(parent_bns):
		if not chunk:
			continue
		ph = ", ".join(["%s"] * len(chunk))
		for row in (
			frappe.db.sql(
				f"""
				select distinct parent
				from `tabBundle Stickers`
				where batch_no in ({ph}) and ifnull(parent,'') != ''
				""",
				tuple(chunk),
				as_dict=1,
			)
			or []
		):
			if _cstr(row.get("parent")):
				spr_ids.add(_cstr(row.get("parent")))

	# Legacy: child rolls on DA → find their SPR, then sticker parent/siblings.
	for chunk in _chunked(child_bns):
		if not chunk:
			continue
		ph = ", ".join(["%s"] * len(chunk))
		for row in (
			frappe.db.sql(
				f"""
				select distinct parent
				from `tabShaft Production Run Item`
				where batch_no in ({ph}) and ifnull(parent,'') != ''
				""",
				tuple(chunk),
				as_dict=1,
			)
			or []
		):
			if _cstr(row.get("parent")):
				spr_ids.add(_cstr(row.get("parent")))

	if not spr_ids:
		return out

	payloads = _despatch_bundle_sticker_payloads(sorted(spr_ids)) or []
	child_to_parent: dict[str, str] = {}
	parent_to_children: dict[str, list[str]] = {}
	for payload in payloads:
		pbn = _cstr(payload.get("batch_no"))
		kids = [_cstr(x) for x in (payload.get("_child_batches") or []) if _cstr(x)]
		if not pbn:
			continue
		parent_to_children[pbn] = kids
		for cbn in kids:
			child_to_parent[cbn] = pbn

	# Reserve children of any …-Bn already on DA.
	for pbn in list(parent_bns):
		for cbn in parent_to_children.get(pbn) or []:
			out.add(cbn)

	# Child on DA → also reserve packaging …-Bn and sibling packed rolls.
	for cbn in list(child_bns):
		pbn = child_to_parent.get(cbn)
		if not pbn:
			continue
		out.add(pbn)
		for sib in parent_to_children.get(pbn) or []:
			out.add(sib)
	return out


def _bundle_parent_batch_for_child(child_batch_no: str) -> str:
	"""Return Bundle Stickers …-Bn for a packed child roll, else ''."""
	cb = _cstr(child_batch_no)
	if not cb or not frappe.db.exists("DocType", "Bundle Stickers"):
		return ""
	spr = _cstr(frappe.db.get_value("Shaft Production Run Item", {"batch_no": cb}, "parent") or "")
	if not spr:
		return ""
	for payload in _despatch_bundle_sticker_payloads([spr]) or []:
		children = {_cstr(x) for x in (payload.get("_child_batches") or []) if _cstr(x)}
		if cb in children:
			return _cstr(payload.get("batch_no"))
	return ""


def _batches_on_open_delivery_notes():
	"""Batches already packed on a draft/submitted Delivery Note (not cancelled)."""
	rows = frappe.db.sql(
		"""
		select distinct bne.batch_no
		from `tabSerial and Batch Entry` bne
		inner join `tabSerial and Batch Bundle` sbb on sbb.name = bne.parent
		where sbb.voucher_type = 'Delivery Note'
		  and ifnull(sbb.docstatus, 0) < 2
		  and ifnull(bne.batch_no, '') != ''
		""",
		as_dict=1,
	)
	return {r.batch_no for r in rows if r.batch_no}


def _batches_blocked_from_fg_auto_add(exclude_approval=None):
	"""Batches that must not be auto-added as 'remaining FG' onto another card.

	Includes every non-rejected Despatch Approval line and any open DN pack slip.
	``exclude_approval`` keeps the current card's own lines out of the reserved set
	when the caller already tracks them separately.
	"""
	blocked = set()
	for bn in _batches_reserved_on_despatch() or set():
		if _cstr(bn):
			blocked.add(_cstr(bn).strip().upper())
	for bn in _batches_on_open_delivery_notes() or set():
		if _cstr(bn):
			blocked.add(_cstr(bn).strip().upper())
	ex = _cstr(exclude_approval)
	if ex:
		for bn in (
			frappe.get_all(
				"Despatch Approval Line",
				filters={"parent": ex},
				pluck="batch_no",
				limit_page_length=0,
			)
			or []
		):
			key = _cstr(bn).strip().upper()
			if key:
				blocked.discard(key)
	return blocked


def _norm_despatch_text(val) -> str:
	return _cstr(val).strip().upper()


def _despatch_line_spec_match(
	roll_row,
	*,
	item_code: str = "",
	quality: str = "",
	color: str = "",
	gsm=None,
	width_inch=None,
) -> bool:
	"""True when an SPR/stock roll belongs to the clicked despatch planning line.

	Match quality / colour / GSM / width first. Item code is strict only when the
	roll has no usable width — mix-roll SPRs often stamp every cut with the parent
	FG item_code, so a 36″ board line must still see 36″ batches on that SPR.
	"""
	ic = _cstr(item_code)
	want_q = _norm_despatch_text(quality)
	want_c = _norm_despatch_text(color)
	want_gsm = cint(gsm or 0)
	want_w = flt(width_inch or 0)
	roll_ic = _cstr((roll_row or {}).get("item_code"))
	spec = _roll_spec_dict(roll_row or {}, roll_ic or ic)

	if want_gsm > 0:
		sg = cint(spec.get("gsm") or 0)
		if sg > 0 and sg != want_gsm:
			return False
	if want_w > 0:
		sw = flt(spec.get("width_inch") or 0)
		if sw > 0 and abs(sw - want_w) > 0.15:
			return False
	if want_q:
		sq = _norm_despatch_text(spec.get("quality"))
		if sq and sq != want_q:
			return False
	if want_c:
		sc = _norm_despatch_text(spec.get("color"))
		if sc and sc != want_c:
			return False

	if ic and roll_ic and roll_ic != ic:
		# Same SPR mix cut under a sibling FG item: allow when width matched.
		sw = flt(spec.get("width_inch") or 0)
		strong_width = want_w > 0 and sw > 0 and abs(sw - want_w) <= 0.15
		if not strong_width:
			return False
	return True


def _batch_fg_qty_map(batch_nos) -> dict[str, float]:
	"""Bulk on-hand qty for many batches (2 queries max per chunk, not 2 per batch)."""
	bns = list({_cstr(b) for b in (batch_nos or []) if _cstr(b)})
	out: dict[str, float] = {b: 0.0 for b in bns}
	if not bns:
		return out
	for chunk in _chunked(bns):
		ph = ", ".join(["%s"] * len(chunk))
		for row in (
			frappe.db.sql(
				f"""
				select batch_no, ifnull(sum(actual_qty), 0) as qty
				from `tabStock Ledger Entry`
				where batch_no in ({ph}) and ifnull(is_cancelled, 0) = 0
				group by batch_no
				""",
				tuple(chunk),
				as_dict=1,
			)
			or []
		):
			bn = _cstr(row.get("batch_no"))
			if bn:
				out[bn] = flt(row.get("qty"))
		missing = [b for b in chunk if flt(out.get(b)) <= 0.001]
		if not missing:
			continue
		ph2 = ", ".join(["%s"] * len(missing))
		for row in (
			frappe.db.sql(
				f"""
				select sbe.batch_no as batch_no, ifnull(sum(sle.actual_qty), 0) as qty
				from `tabStock Ledger Entry` sle
				inner join `tabSerial and Batch Entry` sbe
					on sbe.parent = sle.serial_and_batch_bundle
				where sbe.batch_no in ({ph2}) and ifnull(sle.is_cancelled, 0) = 0
				group by sbe.batch_no
				""",
				tuple(missing),
				as_dict=1,
			)
			or []
		):
			bn = _cstr(row.get("batch_no"))
			if bn and flt(out.get(bn)) <= 0.001:
				out[bn] = flt(row.get("qty"))
	return out


def _batch_fg_qty(batch_no):
	"""On-hand qty for a batch (SLE.batch_no or Serial/Batch Bundle path).

	Multi-item Bundle Stickers share one sticker ``…-Bn`` while FG may sit on
	roll-range child batches ``…-Bn-{min}-{max}`` — sum those when the bare
	``…-Bn`` ledger is empty.
	"""
	bn = _cstr(batch_no)
	if not bn:
		return 0.0
	cache = getattr(frappe.local, "_batch_fg_qty_cache", None)
	if isinstance(cache, dict) and bn in cache:
		return flt(cache.get(bn))
	direct = flt(
		frappe.db.sql(
			"""
			select ifnull(sum(actual_qty), 0)
			from `tabStock Ledger Entry`
			where batch_no = %s and ifnull(is_cancelled, 0) = 0
			""",
			(bn,),
		)[0][0]
	)
	if direct > 0.001:
		if isinstance(cache, dict):
			cache[bn] = direct
		return direct
	# Newer ERPNext often leaves SLE.batch_no blank and links via bundle.
	via_bundle = flt(
		frappe.db.sql(
			"""
			select ifnull(sum(sle.actual_qty), 0)
			from `tabStock Ledger Entry` sle
			inner join `tabSerial and Batch Entry` sbe
				on sbe.parent = sle.serial_and_batch_bundle
			where sbe.batch_no = %s and ifnull(sle.is_cancelled, 0) = 0
			""",
			(bn,),
		)[0][0]
	)
	qty = via_bundle
	# …-Bn sticker with FG on …-Bn-46-46 / …-Bn-47-52 (multi-item pack).
	if qty <= 0.001 and re.search(r"-B\d+$", bn):
		like = f"{bn}-%"
		qty = flt(
			frappe.db.sql(
				"""
				select ifnull(sum(actual_qty), 0)
				from `tabStock Ledger Entry`
				where batch_no like %s and ifnull(is_cancelled, 0) = 0
				""",
				(like,),
			)[0][0]
		)
		if qty <= 0.001:
			qty = flt(
				frappe.db.sql(
					"""
					select ifnull(sum(sle.actual_qty), 0)
					from `tabStock Ledger Entry` sle
					inner join `tabSerial and Batch Entry` sbe
						on sbe.parent = sle.serial_and_batch_bundle
					where sbe.batch_no like %s and ifnull(sle.is_cancelled, 0) = 0
					""",
					(like,),
				)[0][0]
			)
	if isinstance(cache, dict):
		cache[bn] = qty
	return qty


def _despatch_approval_queue_fieldname():
	if frappe.db.has_column("Despatch Approval", "custom_logistics_queue_idx"):
		return "custom_logistics_queue_idx"
	return None


def _despatch_pending_arrangement_history_key(from_company):
	return f"{DESPATCH_PENDING_ARRANGEMENT_HISTORY_KEY}::{_cstr(from_company)}"


def _load_despatch_pending_arrangement_history(from_company):
	key = _despatch_pending_arrangement_history_key(from_company)
	raw = frappe.defaults.get_global_default(key) or "[]"
	try:
		arr = json.loads(raw) if isinstance(raw, str) else (raw or [])
		return arr if isinstance(arr, list) else []
	except Exception:
		return []


def _save_despatch_pending_arrangement_history(from_company, snapshot):
	key = _despatch_pending_arrangement_history_key(from_company)
	history = _load_despatch_pending_arrangement_history(from_company)
	history.append(snapshot)
	if len(history) > 20:
		history = history[-20:]
	frappe.defaults.set_global_default(key, json.dumps(history))


def _despatch_queue_defaults_key(from_company, scope):
	prefix = DESPATCH_QUEUE_DEFAULTS_PENDING if scope == "pending" else DESPATCH_QUEUE_DEFAULTS_APPROVED
	return f"{prefix}::{_cstr(from_company)}"


def _load_despatch_queue_from_defaults(from_company, scope):
	raw = frappe.defaults.get_global_default(_despatch_queue_defaults_key(from_company, scope)) or "[]"
	try:
		arr = json.loads(raw) if isinstance(raw, str) else (raw or [])
		return [n for n in arr if _cstr(n)]
	except Exception:
		return []


def _save_despatch_queue_to_defaults(from_company, scope, approval_names):
	names = [n for n in (approval_names or []) if _cstr(n)]
	frappe.defaults.set_global_default(
		_despatch_queue_defaults_key(from_company, scope),
		json.dumps(names),
	)


def _order_approval_cards(cards, from_company, scope):
	"""Apply saved queue order (defaults + DB queue_idx fallback)."""
	items = list(cards or [])
	if not items:
		return items
	saved = _load_despatch_queue_from_defaults(from_company, scope)
	if saved:
		by_name = {c["name"]: c for c in items}
		ordered = [by_name[n] for n in saved if n in by_name]
		tail = [c for c in items if c["name"] not in saved]
		return ordered + tail
	items.sort(
		key=lambda a: (
			cint(a.get("queue_idx") or 0) or 9999,
			_cstr(a.get("creation")),
		)
	)
	return items


def _find_open_despatch_approval_for_club(from_company, clubbing_sheet):
	"""Reuse Pending/Approved (not fully despatched) DA for the same Clubbing Sheet."""
	club = _cstr(clubbing_sheet)
	fc = _cstr(from_company)
	if not club or not fc or not _has_da_club_field():
		return ""
	rows = frappe.get_all(
		"Despatch Approval",
		filters={
			"from_company": fc,
			"custom_clubbing_sheet": club,
			"status": ["in", ["Pending Approval", "Draft", "Approved"]],
		},
		fields=["name", "status", "delivery_note", "creation"],
		order_by="creation asc",
		limit_page_length=20,
	)
	for r in rows or []:
		name = _cstr(r.get("name"))
		if not name:
			continue
		# Skip fully despatched cards (all linked DNs submitted).
		dn_list = _sync_despatch_delivery_notes(name, persist=False)
		if dn_list:
			all_submitted = True
			for dn in dn_list:
				if not frappe.db.exists("Delivery Note", dn):
					all_submitted = False
					break
				if cint(frappe.db.get_value("Delivery Note", dn, "docstatus") or 0) < 1:
					all_submitted = False
					break
			if all_submitted:
				continue
		return name
	return ""


def _clubbing_sheets_for_party_codes(party_codes):
	"""Map party/order code → Clubbing Sheet name(s) from Clubbing Sheet Item rows."""
	codes = sorted({_cstr(c).strip() for c in (party_codes or []) if _cstr(c).strip()})
	out = {}
	if not codes or not frappe.db.exists("DocType", "Clubbing Sheet Item"):
		return out
	code_cols = [
		c
		for c in ("party_code", "order_code", "custom_party_code", "custom_order_code")
		if frappe.db.has_column("Clubbing Sheet Item", c)
	]
	if not code_cols:
		return out
	# Prefer submitted clubs; fall back to any draft that still stamps planning.
	parent_filter = ""
	if frappe.db.exists("DocType", "Clubbing Sheet") and frappe.db.has_column("Clubbing Sheet", "docstatus"):
		parent_filter = " and ifnull(cs.docstatus, 0) < 2"
	or_parts = " or ".join([f"ifnull(csi.`{c}`, '') = %s" for c in code_cols])
	# For each party code, match against any code column.
	for code in codes:
		params = tuple([code] * len(code_cols))
		rows = frappe.db.sql(
			f"""
			select distinct csi.parent
			from `tabClubbing Sheet Item` csi
			inner join `tabClubbing Sheet` cs on cs.name = csi.parent
			where ({or_parts}){parent_filter}
			order by cs.modified desc
			limit 5
			""",
			params,
			as_dict=True,
		)
		out[code] = [_cstr(r.parent) for r in (rows or []) if _cstr(r.get("parent"))]
	return out


# Split Rolls stamps this on the new Despatch Approval so Kanban will NOT
# re-infer the original Clubbing Sheet from party/planning rows and merge cards.
_STANDALONE_CLUB_PREFIX = "__standalone__:"


def _is_standalone_club(club_id):
	return _cstr(club_id).startswith(_STANDALONE_CLUB_PREFIX)


def _standalone_club_for(da_name):
	return f"{_STANDALONE_CLUB_PREFIX}{_cstr(da_name)}"


def _fill_club_order_loading_sequences(order_map, preferred_club=None, force=False):
	"""Fill order_map loading_sequence from Clubbing Sheet Item rows.

	Used for Split Rolls / standalone cards where Despatch Approval Line stamps
	were never copied, but the orders still belong to a submitted club.

	When ``preferred_club`` is set (or ``force``), Clubbing Sheet values win over
	stale Despatch Approval Line stamps (e.g. Full Load left from Vehicle 1 after
	re-club onto a Part Load sheet with Outside).
	"""
	if not order_map or not frappe.db.exists("DocType", "Clubbing Sheet Item"):
		return
	club = _cstr(preferred_club)
	overwrite = bool(force or (club and not _is_standalone_club(club)))
	need = [
		_cstr(pc)
		for pc, om in (order_map or {}).items()
		if _cstr(pc) and (overwrite or not _cstr((om or {}).get("loading_sequence")))
	]
	if not need:
		return
	if not club or _is_standalone_club(club):
		party_clubs = _clubbing_sheets_for_party_codes(need)
		union = []
		for pc in need:
			for c in party_clubs.get(pc) or []:
				if c and c not in union and not _is_standalone_club(c):
					union.append(c)
		if len(union) == 1:
			club = union[0]
		elif len(union) > 1:
			# Prefer the club that covers the most of this card's orders.
			best, best_n = "", -1
			for c in union:
				covered = sum(1 for pc in need if c in (party_clubs.get(pc) or []))
				if covered > best_n:
					best, best_n = c, covered
			club = best
	if not club or _is_standalone_club(club):
		return
	if not frappe.db.exists("Clubbing Sheet", club):
		return
	rows = frappe.get_all(
		"Clubbing Sheet Item",
		filters={"parent": club},
		fields=["party_code", "loading_sequence", "idx"],
		order_by="idx asc",
		limit_page_length=500,
	) or []
	by_pc = {}
	for r in rows:
		pc = _cstr(r.get("party_code"))
		seq = _cstr(r.get("loading_sequence"))
		if pc and seq and pc not in by_pc:
			by_pc[pc] = seq
	for pc, om in order_map.items():
		seq = by_pc.get(_cstr(pc))
		if not seq:
			continue
		if overwrite or not _cstr(om.get("loading_sequence")):
			om["loading_sequence"] = seq


def _apply_club_transport_to_card(card, transport_by_club=None):
	"""Copy Clubbing Sheet vehicle / driver / trip onto a kanban card.

	Always refresh from the live Clubbing Sheet so an Update → edit vehicle →
	Submit cycle shows the new number on the card (not a stale first stamp).
	"""
	if not card or card.get("kanban_standalone"):
		return card
	club = _cstr(card.get("clubbing_sheet"))
	if not club or _is_standalone_club(club):
		return card
	transport_by_club = transport_by_club or {}
	transport = transport_by_club.get(club)
	if transport is None:
		transport = (_clubbing_sheet_transport_fields([club]) or {}).get(club) or {}
		transport_by_club[club] = transport
	if not transport:
		return card
	if _cstr(transport.get("vehicle_no")):
		card["vehicle_no"] = transport.get("vehicle_no")
	if _cstr(transport.get("driver")):
		card["driver"] = transport.get("driver")
	if _cstr(transport.get("driver_name")) or _cstr(transport.get("driver")):
		card["driver_name"] = transport.get("driver_name") or transport.get("driver")
	if _cstr(transport.get("driver_ph_no")):
		card["driver_ph_no"] = transport.get("driver_ph_no")
	if _cstr(transport.get("trip_id")):
		card["trip_id"] = transport.get("trip_id")
	# Always refresh remarks (including clear when Clubbing Sheet remarks emptied).
	card["remarks"] = _cstr(transport.get("remarks"))
	return card


def _normalize_card_clubbing_sheet(cards):
	"""Stamp missing clubbing_sheet on cards when party codes belong to a known club.

	Handles split Despatch Approvals where only one DA got custom_clubbing_sheet filled,
	but sibling orders were clubbed on the same Clubbing Sheet.

	Skips Split Rolls standalone cards — those must stay as their own Kanban card.
	"""
	items = list(cards or [])
	if not items:
		return items
	# Collect clubs already present on cards (ignore standalone markers).
	known_clubs = {
		_cstr(c.get("clubbing_sheet"))
		for c in items
		if _cstr(c.get("clubbing_sheet")) and not _is_standalone_club(c.get("clubbing_sheet"))
	}
	# Party → clubs from Clubbing Sheet Item.
	all_codes = []
	for c in items:
		if c.get("kanban_standalone") or _is_standalone_club(c.get("clubbing_sheet")):
			continue
		for pc in (_cstr(c.get("order_codes_label")) or "").split(","):
			pc = pc.strip()
			if pc:
				all_codes.append(pc)
		for ord_row in c.get("club_orders") or []:
			pc = _cstr(ord_row.get("party_code"))
			if pc:
				all_codes.append(pc)
	party_clubs = _clubbing_sheets_for_party_codes(all_codes)

	# If any card already has a club, prefer that when party codes map to it.
	for c in items:
		if c.get("kanban_standalone") or _is_standalone_club(c.get("clubbing_sheet")):
			# Keep standalone cards isolated (empty clubbing on the card dict).
			c["clubbing_sheet"] = ""
			c["kanban_standalone"] = True
			continue
		if _cstr(c.get("clubbing_sheet")):
			continue
		codes = []
		for pc in (_cstr(c.get("order_codes_label")) or "").split(","):
			pc = pc.strip()
			if pc:
				codes.append(pc)
		if not codes:
			for ord_row in c.get("club_orders") or []:
				pc = _cstr(ord_row.get("party_code"))
				if pc:
					codes.append(pc)
		candidates = []
		for pc in codes:
			for club in party_clubs.get(pc) or []:
				if club and club not in candidates and not _is_standalone_club(club):
					candidates.append(club)
		# Only auto-stamp when the party maps to exactly one Clubbing Sheet.
		# Do NOT prefer a sibling card's club when multiple sheets share the
		# order (Split Rolls → Vehicle 2): that wrongly moved the scanned/
		# original DA onto the new sheet (e.g. K26120 CS/0080 → CS/0086).
		picked = candidates[0] if len(candidates) == 1 else ""
		if picked:
			c["clubbing_sheet"] = picked
			known_clubs.add(picked)

	# After club ids are resolved, always backfill vehicle / driver / trip from CS.
	transport_cache = {}
	for c in items:
		_apply_club_transport_to_card(c, transport_cache)
	return items


def _unify_cards_sharing_trip_id(items):
	"""Same Trip ID + same vehicle = one truck → one kanban card.

	Trip IDs are reused across days/vehicles (e.g. many sheets share ``123``),
	so never merge on trip alone when vehicles differ — that wrongly clubs
	separate Clubbing Sheets (K26112 vs older trip-123 loads, etc.).
	"""
	by_key = {}
	for c in items:
		trip = _cstr(c.get("trip_id")).strip()
		if not trip:
			continue
		vehicle = _cstr(c.get("vehicle_no")).strip().upper().replace(" ", "")
		# Without a vehicle, keep the card on its own club — do not guess.
		if not vehicle:
			continue
		by_key.setdefault((trip, vehicle), []).append(c)
	for _key, group in by_key.items():
		if len(group) < 2:
			continue
		# Canonical club = most scan lines / earliest creation among those with a club id.
		ranked = sorted(
			group,
			key=lambda c: (
				-cint(c.get("scan_line_total") or 0),
				0 if _cstr(c.get("clubbing_sheet")) else 1,
				_cstr(c.get("creation")),
			),
		)
		canonical_club = _cstr(ranked[0].get("clubbing_sheet"))
		if not canonical_club:
			continue
		for c in group:
			c["clubbing_sheet"] = canonical_club
	return items


def _merge_kanban_cards_by_clubbing_sheet(cards):
	"""One Clubbing Sheet (or shared Trip ID) → one Logistics Kanban card."""
	items = _unify_cards_sharing_trip_id(_normalize_card_clubbing_sheet(list(cards or [])))
	if len(items) < 2:
		return items
	grouped = {}
	order = []
	for card in items:
		club = _cstr(card.get("clubbing_sheet"))
		trip = _cstr(card.get("trip_id"))
		if club:
			key = f"club::{club}"
		elif trip:
			key = f"trip::{trip}"
		else:
			key = f"da::{_cstr(card.get('name'))}"
		if key not in grouped:
			grouped[key] = []
			order.append(key)
		grouped[key].append(card)

	merged = []
	for key in order:
		parts = grouped[key]
		if len(parts) == 1 or not key.startswith("club::"):
			merged.append(parts[0])
			continue
		# Prefer Approved over Pending; then earliest creation; keep primary name for actions.
		parts_sorted = sorted(
			parts,
			key=lambda c: (
				0 if _cstr(c.get("status")) == "Approved" else 1,
				_cstr(c.get("creation")),
				_cstr(c.get("name")),
			),
		)
		primary = dict(parts_sorted[0])
		linked = [_cstr(c.get("name")) for c in parts_sorted if _cstr(c.get("name"))]
		primary["linked_approvals"] = linked
		# Merge order / scan progress across all DAs for this club.
		order_map = {}
		for c in parts_sorted:
			for ord_row in c.get("club_orders") or []:
				pc = _cstr(ord_row.get("party_code"))
				if not pc:
					continue
				om = order_map.setdefault(
					pc,
					{
						"party_code": pc,
						"customer_name": _cstr(ord_row.get("customer_name")),
						"loading_sequence": _cstr(ord_row.get("loading_sequence")),
						"club_load_order": cint(ord_row.get("club_load_order") or 0),
						"total": 0,
						"scanned": 0,
					},
				)
				om["total"] += cint(ord_row.get("total") or 0)
				om["scanned"] += cint(ord_row.get("scanned") or 0)
				if not om["loading_sequence"]:
					om["loading_sequence"] = _cstr(ord_row.get("loading_sequence"))
				if not om["club_load_order"]:
					om["club_load_order"] = cint(ord_row.get("club_load_order") or 0)
				if _cstr(ord_row.get("customer_name")) and not om["customer_name"]:
					om["customer_name"] = _cstr(ord_row.get("customer_name"))
		primary["club_orders"] = sorted(
			order_map.values(),
			key=lambda o: (
				_despatch_position_load_rank(o.get("loading_sequence")),
				cint(o.get("club_load_order") or 0) or 9999,
				_cstr(o.get("party_code")),
			),
		)
		codes = []
		for c in parts_sorted:
			for pc in (_cstr(c.get("order_codes_label")) or "").split(","):
				pc = pc.strip()
				if pc and pc not in codes:
					codes.append(pc)
		primary["order_codes_label"] = ", ".join(codes)
		primary["scanned_total"] = sum(cint(c.get("scanned_total") or 0) for c in parts_sorted)
		primary["scan_line_total"] = sum(cint(c.get("scan_line_total") or 0) for c in parts_sorted)
		primary["line_count"] = sum(cint(c.get("line_count") or 0) for c in parts_sorted)
		primary["roll_count"] = sum(cint(c.get("roll_count") or 0) for c in parts_sorted)
		primary["qty_total"] = round(sum(flt(c.get("qty_total") or 0) for c in parts_sorted), 3)
		primary["fg_gap"] = sum(cint(c.get("fg_gap") or 0) for c in parts_sorted)
		# Prefer first non-empty gap detail; UI only needs the headline count.
		primary["fg_gap_detail"] = next(
			(c.get("fg_gap_detail") for c in parts_sorted if c.get("fg_gap_detail")),
			[],
		)
		primary["scan_complete"] = (
			primary["scan_line_total"] > 0 and primary["scanned_total"] >= primary["scan_line_total"]
		)
		# Badge: SCAN LOAD if any part is loading / incomplete scan; else primary status.
		if any(_cstr(c.get("card_status")) == "Draft DN" for c in parts_sorted):
			primary["card_status"] = "Draft DN"
		elif primary["scan_complete"] and _cstr(primary.get("status")) == "Approved":
			primary["card_status"] = primary.get("card_status") or "Approved"
		elif any(cint(c.get("scanned_total") or 0) > 0 for c in parts_sorted) and not primary["scan_complete"]:
			# Keep visual "in progress" feel for partial club scans.
			primary["card_status"] = primary.get("card_status") or "Approved"
		# Transport: first non-empty wins.
		for fld in ("vehicle_no", "driver", "driver_name", "driver_ph_no"):
			if not _cstr(primary.get(fld)):
				for c in parts_sorted:
					if _cstr(c.get(fld)):
						primary[fld] = c.get(fld)
						break
		# Delivery Notes: union across linked DAs, but only for this card's orders.
		dn_seen = set()
		dn_list = []
		for c in parts_sorted:
			for dn in c.get("delivery_notes") or []:
				dn = _cstr(dn)
				if dn and dn not in dn_seen:
					dn_seen.add(dn)
					dn_list.append(dn)
			header_dn = _cstr(c.get("delivery_note"))
			if header_dn and header_dn not in dn_seen:
				dn_seen.add(header_dn)
				dn_list.append(header_dn)
		card_pcs = [
			_cstr(o.get("party_code"))
			for o in (primary.get("club_orders") or [])
			if _cstr(o.get("party_code"))
		]
		if not card_pcs:
			card_pcs = [
				p.strip()
				for p in (_cstr(primary.get("order_codes_label")) or "").split(",")
				if p.strip()
			]
		dn_list = _filter_dns_for_party_codes(dn_list, card_pcs)
		primary["delivery_notes"] = dn_list
		primary["delivery_note"] = dn_list[0] if dn_list else _cstr(primary.get("delivery_note"))
		any_draft = False
		all_submitted = bool(dn_list)
		dn_docstatus = 0
		for dn in dn_list:
			if not frappe.db.exists("Delivery Note", dn):
				all_submitted = False
				continue
			ds = cint(frappe.db.get_value("Delivery Note", dn, "docstatus") or 0)
			if ds >= 1:
				dn_docstatus = max(dn_docstatus, 1)
			else:
				all_submitted = False
				any_draft = True
		primary["dn_docstatus"] = dn_docstatus
		primary["all_dns_submitted"] = bool(dn_list and all_submitted)
		primary["has_draft_dns"] = bool(any_draft)
		if any_draft:
			primary["card_status"] = "Draft DN"
		elif dn_list and all_submitted and _cstr(primary.get("status")) == "Approved":
			primary["card_status"] = "Despatched"
		# Load session: prefer running/paused from any part.
		for c in parts_sorted:
			sess = c.get("load_session") or {}
			if isinstance(sess, dict) and _cstr(sess.get("status")) in ("running", "paused"):
				primary["load_session"] = sess
				primary["name"] = _cstr(c.get("name")) or primary["name"]
				break
		merged.append(primary)
	return merged


def _despatch_status_blocks_request(status):
	"""Block only in-flight requests — allow balance despatch after Approved/Despatched.

	Batches already on a non-rejected Despatch Approval stay reserved via
	`_batches_reserved_on_despatch`, so operators can submit remaining rolls.
	"""
	st = _cstr(status).strip().lower()
	if not st:
		return False
	if st == "rejected":
		return False
	# Pending / Draft / Draft DN = request still open — finish or reject first.
	# Approved / Despatched = prior lot done — allow another request for balance.
	if st in {"pending approval", "draft", "draft dn"}:
		return True
	return False


def _has_pt_club_fields():
	return frappe.db.has_column("Planning Table", "custom_clubbing_sheet")


def _has_da_club_field():
	return frappe.db.has_column("Despatch Approval", "custom_clubbing_sheet")


def _has_dal_scan_field():
	return frappe.db.has_column("Despatch Approval Line", "custom_scanned")


def _has_da_lane_date_field():
	return frappe.db.has_column("Despatch Approval", "custom_despatch_lane_date")


def _despatch_lane_date(da):
	"""Stable logistics lane date — not bumped when DN links change."""
	if isinstance(da, dict):
		if _has_da_lane_date_field():
			ld = _cstr(da.get("custom_despatch_lane_date"))[:10]
			if ld:
				return ld
		return _cstr(da.get("creation"))[:10]
	if _has_da_lane_date_field():
		ld = _cstr(getattr(da, "custom_despatch_lane_date", None) or "")[:10]
		if ld:
			return ld
	return _cstr(getattr(da, "creation", None) or "")[:10]


def _set_despatch_lane_date(da_name, lane_date, update_modified=False):
	if not _has_da_lane_date_field() or not da_name:
		return
	frappe.db.set_value(
		"Despatch Approval",
		da_name,
		"custom_despatch_lane_date",
		getdate(lane_date),
		update_modified=update_modified,
	)


def _club_fields_for_ptrs(ptrs):
	"""Map Planning Table name → clubbing_sheet / loading_sequence / load_order / despatch_customer."""
	names = [_cstr(p) for p in (ptrs or []) if _cstr(p) and not _cstr(p).startswith("sprgrp:")]
	out = {}
	if not names or not _has_pt_club_fields():
		return out
	placeholders = ", ".join(["%s"] * len(names))
	cols = ["name", "custom_clubbing_sheet"]
	if frappe.db.has_column("Planning Table", "custom_loading_sequence"):
		cols.append("custom_loading_sequence")
	if frappe.db.has_column("Planning Table", "custom_club_load_order"):
		cols.append("custom_club_load_order")
	if frappe.db.has_column("Planning Table", "custom_despatch_customer"):
		cols.append("custom_despatch_customer")
	if frappe.db.has_column("Planning Table", "custom_despatch_sales_order"):
		cols.append("custom_despatch_sales_order")
	rows = frappe.db.sql(
		f"select {', '.join(cols)} from `tabPlanning Table` where name in ({placeholders})",
		tuple(names),
		as_dict=True,
	)
	for r in rows or []:
		out[_cstr(r.name)] = {
			"clubbing_sheet": _cstr(r.get("custom_clubbing_sheet")),
			"loading_sequence": _cstr(r.get("custom_loading_sequence")),
			"club_load_order": cint(r.get("custom_club_load_order") or 0),
			"despatch_customer": _cstr(r.get("custom_despatch_customer")),
			"despatch_sales_order": _cstr(r.get("custom_despatch_sales_order")),
		}
	return out


def _parse_delivery_notes_json(raw):
	try:
		arr = json.loads(raw) if isinstance(raw, str) else (raw or [])
		if isinstance(arr, list):
			return [_cstr(x) for x in arr if _cstr(x)]
	except Exception:
		pass
	return []


def _save_delivery_notes_json(da_name, names):
	if not frappe.db.has_column("Despatch Approval", "custom_delivery_notes"):
		return
	frappe.db.set_value(
		"Despatch Approval",
		da_name,
		"custom_delivery_notes",
		json.dumps([_cstr(n) for n in (names or []) if _cstr(n)]),
		update_modified=False,
	)


def _collect_despatch_delivery_note_names(da):
	"""Merge custom_delivery_notes JSON + delivery_note header (dict or doc)."""
	names = []
	seen = set()
	if isinstance(da, dict):
		raw = da.get("custom_delivery_notes")
		header = _cstr(da.get("delivery_note"))
	else:
		raw = getattr(da, "custom_delivery_notes", None)
		header = _cstr(getattr(da, "delivery_note", None))
	for nm in ([header] if header else []) + _parse_delivery_notes_json(raw or ""):
		nm = _cstr(nm)
		if nm and nm not in seen:
			seen.add(nm)
			names.append(nm)
	return names


def _active_delivery_note_names(names):
	active = []
	for nm in names or []:
		if not frappe.db.exists("Delivery Note", nm):
			continue
		ds = cint(frappe.db.get_value("Delivery Note", nm, "docstatus") or 0)
		if ds < 2:
			active.append(nm)
	return active


def _sync_despatch_delivery_notes(despatch_approval, persist=False):
	"""Drop deleted/cancelled DN refs so Create DN works again after delete."""
	if isinstance(despatch_approval, dict):
		da_dict = despatch_approval
		da_name = da_dict.get("name")
	elif isinstance(despatch_approval, str):
		da_name = despatch_approval
		da_dict = frappe.get_doc("Despatch Approval", da_name).as_dict()
	else:
		da_name = despatch_approval.name
		da_dict = despatch_approval.as_dict()

	stored = _parse_delivery_notes_json(da_dict.get("custom_delivery_notes") or "")
	all_names = _collect_despatch_delivery_note_names(da_dict)
	active = _active_delivery_note_names(all_names)

	if persist and da_name:
		primary = active[0] if active else ""
		cur_primary = _cstr(da_dict.get("delivery_note"))
		if active != stored or cur_primary != primary:
			_save_delivery_notes_json(da_name, active)
			if cur_primary != primary:
				frappe.db.set_value(
					"Despatch Approval",
					da_name,
					"delivery_note",
					primary,
					update_modified=False,
				)
	return active


def _despatch_approvals_referencing_dn(dn_name):
	"""Despatch Approvals that link to this Delivery Note (header or JSON list)."""
	dn_name = _cstr(dn_name).strip()
	if not dn_name:
		return []
	found = set()
	rows = frappe.db.sql(
		"""
		select name from `tabDespatch Approval`
		where delivery_note = %s
		""",
		dn_name,
		as_dict=True,
	) or []
	for r in rows:
		found.add(r.name)
	if frappe.db.has_column("Despatch Approval", "custom_delivery_notes"):
		extra = frappe.db.sql(
			"""
			select name from `tabDespatch Approval`
			where ifnull(custom_delivery_notes, '') like %s
			""",
			f'%"{dn_name}"%',
			as_dict=True,
		) or []
		for r in extra:
			found.add(r.name)
	return sorted(found)


def _despatch_approval_has_submitted_dn(da_name):
	"""True if any linked Delivery Note on this approval is submitted."""
	if not da_name or not frappe.db.exists("Despatch Approval", da_name):
		return False
	row = frappe.db.get_value(
		"Despatch Approval",
		da_name,
		["delivery_note", "custom_delivery_notes"],
		as_dict=True,
	)
	if not row:
		return False
	names = _active_delivery_note_names(_collect_despatch_delivery_note_names(row))
	for nm in names:
		if cint(frappe.db.get_value("Delivery Note", nm, "docstatus") or 0) >= 1:
			return True
	return False


def _remove_dn_from_despatch_approval(da_name, dn_name):
	"""Unlink one Delivery Note from Despatch Approval and refresh planning status."""
	dn_name = _cstr(dn_name).strip()
	if not da_name or not dn_name or not frappe.db.exists("Despatch Approval", da_name):
		return False
	da = frappe.get_doc("Despatch Approval", da_name)
	current = _sync_despatch_delivery_notes(da, persist=False)
	if dn_name not in current:
		return False
	remaining = [n for n in current if n != dn_name]
	_save_delivery_notes_json(da_name, remaining)
	primary = remaining[0] if remaining else ""
	if _cstr(da.delivery_note) != primary:
		frappe.db.set_value(
			"Despatch Approval", da_name, "delivery_note", primary, update_modified=False
		)
	for ln in da.lines or []:
		ptr = _cstr(ln.planning_table_row)
		if ptr:
			update_planning_row_despatch_status(ptr)
	return True


def _sync_psi_despatch_fields(pt_name, updates):
	if not updates or not frappe.db.table_exists("Planning sheet Item"):
		return
	pt = frappe.db.get_value(
		"Planning Table",
		pt_name,
		["item_code", "sales_order_item", "so_item", "parent", "source_item"],
		as_dict=True,
	)
	if not pt:
		return
	psi = _cstr(pt.get("source_item"))
	if not psi or not frappe.db.exists("Planning sheet Item", psi):
		soik = _cstr(pt.get("sales_order_item") or pt.get("so_item"))
		filters = {"parent": pt.parent, "item_code": pt.item_code}
		if soik and frappe.db.has_column("Planning sheet Item", "sales_order_item"):
			filters["sales_order_item"] = soik
		elif soik and frappe.db.has_column("Planning sheet Item", "so_item"):
			filters["so_item"] = soik
		psi = frappe.db.get_value("Planning sheet Item", filters, "name")
	if psi:
		frappe.db.set_value("Planning sheet Item", psi, updates, update_modified=False)


def update_planning_row_despatch_status(ptr):
	"""Mirror active despatch approval state onto Planning Table + Planning sheet Item."""
	ptr = _cstr(ptr)
	if not ptr or not frappe.db.exists("Planning Table", ptr):
		return
	rows = frappe.db.sql(
		"""
		select da.name, da.status, da.delivery_note
		from `tabDespatch Approval Line` dl
		inner join `tabDespatch Approval` da on da.name = dl.parent
		where dl.planning_table_row = %s and ifnull(da.status, '') != 'Rejected'
		group by da.name, da.status, da.delivery_note
		order by da.modified desc
		""",
		ptr,
		as_dict=1,
	)
	if not rows:
		updates = {"custom_despatch_status": "", "custom_despatch_approval": ""}
	else:
		statuses = [_cstr(r.get("status")) for r in rows]
		approval = _cstr(rows[0].get("name"))
		if any(s in ("Pending Approval", "Draft") for s in statuses):
			final_status = "Pending Approval"
			for r in rows:
				if r.get("status") in ("Pending Approval", "Draft"):
					approval = _cstr(r.get("name"))
					break
		elif any(s == "Approved" for s in statuses):
			final_status = "Approved"
			for r in rows:
				if r.get("status") == "Approved":
					approval = _cstr(r.get("name"))
					if _despatch_approval_has_submitted_dn(approval):
						final_status = "Despatched"
					break
		else:
			final_status = statuses[0] or ""
		updates = {"custom_despatch_status": final_status, "custom_despatch_approval": approval}
	if frappe.db.has_column("Planning Table", "custom_despatch_status"):
		frappe.db.set_value("Planning Table", ptr, updates, update_modified=False)
	_sync_psi_despatch_fields(ptr, updates)


def _resolved_planning_row_despatch_status(ptr, fallback_status=""):
	ptr = _cstr(ptr)
	if not ptr or not frappe.db.has_column("Planning Table", "custom_despatch_status"):
		return _cstr(fallback_status)
	row = frappe.db.get_value(
		"Planning Table",
		ptr,
		["custom_despatch_status", "custom_despatch_approval"],
		as_dict=True,
	)
	if not row:
		return _cstr(fallback_status)
	status = _cstr(row.get("custom_despatch_status") or fallback_status)
	if not status:
		live_rows = frappe.db.sql(
			"""
			select da.status
			from `tabDespatch Approval Line` dl
			inner join `tabDespatch Approval` da on da.name = dl.parent
			where dl.planning_table_row = %s and ifnull(da.status, '') != 'Rejected'
			order by da.modified desc
			limit 1
			""",
			ptr,
			as_dict=1,
		)
		if live_rows:
			update_planning_row_despatch_status(ptr)
			status = _cstr(
				frappe.db.get_value("Planning Table", ptr, "custom_despatch_status") or live_rows[0].get("status")
			)
	approval = _cstr(row.get("custom_despatch_approval"))
	if approval and frappe.db.exists("Despatch Approval", approval):
		live = _cstr(frappe.db.get_value("Despatch Approval", approval, "status"))
		if live == "Rejected":
			update_planning_row_despatch_status(ptr)
			return _cstr(
				frappe.db.get_value("Planning Table", ptr, "custom_despatch_status") or ""
			)
		if live and live != status:
			status = live
	return status


def _stamp_planning_rows_for_despatch_request(approval_name):
	da = frappe.get_doc("Despatch Approval", approval_name)
	for ln in da.lines or []:
		if ln.planning_table_row:
			update_planning_row_despatch_status(ln.planning_table_row)


def _pending_approval_names_sorted(from_company):
	qf = _despatch_approval_queue_fieldname()
	fields = ["name", "status", "creation"]
	if qf:
		fields.append(qf)
	rows = frappe.get_all(
		"Despatch Approval",
		filters={"from_company": _cstr(from_company), "status": ["in", ["Pending Approval", "Draft"]]},
		fields=fields,
		order_by="modified desc",
		limit_page_length=200,
	)
	rows.sort(
		key=lambda a: (
			cint(a.get(qf) or 0) or 9999 if qf else 9999,
			_cstr(a.get("creation")),
		)
	)
	return [_cstr(r.name) for r in rows if _cstr(r.name)]


def _apply_despatch_pending_queue(from_company, approval_names):
	qf = _despatch_approval_queue_fieldname()
	if not qf:
		return 0
	fc = _cstr(from_company)
	names = [n for n in (approval_names or []) if _cstr(n)]
	updated = 0
	for idx, name in enumerate(names, start=1):
		if not frappe.db.exists("Despatch Approval", name):
			continue
		st = _cstr(frappe.db.get_value("Despatch Approval", name, "status"))
		if st not in ("Pending Approval", "Draft"):
			continue
		if fc and _cstr(frappe.db.get_value("Despatch Approval", name, "from_company")) != fc:
			continue
		frappe.db.set_value("Despatch Approval", name, qf, idx, update_modified=False)
		updated += 1
	_save_despatch_queue_to_defaults(fc, "pending", names)
	frappe.db.commit()
	return updated


def _approved_approval_names_sorted(from_company):
	qf = _despatch_approval_queue_fieldname()
	fields = ["name", "status", "creation"]
	if qf:
		fields.append(qf)
	rows = frappe.get_all(
		"Despatch Approval",
		filters={"from_company": _cstr(from_company), "status": "Approved"},
		fields=fields,
		order_by="modified desc",
		limit_page_length=200,
	)
	rows.sort(
		key=lambda a: (
			cint(a.get(qf) or 0) or 9999 if qf else 9999,
			_cstr(a.get("creation")),
		)
	)
	return [_cstr(r.name) for r in rows if _cstr(r.name)]


def _apply_despatch_approved_queue(from_company, approval_names):
	qf = _despatch_approval_queue_fieldname()
	fc = _cstr(from_company)
	names = [n for n in (approval_names or []) if _cstr(n)]
	updated = 0
	for idx, name in enumerate(names, start=1):
		if not frappe.db.exists("Despatch Approval", name):
			continue
		if _cstr(frappe.db.get_value("Despatch Approval", name, "status")) != "Approved":
			continue
		if fc and _cstr(frappe.db.get_value("Despatch Approval", name, "from_company")) != fc:
			continue
		if qf:
			frappe.db.set_value("Despatch Approval", name, qf, idx, update_modified=False)
		updated += 1
	_save_despatch_queue_to_defaults(fc, "approved", names)
	frappe.db.commit()
	return updated


def _resolve_customer(customer_name):
	cn = _cstr(customer_name)
	if not cn:
		return ""
	if frappe.db.exists("Customer", cn):
		return cn
	found = frappe.db.get_value("Customer", {"customer_name": cn}, "name")
	return found or ""


@frappe.whitelist()
def get_despatch_company_cards(
	from_company=None,
	view_scope=None,
	date=None,
	week=None,
	month=None,
	order_code=None,
):
	"""Company cards for despatch mode with pending/approved approval chips.

	Board load is read-only and batch-oriented: no DN persist writes, no per-card
	FG gap scans (those made Daily/Monthly kanban multi-minute).
	"""
	ensure_loading_fields()
	fc = _cstr(from_company)
	companies = get_logistics_companies()
	oc = _cstr(order_code).strip().lower()
	out = []
	for c in companies:
		name = c["name"]
		if fc and name != fc:
			continue
		filters = {"from_company": name}
		if oc:
			pass
		qf = _despatch_approval_queue_fieldname()
		approval_fields = ["name", "status", "delivery_note", "modified", "creation"]
		if qf:
			approval_fields.append(qf)
		if _has_da_club_field():
			approval_fields.append("custom_clubbing_sheet")
		if frappe.db.has_column("Despatch Approval", "custom_delivery_notes"):
			approval_fields.append("custom_delivery_notes")
		if _has_da_lane_date_field():
			approval_fields.append("custom_despatch_lane_date")
		for load_fn in LOAD_VALUE_FIELDS:
			if frappe.db.has_column("Despatch Approval", load_fn):
				approval_fields.append(load_fn)
		approvals = frappe.get_all(
			"Despatch Approval",
			filters=filters,
			fields=approval_fields,
			order_by="modified desc",
			limit_page_length=80,
		)
		# Date-filter first so we never enrich out-of-scope cards.
		scoped = []
		for a in approvals or []:
			despatch_date = _despatch_lane_date(a)
			if not _transfer_date_in_scope(despatch_date, view_scope, date, week, month):
				continue
			row = frappe._dict(a)
			row["_lane_date"] = despatch_date
			scoped.append(row)

		# One lines query for all scoped approvals (avoids N+1 get_all per DA).
		line_fields = ["parent", "party_code", "customer_name", "item_code", "qty", "batch_no", "name"]
		if frappe.db.has_column("Despatch Approval Line", "planning_table_row"):
			line_fields.append("planning_table_row")
		if frappe.db.has_column("Despatch Approval Line", "custom_loading_sequence"):
			line_fields.append("custom_loading_sequence")
		if frappe.db.has_column("Despatch Approval Line", "custom_club_load_order"):
			line_fields.append("custom_club_load_order")
		if _has_dal_scan_field():
			line_fields.append("custom_scanned")
		lines_by_parent = {}
		if scoped:
			all_lines = frappe.get_all(
				"Despatch Approval Line",
				filters={"parent": ["in", [a.name for a in scoped]]},
				fields=line_fields,
				limit_page_length=0,
			) or []
			for ln in all_lines:
				lines_by_parent.setdefault(_cstr(ln.get("parent")), []).append(ln)

		club_ids_for_transport = []
		if _has_da_club_field():
			club_ids_for_transport = [
				_cstr(a.get("custom_clubbing_sheet"))
				for a in scoped
				if _cstr(a.get("custom_clubbing_sheet"))
			]
		club_transport = _clubbing_sheet_transport_fields(club_ids_for_transport)
		enriched = []
		for da in scoped:
			despatch_date = da.get("_lane_date") or _despatch_lane_date(da)
			lines = lines_by_parent.get(da.name, [])
			codes = []
			customers = []
			items = set()
			batches = set()
			order_map = {}
			scanned_total = 0
			line_total = 0
			for ln in lines:
				pc = _cstr(ln.get("party_code"))
				if pc and pc not in codes:
					codes.append(pc)
				cn = _cstr(ln.get("customer_name"))
				if cn and cn not in customers:
					customers.append(cn)
				ic = _cstr(ln.get("item_code"))
				if ic:
					items.add(ic)
				bn = _cstr(ln.get("batch_no"))
				if bn:
					batches.add(bn)
				line_total += 1
				scanned = cint(ln.get("custom_scanned") or 0)
				if scanned:
					scanned_total += 1
				if pc:
					om = order_map.setdefault(
						pc,
						{
							"party_code": pc,
							"customer_name": cn,
							"loading_sequence": _cstr(ln.get("custom_loading_sequence")),
							"club_load_order": cint(ln.get("custom_club_load_order") or 0),
							"total": 0,
							"scanned": 0,
						},
					)
					om["total"] += 1
					om["scanned"] += scanned
					if not om["loading_sequence"]:
						om["loading_sequence"] = _cstr(ln.get("custom_loading_sequence"))
					if not om["club_load_order"]:
						om["club_load_order"] = cint(ln.get("custom_club_load_order") or 0)
					if cn and not om["customer_name"]:
						om["customer_name"] = cn
			if oc and not any(oc in _cstr(x).lower() for x in codes):
				continue
			total_qty = round(sum(flt(ln.get("qty")) for ln in lines), 3)
			# Board load: never persist — writes here locked the site for minutes.
			dn_list = _sync_despatch_delivery_notes(da, persist=False)
			# Club cards: pull sibling DNs only when they share this DA's order codes
			# (same order split across approvals) — never other orders on the sheet.
			da_party_codes = list(codes)
			raw_club_for_dn = _cstr(da.get("custom_clubbing_sheet")) if _has_da_club_field() else ""
			if raw_club_for_dn and not _is_standalone_club(raw_club_for_dn) and da_party_codes:
				sib_names = frappe.get_all(
					"Despatch Approval",
					filters={"custom_clubbing_sheet": raw_club_for_dn, "status": "Approved"},
					pluck="name",
				) or []
				dn_seen = set(dn_list or [])
				sib_others = [s for s in sib_names if s != da.name]
				sib_party_map = {}
				if sib_others:
					for ln in (
						frappe.get_all(
							"Despatch Approval Line",
							filters={"parent": ["in", sib_others]},
							fields=["parent", "party_code"],
							limit_page_length=0,
						)
						or []
					):
						pc = _cstr(ln.get("party_code"))
						if pc:
							sib_party_map.setdefault(_cstr(ln.get("parent")), set()).add(pc)
				for sib in sib_others:
					sib_pcs = sib_party_map.get(sib) or set()
					if not (sib_pcs & set(da_party_codes)):
						continue
					for dn in _sync_despatch_delivery_notes(sib, persist=False) or []:
						dn = _cstr(dn)
						if dn and dn not in dn_seen:
							dn_seen.add(dn)
							dn_list.append(dn)
			dn_list = _filter_dns_for_party_codes(dn_list, da_party_codes)
			dn_name = dn_list[0] if dn_list else ""
			dn_docstatus = 0
			all_submitted = True
			any_draft = False
			if dn_list:
				# Batch docstatus lookups instead of exists+get_value per DN.
				dn_rows = frappe.get_all(
					"Delivery Note",
					filters={"name": ["in", list(dn_list)]},
					fields=["name", "docstatus"],
					limit_page_length=0,
				) or []
				dn_ds = {_cstr(r.name): cint(r.docstatus or 0) for r in dn_rows}
				for dn in dn_list:
					if dn not in dn_ds:
						all_submitted = False
						continue
					ds = dn_ds[dn]
					if ds >= 1:
						dn_docstatus = max(dn_docstatus, 1)
					else:
						all_submitted = False
						any_draft = True
			elif dn_name and frappe.db.exists("Delivery Note", dn_name):
				dn_docstatus = cint(frappe.db.get_value("Delivery Note", dn_name, "docstatus") or 0)
				all_submitted = dn_docstatus >= 1
				any_draft = dn_docstatus == 0
			else:
				all_submitted = False

			roll_count = len(batches) or len(lines)
			item_count = len(items) or len(lines)
			# Skip FG gap on board load — _fg_gap_for_party_codes scans all reserved
			# batches / open DNs per card and made kanban multi-minute. Badge can be
			# refreshed from the card actions when needed.
			fg_gap, fg_gap_detail = 0, []
			card_status = da.status
			if da.status == "Approved" and all_submitted and (dn_list or dn_name):
				card_status = "Despatched"
			elif da.status == "Approved" and (any_draft or (dn_name and dn_docstatus == 0)):
				card_status = "Draft DN"
			queue_idx = cint(da.get(qf) or 0) if qf else 0
			scan_complete = line_total > 0 and scanned_total >= line_total
			raw_club = _cstr(da.get("custom_clubbing_sheet")) if _has_da_club_field() else ""
			kanban_standalone = _is_standalone_club(raw_club)
			# Explicit real Clubbing Sheet on the DA is the only merge/transport source.
			# Do NOT re-infer the original Vehicle-1 club from party/planning — that
			# made Split Rolls cards show the old vehicle and sometimes merge back.
			club_id = "" if kanban_standalone else raw_club
			ptr_info = _club_fields_for_ptrs([ln.get("planning_table_row") for ln in lines])
			transport_club = club_id
			# Loading sequence only: may read original club item rows for Center/Outside
			# labels, but never for vehicle / trip / merge.
			seq_club = transport_club
			if not seq_club:
				for info in ptr_info.values():
					cs = _cstr(info.get("clubbing_sheet"))
					if cs and not _is_standalone_club(cs):
						seq_club = cs
						break
			if not seq_club and codes:
				party_clubs = _clubbing_sheets_for_party_codes(codes)
				union = []
				for pc in codes:
					for club in party_clubs.get(pc) or []:
						if club and club not in union and not _is_standalone_club(club):
							union.append(club)
				if len(union) == 1:
					seq_club = union[0]
			for ln in lines:
				pc = _cstr(ln.get("party_code"))
				info = ptr_info.get(_cstr(ln.get("planning_table_row"))) or {}
				om = order_map.get(pc)
				if not om or not info:
					continue
				if not om.get("loading_sequence"):
					om["loading_sequence"] = info.get("loading_sequence") or ""
				if not om.get("club_load_order"):
					om["club_load_order"] = cint(info.get("club_load_order") or 0)
			# Prefer Clubbing Sheet Item sequences over stale DA line stamps
			# (e.g. Full Load from Vehicle 1 after re-club onto Outside).
			_fill_club_order_loading_sequences(
				order_map,
				preferred_club=seq_club,
				force=bool(seq_club and not _is_standalone_club(seq_club)),
			)
			if transport_club and transport_club not in club_transport:
				club_transport.update(_clubbing_sheet_transport_fields([transport_club]))
			club_orders = sorted(
				order_map.values(),
				key=lambda o: (
					_despatch_position_load_rank(o.get("loading_sequence")),
					cint(o.get("club_load_order") or 0) or 9999,
					_cstr(o.get("party_code")),
				),
			)
			transport = club_transport.get(transport_club) or {}
			# Standalone / unlinked cards: no vehicle/trip until Link Clubbing Sheet.
			trip_for_card = "" if kanban_standalone or not transport_club else (transport.get("trip_id") or "")
			enriched.append(
				{
					"name": da.name,
					"status": da.status,
					"card_status": card_status,
					"delivery_note": dn_name,
					"delivery_notes": dn_list,
					"dn_docstatus": dn_docstatus,
					"all_dns_submitted": bool(dn_list and all_submitted),
					"has_draft_dns": bool(any_draft),
					"roll_count": roll_count,
					"item_count": item_count,
					"line_count": len(lines),
					"order_codes_label": ", ".join(codes),
					"customers_label": ", ".join(customers),
					"qty_total": total_qty,
					"creation": da.creation,
					"despatch_date": despatch_date,
					"queue_idx": queue_idx,
					"clubbing_sheet": club_id,
					"kanban_standalone": kanban_standalone,
					"trip_id": trip_for_card,
					"club_orders": club_orders,
					"scanned_total": scanned_total,
					"scan_line_total": line_total,
					"scan_complete": scan_complete,
					"fg_gap": cint(fg_gap),
					"fg_gap_detail": fg_gap_detail,
					"vehicle_no": transport.get("vehicle_no") or "",
					"driver": transport.get("driver") or "",
					"driver_name": transport.get("driver_name") or transport.get("driver") or "",
					"driver_ph_no": transport.get("driver_ph_no") or "",
					"load_session": public_session_from_row(da),
				}
			)
		pending = [a for a in enriched if a["status"] in ("Pending Approval", "Draft")]
		pending = _merge_kanban_cards_by_clubbing_sheet(_order_approval_cards(pending, name, "pending"))
		approved_ready_dn = [
			a
			for a in enriched
			if a["status"] == "Approved"
			and (not a.get("delivery_note") or cint(a.get("dn_docstatus")) == 0)
		]
		approved_ready_dn = _merge_kanban_cards_by_clubbing_sheet(approved_ready_dn)
		despatched = _merge_kanban_cards_by_clubbing_sheet(
			[a for a in enriched if a.get("card_status") == "Despatched"]
		)
		approved_on_card = [a for a in enriched if a["status"] == "Approved"]
		approved_on_card = _merge_kanban_cards_by_clubbing_sheet(
			_order_approval_cards(approved_on_card, name, "approved")
		)
		out.append(
			{
				"company": name,
				"label": name,
				"pending_approvals": pending,
				"approved_ready_dn": approved_ready_dn,
				"approved_approvals": approved_on_card,
				"despatched_approvals": despatched,
				"despatch_history": enriched,
			}
		)
	return out


def _despatch_spr_docstatus_from_name(spr_name):
	"""Resolve PT ``spr_name`` docstatus. Supports multi-SPR CSV (``SPR-A, SPR-B``).

	Planning Table often stores several SPRs on one width line. ``exists(CSV)`` fails,
	so Despatch used to show \"SPR must be submitted\" even when every token was submitted.
	Returns 1 when **any** linked SPR is submitted (batch picker already expands CSV).
	"""
	spr_name = _cstr(spr_name).strip()
	if not spr_name:
		return 0
	tokens = _expand_spr_name_tokens(spr_name) or []
	if not tokens:
		# Single non-CSV name
		if frappe.db.exists("Shaft Production Run", spr_name):
			return cint(frappe.db.get_value("Shaft Production Run", spr_name, "docstatus") or 0)
		return 0
	any_submitted = False
	for sn in tokens:
		if not frappe.db.exists("Shaft Production Run", sn):
			continue
		if cint(frappe.db.get_value("Shaft Production Run", sn, "docstatus") or 0) == 1:
			any_submitted = True
			break
	return 1 if any_submitted else 0


def _despatch_bundle_width_match(
	row,
	*,
	quality: str = "",
	color: str = "",
	width_inch=None,
) -> bool:
	"""Loose match for bundle stickers: same width (+ quality/colour when both set).

	Bundle FG item/GSM can differ from a sibling planning line of the same cut
	width (e.g. planning 70 GSM 2″ vs produced bundle children stamped 80 GSM).
	"""
	want_w = flt(width_inch or 0)
	if want_w <= 0:
		return False
	sw = flt((row or {}).get("width_inch") or 0)
	if sw <= 0 or abs(sw - want_w) > 0.15:
		return False
	want_q = _norm_despatch_text(quality)
	if want_q:
		sq = _norm_despatch_text((row or {}).get("quality"))
		if sq and sq != want_q:
			return False
	want_c = _norm_despatch_text(color)
	if want_c:
		sc = _norm_despatch_text((row or {}).get("color") or (row or {}).get("colour"))
		if sc and sc != want_c:
			return False
	return True


def _spr_has_matching_line_production(
	spr_name,
	*,
	item_code: str = "",
	quality: str = "",
	color: str = "",
	gsm=None,
	width_inch=None,
	allow_bundle_width_match: bool = False,
) -> bool:
	"""True when the SPR has a produced item row or bundle sticker for this line spec."""
	spr_ids = list(_resolve_submitted_spr_ids(spr_name) or [])
	if not spr_ids:
		return False
	# Bundle stickers first (packed FG).
	for st in _despatch_bundle_sticker_payloads(spr_ids):
		if _despatch_line_spec_match(
			st,
			item_code=item_code,
			quality=quality,
			color=color,
			gsm=gsm,
			width_inch=width_inch,
		):
			return True
		if allow_bundle_width_match and _despatch_bundle_width_match(
			st, quality=quality, color=color, width_inch=width_inch
		):
			return True
	placeholders = ", ".join(["%s"] * len(spr_ids))
	spec_cols = ""
	for col in ("quality", "color", "gsm", "width_inch"):
		if frappe.db.has_column("Shaft Production Run Item", col):
			spec_cols += f", {col}"
	rows = frappe.db.sql(
		f"""
		select batch_no, item_code, item_name{spec_cols}
		from `tabShaft Production Run Item`
		where parent in ({placeholders})
		  and ifnull(batch_no, '') != ''
		""",
		tuple(spr_ids),
		as_dict=1,
	) or []
	for r in rows:
		bn = _cstr(r.get("batch_no"))
		if bn and re.search(r"-B\d+(?:-\d+-\d+)?$", bn):
			continue
		if _despatch_line_spec_match(
			r,
			item_code=item_code,
			quality=quality,
			color=color,
			gsm=gsm,
			width_inch=width_inch,
		):
			return True
	return False


def _find_spr_for_party_bundle_width(
	party_code: str,
	*,
	quality: str = "",
	color: str = "",
	width_inch=None,
) -> str:
	"""Submitted SPR for this order that has a bundle sticker at the given width."""
	pc = _cstr(party_code).strip()
	want_w = flt(width_inch or 0)
	if not pc or want_w <= 0:
		return ""
	for spr_id in _sibling_submitted_sprs_for_party(pc):
		if _spr_has_matching_line_production(
			spr_id,
			quality=quality,
			color=color,
			width_inch=want_w,
			allow_bundle_width_match=True,
		):
			return spr_id
	return ""


def _despatch_row_dict_from_chartish(r):
	"""Build one get_despatch_eligible_rows entry from a chart-like / PT dict."""
	mt = normalize_movement_type(r.get("movement_type") or r.get("custom_movement_type"))
	spr = _cstr(r.get("spr_name"))
	spr_ds = cint(r.get("spr_docstatus") or 0)
	ptr = _cstr(r.get("itemName") or r.get("name") or r.get("planning_table_row"))
	item_code = _cstr(r.get("itemCode") or r.get("item_code"))
	party_code = _cstr(r.get("partyCode") or r.get("party_code"))
	spec = _roll_spec_dict(
		{
			"quality": r.get("quality"),
			"color": r.get("color") or r.get("colour"),
			"colour": r.get("colour") or r.get("color"),
			"gsm": r.get("gsm"),
			"width_inch": r.get("width_inch") or r.get("width"),
			"width": r.get("width") or r.get("width_inch"),
			"item_code": item_code,
			"item_name": r.get("description") or r.get("item_name"),
		},
		item_code,
	)
	# Prefer live Planning Table.spr_name. Chart may stamp a sibling SPR onto another
	# GSM of the same cut width — keep it when that SPR has a matching-width bundle.
	if ptr and frappe.db.has_column("Planning Table", "spr_name"):
		pt_spr = _cstr(frappe.db.get_value("Planning Table", ptr, "spr_name") or "")
		if pt_spr:
			spr = pt_spr
		elif spr:
			exact = _spr_has_matching_line_production(
				spr,
				item_code=item_code,
				quality=spec.get("quality") or "",
				color=spec.get("color") or "",
				gsm=spec.get("gsm"),
				width_inch=spec.get("width_inch"),
			)
			width_bundle = _spr_has_matching_line_production(
				spr,
				quality=spec.get("quality") or "",
				color=spec.get("color") or "",
				width_inch=spec.get("width_inch"),
				allow_bundle_width_match=True,
			)
			if not exact and not width_bundle:
				spr = ""
		if not spr and party_code and flt(spec.get("width_inch") or 0) > 0:
			spr = _find_spr_for_party_bundle_width(
				party_code,
				quality=spec.get("quality") or "",
				color=spec.get("color") or "",
				width_inch=spec.get("width_inch"),
			)
	# Always re-check from live SPR docs — handles CSV multi-SPR and stale chart meta.
	if spr:
		live_ds = _despatch_spr_docstatus_from_name(spr)
		if live_ds or spr_ds == 0:
			spr_ds = live_ds
	else:
		spr_ds = 0
	despatch_status = _resolved_planning_row_despatch_status(
		ptr, _cstr(r.get("custom_despatch_status") or r.get("despatch_status"))
	)
	can = bool(spr and spr_ds == 1)
	block = ""
	if not spr:
		block = _("No SPR linked")
	elif spr_ds != 1:
		block = _("SPR must be submitted")
	elif _despatch_status_blocks_request(despatch_status):
		can = False
		block = despatch_status or _("Despatch approval in progress")
	return {
		"planning_table_row": ptr,
		"planning_sheet": r.get("planningSheet") or r.get("planning_sheet") or r.get("parent"),
		"party_code": r.get("partyCode") or r.get("party_code"),
		"customer_name": r.get("customer_name") or r.get("customer"),
		"item_code": item_code,
		"item_name": r.get("description") or r.get("item_name"),
		"unit": r.get("unit"),
		"qty": flt(r.get("qty")),
		"quality": spec.get("quality") or "",
		"color": spec.get("color") or "",
		"gsm": cint(spec.get("gsm") or 0) or "",
		"width_inch": flt(spec.get("width_inch") or 0) or "",
		"spr_name": spr,
		"spr_docstatus": spr_ds,
		"can_despatch": can,
		"despatch_block_reason": block,
		"despatch_status": despatch_status,
		"movement_type": mt or MOVEMENT_DESPATCH,
		"clubbing_sheet": "",
		"loading_sequence": "",
		"club_load_order": 0,
	}


def _fetch_despatch_pt_rows_by_party_or_club(party_code=None, clubbing_sheet=None, customer=None):
	"""Direct Planning Table lookup — not limited to the open board month/day.

	Used when the user searches by order code or Clubbing Sheet ID so lines planned
	on another calendar day (e.g. Eco Green on 31-Oct while board is Nov) still appear.
	"""
	pc = _cstr(party_code).strip()
	club = _cstr(clubbing_sheet).strip()
	cu = _cstr(customer).strip()
	if not pc and not club and not cu:
		return []

	cols = [
		"pt.name as planning_table_row",
		"pt.parent as planning_sheet",
		"pt.item_code",
		"pt.qty",
		"pt.unit",
		"ps.party_code",
		"ps.customer",
		"coalesce(c.customer_name, ps.customer) as customer_name",
	]
	if frappe.db.has_column("Planning Table", "spr_name"):
		cols.append("pt.spr_name")
	if frappe.db.has_column("Planning Table", "custom_despatch_status"):
		cols.append("pt.custom_despatch_status")
	if frappe.db.has_column("Planning Table", "quality"):
		cols.append("pt.quality")
	if frappe.db.has_column("Planning Table", "color"):
		cols.append("pt.color")
	elif frappe.db.has_column("Planning Table", "colour"):
		cols.append("pt.colour as color")
	if frappe.db.has_column("Planning Table", "gsm"):
		cols.append("pt.gsm")
	if frappe.db.has_column("Planning Table", "width_inch"):
		cols.append("pt.width_inch")
	if frappe.db.has_column("Planning Table", "custom_clubbing_sheet"):
		cols.append("pt.custom_clubbing_sheet as clubbing_sheet_col")

	where = [
		"ifnull(ps.docstatus, 0) < 2",
		"ifnull(ps.planning_status, '') != 'Cancelled'",
		"ifnull(pt.custom_movement_type, '') = 'Despatch'",
	]
	args = {}
	# Clubbing-sheet box is often used with an order code (e.g. K26066) — match either.
	search_bits = []
	if pc:
		search_bits.append("ps.party_code like %(pc)s")
		args["pc"] = f"%{pc}%"
	if club:
		club_bits = ["ps.party_code like %(club)s"]
		args["club"] = f"%{club}%"
		if frappe.db.has_column("Planning Table", "custom_clubbing_sheet"):
			club_bits.append("ifnull(pt.custom_clubbing_sheet, '') like %(club)s")
		search_bits.append("(" + " or ".join(club_bits) + ")")
	if cu:
		search_bits.append(
			"(ifnull(ps.customer, '') like %(cu)s or ifnull(c.customer_name, '') like %(cu)s)"
		)
		args["cu"] = f"%{cu}%"
	if search_bits:
		where.append("(" + " or ".join(search_bits) + ")")

	sql = f"""
		select {', '.join(cols)}
		from `tabPlanning Table` pt
		inner join `tabPlanning sheet` ps on ps.name = pt.parent
		left join `tabCustomer` c on c.name = ps.customer
		where {' and '.join(where)}
		order by ps.party_code asc, pt.idx asc
		limit 2000
	"""
	raw = frappe.db.sql(sql, args, as_dict=True) or []
	out = []
	for r in raw:
		if _transfer_row_unit_is_unassigned(r.get("unit")):
			continue
		# Normalize keys for _despatch_row_dict_from_chartish
		r["itemName"] = r.get("planning_table_row")
		r["itemCode"] = r.get("item_code")
		r["partyCode"] = r.get("party_code")
		r["movement_type"] = MOVEMENT_DESPATCH
		r["spr_docstatus"] = _despatch_spr_docstatus_from_name(r.get("spr_name"))
		out.append(_despatch_row_dict_from_chartish(r))
	return out


def _despatch_eligible_dedupe_key(row: dict) -> str:
	"""Collapse duplicate Planning Table lines that share the same SPR + size/spec.

	Without this, two PT rows stamped with the same SPR (same order/size) appear
	twice in the Despatch dialog as "Fully reserved".
	"""
	spr = _cstr(row.get("spr_name")).strip().upper()
	if not spr:
		# No SPR yet — keep distinct PT rows (cannot safely merge).
		return f"ptr::{_cstr(row.get('planning_table_row'))}"
	return "|".join(
		[
			_cstr(row.get("party_code")).strip().upper(),
			spr,
			_cstr(row.get("item_code")).strip().upper(),
			_cstr(row.get("quality")).strip().upper(),
			_cstr(row.get("color")).strip().upper(),
			str(cint(row.get("gsm") or 0)),
			f"{flt(row.get('width_inch') or 0):.2f}",
		]
	)


def _pick_better_despatch_eligible_row(a: dict, b: dict) -> dict:
	"""Prefer the PT line that is still actionable / better stamped."""
	a_can = 1 if a.get("can_despatch") else 0
	b_can = 1 if b.get("can_despatch") else 0
	if a_can != b_can:
		return a if a_can > b_can else b
	a_bal = cint(a.get("has_balance_batches") or 0)
	b_bal = cint(b.get("has_balance_batches") or 0)
	if a_bal != b_bal:
		return a if a_bal > b_bal else b
	a_club = 1 if _cstr(a.get("clubbing_sheet")) else 0
	b_club = 1 if _cstr(b.get("clubbing_sheet")) else 0
	if a_club != b_club:
		return a if a_club > b_club else b
	if flt(a.get("qty") or 0) != flt(b.get("qty") or 0):
		return a if flt(a.get("qty") or 0) >= flt(b.get("qty") or 0) else b
	# Stable: keep first-seen (a).
	return a


def _dedupe_despatch_eligible_rows(rows: list) -> list:
	if not rows:
		return rows
	by_key = {}
	order = []
	for row in rows:
		key = _despatch_eligible_dedupe_key(row)
		if key not in by_key:
			entry = dict(row)
			entry["duplicate_planning_table_rows"] = []
			by_key[key] = entry
			order.append(key)
			continue
		kept = by_key[key]
		ptr_kept = _cstr(kept.get("planning_table_row"))
		ptr_new = _cstr(row.get("planning_table_row"))
		winner_src = _pick_better_despatch_eligible_row(kept, row)
		extras = list(kept.get("duplicate_planning_table_rows") or [])
		if winner_src is kept:
			if ptr_new and ptr_new != ptr_kept and ptr_new not in extras:
				extras.append(ptr_new)
			kept["duplicate_planning_table_rows"] = extras
		else:
			if ptr_kept and ptr_kept != ptr_new and ptr_kept not in extras:
				extras.append(ptr_kept)
			winner = dict(row)
			winner["duplicate_planning_table_rows"] = [
				p for p in dict.fromkeys(extras) if p and p != ptr_new
			]
			by_key[key] = winner
	return [by_key[k] for k in order]


@frappe.whitelist()
def get_despatch_eligible_rows(
	board_kind=None,
	view_scope=None,
	date=None,
	week=None,
	month=None,
	unit=None,
	party_code=None,
	customer=None,
	from_company=None,
	board_slug=None,
	clubbing_sheet=None,
	include_other_dates=0,
):
	"""Planning rows with movement Despatch and submitted SPR.

	Default list matches the open Production Table board (date/week/month) so
	November only shows November lines (e.g. J26285 Deluxe). Set
	``include_other_dates=1`` when filtering by order/club to also pull Despatch
	Planning rows from other planned dates (e.g. Eco Green on 31-Oct).

	When party / club / customer search is set, skip the heavy color-chart load
	(timeouts/504 on monthly boards) and query Planning Table directly.
	"""
	club_filter = _cstr(clubbing_sheet).strip().lower()
	party_filter = _cstr(party_code).strip().lower()
	customer_filter = _cstr(customer).strip().lower()
	has_search = bool(party_filter or club_filter or customer_filter)
	out = []
	seen_ptrs = set()

	# Fast path: order/club/customer search — avoid get_color_chart_data (504s).
	use_direct = has_search and (
		cint(include_other_dates)
		or bool(party_filter or club_filter or customer_filter)
	)
	if use_direct:
		for entry in _fetch_despatch_pt_rows_by_party_or_club(
			party_code=party_code,
			clubbing_sheet=clubbing_sheet,
			customer=customer,
		):
			ptr = _cstr(entry.get("planning_table_row"))
			if not ptr or ptr in seen_ptrs:
				continue
			if unit and not _row_matches_filters(
				{
					"partyCode": entry.get("party_code"),
					"customer": entry.get("customer_name"),
					"customer_name": entry.get("customer_name"),
					"unit": entry.get("unit"),
				},
				None,
				None,
				unit,
			):
				continue
			seen_ptrs.add(ptr)
			out.append(entry)
	else:
		kwargs = _chart_fetch_kwargs(
			view_scope, date, week, month, board_kind, board_slug=board_slug
		)
		try:
			raw = get_color_chart_data(**kwargs)
		except frappe.PermissionError:
			raise
		except Exception:
			frappe.log_error(frappe.get_traceback(), "get_despatch_eligible_rows")
			raw = []
		rows = _parse_chart_rows(raw)
		for r in rows:
			mt = normalize_movement_type(r.get("movement_type"))
			if mt != MOVEMENT_DESPATCH:
				continue
			if not _row_matches_filters(r, party_code, customer, unit):
				continue
			if _transfer_row_unit_is_unassigned(r.get("unit")):
				continue
			entry = _despatch_row_dict_from_chartish(r)
			ptr = _cstr(entry.get("planning_table_row"))
			if not ptr or ptr in seen_ptrs:
				continue
			seen_ptrs.add(ptr)
			out.append(entry)

		# Opt-in: order/club search across dates outside the open board period.
		if cint(include_other_dates) and has_search:
			for entry in _fetch_despatch_pt_rows_by_party_or_club(
				party_code=party_code,
				clubbing_sheet=clubbing_sheet,
				customer=customer,
			):
				ptr = _cstr(entry.get("planning_table_row"))
				if not ptr or ptr in seen_ptrs:
					continue
				if unit and not _row_matches_filters(
					{
						"partyCode": entry.get("party_code"),
						"customer": entry.get("customer_name"),
						"customer_name": entry.get("customer_name"),
						"unit": entry.get("unit"),
					},
					None,
					None,
					unit,
				):
					continue
				seen_ptrs.add(ptr)
				out.append(entry)

	club_map = _club_fields_for_ptrs([o["planning_table_row"] for o in out])
	filtered = []
	for o in out:
		info = club_map.get(_cstr(o["planning_table_row"])) or {}
		o["clubbing_sheet"] = info.get("clubbing_sheet") or ""
		o["loading_sequence"] = info.get("loading_sequence") or ""
		o["club_load_order"] = cint(info.get("club_load_order") or 0)
		o["despatch_customer"] = info.get("despatch_customer") or ""
		o["despatch_sales_order"] = info.get("despatch_sales_order") or ""
		# Prefer Despatch Customer display for logistics / DN grouping
		if o["despatch_customer"]:
			disp = frappe.db.get_value("Customer", o["despatch_customer"], "customer_name")
			o["customer_name"] = disp or o["despatch_customer"]
		# Clubbing-sheet filter also matches order code (users type K26066 there).
		if club_filter:
			hay = " ".join(
				[
					_cstr(o.get("clubbing_sheet")),
					_cstr(o.get("party_code")),
					_cstr(o.get("loading_sequence")),
				]
			).lower()
			if club_filter not in hay:
				continue
		filtered.append(o)
	# Same SPR + size on multiple PT lines → one Despatch dialog row.
	filtered = _dedupe_despatch_eligible_rows(filtered)
	# Mark Fully reserved vs Balance ready. Full monthly boards skip this (504 risk);
	# order/club search and small lists always annotate so re-opening Despatch does
	# not keep showing "Balance ready" after every roll is already on a DA.
	if has_search or len(filtered) <= 40:
		try:
			_annotate_despatch_balance_availability(filtered)
		except Exception:
			frappe.log_error(
				frappe.get_traceback(),
				"get_despatch_eligible_rows:annotate_balance",
			)
	for o in filtered:
		if o.get("can_despatch") and o.get("has_balance_batches") is None:
			o["has_balance_batches"] = 1
	return filtered


def _annotate_despatch_balance_availability(rows: list) -> None:
	"""Block Select batches when this line's SPR rolls are already on a Despatch Approval.

	Runs for every Ready line (not only Approved/Despatched). Split-width orders often
	land batches on a DA without stamping every Planning Table row — those used to stay
	'Ready / Select batches' even though the picker returned nothing.
	"""
	if not rows:
		return
	for o in rows:
		if not o.get("can_despatch"):
			continue
		batch_args = dict(
			spr_name=o.get("spr_name"),
			item_code=o.get("item_code") or "",
			party_code=o.get("party_code") or "",
			from_company=None,
			quality=o.get("quality") or "",
			color=o.get("color") or "",
			gsm=o.get("gsm") or 0,
			width_inch=o.get("width_inch") or 0,
		)
		free = get_despatch_spr_batches(**batch_args)
		if free:
			o["has_balance_batches"] = 1
			continue
		# Free list empty — only mark Fully reserved when SPR produced matching rolls
		# that are all reserved (vs truly no production for this width yet).
		on_spr = get_despatch_spr_batches(**batch_args, include_reserved=1)
		if not on_spr:
			o["has_balance_batches"] = 0
			continue
		o["has_balance_batches"] = 0
		o["can_despatch"] = False
		o["despatch_block_reason"] = _(
			"No balance rolls left — all batches for this line are already on Despatch Approval"
		)
		# UI statusLabel uses Approved/Despatched + has_balance_batches=0 → Fully reserved
		if not _cstr(o.get("despatch_status")):
			o["despatch_status"] = "Approved"


def _sibling_submitted_sprs_for_party(party_code: str, exclude=None) -> list:
	"""Other submitted SPRs for the same order code (multi-shift / follow-on runs)."""
	pc = _cstr(party_code).strip()
	if not pc:
		return []
	exclude_set = {_cstr(x) for x in (exclude or []) if _cstr(x)}
	# One query with order code — avoid N get_value round-trips after LIKE.
	rows = frappe.db.sql(
		"""
		select name, custom_order_code
		from `tabShaft Production Run`
		where docstatus = 1
		  and ifnull(custom_order_code,'') like %s
		order by run_date asc, name asc
		""",
		(f"%{pc}%",),
		as_dict=1,
	) or []
	out = []
	pc_u = pc.upper()
	for row in rows:
		sn = _cstr(row.get("name"))
		if not sn or sn in exclude_set:
			continue
		oc = _cstr(row.get("custom_order_code") or "")
		if pc_u not in oc.upper():
			continue
		out.append(sn)
	return out


def _despatch_parse_bundle_roll_numbers(raw_value) -> list[str]:
	out = []
	seen = set()
	for part in re.split(r"[,;\s]+", _cstr(raw_value)):
		val = part.strip()
		if not val:
			continue
		if val.isdigit():
			val = str(cint(val))
		if val not in seen:
			seen.add(val)
			out.append(val)
	return out


def _despatch_bundle_segment_width(combination: str = "", sticker_width=None, rolls_per_bundle=None) -> float:
	comb = _cstr(combination)
	m = re.match(r"(\d+)\s*\*\s*([\d.]+)", comb, flags=re.I)
	if m:
		return flt(m.group(2))
	sw = flt(sticker_width or 0)
	pc = max(1, cint(rolls_per_bundle or 0))
	if sw > 0:
		return round(sw / pc, 4)
	return 0.0


def _despatch_bundle_sticker_payloads(spr_ids: list) -> list[dict]:
	"""Synthetic despatch batch rows from SPR ``bundle_stickers`` (FG ``…-Bn`` batches).

	Manufacture with "Use Bundle Packaging on Submit" posts stock on the sticker
	batch, not the child ``…/27`` roll batches. Despatch must offer those ``-Bn``
	batches and hide the packed child rolls.
	"""
	ids = [_cstr(x).strip() for x in (spr_ids or []) if _cstr(x).strip()]
	if not ids:
		return []
	if not frappe.db.exists("DocType", "Bundle Stickers"):
		return []

	placeholders = ", ".join(["%s"] * len(ids))
	stickers = frappe.db.sql(
		f"""
		select parent, job_id, combination, batch_no, roll_numbers, rolls_per_bundle,
		       sticker_width, sticker_bundle_weight, sticker_bundle_gross_weight_kg,
		       single_roll_gross_weight_kg
		from `tabBundle Stickers`
		where parent in ({placeholders})
		  and ifnull(batch_no, '') != ''
		order by parent asc, idx asc
		""",
		tuple(ids),
		as_dict=1,
	) or []
	if not stickers:
		return []

	item_cols = [
		"parent",
		"batch_no",
		"item_code",
		"item_name",
		"net_weight",
		"gross_weight",
		"party_code",
	]
	for col in ("roll_no", "job", "quality", "color", "gsm", "width_inch"):
		if frappe.db.has_column("Shaft Production Run Item", col):
			item_cols.append(col)
	items = frappe.db.sql(
		f"""
		select {", ".join(item_cols)}
		from `tabShaft Production Run Item`
		where parent in ({placeholders})
		  and ifnull(batch_no, '') != ''
		order by parent asc, idx asc
		""",
		tuple(ids),
		as_dict=1,
	) or []
	items_by_parent: dict[str, list] = {}
	for it in items:
		# Skip nested summary rows if any were stored on the items table.
		bn = _cstr(it.get("batch_no"))
		if re.search(r"-B\d+(?:-\d+-\d+)?$", bn):
			continue
		items_by_parent.setdefault(_cstr(it.get("parent")), []).append(it)

	out = []
	for st in stickers:
		bn = _cstr(st.get("batch_no"))
		if not bn:
			continue
		parent = _cstr(st.get("parent"))
		roll_nums = set(_despatch_parse_bundle_roll_numbers(st.get("roll_numbers")))
		job_id = _cstr(st.get("job_id"))
		seg_w = _despatch_bundle_segment_width(
			st.get("combination"), st.get("sticker_width"), st.get("rolls_per_bundle")
		)
		children = []
		for it in items_by_parent.get(parent) or []:
			if job_id and frappe.db.has_column("Shaft Production Run Item", "job"):
				if _cstr(it.get("job")) and _cstr(it.get("job")) != job_id:
					continue
			ibn = _cstr(it.get("batch_no"))
			irn = _cstr(it.get("roll_no"))
			suffix = ibn.rsplit("/", 1)[-1].strip() if "/" in ibn else irn
			if roll_nums and not (
				ibn in roll_nums or irn in roll_nums or suffix in roll_nums or str(cint(suffix or 0)) in roll_nums
			):
				continue
			if seg_w > 0 and flt(it.get("width_inch") or 0) > 0:
				if abs(flt(it.get("width_inch")) - seg_w) > 0.15:
					continue
			children.append(it)

		# Fallback: same job + segment width, first N rolls.
		if not children and cint(st.get("rolls_per_bundle") or 0) > 0 and job_id:
			pack = cint(st.get("rolls_per_bundle"))
			cands = []
			for it in items_by_parent.get(parent) or []:
				if _cstr(it.get("job")) != job_id:
					continue
				if seg_w > 0 and flt(it.get("width_inch") or 0) > 0:
					if abs(flt(it.get("width_inch")) - seg_w) > 0.15:
						continue
				cands.append(it)
			children = cands[:pack]

		child_batches = [_cstr(c.get("batch_no")) for c in children if _cstr(c.get("batch_no"))]
		child0 = children[0] if children else {}
		batch_item = _cstr(frappe.db.get_value("Batch", bn, "item") or "")
		item_code = batch_item or _cstr(child0.get("item_code"))
		item_name = _cstr(child0.get("item_name")) or (
			_cstr(frappe.db.get_value("Item", item_code, "item_name") or "") if item_code else ""
		)
		qty = flt(st.get("sticker_bundle_weight") or 0)
		if qty <= 0:
			qty = flt(st.get("sticker_bundle_gross_weight_kg") or 0)
		if qty <= 0 and children:
			qty = sum(flt(c.get("net_weight") or c.get("gross_weight") or 0) for c in children)
		width = seg_w or flt(child0.get("width_inch") or 0)
		payload = {
			"batch_no": bn,
			"item_code": item_code,
			"item_name": item_name,
			"net_weight": qty,
			"gross_weight": flt(st.get("sticker_bundle_gross_weight_kg") or qty),
			"party_code": _cstr(child0.get("party_code")),
			"quality": _cstr(child0.get("quality")),
			"color": _cstr(child0.get("color")),
			"gsm": cint(child0.get("gsm") or 0),
			"width_inch": width,
			"source": "bundle_sticker",
			"_child_batches": child_batches,
			"_child_roll_numbers": list(roll_nums),
		}
		# Prefer Batch item specs when child rows are missing GSM/quality.
		if item_code and (not payload["quality"] or not payload["color"] or not payload["gsm"]):
			spec = _roll_spec_dict(payload, item_code)
			payload["quality"] = payload["quality"] or spec.get("quality") or ""
			payload["color"] = payload["color"] or spec.get("color") or ""
			payload["gsm"] = payload["gsm"] or cint(spec.get("gsm") or 0)
			if not payload["width_inch"]:
				payload["width_inch"] = flt(spec.get("width_inch") or 0)
		out.append(payload)
	return out


@frappe.whitelist()
def get_despatch_spr_batches(
	spr_name=None,
	item_code=None,
	party_code=None,
	from_company=None,
	quality=None,
	color=None,
	gsm=None,
	width_inch=None,
	include_reserved=0,
):
	"""Batches from SPR produced rolls for the clicked despatch line.

	Filters by order + item_code, and when provided quality / colour / GSM / width
	so an 80 GSM line does not list 90/100 GSM rolls from the same SPR.
	Batches already on a non-rejected Despatch Approval are excluded (reserved),
	unless ``include_reserved`` is set (used to detect Fully reserved lines).

	When the planning line has item and/or GSM+width, also include matching rolls
	from sibling submitted SPRs for the same order code (e.g. K26046 45″ across
	SPR-01483 + SPR-01487). User still selects manually — nothing is auto-ticked.
	Without those specs, siblings are not merged (avoids dumping every width/GSM
	on the order into one picker).
	"""
	spr_ids = list(_resolve_submitted_spr_ids(spr_name) or [])
	pc = _cstr(party_code)
	ic = _cstr(item_code)
	want_q = _cstr(quality)
	want_c = _cstr(color)
	want_gsm = cint(gsm or 0)
	want_w = flt(width_inch or 0)

	# Sibling SPRs (same order): only when line is scoped by item or GSM+width.
	can_merge_siblings = bool(pc) and (bool(ic) or (want_gsm > 0 and want_w > 0))
	if can_merge_siblings:
		for sib in _sibling_submitted_sprs_for_party(pc, exclude=spr_ids):
			if sib not in spr_ids:
				spr_ids.append(sib)

	if not spr_ids:
		return []

	reserved = set() if cint(include_reserved) else _batches_reserved_on_despatch()
	seen = set()
	out = []

	def _line_ok(row) -> bool:
		return _despatch_line_spec_match(
			row,
			item_code=ic,
			quality=want_q,
			color=want_c,
			gsm=want_gsm,
			width_inch=want_w,
		)

	def _sticker_ok(row) -> bool:
		# Exact line match first; else same cut-width bundle (GSM/item may differ).
		if _line_ok(row):
			return True
		return _despatch_bundle_width_match(
			row, quality=want_q, color=want_c, width_inch=want_w
		)

	def _append(bn, row_ic, row_name, qty, row_pc="", warehouse="", row=None, source="spr_item"):
		bn = _cstr(bn)
		if not bn or bn in seen or bn in reserved:
			return
		payload = dict(row or {})
		payload["item_code"] = _cstr(row_ic) or _cstr(payload.get("item_code")) or ic
		src = _cstr(source) or "spr_item"
		if src == "bundle_sticker":
			if not _sticker_ok(payload):
				return
		elif not _line_ok(payload):
			return
		seen.add(bn)
		# Offer rolls with FG warehouse stock. Bundle packaging rows (…-Bn) are an
		# exception: always show the sticker when it matches the line, even if
		# manufacture never posted ledger on -Bn — qty then comes from sticker /
		# child FG sum. DA keeps …-Bn; DN/stock expand to children only when needed.
		stock_q = _batch_fg_qty(bn)
		q = flt(qty or 0)
		if src == "bundle_sticker":
			if stock_q > 0.001:
				if q <= 0:
					q = stock_q
			else:
				child_fg = 0.0
				for cbn in payload.get("_child_batches") or []:
					child_fg += _batch_fg_qty(_cstr(cbn))
				if child_fg <= 0.001 and q <= 0.001:
					return
				if q <= 0:
					q = child_fg
		else:
			if stock_q <= 0.001:
				return
			if q <= 0:
				q = stock_q
		spec = _roll_spec_dict(payload, _cstr(row_ic) or ic)
		out.append(
			{
				"batch_no": bn,
				"item_code": _cstr(row_ic) or ic,
				"item_name": _cstr(row_name)
				or (frappe.db.get_value("Item", _cstr(row_ic) or ic, "item_name") if (_cstr(row_ic) or ic) else ""),
				"qty": q,
				"available_qty": q,
				"net_weight": q,
				"party_code": _cstr(row_pc) or pc,
				"warehouse": warehouse or "",
				"source": _cstr(source) or "spr_item",
				**spec,
			}
		)

	# Bundle sticker FG batches (…-B1): always prefer packaging rows when present.
	# Hide packed child / slitted rolls so Select batches shows JS-…-B1, not /49…/64.
	#
	# Only hide by FULL child batch id (JS-…/27). Never by bare roll index (27) —
	# sibling SPRs on the same order reuse roll numbers 1..N across different
	# batch series; matching on the suffix wrongly hid free balance rolls
	# (e.g. K26081 Chocolate JS-03112635/17 blocked by White sticker roll "17").
	# Also: only hide children of stickers that are still free to offer. When the
	# …-Bn sticker is already reserved on a DA, its children are reserved via
	# `_expand_reserved_with_bundle_children`; lifting the hide mask lets any
	# leftover non-reserved rolls on the line remain selectable for balance.
	sticker_rows = _despatch_bundle_sticker_payloads(spr_ids)
	bundled_child_batches = set()
	for st in sticker_rows:
		st_bn = _cstr(st.get("batch_no"))
		if st_bn and st_bn in reserved:
			continue
		for cbn in st.get("_child_batches") or []:
			if _cstr(cbn):
				bundled_child_batches.add(_cstr(cbn))

	placeholders = ", ".join(["%s"] * len(spr_ids))
	has_roll = frappe.db.has_column("Shaft Production Run Item", "roll_no")
	roll_col = ", roll_no" if has_roll else ""
	spec_cols = ""
	for col in ("quality", "color", "gsm", "width_inch", "meter_per_roll", "meter_roll"):
		if frappe.db.has_column("Shaft Production Run Item", col):
			spec_cols += f", {col}"
	rows = frappe.db.sql(
		f"""
		select parent, idx, batch_no, item_code, item_name, net_weight, gross_weight,
		       party_code, work_order{roll_col}{spec_cols}
		from `tabShaft Production Run Item`
		where parent in ({placeholders})
		order by parent asc, idx asc
		""",
		tuple(spr_ids),
		as_dict=1,
	) or []

	def _row_batch(r):
		bn = _cstr(r.get("batch_no"))
		if bn:
			return bn
		if has_roll:
			return _cstr(r.get("roll_no"))
		return ""

	def _is_bundled_child(bn, r) -> bool:
		bn = _cstr(bn)
		if bn and bn in bundled_child_batches:
			return True
		# Never list summary -Bn rows from the items table (stickers own those).
		if bn and re.search(r"-B\d+(?:-\d+-\d+)?$", bn):
			return True
		return False

	matched = []
	rest = []
	for r in rows:
		bn = _row_batch(r)
		if not bn:
			continue
		if _is_bundled_child(bn, r):
			continue
		if pc and _cstr(r.get("party_code")) and _cstr(r.get("party_code")) != pc:
			rest.append((bn, r))
		else:
			matched.append((bn, r))

	candidates = matched if matched else rest

	# Strict line filter — never fall back to "all SPR rolls" when item/specs are set.
	if ic or want_q or want_c or want_gsm > 0 or want_w > 0:
		candidates = [(bn, r) for bn, r in candidates if _line_ok(r)]

	# Prefetch FG stock for all candidate batches (avoids 2 SLE queries per roll).
	fg_probe = []
	for st in sticker_rows:
		if _cstr(st.get("batch_no")):
			fg_probe.append(_cstr(st.get("batch_no")))
		for cbn in st.get("_child_batches") or []:
			if _cstr(cbn):
				fg_probe.append(_cstr(cbn))
	for bn, _r in candidates:
		if _cstr(bn):
			fg_probe.append(_cstr(bn))
	prev_fg_cache = getattr(frappe.local, "_batch_fg_qty_cache", None)
	frappe.local._batch_fg_qty_cache = _batch_fg_qty_map(fg_probe)
	try:
		# Offer bundle sticker FG batches first (packed rolls are already excluded above).
		for st in sticker_rows:
			_append(
				st.get("batch_no"),
				st.get("item_code"),
				st.get("item_name"),
				st.get("net_weight") or st.get("gross_weight") or 0,
				st.get("party_code"),
				row=st,
				source="bundle_sticker",
			)

		for bn, r in candidates:
			_append(
				bn,
				r.get("item_code"),
				r.get("item_name"),
				r.get("net_weight") or r.get("gross_weight") or 0,
				r.get("party_code"),
				row=r,
			)

		if out:
			return out

		# Shared helper (manufacture SE / Batch masters) — still scoped to this SPR only.
		# Never fall through to get_despatch_other_batches here: that dumps company-wide
		# stock for the item and doubles order kg in the SPR picker.
		fallback = (
			get_spr_produced_batches(
				spr_name=spr_name,
				item_code=ic or "",
				party_code=pc,
				from_company=from_company,
				exclude_transferred=0,
			)
			or []
		)
		# Extend FG cache for fallback batch nos not already probed.
		extra = [
			_cstr(b.get("batch_no"))
			for b in fallback
			if _cstr(b.get("batch_no")) and _cstr(b.get("batch_no")) not in frappe.local._batch_fg_qty_cache
		]
		if extra:
			frappe.local._batch_fg_qty_cache.update(_batch_fg_qty_map(extra))
		for b in fallback:
			fbn = _cstr(b.get("batch_no"))
			if fbn and (fbn in bundled_child_batches or _is_bundled_child(fbn, b)):
				continue
			_append(
				b.get("batch_no"),
				b.get("item_code"),
				b.get("item_name"),
				b.get("qty") or b.get("available_qty") or 0,
				b.get("party_code"),
				b.get("warehouse"),
				row=b,
			)
		# Stickers already attempted above; if only fallback could find them, re-offer.
		for st in sticker_rows:
			_append(
				st.get("batch_no"),
				st.get("item_code"),
				st.get("item_name"),
				st.get("net_weight") or st.get("gross_weight") or 0,
				st.get("party_code"),
				row=st,
				source="bundle_sticker",
			)
		return out
	finally:
		frappe.local._batch_fg_qty_cache = prev_fg_cache


@frappe.whitelist()
def get_despatch_other_batches(item_code=None, from_company=None, party_code=None):
	"""All batches with stock for item in company warehouses (excluding reserved despatch batches)."""
	ic = _cstr(item_code)
	fc = _cstr(from_company)
	if not ic:
		return []
	reserved = _batches_reserved_on_despatch()
	wh_list = frappe.get_all("Warehouse", filters={"company": fc}, pluck="name") if fc else []
	if not wh_list:
		return []
	seen = set()
	out = []
	whs = ", ".join(["%s"] * len(wh_list))
	params = tuple([ic] + wh_list)
	# Direct SLE.batch_no rows + bundle-linked rows (batch_no blank on SLE).
	sle_rows = frappe.db.sql(
		f"""
		select batch_no, item_code, sum(actual_qty) as qty, warehouse
		from `tabStock Ledger Entry`
		where is_cancelled = 0
		  and ifnull(batch_no,'') != ''
		  and item_code = %s
		  and warehouse in ({whs})
		group by batch_no, item_code, warehouse
		having sum(actual_qty) > 0.001
		order by batch_no asc
		limit 500
		""",
		params,
		as_dict=1,
	) or []
	bundle_rows = frappe.db.sql(
		f"""
		select sbe.batch_no, sle.item_code, sum(sle.actual_qty) as qty, sle.warehouse
		from `tabStock Ledger Entry` sle
		inner join `tabSerial and Batch Entry` sbe
			on sbe.parent = sle.serial_and_batch_bundle
		where ifnull(sle.is_cancelled, 0) = 0
		  and ifnull(sle.batch_no,'') = ''
		  and ifnull(sbe.batch_no,'') != ''
		  and sle.item_code = %s
		  and sle.warehouse in ({whs})
		group by sbe.batch_no, sle.item_code, sle.warehouse
		having sum(sle.actual_qty) > 0.001
		order by sbe.batch_no asc
		limit 500
		""",
		params,
		as_dict=1,
	) or []
	for sle in list(sle_rows) + list(bundle_rows):
		bn = _cstr(sle.get("batch_no"))
		if not bn or bn in seen or bn in reserved:
			continue
		seen.add(bn)
		out.append(
			{
				"batch_no": bn,
				"item_code": sle.item_code,
				"item_name": frappe.db.get_value("Item", ic, "item_name") or "",
				"qty": flt(sle.qty),
				"available_qty": flt(sle.qty),
				"warehouse": sle.warehouse,
				"party_code": party_code or "",
				"source": "other",
				**_roll_spec_dict({}, sle.item_code),
			}
		)
	return out


@frappe.whitelist()
def get_despatch_approval_roll_list(
	approval_name=None, include_linked=1, approval_names=None, party_code=None, scan_filter=None
):
	"""Batches selected on Production Despatch (for Logistics Kanban View Rolls + print).

	Kanban club cards merge several Despatch Approvals. Pass ``approval_names``
	(``da.linked_approvals``) so View Rolls matches the card total (e.g. 39),
	not only the primary DA (was showing 12). Do **not** auto-load every DA on
	the Clubbing Sheet — that sheet can include other orders.

	``scan_filter``: ``scanned`` | ``unscanned`` | blank/all — for Scanned / Unscanned menus.
	"""
	name = _cstr(approval_name).strip()
	scan_filter = _cstr(scan_filter).strip().lower()
	if not name or not frappe.db.exists("Despatch Approval", name):
		frappe.throw(_("Despatch Approval not found."))
	names_in = approval_names
	if isinstance(names_in, str):
		try:
			names_in = frappe.parse_json(names_in)
		except Exception:
			names_in = [names_in]
	approval_names = []
	for n in names_in or []:
		n = _cstr(n).strip()
		if n and n not in approval_names and frappe.db.exists("Despatch Approval", n):
			approval_names.append(n)
	if name not in approval_names:
		approval_names = [name] + approval_names
	if not approval_names:
		approval_names = [name]
	# Fallback when client did not send linked_approvals: same club + same party codes as primary.
	da = frappe.db.get_value(
		"Despatch Approval",
		name,
		["name", "custom_clubbing_sheet"] if _has_da_club_field() else ["name"],
		as_dict=True,
	) or {}
	club = _cstr(da.get("custom_clubbing_sheet") or "")
	party_filter = _cstr(party_code).strip()
	if cint(include_linked) and len(approval_names) <= 1 and club and _has_da_club_field():
		primary_parties = {
			_cstr(p)
			for p in (
				frappe.get_all(
					"Despatch Approval Line",
					filters={"parent": name},
					pluck="party_code",
					limit_page_length=0,
				)
				or []
			)
			if _cstr(p)
		}
		if party_filter:
			primary_parties = {party_filter} if party_filter in primary_parties or not primary_parties else {party_filter}
		siblings = (
			frappe.get_all(
				"Despatch Approval",
				filters={"custom_clubbing_sheet": club, "docstatus": ["<", 2]},
				pluck="name",
				limit_page_length=50,
			)
			or []
		)
		for sib in siblings:
			if not sib or sib in approval_names:
				continue
			if not primary_parties:
				continue
			sib_parties = {
				_cstr(p)
				for p in (
					frappe.get_all(
						"Despatch Approval Line",
						filters={"parent": sib},
						pluck="party_code",
						limit_page_length=0,
					)
					or []
				)
				if _cstr(p)
			}
			if sib_parties & primary_parties:
				approval_names.append(sib)
	meta = frappe.get_meta("Despatch Approval Line")
	fields = ["batch_no", "item_code", "qty", "party_code", "customer_name", "parent"]
	for f in ("quality", "color", "gsm", "width_inch", "net_weight", "meter_per_roll", "spr_name", "custom_scanned"):
		if meta.has_field(f):
			fields.append(f)
	rolls = []
	seen_batches = set()
	for appr in approval_names:
		lines = frappe.get_all(
			"Despatch Approval Line",
			filters={"parent": appr},
			fields=fields,
			order_by="idx asc",
			limit_page_length=0,
		) or []
		for ln in lines:
			bn = _cstr(ln.get("batch_no"))
			if not bn or bn in seen_batches:
				continue
			if party_filter and _cstr(ln.get("party_code")) != party_filter:
				continue
			seen_batches.add(bn)
			spec = _roll_spec_dict(ln, ln.get("item_code"))
			spr_row = frappe.db.get_value(
				"Shaft Production Run Item",
				{"batch_no": bn},
				_spr_item_query_fields(),
				as_dict=True,
			)
			# Always rebuild specs/meters from SPR when available so planned
			# meter_roll does not override actual produced_length_mtrs.
			if spr_row:
				merged = dict(spr_row)
				for k in ("quality", "color", "gsm", "width_inch", "item_code"):
					if ln.get(k) not in (None, "", 0, 0.0):
						merged[k] = ln.get(k)
				merged["batch_no"] = bn
				spec = _roll_spec_dict(merged, merged.get("item_code") or ln.get("item_code"))
				if not flt(ln.get("qty")):
					ln["qty"] = flt(spr_row.get("net_weight") or spr_row.get("gross_weight") or 0)
			qty = flt(ln.get("qty") or ln.get("net_weight") or 0)
			# Gross must come from SPR / Batch — never mirror net (tare would disappear).
			gross = 0.0
			if spr_row:
				gross = flt(spr_row.get("gross_weight") or 0)
			if gross <= 0 and frappe.db.has_column("Batch", "custom_gross_weight"):
				gross = flt(frappe.db.get_value("Batch", bn, "custom_gross_weight") or 0)
			if gross <= 0:
				gross = qty
			net = qty
			if spr_row and flt(spr_row.get("net_weight") or 0) > 0:
				net = flt(spr_row.get("net_weight"))
			elif frappe.db.has_column("Batch", "custom_net_weight"):
				bnw = flt(frappe.db.get_value("Batch", bn, "custom_net_weight") or 0)
				if bnw > 0:
					net = bnw
			_scanned_flag = cint(ln.get("custom_scanned") or 0)
			if scan_filter == "scanned" and not _scanned_flag:
				continue
			if scan_filter == "unscanned" and _scanned_flag:
				continue
			rolls.append(
				{
					"batch_no": bn,
					"item_code": _cstr(ln.get("item_code")),
					"party_code": _cstr(ln.get("party_code")),
					"customer_name": _cstr(ln.get("customer_name")),
					"net_weight": net,
					"gross_weight": gross,
					"meter_per_roll": flt(spec.get("meter_per_roll") or 0),
					"approval_name": appr,
					"spr_name": _cstr(ln.get("spr_name") or (spr_row or {}).get("parent") or ""),
					**spec,
					"scanned": _scanned_flag,
					"custom_scanned": _scanned_flag,
				}
			)
	# Packaging queue shows …-Bn; if DA still has packed child rolls (legacy expand),
	# collapse them to the Bundle Stickers row for Logistics View Rolls / print.
	rolls = _collapse_despatch_rolls_to_bundle_stickers(rolls)
	return {
		"approval_name": name,
		"approval_names": approval_names,
		"clubbing_sheet": club,
		"scan_filter": scan_filter or "all",
		"rolls": rolls,
	}


def _collapse_despatch_rolls_to_bundle_stickers(rolls: list) -> list:
	"""Replace packed child / slitted batches with their Bundle Stickers …-Bn row."""
	if not rolls or not frappe.db.exists("DocType", "Bundle Stickers"):
		return rolls
	spr_ids = []
	seen_spr = set()
	for r in rolls:
		spr = _cstr(r.get("spr_name"))
		bn = _cstr(r.get("batch_no"))
		if not spr and bn:
			spr = _cstr(
				frappe.db.get_value("Shaft Production Run Item", {"batch_no": bn}, "parent") or ""
			)
			if not spr:
				spr = _cstr(
					frappe.db.get_value("Bundle Stickers", {"batch_no": bn}, "parent") or ""
				)
			if spr:
				r["spr_name"] = spr
		if spr and spr not in seen_spr:
			seen_spr.add(spr)
			spr_ids.append(spr)
	if not spr_ids:
		return rolls
	stickers = _despatch_bundle_sticker_payloads(spr_ids)
	if not stickers:
		return rolls
	child_to_sticker: dict[str, dict] = {}
	sticker_by_bn: dict[str, dict] = {}
	for st in stickers:
		sbn = _cstr(st.get("batch_no"))
		if not sbn:
			continue
		sticker_by_bn[sbn] = st
		for cbn in st.get("_child_batches") or []:
			cb = _cstr(cbn)
			if cb:
				child_to_sticker[cb] = st
	if not child_to_sticker and not sticker_by_bn:
		return rolls

	out = []
	seen_batches = set()
	emitted_stickers = set()
	for r in rolls:
		bn = _cstr(r.get("batch_no"))
		if not bn or bn in seen_batches:
			continue
		st = child_to_sticker.get(bn) or (
			sticker_by_bn.get(bn) if re.search(r"-B\d+(?:-\d+-\d+)?$", bn) else None
		)
		if st:
			sbn = _cstr(st.get("batch_no"))
			if not sbn or sbn in emitted_stickers:
				# Child of an already-emitted bundle — drop.
				seen_batches.add(bn)
				continue
			emitted_stickers.add(sbn)
			seen_batches.add(sbn)
			seen_batches.add(bn)
			for cbn in st.get("_child_batches") or []:
				if _cstr(cbn):
					seen_batches.add(_cstr(cbn))
			qty = flt(st.get("net_weight") or st.get("gross_weight") or 0)
			if qty <= 0:
				qty = sum(_batch_fg_qty(_cstr(c)) for c in (st.get("_child_batches") or []))
			if qty <= 0:
				qty = flt(r.get("net_weight") or r.get("qty") or 0)
			gross = flt(st.get("gross_weight") or qty)
			out.append(
				{
					"batch_no": sbn,
					"item_code": _cstr(st.get("item_code") or r.get("item_code")),
					"party_code": _cstr(st.get("party_code") or r.get("party_code")),
					"customer_name": _cstr(r.get("customer_name")),
					"net_weight": qty,
					"gross_weight": gross,
					"meter_per_roll": flt(r.get("meter_per_roll") or 0),
					"approval_name": r.get("approval_name"),
					"spr_name": _cstr(r.get("spr_name") or st.get("parent") or ""),
					"quality": _cstr(st.get("quality") or r.get("quality")),
					"color": _cstr(st.get("color") or r.get("color")),
					"gsm": cint(st.get("gsm") or r.get("gsm") or 0),
					"width_inch": flt(st.get("width_inch") or r.get("width_inch") or 0),
					"scanned": cint(r.get("scanned") or 0),
					"custom_scanned": cint(r.get("custom_scanned") or 0),
					"source": "bundle_sticker",
				}
			)
			continue
		seen_batches.add(bn)
		out.append(r)
	return out


def _bundle_sticker_child_batches_with_stock(bundle_batch_no: str) -> list[dict]:
	"""Child roll batches (with FG stock) for a Bundle Stickers …-Bn row."""
	bn = _cstr(bundle_batch_no)
	if not bn or not frappe.db.exists("DocType", "Bundle Stickers"):
		return []
	st = frappe.db.get_value(
		"Bundle Stickers",
		{"batch_no": bn},
		["parent", "batch_no"],
		as_dict=True,
	)
	if not st:
		return []
	payloads = _despatch_bundle_sticker_payloads([_cstr(st.get("parent"))])
	hit = next((x for x in payloads if _cstr(x.get("batch_no")) == bn), None) or {}
	out = []
	for cbn in hit.get("_child_batches") or []:
		cb = _cstr(cbn)
		if not cb:
			continue
		fg = _batch_fg_qty(cb)
		if fg <= 0.001:
			continue
		out.append(
			{
				"batch_no": cb,
				"item_code": _cstr(hit.get("item_code")),
				"qty": fg,
				"net_weight": fg,
				"spr_name": _cstr(st.get("parent")),
				"quality": hit.get("quality"),
				"color": hit.get("color"),
				"gsm": hit.get("gsm"),
				"width_inch": hit.get("width_inch"),
			}
		)
	return out


@frappe.whitelist()
def create_despatch_approval_request(from_company=None, lines=None, include_remaining_fg=0):
	fc = _cstr(from_company)
	if not fc or not frappe.db.exists("Company", fc):
		frappe.throw(_("From company is required."))
	parsed = json.loads(lines) if isinstance(lines, str) else (lines or [])
	if not parsed:
		frappe.throw(_("Select at least one line with batch and qty."))
	# Default off: operator may despatch one item line while other items on the
	# same order stay behind. Pass include_remaining_fg=1 to top up selected lines only.
	include_remaining_fg = cint(include_remaining_fg)

	club_ids = set()
	# Same physical roll can appear under multiple planning rows / SPR-group members;
	# keep one Despatch Approval Line per batch_no so kanban qty matches FG stock.
	seen_batches = set()
	built_rows = []
	skipped_no_stock = []
	for line in parsed:
		ptr = _cstr(line.get("planning_table_row"))
		if ptr and not ptr.startswith("sprgrp:"):
			st = _resolved_planning_row_despatch_status(ptr, "")
			if _despatch_status_blocks_request(st):
				frappe.throw(
					_(
						"Row {0} has despatch status: {1}. "
						"Approve or Reject the open request before submitting the balance."
					).format(ptr, st)
				)
		bn = _cstr(line.get("batch_no"))
		if not bn:
			frappe.throw(_("Batch is required for each line."))
		batch_key = bn.strip().upper()
		if batch_key in seen_batches:
			continue
		seen_batches.add(batch_key)
		# Keep bundle packaging …-Bn as one DA line (queue + Logistics View Rolls).
		# If -Bn has no ledger yet but packed children still have FG, use child FG sum.
		stock_qty = _batch_fg_qty(bn)
		if stock_qty <= 0.001:
			children = _bundle_sticker_child_batches_with_stock(bn)
			if children:
				stock_qty = sum(flt(c.get("qty") or 0) for c in children)
				if not line.get("spr_name"):
					line["spr_name"] = children[0].get("spr_name") or line.get("spr_name")
				for k in ("item_code", "quality", "color", "gsm", "width_inch"):
					if not line.get(k) and children[0].get(k) not in (None, ""):
						line[k] = children[0].get(k)
			else:
				skipped_no_stock.append(bn)
				continue
		spr = _primary_submitted_spr_for_batch(line.get("spr_name"), bn)
		if line.get("spr_name") and not spr:
			# Bundle sticker batch may not exist on SPI — resolve via Bundle Stickers parent.
			if frappe.db.exists("DocType", "Bundle Stickers"):
				st_parent = _cstr(
					frappe.db.get_value("Bundle Stickers", {"batch_no": bn}, "parent") or ""
				)
				if st_parent and frappe.db.exists("Shaft Production Run", st_parent):
					spr = st_parent if cint(frappe.db.get_value("Shaft Production Run", st_parent, "docstatus")) == 1 else ""
			if line.get("spr_name") and not spr:
				frappe.throw(_("SPR not submitted for row {0}.").format(ptr or bn))
		qty = flt(line.get("qty") or 0)
		nw = flt(line.get("net_weight") or qty)
		if qty <= 0:
			qty = nw or stock_qty or 1.0
		if nw <= 0:
			nw = qty

		club = _cstr(line.get("clubbing_sheet") or line.get("custom_clubbing_sheet"))
		seq = _cstr(line.get("loading_sequence") or line.get("custom_loading_sequence"))
		load_order = cint(line.get("club_load_order") or line.get("custom_club_load_order") or 0)
		if not club and ptr and not ptr.startswith("sprgrp:") and _has_pt_club_fields():
			info = _club_fields_for_ptrs([ptr]).get(ptr) or {}
			club = info.get("clubbing_sheet") or ""
			seq = seq or info.get("loading_sequence") or ""
			load_order = load_order or cint(info.get("club_load_order") or 0)
		if club:
			club_ids.add(club)

		row = {
			"planning_table_row": ptr,
			"planning_sheet": line.get("planning_sheet"),
			"party_code": line.get("party_code"),
			"customer_name": line.get("customer_name"),
			"item_code": line.get("item_code"),
			"quality": line.get("quality"),
			"color": line.get("color") or line.get("colour"),
			"gsm": line.get("gsm"),
			"width_inch": line.get("width_inch"),
			"unit": line.get("unit"),
			"spr_name": spr,
			"batch_no": bn,
			"net_weight": nw,
			"qty": qty,
			"uom": line.get("uom") or "Kg",
		}
		if frappe.db.has_column("Despatch Approval Line", "custom_loading_sequence"):
			row["custom_loading_sequence"] = seq
		if frappe.db.has_column("Despatch Approval Line", "custom_club_load_order"):
			row["custom_club_load_order"] = load_order
		dc = _cstr(line.get("despatch_customer") or line.get("custom_despatch_customer"))
		dso = _cstr(line.get("despatch_sales_order") or line.get("custom_despatch_sales_order"))
		if not dc and ptr and not ptr.startswith("sprgrp:") and _has_pt_club_fields():
			info = _club_fields_for_ptrs([ptr]).get(ptr) or {}
			dc = info.get("despatch_customer") or ""
			dso = dso or info.get("despatch_sales_order") or ""
		if frappe.db.has_column("Despatch Approval Line", "custom_despatch_customer"):
			row["custom_despatch_customer"] = dc
		if frappe.db.has_column("Despatch Approval Line", "custom_despatch_sales_order"):
			row["custom_despatch_sales_order"] = dso
		if dc:
			disp = frappe.db.get_value("Customer", dc, "customer_name")
			row["customer_name"] = disp or dc
		built_rows.append(row)

	if not built_rows:
		detail = ""
		if skipped_no_stock:
			shown = ", ".join(skipped_no_stock[:12])
			more = _(" …(+{0})").format(len(skipped_no_stock) - 12) if len(skipped_no_stock) > 12 else ""
			detail = _(
				" Selected batch(es) have no FG warehouse stock: {0}{1}. "
				"Open the SPR and repair/manufacture FG, then retry."
			).format(shown, more)
		frappe.throw(_("No eligible rolls with FG stock to request despatch.") + detail)

	# Hard block combo-cut rolls still stamped on the wrong FG item (width ≠ item width).
	from production_entry.production_planning.width_item_guard import despatch_lines_width_item_guard

	despatch_lines_width_item_guard(built_rows)

	# Optional: top up remaining FG for the *selected* item lines only (not whole order).
	auto_fg = []
	if include_remaining_fg:
		built_rows, auto_fg = _expand_built_rows_with_remaining_fg(built_rows)

	# Same Clubbing Sheet must stay one Logistics Kanban card — append to open DA when present.
	reuse_name = ""
	if len(club_ids) == 1:
		reuse_name = _find_open_despatch_approval_for_club(fc, next(iter(club_ids)))

	if reuse_name:
		doc = frappe.get_doc("Despatch Approval", reuse_name)
		existing_batches = {
			_cstr(ln.get("batch_no")).strip().upper()
			for ln in (doc.lines or [])
			if _cstr(ln.get("batch_no"))
		}
		added = 0
		for row in built_rows:
			bk = _cstr(row.get("batch_no")).strip().upper()
			if bk in existing_batches:
				continue
			doc.append("lines", row)
			existing_batches.add(bk)
			added += 1
		if added:
			doc.save(ignore_permissions=True)
			_stamp_planning_rows_for_despatch_request(doc.name)
			frappe.db.commit()
		msg = _("Added {0} roll(s) to existing clubbing despatch {1}.").format(added, doc.name) if added else _(
			"Rolls already on clubbing despatch {0}."
		).format(doc.name)
		if auto_fg:
			msg = _("{0} (included {1} remaining FG roll(s) for full order coverage).").format(
				msg, len(auto_fg)
			)
		return {
			"ok": True,
			"name": doc.name,
			"status": doc.status,
			"reused": 1,
			"added_lines": added,
			"auto_added_fg": len(auto_fg),
			"auto_added_batches": [a.get("batch_no") for a in auto_fg],
			"message": msg,
		}

	doc = frappe.new_doc("Despatch Approval")
	doc.from_company = fc
	doc.status = "Pending Approval"
	doc.requested_by = frappe.session.user
	if _has_da_lane_date_field():
		doc.custom_despatch_lane_date = getdate()
	for row in built_rows:
		doc.append("lines", row)

	if _has_da_club_field() and len(club_ids) == 1:
		doc.custom_clubbing_sheet = next(iter(club_ids))

	doc.insert(ignore_permissions=True)
	_stamp_planning_rows_for_despatch_request(doc.name)
	frappe.db.commit()
	msg = _("Despatch approval {0} created.").format(doc.name)
	if auto_fg:
		msg = _(
			"Despatch approval {0} created with {1} remaining FG roll(s) auto-added for full order coverage."
		).format(doc.name, len(auto_fg))
	return {
		"ok": True,
		"name": doc.name,
		"status": doc.status,
		"auto_added_fg": len(auto_fg),
		"auto_added_batches": [a.get("batch_no") for a in auto_fg],
		"message": msg,
	}


@frappe.whitelist()
def get_despatch_approvals(status_filter=None, limit=200, from_date=None, to_date=None, order_code=None):
	sf = _cstr(status_filter).lower() or "pending"
	filters = {}
	if sf == "pending":
		filters["status"] = ["in", ["Pending Approval", "Draft"]]
	elif sf == "approved":
		filters["status"] = "Approved"
	elif sf == "rejected":
		filters["status"] = "Rejected"
	elif sf == "draft":
		# Draft tab covers both Draft and Pending Approval (same actionable queue).
		filters["status"] = ["in", ["Pending Approval", "Draft"]]
	fd = _cstr(from_date).strip()
	td = _cstr(to_date).strip()
	if fd and len(fd) == 10:
		fd = fd + " 00:00:00"
	if td and len(td) == 10:
		td = td + " 23:59:59"
	if fd and td:
		filters["creation"] = ["between", [fd, td]]
	elif fd:
		filters["creation"] = [">=", fd]
	elif td:
		filters["creation"] = ["<=", td]

	rows = frappe.get_all(
		"Despatch Approval",
		filters=filters,
		fields=[
			"name",
			"from_company",
			"status",
			"owner",
			"modified",
			"delivery_note",
			"requested_by",
			"creation",
		],
		order_by="modified desc",
		limit_page_length=cint(limit) or 200,
	)
	if not rows:
		return rows
	names = [r.name for r in rows]
	line_rows = frappe.get_all(
		"Despatch Approval Line",
		filters={"parent": ["in", names]},
		fields=["parent", "party_code", "customer_name"],
		limit_page_length=0,
	) or []
	codes_by_parent = {}
	customers_by_parent = {}
	for ln in line_rows:
		pc = _cstr(ln.get("party_code")).strip()
		if pc:
			codes_by_parent.setdefault(ln.get("parent"), [])
			if pc not in codes_by_parent[ln.get("parent")]:
				codes_by_parent[ln.get("parent")].append(pc)
		cn = _cstr(ln.get("customer_name")).strip()
		if cn:
			customers_by_parent.setdefault(ln.get("parent"), [])
			if cn not in customers_by_parent[ln.get("parent")]:
				customers_by_parent[ln.get("parent")].append(cn)
	oc = _cstr(order_code).strip().lower()
	out = []
	for row in rows:
		codes = codes_by_parent.get(row.name, [])
		row["order_codes"] = codes
		row["order_codes_label"] = ", ".join(codes)
		row["customers_label"] = ", ".join(customers_by_parent.get(row.name, []))
		row["despatch_date"] = _despatch_lane_date(row)
		dn_name = _cstr(row.get("delivery_note"))
		row["dn_docstatus"] = 0
		if dn_name and frappe.db.exists("Delivery Note", dn_name):
			row["dn_docstatus"] = cint(frappe.db.get_value("Delivery Note", dn_name, "docstatus") or 0)
		if row.get("status") == "Approved" and row["dn_docstatus"] >= 1:
			row["card_status"] = "Despatched"
		elif row.get("status") == "Approved" and dn_name:
			row["card_status"] = "Draft DN"
		else:
			row["card_status"] = row.get("status")
		if oc and not any(oc in _cstr(c).lower() for c in codes):
			continue
		out.append(row)
	return out


@frappe.whitelist()
def get_despatch_approval_detail(name=None):
	if not name or not frappe.db.exists("Despatch Approval", name):
		frappe.throw(_("Despatch Approval not found."))
	doc = frappe.get_doc("Despatch Approval", name).as_dict()
	dn_name = _cstr(doc.get("delivery_note"))
	doc["dn_docstatus"] = 0
	if dn_name and frappe.db.exists("Delivery Note", dn_name):
		doc["dn_docstatus"] = cint(frappe.db.get_value("Delivery Note", dn_name, "docstatus") or 0)
	lines = doc.get("lines") or []
	codes = []
	customers = []
	items = set()
	batches = set()
	enriched = []
	for ln in lines:
		row = dict(ln)
		pc = _cstr(row.get("party_code"))
		if pc and pc not in codes:
			codes.append(pc)
		cn = _cstr(row.get("customer_name"))
		if cn and cn not in customers:
			customers.append(cn)
		ic = _cstr(row.get("item_code"))
		if ic:
			items.add(ic)
		bn = _cstr(row.get("batch_no"))
		if bn:
			batches.add(bn)
		# Fill Quality / Colour / GSM / Width from line or SPR for dashboard rolls section.
		spec = _roll_spec_dict(row, row.get("item_code"))
		need_spr = (
			not spec.get("quality")
			or not spec.get("color")
			or not cint(spec.get("gsm") or 0)
			or flt(spec.get("width_inch") or 0) <= 0
		)
		if need_spr and bn:
			spr_row = frappe.db.get_value(
				"Shaft Production Run Item",
				{"batch_no": bn},
				_spr_item_query_fields(),
				as_dict=True,
			)
			if spr_row:
				merged = dict(spr_row)
				for k in ("quality", "color", "gsm", "width_inch", "meter_per_roll", "meter_roll", "item_code"):
					if row.get(k) not in (None, "", 0, 0.0):
						merged[k] = row.get(k)
				spec = _roll_spec_dict(merged, merged.get("item_code") or row.get("item_code"))
		row["quality"] = spec.get("quality") or row.get("quality") or ""
		row["color"] = spec.get("color") or row.get("color") or ""
		row["gsm"] = cint(spec.get("gsm") or row.get("gsm") or 0) or ""
		row["width_inch"] = flt(spec.get("width_inch") or row.get("width_inch") or 0) or ""
		enriched.append(row)
	doc["lines"] = enriched
	doc["order_codes_label"] = ", ".join(codes)
	doc["customers_label"] = ", ".join(customers)
	doc["item_count"] = len(items) or len(lines)
	doc["roll_count"] = len(batches) or len(lines)
	return doc


@frappe.whitelist()
def approve_despatch_approval(name=None):
	if not _user_can_approve_despatch():
		frappe.throw(_("You do not have permission to approve despatch."), frappe.PermissionError)
	if not name or not frappe.db.exists("Despatch Approval", name):
		frappe.throw(_("Despatch Approval not found."))
	da = frappe.get_doc("Despatch Approval", name)
	if da.status == "Approved":
		return {"ok": True, "name": name, "delivery_note": da.delivery_note}
	if da.status == "Rejected":
		frappe.throw(_("This despatch was rejected."))
	from production_entry.production_planning.width_item_guard import despatch_lines_width_item_guard

	despatch_lines_width_item_guard(
		[
			{"batch_no": ln.batch_no, "item_code": ln.item_code}
			for ln in (da.lines or [])
		]
	)
	if _has_da_lane_date_field() and not _cstr(getattr(da, "custom_despatch_lane_date", None)):
		da.custom_despatch_lane_date = getdate()
	da.status = "Approved"
	da.approved_by = frappe.session.user
	da.save(ignore_permissions=True)
	_stamp_planning_rows_for_despatch_request(da.name)
	frappe.db.commit()
	return {"ok": True, "name": name, "delivery_note": da.delivery_note}


@frappe.whitelist()
def reject_despatch_approval(name=None):
	if not _user_can_approve_despatch():
		frappe.throw(_("You do not have permission to reject despatch."), frappe.PermissionError)
	da = frappe.get_doc("Despatch Approval", name)
	da.status = "Rejected"
	da.approved_by = frappe.session.user
	da.save(ignore_permissions=True)
	_stamp_planning_rows_for_despatch_request(da.name)
	frappe.db.commit()
	return {"ok": True, "name": name}


@frappe.whitelist()
def reorder_despatch_pending_queue(from_company=None, approval_names=None):
	"""Persist pending despatch approval priority (logistics kanban drag-and-drop)."""
	fc = _cstr(from_company)
	if not fc:
		frappe.throw(_("From company is required."))
	if isinstance(approval_names, str):
		try:
			approval_names = json.loads(approval_names)
		except Exception:
			approval_names = [s.strip() for s in approval_names.split(",") if s.strip()]
	updated = _apply_despatch_pending_queue(fc, approval_names or [])
	return {"updated": updated, "from_company": fc}


@frappe.whitelist()
def save_despatch_pending_arrangement(from_company=None, approval_names=None):
	"""Save pending despatch queue order and snapshot previous order for restore."""
	fc = _cstr(from_company)
	if not fc:
		frappe.throw(_("From company is required."))
	if isinstance(approval_names, str):
		try:
			approval_names = json.loads(approval_names)
		except Exception:
			approval_names = [s.strip() for s in approval_names.split(",") if s.strip()]
	names = [n for n in (approval_names or []) if _cstr(n)]
	current = _pending_approval_names_sorted(fc)
	if current:
		_save_despatch_pending_arrangement_history(
			fc,
			{"approval_names": current, "saved_at": _cstr(now_datetime())},
		)
	updated = _apply_despatch_pending_queue(fc, names)
	return {"updated": updated, "from_company": fc, "approval_names": names}


@frappe.whitelist()
def restore_despatch_pending_arrangement(from_company=None):
	"""Restore previous pending despatch queue snapshot."""
	fc = _cstr(from_company)
	if not fc:
		frappe.throw(_("From company is required."))
	history = _load_despatch_pending_arrangement_history(fc)
	if not history:
		frappe.throw(_("No previous arrangement to restore."))
	last = history.pop()
	frappe.defaults.set_global_default(
		_despatch_pending_arrangement_history_key(fc),
		json.dumps(history),
	)
	names = last.get("approval_names") or []
	updated = _apply_despatch_pending_queue(fc, names)
	return {"updated": updated, "from_company": fc, "approval_names": names}


def _despatch_approved_arrangement_history_key(from_company):
	return f"{DESPATCH_APPROVED_ARRANGEMENT_HISTORY_KEY}::{_cstr(from_company)}"


def _load_despatch_approved_arrangement_history(from_company):
	raw = frappe.defaults.get_global_default(_despatch_approved_arrangement_history_key(from_company)) or "[]"
	try:
		arr = json.loads(raw) if isinstance(raw, str) else (raw or [])
		return arr if isinstance(arr, list) else []
	except Exception:
		return []


def _save_despatch_approved_arrangement_history(from_company, snapshot):
	history = _load_despatch_approved_arrangement_history(from_company)
	history.append(snapshot)
	if len(history) > 20:
		history = history[-20:]
	frappe.defaults.set_global_default(
		_despatch_approved_arrangement_history_key(from_company),
		json.dumps(history),
	)


@frappe.whitelist()
def save_despatch_approved_arrangement(from_company=None, approval_names=None):
	"""Save approved despatch delivery queue order."""
	fc = _cstr(from_company)
	if not fc:
		frappe.throw(_("From company is required."))
	if isinstance(approval_names, str):
		try:
			approval_names = json.loads(approval_names)
		except Exception:
			approval_names = [s.strip() for s in approval_names.split(",") if s.strip()]
	names = [n for n in (approval_names or []) if _cstr(n)]
	current = _approved_approval_names_sorted(fc)
	if current:
		_save_despatch_approved_arrangement_history(
			fc,
			{"approval_names": current, "saved_at": _cstr(now_datetime())},
		)
	updated = _apply_despatch_approved_queue(fc, names)
	return {"updated": updated, "from_company": fc, "approval_names": names}


@frappe.whitelist()
def restore_despatch_approved_arrangement(from_company=None):
	fc = _cstr(from_company)
	if not fc:
		frappe.throw(_("From company is required."))
	history = _load_despatch_approved_arrangement_history(fc)
	if not history:
		frappe.throw(_("No previous arrangement to restore."))
	last = history.pop()
	frappe.defaults.set_global_default(
		_despatch_approved_arrangement_history_key(fc),
		json.dumps(history),
	)
	names = last.get("approval_names") or []
	updated = _apply_despatch_approved_queue(fc, names)
	return {"updated": updated, "from_company": fc, "approval_names": names}


@frappe.whitelist()
def reorder_despatch_approval_lines(name=None, line_names=None):
	if not name or not frappe.db.exists("Despatch Approval", name):
		frappe.throw(_("Despatch Approval not found."))
	da = frappe.get_doc("Despatch Approval", name)
	if da.status not in ("Pending Approval", "Draft"):
		frappe.throw(_("Only pending despatch can be reordered."))
	if isinstance(line_names, str):
		try:
			line_names = json.loads(line_names)
		except Exception:
			line_names = [x.strip() for x in line_names.split(",") if x.strip()]
	names = [n for n in (line_names or []) if _cstr(n)]
	if not names:
		return {"ok": True}
	by_name = {ln.name: ln for ln in (da.lines or [])}
	new_lines = []
	for nm in names:
		if nm in by_name:
			new_lines.append(by_name[nm])
	for ln in da.lines or []:
		if ln.name not in names:
			new_lines.append(ln)
	for i, ln in enumerate(new_lines, start=1):
		ln.idx = i
	da.lines = new_lines
	da.save(ignore_permissions=True)
	frappe.db.commit()
	return {"ok": True, "name": name}


@frappe.whitelist()
def prepare_delivery_note_from_despatch_approval(name=None):
	"""Return unsaved Delivery Note doc for desk form (operator saves manually)."""
	if not name or not frappe.db.exists("Despatch Approval", name):
		frappe.throw(_("Despatch Approval not found."))
	da = frappe.get_doc("Despatch Approval", name)
	if da.status != "Approved":
		frappe.throw(_("Despatch must be approved before creating Delivery Note."))
	active_dns = _sync_despatch_delivery_notes(da, persist=True)
	if active_dns:
		primary = active_dns[0]
		ds = cint(frappe.db.get_value("Delivery Note", primary, "docstatus") or 0)
		return {
			"ok": True,
			"mode": "existing",
			"delivery_note": primary,
			"docstatus": ds,
		}
	from production_entry.production_planning.despatch_delivery import build_delivery_note_from_despatch

	dn = build_delivery_note_from_despatch(da)
	return {"ok": True, "mode": "new", "doc": dn.as_dict(), "despatch_approval": da.name}


@frappe.whitelist()
def link_delivery_note_to_despatch(despatch_approval=None, delivery_note=None):
	"""Link saved Delivery Note back to Despatch Approval."""
	da_name = _cstr(despatch_approval)
	dn_name = _cstr(delivery_note)
	if not da_name or not frappe.db.exists("Despatch Approval", da_name):
		frappe.throw(_("Despatch Approval not found."))
	if not dn_name or not frappe.db.exists("Delivery Note", dn_name):
		frappe.throw(_("Delivery Note not found."))
	cur = _cstr(frappe.db.get_value("Despatch Approval", da_name, "delivery_note"))
	if cur and cur != dn_name and frappe.db.exists("Delivery Note", cur):
		frappe.throw(_("Despatch Approval already linked to {0}.").format(cur))
	frappe.db.set_value("Despatch Approval", da_name, "delivery_note", dn_name, update_modified=False)
	if frappe.db.has_column("Delivery Note", "custom_despatch_approval"):
		frappe.db.set_value("Delivery Note", dn_name, "custom_despatch_approval", da_name)
	frappe.db.commit()
	return {"ok": True, "despatch_approval": da_name, "delivery_note": dn_name}


@frappe.whitelist()
def repair_draft_dn_roll_width_item_mismatch(delivery_note=None, spr_name=None, dry_run=0):
	"""Fix SPR rolls where cut width ≠ FG item width, then rebuild this draft Delivery Note.

	Use for cases like JSB/2627/PL/0007 where 32\" cuts were stamped as 46\" FG on the SPR
	and then clubbed onto one DN item. Safe only while the DN is still draft.
	"""
	from production_entry.production_planning.doctype.shaft_production_run.shaft_production_run import (
		repair_spr_roll_width_item_mismatch,
	)

	dn_name = _cstr(delivery_note).strip()
	if dn_name and frappe.db.exists("Delivery Note", dn_name):
		ds = cint(frappe.db.get_value("Delivery Note", dn_name, "docstatus") or 0)
		if ds != 0:
			frappe.throw(_("Only draft Delivery Notes can be repaired this way. Cancel submitted notes first."))
	return repair_spr_roll_width_item_mismatch(
		spr_name=spr_name or None,
		delivery_note=dn_name or None,
		dry_run=cint(dry_run),
	)


@frappe.whitelist()
def get_delivery_note_item_rolls(delivery_note=None, item_code=None, child_name=None):
	"""Roll detail list for one Delivery Note item row (JSON or Despatch Approval fallback)."""
	dn_name = _cstr(delivery_note).strip()
	if not dn_name or not frappe.db.exists("Delivery Note", dn_name):
		frappe.throw(_("Delivery Note not found."))

	from production_entry.production_planning.despatch_delivery import (
		_line_get,
		_refresh_rolls_from_batch,
		_roll_detail_from_batch,
	)

	dn = frappe.get_doc("Delivery Note", dn_name)
	target_item = _cstr(item_code)
	dn_item = None
	if child_name:
		for row in dn.items or []:
			if row.name == child_name:
				dn_item = row
				break
	if not dn_item and target_item:
		for row in dn.items or []:
			if _cstr(row.item_code) == target_item:
				dn_item = row
				break

	rolls = []
	if dn_item:
		target_item = target_item or _cstr(dn_item.item_code)
		raw = _cstr(getattr(dn_item, "custom_despatch_rolls_json", None) or "")
		if raw:
			try:
				parsed = json.loads(raw)
				if isinstance(parsed, list):
					rolls = parsed
			except Exception:
				rolls = []

		# Fallback: rebuild rolls from Serial and Batch Bundle entries
		if not rolls:
			bundle = _cstr(getattr(dn_item, "serial_and_batch_bundle", None) or "")
			if bundle and frappe.db.exists("Serial and Batch Bundle", bundle):
				entries = frappe.get_all(
					"Serial and Batch Entry",
					filters={"parent": bundle},
					fields=["batch_no", "qty"],
					order_by="idx asc",
				)
				for e in entries:
					bn = _cstr(e.get("batch_no"))
					if not bn:
						continue
					rolls.append(_roll_detail_from_batch(bn, abs(flt(e.get("qty")))))

	if not rolls:
		da_name = _cstr(getattr(dn, "custom_despatch_approval", None) or "")
		if not da_name:
			linked = _despatch_approvals_referencing_dn(dn_name)
			da_name = linked[0] if linked else ""
		if da_name and frappe.db.exists("Despatch Approval", da_name):
			da = frappe.get_doc("Despatch Approval", da_name)
			for ln in da.lines or []:
				if target_item and _cstr(ln.item_code) != target_item:
					continue
				bn = _cstr(_line_get(ln, "batch_no"))
				qty = flt(_line_get(ln, "qty")) or flt(_line_get(ln, "net_weight"))
				if bn:
					rolls.append(_roll_detail_from_batch(bn, qty))

	# Always re-read quality/color/gsm/width/meters from Batch master
	rolls = _refresh_rolls_from_batch(rolls)

	total_kg = sum(flt(r.get("net_weight")) for r in rolls)
	return {
		"rolls": rolls,
		"item_code": target_item,
		"total_kg": total_kg,
		"roll_count": len(rolls),
		"delivery_note": dn_name,
		"docstatus": cint(dn.docstatus),
	}


@frappe.whitelist()
def move_despatch_approval_to_date(name=None, lane_date=None):
	"""Move approved despatch to another logistics lane date (like Production Table pull)."""
	da_name = _cstr(name).strip()
	if not da_name or not frappe.db.exists("Despatch Approval", da_name):
		frappe.throw(_("Despatch Approval not found."))
	if not lane_date:
		frappe.throw(_("Despatch date is required."))
	if not _has_da_lane_date_field():
		frappe.throw(_("Despatch lane date field missing — run bench migrate."))
	_set_despatch_lane_date(da_name, lane_date, update_modified=False)
	frappe.db.commit()
	return {"ok": True, "name": da_name, "lane_date": str(getdate(lane_date))}


@frappe.whitelist()
def get_despatch_approvals_for_delivery_note(delivery_note=None):
	"""List Despatch Approvals linked to this Delivery Note (read-only)."""
	dn_name = _cstr(delivery_note).strip()
	if not dn_name:
		return {"approvals": []}
	return {"approvals": _despatch_approvals_referencing_dn(dn_name)}


@frappe.whitelist()
def unlink_delivery_note_from_despatch(delivery_note=None, despatch_approval=None):
	"""Unlink Delivery Note from one Despatch Approval without deleting the DN."""
	dn_name = _cstr(delivery_note).strip()
	da_name = _cstr(despatch_approval).strip()
	if not dn_name:
		frappe.throw(_("Delivery Note is required."))
	if not da_name:
		frappe.throw(_("Despatch Approval is required."))
	if not _remove_dn_from_despatch_approval(da_name, dn_name):
		frappe.throw(
			_("Delivery Note {0} is not linked to Despatch Approval {1}.").format(dn_name, da_name)
		)
	frappe.db.commit()
	return {"ok": True, "unlinked": [da_name], "delivery_note": dn_name}


@frappe.whitelist()
def delete_draft_delivery_note(delivery_note=None, despatch_approval=None):
	"""Unlink then delete one draft DN that belongs to this Despatch Approval only."""
	dn_name = _cstr(delivery_note).strip()
	da_name = _cstr(despatch_approval).strip()
	if not dn_name or not frappe.db.exists("Delivery Note", dn_name):
		frappe.throw(_("Delivery Note not found."))
	if not da_name or not frappe.db.exists("Despatch Approval", da_name):
		frappe.throw(_("Despatch Approval is required."))
	ds = cint(frappe.db.get_value("Delivery Note", dn_name, "docstatus") or 0)
	if ds != 0:
		frappe.throw(_("Only draft Delivery Notes can be deleted. Cancel submitted notes instead."))

	da = frappe.get_doc("Despatch Approval", da_name)
	linked = _sync_despatch_delivery_notes(da, persist=False)
	if dn_name not in linked:
		frappe.throw(
			_("Delivery Note {0} is not linked to Despatch Approval {1}.").format(dn_name, da_name)
		)

	_remove_dn_from_despatch_approval(da_name, dn_name)
	frappe.delete_doc("Delivery Note", dn_name, ignore_permissions=True)
	frappe.db.commit()
	return {
		"ok": True,
		"deleted": dn_name,
		"despatch_approval": da_name,
		"clubbing_sheet": _cstr(getattr(da, "custom_clubbing_sheet", None) or ""),
	}


@frappe.whitelist()
def create_delivery_note_from_despatch_approval(name=None):
	"""Legacy alias — opens existing DN or returns unsaved doc (no auto-insert)."""
	return prepare_delivery_note_from_despatch_approval(name)


@frappe.whitelist()
def merge_despatch_approvals_onto_clubbing_sheet(approval_names=None, clubbing_sheet=None):
	"""Force-link one or more Despatch Approvals onto the same Clubbing Sheet.

	Use when split kanban cards should be one trip: stamps ``custom_clubbing_sheet``
	on each approval (and Planning Table rows when possible) so the next kanban
	reload merges them into a single card.
	"""
	if isinstance(approval_names, str):
		try:
			approval_names = json.loads(approval_names)
		except Exception:
			approval_names = [x.strip() for x in approval_names.split(",") if x.strip()]
	names = [_cstr(n) for n in (approval_names or []) if _cstr(n)]
	club = _cstr(clubbing_sheet)
	if not names:
		frappe.throw(_("Select at least one Despatch Approval."))
	if not club:
		# Infer from first approval that already has a club, else from planning rows.
		for nm in names:
			if not frappe.db.exists("Despatch Approval", nm):
				continue
			if _has_da_club_field():
				club = _cstr(frappe.db.get_value("Despatch Approval", nm, "custom_clubbing_sheet"))
			if club:
				break
		if not club:
			frappe.throw(_("clubbing_sheet is required (or stamp it on one of the approvals first)."))
	if not frappe.db.exists("DocType", "Clubbing Sheet") or not frappe.db.exists("Clubbing Sheet", club):
		frappe.throw(_("Clubbing Sheet {0} not found.").format(club))
	if not _has_da_club_field():
		frappe.throw(_("Despatch Approval is missing custom_clubbing_sheet — run migrate."))

	# Only stamp Planning rows whose party_code is actually on this Clubbing Sheet.
	club_parties = {
		_cstr(p).upper()
		for p in (
			frappe.get_all(
				"Clubbing Sheet Item",
				filters={"parent": club},
				pluck="party_code",
				limit_page_length=500,
			)
			or []
		)
		if _cstr(p)
	}

	updated = []
	skipped_foreign = 0
	for nm in names:
		if not frappe.db.exists("Despatch Approval", nm):
			continue
		frappe.db.set_value("Despatch Approval", nm, "custom_clubbing_sheet", club, update_modified=False)
		# Stamp planning rows linked on lines — only when order code matches the club.
		if _has_pt_club_fields():
			lines = frappe.get_all(
				"Despatch Approval Line",
				filters={"parent": nm},
				fields=["planning_table_row", "party_code"],
				limit_page_length=500,
			)
			for ln in lines or []:
				ptr = _cstr(ln.get("planning_table_row"))
				if not ptr or ptr.startswith("sprgrp:"):
					continue
				if not frappe.db.exists("Planning Table", ptr):
					continue
				line_party = _cstr(ln.get("party_code")).upper()
				ps_party = ""
				parent = frappe.db.get_value("Planning Table", ptr, "parent")
				if parent:
					ps_party = _cstr(
						frappe.db.get_value("Planning sheet", parent, "party_code")
					).upper()
				order_key = line_party or ps_party
				if club_parties and order_key and order_key not in club_parties:
					skipped_foreign += 1
					continue
				if ps_party and line_party and ps_party != line_party:
					skipped_foreign += 1
					continue
				frappe.db.set_value(
					"Planning Table", ptr, "custom_clubbing_sheet", club, update_modified=False
				)
		updated.append(nm)
	frappe.db.commit()
	return {
		"ok": True,
		"clubbing_sheet": club,
		"updated": updated,
		"skipped_foreign_planning_rows": skipped_foreign,
	}


@frappe.whitelist()
def get_despatch_approval_club_detail(name=None):
	"""Club scan progress for one Despatch Approval."""
	if not name or not frappe.db.exists("Despatch Approval", name):
		frappe.throw(_("Despatch Approval not found."))
	da = frappe.get_doc("Despatch Approval", name)
	club = _cstr(getattr(da, "custom_clubbing_sheet", None) or "")
	orders = {}
	scanned_total = 0
	line_total = 0
	for ln in da.lines or []:
		pc = _cstr(ln.party_code) or _("(no order)")
		om = orders.setdefault(
			pc,
			{
				"party_code": pc,
				"customer_name": _cstr(ln.customer_name),
				"loading_sequence": _cstr(getattr(ln, "custom_loading_sequence", None) or ""),
				"club_load_order": cint(getattr(ln, "custom_club_load_order", None) or 0),
				"total": 0,
				"scanned": 0,
				"batches": [],
			},
		)
		line_total += 1
		sc = cint(getattr(ln, "custom_scanned", None) or 0)
		if sc:
			scanned_total += 1
			om["scanned"] += 1
		om["total"] += 1
		om["batches"].append(
			{
				"line_name": ln.name,
				"batch_no": _cstr(ln.batch_no),
				"scanned": sc,
				"qty": flt(ln.qty),
			}
		)
		if not om["loading_sequence"]:
			om["loading_sequence"] = _cstr(getattr(ln, "custom_loading_sequence", None) or "")
		if not om["club_load_order"]:
			om["club_load_order"] = cint(getattr(ln, "custom_club_load_order", None) or 0)

	_fill_club_order_loading_sequences(
		orders,
		preferred_club="" if _is_standalone_club(club) else club,
		force=bool(club and not _is_standalone_club(club)),
	)
	# Keep DA line stamps in sync with the linked Clubbing Sheet (scan rules + UI).
	if club and not _is_standalone_club(club) and frappe.db.has_column(
		"Despatch Approval Line", "custom_loading_sequence"
	):
		for ln in da.lines or []:
			pc = _cstr(ln.party_code) or _("(no order)")
			seq = _cstr((orders.get(pc) or {}).get("loading_sequence"))
			if seq and _cstr(getattr(ln, "custom_loading_sequence", None) or "") != seq:
				frappe.db.set_value(
					"Despatch Approval Line",
					ln.name,
					"custom_loading_sequence",
					seq,
					update_modified=False,
				)
				ln.custom_loading_sequence = seq
	club_orders = sorted(
		orders.values(),
		key=lambda o: (
			_despatch_position_load_rank(o.get("loading_sequence")),
			cint(o.get("club_load_order") or 0) or 9999,
			_cstr(o.get("party_code")),
		),
	)
	# Active order only when part-load position sequence is enforced.
	# Full Load: no forced order — any roll on the card may be scanned.
	active = ""
	if _despatch_enforces_position_load_sequence(da.lines or []):
		for o in club_orders:
			if cint(o.get("scanned") or 0) < cint(o.get("total") or 0):
				active = o["party_code"]
				break

	dn_list = _sync_despatch_delivery_notes(da, persist=True)

	return {
		"ok": True,
		"name": da.name,
		"status": da.status,
		"clubbing_sheet": club,
		"club_orders": club_orders,
		"active_party_code": active,
		"scanned_total": scanned_total,
		"scan_line_total": line_total,
		"scan_complete": line_total > 0 and scanned_total >= line_total,
		"delivery_notes": dn_list,
		"delivery_note": dn_list[0] if dn_list else "",
	}


def _despatch_roll_scan_parts(value):
	"""Split a roll barcode into (batch prefix, roll number).

	'JS-0107269/6' -> ('JS0107269', 6). Roll number is None for a batch-only scan.
	"""
	key = _batch_match_key(value)
	if not key:
		return "", None
	m = re.match(r"^(.*?)/(\d+)$", key)
	if not m:
		return key, None
	return m.group(1), int(m.group(2))


def _despatch_roll_scan_equal(line_batch, scanned):
	"""Exact roll-level match for despatch scanning.

	Each roll is its own line even when the batch series repeats, so
	JS-0107269/6 must never match JS-0107269/7 (same batch, different roll) or
	JS-0107268/6 (same roll number, different batch). Only scanner normalisation
	(prefix fixes, punctuation, /6 vs /06) is tolerated — never fuzzy distance.
	"""
	lb = _cstr(line_batch).strip()
	sc = _cstr(scanned).strip()
	if not lb or not sc:
		return False
	if lb == sc:
		return True
	lk, sk = _batch_match_key(lb), _batch_match_key(sc)
	if not lk or not sk:
		return False
	if lk == sk:
		return True
	line_prefix, line_roll = _despatch_roll_scan_parts(lb)
	scan_prefix, scan_roll = _despatch_roll_scan_parts(sc)
	if line_roll is None or scan_roll is None:
		return False
	return line_prefix == scan_prefix and line_roll == scan_roll


def _despatch_find_scan_match(lines, barcode, unscanned_only=False):
	"""Resolve a scanned barcode to one despatch line.

	Returns (line, ambiguous_lines). A batch-only scan (no roll number) matches
	just one remaining roll of that batch; otherwise it is reported ambiguous so
	the operator scans the full roll number.

	Also accepts a packed child roll barcode when the DA line is the Bundle
	Stickers …-Bn parent (so Logistics can scan either the bundle or a child).
	"""
	pool = [
		ln
		for ln in (lines or [])
		if not unscanned_only or not cint(getattr(ln, "custom_scanned", None) or 0)
	]
	for ln in pool:
		if _despatch_roll_scan_equal(_cstr(ln.batch_no), barcode):
			return ln, []

	# Child roll → parent …-Bn line on this DA.
	bc = _cstr(barcode).strip()
	parent_bn = _bundle_parent_batch_for_child(bc) if bc else ""
	if parent_bn:
		for ln in pool:
			if _cstr(ln.batch_no) == parent_bn:
				return ln, []

	scan_prefix, scan_roll = _despatch_roll_scan_parts(barcode)
	if scan_roll is None and scan_prefix:
		candidates = [
			ln
			for ln in pool
			if _despatch_roll_scan_parts(_cstr(ln.batch_no))[0] == scan_prefix
		]
		if len(candidates) == 1:
			return candidates[0], []
		if len(candidates) > 1:
			return None, candidates
	return None, []


def _despatch_is_position_load_sequence(seq):
	"""Inside / Outside / Center* require truck-position load order while scanning."""
	s = _cstr(seq).strip().lower()
	return s.startswith("inside") or s.startswith("outside") or s.startswith("center")


def _despatch_position_load_rank(seq):
	"""Truck load order rank: Inside first, then Center 1..N, Outside last.

	Numeric ``custom_club_load_order`` can be inverted after re-club / manual edits;
	always prefer the loading_sequence label for scan gating.
	"""
	import re

	s = _cstr(seq).strip().lower()
	if not s:
		return 500
	if s.startswith("inside"):
		return 10
	if s.startswith("center"):
		m = re.search(r"(\d+)", s)
		n = cint(m.group(1)) if m else 1
		return 20 + max(n, 1)
	if s.startswith("outside"):
		return 90
	# Full Load / Booking / other — no position preference
	return 500


def _despatch_enforces_position_load_sequence(lines):
	"""Part-load truck: scan orders in Inside → Center → Outside sequence.

	Full Load (and Booking) labels do not enforce order-by-order scanning —
	any unscanned roll on the despatch may be scanned in any order.

	Decision is per *order* (party), not per stray line stamp: if every order
	on the card is Full Load / Booking, scanning is free even when a few lines
	still carry an old Inside/Outside value.
	"""
	by_pc = {}
	for ln in lines or []:
		pc = _cstr(getattr(ln, "party_code", None) or "") or ""
		seq = _cstr(getattr(ln, "custom_loading_sequence", None) or "")
		if not pc:
			# No party key — still consider the line sequence
			if _despatch_is_position_load_sequence(seq):
				return True
			continue
		# Prefer first non-empty sequence for the order
		if pc not in by_pc or not by_pc[pc]:
			by_pc[pc] = seq

	if not by_pc:
		return False

	def _is_free_load(seq):
		s = _cstr(seq).strip().lower()
		return (not s) or s.startswith("full") or s.startswith("booking")

	party_seqs = list(by_pc.values())
	if party_seqs and all(_is_free_load(s) for s in party_seqs):
		return False
	return any(_despatch_is_position_load_sequence(s) for s in party_seqs)


def _sync_da_loading_sequences_from_club(da):
	"""Overwrite DA line loading_sequence from the linked Clubbing Sheet.

	Kanban UI already shows club values; scan must use the same source so
	Full Load cards are not gated by stale Inside/Outside line stamps.
	"""
	if not da or not frappe.db.has_column("Despatch Approval Line", "custom_loading_sequence"):
		return
	club = _cstr(getattr(da, "custom_clubbing_sheet", None) or "")
	if not club or _is_standalone_club(club):
		return
	order_map = {}
	for ln in da.lines or []:
		pc = _cstr(ln.party_code) or ""
		if not pc:
			continue
		order_map.setdefault(
			pc,
			{"loading_sequence": _cstr(getattr(ln, "custom_loading_sequence", None) or "")},
		)
	if not order_map:
		return
	_fill_club_order_loading_sequences(order_map, preferred_club=club, force=True)
	for ln in da.lines or []:
		pc = _cstr(ln.party_code) or ""
		seq = _cstr((order_map.get(pc) or {}).get("loading_sequence"))
		if not seq:
			continue
		cur = _cstr(getattr(ln, "custom_loading_sequence", None) or "")
		if cur == seq:
			continue
		ln.custom_loading_sequence = seq
		if getattr(ln, "name", None):
			frappe.db.set_value(
				"Despatch Approval Line",
				ln.name,
				"custom_loading_sequence",
				seq,
				update_modified=False,
			)


def _zero_despatch_batch_on_delivery_notes(da, batch_no):
	"""Set this roll's qty to 0 on draft Delivery Notes. Keep the item row."""
	batch_no = _cstr(batch_no).strip()
	if not batch_no:
		return
	names = _sync_despatch_delivery_notes(da, persist=False) or []
	for dn_name in names:
		if not dn_name or not frappe.db.exists("Delivery Note", dn_name):
			continue
		dn = frappe.get_doc("Delivery Note", dn_name)
		if cint(dn.docstatus) != 0:
			continue
		changed = False
		for item in dn.items or []:
			bundle_name = _cstr(getattr(item, "serial_and_batch_bundle", None) or "")
			removed_qty = 0.0
			if bundle_name and frappe.db.exists("Serial and Batch Bundle", bundle_name):
				bundle = frappe.get_doc("Serial and Batch Bundle", bundle_name)
				for entry in bundle.entries or []:
					if _cstr(entry.batch_no) != batch_no:
						continue
					removed_qty += flt(entry.qty)
					entry.qty = 0
					changed = True
				if changed:
					bundle.save(ignore_permissions=True)
			elif _cstr(getattr(item, "batch_no", None) or "") == batch_no:
				removed_qty = flt(item.qty)
				item.qty = 0
				changed = True
			if removed_qty > 0 and flt(item.qty) > 0:
				item.qty = max(flt(item.qty) - removed_qty, 0)
				changed = True
		if changed:
			dn.flags.ignore_validate = True
			dn.save(ignore_permissions=True)


@frappe.whitelist()
def record_despatch_club_scan(name=None, barcode=None, confirm_unscan=0):
	"""Mark one approved batch as scanned. A second scan can set scanned qty back to 0."""
	if not name or not frappe.db.exists("Despatch Approval", name):
		frappe.throw(_("Despatch Approval not found."))
	bc = _cstr(barcode).strip()
	if not bc:
		frappe.throw(_("Scan a batch barcode."))
	if not _has_dal_scan_field():
		frappe.throw(_("Scan field missing — run bench migrate (custom_scanned)."))

	da = frappe.get_doc("Despatch Approval", name)
	if da.status != "Approved":
		frappe.throw(_("Despatch must be Approved before scanning."))
	confirm_unscan = cint(confirm_unscan)

	found, ambiguous = _despatch_find_scan_match(list(da.lines or []), bc)
	if not found and ambiguous:
		return {
			"ok": False,
			"wrong_roll": True,
			"batch_no": bc,
			"message": _("Batch {0} has {1} rolls. Scan the full roll number (e.g. {2}).").format(
				bc, len(ambiguous), _cstr(ambiguous[0].batch_no)
			),
		}
	if found and cint(getattr(found, "custom_scanned", None) or 0):
		batch = _cstr(found.batch_no) or bc
		if not confirm_unscan:
			return {
				"ok": True,
				"ask_unscan": True,
				"duplicate": True,
				"batch_no": batch,
				"party_code": _cstr(found.party_code),
				"message": _("Roll {0} already scanned.").format(batch),
			}
		found.custom_scanned = 0
		da.save(ignore_permissions=True)
		log_removed_roll(
			"Despatch Approval",
			da.name,
			batch,
			party_code=_cstr(found.party_code),
			item_code=_cstr(getattr(found, "item_code", None) or ""),
		)
		_zero_despatch_batch_on_delivery_notes(da, batch)
		frappe.db.commit()
		detail = get_despatch_approval_club_detail(name)
		detail["batch_no"] = batch
		detail["unscanned"] = True
		detail["message"] = _("Scanned qty for {0} set to 0.").format(batch)
		return detail

	# Align line stamps with Clubbing Sheet (Full Load vs Inside/Outside) before gating.
	_sync_da_loading_sequences_from_club(da)

	all_lines = list(da.lines or [])
	if not any(not cint(getattr(ln, "custom_scanned", None) or 0) for ln in all_lines):
		return {"ok": True, "already_complete": True, "message": _("All rolls already scanned.")}

	# Full Load: accept any unscanned roll on this DA (any order).
	# Inside / Outside / Center: must finish orders in load-sequence order.
	enforce_seq = _despatch_enforces_position_load_sequence(all_lines)
	active_pc = None
	scan_pool = all_lines

	if enforce_seq:
		orders = {}
		for ln in all_lines:
			pc = _cstr(ln.party_code) or ""
			seq = _cstr(getattr(ln, "custom_loading_sequence", None) or "")
			om = orders.setdefault(
				pc,
				{
					"load_order": cint(getattr(ln, "custom_club_load_order", None) or 0),
					"seq": seq,
					"pos_rank": _despatch_position_load_rank(seq),
					"lines": [],
				},
			)
			om["lines"].append(ln)
			if not om["load_order"]:
				om["load_order"] = cint(getattr(ln, "custom_club_load_order", None) or 0)
			if not om["seq"] and seq:
				om["seq"] = seq
				om["pos_rank"] = _despatch_position_load_rank(seq)

		# Inside → Center → Outside (not raw club_load_order, which can be inverted).
		ordered_pcs = sorted(
			orders.keys(),
			key=lambda p: (
				orders[p]["pos_rank"],
				orders[p]["load_order"] or 9999,
				p,
			),
		)
		for pc in ordered_pcs:
			lines = orders[pc]["lines"]
			if any(not cint(getattr(ln, "custom_scanned", None) or 0) for ln in lines):
				active_pc = pc
				break
		if active_pc is None:
			return {"ok": True, "already_complete": True, "message": _("All rolls already scanned.")}
		scan_pool = orders[active_pc]["lines"]

	match, ambiguous = _despatch_find_scan_match(scan_pool, bc, unscanned_only=True)
	if not match and ambiguous:
		return {
			"ok": False,
			"wrong_roll": True,
			"batch_no": bc,
			"message": _("Batch {0} has {1} rolls pending. Scan the full roll number (e.g. {2}).").format(
				bc, len(ambiguous), _cstr(ambiguous[0].batch_no)
			),
		}

	if not match:
		if enforce_seq:
			for ln in all_lines:
				if _despatch_roll_scan_equal(_cstr(ln.batch_no), bc):
					return {
						"ok": False,
						"wrong_roll": True,
						"batch_no": bc,
						"message": _("Roll {0} belongs to order {1}. Finish order {2} first.").format(
							bc, _cstr(ln.party_code), active_pc or "—"
						),
					}
		return {
			"ok": False,
			"wrong_roll": True,
			"batch_no": bc,
			"message": _("Roll {0} is not on this despatch approval.").format(bc),
		}

	bc = _cstr(match.batch_no) or bc
	party_code = _cstr(match.party_code) or active_pc or ""
	match.custom_scanned = 1
	da.save(ignore_permissions=True)
	frappe.db.commit()
	detail = get_despatch_approval_club_detail(name)
	detail["batch_no"] = bc
	detail["party_code"] = party_code
	detail["message"] = _("Scanned {0} for order {1}").format(bc, party_code or "—")
	return detail


def _resolve_club_despatch_approval_names(name, approval_names=None):
	"""Primary + linked / same-club Approved Despatch Approvals (deduped, stable order)."""
	names = []
	seen = set()

	def _add(nm):
		nm = _cstr(nm)
		if not nm or nm in seen:
			return
		if not frappe.db.exists("Despatch Approval", nm):
			return
		seen.add(nm)
		names.append(nm)

	_add(name)
	linked_passed = False
	if approval_names:
		raw = approval_names
		if isinstance(raw, str):
			try:
				parsed = json.loads(raw)
				raw = parsed if isinstance(parsed, list) else [raw]
			except Exception:
				raw = [x.strip() for x in raw.split(",") if x.strip()]
		for nm in raw or []:
			before = len(names)
			_add(nm)
			if len(names) > before:
				linked_passed = True

	# Only auto-discover same-club siblings when the client did not send linked
	# approvals — otherwise unrelated DAs stamped on the same sheet get merged.
	if not linked_passed:
		primary_club = ""
		if _has_da_club_field() and name and frappe.db.exists("Despatch Approval", name):
			primary_club = _cstr(
				frappe.db.get_value("Despatch Approval", name, "custom_clubbing_sheet") or ""
			)
		if primary_club and not _is_standalone_club(primary_club):
			siblings = frappe.get_all(
				"Despatch Approval",
				filters={"custom_clubbing_sheet": primary_club, "status": "Approved"},
				pluck="name",
			) or []
			for nm in siblings:
				_add(nm)
	return names


def _dn_order_codes(dn_name):
	"""Party / order codes present on a Delivery Note's items."""
	codes = set()
	if not dn_name or not frappe.db.exists("Delivery Note", dn_name):
		return codes
	dn = frappe.get_doc("Delivery Note", dn_name)
	for it in dn.items or []:
		for fld in ("custom_order_code", "order_code", "party_code"):
			v = _cstr(getattr(it, fld, None) or "")
			if v:
				codes.add(v)
	return codes


def _filter_dns_for_party_codes(dn_list, party_codes):
	"""Keep only Delivery Notes that belong to one of the given order codes."""
	pcs = {_cstr(p) for p in (party_codes or []) if _cstr(p)}
	out = []
	seen = set()
	for dn in dn_list or []:
		dn = _cstr(dn)
		if not dn or dn in seen:
			continue
		if not frappe.db.exists("Delivery Note", dn):
			continue
		if cint(frappe.db.get_value("Delivery Note", dn, "docstatus") or 0) >= 2:
			continue
		dn_pcs = _dn_order_codes(dn)
		# Keep if order codes overlap, or DN has no order metadata (legacy).
		if pcs and dn_pcs and not (dn_pcs & pcs):
			continue
		seen.add(dn)
		out.append(dn)
	return out


def _party_codes_on_despatch(da):
	codes = []
	seen = set()
	lines = getattr(da, "lines", None) or (da.get("lines") if isinstance(da, dict) else None) or []
	for ln in lines:
		if isinstance(ln, dict):
			pc = _cstr(ln.get("party_code"))
		else:
			pc = _cstr(getattr(ln, "party_code", None))
		if pc and pc not in seen:
			seen.add(pc)
			codes.append(pc)
	return codes


def _delete_draft_delivery_note_quiet(dn_name):
	dn_name = _cstr(dn_name)
	if not dn_name or not frappe.db.exists("Delivery Note", dn_name):
		return
	ds = cint(frappe.db.get_value("Delivery Note", dn_name, "docstatus") or 0)
	if ds != 0:
		return
	# Unlink from any Despatch Approval first.
	for da_name in _despatch_approvals_referencing_dn(dn_name):
		cur = _sync_despatch_delivery_notes(da_name, persist=False) or []
		remaining = [n for n in cur if _cstr(n) != dn_name]
		_save_delivery_notes_json(da_name, remaining)
		primary = remaining[0] if remaining else ""
		frappe.db.set_value(
			"Despatch Approval", da_name, "delivery_note", primary, update_modified=False
		)
	frappe.delete_doc("Delivery Note", dn_name, ignore_permissions=True, force=1)


@frappe.whitelist()
def create_draft_delivery_notes_from_despatch(name=None, approval_names=None):
	"""Create draft Delivery Notes — one per order code on the club card.

	Multiple Despatch Approvals on the same club that share the same order code
	(e.g. sea green on a sibling DA) are merged into a single Delivery Note.
	"""
	from production_entry.production_planning.despatch_delivery import (
		_line_despatch_customer,
		_line_get,
		_link_dn_item_bundles,
		build_delivery_note_from_despatch,
		stock_company_for_despatch_line,
	)

	if not name or not frappe.db.exists("Despatch Approval", name):
		frappe.throw(_("Despatch Approval not found."))

	da_names = _resolve_club_despatch_approval_names(name, approval_names)
	if not da_names:
		frappe.throw(_("Despatch Approval not found."))

	docs = []
	for da_name in da_names:
		da = frappe.get_doc("Despatch Approval", da_name)
		if _cstr(da.status) != "Approved":
			continue
		docs.append(da)
	if not docs:
		frappe.throw(_("Despatch must be approved before creating Delivery Notes."))

	# Bucket scanned lines by (despatch_customer, party_code, stock_company).
	# Stock company = warehouse that currently holds the roll — required so a club
	# that mixes JSB + Thusma FG does not put a TSNPL warehouse on a JSB DN.
	buckets = {}
	for da in docs:
		fc_default = _cstr(da.from_company)
		for ln in da.lines or []:
			if _has_dal_scan_field() and not cint(getattr(ln, "custom_scanned", None) or 0):
				continue
			pc = _cstr(_line_get(ln, "party_code"))
			dc = _line_despatch_customer(ln)
			stock_co = stock_company_for_despatch_line(ln, fc_default) or fc_default
			key = (dc, pc, stock_co)
			slot = buckets.setdefault(key, {"rows": [], "das": [], "company": stock_co})
			slot["rows"].append(_line_as_new_child_dict(ln))
			if da.name not in slot["das"]:
				slot["das"].append(da.name)

	if not buckets:
		frappe.throw(_("Scan at least one roll before creating Delivery Notes."))

	# Existing club DNs: submitted party codes stay covered; draft DNs for a
	# party are replaced so same-order sibling rolls land on one DN.
	submitted_pcs = set()
	draft_dns_by_pc = {}
	existing_all = []
	for da in docs:
		for dn_name in _sync_despatch_delivery_notes(da, persist=True) or []:
			dn_name = _cstr(dn_name)
			if not dn_name or dn_name in existing_all:
				continue
			existing_all.append(dn_name)
			ds = cint(frappe.db.get_value("Delivery Note", dn_name, "docstatus") or 0)
			pcs = _dn_order_codes(dn_name)
			if ds >= 1:
				submitted_pcs |= pcs
			else:
				for pc in pcs or {""}:
					draft_dns_by_pc.setdefault(pc, [])
					if dn_name not in draft_dns_by_pc[pc]:
						draft_dns_by_pc[pc].append(dn_name)

	primary = docs[0]
	created = []
	kept = []
	seen_out = set()

	def _dn_roll_count(dn_name):
		n = 0
		if not dn_name or not frappe.db.exists("Delivery Note", dn_name):
			return 0
		dn = frappe.get_doc("Delivery Note", dn_name)
		for it in dn.items or []:
			raw = _cstr(getattr(it, "custom_despatch_rolls_json", None) or "")
			if raw:
				try:
					arr = json.loads(raw)
					if isinstance(arr, list):
						n += len(arr)
						continue
				except Exception:
					pass
			n += 1
		return n

	def _link_dn_to_das(dn_name, da_list):
		for da_name in da_list or [primary.name]:
			cur = _sync_despatch_delivery_notes(da_name, persist=False) or []
			merged = []
			seen_m = set()
			for nm in list(cur) + [dn_name]:
				nm = _cstr(nm)
				if not nm or nm in seen_m or not frappe.db.exists("Delivery Note", nm):
					continue
				if cint(frappe.db.get_value("Delivery Note", nm, "docstatus") or 0) == 2:
					continue
				seen_m.add(nm)
				merged.append(nm)
			_save_delivery_notes_json(da_name, merged)
			frappe.db.set_value(
				"Despatch Approval",
				da_name,
				"delivery_note",
				merged[0] if merged else "",
				update_modified=False,
			)

	for (dc, pc, stock_co), slot in buckets.items():
		expected_rolls = len(slot["rows"] or [])
		dn_company = _cstr(slot.get("company") or stock_co or primary.from_company)
		if pc and pc in submitted_pcs:
			for dn_name in existing_all:
				if pc in _dn_order_codes(dn_name) and dn_name not in seen_out:
					# Keep submitted DN only when its company matches this stock bucket.
					dn_co = _cstr(frappe.db.get_value("Delivery Note", dn_name, "company"))
					if dn_co and dn_company and dn_co != dn_company:
						continue
					seen_out.add(dn_name)
					kept.append(dn_name)
					_link_dn_to_das(dn_name, slot["das"])
			continue

		drafts = [
			dn
			for dn in (draft_dns_by_pc.get(pc) or [])
			if frappe.db.exists("Delivery Note", dn)
			and cint(frappe.db.get_value("Delivery Note", dn, "docstatus") or 0) == 0
			and (
				not dn_company
				or _cstr(frappe.db.get_value("Delivery Note", dn, "company")) in ("", dn_company)
			)
		]
		# Also catch drafts with empty order-code metadata that belong to contributing DAs.
		if not drafts and not pc:
			drafts = [
				dn
				for dn in (draft_dns_by_pc.get("") or [])
				if not dn_company
				or _cstr(frappe.db.get_value("Delivery Note", dn, "company")) in ("", dn_company)
			]

		draft_rolls = sum(_dn_roll_count(dn) for dn in drafts)
		# One complete draft already covers every scanned roll for this order — keep it.
		if len(drafts) == 1 and draft_rolls >= expected_rolls:
			dn_name = drafts[0]
			if dn_name not in seen_out:
				seen_out.add(dn_name)
				kept.append(dn_name)
			# Refresh transporter / driver / vehicle from Clubbing Sheet.
			try:
				from production_entry.production_planning.despatch_delivery import (
					_apply_clubbing_transporter_to_dn,
				)

				dn_doc = frappe.get_doc("Delivery Note", dn_name)
				_apply_clubbing_transporter_to_dn(dn_doc, primary)
				dn_doc.save(ignore_permissions=True)
			except Exception:
				frappe.log_error(frappe.get_traceback(), "refresh DN transporter from club")
			_link_dn_to_das(dn_name, slot["das"])
			continue

		# Split drafts or incomplete rolls → delete drafts and recreate one DN.
		for dn_name in drafts:
			_delete_draft_delivery_note_quiet(dn_name)

		dn_source = frappe.copy_doc(primary)
		dn_source.set("lines", [])
		# DN company must match the warehouse that holds these rolls.
		dn_source.from_company = dn_company
		for row in slot["rows"]:
			dn_source.append("lines", row)

		dn = build_delivery_note_from_despatch(
			dn_source,
			party_code=pc,
			despatch_customer=dc or None,
			company=dn_company,
		)
		dn.insert(ignore_permissions=True)
		_link_dn_item_bundles(dn)
		created.append(dn.name)
		seen_out.add(dn.name)
		_link_dn_to_das(dn.name, slot["das"])

	all_dns = []
	seen_final = set()
	for nm in created + kept + existing_all:
		nm = _cstr(nm)
		if not nm or nm in seen_final:
			continue
		if not frappe.db.exists("Delivery Note", nm):
			continue
		if cint(frappe.db.get_value("Delivery Note", nm, "docstatus") or 0) >= 2:
			continue
		seen_final.add(nm)
		all_dns.append(nm)

	# Stamp each DA with only DNs for its own order codes (never other orders
	# that happen to share the same Clubbing Sheet).
	for da_name in da_names:
		da_doc = frappe.get_doc("Despatch Approval", da_name)
		pcs = _party_codes_on_despatch(da_doc)
		relevant = _filter_dns_for_party_codes(all_dns, pcs)
		_save_delivery_notes_json(da_name, relevant)
		frappe.db.set_value(
			"Despatch Approval",
			da_name,
			"delivery_note",
			relevant[0] if relevant else "",
			update_modified=False,
		)

	if not all_dns:
		frappe.throw(_("No Delivery Notes created."))

	# Return DNs for the caller's card orders (primary + linked), not every DN
	# created for unrelated siblings on the same sheet.
	caller_pcs = set()
	for da_name in da_names:
		caller_pcs |= set(_party_codes_on_despatch(frappe.get_doc("Despatch Approval", da_name)))
	return_dns = _filter_dns_for_party_codes(all_dns, caller_pcs) or all_dns

	frappe.db.commit()
	return {
		"ok": True,
		"mode": "created" if created else "existing",
		"delivery_notes": return_dns,
		"despatch_approvals": da_names,
		"created": created,
	}


def _line_as_new_child_dict(ln):
	"""Copy a Despatch Approval Line for append onto another parent."""
	row = ln.as_dict() if hasattr(ln, "as_dict") else dict(ln)
	for key in ("name", "parent", "parentfield", "parenttype", "idx", "creation", "modified", "owner", "modified_by"):
		row.pop(key, None)
	return row


def _resolve_balance_clubbing_sheet(clubbing_sheet, source_club=None):
	"""Validate Clubbing Sheet for Split Rolls / Link Clubbing Sheet.

	Returns real club name, or "" to keep standalone.
	"""
	target = _cstr(clubbing_sheet)
	if not target:
		return ""
	if _is_standalone_club(target):
		frappe.throw(_("Invalid Clubbing Sheet selection."))
	if not frappe.db.exists("DocType", "Clubbing Sheet") or not frappe.db.exists(
		"Clubbing Sheet", target
	):
		frappe.throw(_("Clubbing Sheet {0} not found.").format(target))
	if cint(frappe.db.get_value("Clubbing Sheet", target, "docstatus")) == 2:
		frappe.throw(_("Clubbing Sheet {0} is cancelled.").format(target))
	src = _cstr(source_club)
	if src and not _is_standalone_club(src) and target == src:
		frappe.throw(
			_(
				"Pick a different Clubbing Sheet for the balance vehicle — not {0}."
			).format(src)
		)
	return target


def _da_has_blocking_load_activity(da) -> bool:
	"""True when scan/DN already started — block silent club moves."""
	if not da:
		return False
	# Any submitted / draft DN linked to this approval.
	try:
		dns = _sync_despatch_delivery_notes(da, persist=False) or []
		if dns:
			return True
	except Exception:
		pass
	if _has_dal_scan_field():
		scanned = 0
		for row in da.get("lines") or []:
			scanned += cint(getattr(row, "custom_scanned", None) or 0)
		if scanned > 0:
			return True
	load_status = _cstr(getattr(da, "custom_load_status", None) or "").lower()
	if load_status in ("running", "paused", "stopped", "complete", "completed"):
		return True
	return False


def _sync_planning_table_club_for_da(da, target_club: str) -> int:
	"""Stamp Planning Table.custom_clubbing_sheet for party codes / PT rows on this DA."""
	if not da or not _has_pt_club_fields():
		return 0
	pt_names = set()
	party_codes = set()
	for row in da.get("lines") or []:
		ptr = _cstr(getattr(row, "planning_table_row", None) or getattr(row, "custom_planning_table_row", None))
		if ptr:
			pt_names.add(ptr)
		pc = _cstr(getattr(row, "party_code", None))
		if pc:
			party_codes.add(pc)
	updated = 0
	if pt_names:
		for pt in pt_names:
			if not frappe.db.exists("Planning Table", pt):
				continue
			frappe.db.set_value(
				"Planning Table",
				pt,
				"custom_clubbing_sheet",
				target_club,
				update_modified=False,
			)
			updated += 1
	elif party_codes and frappe.db.has_column("Planning Table", "party_code"):
		for pc in party_codes:
			names = frappe.get_all(
				"Planning Table",
				filters={"party_code": pc},
				pluck="name",
				limit_page_length=50,
			) or []
			for pt in names:
				frappe.db.set_value(
					"Planning Table",
					pt,
					"custom_clubbing_sheet",
					target_club,
					update_modified=False,
				)
				updated += 1
	return updated


@frappe.whitelist()
def attach_despatch_approval_to_clubbing_sheet(name=None, clubbing_sheet=None, force=0):
	"""Link or change the Clubbing Sheet on a Despatch Approval / Logistics card.

	Used for:
	- Split Rolls / standalone cards (no club yet)
	- Re-clubbed orders still stuck on the old sheet (Change Clubbing Sheet)
	"""
	if not name or not frappe.db.exists("Despatch Approval", name):
		frappe.throw(_("Despatch Approval not found."))
	if not _has_da_club_field():
		frappe.throw(_("Despatch Approval is missing custom_clubbing_sheet."))

	da = frappe.get_doc("Despatch Approval", name)
	current = _cstr(getattr(da, "custom_clubbing_sheet", None) or "")
	source_hint = current if not _is_standalone_club(current) else ""
	target = _resolve_balance_clubbing_sheet(clubbing_sheet, source_club=source_hint)
	if not target:
		frappe.throw(_("Select a Clubbing Sheet."))

	if current and current == target:
		transport = _clubbing_sheet_transport_fields([target]).get(target) or {}
		return {
			"ok": True,
			"name": da.name,
			"clubbing_sheet": target,
			"vehicle_no": _cstr(transport.get("vehicle_no")),
			"message": _("Already linked to {0}.").format(target),
		}

	if not cint(force) and _da_has_blocking_load_activity(da):
		frappe.throw(
			_(
				"Cannot change Clubbing Sheet after loading/DN has started on {0}. "
				"Use Split Rolls for unscanned balance, or clear scans first."
			).format(da.name)
		)

	# Also retarget sibling Approved DAs that share the same old club + overlapping party codes
	# when this card is a merged multi-approval kanban card (caller may pass primary only).
	names_to_update = {da.name}
	if current and not _is_standalone_club(current):
		party_on_da = {
			_cstr(getattr(r, "party_code", None))
			for r in (da.get("lines") or [])
			if _cstr(getattr(r, "party_code", None))
		}
		if party_on_da:
			siblings = frappe.get_all(
				"Despatch Approval",
				filters={"custom_clubbing_sheet": current, "status": "Approved"},
				pluck="name",
			) or []
			for sib_name in siblings:
				if sib_name == da.name:
					continue
				sib = frappe.get_doc("Despatch Approval", sib_name)
				sib_parties = {
					_cstr(getattr(r, "party_code", None))
					for r in (sib.get("lines") or [])
					if _cstr(getattr(r, "party_code", None))
				}
				# Only move siblings that are entirely for parties already on this DA
				# (avoids dragging unrelated orders off the old vehicle).
				if sib_parties and sib_parties.issubset(party_on_da):
					if not _da_has_blocking_load_activity(sib) or cint(force):
						names_to_update.add(sib_name)

	for nm in names_to_update:
		frappe.db.set_value(
			"Despatch Approval",
			nm,
			"custom_clubbing_sheet",
			target,
			update_modified=True,
		)
		try:
			doc = frappe.get_doc("Despatch Approval", nm)
			_sync_planning_table_club_for_da(doc, target)
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"sync_pt_club:{nm}")

	frappe.db.commit()
	transport = _clubbing_sheet_transport_fields([target]).get(target) or {}
	vehicle = _cstr(transport.get("vehicle_no"))
	changed = current and current != target
	if changed:
		msg = _("Moved {0} from {1} → {2}.").format(
			", ".join(sorted(names_to_update)), current or "—", target
		)
	else:
		msg = _("Linked {0} to Clubbing Sheet {1}.").format(
			", ".join(sorted(names_to_update)), target
		)
	if not vehicle:
		msg = _(
			"{0} Vehicle is empty on that sheet — set Vehicle on {1} and refresh Logistics."
		).format(msg, target)
	return {
		"ok": True,
		"name": da.name,
		"updated": sorted(names_to_update),
		"clubbing_sheet": target,
		"vehicle_no": vehicle,
		"previous_clubbing_sheet": current or "",
		"message": msg,
	}


@frappe.whitelist()
def split_unscanned_despatch_rolls(name=None, clubbing_sheet=None):
	"""Move unscanned rolls from a Despatch Approval (that already has a DN) onto a new Approved card.

	Shown on Logistics Kanban when:
	- Delivery Note already exists on the card
	- scanned_total < scan_line_total

	Optional ``clubbing_sheet``: link the new balance card to that Clubbing Sheet
	(Vehicle 2). If omitted, the card stays standalone until linked later.
	"""
	if not name or not frappe.db.exists("Despatch Approval", name):
		frappe.throw(_("Despatch Approval not found."))
	if not _has_dal_scan_field():
		frappe.throw(_("Scan field missing — run bench migrate (custom_scanned)."))

	source = frappe.get_doc("Despatch Approval", name)
	if _cstr(source.status) != "Approved":
		frappe.throw(_("Only Approved despatch cards can be split."))

	dn_list = _sync_despatch_delivery_notes(source, persist=True)
	if not dn_list:
		frappe.throw(_("Create Delivery Notes first, then use Split Rolls for the balance."))

	# Include sibling DAs on the same clubbing sheet (merged kanban card).
	da_names = [source.name]
	club = _cstr(getattr(source, "custom_clubbing_sheet", None) or "") if _has_da_club_field() else ""
	if club and not _is_standalone_club(club):
		siblings = frappe.get_all(
			"Despatch Approval",
			filters={"custom_clubbing_sheet": club, "status": "Approved"},
			pluck="name",
		) or []
		da_names = list(dict.fromkeys(siblings))

	target_club = _resolve_balance_clubbing_sheet(
		clubbing_sheet, source_club=club if not _is_standalone_club(club) else ""
	)

	unscanned_rows = []
	total_lines = 0
	scanned_lines = 0
	for da_name in da_names:
		doc = frappe.get_doc("Despatch Approval", da_name)
		for ln in doc.lines or []:
			total_lines += 1
			if cint(getattr(ln, "custom_scanned", None) or 0):
				scanned_lines += 1
			else:
				row = _line_as_new_child_dict(ln)
				row["custom_scanned"] = 0
				unscanned_rows.append({"from_da": da_name, "line_name": ln.name, "row": row})

	if total_lines <= 0:
		frappe.throw(_("No rolls on this despatch."))
	if scanned_lines >= total_lines or not unscanned_rows:
		# Common after a prior Split Rolls: balance already lives on another DA/club.
		party_codes = sorted(
			{
				_cstr(getattr(ln, "party_code", None))
				for da_name in da_names
				for ln in (frappe.get_doc("Despatch Approval", da_name).lines or [])
				if _cstr(getattr(ln, "party_code", None))
			}
		)
		hint = ""
		if party_codes:
			others = frappe.db.sql(
				"""
				SELECT DISTINCT da.name, IFNULL(da.custom_clubbing_sheet,'') club
				FROM `tabDespatch Approval` da
				INNER JOIN `tabDespatch Approval Line` dal ON dal.parent = da.name
				WHERE da.status = 'Approved'
				  AND da.name NOT IN ({names})
				  AND dal.party_code IN ({pcs})
				  AND IFNULL(dal.custom_scanned, 0) = 0
				ORDER BY da.modified DESC
				LIMIT 5
				""".format(
					names=",".join(["%s"] * len(da_names)),
					pcs=",".join(["%s"] * len(party_codes)),
				),
				tuple(list(da_names) + party_codes),
				as_dict=True,
			) or []
			if others:
				bits = [
					("{0} ({1})".format(r.name, r.club) if _cstr(r.club) else _cstr(r.name))
					for r in others
				]
				hint = _(
					" Unscanned balance is already on {0}. Open that card (Vehicle 2 / linked Clubbing Sheet) — do not split this card again."
				).format(", ".join(bits))
		frappe.throw(
			_("All rolls on this card are already scanned — nothing to split.{0}").format(hint)
		)
	if scanned_lines <= 0:
		frappe.throw(_("Scan and create a Delivery Note for loaded rolls before splitting the balance."))

	fc = _cstr(source.from_company)
	new_da = frappe.new_doc("Despatch Approval")
	new_da.from_company = fc
	new_da.status = "Approved"
	new_da.requested_by = getattr(source, "requested_by", None) or frappe.session.user
	if hasattr(new_da, "approved_by"):
		new_da.approved_by = frappe.session.user
	if _has_da_lane_date_field():
		new_da.custom_despatch_lane_date = (
			getattr(source, "custom_despatch_lane_date", None) or getdate()
		)
	for item in unscanned_rows:
		new_da.append("lines", item["row"])
	new_da.insert(ignore_permissions=True)
	if _has_da_club_field():
		# Prefer explicit Vehicle-2 Clubbing Sheet; else standalone so Kanban
		# will not re-merge onto the original trip.
		club_value = target_club or _standalone_club_for(new_da.name)
		frappe.db.set_value(
			"Despatch Approval",
			new_da.name,
			"custom_clubbing_sheet",
			club_value,
			update_modified=False,
		)
		new_da.custom_clubbing_sheet = club_value

	# Remove unscanned lines from source DA(s); drop empty siblings.
	removed = 0
	for da_name in da_names:
		doc = frappe.get_doc("Despatch Approval", da_name)
		keep = [ln for ln in (doc.lines or []) if cint(getattr(ln, "custom_scanned", None) or 0)]
		drop_n = len(doc.lines or []) - len(keep)
		if drop_n <= 0:
			continue
		removed += drop_n
		if not keep:
			# All lines moved — delete empty approval (no DN expected on pure-unscanned sibling).
			sibling_dns = _sync_despatch_delivery_notes(doc, persist=False)
			if sibling_dns:
				frappe.throw(
					_(
						"Cannot split: {0} still has Delivery Note(s) but no scanned rolls left."
					).format(da_name)
				)
			frappe.delete_doc("Despatch Approval", da_name, ignore_permissions=True, force=True)
			continue
		doc.set("lines", [])
		for ln in keep:
			doc.append("lines", _line_as_new_child_dict(ln))
		doc.save(ignore_permissions=True)

	frappe.db.commit()
	msg = _("Moved {0} unscanned roll(s) to new card {1}.").format(
		len(unscanned_rows), new_da.name
	)
	if target_club:
		msg = _("{0} Linked to Clubbing Sheet {1}.").format(msg, target_club)
	else:
		msg = _("{0} Select a Clubbing Sheet on the new card to fetch Vehicle 2.").format(msg)
	return {
		"ok": True,
		"source": name,
		"new_despatch": new_da.name,
		"clubbing_sheet": target_club or _cstr(getattr(new_da, "custom_clubbing_sheet", None) or ""),
		"moved_rolls": len(unscanned_rows),
		"remaining_scanned": scanned_lines,
		"message": msg,
	}


@frappe.whitelist()
def submit_delivery_notes_from_despatch(name=None):
	"""Submit draft Delivery Notes linked to this Despatch Approval."""
	if not name or not frappe.db.exists("Despatch Approval", name):
		frappe.throw(_("Despatch Approval not found."))
	da = frappe.get_doc("Despatch Approval", name)
	dn_list = _sync_despatch_delivery_notes(da, persist=True)
	if not dn_list:
		frappe.throw(_("Create Delivery Notes first."))

	submitted = []
	for dn_name in dn_list:
		if not frappe.db.exists("Delivery Note", dn_name):
			continue
		dn = frappe.get_doc("Delivery Note", dn_name)
		if dn.docstatus == 0:
			dn.submit()
			submitted.append(dn_name)
		elif dn.docstatus == 1:
			submitted.append(dn_name)

	frappe.db.commit()
	# Refresh planning despatch status via existing path if any
	try:
		for ln in da.lines or []:
			ptr = _cstr(ln.planning_table_row)
			if ptr:
				update_planning_row_despatch_status(ptr)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "submit_delivery_notes_from_despatch status")

	return {"ok": True, "delivery_notes": dn_list, "submitted": submitted}


def _despatch_card_attach_target(name=None, clubbing_sheet=None):
	"""Prefer Clubbing Sheet for club cards; else Despatch Approval."""
	club = _cstr(clubbing_sheet)
	da_name = _cstr(name)
	if club and not _is_standalone_club(club) and frappe.db.exists("DocType", "Clubbing Sheet"):
		if frappe.db.exists("Clubbing Sheet", club):
			return "Clubbing Sheet", club
	if da_name and frappe.db.exists("Despatch Approval", da_name):
		return "Despatch Approval", da_name
	frappe.throw(_("Attach target not found."))


@frappe.whitelist()
def get_despatch_card_attachments(name=None, clubbing_sheet=None):
	"""List File attachments for a Logistics Kanban card (club sheet or DA)."""
	doctype, docname = _despatch_card_attach_target(name, clubbing_sheet)
	rows = frappe.get_all(
		"File",
		filters={"attached_to_doctype": doctype, "attached_to_name": docname},
		fields=["name", "file_name", "file_url", "is_private", "file_size"],
		order_by="creation desc",
	) or []
	return {
		"ok": True,
		"doctype": doctype,
		"docname": docname,
		"attachments": [
			{
				"name": r.name,
				"file_name": r.file_name,
				"file_url": r.file_url,
				"is_private": cint(r.is_private),
				"file_size": cint(r.file_size or 0),
			}
			for r in rows
		],
	}


@frappe.whitelist()
def delete_despatch_card_attachment(file_name=None, name=None, clubbing_sheet=None):
	"""Remove one attachment from the card's Clubbing Sheet / Despatch Approval."""
	file_name = _cstr(file_name)
	if not file_name or not frappe.db.exists("File", file_name):
		frappe.throw(_("Attachment not found."))
	doctype, docname = _despatch_card_attach_target(name, clubbing_sheet)
	row = frappe.db.get_value(
		"File",
		file_name,
		["attached_to_doctype", "attached_to_name"],
		as_dict=True,
	) or {}
	if _cstr(row.get("attached_to_doctype")) != doctype or _cstr(row.get("attached_to_name")) != docname:
		frappe.throw(_("Attachment does not belong to this card."))
	frappe.delete_doc("File", file_name, ignore_permissions=False, force=1)
	frappe.db.commit()
	return {"ok": True, "deleted": file_name}


def _batch_order_code_field():
	for fn in ("custom_order_code", "custom_party_code", "party_code"):
		if frappe.db.has_column("Batch", fn):
			return fn
	return ""


def _is_wastage_batch_no(batch_no):
	"""JSB wastage series look like JS-0211263W/1 (W immediately before /nn)."""
	bn = _cstr(batch_no)
	return bool(re.search(r"W/\d+$", bn, flags=re.IGNORECASE))


def _fg_batches_for_order_code(party_code, include_wastage=0):
	"""Batch nos for an order code that still have FG ledger qty > 0.

	Excludes wastage batches (…W/n) by default so kanban matches FG Stock Report.
	"""
	pc = _cstr(party_code).strip()
	bf = _batch_order_code_field()
	if not pc or not bf:
		return []
	rows = frappe.db.sql(
		f"""
		select b.name as batch_no, b.item as item_code
		from `tabBatch` b
		where ifnull(b.{bf}, '') = %s
		  and ifnull(b.disabled, 0) = 0
		order by b.name
		""",
		(pc,),
		as_dict=True,
	) or []
	out = []
	for r in rows:
		bn = _cstr(r.batch_no)
		if not bn:
			continue
		if not cint(include_wastage) and _is_wastage_batch_no(bn):
			continue
		if _batch_fg_qty(bn) <= 0.001:
			continue
		out.append({"batch_no": bn, "item_code": _cstr(r.item_code)})
	return out


def _selected_despatch_line_scopes(rows):
	"""Scopes from operator-selected lines: PTR ids + quality/GSM/width specs.

	Used so remaining-FG auto-add never pulls sibling items on the same order
	that the operator left unchecked (e.g. K26058 80GSM selected, 75GSM not).
	"""
	ptrs = set()
	specs = []
	for r in rows or []:
		pc = _cstr(r.get("party_code"))
		if not pc:
			continue
		ptr = _cstr(r.get("planning_table_row"))
		if ptr and not ptr.startswith("sprgrp:"):
			ptrs.add(ptr)
		ic = _cstr(r.get("item_code"))
		spec = _roll_spec_dict(r, ic)
		specs.append(
			{
				"party_code": pc,
				"item_code": ic,
				"quality": spec.get("quality") or _cstr(r.get("quality")),
				"color": spec.get("color") or _cstr(r.get("color") or r.get("colour")),
				"gsm": cint(spec.get("gsm") or r.get("gsm") or 0),
				"width_inch": flt(spec.get("width_inch") or r.get("width_inch") or 0),
				"planning_table_row": ptr,
			}
		)
	return ptrs, specs


def _fg_row_matches_selected_scopes(row, party_code, selected_ptrs, selected_specs):
	"""True when an FG candidate belongs to a line the operator already selected."""
	pc = _cstr(party_code)
	ptr = _cstr((row or {}).get("planning_table_row"))
	if selected_ptrs and ptr and ptr in selected_ptrs:
		return True
	for s in selected_specs or []:
		if _cstr(s.get("party_code")) != pc:
			continue
		if _despatch_line_spec_match(
			row or {},
			item_code=_cstr(s.get("item_code")),
			quality=s.get("quality") or "",
			color=s.get("color") or "",
			gsm=s.get("gsm"),
			width_inch=s.get("width_inch"),
		):
			return True
	return False


def _expand_built_rows_with_remaining_fg(built_rows):
	"""Append FG batches missing from selected *item lines* only (not whole order).

	Skips wastage (…W/n), batches already on a non-rejected Despatch Approval,
	batches already packed on an open Delivery Note, and FG for unchecked sibling
	items on the same order code.
	Returns (rows, auto_added_meta).
	"""
	rows = list(built_rows or [])
	if not rows:
		return rows, []
	reserved = _batches_blocked_from_fg_auto_add()
	seen = {
		_cstr(r.get("batch_no")).strip().upper()
		for r in rows
		if _cstr(r.get("batch_no"))
	}
	selected_ptrs, selected_specs = _selected_despatch_line_scopes(rows)
	templates = {}
	for r in rows:
		pc = _cstr(r.get("party_code"))
		if pc and pc not in templates:
			templates[pc] = r
	auto_added = []
	for pc, template in templates.items():
		for b in _fg_batches_for_order_code(pc):
			bn = _cstr(b.get("batch_no"))
			key = bn.strip().upper()
			if not key or key in seen:
				continue
			if key in reserved:
				continue
			row = _build_despatch_line_from_batch(bn, party_code=pc, template=template)
			if not _fg_row_matches_selected_scopes(row, pc, selected_ptrs, selected_specs):
				continue
			rows.append(row)
			seen.add(key)
			auto_added.append({"batch_no": bn, "party_code": pc})
	return rows, auto_added


def _fg_gap_for_party_codes(party_codes, batches_on_card):
	"""How many FG rolls for these orders are not yet on this card.

	Skips batches already on another Despatch Approval or open Delivery Note so
	the kanban 'Add remaining FG' badge does not pull rolls from another vehicle.
	"""
	on_card = {_cstr(b).strip().upper() for b in (batches_on_card or set()) if _cstr(b)}
	blocked = _batches_blocked_from_fg_auto_add()
	gap = 0
	details = []
	for pc in sorted({_cstr(p) for p in (party_codes or []) if _cstr(p)}):
		fg = _fg_batches_for_order_code(pc)
		missing = []
		for b in fg:
			key = _cstr(b["batch_no"]).strip().upper()
			if not key or key in on_card or key in blocked:
				continue
			missing.append(b["batch_no"])
		if missing:
			gap += len(missing)
			details.append(
				{
					"party_code": pc,
					"fg_total": len(fg),
					"on_card": len(fg) - len(missing),
					"missing": len(missing),
				}
			)
	return gap, details


@frappe.whitelist()
def preview_despatch_fg_coverage(lines=None):
	"""Before submit: selected vs FG stock for the selected item lines only."""
	parsed = json.loads(lines) if isinstance(lines, str) else (lines or [])
	selected_by_party = {}
	for line in parsed:
		pc = _cstr(line.get("party_code"))
		bn = _cstr(line.get("batch_no")).strip().upper()
		if not pc or not bn:
			continue
		selected_by_party.setdefault(pc, set()).add(bn)
	selected_ptrs, selected_specs = _selected_despatch_line_scopes(parsed)
	reserved = {_cstr(b).strip().upper() for b in (_batches_reserved_on_despatch() or set()) if _cstr(b)}
	orders = []
	total_missing = 0
	for pc in sorted(selected_by_party.keys()):
		selected = selected_by_party[pc]
		fg = _fg_batches_for_order_code(pc)
		line_fg = []
		missing = []
		for b in fg:
			bn = _cstr(b.get("batch_no"))
			key = bn.strip().upper()
			if not key:
				continue
			probe = _build_despatch_line_from_batch(
				bn, party_code=pc, template={"party_code": pc, "item_code": b.get("item_code")}
			)
			if not _fg_row_matches_selected_scopes(probe, pc, selected_ptrs, selected_specs):
				continue
			line_fg.append(bn)
			if key in selected or key in reserved:
				continue
			missing.append(bn)
		total_missing += len(missing)
		orders.append(
			{
				"party_code": pc,
				"selected": len(selected),
				"fg_total": len(line_fg),
				"missing": len(missing),
				"missing_batches": missing[:30],
			}
		)
	return {
		"orders": orders,
		"total_missing": total_missing,
		"will_auto_add": total_missing,
		"message": (
			_("Will auto-add {0} remaining FG roll(s) for the selected item line(s).").format(
				total_missing
			)
			if total_missing
			else _("Selection already covers FG stock for the selected item line(s).")
		),
	}


def _planning_row_for_party_spec(party_code, spec=None, item_code=""):
	"""Match a Despatch Planning Table row for order + quality/colour/GSM/width."""
	pc = _cstr(party_code)
	if not pc:
		return "", ""
	spec = spec or {}
	want_q = _norm_despatch_text(spec.get("quality"))
	want_c = _norm_despatch_text(spec.get("color") or spec.get("colour"))
	want_gsm = cint(spec.get("gsm") or 0)
	want_w = flt(spec.get("width_inch") or spec.get("width") or 0)
	ic = _cstr(item_code or spec.get("item_code"))
	cols = ["pt.name as planning_table_row", "pt.parent as planning_sheet", "pt.item_code"]
	if frappe.db.has_column("Planning Table", "quality"):
		cols.append("pt.quality")
	if frappe.db.has_column("Planning Table", "color"):
		cols.append("pt.color")
	elif frappe.db.has_column("Planning Table", "colour"):
		cols.append("pt.colour as color")
	if frappe.db.has_column("Planning Table", "gsm"):
		cols.append("pt.gsm")
	if frappe.db.has_column("Planning Table", "width_inch"):
		cols.append("pt.width_inch")
	sql = f"""
		select {', '.join(cols)}
		from `tabPlanning Table` pt
		inner join `tabPlanning sheet` ps on ps.name = pt.parent
		where ps.party_code = %s
		  and ifnull(ps.docstatus, 0) < 2
		  and ifnull(ps.planning_status, '') != 'Cancelled'
		  and ifnull(pt.custom_movement_type, '') = 'Despatch'
		order by pt.idx asc
		limit 200
	"""
	for r in frappe.db.sql(sql, pc, as_dict=True) or []:
		payload = {
			"item_code": r.get("item_code"),
			"quality": r.get("quality"),
			"color": r.get("color"),
			"gsm": r.get("gsm"),
			"width_inch": r.get("width_inch"),
		}
		if _despatch_line_spec_match(
			payload,
			item_code=ic,
			quality=want_q,
			color=want_c,
			gsm=want_gsm,
			width_inch=want_w,
		):
			return _cstr(r.get("planning_table_row")), _cstr(r.get("planning_sheet"))
	return "", ""


def _build_despatch_line_from_batch(batch_no, party_code="", template=None):
	"""Build a Despatch Approval Line dict from Batch + SPR produced row."""
	bn = _cstr(batch_no)
	template = template or {}
	b = frappe.db.get_value(
		"Batch",
		bn,
		["item", "custom_net_weight", "custom_gross_weight"]
		+ (["custom_order_code"] if frappe.db.has_column("Batch", "custom_order_code") else []),
		as_dict=True,
	) or {}
	item_code = _cstr(b.get("item") or template.get("item_code"))
	spr_row = frappe.db.get_value(
		"Shaft Production Run Item",
		{"batch_no": bn},
		_spr_item_query_fields(),
		as_dict=True,
	) or {}
	# Bundle packaging FG lives on Bundle Stickers, not SPR Item.batch_no.
	if not spr_row and frappe.db.exists("DocType", "Bundle Stickers"):
		st = frappe.db.get_value(
			"Bundle Stickers",
			{"batch_no": bn},
			[
				"parent",
				"batch_no",
				"combination",
				"roll_numbers",
				"rolls_per_bundle",
				"sticker_width",
				"sticker_bundle_weight",
				"sticker_bundle_gross_weight_kg",
			],
			as_dict=True,
		) or {}
		if st:
			synth = _despatch_bundle_sticker_payloads([_cstr(st.get("parent"))])
			hit = next((x for x in synth if _cstr(x.get("batch_no")) == bn), None) or {}
			spr_row = {
				"parent": _cstr(st.get("parent")),
				"batch_no": bn,
				"item_code": item_code or _cstr(hit.get("item_code")),
				"net_weight": flt(hit.get("net_weight") or st.get("sticker_bundle_weight") or 0),
				"quality": hit.get("quality"),
				"color": hit.get("color"),
				"gsm": hit.get("gsm"),
				"width_inch": hit.get("width_inch")
				or _despatch_bundle_segment_width(
					st.get("combination"), st.get("sticker_width"), st.get("rolls_per_bundle")
				),
			}
			if not item_code:
				item_code = _cstr(spr_row.get("item_code"))
	spr_name = _cstr(spr_row.get("parent") or template.get("spr_name"))
	spr = _primary_submitted_spr_for_batch(spr_name, bn) if spr_name else ""
	qty = flt(spr_row.get("net_weight") or b.get("custom_net_weight") or template.get("qty") or 0)
	if qty <= 0:
		qty = _batch_fg_qty(bn) or 1.0
	party = _cstr(party_code or template.get("party_code") or b.get("custom_order_code"))
	customer = _cstr(template.get("customer_name"))
	if not customer and party:
		# Prefer existing DA line customer for same party
		customer = _cstr(
			frappe.db.get_value(
				"Despatch Approval Line",
				{"party_code": party},
				"customer_name",
			)
			or ""
		)
	spec = _roll_spec_dict({**spr_row, "item_code": item_code}, item_code)
	# Prefer PTR that matches this roll's width/quality (not the template's other width).
	ptr, psheet = _planning_row_for_party_spec(party, spec, item_code)
	if not ptr:
		ptr = _cstr(template.get("planning_table_row") or "")
		psheet = _cstr(template.get("planning_sheet") or "")
	row = {
		"planning_table_row": ptr,
		"planning_sheet": psheet or _cstr(template.get("planning_sheet") or ""),
		"party_code": party,
		"customer_name": customer,
		"item_code": item_code,
		"unit": _cstr(template.get("unit") or ""),
		"spr_name": spr or spr_name,
		"batch_no": bn,
		"net_weight": qty,
		"qty": qty,
		"uom": _cstr(template.get("uom") or "Kg"),
	}
	for f in ("quality", "color", "gsm", "width_inch", "meter_per_roll"):
		if frappe.db.has_column("Despatch Approval Line", f) and spec.get(f) not in (None, "", 0, 0.0):
			row[f] = spec.get(f)
	for f in (
		"custom_loading_sequence",
		"custom_club_load_order",
		"custom_despatch_customer",
		"custom_despatch_sales_order",
	):
		if frappe.db.has_column("Despatch Approval Line", f) and template.get(f) not in (None, ""):
			row[f] = template.get(f)
	return row


@frappe.whitelist()
def add_remaining_fg_rolls_to_despatch_approval(approval_name=None, party_code=None):
	"""Append FG stock rolls for an order that are missing from the Despatch Approval.

	Logistics View Rolls only lists batches already on the DA. If FG Stock Report
	shows more rolls than the kanban (e.g. 63 vs 47), call this to add the balance.
	Works on Draft / Pending / Approved cards.
	"""
	name = _cstr(approval_name)
	if not name or not frappe.db.exists("Despatch Approval", name):
		frappe.throw(_("Despatch Approval not found."))
	doc = frappe.get_doc("Despatch Approval", name)
	if cint(doc.docstatus) == 2:
		frappe.throw(_("Cannot add rolls to a cancelled Despatch Approval."))
	# Block mid-loading inflation (scanned rolls already on the card).
	if _has_dal_scan_field() and any(
		cint(getattr(ln, "custom_scanned", None) or 0) for ln in (doc.lines or [])
	):
		frappe.throw(
			_(
				"Cannot add remaining FG rolls after scanning has started. "
				"Finish this load, or split unscanned rolls to a new card first."
			)
		)

	parties = []
	want = _cstr(party_code)
	if want:
		parties = [want]
	else:
		seen_p = set()
		for ln in doc.lines or []:
			pc = _cstr(ln.get("party_code"))
			if pc and pc not in seen_p:
				seen_p.add(pc)
				parties.append(pc)
	if not parties:
		frappe.throw(_("party_code is required."))

	existing = {
		_cstr(ln.get("batch_no")).strip().upper()
		for ln in (doc.lines or [])
		if _cstr(ln.get("batch_no"))
	}
	# Skip batches already on sibling DAs of the same club (merged card)
	club = _cstr(getattr(doc, "custom_clubbing_sheet", None) or "") if _has_da_club_field() else ""
	if club:
		sibs = (
			frappe.get_all(
				"Despatch Approval",
				filters={"custom_clubbing_sheet": club, "docstatus": ["<", 2]},
				pluck="name",
			)
			or []
		)
		for sib in sibs:
			for bn in (
				frappe.get_all(
					"Despatch Approval Line",
					filters={"parent": sib},
					pluck="batch_no",
					limit_page_length=0,
				)
				or []
			):
				if _cstr(bn):
					existing.add(_cstr(bn).strip().upper())
	# Also skip rolls already on ANY other DA / open DN (other vehicle)
	existing |= _batches_blocked_from_fg_auto_add(exclude_approval=name)

	added = []
	for party in parties:
		template = {}
		for ln in doc.lines or []:
			if _cstr(ln.get("party_code")) == party:
				template = ln.as_dict() if hasattr(ln, "as_dict") else dict(ln)
				break
		if not template and doc.lines:
			ln0 = doc.lines[0]
			template = ln0.as_dict() if hasattr(ln0, "as_dict") else dict(ln0)

		fg = _fg_batches_for_order_code(party)
		for b in fg:
			bn = _cstr(b.get("batch_no"))
			key = bn.strip().upper()
			if not key or key in existing:
				continue
			row = _build_despatch_line_from_batch(bn, party_code=party, template=template)
			doc.append("lines", row)
			existing.add(key)
			added.append(bn)

	label = want or ", ".join(parties)
	if not added:
		return {
			"ok": True,
			"name": name,
			"party_code": label,
			"added": 0,
			"added_batches": [],
			"message": _("No remaining FG rolls to add for {0}.").format(label),
		}

	# Approved docs: save still allowed for child table in many setups; force flags.
	doc.flags.ignore_validate_update_after_submit = True
	doc.flags.ignore_permissions = True
	doc.save(ignore_permissions=True)
	try:
		_stamp_planning_rows_for_despatch_request(doc.name)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "add_remaining_fg_rolls_stamp")
	frappe.db.commit()
	return {
		"ok": True,
		"name": name,
		"party_code": label,
		"added": len(added),
		"added_batches": added,
		"total_lines": len(doc.lines or []),
		"message": _("Added {0} roll(s) for {1}.").format(len(added), label),
	}
