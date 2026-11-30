from . import __version__ as app_version

app_name = "production_entry"
app_title = "Production Planning"
app_publisher = "Your Company"
app_description = "Production Planning and Queuing System for Manufacturing Units"
app_icon = "octicon octicon-file-directory"
app_color = "grey"
app_email = "info@yourcompany.com"
app_license = "MIT"

# Includes in <head>
# ------------------

# Scheduler board / Color Chart Vue (production_scheduler POC merged here)
app_include_css = [
	"/assets/production_entry/css/scheduler.css",
	"/assets/production_entry/css/planning_order_tables.css",
	"/assets/production_entry/css/planning_sheet_grid.css",
	"/assets/production_entry/css/production_learning.css",
	"/assets/production_entry/css/logistics_transfer_dialog.css?v=20261112despatch1",
	"/assets/production_entry/css/jsb_desk.css?v=20261121desk1",
]
app_include_js = [
	# Unique name — never share scheduler.bundle.js with production_scheduler (that clash
	# blanked GSM / Logistics whenever the other app rebuilt last).
	"production_entry.bundle.js",
	# Must load AFTER production_entry.bundle.js — the bundle inlines an older custom_print_sticker.js.
	# This file overrides generate_sticker_flow / label-template print (DESIGN CODE & NAME, etc.).
	# v20261102-raha-export — Raha / PP Fabric export label (P.O, HS, MTR, MADE IN INDIA).
	"/assets/production_entry/js/custom_print_sticker.js?v=20261128bundle3",
	"/assets/production_entry/js/spr_label.js?v=20261114bundlealign1",
	# Unique filename — capture-phase Production Label binder for lamination GSM.
	"/assets/production_entry/js/spr_lam_label_btn_v4b.js?v=20261114bundlealign1",
	# Re-assert sticker override after webpack/GSM re-imports the old bundled sticker.
	"/assets/production_entry/js/pe_force_jwt_label.js?v=20261128bundle3",
	# Bundle label: lock generate_bundle_sticker_flow against webpack inlined old printer.
	"/assets/production_entry/js/pe_bundle_label_fix.js?v=20261128bundle3",
	# Clubbing Sheet is a site Custom DocType — load once via desk include only
	# (doctype_js alone is unreliable on Frappe Cloud; dual load double-fires handlers).
	# Cache-bust when Clubbing toolbar/buttons change (Re-club / Release Lines).
	"/assets/production_entry/js/clubbing_sheet_form_v16b.js?v=20261122reclub6",
	# Shared roll print dialog — needed on Logistics Kanban + Stock Entry (not only Delivery Note).
	"/assets/production_entry/js/despatch_rolls_dialog.js",
	# Editable View Patty Wastage (overrides bundled Y0 opener).
	"/assets/production_entry/js/gsm_patty_wastage_override.js?v=20261127shaft3",
	"/assets/production_entry/js/jsb_desk.js?v=20261121desk1",
	# Reclaim ProductionTableController if production_scheduler.bundle overwrote it.
	"/assets/production_entry/js/pt_controller_guard.js?v=20261112pt1",
	# Logistics Kanban transfer scan beeps (duplicate / wrong roll) — after Vue bundle.
	"/assets/production_entry/js/logistics_kanban_scan_audio.js?v=20261128seenfix1",
	# Live proper-case while typing (whitelist masters/names only — not SPR/Stock Entry).
	"/assets/production_entry/js/pe_live_proper_case.js?v=20261130proper4",
	# Trail Order Raw Material picker (overrides bundled spr_trial_smart_bom.js).
	"/assets/production_entry/js/spr_trial_smart_bom.js?v=20261123rmopt1",
	"/assets/production_entry/js/spr_trial_order_dialog.js?v=20261126nomodule2",
]

# Desk / app switcher brand mark (fallback when Website/Navbar logo unset)
app_logo_url = "/assets/production_entry/images/jsb_secondary_logo.png"

# include js, css files in header of web template (login branding)
# Cache-bust when login layout hardens so browsers do not keep the old one-shot JS.
web_include_css = ["/assets/production_entry/css/jsb_login.css?v=20261124login1"]
web_include_js = ["/assets/production_entry/js/jsb_login.js?v=20261124login1"]

