# -*- coding: utf-8 -*-
"""Ensure Despatch workspace + Desk icon (Desktop Icon / Workspace Sidebar)."""
import json

import frappe


WORKSPACE_NAME = "Despatch"

# No card links — Frappe injects "Custom Reports" after any card block.
_DESPATCH_LINKS = ()

# Marketing-style shortcut tiles (icons inside the workspace page).
# Safe now: Desk Despatch icon is a Workspace Link, not a Folder of children.
_DESPATCH_SHORTCUTS = (
	{
		"label": "Logistics Kanban",
		"type": "Page",
		"link_to": "logistics-kanban",
		"icon": "kanban",
		"doc_view": "",
	},
	{
		"label": "FG Stock Report",
		"type": "Report",
		"link_to": "FG Stock Report",
		"icon": "package",
		"doc_view": "",
	},
)

_DESPATCH_CONTENT = [
	{
		"id": "despatch_header",
		"type": "header",
		"data": {
			"text": '<span class="h4"><b>Despatch</b></span>',
			"col": 12,
		},
	},
	{
		"id": "sc_logistics_kanban",
		"type": "shortcut",
		"data": {
			"shortcut_name": "Logistics Kanban",
			"shortcut_type": "Page",
			"shortcut_url": "logistics-kanban",
			"label": "Logistics Kanban",
			"col": 4,
		},
	},
	{
		"id": "sc_fg_stock_report",
		"type": "shortcut",
		"data": {
			"shortcut_name": "FG Stock Report",
			"shortcut_type": "Report",
			"shortcut_url": "FG Stock Report",
			"label": "FG Stock Report",
			"col": 4,
		},
	},
]

# First Link must be the Workspace chooser — Desk desktop.js opens the first
# sidebar Link on icon click. Keep Home first so Despatch never jumps straight
# into Logistics Kanban.
_SIDEBAR_ITEMS = (
	{
		"type": "Link",
		"label": "Home",
		"link_type": "Workspace",
		"link_to": WORKSPACE_NAME,
		"child": 0,
		"collapsible": 1,
		"indent": 0,
	},
	{
		"type": "Link",
		"label": "Logistics Kanban",
		"link_type": "Page",
		"link_to": "logistics-kanban",
		"icon": "kanban",
		"child": 0,
		"collapsible": 1,
		"indent": 0,
	},
	{
		"type": "Link",
		"label": "FG Stock Report",
		"link_type": "Report",
		"link_to": "FG Stock Report",
		"icon": "stock",
		"child": 0,
		"collapsible": 1,
		"indent": 0,
	},
)

# Desk only shows a Workspace when the user has one of these roles (or Admin).
# Live despatch users use "Dispatch Team" — without it the Home link is dropped
# and the icon opens Logistics Kanban instead of the two-option chooser.
_DESPATCH_WORKSPACE_ROLES = (
	"Despatch Executive",
	"Dispatch Team",
	"Co-ordinator",
	"Planning Team",
	"System Manager",
)

_FG_STOCK_REPORT_ROLES = (
	"Despatch Executive",
	"Dispatch Team",
	"Stock User",
	"Accounts Manager",
	"Co-ordinator",
	"Supervisor",
	"System Manager",
)


def _sync_despatch_workspace_doc(ws):
	changed = False

	# No link cards — prevents Frappe from injecting Custom Reports
	if ws.links:
		ws.set("links", [])
		changed = True

	desired_sc = [(r["type"], r["link_to"], r["label"], r.get("icon") or "") for r in _DESPATCH_SHORTCUTS]
	current_sc = [
		(cstr(r.type), cstr(r.link_to), cstr(r.label), cstr(getattr(r, "icon", None)))
		for r in (ws.shortcuts or [])
	]
	if current_sc != desired_sc:
		ws.set("shortcuts", [])
		for row in _DESPATCH_SHORTCUTS:
			ws.append("shortcuts", row)
		changed = True

	new_content = list(_DESPATCH_CONTENT)
	try:
		content = json.loads(ws.content or "[]")
	except Exception:
		content = []
	if [b.get("id") for b in content if isinstance(b, dict)] != [b["id"] for b in new_content]:
		ws.content = json.dumps(new_content)
		changed = True

	if ws.icon != "truck":
		ws.icon = "truck"
		changed = True
	if ws.label != WORKSPACE_NAME:
		ws.label = WORKSPACE_NAME
		changed = True
	if ws.title != WORKSPACE_NAME:
		ws.title = WORKSPACE_NAME
		changed = True
	if not ws.public:
		ws.public = 1
		changed = True
	if ws.is_hidden:
		ws.is_hidden = 0
		changed = True
	if (ws.module or "") != "Production Planning":
		ws.module = "Production Planning"
		changed = True
	# Extra guard: hide auto Custom Documents / Custom Reports blocks
	if cint_safe(getattr(ws, "hide_custom", 0)) != 1:
		ws.hide_custom = 1
		changed = True

	if _sync_workspace_roles(ws):
		changed = True

	return changed


