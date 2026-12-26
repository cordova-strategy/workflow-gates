"""Fixture builders and fixed text for the routing-study subcommand's tests."""
from __future__ import annotations

import pytest
from transcript_analysis import pr_cost_ledger, review_rounds

from ._pr_cost_helpers import (
    _COLUMNS_AFTER_PRE_CAPTURE_SCOPE_HEADER,
    _PRE_CAPTURE_SCOPE_HEADER_LINE,
    _REPRICED_ROUND_MODEL,
    _ledger_pr_row,
    _priceable_round,
    _review_rounds_cell,
)
from ._routing_guard_helpers import _log_row

# The origin identity every study row carries.
_ORIGIN_HOST = "sentinel-host.example"
_ORIGIN_REPO = "sentinel-org/sentinel-repo"
_STUDY_MODEL = _REPRICED_ROUND_MODEL
# A capture time the scenario does not depend on.
_CAPTURED_AT = "2026-09-01T00:00:00Z"

_PROVENANCE_PREFIX = "# routing-study DO-NOT-PUBLISH"
# The next column addition appends this line to `_FROZEN_PR_COST_HEADER_LINES` in `_pr_cost_helpers.py`.
_CURRENT_PR_COST_HEADER_LINE = _PRE_CAPTURE_SCOPE_HEADER_LINE + _COLUMNS_AFTER_PRE_CAPTURE_SCOPE_HEADER
_RUN_FILE_HEADER_LINE = f"logged\t{_CURRENT_PR_COST_HEADER_LINE}"
_BELOW_FLOOR_PREFIX = "# size bucket below the floor: "
# The text every older-rule line carries, for picking those lines out of a run file.
_OLDER_RULE_LINE_MARKER = "PRs under an older review-round rule"
# The cells a run file writes empty, spelled out apart from the code that blanks them.
_RUN_FILE_BLANKED_CELLS = {"review_rounds_absence": "", "earliest_surviving_activity_at": "", "supersedes": ""}
# Filled values for the same three cells, as a ledger row carries them before a run file blanks them.
_RUN_FILE_FILLED_CELLS = {
    "review_rounds_absence": "pass-failed",
    "earliest_surviving_activity_at": "2026-07-01T00:00:00Z",
    "supersedes": "2026-08-01T00:00:00Z",
}

# docs/design-decisions/review-orchestrator-routing-gate.md § "Dogfood", the routing-study entry: "fewer than 20
# PRs of either arm".
_FLOOR = 20

# The same entry: "shares of 0.1%, 0.1% and 4.8% in look order". The level is one minus the share.
_LOOK_ERROR_SHARES = (0.001, 0.001, 0.048)
# The level at the first and second looks.
_EARLY_LOOK_LEVEL = 1 - _LOOK_ERROR_SHARES[0]
_FINAL_LOOK_LEVEL = 1 - _LOOK_ERROR_SHARES[2]

_BETTER = "better"
_WORSE = "worse"
_NO_DIFFERENCE = "no meaningful difference"
_BETTER_AND_NO_DIFFERENCE = "better and no meaningful difference"
_WORSE_AND_NO_DIFFERENCE = "worse and no meaningful difference"
_CANT_TELL = "can't tell"


def _provenance_line(*, revision: int = 2, host: str = _ORIGIN_HOST, repo: str = _ORIGIN_REPO) -> str:
    return f"{_PROVENANCE_PREFIX} revision={revision} origin={host}/{repo}"


def _older_rule_line(arm: str, counted_set: str, count: int) -> str:
    """`arm` is `on` or `off`, and `counted_set` is `comparable` or `eligible`."""
    return f"# {arm} arm {counted_set} {_OLDER_RULE_LINE_MARKER}: {count}"


def _run_file_name(machine_label: str, number: int) -> str:
    return f"run-{machine_label}-{number}.tsv"


def _local_rows_line(count: int | str) -> str:
    return f"# rows from this machine's accounts: {count}"


def _source_lines(local_row_count: int, *pool_row_counts: int) -> list[str]:
    """The run file's lines counting the `--pool` files and each source's rows, `pool_row_counts` in argument order."""
    return [
        f"# --pool files: {len(pool_row_counts)}",
        _local_rows_line(local_row_count),
        *(f"# rows from --pool file {number}: {count}" for number, count in enumerate(pool_row_counts, start=1)),
    ]


def _no_look_line(arms_subject: str) -> str:
    """`arms_subject` is `on arm`, `off arm` or `both arms`."""
    return f"routing-study: no look yet ({arms_subject} below the first look)"


