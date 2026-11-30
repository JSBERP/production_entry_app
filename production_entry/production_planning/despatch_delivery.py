# -*- coding: utf-8 -*-
"""Delivery Note creation from Despatch Approval.

DN.customer = Despatch Customer (override).
against_sales_order is set only when that customer matches the Planning SO
(or an explicit Despatch Sales Order is set) — avoids SO qty conflict on
emergency reallocation (e.g. Dharshan plan → Gowtham DN).
"""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import flt, getdate

from production_entry.production_planning.despatch_logistics import _cstr, _fg_warehouse_for_company, _resolve_customer


def _line_get(ln, key, default=""):
	if isinstance(ln, dict):
		return ln.get(key, default)
	return getattr(ln, key, default)


def _line_despatch_customer(ln):
	"""Customer id for DN — prefer custom_despatch_customer, else resolve customer_name."""
	dc = _cstr(_line_get(ln, "custom_despatch_customer") or _line_get(ln, "despatch_customer"))
	if dc and frappe.db.exists("Customer", dc):
		return dc
	return _resolve_customer(_line_get(ln, "customer_name")) or ""


def _planning_sales_order(ln):
	"""Order-giver SO from Planning sheet / line (audit source)."""
	so = _cstr(_line_get(ln, "sales_order"))
	if so:
		return so
	ps = _cstr(_line_get(ln, "planning_sheet"))
	if ps and frappe.db.exists("Planning sheet", ps):
		return _cstr(frappe.db.get_value("Planning sheet", ps, "sales_order"))
	pc = _cstr(_line_get(ln, "party_code"))
	if pc:
		found = frappe.db.get_value("Planning sheet", {"party_code": pc}, "sales_order")
		return _cstr(found)
	return ""


def _resolve_against_sales_order(ln, despatch_customer, company=None):
	"""Link SO only when it belongs to Despatch Customer (or explicit override).

	Also skip when SO.company differs from the Delivery Note company — club merges
	can mix lines whose planning SO is on another company.
	"""
	override = _cstr(
		_line_get(ln, "custom_despatch_sales_order") or _line_get(ln, "despatch_sales_order")
	)
	candidates = []
	if override and frappe.db.exists("Sales Order", override):
		candidates.append(override)
	so = _planning_sales_order(ln)
	if so and so not in candidates:
		candidates.append(so)

	for so_name in candidates:
		if not so_name or not frappe.db.exists("Sales Order", so_name):
			continue
		so_cust = _cstr(frappe.db.get_value("Sales Order", so_name, "customer"))
		if despatch_customer and so_cust and so_cust != _cstr(despatch_customer):
			# Override may intentionally reallocate — still require company match below.
			if so_name != override:
				continue
		if company:
			so_co = _cstr(frappe.db.get_value("Sales Order", so_name, "company"))
			if so_co and so_co != _cstr(company):
				continue
		if so_name == override or (so_cust and so_cust == _cstr(despatch_customer)):
			return so_name
	return ""


