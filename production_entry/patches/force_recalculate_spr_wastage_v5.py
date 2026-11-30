# -*- coding: utf-8 -*-
"""v5: no-op placeholder so patches.txt migrate does not ModuleNotFoundError.

v3/v4 already ran wastage/recycle force-recalculate. Keep this patch registered
for sites that already have patches.txt pointing at v5.
"""
from __future__ import annotations


def execute():
	# Intentionally empty — prior patches completed the backfill.
	return
