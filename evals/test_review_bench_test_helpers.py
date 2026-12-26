from __future__ import annotations

import gc
import math
import time

import pytest
from review_bench_test_helpers import run_within


def test_a_call_inside_the_bound_returns_its_result_and_reenables_the_collector() -> None:
    assert run_within(lambda: "result", math.inf) == "result"
    assert gc.isenabled()


def spin_for_cpu_seconds(cpu_seconds: float) -> None:
    started = time.process_time()
    while time.process_time() - started < cpu_seconds:
        pass


def test_a_call_over_the_bound_fails_and_reenables_the_collector() -> None:
    with pytest.raises(AssertionError):
        run_within(lambda: spin_for_cpu_seconds(0.02), 0.01)
    assert gc.isenabled()


def test_the_collector_is_off_while_the_work_runs() -> None:
    assert run_within(gc.isenabled, math.inf) is False


def test_time_spent_sleeping_does_not_count_against_the_bound() -> None:
    run_within(lambda: time.sleep(0.2), 0.1)
