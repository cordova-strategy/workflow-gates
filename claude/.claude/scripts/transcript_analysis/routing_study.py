"""The routing-study command: cmd_routing_study and its subparser registration.

It compares review rounds and whole-PR cost between PRs merged with review-orchestrator routing on and off, at looks
fixed in advance by per-arm PR counts. Stdout carries one fixed-text line with no digit. Every figure the run computes
goes to the owner-only run file the run publishes in `~/.local/state/routing-study/`, which also carries this machine's
ledger rows so another machine's run can pool them.
`docs/design-decisions/review-orchestrator-routing-gate.md` § "Dogfood" states the study's rule.

Imports its package dependencies by module (attribute access, not by name) -- see scope.py's own top-of-file comment
for why.
"""
from __future__ import annotations

import argparse
import bisect
import os
import random
import re
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from transcript_analysis import (
    corpus,
    gh_cli,
    input_checks,
    ledger_common,
    ledger_rounds,
    pr_cost_ledger,
    pricing,
    review_cost_by_size,
    review_rounds,
    routing_guard,
    scope,
    session_scan,
)

_COMMAND = "routing-study"

# Bump when the logged-label rules, which round rules the study keeps, the run file's layout or the cell values a row may
# hold change, so a --pool file written under other rules is refused.
_STUDY_REVISION = 3

# Every constant from here to _BOOTSTRAP_SEED is read when it is used, so a test can lower it.

# The engineer approved these three counts at 2026-12-05T08:57Z.
# The final count follows the sizing recipe in the routing-study entry of
# docs/design-decisions/review-orchestrator-routing-gate.md.
# The first count is the same formula at a margin of 1.5.
# The middle count was picked between the other two.
_LOOK_PRS_PER_ARM: tuple[int, ...] = (90, 180, 280)
# docs/design-decisions/review-orchestrator-routing-gate.md § "Dogfood", the routing-study entry: "shares of 0.1%,
# 0.1% and 4.8% in look order".
_LOOK_ERROR_SHARES: tuple[float, ...] = (0.001, 0.001, 0.048)
# The same entry: "fewer than 20 PRs of either arm".
_MIN_PRS_PER_BUCKET_AND_ARM = 20
# The same entry: "a margin of 1.25 for rounds".
_ROUNDS_MARGIN = 1.25
# The same entry: "1.10 for cost".
_COST_MARGIN = 1.10
# The same entry: "10,000 replicates and seed 0".
_BOOTSTRAP_REPLICATES = 10_000
_BOOTSTRAP_SEED = 0

_LOOK_NAMES: tuple[str, ...] = ("first", "second", "final")

_LABEL_KEYS: tuple[str, ...] = (routing_guard._ROUTING_KEY,)

_ARM_ON = routing_guard._STATE_ON
_ARM_OFF = routing_guard._STATE_OFF
_ARMS: tuple[str, ...] = (_ARM_ON, _ARM_OFF)
_LABEL_NONE = "none"
_LOGGED_LABELS: tuple[str, ...] = (_ARM_ON, _ARM_OFF, _LABEL_NONE)

_CODE_REVIEW_SKILL = "code-review"
_ROUNDS_MEASURE_SKILLS: tuple[str, ...] = (_CODE_REVIEW_SKILL, "ready-for-review")

_EXCLUDED_NO_CODE_REVIEW_ROUND = "no code-review round before merge"
_EXCLUDED_COST_SHORT = "model_breakdown cell empty or unpriceable, or a turn left out of it"
_EXCLUDED_NO_SIZE_BUCKET = "changed-line count in no size bucket"
_EXCLUDED_LABEL_NONE = "logged label none"
_STUDY_EXCLUSION_REASONS: tuple[str, ...] = (
    _EXCLUDED_NO_CODE_REVIEW_ROUND, _EXCLUDED_COST_SHORT, _EXCLUDED_NO_SIZE_BUCKET, _EXCLUDED_LABEL_NONE,
)
_BUCKET_BELOW_FLOOR = "size bucket below the floor"

_READOUT_BETTER = "better"
_READOUT_WORSE = "worse"
_READOUT_NO_DIFFERENCE = "no meaningful difference"
_READOUT_CANT_TELL = "can't tell"

_SHORT_ARM_SUBJECTS: dict[tuple[str, ...], str] = {
    (_ARM_ON,): "on arm",
    (_ARM_OFF,): "off arm",
    (_ARM_ON, _ARM_OFF): "both arms",
}

_EXIT_DEFINITE = 0
_EXIT_REFUSED = 2
_EXIT_NOT_DEFINITE = 3
_EXIT_FAILED = 4

