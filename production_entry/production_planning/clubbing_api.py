# -*- coding: utf-8 -*-
"""Clubbing Sheet APIs — Planning Table Despatch rows + Madurai distances.

Picker may return SO shipping city as a hint; Clubbing Sheet Item.party_location
is set from the row's custom_shipping_address (Address.city) on the client and
on before_save.
Order list comes from Planning sheet / Planning Table (movement Despatch).
"""

from __future__ import annotations

import json

import frappe
import requests
from frappe import _
from frappe.utils import cint, cstr, flt, getdate


def _cstr(v):
	return cstr(v or "").strip()


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def clubbing_shipping_address_query(doctype, txt, searchfield, start, page_len, filters):
	"""Address Link search for Clubbing Sheet Item — only addresses linked to the row customer."""
	filters = frappe._dict(filters or {})
	customer = _cstr(filters.get("customer"))
	if not customer:
		return []

	# Resolve display name → Customer id when needed
	if not frappe.db.exists("Customer", customer):
		resolved = frappe.db.get_value("Customer", {"customer_name": customer}, "name")
		if resolved:
			customer = resolved
		else:
			return []

	txt = _cstr(txt)
	like = f"%{txt}%"
	# Prefer shipping addresses when the flag column exists (ERPNext version-dependent).
	if frappe.db.has_column("Address", "is_shipping_address"):
		order_by = "ifnull(addr.is_shipping_address, 0) desc, addr.address_title asc, addr.name asc"
	elif frappe.db.has_column("Address", "address_type"):
		order_by = "if(ifnull(addr.address_type,'')='Shipping',0,1), addr.address_title asc, addr.name asc"
	else:
		order_by = "addr.address_title asc, addr.name asc"
	return frappe.db.sql(
		f"""
		select addr.name, addr.address_title, addr.city, addr.country
		from `tabAddress` addr
		inner join `tabDynamic Link` dl
			on dl.parent = addr.name
			and dl.parenttype = 'Address'
			and dl.link_doctype = 'Customer'
			and dl.link_name = %(customer)s
		where addr.docstatus < 2
			and (
				addr.name like %(txt)s
				or ifnull(addr.address_title, '') like %(txt)s
				or ifnull(addr.city, '') like %(txt)s
				or ifnull(addr.address_line1, '') like %(txt)s
			)
		order by {order_by}
		limit %(start)s, %(page_len)s
		""",
		{"customer": customer, "txt": like, "start": start, "page_len": page_len},
	)


def _planned_date_expr():
	"""Prefer custom_item_planned_date, else planned_date."""
	has_custom = frappe.db.has_column("Planning Table", "custom_item_planned_date")
	has_planned = frappe.db.has_column("Planning Table", "planned_date")
	if has_custom and has_planned:
		return "coalesce(nullif(pt.custom_item_planned_date, ''), pt.planned_date)"
	if has_custom:
		return "pt.custom_item_planned_date"
	if has_planned:
		return "pt.planned_date"
	return "null"


def _pt_col_expr(candidates, alias, default="''"):
	"""First existing Planning Table column as SQL expr."""
	for col in candidates:
		if frappe.db.has_column("Planning Table", col):
			return f"ifnull(pt.{col}, {default}) as {alias}"
	return f"{default} as {alias}"


