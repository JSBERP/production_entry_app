# -*- coding: utf-8 -*-
"""Resync SPR wastage Client Script: no auto Recycle-to-Next; shaft-aware ensure on open."""
from production_entry.patches.sync_spr_core_wastage_client_scripts import execute as _sync


def execute():
	_sync()
