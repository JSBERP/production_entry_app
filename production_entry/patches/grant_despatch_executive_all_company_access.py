# -*- coding: utf-8 -*-
"""Give Despatch Executive / Dispatch Team users access to every Company.

Inter-company Stock Entries set Transfer To Company (e.g. J Vasanth Exports).
Users restricted to one company get "Not permitted" when opening those docs.
Also ignore user permissions on the Transfer To Company link so destination
company does not block read when the primary Company is already allowed.
"""
from __future__ import annotations

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

DESPATCH_ROLES = (
	"Despatch Executive",
	"Dispatch Team",
)


def _despatch_users() -> list[str]:
	roles = [r for r in DESPATCH_ROLES if frappe.db.exists("Role", r)]
	if not roles:
		return []
	rows = frappe.db.sql(
		"""
		select distinct hr.parent
		from `tabHas Role` hr
		inner join `tabUser` u on u.name = hr.parent
		where hr.parenttype = 'User'
		  and hr.role in %(roles)s
		  and ifnull(u.enabled, 0) = 1
		  and u.name not in ('Administrator', 'Guest')
		""",
		{"roles": roles},
	)
	return [r[0] for r in rows]


def _all_companies() -> list[str]:
	return frappe.get_all("Company", pluck="name", order_by="name")


def _ensure_company_user_permission(user: str, company: str) -> bool:
	exists = frappe.db.exists(
		"User Permission",
		{"user": user, "allow": "Company", "for_value": company},
	)
	if exists:
		return False
	doc = frappe.get_doc(
		{
			"doctype": "User Permission",
			"user": user,
			"allow": "Company",
			"for_value": company,
			"apply_to_all_doctypes": 1,
		}
	)
	doc.insert(ignore_permissions=True)
	return True


def _ignore_transfer_to_company_user_permissions() -> None:
	"""Destination company must not enforce User Permissions on Stock Entry."""
	create_custom_fields(
		{
			"Stock Entry": [
				{
					"fieldname": "custom_transfer_to_company",
					"label": "Transfer To Company",
					"fieldtype": "Link",
					"options": "Company",
					"insert_after": "company",
					"read_only": 0,
					"ignore_user_permissions": 1,
				}
			]
		},
		ignore_validate=True,
		update=True,
	)
	name = frappe.db.get_value(
		"Custom Field",
		{"dt": "Stock Entry", "fieldname": "custom_transfer_to_company"},
		"name",
	)
	if name:
		frappe.db.set_value(
			"Custom Field",
			name,
			"ignore_user_permissions",
			1,
			update_modified=False,
		)


def execute():
	_ignore_transfer_to_company_user_permissions()

	companies = _all_companies()
	users = _despatch_users()
	created = 0
	for user in users:
		for company in companies:
			if _ensure_company_user_permission(user, company):
				created += 1

	frappe.db.commit()

	# Clear cached user permissions so desk picks up new access immediately.
	try:
		frappe.clear_cache()
	except Exception:
		pass
	for user in users:
		try:
			frappe.cache().hdel("user_permissions", user)
		except Exception:
			pass

	frappe.logger("production_entry").info(
		f"grant_despatch_executive_all_company_access: "
		f"users={len(users)} companies={len(companies)} created={created}"
	)