def _sync_workspace_roles(ws):
	"""Keep Despatch workspace public — empty roles so every Desk user with the
	icon can open the chooser. Role lists were filtering Home out for some users
	and Desk then jumped straight to Logistics Kanban.
	"""
	if not (ws.roles or []):
		return False
	ws.set("roles", [])
	return True


def cstr(v):
	return ("" if v is None else str(v)).strip()


def _ensure_fg_stock_report_roles():
	"""Despatch users must be able to open FG Stock Report from the chooser."""
	if not frappe.db.exists("Report", "FG Stock Report"):
		return
	doc = frappe.get_doc("Report", "FG Stock Report")
	existing = {cstr(r.role) for r in (doc.roles or [])}
	changed = False
	for role in _FG_STOCK_REPORT_ROLES:
		if not frappe.db.exists("Role", role):
			continue
		if role not in existing:
			doc.append("roles", {"role": role})
			changed = True
	if changed:
		doc.flags.ignore_permissions = True
		doc.save(ignore_permissions=True)


def _ensure_workspace_sidebar():
	"""Desk icons in newer Frappe link to Workspace Sidebar, not Workspace alone."""
	if not frappe.db.exists("DocType", "Workspace Sidebar"):
		return

	if not frappe.db.exists("Workspace Sidebar", WORKSPACE_NAME):
		sb = frappe.get_doc(
			{
				"doctype": "Workspace Sidebar",
				"name": WORKSPACE_NAME,
				"title": WORKSPACE_NAME,
				"header_icon": "truck",
				"module": "Production Planning",
				"standard": 0,
			}
		)
		sb.flags.ignore_links = True
		sb.insert(ignore_permissions=True)
	else:
		sb = frappe.get_doc("Workspace Sidebar", WORKSPACE_NAME)

	changed = False
	if (sb.title or "") != WORKSPACE_NAME:
		sb.title = WORKSPACE_NAME
		changed = True
	if (sb.header_icon or "") != "truck":
		sb.header_icon = "truck"
		changed = True
	if (sb.module or "") != "Production Planning":
		sb.module = "Production Planning"
		changed = True

	# Rebuild items in the required order. Desk opens the FIRST Link on icon click.
	desired = []
	for row in _SIDEBAR_ITEMS:
		desired.append((row["link_type"], row["link_to"], row["label"]))
	current = [
		(cstr(r.link_type), cstr(r.link_to), cstr(r.label))
		for r in (sb.items or [])
		if cstr(r.type) == "Link"
	]
	if current != desired:
		sb.set("items", [])
		for row in _SIDEBAR_ITEMS:
			sb.append("items", row)
		changed = True

	if changed:
		sb.flags.ignore_links = True
		sb.save(ignore_permissions=True)


KANBAN_SIDEBAR = "Logistics Kanban"
FG_SIDEBAR = "FG Stock Report"


