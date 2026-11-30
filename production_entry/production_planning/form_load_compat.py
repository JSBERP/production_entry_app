# -*- coding: utf-8 -*-
"""Defensive wrapper for frappe.desk.form.load.getdoctype.

Form Builder / desk sometimes POSTs with empty args (doctype undefined → JSON {}).
Frappe 16 typed whitelist then raises:
  TypeError: getdoctype() missing 1 required positional argument: 'doctype'
Accept missing doctype safely (no-op) so Core Size Form Builder can recover.
"""

from __future__ import annotations

import frappe


@frappe.whitelist()
def getdoctype(doctype: str | None = None, with_parent: int | bool = False):
	doctype = (doctype or frappe.form_dict.get("doctype") or "").strip()
	if not doctype:
		# Match empty list-settings behavior: do not crash the desk.
		if frappe.response.docs is None:
			frappe.local.response = frappe._dict({"docs": []})
		return None

	from frappe.desk.form.load import getdoctype as _getdoctype

	return _getdoctype(doctype, with_parent=with_parent)
