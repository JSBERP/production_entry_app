"""Bundle Stickers is istable — Frappe always denies direct get_list/select.

DocPerm / Custom DocPerm / has_permission hooks never run for child DocTypes;
has_permission() routes to has_child_permission(), which returns False unless
parent_doctype is passed. GSM + desk scripts still call get_list without a
parent → "Insufficient Permission for Bundle Stickers".

Patch has_child_permission so Operator / Supervisor / Co-ordinator (and other
desk shop-floor roles) are allowed.
"""

from __future__ import annotations

import frappe

_ALLOWED_ROLES = frozenset(
	{
		"System Manager",
		"Administrator",
		"Manufacturing User",
		"Manufacturing Manager",
		"Stock User",
		"Stock Manager",
		"Operator",
		"Supervisor",
		"Co-ordinator",
		"Coordinator",
		"Desk User",
		"All",
	}
)

_PATCHED = False


def bundle_stickers_has_permission(doc=None, ptype=None, user=None):
	"""hooks.has_permission entry (only used when a parent doc is in play)."""
	user = user or frappe.session.user
	if not user or user == "Guest":
		return False
	if user == "Administrator":
		return True
	roles = set(frappe.get_roles(user) or [])
	return bool(roles & _ALLOWED_ROLES)


def _user_allowed(user=None) -> bool:
	user = user or frappe.session.user
	if not user or user == "Guest":
		return False
	if user == "Administrator":
		return True
	return bool(set(frappe.get_roles(user) or []) & _ALLOWED_ROLES)


def ensure_bundle_stickers_perm_patch():
	"""before_request: allow Bundle Stickers child access for shop-floor roles."""
	global _PATCHED
	if _PATCHED:
		return
	try:
		import frappe.permissions as perm_mod
	except Exception:
		return

	orig = perm_mod.has_child_permission

	def has_child_permission(
		child_doctype,
		ptype="read",
		doc=None,
		user=None,
		parent_doctype=None,
		*,
		debug=False,
		print_logs=True,
	):
		if str(child_doctype or "") == "Bundle Stickers" and _user_allowed(user):
			return True
		return orig(
			child_doctype,
			ptype,
			doc,
			user,
			parent_doctype,
			debug=debug,
			print_logs=print_logs,
		)

	perm_mod.has_child_permission = has_child_permission
	_PATCHED = True


# Apply as soon as the app is imported (workers + web).
try:
	ensure_bundle_stickers_perm_patch()
except Exception:
	pass