# Each run's file goes in this folder under $HOME. Messages that name the folder use this literal, not the home path.
_STATE_FOLDER_LABEL = "~/.local/state/routing-study"
_STATE_FOLDER_PARTS: tuple[str, ...] = (".local", "state", "routing-study")
_RUN_FILE_TEMP_PREFIX = "routing-study-"
_RUN_FILE_SUFFIX = ".tsv"
# Each is finer here than in pr-cost-export's output (a time to the second against a date, an arbitrary key-shaped
# token against a closed code, a timestamp against a count), and the study reads none of them.
_RUN_FILE_BLANK_CELLS = {"earliest_surviving_activity_at": "", "review_rounds_absence": "", "supersedes": ""}

_HOME_REFUSAL = (
    f"{_COMMAND}: HOME is unset, empty or not an absolute path, so the run file's folder ({_STATE_FOLDER_LABEL}) has no"
    " place to sit"
)
_LEDGER_PATH_REFUSAL = (
    f"{_COMMAND}: {pr_cost_ledger._PR_COST_LEDGER_PATH_ENV_VAR} is refused -- rows recorded at that path are not read,"
    " because each account's rows must live in its own <config-dir>/pr-cost-ledger.tsv; unset it"
)
_ORIGIN_UNRESOLVED_MESSAGE = f"{_COMMAND}: the origin of the checkout holding this command could not be resolved"
_NO_ACCOUNT_OPTED_IN_MESSAGE = (
    f"{_COMMAND}: neither the active account nor a declared account is opted in (pr_cost_recording) -- see"
    " docs/pr-cost.md"
)
_CONFIG_READER_NOTICE = f"{_COMMAND}: {routing_guard._CONFIG_READER_NOTICE_TAIL}"
_POOL_FORMAT_REFUSAL = (
    "not this checkout's run-file format (study revision, origin or header differs) -- run every machine from a checkout"
    " of this repository with the same origin at the same commit, and run routing-study there again"
)
# The provenance line and the header line.
_POOL_PREAMBLE_LINE_COUNT = 2
_LOCAL_ROWS_LINE_PREFIX = "# rows from this machine's accounts: "
_POOL_ROW_REFUSAL = "not a routing-study row -- copy the file again"
_DUPLICATE_CORPUS_REFUSAL = (
    "duplicate corpus -- a capture in it is also in another source: a --pool file passed twice, two runs' files from"
    " one machine, or a run's own file passed back; a ledger copied between machines; or a config dir synced between"
    " machines, whose fix is to leave that machine's file out"
)
_UNEXPECTED_ERROR_MESSAGE = (
    f"{_COMMAND}: unexpected error; no traceback is printed because it can name a path"
)


class _StudyPr(NamedTuple):
    """One PR that `ledger_rounds.select_ledger_prs` kept, with the study's measures and its exclusion, if any."""

    number: int
    merged_at: str
    lines: int
    label: str
    rounds: int
    cost: float | None
    exclusion: str | None
    rule: int


class _LookRead(NamedTuple):
    """`arms_below_next` is in `_ARMS` order."""

    index: int | None
    sample: list[_StudyPr]
    arms_below_next: tuple[str, ...]


class _ArmFigures(NamedTuple):
    sample_count: int
    comparable_count: int
    mean_rounds: float | None
    mean_cost: float | None
    sample_count_by_bucket: tuple[int, ...]
    # Counted over the comparable PRs.
    older_rule_count: int


class _MeasureFigures(NamedTuple):
    """`ratio`, `lower` and `upper` are None when no bucket is kept."""

    ratio: float | None
    lower: float | None
    upper: float | None
    readout: str


class _LookFigures(NamedTuple):
    arms: dict[str, _ArmFigures]
    adjusted_off_mean_rounds: float | None
    adjusted_off_mean_cost: float | None
    below_floor_count: int
    rounds: _MeasureFigures
    cost: _MeasureFigures


class _PoolRefusal(Exception):

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class _EverySessionId:
    """Passed as `wanted_session_ids`, so the log reader keeps every session's rows."""

    def __contains__(self, _session_id: object) -> bool:
        return True


# --- logged label -------------------------------------------------------------


class _LogTimeline(NamedTuple):
    """One account's log rows in `logged_at` order, with `logged_ats` parallel to `rows` for bisecting."""

    logged_ats: list[float]
    rows: list[routing_guard._LogRow]


def _label_keys_row(row: routing_guard._LogRow) -> routing_guard._LogRow:
    return routing_guard._LogRow(row.logged_at, {key: row.keys[key] for key in _LABEL_KEYS if key in row.keys})


def _log_timeline(log: routing_guard._SessionConfigKeysLog) -> _LogTimeline:
    """No rows for a log that was not read. Rows tied on `logged_at` keep the log reader's order, because the sort is
    stable, so a bisect lands after the last of them."""
    if log.status is not routing_guard._LogStatus.READ:
        return _LogTimeline([], [])
    reader_order = [_label_keys_row(row) for session_rows in log.rows_by_session.values() for row in session_rows]
    rows = sorted(reader_order, key=lambda row: row.logged_at)
    return _LogTimeline([row.logged_at for row in rows], rows)