# Force branded logo into website/login context
update_website_context = ["production_entry.login_brand.update_website_context"]

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "production_entry/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
page_js = {
	"logistics-kanban": [
		"public/js/despatch_rolls_dialog.js",
		"public/js/logistics_kanban_scan_audio.js",
	]
}

# include js in doctype views
doctype_js = {
    "Planning sheet": [
        "public/js/child_grid_columns.js",
        "public/js/planning_sheet_process_grid.js",
        "public/js/production_entry.js",
        "public/js/planning_sheet_custom.js",
        "public/js/planning_sheet_stock_check_v3.js",
    ],
    "Work Order": [
        "public/js/work_order_rm_uom.js",
        "public/js/work_order_start_production_v2.js",
    ],
    "Production Plan": "public/js/production_plan_rm_uom.js",
    "Shaft Production Run": [
        "public/js/child_grid_columns.js",
        "public/js/spr_trial_smart_bom.js",
        "public/js/spr_transfer_dialog.js",
        "public/js/custom_print_sticker.js",
        "public/js/spr_roll_label_print.js",
        "public/js/spr_label.js",
        "public/js/spr_patty_stock.js",
        "public/js/spr_quality_check.js",
        "public/js/spr_mixing_sheet.js",
        "public/js/shaft_production_run.js",
        "public/js/spr_lam_label_btn_v4b.js",
    ],
    "Roll Production Entry": "public/js/roll_production_entry.js",
    "Transfer Approval": "public/js/transfer_approval_form.js",
    "Despatch Approval": "public/js/despatch_approval_form.js",
    "Stock Entry": [
        "public/js/despatch_rolls_dialog.js",
        "public/js/stock_entry_transfer.js",
    ],
    "Delivery Note": [
        "public/js/despatch_rolls_dialog.js",
        "public/js/delivery_note_despatch.js",
    ],
    "Production Board Access": "public/js/production_board_access.js",
    # Clubbing Sheet JS is loaded once via app_include_js (avoid double-register).
    "Sales Order": "public/js/sales_order_planning.js",
}
doctype_list_js = {
	"Transfer Approval": "public/js/transfer_approval_list.js",
	"Shift Breakdown": "public/js/shift_breakdown_list.js",
}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
#	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Installation
# ------------

# before_install = "production_entry.install.before_install"
# Install/migrate hooks MUST live in install.py — not setup.py (setuptools build file at app root).
after_install = "production_entry.install.after_install"
after_migrate = ["production_entry.install.after_migrate"]

# Desk Notifications
# -------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "production_entry.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Gate Production Planning Pages by Production Board Access (sidebar + route).
# Bundle Stickers is istable — Frappe denies direct read/select without a parent
# form, which breaks GSM Production Label for Operator/Supervisor/Co-ordinator.
has_permission = {
	"Page": "production_entry.production_planning.board_access.page_has_permission",
	"Bundle Stickers": "production_entry.production_planning.bundle_stickers_permission.bundle_stickers_has_permission",
}

# Ensure has_child_permission patch is applied on every web request.
before_request = [
	"production_entry.production_planning.bundle_stickers_permission.ensure_bundle_stickers_perm_patch",
	# Cheap: remap assets.json if another app stole a shared bundle key (throttled inside).
	"production_entry.production_planning.runtime_shields.ensure_assets_shield_before_request",
]

# Strip ungranted boards from desk boot (search / Pages sidebar).
# Do not also hook boot_session — Frappe runs both, and the same function twice
# doubles Production Board Access work on every Operator login.
extend_bootinfo = "production_entry.production_planning.board_access.extend_bootinfo"

# DocType Class
# ---------------
# Override standard doctype classes

override_doctype_class = {
	"Stock Entry": "production_entry.stock_entry_override.SPRStockEntryOverride",
	"Work Order": "production_entry.work_order_override.SPRWorkOrderOverride",
	"Sales Order": "production_entry.production_planning.sales_order_quotation_limit.JSBSalesOrder",
}

# Document Events
# ---------------
# Hook on document methods and events

# Proper-case: live typing (JS) + draft validate whitelist (text_case_validation).
_PE_TITLE_CASE = "production_entry.production_planning.text_case_validation.apply_title_case_to_doc"

_DESIGN_MASTER_HOOKS = {
    "before_save": "production_entry.production_planning.design_verification.design_master_hooks.run_design_verification",
    "on_update": "production_entry.production_planning.design_verification.design_master_hooks.run_design_verification",
    "validate": _PE_TITLE_CASE,
}

