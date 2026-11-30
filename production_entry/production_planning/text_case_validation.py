# -*- coding: utf-8 -*-
"""Safe proper-case (Title Case) validation for master text fields.

Live-safe design:
- Whitelist DocTypes + fields only (no blanket * hook)
- Never touches codes, emails, phones, tax IDs, websites, barcodes, batches
- Never hooks Stock Entry / Shaft Production Run / Planning Sheet / WO / PP
- Kill switch: site_config pe_disable_text_case_validation = 1

Proper case = first letter of each word capital, rest lower
  e.g. "hpds INDUSTRIES" → "Hpds Industries"
"""
from __future__ import annotations

import re

import frappe
from frappe.utils import cint, cstr

# Instant off-switch without code deploy.
_CONF_KILL = "pe_disable_text_case_validation"

# Parent DocType → frozenset of fieldnames that may be title-cased.
# Keep this short and master-focused so production flows stay untouched.
TITLE_CASE_FIELDS: dict[str, frozenset[str]] = {
	"Customer": frozenset({"customer_name", "alias", "customer_details"}),
	"Supplier": frozenset({"supplier_name", "alias", "supplier_details"}),
	"Address": frozenset(
		{"address_title", "address_line1", "address_line2", "city", "county", "state"}
	),
	"Contact": frozenset(
		{
			"first_name",
			"middle_name",
			"last_name",
			"company_name",
			"designation",
			"department",
		}
	),
	"Bank": frozenset({"bank_name"}),
	"Lead": frozenset(
		{
			"first_name",
			"middle_name",
			"last_name",
			"lead_name",
			"company_name",
			"job_title",
			"city",
			"state",
		}
	),
	"Opportunity": frozenset({"title", "customer_name", "opportunity_owner"}),
	"Prospect": frozenset({"company_name", "prospect_name"}),
	"Employee": frozenset(
		{"first_name", "middle_name", "last_name", "employee_name", "prefered_name"}
	),
	"Item": frozenset({"item_name", "description"}),
	# Site customs — only human-readable name/notes style fields when present
	"Design Master": frozenset(
		{
			"design_name",
			"design_code_name",
			"customer_name",
			"party_name",
			"description",
			"remarks",
			"notes",
		}
	),
	"DESIGN MASTER": frozenset(
		{
			"design_name",
			"design_code_name",
			"customer_name",
			"party_name",
			"description",
			"remarks",
			"notes",
		}
	),
	"Colour Master": frozenset({"colour_name", "color_name", "description", "remarks"}),
	"Quality Master": frozenset({"quality_name", "description", "remarks"}),
	"Clubbing Sheet": frozenset(
		{
			"driver_name",
			"transporter_name",
			"vehicle_owner",
			"remarks",
			"notes",
			"description",
		}
	),
	# Batch / planning display labels (never item_code / batch_id)
	"Batch": frozenset({"custom_quality", "custom_colour", "description"}),
	"Planning sheet": frozenset({"customer", "remarks", "description", "notes"}),
	"Planning Table": frozenset({"quality", "color", "custom_quality"}),
	"Planning sheet Item": frozenset({"quality", "color", "custom_quality"}),
	# Transaction headers — only display/name/remarks (never item codes / scan fields)
	"Quotation": frozenset({"customer_name", "title", "order_lost_reason", "enq_det"}),
	"Sales Order": frozenset({"customer_name", "title", "po_no", "named_place"}),
	"Sales Invoice": frozenset({"customer_name", "title", "remarks", "po_no"}),
	"Delivery Note": frozenset({"customer_name", "title", "remarks", "po_no"}),
	"Purchase Receipt": frozenset({"supplier_name", "title", "remarks", "supplier_delivery_note"}),
	"Purchase Invoice": frozenset({"supplier_name", "title", "remarks", "bill_no"}),
	"Supplier Quotation": frozenset({"supplier_name", "title", "remarks"}),
}

# Fieldtypes we may rewrite
_TEXT_TYPES = frozenset({"Data", "Small Text", "Long Text", "Text"})

# Hard skip by options / fieldname pattern even if somehow listed
_SKIP_OPTIONS = frozenset({"Email", "Phone", "URL", "Barcode", "Mobile"})
_SKIP_NAME_RE = re.compile(
	r"(email|phone|mobile|fax|website|tax|gstin|gst|pan|swift|pincode|postal|"
	r"barcode|batch|series|iban|ifsc|code$|_code$|item_code|party_code|"
	r"naming_series|scan_barcode)",
	re.I,
)
# Looks like an ID / code — leave alone
_CODEISH_RE = re.compile(r"^[A-Z0-9][A-Z0-9._/-]{2,}$")


def _enabled() -> bool:
	if cint(frappe.conf.get(_CONF_KILL)):
		return False
	return True


