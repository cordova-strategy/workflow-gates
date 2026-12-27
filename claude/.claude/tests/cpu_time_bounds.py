"""The CPU-time bound that regression tests for in-process work share."""
from __future__ import annotations

import gc
import time
from collections.abc import Callable


def run_within[Result](work: Callable[[], Result], max_seconds: float) -> Result:
    # Measure CPU time, which leaves out time spent waiting for a core. Keep
    # collection out of the timed region because the CPU time of a full
    # collection can use up much of the bound.
    gc.collect()
    collector_was_enabled = gc.isenabled()
    gc.disable()
    try:
        started = time.process_time()
        result = work()
        elapsed = time.process_time() - started
    finally:
        if collector_was_enabled:
            gc.enable()
    assert elapsed < max_seconds, f"took {elapsed:.3f}s of CPU time, bound {max_seconds}s"
    return result
