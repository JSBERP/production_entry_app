# -*- coding: utf-8 -*-
"""Website / login / desk branding for Jayashree Spun Bond.

Login CSS/JS are pinned in Website Settings.head_html (DB) so branding
survives Redis hook-cache staleness and container restarts. App hooks
remain as a second path.
"""

from __future__ import annotations

# Horizontal banner — login first image + splash after Continue
JSB_LOGIN_LOGO = "/files/JSb.jpg59172c.jpeg"

# Circular seal — Desk title bar / navbar / sidebar brand mark
JSB_DESK_LOGO = "/assets/production_entry/images/jsb_secondary_logo.png"

# Bump when login CSS/JS change so browsers fetch fresh assets.
LOGIN_ASSET_VERSION = "20261124login1"

_HEAD_MARK_START = "<!-- jsb-login-branding:start -->"
_HEAD_MARK_END = "<!-- jsb-login-branding:end -->"


def _login_head_snippet():
	css = f"/assets/production_entry/css/jsb_login.css?v={LOGIN_ASSET_VERSION}"
	js = f"/assets/production_entry/js/jsb_login.js?v={LOGIN_ASSET_VERSION}"
	return (
		f"{_HEAD_MARK_START}\n"
		f'<link rel="stylesheet" href="{css}">\n'
		f'<script defer src="{js}"></script>\n'
		f"{_HEAD_MARK_END}"
	)


def _merge_head_html(existing: str | None) -> str:
	existing = (existing or "").strip()
	snippet = _login_head_snippet()
	if _HEAD_MARK_START in existing and _HEAD_MARK_END in existing:
		before = existing.split(_HEAD_MARK_START, 1)[0].rstrip()
		after = existing.split(_HEAD_MARK_END, 1)[1].lstrip()
		parts = [p for p in (before, snippet, after) if p]
		return "\n".join(parts).strip() + "\n"
	if "jsb_login.css" in existing or "jsb_login.js" in existing:
		# Older ad-hoc inject without markers — replace wholesale with marked block.
		return snippet + "\n"
	if existing:
		return existing.rstrip() + "\n" + snippet + "\n"
	return snippet + "\n"


def update_website_context(context):
	"""Force branded logo into website/login/splash context."""
	try:
		context["logo"] = JSB_LOGIN_LOGO
		context["splash_image"] = JSB_LOGIN_LOGO
		context["app_logo"] = JSB_LOGIN_LOGO
	except Exception:
		pass


def _sync_login_assets():
	"""Copy public login assets into sites/assets (shared frontend volume)."""
	from pathlib import Path
	import shutil

	import frappe

	app_pub = Path(frappe.get_app_path("production_entry")) / "public"
	sites_assets = Path(frappe.utils.get_bench_path()) / "sites" / "assets" / "production_entry"
	pairs = [
		(app_pub / "js" / "jsb_login.js", sites_assets / "js" / "jsb_login.js"),
		(app_pub / "css" / "jsb_login.css", sites_assets / "css" / "jsb_login.css"),
	]
	for src, dst in pairs:
		try:
			if not src.is_file():
				continue
			dst.parent.mkdir(parents=True, exist_ok=True)
			# Skip if same inode / already linked to src
			try:
				if dst.exists() and src.samefile(dst):
					continue
			except Exception:
				pass
			shutil.copy2(src, dst)
		except Exception:
			frappe.log_error(frappe.get_traceback(), "ensure_login_branding: sync assets")


def ensure_login_branding():
	"""Persist login splash + Desk logo + head_html asset includes (safe to re-run)."""
	import frappe

	login_logo = JSB_LOGIN_LOGO
	desk_logo = JSB_DESK_LOGO

	_sync_login_assets()

	try:
		if frappe.db.exists("DocType", "Website Settings"):
			ws = frappe.get_single("Website Settings")
			changed = False
			# Desk uses Website Settings.app_logo via get_app_logo()
			if hasattr(ws, "app_logo") and ws.app_logo != desk_logo:
				ws.app_logo = desk_logo
				changed = True
			if hasattr(ws, "splash_image") and ws.splash_image != login_logo:
				ws.splash_image = login_logo
				changed = True
			if hasattr(ws, "banner_image") and ws.banner_image != login_logo:
				ws.banner_image = login_logo
				changed = True
			if hasattr(ws, "favicon") and ws.favicon != desk_logo:
				ws.favicon = desk_logo
				changed = True
			# Broken default from earlier deploys
			if hasattr(ws, "brand_html"):
				wanted = f'<img src="{desk_logo}" alt="Jayashree Spun Bond">'
				if not ws.brand_html or "undefined" in (ws.brand_html or ""):
					ws.brand_html = wanted
					changed = True
			# Permanent login CSS/JS via DB — survives stale Redis hook cache
			if hasattr(ws, "head_html"):
				merged = _merge_head_html(ws.head_html)
				if (ws.head_html or "").strip() != merged.strip():
					ws.head_html = merged
					changed = True
			if changed:
				ws.flags.ignore_permissions = True
				ws.save(ignore_permissions=True)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "ensure_login_branding: Website Settings")

	try:
		if frappe.db.exists("DocType", "Navbar Settings"):
			ns = frappe.get_single("Navbar Settings")
			if hasattr(ns, "app_logo") and ns.app_logo != desk_logo:
				ns.app_logo = desk_logo
				ns.flags.ignore_permissions = True
				ns.save(ignore_permissions=True)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "ensure_login_branding: Navbar Settings")

	try:
		frappe.db.set_single_value("System Settings", "login_with_email_link", 0)
	except Exception:
		try:
			frappe.db.set_value("System Settings", "System Settings", "login_with_email_link", 0)
		except Exception:
			frappe.log_error(frappe.get_traceback(), "ensure_login_branding: System Settings")

	# Drop stale app-hooks cache that omitted web_include_* after hooks.py edits
	try:
		frappe.clear_cache()
	except Exception:
		pass