@frappe.whitelist()
def get_planning_orders_for_clubbing(party_code=None, planned_date=None, customer=None, city=None):
	"""List Planning Table rows with movement Despatch for Clubbing Get Orders.

	One row per Planning Table line (user picks which planned-date items to club).
	City is joined from Sales Order → Address (not from Planning).

	Partial clubbing: if a Planning Table row is already on Clubbing Sheet Item(s)
	with weight < planned qty, the **remaining** kg is still offered (e.g. 500 of
	1000 already clubbed → show 500). Rows linked at 0 kg stay held until Release.
	"""
	pc_filter = _cstr(party_code).lower()
	pd_filter = _cstr(planned_date)
	cu_filter = _cstr(customer).lower()
	city_filter = _cstr(city).lower()

	# ptr -> total weight already on active Clubbing Sheet Items
	allocated_by_ptr = {}
	csi_count_by_ptr = {}
	assigned_so = set()
	assigned_party = set()
	has_csi_ptr = frappe.db.exists("DocType", "Clubbing Sheet Item") and frappe.db.has_column(
		"Clubbing Sheet Item", "custom_planning_table_row"
	)
	has_csi_wt = frappe.db.exists("DocType", "Clubbing Sheet Item") and frappe.db.has_column(
		"Clubbing Sheet Item", "weight_kgs"
	)
	if frappe.db.exists("DocType", "Clubbing Sheet Item"):
		cols = ["sales_order", "party_code"]
		if has_csi_ptr:
			cols.append("custom_planning_table_row")
		if has_csi_wt:
			cols.append("weight_kgs")
		col_sql = ", ".join(cols)
		for r in frappe.db.sql(
			f"""
			select {col_sql}
			from `tabClubbing Sheet Item`
			where ifnull(docstatus, 0) < 2
			""",
			as_dict=True,
		) or []:
			ptr = _cstr(r.get("custom_planning_table_row")) if has_csi_ptr else ""
			if ptr:
				csi_count_by_ptr[ptr] = csi_count_by_ptr.get(ptr, 0) + 1
				allocated_by_ptr[ptr] = allocated_by_ptr.get(ptr, 0.0) + flt(
					r.get("weight_kgs") if has_csi_wt else 0
				)
			elif not has_csi_ptr:
				# Legacy sheets without PT link — block whole SO/party
				if r.sales_order:
					assigned_so.add(_cstr(r.sales_order))
				if r.party_code:
					assigned_party.add(_cstr(r.party_code).upper())

	pdate_sql = _planned_date_expr()
	club_col = (
		"ifnull(pt.custom_clubbing_sheet, '') as custom_clubbing_sheet"
		if frappe.db.has_column("Planning Table", "custom_clubbing_sheet")
		else "'' as custom_clubbing_sheet"
	)
	quality_col = _pt_col_expr(["quality", "custom_quality"], "quality")
	color_col = _pt_col_expr(["color", "colour", "custom_color"], "color")
	gsm_col = _pt_col_expr(["gsm", "custom_gsm"], "gsm", "0")
	width_col = _pt_col_expr(
		[
			"width_inch",
			"width",
			"custom_width_inch",
			"size_inch",
			"width_in_inches",
			"custom_width_in_inches",
			"size",
			"custom_size",
		],
		"width_inch",
		"0",
	)
	width_mm_col = _pt_col_expr(
		["width_mm", "custom_width_mm", "width_in_mm"],
		"width_mm",
		"0",
	)

	rows = frappe.db.sql(
		f"""
		select
			pt.name as planning_table_row,
			ps.name as planning_sheet,
			ps.party_code,
			ps.customer,
			coalesce(c.customer_name, ps.customer) as customer_name,
			ps.sales_order,
			ps.planning_status,
			pt.item_code,
			ifnull(pt.qty, 0) as qty,
			ifnull(pt.no_of_rolls, 0) as no_of_rolls,
			ifnull(pt.total_weight, 0) as total_weight,
			ifnull(pt.custom_movement_type, '') as movement_type,
			{pdate_sql} as planned_date,
			{quality_col},
			{color_col},
			{gsm_col},
			{width_col},
			{width_mm_col},
			{club_col}
		from `tabPlanning Table` pt
		inner join `tabPlanning sheet` ps on ps.name = pt.parent
		left join `tabCustomer` c on c.name = ps.customer
		where ifnull(ps.docstatus, 0) < 2
		  and ifnull(ps.planning_status, '') != 'Cancelled'
		  and ifnull(pt.custom_movement_type, '') = 'Despatch'
		order by ps.party_code asc, planned_date asc, pt.idx asc
		limit 5000
		""",
		as_dict=True,
	)

	so_names = list({_cstr(r.sales_order) for r in rows if r.sales_order})
	city_by_so = {}
	ship_by_so = {}
	if so_names:
		addrs = frappe.db.sql(
			"""
			select so.name as so_name, ifnull(addr.city, '') as city,
			       ifnull(so.shipping_address_name, '') as shipping_address_name
			from `tabSales Order` so
			left join `tabAddress` addr on addr.name = so.shipping_address_name
			where so.name in %(names)s
			""",
			{"names": so_names},
			as_dict=True,
		)
		for a in addrs or []:
			city_by_so[_cstr(a.so_name)] = _cstr(a.city)
			ship_by_so[_cstr(a.so_name)] = _cstr(a.shipping_address_name)

	out = []
	for r in rows:
		so = _cstr(r.sales_order)
		party = _cstr(r.party_code)
		ptr = _cstr(r.planning_table_row)

		# Board row Qty (KG) from Planned items — not sheet-level total_weight
		planned_wt = flt(r.get("qty"))
		if planned_wt <= 0:
			planned_wt = flt(r.total_weight)

		allocated = flt(allocated_by_ptr.get(ptr) or 0)
		csi_n = cint(csi_count_by_ptr.get(ptr) or 0)

		# Linked on a club at 0 kg (e.g. couldn't load) — still held until Release.
		if csi_n > 0 and allocated <= 0.01:
			continue

		remaining = max(planned_wt - allocated, 0.0)
		if csi_n > 0 and remaining <= 0.01:
			continue

		# Orphan stamp: Planning still points at a Clubbing Sheet but no Clubbing Item
		# remains (operator deleted the grid row without Re-club / Release). Free it so
		# Get Sales Orders can offer the code / remaining widths again.
		if csi_n == 0 and _cstr(r.custom_clubbing_sheet):
			try:
				_clear_pt_stamps_for_names([ptr])
			except Exception:
				frappe.log_error(frappe.get_traceback(), "clubbing_orphan_stamp_clear")
			# Fall through — treat as unclubbed for this response.

		if so and so in assigned_so:
			continue
		if party and party.upper() in assigned_party:
			continue

		row_city = city_by_so.get(so, "")
		if pc_filter and pc_filter not in party.lower() and pc_filter not in so.lower() and pc_filter not in _cstr(r.planning_sheet).lower():
			continue
		if cu_filter:
			blob = f"{_cstr(r.customer)} {_cstr(r.customer_name)}".lower()
			if cu_filter not in blob:
				continue
		if city_filter and city_filter not in row_city.lower():
			continue
		if pd_filter:
			row_pd = _cstr(r.planned_date)
			if not row_pd or _cstr(getdate(row_pd)) != _cstr(getdate(pd_filter)):
				# also allow YYYY-MM-DD string compare
				if row_pd[:10] != pd_filter[:10]:
					continue

		# Offer remaining kg when partially clubbed; else full planned.
		weight = remaining if csi_n > 0 else planned_wt
		if weight <= 0.01:
			continue

		width_inch = flt(r.get("width_inch"))
		# Data fields may store "16" or "16\"" — coerce
		if width_inch <= 0:
			raw_w = _cstr(r.get("width_inch"))
			if raw_w:
				try:
					width_inch = flt("".join(ch for ch in raw_w if ch.isdigit() or ch == "."))
				except Exception:
					width_inch = 0
		if width_inch <= 0:
			wmm = flt(r.get("width_mm"))
			if wmm > 0:
				width_inch = round(wmm / 25.4, 2)
		if width_inch <= 0:
			# Fallback: last 3 digits of item code as width*10 (e.g. …160 → 16.0")
			ic = _cstr(r.item_code)
			digits = "".join(ch for ch in ic if ch.isdigit())
			if len(digits) >= 3:
				code = cint(digits[-3:])
				if 20 <= code <= 500:
					width_inch = round(code / 10.0, 2)

		# Scale rolls roughly by remaining fraction
		rolls = flt(r.no_of_rolls)
		if csi_n > 0 and planned_wt > 0.01 and weight < planned_wt:
			rolls = round(rolls * (weight / planned_wt), 2)

		out.append(
			{
				"name": _cstr(r.planning_table_row),
				"planning_table_row": _cstr(r.planning_table_row),
				"planning_sheet": _cstr(r.planning_sheet),
				"party_code": party,
				"customer": _cstr(r.customer),
				"customer_name": _cstr(r.customer_name or r.customer),
				"sales_order": so,
				"city": row_city,
				"shipping_address_name": ship_by_so.get(so, ""),
				"custom_party_code": party,
				"item_code": _cstr(r.item_code),
				"quality": _cstr(r.get("quality")),
				"color": _cstr(r.get("color")),
				"gsm": flt(r.get("gsm")),
				"width_inch": width_inch,
				"inch": width_inch,
				"planned_date": _cstr(r.planned_date)[:10] if r.planned_date else "",
				"total_qty": weight,
				"planned_qty": planned_wt,
				"allocated_qty": allocated,
				"remaining_qty": weight,
				"partial_club": 1 if csi_n > 0 else 0,
				"no_of_rolls": rolls,
				"weight_kgs": weight,
				"movement_type": "Despatch",
				"source": "planning_table",
			}
		)

	return out


