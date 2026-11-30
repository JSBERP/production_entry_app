# -*- coding: utf-8 -*-
"""Make Despatch a Desk Folder chooser (Logistics Kanban + FG Stock Report)."""


def execute():
	from production_entry.patches.ensure_despatch_workspace import execute as _ensure

	_ensure()