def _apply_dn_addresses(dn, customer, sales_order=None, preferred_shipping=None):
	"""Prefill billing/shipping from linked SO, else Customer defaults.

	preferred_shipping: Clubbing Sheet Item shipping address overrides SO/Customer shipping only.
	Billing always follows SO customer_address / Customer primary.
	"""
	ship = _cstr(preferred_shipping)
	bill = ""
	if sales_order and frappe.db.exists("Sales Order", sales_order):
		row = frappe.db.get_value(
			"Sales Order",
			sales_order,
			["shipping_address_name", "customer_address"],
			as_dict=True,
		)
		if row:
			if not ship:
				ship = _cstr(row.shipping_address_name)
			bill = _cstr(row.customer_address)

	if not ship or not bill:
		# Dynamic Link only stores the Customer↔Address link — shipping/billing
		# flags live on Address (and may be named differently by version).
		addrs = frappe.db.sql(
			"""
			select parent
			from `tabDynamic Link`
			where link_doctype = 'Customer' and link_name = %s
			  and parenttype = 'Address'
			""",
			customer,
			as_dict=True,
		) or []
		has_ship_flag = frappe.db.has_column("Address", "is_shipping_address")
		has_primary_flag = frappe.db.has_column("Address", "is_primary_address")
		has_addr_type = frappe.db.has_column("Address", "address_type")
		for a in addrs:
			aname = _cstr(a.parent)
			if not aname:
				continue
			flags = {}
			if has_ship_flag:
				flags["ship"] = cint_safe(frappe.db.get_value("Address", aname, "is_shipping_address"))
			if has_primary_flag:
				flags["primary"] = cint_safe(frappe.db.get_value("Address", aname, "is_primary_address"))
			if has_addr_type and not flags.get("ship"):
				atype = _cstr(frappe.db.get_value("Address", aname, "address_type")).lower()
				if atype == "shipping":
					flags["ship"] = 1
				elif atype == "billing" and not flags.get("primary"):
					flags["primary"] = 1
			if not ship and flags.get("ship"):
				ship = aname
			if not bill and flags.get("primary"):
				bill = aname
		if not ship and addrs:
			ship = _cstr(addrs[0].parent)
		if not bill and addrs:
			bill = _cstr(addrs[0].parent)

	if ship and hasattr(dn, "shipping_address_name"):
		dn.shipping_address_name = ship
	if bill and hasattr(dn, "customer_address"):
		dn.customer_address = bill


def _clubbing_shipping_address_for_dn(despatch_approval, customer, party_code=None, sales_order=None):
	"""Resolve Clubbing Sheet Item.custom_shipping_address for this DN group."""
	club = _cstr(getattr(despatch_approval, "custom_clubbing_sheet", None) or "")
	if not club or not frappe.db.exists("Clubbing Sheet", club):
		return ""
	if not frappe.db.has_column("Clubbing Sheet Item", "custom_shipping_address"):
		return ""

	pc = _cstr(party_code)
	so = _cstr(sales_order)
	cust = _cstr(customer)

	# Never assume optional columns exist — sites vary (no order_code on Clubbing Sheet Item).
	optional = (
		"party_code",
		"order_code",
		"custom_party_code",
		"custom_order_code",
		"sales_order",
		"customer",
	)
	fields = ["name", "custom_shipping_address"]
	for fn in optional:
		if frappe.db.has_column("Clubbing Sheet Item", fn):
			fields.append(fn)

	def _fetch(fieldnames):
		try:
			return (
				frappe.get_all(
					"Clubbing Sheet Item",
					filters={"parent": club},
					fields=fieldnames,
					order_by="idx asc",
				)
				or []
			)
		except Exception as exc:
			# Retry with shipping address only if a stale/missing column was selected.
			msg = _cstr(exc).lower()
			if "unknown column" in msg or "1054" in msg:
				frappe.log_error(
					frappe.get_traceback(),
					"clubbing shipping address column fallback",
				)
				return (
					frappe.get_all(
						"Clubbing Sheet Item",
						filters={"parent": club},
						fields=["name", "custom_shipping_address"],
						order_by="idx asc",
					)
					or []
				)
			raise

	candidates = _fetch(fields)
	if not candidates:
		return ""

	def _row_party_codes(row):
		codes = []
		for key in ("party_code", "order_code", "custom_party_code", "custom_order_code"):
			v = _cstr(row.get(key))
			if v and v not in codes:
				codes.append(v)
		return codes

	def _pick(pred):
		for row in candidates:
			if pred(row) and _cstr(row.get("custom_shipping_address")):
				return _cstr(row.get("custom_shipping_address"))
		return ""

	if pc:
		found = _pick(lambda r: pc in _row_party_codes(r))
		if found:
			return found
	if so:
		found = _pick(lambda r: _cstr(r.get("sales_order")) == so)
		if found:
			return found
	if cust:
		found = _pick(lambda r: _cstr(r.get("customer")) == cust)
		if found:
			return found
	# Last resort: first row on the club that has a shipping address.
	return _pick(lambda _r: True)