def _logged_label(merged_at: str, timeline: _LogTimeline) -> str:
    merged_ts = corpus._parse_ts(merged_at)
    if merged_ts is None:
        return _LABEL_NONE
    rows_at_or_before = bisect.bisect_right(timeline.logged_ats, merged_ts)
    if rows_at_or_before == 0:
        return _LABEL_NONE
    round_row = routing_guard._RoundRow(timeline.rows[rows_at_or_before - 1], None)
    routing_state = routing_guard._key_state_in_round_row(routing_guard._ROUTING_KEY, round_row).state
    return _LABEL_NONE if routing_state is None else routing_state


# --- accounts -----------------------------------------------------------------


def _account_log_notices(ordinal: int, log: routing_guard._SessionConfigKeysLog) -> list[str]:
    if log.status is not routing_guard._LogStatus.READ:
        return [f"{_COMMAND}: account-{ordinal}: no usable session config-keys log, so each of its PRs reads none"]
    if log.skipped_lines:
        return [f"{_COMMAND}: account-{ordinal}: some lines of the session config-keys log were skipped as invalid"]
    return []


def _ledger_file_missing(config_dir: Path) -> bool:
    """True only where the ledger reader would find no file, so every other fault stays the reader's to report. The
    ledger-path override is refused before any account is read, so this is the path the reader opens."""
    try:
        pr_cost_ledger._pr_cost_ledger_path(config_dir_override=config_dir).stat()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False


def _labelled_account_rows(account_root: Path, ordinal: int, host: str, repo: str) -> list[tuple[str, dict]]:
    config_dir = account_root.parent
    if _ledger_file_missing(config_dir):
        print(f"{_COMMAND}: account-{ordinal}: no pr-cost ledger file, so it adds no row", file=sys.stderr)
        return []
    ledger_rows = ledger_rounds._read_account_ledger_rows(account_root, ordinal, _COMMAND)
    log = routing_guard._read_session_config_keys_log(config_dir / routing_guard._LOG_FILE_NAME, _EverySessionId())
    for notice in _account_log_notices(ordinal, log):
        print(notice, file=sys.stderr)
    timeline = _log_timeline(log)
    return [
        (_logged_label(row["merged_at"], timeline), row)
        for row in ledger_rounds._current_rows_for_repo([ledger_rows], host, repo)
    ]


class _AccountRows(NamedTuple):
    ordinal: int
    config_dir: Path
    labelled_rows: list[tuple[str, dict]]


def _local_account_rows(account_roots: Sequence[Path], host: str, repo: str) -> list[_AccountRows]:
    """Each opted-in account's labelled rows, in sorted resolved-root order. A not-opted-in account is not read
    further."""
    ordinals = session_scan._redaction_ordinals(account_roots)
    root_by_resolved = {root.resolve(): root for root in account_roots}
    account_rows: list[_AccountRows] = []
    for resolved_root in sorted(ordinals):
        account_root, ordinal = root_by_resolved[resolved_root], ordinals[resolved_root]
        outcome = routing_guard._classify_capture_opt_in(account_root.parent, _CONFIG_READER_NOTICE)
        if outcome is routing_guard._OptInOutcome.NOT_OPTED_IN:
            continue
        if outcome is not routing_guard._OptInOutcome.OPTED_IN:
            input_checks.refuse(
                f"{_COMMAND}: account-{ordinal}: the pr_cost_recording opt-in could not be read ({outcome.value})",
                _EXIT_REFUSED,
            )
        account_rows.append(
            _AccountRows(ordinal, account_root.parent, _labelled_account_rows(account_root, ordinal, host, repo)),
        )
    if not account_rows:
        input_checks.refuse(_NO_ACCOUNT_OPTED_IN_MESSAGE, _EXIT_REFUSED)
    return account_rows


# --- --pool files -------------------------------------------------------------


def _provenance_line(host: str, repo: str) -> str:
    return f"# {_COMMAND} DO-NOT-PUBLISH revision={_STUDY_REVISION} origin={host}/{repo}"


def _run_file_header_line() -> str:
    return f"logged\t{pr_cost_ledger._PR_COST_LEDGER_HEADER_LINE}"


def _parse_pool_row(line: str, line_no: int) -> tuple[str, dict]:
    """A refusal names no line number, because one counts another machine's rows above it."""
    label, _, row_text = line.partition("\t")
    if label not in _LOGGED_LABELS:
        raise _PoolRefusal(_POOL_ROW_REFUSAL)
    try:
        return label, pr_cost_ledger._parse_pr_cost_ledger_row_cells(row_text.split("\t"), line_no)
    except pr_cost_ledger._PrCostLedgerParseError:
        pass
    raise _PoolRefusal(_POOL_ROW_REFUSAL)