def _ensure_child_sidebars():
	"""Tiny sidebars so Folder children can deep-link (Desk only routes Workspace Sidebar / External)."""
	specs = (
		(
			KANBAN_SIDEBAR,
			"kanban",
			{
				"type": "Link",
				"label": KANBAN_SIDEBAR,
				"link_type": "Page",
				"link_to": "logistics-kanban",
				"icon": "kanban",
				"child": 0,
				"collapsible": 1,
				"indent": 0,
			},
		),
		(
			FG_SIDEBAR,
			"stock",
			{
				"type": "Link",
				"label": FG_SIDEBAR,
				"link_type": "Report",
				"link_to": "FG Stock Report",
				"icon": "stock",
				"child": 0,
				"collapsible": 1,
				"indent": 0,
			},
		),
	)
	if not frappe.db.exists("DocType", "Workspace Sidebar"):
		return

	for title, icon, item in specs:
		if not frappe.db.exists("Workspace Sidebar", title):
			sb = frappe.get_doc(
				{
					"doctype": "Workspace Sidebar",
					"name": title,
					"title": title,
					"header_icon": icon,
					"module": "Production Planning",
					"standard": 0,
					"items": [item],
				}
			)
			sb.flags.ignore_links = True
			sb.insert(ignore_permissions=True)
		else:
			sb = frappe.get_doc("Workspace Sidebar", title)
			desired = [(item["link_type"], item["link_to"], item["label"])]
			current = [
				(cstr(r.link_type), cstr(r.link_to), cstr(r.label))
				for r in (sb.items or [])
				if cstr(r.type) == "Link"
			]
			changed = False
			if (sb.header_icon or "") != icon:
				sb.header_icon = icon
				changed = True
			if current != desired:
				sb.set("items", [])
				sb.append("items", item)
				changed = True
			if changed:
				sb.flags.ignore_links = True
				sb.save(ignore_permissions=True)


def _despatch_workspace_icon():
	"""Same pattern as Production: Link → Workspace Sidebar (opens workspace page, not Folder)."""
	return {
		"label": WORKSPACE_NAME,
		"bg_color": "gray",
		"link": None,
		"link_type": "Workspace Sidebar",
		"app": None,
		"icon_type": "Link",
		"parent_icon": None,
		"icon": "truck",
		"link_to": WORKSPACE_NAME,
		"idx": 0,
		"standard": 1,
		"logo_url": None,
		"hidden": 0,
		"name": WORKSPACE_NAME,
		"restrict_removal": 0,
		"icon_image": None,
	}


def _despatch_child_icons():
	"""Legacy folder children — kept only so we can hide/remove them from layouts."""
	return [
		{"label": KANBAN_SIDEBAR, "name": KANBAN_SIDEBAR},
		{"label": FG_SIDEBAR, "name": FG_SIDEBAR},
	]


def _upsert_desktop_icon(fields):
	label = fields["label"]
	if not frappe.db.exists("Desktop Icon", label):
		di = frappe.get_doc({"doctype": "Desktop Icon", **fields})
		di.flags.ignore_links = True
		di.insert(ignore_permissions=True)
		return
	di = frappe.get_doc("Desktop Icon", label)
	changed = False
	for key, val in fields.items():
		if key == "name":
			continue
		if getattr(di, key, None) != val:
			setattr(di, key, val)
			changed = True
	if changed:
		di.flags.ignore_links = True
		di.save(ignore_permissions=True)


def _ensure_desktop_icon():
	"""Despatch opens Workspace (Production-style cards) — NOT Folder letter-tile chooser."""
	if not frappe.db.exists("DocType", "Desktop Icon"):
		return

	_ensure_child_sidebars()

	_upsert_desktop_icon(
		{
			"label": WORKSPACE_NAME,
			"icon_type": "Link",
			"link_type": "Workspace Sidebar",
			"link_to": WORKSPACE_NAME,
			"parent_icon": None,
			"icon": "truck",
			"standard": 1,
			"hidden": 0,
			"bg_color": "gray",
		}
	)
	# Hide legacy folder children so Desk never shows L / F popup tiles
	for child in _despatch_child_icons():
		label = child["label"]
		if frappe.db.exists("Desktop Icon", label):
			_upsert_desktop_icon(
				{
					"label": label,
					"icon_type": "Link",
					"link_type": "Workspace Sidebar",
					"link_to": label,
					"parent_icon": None,
					"icon": "list" if label == KANBAN_SIDEBAR else "stock",
					"standard": 1,
					"hidden": 1,
					"bg_color": "gray",
				}
			)

	_inject_despatch_into_desktop_layouts()


def cint_safe(v):
	try:
		return int(v or 0)
	except Exception:
		return 0


