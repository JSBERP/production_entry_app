# -*- coding: utf-8 -*-
"""Machine Wastages — one document per unit + date + shift.

GSM Other Wastage dialog writes four weights (not a table):
Spinning WASTE-001, Calender WASTE-002, Lumps WASTE-004, Mixing WASTE-005.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt, getdate

DOCTYPE = "Machine Wastages"
QTY_FIELDS = ("spinning", "calender", "lumps", "mixing")


def _cstr(val) -> str:
	return (val or "").strip() if val is not None else ""


def _normalize_shift(shift: str) -> str:
	s = _cstr(shift)
	if "night" in s.lower():
		return "Night Shift"
	if "day" in s.lower():
		return "Day Shift"
	return s


def _require_desk_user():
	if not frappe.session.user or frappe.session.user == "Guest":
		frappe.throw(_("Please log in to continue."), frappe.AuthenticationError)


def _key(run_date, shift, unit):
	day = getdate(run_date) if run_date else None
	shift_name = _normalize_shift(shift)
	unit_name = _cstr(unit)
	if not day or not shift_name or not unit_name:
		frappe.throw(_("Unit, date, and shift are required."))
	return day, shift_name, unit_name


def _find_name(day, shift_name, unit_name):
	return frappe.db.get_value(
		DOCTYPE,
		{"run_date": day, "shift": shift_name, "custom_unit": unit_name},
		"name",
	)


def _payload(doc=None):
	out = {field: 0 for field in QTY_FIELDS}
	out["name"] = ""
	if not doc:
		return out
	out["name"] = doc.name
	out["run_date"] = str(doc.run_date or "")
	out["shift"] = doc.shift or ""
	out["custom_unit"] = doc.custom_unit or ""
	for field in QTY_FIELDS:
		out[field] = flt(doc.get(field))
	return out


@frappe.whitelist(methods=["GET", "POST"])
def get_machine_wastages(run_date=None, shift=None, unit=None):
	"""Return saved Other Wastage weights for this unit, date, and shift."""
	_require_desk_user()
	if not frappe.db.exists("DocType", DOCTYPE):
		frappe.throw(_("Machine Wastages is not installed."))
	day, shift_name, unit_name = _key(run_date, shift, unit)
	name = _find_name(day, shift_name, unit_name)
	if not name:
		blank = _payload()
		blank["run_date"] = str(day)
		blank["shift"] = shift_name
		blank["custom_unit"] = unit_name
		return blank
	return _payload(frappe.get_doc(DOCTYPE, name))


@frappe.whitelist(methods=["POST"])
def save_machine_wastages(
	run_date=None,
	shift=None,
	unit=None,
	spinning=None,
	calender=None,
	lumps=None,
	mixing=None,
):
	"""Create or update the Machine Wastages row for this unit, date, and shift."""
	_require_desk_user()
	if not frappe.db.exists("DocType", DOCTYPE):
		frappe.throw(_("Machine Wastages is not installed."))
	day, shift_name, unit_name = _key(run_date, shift, unit)
	values = {
		"spinning": flt(spinning),
		"calender": flt(calender),
		"lumps": flt(lumps),
		"mixing": flt(mixing),
	}
	name = _find_name(day, shift_name, unit_name)
	if name:
		doc = frappe.get_doc(DOCTYPE, name)
	else:
		doc = frappe.new_doc(DOCTYPE)
		doc.run_date = day
		doc.shift = shift_name
		doc.custom_unit = unit_name
	for field, qty in values.items():
		doc.set(field, qty)
	doc.flags.ignore_permissions = True
	doc.save(ignore_permissions=True)
	return _payload(doc)