def _pt_still_on_other_clubbing_items(pt_name, exclude_item_names=None):
	"""True if another active Clubbing Sheet Item still links this Planning Table row."""
	if not frappe.db.has_column("Clubbing Sheet Item", "custom_planning_table_row"):
		return False
	exclude_item_names = [_cstr(n) for n in (exclude_item_names or []) if _cstr(n)]
	args = {"ptr": _cstr(pt_name)}
	sql = """
		select name, parent
		from `tabClubbing Sheet Item`
		where ifnull(custom_planning_table_row, '') = %(ptr)s
		  and ifnull(docstatus, 0) < 2
	"""
	if exclude_item_names:
		sql += " and name not in %(excl)s"
		args["excl"] = exclude_item_names
	return bool(frappe.db.sql(sql, args))


def _clear_pt_stamps_for_names(pt_names, exclude_item_names=None):
	"""Clear club stamp fields on Planning Table rows no longer used by any CSI."""
	cleared = 0
	for pt_name in pt_names or []:
		pt_name = _cstr(pt_name)
		if not pt_name or not frappe.db.exists("Planning Table", pt_name):
			continue
		if _pt_still_on_other_clubbing_items(pt_name, exclude_item_names=exclude_item_names):
			continue
		parent = frappe.db.get_value("Planning Table", pt_name, "parent")
		vals = {}
		if frappe.db.has_column("Planning Table", "custom_clubbing_sheet"):
			vals["custom_clubbing_sheet"] = ""
		if frappe.db.has_column("Planning Table", "custom_loading_sequence"):
			vals["custom_loading_sequence"] = ""
		if frappe.db.has_column("Planning Table", "custom_club_load_order"):
			vals["custom_club_load_order"] = 0
		if frappe.db.has_column("Planning Table", "custom_despatch_customer"):
			vals["custom_despatch_customer"] = ""
		if frappe.db.has_column("Planning Table", "custom_despatch_sales_order"):
			vals["custom_despatch_sales_order"] = ""
		if vals:
			frappe.db.set_value("Planning Table", pt_name, vals, update_modified=False)
			cleared += 1
		# Best-effort: clear PSI rows still stamped for this PT line
		if parent and frappe.db.has_column("Planning sheet Item", "custom_clubbing_sheet"):
			pt = frappe.db.get_value(
				"Planning Table",
				pt_name,
				["item_code", "total_weight", "qty"],
				as_dict=True,
			) or {}
			wt = flt(pt.get("qty") or pt.get("total_weight") or 0)
			args = {"parent": parent, "wt": wt}
			sql = """
				update `tabPlanning sheet Item`
				set custom_clubbing_sheet = ''
				where parent = %(parent)s
				  and ifnull(custom_clubbing_sheet, '') != ''
				  and abs(ifnull(total_weight, 0) - %(wt)s) < 0.02
			"""
			if pt.get("item_code") and frappe.db.has_column("Planning sheet Item", "item_code"):
				sql += " and ifnull(item_code, '') = %(ic)s"
				args["ic"] = _cstr(pt.get("item_code"))
			frappe.db.sql(sql, args)
	return cleared


