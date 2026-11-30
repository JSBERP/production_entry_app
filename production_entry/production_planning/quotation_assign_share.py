"""When a Quotation is Assigned To someone, grant write share (not read-only).

Frappe's Assign To creates DocShare with write=0 by default, so assignees only
see Draft quotations as read-only. Upgrade Quotation shares to write=1.
"""

from __future__ import annotations

import frappe


def on_todo_after_insert(doc, method=None):
	_ensure_quotation_write_share(doc)


def on_todo_on_update(doc, method=None):
	# Re-assign / change allocated_to
	_ensure_quotation_write_share(doc)


def _ensure_quotation_write_share(doc) -> None:
	if not doc:
		return
	if (getattr(doc, "reference_type", None) or "") != "Quotation":
		return
	name = (getattr(doc, "reference_name", None) or "").strip()
	user = (getattr(doc, "allocated_to", None) or "").strip()
	if not name or not user:
		return
	if not frappe.db.exists("Quotation", name):
		return
	try:
		frappe.share.add(
			"Quotation",
			name,
			user,
			read=1,
			write=1,
			submit=0,
			share=0,
			flags={"ignore_share_permission": True},
		)
	except TypeError:
		# Older frappe.share.add signature without flags kw
		frappe.share.add("Quotation", name, user, read=1, write=1, submit=0, share=0)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "quotation_assign_share")
