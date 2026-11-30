# -*- coding: utf-8 -*-
"""Apply permanent runtime shields (assets map + Despatch Production-style UI)."""


def execute():
	from production_entry.production_planning.runtime_shields import apply_after_migrate_shields

	apply_after_migrate_shields()