def _parse_item_weights(item_weights):
	"""Normalize optional {item_name: kg} map from JSON/dict."""
	import json

	if item_weights is None or item_weights == "":
		return {}
	if isinstance(item_weights, str):
		item_weights = json.loads(item_weights)
	if not isinstance(item_weights, dict):
		frappe.throw(_("item_weights must be a map of item name → kg."))
	out = {}
	for k, v in item_weights.items():
		nk = _cstr(k)
		if not nk:
			continue
		out[nk] = flt(v)
	return out


def _scale_rolls(src_rolls, src_wt, copy_wt):
	src_rolls = flt(src_rolls)
	src_wt = flt(src_wt)
	copy_wt = flt(copy_wt)
	if src_rolls <= 0 or src_wt <= 0.01:
		return src_rolls
	return round(src_rolls * (copy_wt / src_wt), 2)


def _recompute_clubbing_total_weight(club):
	remaining = frappe.db.sql(
		"""
		select name, weight_kgs, idx
		from `tabClubbing Sheet Item`
		where parent = %s
		order by idx asc, name asc
		""",
		(club,),
		as_dict=True,
	) or []
	total = 0.0
	for i, r in enumerate(remaining, start=1):
		total += flt(r.weight_kgs)
		if cint(r.idx) != i:
			frappe.db.set_value("Clubbing Sheet Item", r.name, "idx", i, update_modified=False)
	if frappe.db.has_column("Clubbing Sheet", "total_weight"):
		frappe.db.set_value("Clubbing Sheet", club, "total_weight", total, update_modified=True)
	return total