def _parse_pool_bytes(data: bytes, provenance_line: str) -> list[tuple[str, dict]]:
    """Lines split on newlines alone and never stripped, because a row whose last cell is empty ends in a tab."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    if text is None:
        raise _PoolRefusal(_POOL_ROW_REFUSAL)
    lines = text.split("\n")
    if lines[:_POOL_PREAMBLE_LINE_COUNT] != [provenance_line, _run_file_header_line()]:
        raise _PoolRefusal(_POOL_FORMAT_REFUSAL)
    labelled_rows: list[tuple[str, dict]] = []
    for line_no, line in enumerate(lines[_POOL_PREAMBLE_LINE_COUNT:], start=_POOL_PREAMBLE_LINE_COUNT + 1):
        if line.startswith("#") or not line.strip():
            continue
        labelled_rows.append(_parse_pool_row(line, line_no))
    declared_counts = [line[len(_LOCAL_ROWS_LINE_PREFIX):] for line in lines if line.startswith(_LOCAL_ROWS_LINE_PREFIX)]
    if declared_counts != [str(len(labelled_rows))]:
        raise _PoolRefusal(_POOL_ROW_REFUSAL)
    return labelled_rows


def _read_pool_file(pool_arg: str, provenance_line: str) -> list[tuple[str, dict]]:
    """Runs no owner, mode or folder check, because a copy arrives with whatever the receiving machine gives it.
    Each refusal echoes only the operator's own argument."""
    try:
        data = Path(pool_arg).read_bytes()
    except (OSError, ValueError):
        data = None
    if data is None:
        input_checks.refuse(f"{_COMMAND}: --pool {pool_arg!r} could not be read", _EXIT_REFUSED)
    try:
        return _parse_pool_bytes(data, provenance_line)
    except _PoolRefusal as refusal:
        reason = refusal.reason
    input_checks.refuse(f"{_COMMAND}: --pool {pool_arg!r}: {reason}", _EXIT_REFUSED)


def _capture_key(row: Mapping) -> tuple[str, str, int, str, str]:
    return (row["host"], row["repo"], row["pr_number"], row["machine"], row["captured_at"])


def _first_duplicated_source(sources: Sequence[Sequence[tuple[str, dict]]]) -> int | None:
    seen: set[tuple[str, str, int, str, str]] = set()
    for source_index, source in enumerate(sources):
        source_keys = {_capture_key(row) for _, row in source}
        if source_keys & seen:
            return source_index
        seen |= source_keys
    return None


def _refuse_a_duplicate_corpus(
    local_rows: Sequence[tuple[str, dict]], pool_args: Sequence[str],
    pool_sources: Sequence[Sequence[tuple[str, dict]]],
) -> None:
    """The local accounts are one source, so a capture two of them share is no refusal: its PR drops as a PR with two
    cell rows. A run's own ledger cannot drop a copy, where a `--pool` file can be left out."""
    duplicated_index = _first_duplicated_source([local_rows, *pool_sources])
    if duplicated_index is None:
        return
    pool_arg = pool_args[duplicated_index - 1]
    input_checks.refuse(f"{_COMMAND}: --pool {pool_arg!r}: {_DUPLICATE_CORPUS_REFUSAL}", _EXIT_REFUSED)


# --- exclusions and measures --------------------------------------------------


def _model_breakdown_tokens(model_breakdown: Mapping) -> dict[str, dict[str, dict[str, int]]]:
    return {
        model: {
            variant: {token_class: leaf["tokens"] for token_class, leaf in classes.items()}
            for variant, classes in variants.items()
        }
        for model, variants in model_breakdown.items()
    }


def _repriced_cost(row: Mapping) -> float | None:
    """The row's tokens priced at this checkout's rate table, never its stored dollars, or None for an empty cell."""
    if not row["model_breakdown"]:
        return None
    return pricing._reprice_token_splits(_model_breakdown_tokens(row["model_breakdown"]))


def _study_exclusion(ledger_pr: ledger_rounds.LedgerPr, row: Mapping, cost: float | None, label: str) -> str | None:
    if not ledger_pr.rounds_by_skill.get(_CODE_REVIEW_SKILL):
        return _EXCLUDED_NO_CODE_REVIEW_ROUND
    if cost is None or row["unpriced_turns"] != 0 or row["invalid_usage_records"] != 0:
        return _EXCLUDED_COST_SHORT
    if review_cost_by_size._size_bucket_index(ledger_pr.lines) is None:
        return _EXCLUDED_NO_SIZE_BUCKET
    if label == _LABEL_NONE:
        return _EXCLUDED_LABEL_NONE
    return None


