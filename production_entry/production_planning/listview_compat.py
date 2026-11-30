# -*- coding: utf-8 -*-
"""Defensive wrapper for frappe.desk.listview.get_list_settings.

Some desk navigations call the method with empty args (no doctype), which
raises TypeError on Frappe 16 typed whitelist. Accept missing doctype safely.
"""

from __future__ import annotations

import frappe


@frappe.whitelist()
def get_list_settings(doctype: str | None = None):
	doctype = (doctype or frappe.form_dict.get("doctype") or "").strip()
	if not doctype:
		return {}
	try:
		return frappe.get_cached_doc("List View Settings", doctype)
	except frappe.DoesNotExistError:
		frappe.clear_messages()
		return {}