@frappe.whitelist()
def copy_clubbing_sheet_items_to_sheet(
	source_clubbing_sheet=None,
	target_clubbing_sheet=None,
	item_names=None,
	item_weights=None,
):
	"""Copy selected Clubbing Sheet Item rows onto another sheet.

	Full kg (default): keep lines on source (Vehicle 1) and duplicate onto target.
	Partial kg via item_weights: target gets the edited kg; source weight is reduced
	by that amount (true partial re-club).
	"""
	import json

	source = _cstr(source_clubbing_sheet)
	target = _cstr(target_clubbing_sheet)
	if not source or not target:
		frappe.throw(_("Source and target Clubbing Sheet are required."))
	if source == target:
		frappe.throw(_("Pick a different Clubbing Sheet as the target."))
	if not frappe.db.exists("Clubbing Sheet", source):
		frappe.throw(_("Clubbing Sheet {0} not found").format(source))
	if not frappe.db.exists("Clubbing Sheet", target):
		frappe.throw(_("Clubbing Sheet {0} not found").format(target))

	if isinstance(item_names, str):
		item_names = json.loads(item_names)
	item_names = [_cstr(n) for n in (item_names or []) if _cstr(n)]
	if not item_names:
		frappe.throw(_("Select at least one Clubbing Sheet Item row to copy."))

	weights = _parse_item_weights(item_weights)

	src_doc = frappe.get_doc("Clubbing Sheet", source)
	tgt_doc = frappe.get_doc("Clubbing Sheet", target)
	if cint(src_doc.docstatus) == 2:
		frappe.throw(_("Cannot copy from a cancelled Clubbing Sheet."))
	if cint(tgt_doc.docstatus) == 2:
		frappe.throw(_("Cannot copy onto a cancelled Clubbing Sheet."))
	if cint(tgt_doc.docstatus) == 1:
		frappe.throw(
			_(
				"Target Clubbing Sheet {0} is already submitted. "
				"Create a new Draft Clubbing Sheet for Vehicle 2, copy lines there, "
				"then set vehicle / trip and submit."
			).format(target)
		)

	by_name = {cstr(r.name): r for r in (src_doc.items or [])}
	to_copy = []
	for nm in item_names:
		row = by_name.get(nm)
		if not row:
			frappe.throw(_("Item {0} is not on Clubbing Sheet {1}").format(nm, source))
		to_copy.append(row)

	# Skip exact duplicates already on target (same PT row + party + weight).
	existing_keys = set()
	for r in tgt_doc.items or []:
		ptr = _cstr(r.get("custom_planning_table_row") or r.get("planning_table_row"))
		pc = _cstr(r.get("party_code") or r.get("order_code"))
		existing_keys.add((ptr, pc, round(flt(r.get("weight_kgs")), 3)))

	skip_fields = {
		"name",
		"owner",
		"creation",
		"modified",
		"modified_by",
		"parent",
		"parentfield",
		"parenttype",
		"idx",
		"docstatus",
	}
	meta = frappe.get_meta("Clubbing Sheet Item")
	fieldnames = [df.fieldname for df in meta.fields if df.fieldname and df.fieldname not in skip_fields]
	has_rolls = "no_of_rolls" in fieldnames

	added = 0
	skipped = 0
	partial_splits = 0
	source_updates = []  # (name, remain_wt, remain_rolls) or ("delete", name)

	for row in to_copy:
		nm = cstr(row.name)
		src_wt = flt(row.get("weight_kgs"))
		copy_wt = flt(weights[nm]) if nm in weights else src_wt
		if copy_wt <= 0:
			frappe.throw(_("Kg for {0} must be greater than 0.").format(nm))
		if copy_wt > src_wt + 0.05:
			frappe.throw(
				_("Kg {0} exceeds line weight {1} for {2}.").format(copy_wt, src_wt, nm)
			)
		# Clamp tiny overshoot
		copy_wt = min(copy_wt, src_wt) if src_wt > 0 else copy_wt
		is_partial = src_wt > 0.01 and copy_wt < (src_wt - 0.01)

		ptr = _cstr(row.get("custom_planning_table_row") or row.get("planning_table_row"))
		pc = _cstr(row.get("party_code") or row.get("order_code"))
		key = (ptr, pc, round(copy_wt, 3))
		if key in existing_keys:
			skipped += 1
			continue
		payload = {}
		for fn in fieldnames:
			if hasattr(row, fn):
				payload[fn] = row.get(fn)
		payload["weight_kgs"] = copy_wt
		if has_rolls:
			payload["no_of_rolls"] = _scale_rolls(row.get("no_of_rolls"), src_wt, copy_wt)
		# Ensure planning link fields survive even if meta order differs.
		if ptr:
			if "custom_planning_table_row" in fieldnames:
				payload["custom_planning_table_row"] = ptr
			if "planning_table_row" in fieldnames:
				payload["planning_table_row"] = ptr
		tgt_doc.append("items", payload)
		existing_keys.add(key)
		added += 1

		if is_partial:
			remain_wt = round(src_wt - copy_wt, 3)
			remain_rolls = _scale_rolls(row.get("no_of_rolls"), src_wt, remain_wt)
			if remain_wt <= 0.01:
				source_updates.append(("delete", nm))
			else:
				source_updates.append(("reduce", nm, remain_wt, remain_rolls))
			partial_splits += 1

	if added:
		total = sum(flt(r.get("weight_kgs")) for r in (tgt_doc.items or []))
		if hasattr(tgt_doc, "total_weight"):
			tgt_doc.total_weight = total
		tgt_doc.save(ignore_permissions=True)

	# Apply source reductions after target save (works on Draft + Submitted).
	deleted = 0
	for upd in source_updates:
		if upd[0] == "delete":
			frappe.db.sql(
				"delete from `tabClubbing Sheet Item` where name = %s and parent = %s",
				(upd[1], source),
			)
			deleted += 1
		else:
			_op, nm, remain_wt, remain_rolls = upd
			vals = {"weight_kgs": remain_wt}
			if has_rolls and frappe.db.has_column("Clubbing Sheet Item", "no_of_rolls"):
				vals["no_of_rolls"] = remain_rolls
			for fn, v in vals.items():
				frappe.db.set_value("Clubbing Sheet Item", nm, fn, v, update_modified=False)

	if source_updates:
		_recompute_clubbing_total_weight(source)

	frappe.db.commit()

	if partial_splits:
		msg = _(
			"Copied {0} line(s) to {1} ({2} partial). Source weights on {3} reduced."
		).format(added, target, partial_splits, source)
	else:
		msg = _(
			"Copied {0} line(s) to {1}. Original lines stay on {2}."
		).format(added, target, source)
	if skipped:
		msg += _(" ({0} already on target — skipped).").format(skipped)

	return {
		"status": "success",
		"source_clubbing_sheet": source,
		"target_clubbing_sheet": target,
		"copied": added,
		"partial_splits": partial_splits,
		"source_rows_deleted": deleted,
		"skipped_duplicates": skipped,
		"message": msg,
	}


