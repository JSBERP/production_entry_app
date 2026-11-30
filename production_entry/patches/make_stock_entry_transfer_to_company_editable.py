# -*- coding: utf-8 -*-
import frappe


def execute():
	"""Manual Stock Entry: Transfer To Company editable; ignore User Permissions on destination company."""
	for fieldname in ("custom_transfer_to_company",):
		name = frappe.db.get_value(
			"Custom Field",
			{"dt": "Stock Entry", "fieldname": fieldname},
			"name",
		)
		if name:
			frappe.db.set_value("Custom Field", name, "read_only", 0, update_modified=False)
			frappe.db.set_value(
				"Custom Field",
				name,
				"ignore_user_permissions",
				1,
				update_modified=False,
			)
	frappe.db.commit()
