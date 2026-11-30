# Copyright (c) 2026, Jayashree and contributors
# License: MIT

"""Scandinavian sticker: SO article fields for Operators (read-only, no Selling UI)."""

from __future__ import annotations

import frappe
from frappe.utils import cstr


def _strip_html(s: str) -> str:
	return " ".join(cstr(s).replace("<", " <").split())


@frappe.whitelist()
def get_scandinavian_label_so_fields(party_code: str | None = None, item_code: str | None = None):
	"""
	Return Article No / Article / Tracking for Scandinavian 6x4 labels.

	Operators often have Company User Permission and cannot list export Sales Orders
	via frappe.client.get_list. This method reads only the needed fields via db APIs
	(no write). Selling module stays blocked on the role/user.
	"""
	code = cstr(party_code).strip()
	item = cstr(item_code).strip()
	if not code:
		return {}

	so_name = frappe.db.get_value("Sales Order", {"custom_party_code": code}, "name")
	if not so_name and frappe.db.exists("Sales Order", code):
		so_name = code
	if not so_name:
		return {}

	po_no = cstr(frappe.db.get_value("Sales Order", so_name, "po_no") or "").strip()

	items = frappe.get_all(
		"Sales Order Item",
		filters={"parent": so_name},
		fields=[
			"item_code",
			"item_name",
			"description",
			"custom_purchase_no",
			"custom_purchase_quality_name",
		],
		limit_page_length=200,
		ignore_permissions=True,
	)
	match = None
	if item:
		for it in items:
			if cstr(it.get("item_code")).strip() == item:
				match = it
				break
	if not match and items:
		match = items[0]
	match = match or {}

	article_no = cstr(match.get("custom_purchase_no") or match.get("item_code") or "").strip()
	article_name = cstr(
		match.get("custom_purchase_quality_name")
		or _strip_html(match.get("description") or "")
		or match.get("item_name")
		or ""
	).strip()

	return {
		"so_name": so_name,
		"article_no": article_no,
		"article_name": article_name,
		"tracking_no": po_no,
	}