@frappe.whitelist()
def release_clubbing_sheet_items(clubbing_sheet=None, item_names=None, item_weights=None):
	"""Remove or partially reduce Clubbing Sheet Item rows and free Planning lines.

	Full kg (default): delete the row and free PT / Despatch reservation.
	Partial kg via item_weights: reduce weight_kgs on the row so the remainder
	can be booked again via Get Sales Orders (PT stamp stays while row remains).

	Works on Draft and Submitted clubs (Submitted child rows are deleted server-side).
	"""
	import json

	club = _cstr(clubbing_sheet)
	if not club:
		frappe.throw(_("clubbing_sheet is required"))
	if not frappe.db.exists("Clubbing Sheet", club):
		frappe.throw(_("Clubbing Sheet {0} not found").format(club))

	if isinstance(item_names, str):
		item_names = json.loads(item_names)
	item_names = [_cstr(n) for n in (item_names or []) if _cstr(n)]
	if not item_names:
		frappe.throw(_("Select at least one Clubbing Sheet Item row to release."))

	weights = _parse_item_weights(item_weights)

	parent = frappe.get_doc("Clubbing Sheet", club)
	if cint(parent.docstatus) == 2:
		frappe.throw(_("Cannot release lines from a cancelled Clubbing Sheet."))

	# Map name → row (only rows belonging to this parent)
	by_name = {cstr(r.name): r for r in (parent.items or [])}
	to_release = []
	for nm in item_names:
		row = by_name.get(nm)
		if not row:
			frappe.throw(_("Item {0} is not on Clubbing Sheet {1}").format(nm, club))
		to_release.append(row)

	has_rolls = frappe.db.has_column("Clubbing Sheet Item", "no_of_rolls")
	full_delete_rows = []
	partial_reduced = 0

	for row in to_release:
		nm = cstr(row.name)
		src_wt = flt(row.get("weight_kgs"))
		rel_wt = flt(weights[nm]) if nm in weights else src_wt
		if rel_wt <= 0:
			frappe.throw(_("Kg for {0} must be greater than 0.").format(nm))
		if rel_wt > src_wt + 0.05:
			frappe.throw(
				_("Kg {0} exceeds line weight {1} for {2}.").format(rel_wt, src_wt, nm)
			)
		rel_wt = min(rel_wt, src_wt) if src_wt > 0 else rel_wt
		is_partial = src_wt > 0.01 and rel_wt < (src_wt - 0.01)

		if is_partial:
			remain_wt = round(src_wt - rel_wt, 3)
			vals = {"weight_kgs": remain_wt}
			if has_rolls:
				vals["no_of_rolls"] = _scale_rolls(row.get("no_of_rolls"), src_wt, remain_wt)
			for fn, v in vals.items():
				frappe.db.set_value("Clubbing Sheet Item", nm, fn, v, update_modified=False)
			partial_reduced += 1
		else:
			full_delete_rows.append(row)

	pt_names = []
	for row in full_delete_rows:
		ptr = _cstr(row.get("custom_planning_table_row") or row.get("planning_table_row"))
		if ptr:
			pt_names.append(ptr)

	released_names = [cstr(r.name) for r in full_delete_rows]
	released_parties = sorted(
		{
			_cstr(r.get("party_code") or r.get("order_code"))
			for r in full_delete_rows
			if _cstr(r.get("party_code") or r.get("order_code"))
		}
	)

	stamps_cleared = 0
	da_lines_freed = 0
	if full_delete_rows:
		# Clear planning stamps only when no other Clubbing Item still links the PT row
		stamps_cleared = _clear_pt_stamps_for_names(
			pt_names, exclude_item_names=released_names
		)

		# Free Despatch Approval lines for these planning rows / parties on THIS club's
		# open DAs — otherwise re-clubbed orders stay "Fully reserved" and cannot be
		# selected again on the new vehicle.
		da_lines_freed = _release_despatch_lines_for_club_items(
			clubbing_sheet=club,
			planning_table_rows=pt_names,
			party_codes=released_parties,
		)

		# Delete child rows even if parent is submitted
		for nm in released_names:
			frappe.db.sql(
				"delete from `tabClubbing Sheet Item` where name = %s and parent = %s",
				(nm, club),
			)

	total = _recompute_clubbing_total_weight(club)
	remaining_n = frappe.db.count("Clubbing Sheet Item", {"parent": club})

	frappe.db.commit()

	parts = []
	if released_names:
		parts.append(_("Released {0} line(s)").format(len(released_names)))
	if partial_reduced:
		parts.append(_("reduced {0} line(s) partially").format(partial_reduced))
	head = ", ".join(parts) if parts else _("No changes")
	msg = _("{0}. Available again in Get Sales Orders{1}.").format(
		head,
		_(" (also freed {0} Despatch Approval roll(s))").format(da_lines_freed)
		if da_lines_freed
		else "",
	)

	return {
		"status": "success",
		"clubbing_sheet": club,
		"released": len(released_names),
		"partial_reduced": partial_reduced,
		"released_items": released_names,
		"planning_rows_cleared": stamps_cleared,
		"despatch_lines_freed": da_lines_freed,
		"remaining_items": remaining_n,
		"total_weight": total,
		"message": msg,
	}