def _study_prs(
    sources: Sequence[Sequence[tuple[str, dict]]], host: str, repo: str,
) -> tuple[list[_StudyPr], dict[str, int]]:
    """Every row goes to the selection as its own group, because each source's rows are already current."""
    labelled_rows = [labelled_row for source in sources for labelled_row in source]
    ledger_read = ledger_rounds.select_ledger_prs([[row] for _, row in labelled_rows], host, repo)
    cell_row_by_pr = {
        row["pr_number"]: (label, row) for label, row in labelled_rows
        if row["host"] == host and row["repo"] == repo and row["review_rounds"] is not None
    }
    excluded = {**ledger_read.excluded, **dict.fromkeys(_STUDY_EXCLUSION_REASONS, 0)}
    prs: list[_StudyPr] = []
    for ledger_pr in ledger_read.prs:
        label, row = cell_row_by_pr[ledger_pr.number]
        cost = _repriced_cost(row)
        exclusion = _study_exclusion(ledger_pr, row, cost, label)
        if exclusion is not None:
            excluded[exclusion] += 1
        rounds = sum(len(ledger_pr.rounds_by_skill.get(skill, [])) for skill in _ROUNDS_MEASURE_SKILLS)
        prs.append(_StudyPr(
            ledger_pr.number, row["merged_at"], ledger_pr.lines, label, rounds, cost, exclusion, ledger_pr.rule,
        ))
    return prs, excluded


# --- looks --------------------------------------------------------------------


def _eligible_in_merge_order(prs: Sequence[_StudyPr]) -> list[_StudyPr]:
    """Merge times compare as times. An eligible PR's merge time always parses, because its label needed it to."""
    eligible = [pr for pr in prs if pr.exclusion is None]
    return sorted(eligible, key=lambda pr: (corpus._parse_ts(pr.merged_at), pr.number))


def _close_position(eligible: Sequence[_StudyPr], count: int) -> int | None:
    held = dict.fromkeys(_ARMS, 0)
    for position, pr in enumerate(eligible):
        held[pr.label] += 1
        if all(arm_count >= count for arm_count in held.values()):
            return position
    return None


def _read_look(prs: Sequence[_StudyPr], schedule: Sequence[int]) -> _LookRead:
    """The latest closed look and its sample. A look's sample is every eligible PR up to its close."""
    eligible = _eligible_in_merge_order(prs)
    closed_index: int | None = None
    sample: list[_StudyPr] = []
    for look_index, count in enumerate(schedule):
        position = _close_position(eligible, count)
        if position is None:
            break
        closed_index, sample = look_index, eligible[: position + 1]
    next_index = 0 if closed_index is None else closed_index + 1
    if next_index >= len(schedule):
        return _LookRead(closed_index, sample, ())
    eligible_by_arm = {arm: sum(1 for pr in eligible if pr.label == arm) for arm in _ARMS}
    arms_below = tuple(arm for arm in _ARMS if eligible_by_arm[arm] < schedule[next_index])
    return _LookRead(closed_index, sample, arms_below)


# --- a closed look's figures --------------------------------------------------


def _ratio(numerator: float, denominator: float) -> float:
    """A positive numerator over zero ranks above every finite ratio. Two zeros compare as equal."""
    if denominator == 0:
        return float("inf") if numerator > 0 else 1.0
    return numerator / denominator


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


# One kept bucket's (off-arm PRs, on-arm PRs), each ordered by PR number.
_BucketGroups = Sequence[tuple[Sequence[_StudyPr], Sequence[_StudyPr]]]


def _adjusted_ratio(groups: _BucketGroups, measure: Callable[[_StudyPr], float]) -> tuple[float, float, float]:
    """(ratio, on-arm mean, adjusted off-arm mean). The adjusted mean weights each bucket's off-arm mean by the on
    arm's PR count in that bucket."""
    on_count = sum(len(on_prs) for _, on_prs in groups)
    on_mean = sum(measure(pr) for _, on_prs in groups for pr in on_prs) / on_count
    adjusted_off_mean = sum(
        len(on_prs) * _mean([measure(pr) for pr in off_prs]) for off_prs, on_prs in groups
    ) / on_count
    return _ratio(on_mean, adjusted_off_mean), on_mean, adjusted_off_mean


def _rounds_of(pr: _StudyPr) -> float:
    return pr.rounds


def _cost_of(pr: _StudyPr) -> float:
    if pr.cost is None:
        raise ValueError("an eligible PR has a cost")
    return pr.cost


def _bootstrap_ratios(
    groups: _BucketGroups, *, replicates: int, level: float, rng: random.Random,
) -> tuple[tuple[float, float], tuple[float, float]]:
    """(rounds bounds, cost bounds). Each replicate resamples PRs within each arm-and-bucket group, drawing the groups
    in bucket order with the off arm first, and both measures come from the same draw."""
    rounds_ratios: list[float] = []
    cost_ratios: list[float] = []
    for _ in range(replicates):
        drawn = []
        for off_prs, on_prs in groups:
            drawn_off = rng.choices(off_prs, k=len(off_prs))
            drawn_on = rng.choices(on_prs, k=len(on_prs))
            drawn.append((drawn_off, drawn_on))
        rounds_ratios.append(_adjusted_ratio(drawn, _rounds_of)[0])
        cost_ratios.append(_adjusted_ratio(drawn, _cost_of)[0])
    rounds_ratios.sort()
    cost_ratios.sort()
    return (
        review_rounds._resample_percentile(rounds_ratios, level=level),
        review_rounds._resample_percentile(cost_ratios, level=level),
    )