def cint_safe(v):
	try:
		return int(v or 0)
	except Exception:
		return 0


def _doc_has_field(doctype, fieldname):
	if not doctype or not fieldname:
		return False
	try:
		return bool(frappe.get_meta(doctype).has_field(fieldname))
	except Exception:
		return bool(frappe.db.has_column(doctype, fieldname))


def _set_dn_field(dn, fieldname, value):
	val = _cstr(value).strip() if value is not None else ""
	if not val or not _doc_has_field("Delivery Note", fieldname):
		return
	dn.set(fieldname, val)


def _club_field_value(club, *fieldnames):
	for fn in fieldnames:
		if not _doc_has_field("Clubbing Sheet", fn):
			continue
		val = _cstr(club.get(fn)).strip()
		if val:
			return fn, val
	return None, ""


def _driver_link_doctype():
	try:
		df = frappe.get_meta("Clubbing Sheet").get_field("driver")
		if df and df.fieldtype == "Link" and _cstr(df.options):
			return _cstr(df.options)
	except Exception:
		pass
	return "Driver"


def _resolve_transporter(value):
	val = _cstr(value).strip()
	if not val:
		return ""
	if frappe.db.exists("Supplier", val):
		return val
	found = frappe.db.get_value("Supplier", {"supplier_name": val}, "name")
	if found:
		return found
	if frappe.db.has_column("Supplier", "is_transporter"):
		found = frappe.db.get_value(
			"Supplier", {"supplier_name": val, "is_transporter": 1}, "name"
		)
		if found:
			return found
	return val


def _value_from_driver_master(driver, driver_dt, *fieldnames):
	if not driver or not driver_dt or not frappe.db.exists(driver_dt, driver):
		return ""
	for fn in fieldnames:
		if not frappe.db.has_column(driver_dt, fn):
			continue
		val = _cstr(frappe.db.get_value(driver_dt, driver, fn)).strip()
		if val:
			return val
	return ""


def _apply_clubbing_transporter_to_dn(dn, despatch_approval):
	"""Copy transport fields from linked Clubbing Sheet onto Delivery Note.

	Vehicle: prefer vehicle_no; when Vehicle Feet = Other the number is often only
	in other_vehicle_no — use that as fallback.
	Driver Name / Ph: Clubbing Sheet text fields OR Driver master.
	"""
	if not frappe.db.exists("DocType", "Clubbing Sheet"):
		return
	club_name = _cstr(getattr(despatch_approval, "custom_clubbing_sheet", None) or "")
	if not club_name or not frappe.db.exists("Clubbing Sheet", club_name):
		return

	club = frappe.get_doc("Clubbing Sheet", club_name)

	_, logistics = _club_field_value(club, "logistics_partner", "transporter")
	if logistics:
		_set_dn_field(dn, "transporter", _resolve_transporter(logistics))

	_, driver = _club_field_value(club, "driver")
	driver_dt = _driver_link_doctype()
	if driver:
		_set_dn_field(dn, "driver", driver)

	driver_name = ""
	if driver:
		driver_name = _value_from_driver_master(
			driver, driver_dt, "driver_name", "full_name", "employee_name", "name1"
		)
	if not driver_name:
		_, driver_name = _club_field_value(
			club, "drive_name", "driver_name", "custom_driver_name", "driver_full_name"
		)
	if not driver_name and driver:
		driver_name = driver
	if driver_name:
		_set_dn_field(dn, "driver_name", driver_name)
		if _doc_has_field("Delivery Note", "custom_driver_name"):
			_set_dn_field(dn, "custom_driver_name", driver_name)

	_, vehicle_no = _club_field_value(
		club,
		"vehicle_no",
		"other_vehicle_no",
		"custom_other_vehicle_no",
		"custom_vehicle_no",
	)
	if vehicle_no:
		_set_dn_field(dn, "vehicle_no", vehicle_no)
		if _doc_has_field("Delivery Note", "custom_vehicle_no"):
			_set_dn_field(dn, "custom_vehicle_no", vehicle_no)

	_, driver_phone = _club_field_value(
		club, "driver_ph_no", "driver_phone", "driver_ph", "custom_driver_ph_no"
	)
	if not driver_phone and driver:
		driver_phone = _value_from_driver_master(
			driver, driver_dt, "cell_number", "mobile_no", "phone", "driver_ph_no", "contact_number"
		)
	if driver_phone:
		# Prefer custom_driver_ph_no (Logistics Kanban / form field); also set aliases if present.
		phone_fields = ("custom_driver_ph_no", "driver_ph_no", "driver_phone", "driver_ph")
		for fn in phone_fields:
			if _doc_has_field("Delivery Note", fn):
				_set_dn_field(dn, fn, driver_phone)