def _inject_despatch_into_desktop_layouts():
	"""Force Despatch as a Workspace Link (like Production); strip Folder children."""
	if not frappe.db.exists("DocType", "Desktop Layout"):
		return

	workspace_icon = _despatch_workspace_icon()
	child_labels = {c["label"] for c in _despatch_child_icons()}

	for name in frappe.get_all("Desktop Layout", pluck="name"):
		doc = frappe.get_doc("Desktop Layout", name)
		try:
			layout = json.loads(doc.layout or "[]")
		except Exception:
			layout = []
		if not isinstance(layout, list):
			continue

		changed = False
		new_layout = []
		despatch_idx = None
		for item in layout:
			if not isinstance(item, dict):
				new_layout.append(item)
				continue
			label = item.get("label") or item.get("name")
			parent = item.get("parent_icon")
			# Drop folder children (L / F tiles)
			if label in child_labels or parent == WORKSPACE_NAME:
				changed = True
				continue
			if label == WORKSPACE_NAME:
				despatch_idx = len(new_layout)
				icon_item = dict(workspace_icon)
				icon_item["idx"] = item.get("idx", 0)
				new_layout.append(icon_item)
				changed = True
				continue
			new_layout.append(item)

		if despatch_idx is None:
			insert_at = 0
			for idx, item in enumerate(new_layout):
				if isinstance(item, dict) and item.get("label") in (
					"Planning",
					"Confirmed Order List",
					"Gate Entry",
					"Production",
				):
					insert_at = idx + 1
			new_layout.insert(insert_at, dict(workspace_icon))
			changed = True
		else:
			cur = new_layout[despatch_idx]
			# Convert any remaining Folder → Workspace Link
			if (
				cur.get("icon_type") == "Folder"
				or cur.get("link_type") != "Workspace Sidebar"
				or cstr(cur.get("link_to")) != WORKSPACE_NAME
			):
				new_layout[despatch_idx] = dict(workspace_icon)
				new_layout[despatch_idx]["idx"] = cur.get("idx", 0)
				changed = True

		if changed:
			doc.layout = json.dumps(new_layout)
			doc.save(ignore_permissions=True)


def execute():
	try:
		frappe.reload_doc("production_planning", "workspace", "despatch")
	except Exception:
		frappe.log_error(frappe.get_traceback(), "ensure_despatch_workspace: reload_doc")

	if not frappe.db.exists("Workspace", WORKSPACE_NAME):
		try:
			frappe.reload_doc("production_planning", "workspace", "despatch")
		except Exception:
			frappe.log_error(frappe.get_traceback(), "ensure_despatch_workspace: second reload")

	if not frappe.db.exists("Workspace", WORKSPACE_NAME):
		ws = frappe.get_doc(
			{
				"doctype": "Workspace",
				"name": WORKSPACE_NAME,
				"label": WORKSPACE_NAME,
				"title": WORKSPACE_NAME,
				"module": "Production Planning",
				"icon": "truck",
				"public": 1,
				"is_hidden": 0,
				"content": "[]",
			}
		)
		ws.flags.ignore_links = True
		ws.insert(ignore_permissions=True)

	if frappe.db.exists("Workspace", WORKSPACE_NAME):
		ws = frappe.get_doc("Workspace", WORKSPACE_NAME)
		if _sync_despatch_workspace_doc(ws):
			ws.flags.ignore_links = True
			ws.save(ignore_permissions=True)

	_ensure_workspace_sidebar()
	_ensure_desktop_icon()
	_ensure_fg_stock_report_roles()
	_ensure_logistics_kanban_page_roles()

	try:
		frappe.clear_cache()
	except Exception:
		pass


def _ensure_logistics_kanban_page_roles():
	if not frappe.db.exists("Page", "logistics-kanban"):
		return
	doc = frappe.get_doc("Page", "logistics-kanban")
	existing = {cstr(r.role) for r in (doc.roles or [])}
	wanted = (
		"Despatch Executive",
		"Dispatch Team",
		"System Manager",
		"Manufacturing Manager",
		"Manufacturing User",
		"Stock User",
		"Co-ordinator",
	)
	changed = False
	for role in wanted:
		if frappe.db.exists("Role", role) and role not in existing:
			doc.append("roles", {"role": role})
			changed = True
	if changed:
		doc.flags.ignore_permissions = True
		doc.save(ignore_permissions=True)