def _readout(lower: float, upper: float, margin: float) -> str:
    better = upper < 1
    worse = lower > 1
    no_difference = lower >= 1 / margin and upper <= margin
    if no_difference and (better or worse):
        return f"{_READOUT_BETTER if better else _READOUT_WORSE} and {_READOUT_NO_DIFFERENCE}"
    if better:
        return _READOUT_BETTER
    if worse:
        return _READOUT_WORSE
    if no_difference:
        return _READOUT_NO_DIFFERENCE
    return _READOUT_CANT_TELL


def _older_rule_count(prs: Sequence[_StudyPr]) -> int:
    return sum(1 for pr in prs if pr.rule < review_rounds.REVIEW_ROUND_RULE)


def _arm_figures(
    arm: str, sample: Sequence[_StudyPr], bucket_of: Mapping[int, int | None], kept_buckets: set[int], bucket_count: int,
) -> _ArmFigures:
    arm_prs = [pr for pr in sample if pr.label == arm]
    comparable = [pr for pr in arm_prs if bucket_of[pr.number] in kept_buckets]
    return _ArmFigures(
        sample_count=len(arm_prs),
        comparable_count=len(comparable),
        mean_rounds=_mean([_rounds_of(pr) for pr in comparable]) if comparable else None,
        mean_cost=_mean([_cost_of(pr) for pr in comparable]) if comparable else None,
        sample_count_by_bucket=tuple(
            sum(1 for pr in arm_prs if bucket_of[pr.number] == bucket) for bucket in range(bucket_count)
        ),
        older_rule_count=_older_rule_count(comparable),
    )


def _analyze_look(sample: Sequence[_StudyPr], look_index: int) -> _LookFigures:
    bucket_count = len(review_cost_by_size._size_bucket_bounds())
    bucket_of = {pr.number: review_cost_by_size._size_bucket_index(pr.lines) for pr in sample}
    by_bucket_and_arm = {
        (bucket, arm): sorted(
            (pr for pr in sample if bucket_of[pr.number] == bucket and pr.label == arm), key=lambda pr: pr.number,
        )
        for bucket in range(bucket_count) for arm in _ARMS
    }
    kept_buckets = {
        bucket for bucket in range(bucket_count)
        if all(len(by_bucket_and_arm[(bucket, arm)]) >= _MIN_PRS_PER_BUCKET_AND_ARM for arm in _ARMS)
    }
    arms = {arm: _arm_figures(arm, sample, bucket_of, kept_buckets, bucket_count) for arm in _ARMS}
    below_floor_count = sum(1 for pr in sample if bucket_of[pr.number] not in kept_buckets)
    if not kept_buckets:
        no_ratio = _MeasureFigures(None, None, None, _READOUT_CANT_TELL)
        return _LookFigures(arms, None, None, below_floor_count, no_ratio, no_ratio)

    groups = [
        (by_bucket_and_arm[(bucket, _ARM_OFF)], by_bucket_and_arm[(bucket, _ARM_ON)]) for bucket in sorted(kept_buckets)
    ]
    rounds_ratio, _, adjusted_off_rounds = _adjusted_ratio(groups, _rounds_of)
    cost_ratio, _, adjusted_off_cost = _adjusted_ratio(groups, _cost_of)
    (rounds_lower, rounds_upper), (cost_lower, cost_upper) = _bootstrap_ratios(
        groups, replicates=_BOOTSTRAP_REPLICATES, level=1 - _LOOK_ERROR_SHARES[look_index],
        rng=random.Random(_BOOTSTRAP_SEED),
    )
    return _LookFigures(
        arms, adjusted_off_rounds, adjusted_off_cost, below_floor_count,
        _MeasureFigures(rounds_ratio, rounds_lower, rounds_upper, _readout(rounds_lower, rounds_upper, _ROUNDS_MARGIN)),
        _MeasureFigures(cost_ratio, cost_lower, cost_upper, _readout(cost_lower, cost_upper, _COST_MARGIN)),
    )


# --- output -------------------------------------------------------------------


def _short_arm_phrase(arms_below_next: tuple[str, ...], next_index: int) -> str:
    return f"{_SHORT_ARM_SUBJECTS[arms_below_next]} below the {_LOOK_NAMES[next_index]} look"