def _match_so_detail(sales_order, item_code, qty):
	"""Best-effort SO Item name for against_sales_order_item / so_detail."""
	if not sales_order or not item_code:
		return ""
	rows = frappe.db.sql(
		"""
		select name, qty, delivered_qty
		from `tabSales Order Item`
		where parent = %s and item_code = %s
		order by idx asc
		""",
		(sales_order, item_code),
		as_dict=True,
	) or []
	if len(rows) == 1:
		return rows[0].name
	# Prefer line with remaining qty covering this delivery
	need = flt(qty)
	for r in rows:
		remaining = flt(r.qty) - flt(r.delivered_qty)
		if remaining + 0.01 >= need:
			return r.name
	return rows[0].name if rows else ""


def _group_despatch_lines_by_item(lines):
	"""Group despatch approval lines by item_code — sum qty, collect batches.

	Bundle packaging …-Bn with no FG ledger expands to packed child rolls for the
	Delivery Note stock pick (View Rolls still shows …-Bn on Logistics).
	"""
	from production_entry.production_planning.despatch_logistics import (
		_batch_fg_qty,
		_bundle_sticker_child_batches_with_stock,
	)

	groups = {}
	for ln in lines or []:
		qty = flt(_line_get(ln, "qty")) or flt(_line_get(ln, "net_weight"))
		if qty <= 0:
			continue
		item_code = _cstr(_line_get(ln, "item_code"))
		if not item_code:
			continue
		grp = groups.setdefault(item_code, {"qty": 0.0, "lines": [], "batches": []})
		grp["qty"] += qty
		grp["lines"].append(ln)
		bn = _cstr(_line_get(ln, "batch_no"))
		if not bn:
			continue
		# Prefer …-Bn when it has FG; otherwise ship the packed children that hold stock.
		if _batch_fg_qty(bn) > 0.001:
			grp["batches"].append((bn, qty))
			continue
		children = _bundle_sticker_child_batches_with_stock(bn)
		if children:
			for ch in children:
				cb = _cstr(ch.get("batch_no"))
				cq = flt(ch.get("qty") or 0)
				if cb and cq > 0:
					grp["batches"].append((cb, cq))
			continue
		grp["batches"].append((bn, qty))
	return groups


def _batch_row_as_dict(batch_no):
	if not batch_no or not frappe.db.exists("Batch", batch_no):
		return {}
	fields = ["item", "batch_qty"]
	for fn in (
		"custom_quality",
		"quality",
		"custom_color",
		"color",
		"custom_gsm",
		"gsm",
		"custom_width_inch",
		"width_inch",
		"custom_width",
		"width",
		"meter_roll",
		"meter_per_roll",
		"custom_meter",
		"custom_meter_roll",
		"custom_meter_per_roll",
		"custom_length_mtrs",
		"length_mtrs",
		"net_weight",
		"custom_net_weight",
		"gross_weight",
		"custom_gross_weight",
	):
		if frappe.db.has_column("Batch", fn):
			fields.append(fn)
	return frappe.db.get_value("Batch", batch_no, fields, as_dict=True) or {}