def _release_despatch_lines_for_club_items(clubbing_sheet=None, planning_table_rows=None, party_codes=None):
	"""Delete matching Despatch Approval Lines from open DAs for this club.

	Returns count of DA child rows removed. Also clears Planning Table despatch
	status for those planning rows so Despatch dialog is selectable again.
	"""
	club = _cstr(clubbing_sheet)
	ptrs = [_cstr(p) for p in (planning_table_rows or []) if _cstr(p)]
	parties = [_cstr(p) for p in (party_codes or []) if _cstr(p)]
	if not club or (not ptrs and not parties):
		return 0
	if not frappe.db.exists("DocType", "Despatch Approval"):
		return 0

	da_filters = {"docstatus": ["<", 2], "status": ["!=", "Rejected"]}
	if frappe.db.has_column("Despatch Approval", "custom_clubbing_sheet"):
		da_names = frappe.get_all(
			"Despatch Approval",
			filters={**da_filters, "custom_clubbing_sheet": club},
			pluck="name",
		) or []
	else:
		da_names = frappe.get_all("Despatch Approval", filters=da_filters, pluck="name") or []
	if not da_names:
		return 0

	freed = 0
	touched_ptrs = set()
	touched_das = set()
	for da_name in da_names:
		line_names = []
		if ptrs and frappe.db.has_column("Despatch Approval Line", "planning_table_row"):
			line_names = frappe.db.sql_list(
				"""
				SELECT name FROM `tabDespatch Approval Line`
				WHERE parent = %s AND ifnull(planning_table_row,'') IN %s
				""",
				(da_name, tuple(ptrs)),
			) or []
			for ptr in ptrs:
				touched_ptrs.add(ptr)
		if not line_names and parties:
			line_names = frappe.db.sql_list(
				"""
				SELECT name FROM `tabDespatch Approval Line`
				WHERE parent = %s AND ifnull(party_code,'') IN %s
				""",
				(da_name, tuple(parties)),
			) or []
		for ln in line_names:
			frappe.db.sql(
				"DELETE FROM `tabDespatch Approval Line` WHERE name = %s AND parent = %s",
				(ln, da_name),
			)
			freed += 1
			touched_das.add(da_name)

	# Drop empty DAs left with no lines
	for da_name in list(touched_das):
		left = cint(
			frappe.db.count("Despatch Approval Line", {"parent": da_name}) or 0
		)
		if left <= 0:
			try:
				frappe.delete_doc("Despatch Approval", da_name, force=1, ignore_permissions=True)
			except Exception:
				frappe.log_error(frappe.get_traceback(), f"release_da_empty:{da_name}")

	# Refresh PT despatch status
	try:
		from production_entry.production_planning.despatch_logistics import (
			update_planning_row_despatch_status,
		)

		for ptr in touched_ptrs:
			update_planning_row_despatch_status(ptr)
		# also clear any party rows that lost DA lines via party match
		if parties and not touched_ptrs:
			for ptr in frappe.db.sql_list(
				"""
				SELECT pt.name FROM `tabPlanning Table` pt
				INNER JOIN `tabPlanning sheet` ps ON ps.name = pt.parent
				WHERE ps.party_code IN %s
				""",
				(tuple(parties),),
			) or []:
				update_planning_row_despatch_status(ptr)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "release_da_pt_stamp")

	return freed


def _discard_password_decrypt_messages():
	"""frappe.throw still leaves entries in message_log after we catch them."""
	try:
		log = getattr(frappe.local, "message_log", None)
		if not log:
			return
		kept = []
		needles = (
			"encrypt",
			"password not found",
			"site_config.json",
			"google_api_key",
			"google_maps_api_key",
			"routes_api_key",
			"jsb integrations",
		)
		for m in log:
			if isinstance(m, dict):
				text = str(m.get("message") or m.get("title") or m)
			else:
				text = str(m)
			low = text.lower()
			if any(n in low for n in needles):
				continue
			kept.append(m)
		frappe.local.message_log = kept
	except Exception:
		pass


def _google_api_key():
	"""Read key from JSB Integrations (Password-safe) or site_config. Never surface decrypt errors."""
	key = ""
	if frappe.db.exists("DocType", "JSB Integrations"):
		for fieldname in ("google_api_key", "google_maps_api_key", "routes_api_key"):
			try:
				key = (
					frappe.utils.password.get_decrypted_password(
						"JSB Integrations",
						"JSB Integrations",
						fieldname=fieldname,
						raise_exception=False,
					)
					or ""
				)
			except Exception:
				key = ""
			_discard_password_decrypt_messages()
			if key:
				break
		if not key:
			for fieldname in ("google_api_key", "google_maps_api_key", "routes_api_key"):
				try:
					key = frappe.db.get_single_value("JSB Integrations", fieldname) or ""
				except Exception:
					key = ""
				if key:
					break
	if not key:
		key = frappe.conf.get("google_maps_api_key") or frappe.conf.get("google_api_key") or ""
	_discard_password_decrypt_messages()
	return _cstr(key)