def _stdout_line(
    look_index: int | None, rounds_readout: str | None, cost_readout: str | None, arms_below_next: tuple[str, ...],
) -> tuple[str, int]:
    """A can't-tell rounds readout before the final look cannot stop the study."""
    if look_index is None:
        return f"{_COMMAND}: no look yet ({_short_arm_phrase(arms_below_next, 0)})", _EXIT_NOT_DEFINITE
    look_name = _LOOK_NAMES[look_index]
    if rounds_readout == _READOUT_CANT_TELL and look_index < len(_LOOK_NAMES) - 1:
        short = _short_arm_phrase(arms_below_next, look_index + 1)
        return f"{_COMMAND}: {look_name} look: rounds {_READOUT_CANT_TELL} ({short})", _EXIT_NOT_DEFINITE
    return f"{_COMMAND}: {look_name} look: rounds {rounds_readout}; cost {cost_readout}", _EXIT_DEFINITE


def _figure_text(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.4f}"


def _measure_line(measure_name: str, figures: _MeasureFigures) -> str:
    return (
        f"# {measure_name} ratio {_figure_text(figures.ratio)}, interval {_figure_text(figures.lower)}"
        f" to {_figure_text(figures.upper)}: {figures.readout}"
    )


def _older_rule_line(arm: str, counted_set: str, count: int) -> str:
    return f"# {arm} arm {counted_set} PRs under an older review-round rule: {count}"


def _look_figure_lines(look_index: int, figures: _LookFigures) -> list[str]:
    bucket_labels = [
        review_cost_by_size._bucket_label(lower, upper) for lower, upper in review_cost_by_size._size_bucket_bounds()
    ]
    lines = [f"# look read: {_LOOK_NAMES[look_index]}"]
    for arm in _ARMS:
        arm_figures = figures.arms[arm]
        bucket_counts = "; ".join(
            f"{label} {count}" for label, count in zip(bucket_labels, arm_figures.sample_count_by_bucket, strict=True)
        )
        lines.extend([
            f"# {arm} arm: sample PRs {arm_figures.sample_count}; comparable PRs {arm_figures.comparable_count};"
            f" mean rounds {_figure_text(arm_figures.mean_rounds)}; mean cost {_figure_text(arm_figures.mean_cost)}",
            f"# {arm} arm sample PRs per size bucket: {bucket_counts}",
            _older_rule_line(arm, "comparable", arm_figures.older_rule_count),
        ])
    lines.extend([
        f"# {_ARM_OFF} arm adjusted mean rounds {_figure_text(figures.adjusted_off_mean_rounds)};"
        f" adjusted mean cost {_figure_text(figures.adjusted_off_mean_cost)}",
        _measure_line("rounds", figures.rounds),
        _measure_line("cost", figures.cost),
    ])
    return lines


def _source_lines(sources: Sequence[Sequence[tuple[str, dict]]]) -> list[str]:
    """`sources` holds this machine's rows, then each --pool file's rows in argument order."""
    local_rows, *pool_sources = sources
    return [
        f"# --pool files: {len(pool_sources)}",
        f"{_LOCAL_ROWS_LINE_PREFIX}{len(local_rows)}",
        *(f"# rows from --pool file {number}: {len(source)}" for number, source in enumerate(pool_sources, start=1)),
    ]


def _run_file_text(
    provenance_line: str, sources: Sequence[Sequence[tuple[str, dict]]], prs: Sequence[_StudyPr],
    excluded: Mapping[str, int], look: _LookRead, figures: _LookFigures | None,
) -> str:
    """`sources` is as `_source_lines` takes it, and only its first source's rows are written."""
    eligible = _eligible_in_merge_order(prs)
    lines = [provenance_line, _run_file_header_line(), *_source_lines(sources)]
    lines.extend(f"# eligible PRs, {arm} arm: {sum(1 for pr in eligible if pr.label == arm)}" for arm in _ARMS)
    if look.index is not None and figures is not None:
        lines.extend(_look_figure_lines(look.index, figures))
    else:
        lines.extend(
            _older_rule_line(arm, "eligible", _older_rule_count([pr for pr in eligible if pr.label == arm]))
            for arm in _ARMS
        )
    lines.extend(f"# excluded, {reason}: {count}" for reason, count in excluded.items())
    if figures is not None:
        lines.append(f"# {_BUCKET_BELOW_FLOOR}: {figures.below_floor_count}")
    lines.extend(
        f"{label}\t{pr_cost_ledger._format_pr_cost_ledger_row({**row, **_RUN_FILE_BLANK_CELLS})}"
        for label, row in sources[0]
    )
    return "\n".join(lines) + "\n"


# --- the command --------------------------------------------------------------


def _state_folder() -> Path:
    """Read from HOME itself, because a relative value would put the folder under the working directory."""
    home = os.environ.get("HOME", "")
    if not home or not Path(home).is_absolute():
        input_checks.refuse(_HOME_REFUSAL, _EXIT_REFUSED)
    return Path(home).joinpath(*_STATE_FOLDER_PARTS)


