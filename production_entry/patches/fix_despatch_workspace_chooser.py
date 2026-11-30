# -*- coding: utf-8 -*-
"""Re-sync Despatch chooser: Home workspace first + Dispatch Team role access."""


def execute():
	from production_entry.patches.ensure_despatch_workspace import execute as _ensure

	_ensure()