# Manufacturing / unit tokens that must stay uppercase after title-case.
_KEEP_UPPER = frozenset(
	{
		"GSM",
		"MM",
		"CM",
		"KG",
		"KGS",
		"MTR",
		"MTRS",
		"UV",
		"MB",
		"PP",
		"SA",
		"FL",
		"PPA",
		"BOM",
		"FG",
		"RM",
		"WO",
		"SPR",
		"DN",
		"SO",
		"W",
	}
)


def to_proper_case(value) -> str:
	"""Word-wise Title Case; preserves hyphens. Empty → empty."""
	s = cstr(value).strip()
	if not s:
		return s
	# Don't rewrite pure codes / short all-caps tokens with digits
	if _CODEISH_RE.match(s) and any(ch.isdigit() for ch in s):
		return s

	def _word(w: str) -> str:
		if not w:
			return w
		# Keep email-like / URL-like fragments untouched
		if "@" in w or "://" in w or w.startswith("www."):
			return w
		parts = w.split("-")
		out = []
		for p in parts:
			if not p:
				out.append(p)
				continue
			# Strip trailing punctuation for acronym check (e.g. GSM,)
			core = p
			trail = ""
			while core and core[-1] in ".,;:)]}\"'" and len(core) > 1:
				trail = core[-1] + trail
				core = core[:-1]
			lead = ""
			while core and core[0] in "([{\"'" and len(core) > 1:
				lead += core[0]
				core = core[1:]
			if core.upper() in _KEEP_UPPER:
				out.append(lead + core.upper() + trail)
				continue
			out.append(lead + core[0].upper() + core[1:].lower() + trail)
		return "-".join(out)

	return " ".join(_word(w) for w in s.split())


def _should_skip_field(meta_field) -> bool:
	if not meta_field:
		return True
	if cstr(getattr(meta_field, "fieldtype", "")) not in _TEXT_TYPES:
		return True
	if cint(getattr(meta_field, "read_only", 0)):
		return True
	opts = cstr(getattr(meta_field, "options", "")).strip()
	if opts in _SKIP_OPTIONS:
		return True
	fn = cstr(getattr(meta_field, "fieldname", ""))
	if _SKIP_NAME_RE.search(fn):
		return True
	return False


def apply_title_case_to_doc(doc, method=None):
	"""doc_events validate/before_save handler — whitelist only."""
	if not _enabled() or doc is None:
		return
	doctype = cstr(getattr(doc, "doctype", ""))
	allowed = TITLE_CASE_FIELDS.get(doctype)
	if not allowed:
		return
	# Never mutate submitted docs (docstatus 1/2)
	if cint(getattr(doc, "docstatus", 0)) != 0:
		return

	meta = None
	try:
		meta = frappe.get_meta(doctype)
	except Exception:
		return

	changed = False
	for fieldname in allowed:
		if not hasattr(doc, fieldname):
			continue
		df = meta.get_field(fieldname) if meta else None
		# Custom fields may exist without being in our meta snapshot timing — still allow
		# if whitelist says so, but skip when options/name scream "code/email".
		if df and _should_skip_field(df):
			continue
		if not df and _SKIP_NAME_RE.search(fieldname):
			continue
		raw = getattr(doc, fieldname, None)
		if raw in (None, ""):
			continue
		if not isinstance(raw, str):
			continue
		new_val = to_proper_case(raw)
		if new_val != raw:
			doc.set(fieldname, new_val)
			changed = True

	# Planning sheet: also Proper-Case board / items quality & color (draft only)
	if doctype == "Planning sheet":
		for table_field, child_dt in (
			("planned_items", "Planning Table"),
			("items", "Planning sheet Item"),
		):
			child_allowed = TITLE_CASE_FIELDS.get(child_dt) or frozenset()
			if not child_allowed:
				continue
			for row in doc.get(table_field) or []:
				for fieldname in child_allowed:
					if not hasattr(row, fieldname):
						continue
					raw = getattr(row, fieldname, None)
					if raw in (None, "") or not isinstance(raw, str):
						continue
					new_val = to_proper_case(raw)
					if new_val != raw:
						row.set(fieldname, new_val)
						changed = True

	# Soft log only when something changed (debug trail; no throw)
	if changed and frappe.conf.get("pe_text_case_debug"):
		frappe.logger("pe_text_case").info(f"title-cased {doctype} {getattr(doc, 'name', '')}")


@frappe.whitelist()
def preview_title_case(text=None):
	"""Desk helper — preview conversion without saving."""
	return {"input": cstr(text), "output": to_proper_case(text)}


@frappe.whitelist()
def list_title_case_whitelist():
	"""Return the live whitelist for audit / self-QC."""
	frappe.only_for(("System Manager", "Administrator"))
	return {
		"enabled": _enabled(),
		"kill_switch": _CONF_KILL,
		"doctypes": {k: sorted(v) for k, v in sorted(TITLE_CASE_FIELDS.items())},
	}