def _rounds_cant_tell_line(look_name: str, arms_subject: str, next_look_name: str) -> str:
    """`arms_subject` is as `_no_look_line` takes it."""
    return f"routing-study: {look_name} look: rounds {_CANT_TELL} ({arms_subject} below the {next_look_name} look)"


def _definite_line(look_name: str, rounds_readout: str, cost_readout: str) -> str:
    return f"routing-study: {look_name} look: rounds {rounds_readout}; cost {cost_readout}"


def _pool_format_refusal(pool_arg: str) -> str:
    return (
        f"routing-study: --pool {pool_arg!r}: not this checkout's run-file format (study revision, origin or"
        " header differs) -- run every machine from a checkout of this repository with the same origin at the same"
        " commit, and run routing-study there again"
    )


def _pool_row_refusal(pool_arg: str) -> str:
    return f"routing-study: --pool {pool_arg!r}: not a routing-study row -- copy the file again"


def _duplicate_corpus_refusal(pool_arg: str) -> str:
    return (
        f"routing-study: --pool {pool_arg!r}: duplicate corpus -- a capture in it is also in another source: a --pool"
        " file passed twice, two runs' files from one machine, or a run's own file passed back; a ledger copied"
        " between machines; or a config dir synced between machines, whose fix is to leave that machine's file out"
    )


def _breakdown(input_tokens: int, *, usd_micros: int = 1, model: str = _STUDY_MODEL) -> dict:
    """A model_breakdown cell holding one standard-variant input leaf."""
    return {model: {"standard": {"input": {"tokens": input_tokens, "usd_micros": usd_micros}}}}


def _rounds_cell(code_review: int, ready_for_review: int = 0) -> dict:
    """A current-rule review_rounds cell of priceable pre-merge rounds."""
    return _review_rounds_cell({
        "code-review": [_priceable_round() for _ in range(code_review)],
        "ready-for-review": [_priceable_round() for _ in range(ready_for_review)],
    })


def _study_row(
    pr_number: int, *, machine: str, merged_at: str, lines: int, cell: dict | None, model_breakdown: dict | None,
    captured_at: str = _CAPTURED_AT, **overrides,
) -> dict:
    """A ledger row on the study's origin unless `overrides` names another. `lines` is the PR's additions, with no
    deletions."""
    return _ledger_pr_row(pr_number, machine=machine, cell=cell, **{
        "host": _ORIGIN_HOST, "repo": _ORIGIN_REPO, "merged_at": merged_at, "captured_at": captured_at,
        "additions": lines, "deletions": 0, "model_breakdown": model_breakdown, **overrides,
    })


def _kept_row(pr_number: int, *, machine: str = "zqm1", **overrides) -> dict:
    """A row every exclusion keeps unless an override changes it."""
    return _study_row(pr_number, **{
        "machine": machine, "merged_at": "2026-08-02T10:00:00Z", "lines": 10, "cell": _rounds_cell(2),
        "model_breakdown": _breakdown(1_000_000), **overrides,
    })


def _labelled_line(label: str, row: dict) -> str:
    """One run-file row line: the logged label, a tab and the ledger row."""
    return f"{label}\t{pr_cost_ledger._format_pr_cost_ledger_row(row)}"


def _pool_text(
    *row_lines: str, provenance: str | None = None, header: str = _RUN_FILE_HEADER_LINE,
    declared_rows: int | None = None,
) -> str:
    if declared_rows is None:
        declared_rows = sum(1 for line in row_lines if line.strip() and not line.startswith("#"))
    return "\n".join([provenance or _provenance_line(), header, *_source_lines(declared_rows), *row_lines]) + "\n"


def _record_percentile_levels(monkeypatch: pytest.MonkeyPatch) -> list[float | None]:
    """Spy on `review_rounds._resample_percentile`: the returned list gains each call's `level`, None when the caller
    passed none."""
    levels: list[float | None] = []
    real_percentile = review_rounds._resample_percentile

    def percentile_spy(sorted_values, level=None):
        levels.append(level)
        return real_percentile(sorted_values, level=level)

    monkeypatch.setattr(review_rounds, "_resample_percentile", percentile_spy)
    return levels


def _study_log_row(session_id: str, logged_at: str, *, routing: str | None) -> dict:
    """A session config-keys log row. A None routing value leaves its key out of the row."""
    keys = {"round_consult_round2_pilot": "false", "architect_fix_plan_pilot": "false"}
    if routing is not None:
        keys["review_orchestrator_routing"] = routing
    return _log_row(session_id, logged_at, keys=keys)
