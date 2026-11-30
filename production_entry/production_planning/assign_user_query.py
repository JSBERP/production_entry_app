"""User link search that Assign To can run without User Type field permission.

Frappe's Assign dialog filters User by ``user_type``. That field is permlevel 1,
so anyone who is not System Manager raises PermissionError. Desk then turns that
into HTTP 404 and shows "Not found". This query returns enabled System Users
with SQL so the field permission check is not involved.
"""

import frappe
from frappe.core.doctype.user.user import STANDARD_USERS


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def user_query(doctype, txt, searchfield, start, page_len, filters):
	del doctype, searchfield, filters
	txt = f"%{(txt or '').strip()}%"
	start = max(int(start or 0), 0)
	page_len = int(page_len or 0)
	if page_len <= 0:
		page_len = 20
	return frappe.db.sql(
		"""
		select name, full_name
		from `tabUser`
		where enabled = 1
		  and user_type = 'System User'
		  and name not in %(standard_users)s
		  and (
			name like %(txt)s
			or ifnull(full_name, '') like %(txt)s
			or ifnull(first_name, '') like %(txt)s
			or ifnull(last_name, '') like %(txt)s
		  )
		order by name asc
		limit %(start)s, %(page_len)s
		""",
		{
			"txt": txt,
			"start": start,
			"page_len": page_len,
			"standard_users": tuple(STANDARD_USERS),
		},
	)