def _roll_detail_from_batch(batch_no, qty=None):
	"""Build roll print row from Batch master (quality/color/gsm/width/meters)."""
	meta = _batch_row_as_dict(batch_no)
	item_code = _cstr(meta.get("item"))
	item_name = ""
	if item_code:
		item_name = _cstr(frappe.db.get_value("Item", item_code, "item_name") or "")

	net_weight = (
		flt(qty)
		if qty is not None and flt(qty) > 0
		else (
			flt(meta.get("custom_net_weight"))
			or flt(meta.get("net_weight"))
			or flt(meta.get("batch_qty"))
			or 0
		)
	)
	quality = _cstr(meta.get("custom_quality") or meta.get("quality") or "")
	color = _cstr(meta.get("custom_color") or meta.get("color") or "")
	gsm = cint_safe(meta.get("custom_gsm") or meta.get("gsm") or 0)
	width = flt(
		meta.get("custom_width_inch")
		or meta.get("width_inch")
		or meta.get("custom_width")
		or meta.get("width")
		or 0
	)
	meter = flt(
		meta.get("custom_meter")
		or meta.get("custom_meter_roll")
		or meta.get("custom_meter_per_roll")
		or meta.get("meter_roll")
		or meta.get("meter_per_roll")
		or meta.get("custom_length_mtrs")
		or meta.get("length_mtrs")
		or 0
	)

	# Fill gaps from FG item code / item name (same path SPR uses)
	if item_code and (not quality or not color or gsm <= 0 or width <= 0):
		try:
			from production_entry.production_planning.doctype.shaft_production_run.shaft_production_run import (
				_spr_resolve_roll_line_specs_from_item_code,
			)

			specs = _spr_resolve_roll_line_specs_from_item_code(item_code, item_name)
			if not quality:
				quality = _cstr(specs.get("quality") or "")
			if not color:
				color = _cstr(specs.get("color") or "")
			if gsm <= 0:
				gsm = cint_safe(specs.get("gsm") or 0)
			if width <= 0:
				width = flt(specs.get("width_inch") or 0)
		except Exception:
			frappe.log_error(frappe.get_traceback(), "despatch_delivery._roll_detail_from_batch specs")

	if item_code and (gsm <= 0 or width <= 0):
		try:
			from production_entry.production_planning.doctype.shaft_production_run.shaft_production_run import (
				parse_item_code,
			)

			parsed_gsm, parsed_w = parse_item_code(item_code)
			if gsm <= 0:
				gsm = cint_safe(parsed_gsm)
			if width <= 0:
				width = flt(parsed_w)
		except Exception:
			pass

	gross = (
		flt(meta.get("custom_gross_weight") or meta.get("gross_weight") or 0)
		or (net_weight + 2 if net_weight else 0)
	)
	return {
		"batch_no": _cstr(batch_no),
		"quality": quality,
		"color": color,
		"gsm": gsm,
		"width_inch": width,
		"net_weight": net_weight,
		"gross_weight": gross,
		"meter_roll": meter,
		"item_code": item_code,
	}


def _refresh_rolls_from_batch(rolls):
	"""Re-read quality/color/gsm/width/meters/net from Batch for each roll row.

	Prefer current Batch custom_net_weight / custom_gross_weight so DN qty tracks
	SPR core corrections. Fall back to stored JSON net only when Batch has none.
	"""
	out = []
	for r in rolls or []:
		if not isinstance(r, dict):
			continue
		bn = _cstr(r.get("batch_no"))
		if not bn:
			continue
		stored_net = flt(r.get("net_weight"))
		fresh = _roll_detail_from_batch(bn, None)
		if flt(fresh.get("net_weight")) <= 0 and stored_net > 0:
			fresh["net_weight"] = stored_net
			if flt(fresh.get("gross_weight")) <= 0:
				fresh["gross_weight"] = flt(r.get("gross_weight")) or (stored_net + 2)
		out.append(fresh)
	return out