def _next_run_file_name(machine_label: str, entry_names: Iterable[str]) -> str:
    run_file_pattern = re.compile(f"run-{re.escape(machine_label)}-([0-9]+){re.escape(_RUN_FILE_SUFFIX)}")
    numbers = [int(match.group(1)) for name in entry_names if (match := run_file_pattern.fullmatch(name))]
    return f"run-{machine_label}-{max(numbers, default=0) + 1}{_RUN_FILE_SUFFIX}"


def _run_file_publish_refusal(run_file_name: str) -> str:
    return (
        f"{_COMMAND}: could not publish {run_file_name} in {_STATE_FOLDER_LABEL} -- another run took the name, or the"
        " folder cannot be written, or its filesystem cannot hard-link"
    )


def _run_file_line(run_file_name: str) -> str:
    return (
        f"{_COMMAND}: wrote {run_file_name} in {_STATE_FOLDER_LABEL}; read it outside any Claude Code session, because"
        " reading it in a session copies its rows into that session's transcript"
    )


def _publish_run_file(state_folder: Path, run_file_name: str, text: str) -> None:
    outcome = ledger_common._publish_new_file(
        state_folder / run_file_name, text, _RUN_FILE_TEMP_PREFIX, _RUN_FILE_SUFFIX,
    )
    if outcome is not ledger_common._PublishOutcome.CREATED:
        input_checks.refuse(_run_file_publish_refusal(run_file_name), _EXIT_REFUSED)


def _run(args: argparse.Namespace) -> None:
    state_folder = _state_folder()
    # This refusal runs before the first ledger read, so the ledger-path reader's own exit 1 stays unreachable.
    if pr_cost_ledger.pr_cost_ledger_path_overridden():
        input_checks.refuse(_LEDGER_PATH_REFUSAL, _EXIT_REFUSED)
    origin = gh_cli._origin_identity_at(routing_guard._CHECKOUT_ROOT)
    if origin is None:
        input_checks.refuse(_ORIGIN_UNRESOLVED_MESSAGE, _EXIT_REFUSED)
    host, repo = origin
    provenance_line = _provenance_line(host, repo)

    pool_args = list(args.pool or [])
    pool_sources = [_read_pool_file(pool_arg, provenance_line) for pool_arg in pool_args]
    account_rows = _local_account_rows(scope.resolve_scan_roots(args), host, repo)
    local_rows = [labelled_row for account in account_rows for labelled_row in account.labelled_rows]
    _refuse_a_duplicate_corpus(local_rows, pool_args, pool_sources)
    sources = [local_rows, *pool_sources]

    prs, excluded = _study_prs(sources, host, repo)
    look = _read_look(prs, _LOOK_PRS_PER_ARM)
    figures = _analyze_look(look.sample, look.index) if look.index is not None else None

    first_account = account_rows[0]
    machine_label = ledger_common._resolve_machine_identity(
        _COMMAND, config_dir_override=first_account.config_dir, location_label=f"account-{first_account.ordinal}",
    )
    state_folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    run_file_name = _next_run_file_name(machine_label, [entry.name for entry in state_folder.iterdir()])
    _publish_run_file(
        state_folder, run_file_name, _run_file_text(provenance_line, sources, prs, excluded, look, figures),
    )
    print(_run_file_line(run_file_name), file=sys.stderr)
    line, exit_code = _stdout_line(
        look.index, figures.rounds.readout if figures else None, figures.cost.readout if figures else None,
        look.arms_below_next,
    )
    print(line)
    sys.exit(exit_code)


def cmd_routing_study(args: argparse.Namespace) -> None:
    """Every exit goes through sys.exit, because main() ignores a handler's return value."""
    try:
        _run(args)
    except OSError as exc:
        print(f"{_COMMAND}: I/O error: {exc.strerror or 'unknown error'}", file=sys.stderr)
        sys.exit(_EXIT_FAILED)
    except Exception as exc:
        print(
            f"{_UNEXPECTED_ERROR_MESSAGE} ({type(exc).__name__} in {routing_guard._innermost_frame_name(exc)})",
            file=sys.stderr,
        )
        sys.exit(_EXIT_FAILED)


def _add_routing_study_subparser(subparsers: argparse._SubParsersAction) -> None:
    p_routing_study = subparsers.add_parser(
        "routing-study",
        help=(
            "Read whether review-orchestrator routing makes review rounds and whole-PR cost better, worse, no"
            " meaningful difference or can't tell yet, from the pr-cost ledger rows of every opted-in account, the"
            " active one or a declared one, for this checkout's repository, pooled with other machines' run files."
            " Prints one fixed-text line; every"
            f" figure goes to a new owner-only run-<machine>-<N>.tsv in {_STATE_FOLDER_LABEL}, which also holds this"
            " machine's rows."
        ),
    )
    p_routing_study.add_argument(
        "--pool", action="append", default=None, metavar="FILE",
        help="Another machine's run file to pool with this machine's rows (repeatable).",
    )
    p_routing_study.set_defaults(func=cmd_routing_study)
