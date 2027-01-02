"""Test helpers shared by test_transcript_cache_efficiency.py and by test_transcript_cache_rebuild.py's
cross-instrument reconciliation test.
"""
from ._report_args_helpers import _scope_no_redact_extra_dirs_args as _cache_efficiency_args

__all__ = ["_cache_efficiency_args"]