def _rolls_json_for_batches(batch_entries):
	rolls = []
	for bn, qty in batch_entries or []:
		if not bn:
			continue
		rolls.append(_roll_detail_from_batch(bn, qty))
	return rolls


def _make_outward_batch_bundle(item_code, warehouse, batch_entries, company=None):
	"""Create Serial and Batch Bundle with all scanned batches for one DN line."""
	if not batch_entries or not frappe.db.exists("DocType", "Serial and Batch Bundle"):
		return ""
	if not frappe.db.has_column("Delivery Note Item", "serial_and_batch_bundle"):
		return ""
	bundle = frappe.new_doc("Serial and Batch Bundle")
	bundle.item_code = item_code
	bundle.warehouse = warehouse
	bundle.type_of_transaction = "Outward"
	bundle.voucher_type = "Delivery Note"
	bundle.has_batch_no = 1
	if company and hasattr(bundle, "company"):
		bundle.company = company
	for bn, qty in batch_entries:
		if not bn or flt(qty) <= 0:
			continue
		bundle.append(
			"entries",
			{"batch_no": bn, "qty": abs(flt(qty)), "warehouse": warehouse},
		)
	if not bundle.entries:
		return ""
	bundle.flags.ignore_permissions = True
	bundle.insert(ignore_permissions=True)
	return bundle.name


def _apply_batch_fields_to_dn_row(row, item_code, warehouse, batch_entries, company=None):
	"""Attach all scanned batches via Serial and Batch Bundle (never single batch_no for multi).

	Must set use_serial_batch_fields=0 so ERPNext uses the bundle instead of the
	legacy Batch No field (which only supports one batch per row).
	"""
	if not batch_entries:
		return
	has_batch = frappe.db.get_value("Item", item_code, "has_batch_no")
	if not has_batch:
		return

	# Always use Serial and Batch Bundle so all scanned rolls despatch on submit
	bundle = _make_outward_batch_bundle(item_code, warehouse, batch_entries, company=company)
	if bundle:
		row["serial_and_batch_bundle"] = bundle
		# Do not set batch_no when bundle has the batches — avoids overwrite
		if frappe.db.has_column("Delivery Note Item", "use_serial_batch_fields"):
			row["use_serial_batch_fields"] = 0
	elif len(batch_entries) == 1:
		# Fallback if bundle DocType/column missing
		row["batch_no"] = batch_entries[0][0]
		if frappe.db.has_column("Delivery Note Item", "use_serial_batch_fields"):
			row["use_serial_batch_fields"] = 1


def _link_dn_item_bundles(dn):
	"""After insert, point each Serial and Batch Bundle at its DN row."""
	if not dn or not dn.name:
		return
	for item in dn.items or []:
		bundle = _cstr(getattr(item, "serial_and_batch_bundle", None) or "")
		if not bundle or not frappe.db.exists("Serial and Batch Bundle", bundle):
			continue
		updates = {"voucher_no": dn.name, "voucher_detail_no": item.name}
		if frappe.db.has_column("Serial and Batch Bundle", "voucher_type"):
			updates["voucher_type"] = "Delivery Note"
		frappe.db.set_value("Serial and Batch Bundle", bundle, updates, update_modified=False)


def _order_code_from_lines(grp_lines, fallback_party_code=""):
	for ln in grp_lines or []:
		pc = _cstr(_line_get(ln, "party_code"))
		if pc:
			return pc
	return _cstr(fallback_party_code)


