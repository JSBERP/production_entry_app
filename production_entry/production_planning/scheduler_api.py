"""Re-export the real scheduler API from the app-root ``production_planning`` package.

``production_entry.production_planning.scheduler_api`` is the import path used by hooks
and clients; the implementation lives in ``production_planning/scheduler_api.py`` next to
the ``production_entry`` package (same Frappe app root on ``sys.path``).
"""

from __future__ import annotations

import importlib
import sys

_impl = importlib.import_module("production_planning.scheduler_api")
sys.modules[__name__] = _impl