doc_events = {
    "Customer": {"validate": _PE_TITLE_CASE},
    "Supplier": {"validate": _PE_TITLE_CASE},
    "Address": {"validate": _PE_TITLE_CASE},
    "Contact": {"validate": _PE_TITLE_CASE},
    "Item": {"validate": _PE_TITLE_CASE},
    "Quality Master": {"validate": _PE_TITLE_CASE},
    "Colour Master": {"validate": _PE_TITLE_CASE},
    "Batch": {"validate": _PE_TITLE_CASE},
    "Clubbing Sheet": {
        "validate": _PE_TITLE_CASE,
        "before_save": "production_entry.production_planning.clubbing_sheet_hooks.clubbing_sheet_before_save",
        "on_update": "production_entry.production_planning.clubbing_sheet_hooks.clubbing_sheet_on_update",
        "before_submit": "production_entry.production_planning.clubbing_sheet_hooks.clubbing_sheet_before_submit",
        "on_cancel": "production_entry.production_planning.clubbing_sheet_hooks.clubbing_sheet_on_cancel",
        "on_trash": "production_entry.production_planning.clubbing_sheet_hooks.clubbing_sheet_on_trash",
    },
    "Quotation": {"validate": _PE_TITLE_CASE},
    "Sales Invoice": {"validate": _PE_TITLE_CASE},
    "Delivery Note": {
        "validate": _PE_TITLE_CASE,
        "before_submit": "production_entry.production_planning.width_item_guard.delivery_note_before_submit",
    },
    "Purchase Receipt": {"validate": _PE_TITLE_CASE},
    "Purchase Invoice": {"validate": _PE_TITLE_CASE},
    "Supplier Quotation": {"validate": _PE_TITLE_CASE},
    "Sales Order": {
        "validate": [
            _PE_TITLE_CASE,
            "production_entry.production_planning.sales_order_quotation_limit.sales_order_validate",
        ],
        "before_submit": "production_entry.production_planning.sales_order_quotation_limit.sales_order_before_submit",
        "on_submit": "production_entry.production_planning.scheduler_api.auto_create_planning_sheet",
    },
    "Planning sheet": {
        "before_validate": "production_entry.production_planning.scheduler_hooks.planning_sheet_before_validate",
        "validate": [
            _PE_TITLE_CASE,
            "production_entry.production_planning.scheduler_hooks.planning_sheet_validate_combined",
        ],
        "before_save": "production_entry.production_planning.scheduler_hooks.planning_sheet_allocate_unit",
        "on_update": "production_entry.production_planning.scheduler_hooks.planning_sheet_on_update",
        "on_submit": "production_entry.production_planning.scheduler_hooks.planning_sheet_update_queue",
        "before_cancel": "production_entry.production_planning.scheduler_hooks.planning_sheet_before_cancel",
    },
    "Production Plan": {
        "validate": [
            "production_entry.production_planning.sheet_size_field_sync.sync_production_plan_assembly_from_so",
            "production_entry.production_planning.scheduler_api.normalize_production_plan_multi_uom_rm_requirements",
        ],
        "before_save": "production_entry.production_planning.scheduler_api.normalize_production_plan_multi_uom_rm_requirements",
        "on_submit": "production_entry.production_planning.scheduler_api.on_production_plan_submitted",
    },
    "Work Order": {
        "before_validate": [
            "production_entry.production_planning.scheduler_api.sync_work_order_custom_production_plan",
            "production_entry.production_planning.scheduler_api.normalize_work_order_pending_status",
            "production_entry.production_planning.scheduler_api.normalize_work_order_multi_uom_rm_requirements",
        ],
        "validate": "production_entry.production_planning.scheduler_api.normalize_work_order_multi_uom_rm_requirements",
        "before_save": "production_entry.production_planning.scheduler_api.normalize_work_order_multi_uom_rm_requirements",
        "after_insert": "production_entry.production_planning.scheduler_api.persist_work_order_rm_stock_qty_after_save",
        "on_update": "production_entry.production_planning.scheduler_api.persist_work_order_rm_stock_qty_after_save",
    },
    "Shaft Production Run": {
        "before_validate": "production_entry.production_planning.scheduler_api.normalize_linked_work_orders_for_spr",
        "before_submit": [
            "production_entry.production_planning.scheduler_api.normalize_linked_work_orders_for_spr",
            # Patty Stock automation — must live in Python; RestrictedPython Server Scripts
            # cannot resolve sibling helper function names (find_recycle_table NameError).
            "production_entry.production_planning.spr_patty_stock_automation.run_patty_stock_automation",
        ],
    },
    "Stock Entry": {
        "before_submit": "production_entry.production_planning.transfer_logistics.stock_entry_validate_logistics_scan",
        "on_submit": "production_entry.production_planning.transfer_logistics.stock_entry_on_submit",
        "on_cancel": "production_entry.production_planning.transfer_logistics.stock_entry_on_cancel",
        "on_trash": "production_entry.production_planning.transfer_logistics.stock_entry_on_trash",
    },
    "Transfer Approval": {
        "on_trash": "production_entry.production_planning.transfer_logistics.transfer_approval_on_trash",
    },
    "Design Master": _DESIGN_MASTER_HOOKS,
    "DESIGN MASTER": _DESIGN_MASTER_HOOKS,
    "ToDo": {
        "after_insert": "production_entry.production_planning.quotation_assign_share.on_todo_after_insert",
        "on_update": "production_entry.production_planning.quotation_assign_share.on_todo_on_update",
    },
}