def _fg_warehouse_for_despatch_batches(batch_entries, company, fallback):
	"""Use the finished-goods warehouse that holds these rolls, when they all sit in one.

	Always scoped to ``company`` so a cross-company SLE/warehouse cannot be chosen
	for the Delivery Note (multi-company InvalidWarehouseCompany).
	"""
	from production_entry.production_planning.planning_doctypes import finished_goods_warehouse_for_batch

	found = []
	for entry in batch_entries or []:
		bn = entry[0] if isinstance(entry, (list, tuple)) else entry
		wh = finished_goods_warehouse_for_batch(bn, fallback, company=company)
		if wh:
			# Double-check company even if helper was called without filter on older code.
			wh_co = _cstr(frappe.db.get_value("Warehouse", wh, "company"))
			if company and wh_co and wh_co != _cstr(company):
				continue
			found.append(wh)
	if found and len(set(found)) == 1:
		return found[0]
	return fallback


def stock_company_for_despatch_line(ln, fallback_company=""):
	"""Company that owns the warehouse currently holding this roll (positive stock)."""
	from production_entry.production_planning.planning_doctypes import finished_goods_warehouse_for_batch

	bn = _cstr(_line_get(ln, "batch_no"))
	fb = _cstr(fallback_company)
	if not bn:
		return fb
	# Prefer any positive FG stock location (do not force fallback company yet).
	wh = finished_goods_warehouse_for_batch(bn, "")
	if wh:
		co = _cstr(frappe.db.get_value("Warehouse", wh, "company"))
		if co:
			return co
	# No positive stock — fall back to despatch from_company
	return fb