# Hardcoded Madurai road distances (km) — used when Google key fails
MADURAI_DISTANCES = {
	"Madurai": 0,
	"Melur": 30,
	"Usilampatti": 45,
	"Manamadurai": 60,
	"Sivaganga": 55,
	"Dindigul": 65,
	"Virudhunagar": 65,
	"Theni": 70,
	"Srivilliputhur": 75,
	"Aruppukottai": 80,
	"Sivakasi": 80,
	"Karaikudi": 95,
	"Karur": 140,
	"Tiruchirappalli": 135,
	"Trichy": 135,
	"Tirunelveli": 155,
	"Thoothukudi": 160,
	"Tuticorin": 160,
	"Coimbatore": 210,
	"Tirupur": 215,
	"Ernakulam": 220,
	"Kochi": 220,
	"Cochin": 220,
	"Salem": 220,
	"Erode": 240,
	"Thrissur": 280,
	"Thiruvananthapuram": 290,
	"Trivandrum": 290,
	"Mysuru": 370,
	"Mysore": 370,
	"Hosur": 385,
	"Pondicherry": 395,
	"Puducherry": 395,
	"Bengaluru": 445,
	"Bangalore": 445,
	"Chennai": 455,
	"Mangaluru": 490,
	"Mangalore": 490,
	"Guntur": 650,
	"Vijayawada": 680,
	"Hyderabad": 770,
	"Pune": 1250,
	"Mumbai": 1450,
}


def _fallback_distance(city):
	if not city:
		return 0
	if city in MADURAI_DISTANCES:
		return MADURAI_DISTANCES[city]
	lower = city.lower()
	for k, v in MADURAI_DISTANCES.items():
		if k.lower() == lower or lower in k.lower() or k.lower() in lower:
			return v
	return 0


@frappe.whitelist()
def get_distances_from_madurai(cities=None):
	"""Return {city: km}. Uses Google Routes if key works; else hardcoded map (no throw)."""
	if isinstance(cities, str):
		try:
			cities = json.loads(cities)
		except Exception:
			cities = [cities] if cities else []
	cities = [_cstr(c) for c in (cities or []) if _cstr(c)]
	if not cities:
		return {}

	fallback = {c: _fallback_distance(c) for c in cities}
	key = _google_api_key()
	if not key:
		return fallback

	body = {
		"origins": [{"waypoint": {"address": "Madurai, Tamil Nadu, India"}}],
		"destinations": [{"waypoint": {"address": f"{c}, India"}} for c in cities],
		"travelMode": "DRIVE",
		"routingPreference": "TRAFFIC_UNAWARE",
	}
	url = "https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix"
	headers = {
		"Content-Type": "application/json",
		"X-Goog-Api-Key": key,
		"X-Goog-FieldMask": "originIndex,destinationIndex,distanceMeters,status",
	}

	try:
		resp = requests.post(url, headers=headers, data=json.dumps(body), timeout=20)
		if resp.status_code != 200:
			frappe.log_error(
				f"Routes API {resp.status_code}: {(resp.text or '')[:500]}",
				"get_distances_from_madurai",
			)
			return fallback
		data = resp.json()
	except Exception:
		frappe.log_error(frappe.get_traceback(), "get_distances_from_madurai")
		return fallback

	distance_map = dict(fallback)
	if isinstance(data, list):
		for el in data:
			idx = el.get("destinationIndex")
			meters = el.get("distanceMeters")
			if idx is not None and meters is not None and idx < len(cities):
				distance_map[cities[idx]] = int(round(flt(meters) / 1000.0))
	return distance_map


@frappe.whitelist()
def prepare_clubbing_sheet_for_update(clubbing_sheet=None):
	"""Reopen a Submitted Clubbing Sheet as Draft (same name) for edits.

	Does **not** cancel — keeps the Clubbing Sheet ID so Logistics Kanban /
	Despatch Approval links and Planning stamps stay intact. After edit, Submit
	again; vehicle / driver / trip changes appear on the kanban card on refresh.
	"""
	name = _cstr(clubbing_sheet)
	if not name:
		frappe.throw(_("Clubbing Sheet is required"))
	if not frappe.db.exists("Clubbing Sheet", name):
		frappe.throw(_("Clubbing Sheet {0} not found").format(name))

	if not frappe.has_permission("Clubbing Sheet", "write", name):
		frappe.throw(_("Not permitted to update Clubbing Sheet {0}").format(name), frappe.PermissionError)

	ds = cint(frappe.db.get_value("Clubbing Sheet", name, "docstatus") or 0)
	if ds == 0:
		return {
			"ok": True,
			"clubbing_sheet": name,
			"already_draft": 1,
			"message": _("Clubbing Sheet is already Draft — edit and Submit."),
		}
	if ds != 1:
		frappe.throw(_("Only Submitted Clubbing Sheets can be opened for update."))

	# Soft reopen — skip cancel hooks so PT stamps / DA club links are not cleared.
	frappe.db.set_value("Clubbing Sheet", name, "docstatus", 0, update_modified=True)
	if frappe.db.exists("DocType", "Clubbing Sheet Item") and frappe.db.has_column(
		"Clubbing Sheet Item", "docstatus"
	):
		frappe.db.sql(
			"""
			update `tabClubbing Sheet Item`
			set docstatus = 0
			where parent = %s
			""",
			(name,),
		)
	frappe.db.commit()
	frappe.clear_document_cache("Clubbing Sheet", name)

	return {
		"ok": True,
		"clubbing_sheet": name,
		"already_draft": 0,
		"message": _(
			"Opened as Draft. Change vehicle / driver / trip / lines, then Submit again. "
			"Logistics Kanban will show the new vehicle after refresh."
		),
	}
