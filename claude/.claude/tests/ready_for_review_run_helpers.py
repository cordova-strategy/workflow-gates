"""Names and the by-path loader for ready-for-review-run.py, shared by its tests.

The values are spelled here rather than derived from the script, so renaming the script or its run directory fails a test.
"""
from __future__ import annotations

import importlib.util
import types

from helpers import SCRIPTS_DIR

RUN_SCRIPT_NAME = "ready-for-review-run.py"
RUN_SCRIPT_PATH = SCRIPTS_DIR / RUN_SCRIPT_NAME
# The form settings.json's allow entries and the skill text use.
RUN_SCRIPT_COMMAND = f"~/.claude/scripts/{RUN_SCRIPT_NAME}"
RUN_DIRECTORY = "ready-for-review-run-markers"


def load_run_script() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("ready_for_review_run", RUN_SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