def build_delivery_note_from_despatch(
	despatch_approval, party_code=None, despatch_customer=None, company=None
):
	"""Build Delivery Note doc (not saved) from approved despatch lines.

	Filters:
	- party_code is not None → only that Order Code
	- despatch_customer is not None → only that Despatch Customer
	- company is not None → Delivery Note company (stock must belong to it)
	"""
	da = despatch_approval
	if isinstance(da, str):
		da = frappe.get_doc("Despatch Approval", da)
	if not da.lines:
		frappe.throw(_("Despatch Approval has no lines."))

	fc = _cstr(company) or _cstr(da.from_company)
	wh = _fg_warehouse_for_company(fc)
	if not wh:
		frappe.throw(_("No finished-goods warehouse configured for {0}.").format(fc))

	use_pc = party_code is not None
	pc_filter = _cstr(party_code) if use_pc else None
	use_dc = despatch_customer is not None
	dc_filter = _cstr(despatch_customer) if use_dc else None

	lines = []
	for ln in da.lines or []:
		if use_pc and _cstr(_line_get(ln, "party_code")) != pc_filter:
			continue
		if use_dc and _line_despatch_customer(ln) != dc_filter:
			continue
		lines.append(ln)
	if not lines:
		frappe.throw(
			_("No despatch lines for order {0} / customer {1}.").format(
				pc_filter if use_pc else "—", dc_filter if use_dc else "—"
			)
		)

	customer = ""
	for ln in lines:
		customer = _line_despatch_customer(ln)
		if customer:
			break
	if not customer:
		frappe.throw(_("Could not resolve Despatch Customer from despatch lines."))

	# Resolve SO once from first matching line (conditional)
	against_so = ""
	for ln in lines:
		against_so = _resolve_against_sales_order(ln, customer, company=fc)
		if against_so:
			break

	dn = frappe.new_doc("Delivery Note")
	dn.company = fc
	dn.customer = customer
	dn.set_posting_time = 1
	dn.posting_date = getdate()
	dn.set_warehouse = wh
	preferred_ship = _clubbing_shipping_address_for_dn(
		da, customer, party_code=pc_filter if use_pc else None, sales_order=against_so
	)
	_apply_dn_addresses(dn, customer, against_so, preferred_shipping=preferred_ship)
	_apply_clubbing_transporter_to_dn(dn, da)
	if _doc_has_field("Delivery Note", "custom_despatch_approval"):
		dn.custom_despatch_approval = da.name

	groups = _group_despatch_lines_by_item(lines)
	for item_code, grp in groups.items():
		total_qty = flt(grp.get("qty"))
		if total_qty <= 0:
			continue
		grp_lines = grp.get("lines") or []
		first_ln = grp_lines[0] if grp_lines else None
		so_for_line = (
			_resolve_against_sales_order(first_ln, customer, company=fc) if first_ln else ""
		)
		row = {
			"item_code": item_code,
			"qty": total_qty,
			"uom": _line_get(first_ln, "uom")
			or frappe.db.get_value("Item", item_code, "stock_uom")
			or "Kg",
			"warehouse": wh,
			"against_sales_order": so_for_line,
		}
		so_detail = _match_so_detail(so_for_line, item_code, total_qty) if so_for_line else ""
		if so_detail:
			if frappe.db.has_column("Delivery Note Item", "so_detail"):
				row["so_detail"] = so_detail
			if frappe.db.has_column("Delivery Note Item", "against_sales_order_item"):
				row["against_sales_order_item"] = so_detail

		batch_entries = grp.get("batches") or []
		line_wh = _fg_warehouse_for_despatch_batches(batch_entries, fc, wh)
		row["warehouse"] = line_wh
		_apply_batch_fields_to_dn_row(row, item_code, line_wh, batch_entries, company=fc)

		order_code = _order_code_from_lines(grp_lines, pc_filter or "")
		if order_code:
			if _doc_has_field("Delivery Note Item", "custom_order_code"):
				row["custom_order_code"] = order_code
			elif _doc_has_field("Delivery Note Item", "order_code"):
				row["order_code"] = order_code
			elif _doc_has_field("Delivery Note Item", "party_code"):
				row["party_code"] = order_code

		rolls = _rolls_json_for_batches(batch_entries)
		if rolls and _doc_has_field("Delivery Note Item", "custom_despatch_rolls_json"):
			row["custom_despatch_rolls_json"] = json.dumps(rolls)
		# Qty is Kg (stock UOM) = sum of roll nets; also stamp NW/GW columns on the DN row
		sum_net = flt(sum(flt(r.get("net_weight")) for r in (rolls or [])), 3)
		sum_gross = flt(sum(flt(r.get("gross_weight")) for r in (rolls or [])), 3)
		if sum_net > 0:
			row["qty"] = sum_net
			total_qty = sum_net
		if sum_net > 0 and _doc_has_field("Delivery Note Item", "custom_net_weight"):
			row["custom_net_weight"] = sum_net
		if sum_gross > 0 and _doc_has_field("Delivery Note Item", "custom_gross_weight"):
			row["custom_gross_weight"] = sum_gross

		dn.append("items", row)

	if not dn.items:
		frappe.throw(_("No delivery lines to create."))
	return dn


def create_draft_delivery_notes_by_order(despatch_approval):
	"""Insert one draft DN per (despatch_customer, party_code)."""
	da = despatch_approval
	if isinstance(da, str):
		da = frappe.get_doc("Despatch Approval", da)

	order_keys = []
	seen = set()
	for ln in da.lines or []:
		pc = _cstr(_line_get(ln, "party_code"))
		dc = _line_despatch_customer(ln)
		key = (dc, pc)
		if key in seen:
			continue
		seen.add(key)
		order_keys.append(key)

	names = []
	for dc, pc in order_keys:
		dn = build_delivery_note_from_despatch(da, party_code=pc, despatch_customer=dc)
		dn.insert(ignore_permissions=True)
		_link_dn_item_bundles(dn)
		names.append(dn.name)
	return names


def make_delivery_note_from_despatch(despatch_approval):
	"""Insert draft Delivery Note (legacy auto-create path)."""
	dn = build_delivery_note_from_despatch(despatch_approval)
	dn.insert(ignore_permissions=True)
	_link_dn_item_bundles(dn)
	return dn.name