# Scheduled Tasks
# ---------------

scheduler_events = {
    "daily": [
        "production_entry.production_planning.doctype.planning_sheet.planning_sheet.daily_capacity_reset",
        # Re-pin login head_html / logos if Website Settings was overwritten
        "production_entry.login_brand.ensure_login_branding",
    ],
    "hourly": [
        "production_entry.production_planning.doctype.planning_sheet.planning_sheet.update_production_queue",
        # Auto-heal submitted SPRs whose roll batches never posted FG SLE
        "production_entry.production_planning.doctype.shaft_production_run.shaft_production_run.spr_audit_and_heal_missing_fg_stock",
    ]
}

# Testing
# -------

# before_tests = "production_entry.install.before_tests"

# Overriding Methods
# ------------------------------
# Route legacy production_scheduler API names to the canonical implementation (255/108 BOM sync).
override_whitelisted_methods = {
	"production_scheduler.api.regenerate_planning_sheet": "production_entry.production_planning.scheduler_api.regenerate_planning_sheet",
	"production_scheduler.api.create_planning_sheet_from_so": "production_entry.production_planning.scheduler_api.create_planning_sheet_from_so",
	"production_scheduler.api.sync_bom_children_for_planning_sheet": "production_entry.production_planning.scheduler_api.sync_bom_children_for_planning_sheet",
	"production_scheduler.api.make_planning_sheet_from_sales_order": "production_entry.production_planning.scheduler_api.make_planning_sheet_from_sales_order",
	"production_scheduler.api.get_printing_order_table_data": "production_entry.production_planning.scheduler_api.get_printing_order_table_data",
	"production_scheduler.api.get_lamination_order_table_data": "production_entry.production_planning.scheduler_api.get_lamination_order_table_data",
	"production_scheduler.api.get_printed_bopp_film_table_data": "production_entry.production_planning.scheduler_api.get_printed_bopp_film_table_data",
	# Empty-args calls from desk list bootstrap (Item List etc.) — avoid TypeError on Frappe 16.
	"frappe.desk.listview.get_list_settings": "production_entry.production_planning.listview_compat.get_list_settings",
	# Form Builder sometimes POSTs getdoctype with {} when doctype is undefined.
	"frappe.desk.form.load.getdoctype": "production_entry.production_planning.form_load_compat.getdoctype",
}
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "production_entry.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]


# User Data Protection
# --------------------

user_data_fields = [
    {
        "doctype": "{doctype_1}",
        "filter_by": "{filter_by}",
        "redact_fields": ["{field_1}", "{field_2}"],
        "partial": 1,
    },
    {
        "doctype": "{doctype_2}",
        "filter_by": "{filter_by}",
        "partial": 1,
    },
    {
        "doctype": "{doctype_3}",
        "strict": False,
    },
    {
        "doctype": "{doctype_4}"
    }
]

# Assign To searches User by user_type. That field is permlevel 1, so non-managers
# get HTTP 404 ("Not found") from the standard query. This search does not touch it.
standard_queries = {
	"User": "production_entry.production_planning.assign_user_query.user_query",
}

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"production_entry.auth.validate"
# ]
