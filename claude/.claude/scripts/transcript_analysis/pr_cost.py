"""The pr-cost command family: cmd_pr_cost and every helper used only by it -- the branch-to-merged-PR join, per-PR gh
enrichment, mechanical review-surface proxies, and the read/--record report.

Every stdout/stderr path routes branch and repo values through redaction._assign_root_scoped_redact_label, never raw.

Imports its package dependencies by module (attribute access, not by name) -- see scope.py's own top-of-file comment for
why."""
from __future__ import annotations

import argparse
import copy
import fcntl
import fnmatch
import functools
import json
import re
import subprocess
import sys
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path, PurePosixPath

import _config
from transcript_analysis import (
    archived_sessions,
    corpus,
    cost,
    gh_cli,
    input_checks,
    ledger_common,
    ledger_rounds,
    pr_cost_ledger,
    pricing,
    redaction,
    render,
    review_rounds,
    scope,
)

# Provisional placeholder ("As-of rule"): a merged PR's branch keeps
# accruing local transcript activity for a while after merge, so
# capturing too early understates its cost. A future measurement pass is
# expected to replace this default with a percentile of (last priced turn
# - mergedAt) across the surviving corpus; 3 days is a defensible guess
# pending that measurement, not a validated figure -- see docs/pr-cost.md.
_PR_COST_ASOF_WINDOW_DAYS_DEFAULT = 3.0

_DEFAULT_PR_COST_PLAN_FILE_GLOB = ".claude/plans/*.md"

# Provisional default risk-surface globs for claude-config itself (paths
# whose review stakes are higher than an average file change: hooks gate
# operations, install scripts run with the operator's own shell, CI
# workflows run with repo secrets, and permission rules govern what future
# agents can do). Not empirically validated against this repo's own
# incident history -- overridable via --risk-surface-glob for another repo.
_DEFAULT_PR_COST_RISK_SURFACE_GLOBS: tuple[str, ...] = (
    "claude/.claude/hooks/**",
    "claude/.claude/settings*.json",
    ".github/workflows/**",
    "install*.sh",
    "claude/.claude/rules/**",
)

# Best-effort, ecosystem-generic test-file heuristic (a tests/ path segment,
# a test_/_test.py Python name, or a .test./.spec. JS/TS suffix) -- not
# claude-config-specific, unlike the risk-surface globs above.
_PR_COST_TEST_FILE_RE = re.compile(
    r"(^|/)tests?/|(^|/)test_[^/]+\.py$|_test\.py$|\.test\.[jt]sx?$|\.spec\.[jt]sx?$"
)

_GIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")


def _gh_pr_view_enrichment(corpus_host: str, pinned_repo: str, pr_number: int) -> dict:
    """Per-PR enrichment call, tried once: commits/reviews/files, none of which
    the branch lookup asks for. Exits 1 on a failed call, or on a reply that is
    not a JSON object holding a list for each of the three. `--repo` is
    host-qualified (see gh_cli._gh_host_qualified_repo) so a GHE-pinned repo is
    queried on its own host rather than on api.github.com.
    """
    fields = ("commits", "reviews", "files")
    argv = [
        "gh", "pr", "view", str(pr_number),
        "--repo", gh_cli._gh_host_qualified_repo(corpus_host, pinned_repo), "--json", ",".join(fields),
    ]
    proc, degraded = gh_cli._gh_call_with_backoff(argv, label=f"pr view {pr_number}", max_attempts=1)
    if degraded:
        gh_cli._pr_cost_abort_on_gh_failure(f"gh pr view for PR #{pr_number}", doc_pointer="see docs/pr-cost.md")
    try:
        payload = json.loads(proc.stdout or "")
    except json.JSONDecodeError:
        payload = None
    if not isinstance(payload, dict) or not all(isinstance(payload.get(field), list) for field in fields):
        print(
            f"pr-cost: gh pr view for PR #{pr_number} returned no usable reply (not a JSON object with a list for"
            " each of commits, reviews and files) -- the run stopped; see docs/pr-cost.md",
            file=sys.stderr,
        )
        sys.exit(1)
    return payload


def _local_git_object_exists_batch(shas: Sequence[str]) -> set[str]:
    """Which of `shas` resolve to a real local git commit object, checked
    via one `git cat-file --batch-check` call fed the whole list over
    stdin -- avoids one subprocess per SHA. Non-hex-shaped entries are
    dropped before the call: SHAs come from gh's own JSON (commits[].oid),
    and while they're git-generated (hex digits can't start with "-", so
    they're inherently safe in an option position), a malformed API response
    feeding a non-SHA line into the batch-check stdin stream could desync
    this function's own line-based output parsing below.
    """
    valid_shas = [s for s in shas if _GIT_SHA_RE.match(s)]
    if not valid_shas:
        return set()
    try:
        proc = subprocess.run(
            ["git", "cat-file", "--batch-check=%(objectname) %(objecttype)"],
            input="\n".join(valid_shas) + "\n",
            capture_output=True, text=True, timeout=gh_cli._GIT_REMOTE_ORIGIN_TIMEOUT_S, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return set()
    found: set[str] = set()
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] == "commit":
            found.add(parts[0])
    return found


def _pr_cost_sha_overlap(commits_payload) -> int:
    """Count of a PR's pre-squash commit SHAs (gh pr view's own `commits`
    field) that still resolve to a real local git object. GitHub's squash
    merges leave these SHAs unreachable from any live ref once the source
    branch is deleted, but a commit fetched into this clone during the work
    itself can survive as a dangling object until git gc reaps it, giving
    the branch-to-PR join a corroboration signal independent of headRefName
    even after the source branch ref is gone.
    """
    shas = [c.get("oid", "") for c in (commits_payload or []) if isinstance(c, dict)]
    return len(_local_git_object_exists_batch(shas))


def _pr_cost_plan_slug_from_files(file_paths: Sequence[str], plan_glob: str) -> str | None:
    """The added plan file's slug (filename minus extension) when a PR's
    changed-file list matches plan_glob exactly once. Measured against this
    repo's own recent PR history: the overwhelming majority of in-window PRs
    add exactly one such file and none add more than one, so more than one
    match is treated as no usable slug rather than guessed.
    """
    matches = [p for p in file_paths if fnmatch.fnmatch(p, plan_glob)]
    if len(matches) != 1:
        return None
    return PurePosixPath(matches[0]).stem


def _direct_headref_matches(branch: str, merged_prs: Sequence[dict]) -> list[dict]:
    """Every merged PR whose own headRefName equals `branch` -- gh's
    headRefName is this join's authoritative signal. Normally at most one;
    more than one means a branch name was reused across two merged PRs,
    resolved by _resolve_branch_pr.
    """
    return [pr for pr in merged_prs if pr.get("headRefName") == branch]


def _require_well_formed_merged_prs(merged_prs: object) -> None:
    """Exits 1 on a lookup reply the join cannot use, as gh_cli's lookup does on an unusable reply."""
    if not isinstance(merged_prs, list) or not all(
        isinstance(pr, dict) and input_checks.is_integer(pr.get("number")) and isinstance(pr.get("headRefName"), str)
        and isinstance(pr.get("mergedAt"), str) and isinstance(pr.get("isCrossRepository"), bool)
        and all(input_checks.is_integer(pr.get(size)) for size in ("additions", "deletions", "changedFiles"))
        for pr in merged_prs
    ):
        print(
            "pr-cost: GitHub's reply holds merged PRs this checkout cannot join (not a list of objects, each with an"
            " integer number, a string headRefName, a string mergedAt, a boolean isCrossRepository and integer"
            " additions, deletions and changedFiles) -- the run stopped; report it if it repeats (see docs/pr-cost.md)",
            file=sys.stderr,
        )
        sys.exit(1)


def _lookup_merged_prs(corpus_host: str, pinned_repo: str, branches: Sequence[str]) -> list[dict]:
    """The merged PRs headed by any of `branches`. A name that never joins a PR is not sent to GitHub."""
    merged_prs = gh_cli._gh_lookup_prs_by_branch(
        corpus_host, pinned_repo, [branch for branch in branches if not scope._branch_never_joins_a_pr(branch)],
        states=("MERGED",),
    )
    _require_well_formed_merged_prs(merged_prs)
    return merged_prs


def _pr_is_joinable(pr: dict) -> bool:
    """Fails closed: a missing or non-boolean isCrossRepository counts as not joinable."""
    return pr.get("isCrossRepository") is False and not scope._branch_never_joins_a_pr(pr["headRefName"])


def _pr_cost_join_corroborated(branch: str, enrichment: dict | None, plan_glob: str) -> bool:
    """True when either independent cross-check corroborates a direct
    headRefName match: the PR's own added plan-file slug equals `branch`, or
    at least one of its pre-squash commit SHAs still resolves locally
    (_pr_cost_sha_overlap). False when enrichment itself could not be
    fetched -- there is no data to corroborate with.
    """
    if enrichment is None:
        return False
    files = [f.get("path", "") for f in (enrichment.get("files") or []) if isinstance(f, dict)]
    if _pr_cost_plan_slug_from_files(files, plan_glob) == branch:
        return True
    return _pr_cost_sha_overlap(enrichment.get("commits")) > 0


def _resolve_branch_pr(
    branch: str, matches: Sequence[dict], enrichment_by_pr_number: dict[int, dict], plan_glob: str,
) -> tuple[dict | None, str]:
    """Join one branch already known to have >=1 direct headRefName match in
    `matches` (see _direct_headref_matches) to the merged PR it belongs to.
    A single match is "high" confidence when either cross-check corroborates
    it, else "medium" -- gh's headRefName is authoritative either way;
    corroboration only grades confidence. More than one match means this
    branch name was reused across two merged PRs: highest SHA overlap wins,
    ties broken by most recent mergedAt; a remaining tie returns no resolved
    PR with join_confidence "low". Rename/alias detection for a branch with
    *no* direct match at all is a separate, manual audit step, not
    automated here.
    """
    if len(matches) == 1:
        pr = matches[0]
        corroborated = _pr_cost_join_corroborated(branch, enrichment_by_pr_number.get(pr["number"]), plan_glob)
        return pr, (
            pr_cost_ledger._PR_COST_JOIN_CONFIDENCE_HIGH if corroborated else pr_cost_ledger._PR_COST_JOIN_CONFIDENCE_MEDIUM
        )

    def _overlap(pr: dict) -> int:
        enrichment = enrichment_by_pr_number.get(pr["number"])
        return _pr_cost_sha_overlap(enrichment.get("commits") if enrichment else None)

    best = max(matches, key=lambda pr: (_overlap(pr), pr["mergedAt"]))
    tied = [pr for pr in matches if (_overlap(pr), pr["mergedAt"]) == (_overlap(best), best["mergedAt"])]
    if len(tied) > 1:
        return None, pr_cost_ledger._PR_COST_JOIN_CONFIDENCE_LOW
    return best, pr_cost_ledger._PR_COST_JOIN_CONFIDENCE_LOW


def _top_level_dir(path: str) -> str:
    """First path segment of a changed-file path, or the bare filename when
    it has none (a repo-root file counts as its own single-item bucket)."""
    return path.split("/", 1)[0]


def _pr_cost_mechanical_proxies(file_paths: Sequence[str], *, plan_glob: str, risk_globs: Sequence[str]) -> dict:
    """Mechanical review-surface proxies, computed once from one PR's
    changed-file path list (gh pr view --json files)."""
    return {
        "distinct_top_level_dirs": len({_top_level_dir(p) for p in file_paths}),
        "distinct_file_extensions": len({PurePosixPath(p).suffix for p in file_paths}),
        "tests_changed": any(_PR_COST_TEST_FILE_RE.search(p) for p in file_paths),
        "plan_file_added": any(fnmatch.fnmatch(p, plan_glob) for p in file_paths),
        "risk_surface_flag": any(fnmatch.fnmatch(p, glob) for p in file_paths for glob in risk_globs),
    }


def _pr_cost_asof_window_ok(merged_at_iso: str, window_days: float, now: datetime) -> bool:
    """True once at least window_days have elapsed since merged_at_iso --
    the as-of rule's precondition."""
    merged_ts = corpus._parse_ts(merged_at_iso)
    if merged_ts is None:
        return False
    return now.timestamp() - merged_ts >= window_days * 86400


def _usd_to_micros(dollars: float) -> int:
    """Integer micro-dollars the ledger's own six-decimal rendering of `dollars` denotes."""
    return int(Decimal(f"{dollars:.6f}").scaleb(6))


def _build_model_breakdown_cell(by_model: dict) -> dict:
    """The model_breakdown cell value for one branch's cost._new_pr_cost_agg "by_model": each leaf's
    float dollars converted once to integer micro-dollars."""
    return {
        model: {
            variant: {
                token_class: {"tokens": leaf["tokens"], "usd_micros": _usd_to_micros(leaf["dollars"])}
                for token_class, leaf in leaves_by_class.items()
            }
            for variant, leaves_by_class in leaves_by_variant.items()
        }
        for model, leaves_by_variant in by_model.items()
    }


def _token_membership_rule(tokens_by_model: dict) -> str | None:
    """Shared by the model_breakdown and review_rounds checks."""
    if any(model not in pricing._MODEL_BASE_INPUT_RATES for model in tokens_by_model):
        return "model-membership"
    for variants in tokens_by_model.values():
        if any(variant not in pricing._PRICING_VARIANTS for variant in variants):
            return "label-membership"
        if any(set(classes) != set(pricing._TOKEN_CLASSES) for classes in variants.values()):
            return "label-membership"
    return None


# Closed set of check rules, in check order, each with the cause its per-PR line prints.
_MODEL_BREAKDOWN_CHECK_CAUSES: dict[str, str] = {
    "shape": "malformed transcript data or a claude-config defect",
    "model-membership": "a claude-config defect",
    "label-membership": "a claude-config defect",
    "tokens": "a claude-config defect",
    "dollars": "malformed transcript data or a claude-config defect",
}
_MODEL_BREAKDOWN_CHECK_RULES: tuple[str, ...] = tuple(_MODEL_BREAKDOWN_CHECK_CAUSES)


class _ModelBreakdownCheckError(Exception):
    """A model_breakdown cell failed one _MODEL_BREAKDOWN_CHECK_RULES check. The exception's text is the
    rule alone, never a key or value. An unknown rule raises KeyError here, inside the check and before any write."""

    def __init__(self, rule: str) -> None:
        super().__init__(rule)
        self.rule = rule
        self.cause = _MODEL_BREAKDOWN_CHECK_CAUSES[rule]


def _check_model_breakdown_cell(cell: dict | None, row: dict) -> None:
    """Raises _ModelBreakdownCheckError on the first failing rule, so the tool never writes a cell it would
    refuse to read or one that disagrees with the row's own per-class scalars. A None cell (nothing recorded)
    skips every check."""
    if cell is None:
        return

    try:
        decoded_back = pr_cost_ledger._decode_model_breakdown_cell(pr_cost_ledger._encode_json_cell(cell), 0)
        is_shape_valid = decoded_back == cell
    except pr_cost_ledger._PrCostLedgerParseError:
        is_shape_valid = False
    if not is_shape_valid:
        raise _ModelBreakdownCheckError("shape")

    membership_rule = _token_membership_rule(cell)
    if membership_rule is not None:
        raise _ModelBreakdownCheckError(membership_rule)

    groups = [leaves_by_class for leaves_by_variant in cell.values() for leaves_by_class in leaves_by_variant.values()]

    if any(
        sum(leaves_by_class[token_class]["tokens"] for leaves_by_class in groups) != row[f"{token_class}_tokens"]
        for token_class in pricing._TOKEN_CLASSES
    ):
        raise _ModelBreakdownCheckError("tokens")

    # N leaves and the scalar each round by at most half a micro-dollar, so while their float sums agree
    # their integer gap is at most (N + 1) // 2.
    group_count = len(groups)
    tolerance_micros = 0 if group_count <= 1 else (group_count + 1) // 2
    if any(
        abs(
            sum(leaves_by_class[token_class]["usd_micros"] for leaves_by_class in groups)
            - _usd_to_micros(row[f"{token_class}_usd"])
        )
        > tolerance_micros
        for token_class in pricing._TOKEN_CLASSES
    ):
        raise _ModelBreakdownCheckError("dollars")


def _review_round_cell(review_round: dict, merged_ts: float | None) -> dict:
    cell = {
        "main_usd_micros": _usd_to_micros(review_round["main_dollars"]),
        "agent_usd_micros": _usd_to_micros(review_round["agent_dollars"]),
        "agents": review_round["agents"], "dangling": review_round["dangling"],
        "unpriced_turns": review_round["unpriced_turns"], "unpriced_tokens": review_round["unpriced_tokens"],
        "invalid_usage_records": review_round["invalid_usage_records"],
        "main_tokens": copy.deepcopy(review_round["main_tokens"]),
        "agent_tokens": copy.deepcopy(review_round["agent_tokens"]),
    }
    opening_ts = corpus._parse_ts(review_round["ts"])
    if opening_ts is not None and merged_ts is not None:
        cell["after_merge"] = int(opening_ts >= merged_ts)
    return cell


def _build_review_rounds_cell(rounds: Sequence[dict], merged_at: str) -> dict | None:
    merged_ts = corpus._parse_ts(merged_at)
    ordered_rounds = sorted(rounds, key=lambda review_round: review_round["sort_key"])
    return {
        "rule": review_rounds.REVIEW_ROUND_RULE,
        "rounds": {
            skill: [_review_round_cell(r, merged_ts) for r in ordered_rounds if r["skill"] == skill]
            for skill in review_rounds.REVIEW_SKILLS
        },
    }


# Closed set of review_rounds check rules, in check order, each with the cause its per-PR line prints. `build` is the
# containment's rule for any non-_ReviewRoundsCheckError exception raised building or checking the cell; no check raises it.
_BUILD_RULE = "build"
_REVIEW_ROUNDS_CHECK_CAUSES: dict[str, str] = {
    "size": "more rounds than the cell admits",
    "shape": "malformed transcript data or a claude-config defect",
    "model-membership": "a claude-config defect",
    "label-membership": "a claude-config defect",
    _BUILD_RULE: "a claude-config defect",
}
_REVIEW_ROUNDS_CHECK_RULES: tuple[str, ...] = tuple(_REVIEW_ROUNDS_CHECK_CAUSES)

# The closed set of reasons a row's review_rounds cell is empty. Only the two quiet states print no per-PR line and
# leave the exit code alone; every other state is reported and exits 1.
_ABSENCE_PASS_FAILED = "pass-failed"
_ABSENCE_NO_LOCAL_ACTIVITY = "no-local-activity"
_ABSENCE_NOT_BUILT = "not-built"
_QUIET_ROUNDS_ABSENCES: tuple[str, ...] = (_ABSENCE_NO_LOCAL_ACTIVITY, _ABSENCE_NOT_BUILT)
_ROUNDS_ABSENCES: frozenset[str] = frozenset(
    (_ABSENCE_PASS_FAILED, *_QUIET_ROUNDS_ABSENCES, *_REVIEW_ROUNDS_CHECK_RULES),
)


class _ReviewRoundsCheckError(Exception):
    """A review_rounds cell failed one _REVIEW_ROUNDS_CHECK_RULES rule. The exception's text is the rule alone, never
    a key or value."""

    def __init__(self, rule: str) -> None:
        super().__init__(rule)
        self.rule = rule
        self.cause = _REVIEW_ROUNDS_CHECK_CAUSES[rule]


def _check_review_rounds_cell(cell: dict | None) -> None:
    """Raises _ReviewRoundsCheckError on the first failing rule, so the tool never writes a cell it would refuse to
    read or that its own contract bounds."""
    if cell is None:
        return

    encoded = pr_cost_ledger._encode_json_cell(cell)
    if len(encoded) > pr_cost_ledger._REVIEW_ROUNDS_CELL_WRITE_MAX_CHARS:
        raise _ReviewRoundsCheckError("size")

    try:
        is_shape_valid = pr_cost_ledger._decode_review_rounds_cell(encoded, 0) == cell
    except pr_cost_ledger._PrCostLedgerParseError:
        is_shape_valid = False
    if not is_shape_valid:
        raise _ReviewRoundsCheckError("shape")

    token_objects = [
        review_round[token_field]
        for rounds in cell["rounds"].values() for review_round in rounds
        for token_field in pr_cost_ledger._REVIEW_ROUND_TOKEN_FIELDS
    ]
    for token_object in token_objects:
        membership_rule = _token_membership_rule(token_object)
        if membership_rule is not None:
            raise _ReviewRoundsCheckError(membership_rule)


def _review_rounds_cell_outcome(
    rounds: Sequence[dict] | None, absence: str | None, merged_at: str,
) -> tuple[dict | None, str | None, str | None]:
    """The one containment boundary: a builder or check failure costs only this cell."""
    if absence is not None:
        if absence not in _ROUNDS_ABSENCES:
            raise ValueError(f"unknown review_rounds absence {absence!r}")
        return None, absence, None
    try:
        cell = _build_review_rounds_cell(rounds, merged_at)
        if cell is None:
            return None, _ABSENCE_NOT_BUILT, None
        _check_review_rounds_cell(cell)
    except _ReviewRoundsCheckError as exc:
        return None, exc.rule, None
    except Exception as exc:
        return None, _BUILD_RULE, type(exc).__name__
    return cell, None, None


_FORCE_REFUSAL_REASON_BY_ABSENCE: dict[str, str] = {
    _ABSENCE_PASS_FAILED: "the review-round pass failed",
    _ABSENCE_NO_LOCAL_ACTIVITY: "this branch has no local transcript activity in this run's scope",
    _ABSENCE_NOT_BUILT: "this checkout does not record review rounds",
}


def _review_rounds_check_cause(rule: str, build_error_class: str | None) -> str:
    """Never includes the exception's message, which can embed a path or transcript text."""
    cause = _REVIEW_ROUNDS_CHECK_CAUSES[rule]
    if rule == _BUILD_RULE:
        cause = f"{cause}: {build_error_class}"
    return cause


def _review_rounds_force_refusal(
    prior_cell: dict | None, new_cell: dict | None, new_absence: str | None, build_error_class: str | None,
    *, prior_capture_scope: str, new_capture_scope: str,
) -> str | None:
    if prior_cell is None:
        return None
    if new_cell is None:
        if new_absence == _BUILD_RULE:
            return f"the new cell failed its {new_absence} check ({_review_rounds_check_cause(new_absence, build_error_class)})"
        if new_absence in _REVIEW_ROUNDS_CHECK_CAUSES:
            return f"the new cell failed its {new_absence} check"
        return _FORCE_REFUSAL_REASON_BY_ABSENCE[new_absence]
    if new_cell["rule"] < prior_cell["rule"]:
        return "this checkout's round rule is older than the captured row's"
    # A move to the repo class may shrink the series, because the prior row's rounds can hold another repository's
    # sessions. The guard cannot tell that cause from aged-out transcripts or from main-checkout subdirectory
    # sessions the repo scope does not read, so it passes all of them.
    if (
        prior_capture_scope != pr_cost_ledger._PR_COST_CAPTURE_SCOPE_REPO
        and new_capture_scope == pr_cost_ledger._PR_COST_CAPTURE_SCOPE_REPO
    ):
        return None
    # A --force re-record over partly aged transcripts can shrink the captured series under a higher rule that is not
    # comparable with the prior one. That is deliberately unguarded; see docs/pr-cost.md.
    comparable_rules = review_rounds.COMPARABLE_ROUND_RULES
    if new_cell["rule"] == prior_cell["rule"] or {new_cell["rule"], prior_cell["rule"]} <= comparable_rules:
        for skill, prior_rounds in prior_cell["rounds"].items():
            new_rounds = new_cell["rounds"].get(skill, [])
            if len(prior_rounds) > len(new_rounds) or (
                sum(r["agents"] for r in prior_rounds) > sum(r["agents"] for r in new_rounds)
            ):
                return "the new cell shows fewer rounds or agents for a skill under a comparable round rule"
    return None


def _reproduces_older_rule_row(prior_row: dict | None, agg: dict | None, fresh_status: str) -> bool:
    """Whether a plain --record may re-record `prior_row`; the conditions are in docs/pr-cost.md § "The re-record contract"."""
    if prior_row is None or agg is None:
        return False
    prior_cell = prior_row["review_rounds"]
    if prior_cell is None or prior_cell["rule"] >= min(review_rounds.COMPARABLE_ROUND_RULES):
        return False
    if prior_row["session_count"] != len(agg["sessions"]) or prior_row["turn_count"] != agg["turn_count"]:
        return False
    if any(prior_row[f"{token_class}_tokens"] != agg["tokens"][token_class] for token_class in pricing._TOKEN_CLASSES):
        return False
    captured_ts = corpus._parse_ts(prior_row["captured_at"])
    # Narrows the parsed timestamp for the type checker; a ledger-parsed row's captured_at never parses to None.
    if captured_ts is None or agg["last_activity_ts"] > captured_ts:
        return False
    return fresh_status == pr_cost_ledger._PR_COST_STATUS_OK or prior_row["status"] != pr_cost_ledger._PR_COST_STATUS_OK


def _review_rounds_degrade_reason(absence: str | None, build_error_class: str | None) -> str | None:
    if absence is None or absence in _QUIET_ROUNDS_ABSENCES:
        return None
    if absence == _ABSENCE_PASS_FAILED:
        return "were not captured (the review-round pass failed)"
    return f"failed their {absence} check ({_review_rounds_check_cause(absence, build_error_class)})"


def _failed_cells_count_entry(pr_number: int, failed_columns: Sequence[str], account_ordinal: int | None) -> str:
    prefix = "" if account_ordinal is None else f"account-{account_ordinal} "
    return f"{prefix}PR #{pr_number} ({' and '.join(failed_columns)})"


def _resolve_pr_cost_scope(
    args: argparse.Namespace, root: Path, *, include_subagents: bool,
) -> tuple[Iterator[tuple[Path, list[dict]]], str]:
    """The one scope resolution both transcript passes use, so a row's capture_scope describes each."""
    return scope._resolve_project_scope(
        args, "pr-cost", include_subagents=include_subagents, roots=[root], include_removed_worktrees=True,
    )


def _scan_review_rounds_by_branch(args: argparse.Namespace, root: Path) -> dict[str, list[dict]]:
    """Prints no scope line."""
    session_iter, _scope_label = _resolve_pr_cost_scope(args, root, include_subagents=False)
    result = review_rounds.compute_review_round_costs(session_iter, resolved_roots=None, rounds_only=True)
    rounds_by_branch: dict[str, list[dict]] = {}
    for review_round in result["rounds"]:
        rounds_by_branch.setdefault(review_round["branch_key"][1], []).append(review_round)
    return rounds_by_branch


class _AccountReviewRoundScan:
    """A failure prints the exception's class name, never its message, which can embed a filesystem path or
    transcript text."""

    def __init__(self, args: argparse.Namespace, root: Path, account_ordinal: int | None) -> None:
        self._args = args
        self._root = root
        self._account_ordinal = account_ordinal
        self._attempted = False
        self.failed = False
        # None until the pass succeeds, so reading it for a branch before ensure_run fails loudly instead of
        # reading as "zero rounds".
        self.rounds_by_branch: dict[str, list[dict]] | None = None

    def ensure_run(self) -> None:
        if self._attempted:
            return
        self._attempted = True
        owner = "" if self._account_ordinal is None else f"account-{self._account_ordinal}'s "
        for_account = "" if self._account_ordinal is None else f" for account-{self._account_ordinal}"
        print(f"pr-cost: scanning {owner}transcripts for review rounds...", file=sys.stderr)
        try:
            self.rounds_by_branch = _scan_review_rounds_by_branch(self._args, self._root)
        except Exception as exc:
            self.failed = True
            print(
                f"pr-cost: the review-round pass failed ({type(exc).__name__}) -- any row this run records{for_account}"
                " carries no review rounds; see docs/pr-cost.md",
                file=sys.stderr,
            )


def _iso_utc_seconds(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")


def _earliest_surviving_activity_at(agg: dict) -> str:
    """The earliest first valid-usage turn among the branch's sessions, or "" when the scan found none."""
    session_starts = agg["session_starts"]
    if not session_starts:
        return ""
    earliest_epoch = min(epoch for epoch, _session_id in session_starts)
    return _iso_utc_seconds(datetime.fromtimestamp(earliest_epoch, UTC))


def _new_pr_cost_row(
    *, host: str, pinned_repo: str, pr: dict, branch: str, agg: dict, enrichment: dict | None,
    join_confidence: str, status: str, machine: str, captured_at: str, supersedes: str,
    plan_glob: str, risk_globs: Sequence[str], ordinal: int, branch_map: dict, review_rounds_cell: dict | None,
    review_rounds_absence: str | None, capture_scope: str,
) -> dict:
    """Assemble one ledger row dict from every piece the main loop resolved.
    head_branch is the SCRUBBED form (_assign_root_scoped_redact_label) --
    the join itself already ran on the raw `branch` value passed in here;
    this is the write boundary, the only point this run's branch value is
    allowed to reach the ledger or stdout/stderr. `host` and `repo` are
    stored raw: both are part of the row's own key and must stay stable and
    comparable across runs for the ledger to function at all (PR numbers are
    only unique per-(host, repo)) -- every *print* of `repo` still routes
    through the caller's own repo_map instead.
    """
    dollars = agg["dollars"]
    tokens = agg["tokens"]
    turn_count = agg["turn_count"]
    total_dollars = sum(dollars.values())

    files = [f.get("path", "") for f in ((enrichment or {}).get("files") or []) if isinstance(f, dict)]
    proxies = _pr_cost_mechanical_proxies(files, plan_glob=plan_glob, risk_globs=risk_globs)
    reviews = (enrichment or {}).get("reviews") or []
    commits = (enrichment or {}).get("commits") or []

    return {
        "host": host,
        "repo": pinned_repo,
        "pr_number": pr["number"],
        "machine": machine,
        "head_branch": redaction._assign_root_scoped_redact_label("branch", ordinal, branch, branch_map),
        "merged_at": pr["mergedAt"],
        "rate_stamp": pricing._PRICING_FETCH_DATE.isoformat(),
        "captured_at": captured_at,
        "join_confidence": join_confidence,
        "supersedes": supersedes,
        "status": status,
        "cache_read_usd": dollars["cache_read"], "cache_write_5m_usd": dollars["cache_write_5m"],
        "cache_write_1h_usd": dollars["cache_write_1h"], "output_usd": dollars["output"],
        "input_usd": dollars["input"],
        "cache_read_tokens": tokens["cache_read"], "cache_write_5m_tokens": tokens["cache_write_5m"],
        "cache_write_1h_tokens": tokens["cache_write_1h"], "output_tokens": tokens["output"],
        "input_tokens": tokens["input"],
        "unpriced_turns": agg["unpriced_turns"], "unpriced_tokens": agg["unpriced_tokens"],
        "invalid_usage_records": agg["invalid_usage_records"],
        "turn_count": turn_count, "session_count": len(agg["sessions"]),
        "opus_dollars": agg["opus_dollars"], "opus_dollar_share_pct": render._pct_value(agg["opus_dollars"], total_dollars),
        "sum_context_at_turn": agg["sum_context_at_turn"],
        "mean_context_at_turn": (agg["sum_context_at_turn"] / turn_count) if turn_count else 0.0,
        "additions": pr["additions"], "deletions": pr["deletions"],
        "changed_files": pr["changedFiles"],
        "commit_count": len(commits), "review_comment_count": len(reviews),
        "distinct_top_level_dirs": proxies["distinct_top_level_dirs"],
        "distinct_file_extensions": proxies["distinct_file_extensions"],
        "tests_changed": proxies["tests_changed"], "plan_file_added": proxies["plan_file_added"],
        "risk_surface_flag": proxies["risk_surface_flag"],
        "model_breakdown": _build_model_breakdown_cell(agg["by_model"]),
        "review_rounds": review_rounds_cell,
        "review_rounds_absence": review_rounds_absence or "",
        "earliest_surviving_activity_at": _earliest_surviving_activity_at(agg),
        "capture_scope": capture_scope,
    }


def _review_round_counts(review_rounds_cell: dict | None) -> tuple[int, ...] | None:
    """Each review skill's rounds not flagged after_merge, in review_rounds.REVIEW_SKILLS order, or None for a row with
    no cell. The count ignores the cell's `rule` and the row's `join_confidence`, so it can differ from the rounds
    `review-cost-by-size` reports for the same PR."""
    if review_rounds_cell is None:
        return None
    rounds_by_skill = review_rounds_cell["rounds"]
    return tuple(
        sum(1 for review_round in rounds_by_skill.get(skill, []) if not ledger_rounds._round_is_after_merge(review_round))
        for skill in review_rounds.REVIEW_SKILLS
    )


def _print_pr_cost_ledger_rows(rows: list[dict], ordinal: int, branch_map: dict, repo_map: dict) -> None:
    """Read-mode's existing-rows preview -- scrubbed repo, no branch column
    at all (head_branch is already the scrubbed placeholder stored in the
    row, so re-scrubbing it through `branch_map` would double-redact it)."""
    if not rows:
        print("\nNo rows recorded yet.")
        return
    print()
    round_count_headers = [f"{skill}-rounds" for skill in review_rounds.REVIEW_SKILLS]
    print(
        f"{'Repo':<28} {'PR':>6} {'Machine':<9} {'Status':<20} {'Join':<8} {'CapturedAt':<20}"
        f" {' '.join(round_count_headers)}"
    )
    for row in rows:
        repo_label = redaction._assign_root_scoped_redact_label("repo", ordinal, row["repo"], repo_map)
        round_counts = _review_round_counts(row["review_rounds"])
        round_count_cells = " ".join(
            f"{'-' if round_counts is None else round_counts[position]:>{len(header)}}"
            for position, header in enumerate(round_count_headers)
        )
        print(
            f"{repo_label:<28} {row['pr_number']:>6} {row['machine']:<9} {row['status']:<20}"
            f" {row['join_confidence']:<8} {row['captured_at']:<20} {round_count_cells}"
        )


def _print_pr_cost_uncaptured(
    branch_totals: dict[str, dict], merged_prs: Sequence[dict], existing_rows: list[dict],
    corpus_host: str, pinned_repo: str, machine_label: str | None, ordinal: int, branch_map: dict,
) -> None:
    """Read mode's gap listing: merged PRs with local corpus activity not
    yet captured in the ledger. Restricted to exactly one joinable direct
    headRefName match (a branch with none, or more than one, is a
    separate manual audit's territory, not this quick gap check) --
    deliberately makes no gh call of its own beyond the lookup that produced
    `merged_prs`, so read mode stays cheap enough to run often, closing the
    capture-trigger gap without needing a hook.
    """
    print("\nMerged PRs with local corpus activity not yet captured:")
    any_uncaptured = False
    for branch in sorted(branch_totals):
        matches = [pr for pr in _direct_headref_matches(branch, merged_prs) if _pr_is_joinable(pr)]
        if len(matches) != 1:
            continue
        pr = matches[0]
        if pr_cost_ledger._latest_pr_cost_row(existing_rows, corpus_host, pinned_repo, pr["number"], machine_label) is not None:
            continue
        any_uncaptured = True
        label = redaction._assign_root_scoped_redact_label("branch", ordinal, branch, branch_map)
        print(f"  PR #{pr['number']:<6} {label:<40} merged {pr['mergedAt']}")
    if not any_uncaptured:
        print("  (none)")


def _print_already_captured(pr_number: int, machine_identity: str, captured_scope: str) -> None:
    rescope_hint = pr_cost_ledger._rescope_hint_for_captured_scope(captured_scope)
    print(
        f"pr-cost:   PR #{pr_number} for machine={machine_identity} is already"
        f" captured -- pass --force (with --pr) to append a correcting row{rescope_hint}",
        file=sys.stderr,
    )


def _skip_unrecordable_pr(
    pr: dict, row_status: str, *, agg: dict | None, existing_rows: list[dict], corpus_host: str, pinned_repo: str,
    machine_identity: str, force: bool, window_days: float, now: datetime, exit_on_skip: bool,
) -> bool:
    if not _pr_cost_asof_window_ok(pr["mergedAt"], window_days, now):
        message = f"pr-cost:   PR #{pr['number']} merged too recently (as-of window is {window_days:g}d)"
        if exit_on_skip:
            print(f"{message} -- refusing", file=sys.stderr)
            sys.exit(1)
        print(f"{message} -- skipped", file=sys.stderr)
        return True
    # A hint only: the check under the ledger lock stays authoritative and catches a concurrent --record's later row.
    hint_row = pr_cost_ledger._latest_pr_cost_row(existing_rows, corpus_host, pinned_repo, pr["number"], machine_identity)
    if hint_row is None or force or _reproduces_older_rule_row(hint_row, agg, row_status):
        return False
    _print_already_captured(pr["number"], machine_identity, hint_row["capture_scope"])
    if exit_on_skip:
        sys.exit(1)
    return True


def cmd_pr_cost(args: argparse.Namespace) -> None:
    """CLI entry point for the pr-cost subcommand.

    Reads the wall-clock date/time exactly once, here, mirroring cost's and
    cost-ledger's own today-injection split so the as-of window's
    precondition check is deterministic under test.
    """
    roots = scope._resolve_cost_roots(args, "pr-cost")
    _pr_cost_report(args, datetime.now(UTC), roots)


def _pr_cost_report(args: argparse.Namespace, now: datetime, roots: Sequence[Path]) -> None:
    """Read (default) or capture (--record) pr-cost ledger rows, one full
    report per resolved account.

    Failure-handling order: gh auth preflight, then repo-identity resolution,
    each resolved once for the whole run, since gh auth and identity are
    account-independent (never scoped by CLAUDE_CONFIG_DIR). Everything else --
    local corpus scan, PR lookup for the branches that scan found, per-PR
    `gh pr view`, and the ledger read/print/write -- loops once per resolved
    root. Every gh call after the preflight gets one try, and a failed or
    unusable reply exits 1 at once, leaving the rows already written.

    A first --record row, or a --force one, whose model_breakdown fails
    _check_model_breakdown_cell is still written, with an empty cell.
    A row whose review_rounds cell is empty because the round pass or the
    cell's check failed is likewise still written, with the empty cell.
    A re-record without --force skips instead of writing either empty cell.
    After that row's write, the loop prints a per-PR line for each degraded
    cell.
    A ledger rewritten from an older header prints one upgrade notice.
    A run that finished every branch with such a row prints a count line and
    exits 1.
    A refused write exits 1 at once.
    It suppresses that row's per-PR line, any upgrade notice, and the count
    line. Earlier branches' lines have already printed.
    A --force re-capture that would replace captured review rounds with none,
    fewer or less complete ones is refused before any write: a single-account
    --pr run exits 1 at once, and --all-accounts skips that account and exits
    1 after its summary. A re-capture that moves a row into the repo capture
    scope may carry fewer or less complete rounds (see _review_rounds_force_refusal).
    A refusing transcript archive ends every other run before any `gh` call.
    Under --all-accounts --record it instead skips each opted-in account whose archive refuses,
    and exits 1 after the summary.

    A lookup reply the join guard cannot read exits 1 before that account writes any row.

    Every stdout/stderr path below routes branch/repo values through
    _assign_root_scoped_redact_label -- no raw branch name or repo value is
    ever printed. There is deliberately no --no-redact escape hatch for this
    subcommand, unlike cost/subagents.
    """
    # An empty glob reads every project directory, so it would send every project's branch names to GitHub.
    if args.projects == "":
        print(
            "pr-cost: --projects must not be empty (omit it for this repo's scope; see docs/pr-cost.md)",
            file=sys.stderr,
        )
        sys.exit(2)
    if not args.this_repo and args.projects is None:
        args.this_repo = True
    # _resolve_project_scope picks its repo arm by this same field.
    capture_scope = (
        pr_cost_ledger._PR_COST_CAPTURE_SCOPE_REPO if args.this_repo else pr_cost_ledger._PR_COST_CAPTURE_SCOPE_GLOB
    )

    all_accounts: bool = bool(getattr(args, "all_accounts", False))
    if len(roots) > 1 and not all_accounts:
        # Refuses genuine multi-root ambiguity only, not a claude-config-only
        # scope requirement (this subcommand is never restricted to running
        # against claude-config itself) -- load-bearing here because pr-cost
        # durably writes, unlike a pure read command, and even read mode
        # could otherwise conflate two accounts' branch/repo data into one
        # listing.
        print(
            "pr-cost: more than one root resolved -- refusing a durable write (or a read that"
            " could conflate two accounts' branch/repo data) across accounts; pass --all-accounts"
            " to scan every declared account in one run (each account's own pr_cost_recording config key still"
            " gates its own write), or scope to a single profile (drop --config-dir)",
            file=sys.stderr,
        )
        sys.exit(2)
    if all_accounts and len(roots) > 1 and pr_cost_ledger.pr_cost_ledger_path_overridden():
        # A single forced path would commingle every account's rows into one
        # file, defeating the per-account separation the sentinel gate below
        # depends on.
        print(
            "pr-cost: PR_COST_LEDGER_PATH is refused with --all-accounts across more than one"
            " resolved root -- unset PR_COST_LEDGER_PATH (each account then defaults to its own"
            " ledger path) or drop --all-accounts",
            file=sys.stderr,
        )
        sys.exit(2)

    record: bool = bool(getattr(args, "record", False))
    force: bool = bool(getattr(args, "force", False))
    target_pr: int | None = getattr(args, "pr", None)
    machine_label: str | None = getattr(args, "machine_label", None) or None
    window_days: float = getattr(args, "asof_window_days", None) or _PR_COST_ASOF_WINDOW_DAYS_DEFAULT
    plan_glob: str = getattr(args, "plan_file_glob", None) or _DEFAULT_PR_COST_PLAN_FILE_GLOB
    risk_globs: tuple[str, ...] = tuple(
        getattr(args, "risk_surface_globs", None) or _DEFAULT_PR_COST_RISK_SURFACE_GLOBS
    )

    if force and target_pr is None:
        print("pr-cost: --force requires --pr (with --record, --pr N selects PR N's head branch)", file=sys.stderr)
        sys.exit(1)
    # Precedes the format check below, because --record's machine identity
    # is generated, never operator-supplied. Firing first avoids giving a
    # malformed --machine-label a fix-the-format message that would invite
    # retrying with --record still set.
    if record and machine_label is not None:
        print(
            "pr-cost: --machine-label is not accepted with --record -- machine identity is"
            " generated and persisted automatically; see docs/pr-cost.md. --machine-label still"
            " narrows read mode's uncaptured-PR listing to one machine",
            file=sys.stderr,
        )
        sys.exit(1)
    if machine_label is not None and not ledger_common._MACHINE_LABEL_RE.match(machine_label):
        print(f"pr-cost: --machine-label {machine_label!r} must match ^[a-z0-9]{{1,8}}$", file=sys.stderr)
        sys.exit(1)

    if all_accounts and record:
        account_archives = scope.classify_transcript_archives(roots)
    else:
        scope.resolve_transcript_archives(roots)
        account_archives = None

    corpus_host, corpus_repo = gh_cli._git_remote_origin_host_and_owner_repo()
    if not gh_cli._gh_auth_preflight_ok(corpus_host):
        print("pr-cost: gh auth status failed -- run `gh auth login` before pr-cost", file=sys.stderr)
        sys.exit(1)

    # gh auth and repo identity are account-independent, so they're resolved
    # once for the whole run rather than once per account below. redact_ordinals
    # is computed first so gh_cli._resolve_pinned_gh_repo's own mismatch-refusal
    # message has an ordinal to label with.
    redact_ordinals = scope._redaction_ordinals(roots)
    pinned_repo, repo_map = gh_cli._resolve_pinned_gh_repo(corpus_host, corpus_repo, ordinal=redact_ordinals[roots[0].resolve()])
    branch_map: dict[tuple[int, str], str] = {}  # shared across accounts; key already includes ordinal

    recorded = skipped_no_sentinel = skipped_other = 0
    rows_with_failed_cells: list[str] = []
    force_refused = False
    archive_refused = False
    for root_position, root in enumerate(roots):
        account_config_dir = root.parent
        ordinal = redact_ordinals[root.resolve()]
        archive_refusal = (
            archived_sessions.REFUSALS.get(account_archives[root_position].outcome) if account_archives else None
        )

        if archive_refusal is None:
            session_iter, scope_label = _resolve_pr_cost_scope(args, root, include_subagents=True)
            scope.print_resolved_scope("pr-cost", scope_label, [root])
            branch_totals, unbranched_agg = cost._compute_pr_cost_branch_totals(session_iter)
            print(
                f"pr-cost: {render._fmt_usd(sum(unbranched_agg['dollars'].values()))} across"
                f" {unbranched_agg['turn_count']} priced turns attributed to no branch at all"
                " (counted, not skipped, unlike `buckets`),"
                f" {unbranched_agg['invalid_usage_records']:,} further turns excluded for malformed usage",
                file=sys.stderr,
            )
            scope_found_no_priced_turn = not branch_totals and not unbranched_agg["turn_count"]
            if capture_scope == pr_cost_ledger._PR_COST_CAPTURE_SCOPE_REPO and scope_found_no_priced_turn:
                for_account = f" in account-{ordinal}" if all_accounts else ""
                print(
                    f"pr-cost: the repo scope found no priced turn{for_account} -- see docs/pr-cost.md",
                    file=sys.stderr,
                )
        else:
            # The archive skip below ends this account's step before anything reads its scan.
            branch_totals = {}

        ledger_path = pr_cost_ledger._pr_cost_ledger_path_or_exit("pr-cost", ordinal, account_config_dir)

        if not record:
            existing_rows: list[dict] = []
            if ledger_path.exists():
                try:
                    existing_rows = pr_cost_ledger._parse_pr_cost_ledger_file_text(ledger_path.read_text())
                except pr_cost_ledger._PrCostLedgerParseError as exc:
                    print(f"pr-cost: {exc}", file=sys.stderr)
                    sys.exit(1)
            _print_pr_cost_ledger_rows(existing_rows, ordinal, branch_map, repo_map)
            merged_prs = _lookup_merged_prs(corpus_host, pinned_repo, sorted(branch_totals))
            _print_pr_cost_uncaptured(
                branch_totals, merged_prs, existing_rows, corpus_host, pinned_repo, machine_label, ordinal, branch_map
            )
            continue

        try:
            pr_cost_recording_enabled = _config.config_enabled(
                "pr_cost_recording", config_dir_override=account_config_dir
            )
        except _config.ConfigSchemaEmptyError:
            # config-keys.psv was read successfully but produced zero
            # schema rows (see that class's own docstring) -- distinct
            # from the unreadable-file case below, which this file was
            # not.
            print(
                "pr-cost: --record found config-keys.psv empty or malformed"
                " (no parseable schema rows) -- see docs/pr-cost.md",
                file=sys.stderr,
            )
            sys.exit(1)
        except _config.ConfigSchemaRowTruncatedError:
            # pr_cost_recording's own row is present but truncated after an
            # earlier column (see that class's own docstring) -- a torn
            # schema row, not a renamed or typo'd key literal at this call
            # site.
            print(
                "pr-cost: --record found pr_cost_recording's config-keys.psv"
                " row truncated (partial stow-relink or interrupted git pull)"
                " -- see docs/pr-cost.md",
                file=sys.stderr,
            )
            sys.exit(1)
        except KeyError as exc:
            if _config.schema():
                # config-keys.psv parsed fine (schema() returned rows), so
                # this KeyError is a real unknown-key bug -- a renamed or
                # typo'd literal at this call site -- not the infrastructure
                # cause the message below assumes.
                print(f"pr-cost: --record: unknown config key {exc}", file=sys.stderr)
                sys.exit(1)
            # config-keys.psv itself was unreadable at the moment of this
            # call (see _config.py's module docstring) -- a partial
            # stow-relink or interrupted `git pull`, not a caller-side
            # key-name typo.
            print(
                "pr-cost: --record could not read config-keys.psv (partial stow-relink"
                " or interrupted git pull) -- see docs/pr-cost.md",
                file=sys.stderr,
            )
            sys.exit(1)
        if pr_cost_recording_enabled is None:
            # account_config_dir is always a concrete, already-resolved
            # directory here (root.parent) -- not expected to be reachable
            # in practice -- handled explicitly anyway so a future
            # account_config_dir computation change fails loud rather than
            # silently misreporting "not opted in".
            if all_accounts:
                print(
                    f"pr-cost: account-{ordinal}'s config directory could not be resolved --"
                    " skipped, see docs/pr-cost.md",
                    file=sys.stderr,
                )
                skipped_other += 1
                continue
            print(
                "pr-cost: --record could not resolve the Claude Code config directory --"
                " see docs/pr-cost.md",
                file=sys.stderr,
            )
            sys.exit(1)
        if not pr_cost_recording_enabled:
            if all_accounts:
                # account-N, not the resolved config dir, to avoid a
                # resolved home-rooted path in output -- same discipline as
                # the single-account refusal message below. Worded
                # generically ("not opted in"), not as a missing-sentinel-
                # file claim. Same rationale as pr-cost-export's identical
                # message: an explicit pr_cost_recording = false in
                # claude-config.toml reaches this branch with no sentinel
                # file involved at all.
                print(
                    f"pr-cost: account-{ordinal} is not opted in (pr_cost_recording) --"
                    " skipped, see docs/pr-cost.md",
                    file=sys.stderr,
                )
                skipped_no_sentinel += 1
                continue
            # Worded generically for the same reason as the all_accounts
            # branch above.
            print(
                "pr-cost: --record is not opted in (pr_cost_recording) --"
                " see docs/pr-cost.md",
                file=sys.stderr,
            )
            sys.exit(1)
        if ledger_common._ledger_path_is_git_tracked(ledger_path, "pr-cost"):
            # Always refused for pr-cost (not gated on multi-root, unlike the
            # weekly ledger's own check): these rows carry branch/repo data
            # the public weekly ledger's rows don't, so this ledger must
            # never live inside a git working tree, full stop.
            if all_accounts:
                print(
                    f"pr-cost: account-{ordinal}'s ledger path is inside a git working tree --"
                    " skipped, see docs/pr-cost.md",
                    file=sys.stderr,
                )
                skipped_other += 1
                continue
            print(
                "pr-cost: --record is refused when the ledger path is inside a git working tree --"
                " move PR_COST_LEDGER_PATH outside git, or drop --record",
                file=sys.stderr,
            )
            sys.exit(2)
        if archive_refusal is not None:
            print(
                f"pr-cost: account-{ordinal}: {archive_refusal.cause} -- skipped, {archived_sessions.DOC_POINTER}",
                file=sys.stderr,
            )
            skipped_other += 1
            archive_refused = True
            continue

        # Resolved only after the opt-in gate, the git-tracked refusal and the
        # archive skip above, so a run never creates a machine-id file for an
        # account that never opted in to --record or whose archive refused.
        # The refusal message names the account as account-N, not a resolved
        # path, because --all-accounts means account_config_dir isn't the
        # default ~/.claude the un-labeled convention would otherwise imply.
        machine_identity = ledger_common._resolve_machine_identity(
            "pr-cost",
            config_dir_override=account_config_dir,
            location_label=f"account-{ordinal}" if all_accounts else None,
        )

        # Read under this account's own write lock, immediately before the
        # warn call — matching _cost_ledger_report's own read-under-lock
        # symmetry. A read taken outside any lock could warn from a state a
        # concurrent writer has already superseded.
        # Known, accepted residual: the ledger write happens in a later,
        # separate per-branch lock, so a concurrent writer landing between
        # this lock's release and that lock's acquire still sees a stale
        # advisory warning.
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = ledger_path.with_name(ledger_path.name + ".lock")
        with open(lock_path, "w") as lock_f:
            pr_cost_ledger._acquire_pr_cost_ledger_lock(lock_f)
            try:
                try:
                    existing_rows = pr_cost_ledger._parse_pr_cost_ledger_file_text(ledger_path.read_text())
                except FileNotFoundError:
                    existing_rows = []
                except pr_cost_ledger._PrCostLedgerParseError as exc:
                    print(f"pr-cost: {exc}", file=sys.stderr)
                    sys.exit(1)
                ledger_common._warn_machine_identity_absent_from_ledger("pr-cost", machine_identity, existing_rows)
            finally:
                fcntl.flock(lock_f, fcntl.LOCK_UN)

        if target_pr is not None:
            target_head_branch = gh_cli._gh_lookup_pr_head_branch(corpus_host, pinned_repo, target_pr)
            if scope._branch_never_joins_a_pr(target_head_branch):
                print(
                    f"pr-cost: PR #{target_pr}'s head branch is a default-branch candidate, a detached HEAD or a"
                    " worktree-agent branch, which the ledger never joins -- refusing; see docs/pr-cost.md",
                    file=sys.stderr,
                )
                sys.exit(1)
            merged_prs = _lookup_merged_prs(corpus_host, pinned_repo, [target_head_branch])
            target_pr_data = next((pr for pr in merged_prs if pr["number"] == target_pr), None)
            if target_pr_data is None:
                print(f"pr-cost: PR #{target_pr} was not found among this repo's merged PRs", file=sys.stderr)
                sys.exit(1)
            if not _pr_is_joinable(target_pr_data):
                print(
                    f"pr-cost: PR #{target_pr} is cross-repository, which the ledger never records -- refusing;"
                    " see docs/pr-cost.md",
                    file=sys.stderr,
                )
                sys.exit(1)
            target_branches = [target_pr_data["headRefName"]]
        else:
            target_branches = sorted(branch_totals)
            merged_prs = _lookup_merged_prs(corpus_host, pinned_repo, target_branches)

        account_recorded_a_row = False
        round_scan = _AccountReviewRoundScan(args, root, ordinal if all_accounts else None)
        for branch in target_branches:
            branch_label = redaction._assign_root_scoped_redact_label("branch", ordinal, branch, branch_map)
            print(f"pr-cost: resolving branch {branch_label}...", file=sys.stderr)
            if scope._branch_never_joins_a_pr(branch):
                print(
                    "pr-cost:   this branch is a default-branch candidate, a detached HEAD or a worktree-agent"
                    " branch, which the ledger never joins -- skipped",
                    file=sys.stderr,
                )
                continue
            matches = _direct_headref_matches(branch, merged_prs)
            if not matches:
                print("pr-cost:   no merged PR found for this branch -- skipped", file=sys.stderr)
                continue
            joinable_matches = [pr for pr in matches if _pr_is_joinable(pr)]
            if not joinable_matches:
                print(
                    "pr-cost:   every merged PR for this branch is cross-repository, which the ledger never"
                    " records -- skipped",
                    file=sys.stderr,
                )
                continue

            skip_unrecordable = functools.partial(
                _skip_unrecordable_pr, agg=branch_totals.get(branch), existing_rows=existing_rows,
                corpus_host=corpus_host, pinned_repo=pinned_repo, machine_identity=machine_identity, force=force,
                window_days=window_days, now=now, exit_on_skip=target_pr is not None and not all_accounts,
            )
            # This skips no PR that the `gh pr view` call could make recordable.
            # A sole joinable PR is always the one the branch resolves to.
            if len(joinable_matches) == 1 and skip_unrecordable(joinable_matches[0], pr_cost_ledger._PR_COST_STATUS_OK):
                continue

            # A --pr target's branch comes from GitHub, not from this
            # account's scan, so under --all-accounts it can resolve
            # here even for an account whose own local corpus never
            # touched it; skip rather than fall through to a
            # zero-valued-agg row (single-account --pr N still writes
            # that row -- there is no other account to fall back to).
            if all_accounts and target_pr is not None and branch not in branch_totals:
                print(
                    f"pr-cost:   account-{ordinal} has no local corpus activity in this run's scope for this"
                    " branch -- skipped",
                    file=sys.stderr,
                )
                continue

            enrichment_by_pr_number: dict[int, dict] = {}
            for pr in joinable_matches:
                print(f"pr-cost:   enriching PR #{pr['number']}...", file=sys.stderr)
                enrichment_by_pr_number[pr["number"]] = _gh_pr_view_enrichment(corpus_host, pinned_repo, pr["number"])

            resolved_pr, join_confidence = _resolve_branch_pr(branch, joinable_matches, enrichment_by_pr_number, plan_glob)
            if resolved_pr is None:
                print(
                    "pr-cost:   ambiguous branch-to-PR match (ties unresolved after SHA-overlap"
                    " and mergedAt comparison) -- skipped",
                    file=sys.stderr,
                )
                continue
            if len(matches) > 1:
                # A cross-repository PR used this head name too, so the name was reused and the join stays low.
                join_confidence = pr_cost_ledger._PR_COST_JOIN_CONFIDENCE_LOW

            enrichment = enrichment_by_pr_number[resolved_pr["number"]]

            if skip_unrecordable(resolved_pr, pr_cost_ledger._PR_COST_STATUS_OK):
                continue
            # The round pass can outlast the ledger lock timeout, so it runs here, before the per-branch lock.
            if branch in branch_totals:
                round_scan.ensure_run()

            ledger_path.parent.mkdir(parents=True, exist_ok=True)
            lock_path = ledger_path.with_name(ledger_path.name + ".lock")
            with open(lock_path, "w") as lock_f:
                pr_cost_ledger._acquire_pr_cost_ledger_lock(lock_f)
                try:
                    try:
                        current_rows = pr_cost_ledger._parse_pr_cost_ledger_file_text(ledger_path.read_text())
                    except FileNotFoundError:
                        current_rows = []
                    except pr_cost_ledger._PrCostLedgerParseError as exc:
                        print(f"pr-cost: {exc}", file=sys.stderr)
                        sys.exit(1)

                    already = pr_cost_ledger._latest_pr_cost_row(
                        current_rows, corpus_host, pinned_repo, resolved_pr["number"], machine_identity
                    )
                    overwrite_captured = force or _reproduces_older_rule_row(
                        already, branch_totals.get(branch), pr_cost_ledger._PR_COST_STATUS_OK,
                    )
                    # Reached when another recorder lands this PR's row after the hint read.
                    if already is not None and not overwrite_captured:
                        _print_already_captured(resolved_pr["number"], machine_identity, already["capture_scope"])
                        if target_pr is not None and not all_accounts:
                            sys.exit(1)
                        continue

                    if branch not in branch_totals and branch_totals:
                        # branch_totals non-empty but missing this exact key means the account
                        # saw local activity under some other branch name -- distinct from
                        # genuine branch-idle (branch_totals empty), which is a legitimate
                        # zero-cost case that must not warn.
                        print(
                            f"pr-cost:   PR #{resolved_pr['number']}'s branch has no matching"
                            " local corpus activity, but this account's scan attributed activity"
                            f" to {len(branch_totals)} other branch(es) -- this row may"
                            " under-report if the branch was renamed or its sessions sit outside this run's scope;"
                            " investigate locally with `cost --branches <branch>`",
                            file=sys.stderr,
                        )
                    agg = branch_totals.get(branch) or cost._new_pr_cost_agg()
                    # A wall clock stepped back past the superseded row's captured_at leaves that row the latest,
                    # so each plain --record re-appends until the clock passes that stamp.
                    captured_at = _iso_utc_seconds(datetime.now(UTC))
                    if branch not in branch_totals:
                        rounds_absence: str | None = _ABSENCE_NO_LOCAL_ACTIVITY
                    elif round_scan.failed:
                        rounds_absence = _ABSENCE_PASS_FAILED
                    else:
                        rounds_absence = None
                    review_rounds_cell, rounds_absence, rounds_build_error_class = _review_rounds_cell_outcome(
                        None if rounds_absence else round_scan.rounds_by_branch.get(branch, []),
                        rounds_absence, resolved_pr["mergedAt"],
                    )
                    new_row = _new_pr_cost_row(
                        host=corpus_host, pinned_repo=pinned_repo, pr=resolved_pr, branch=branch, agg=agg,
                        enrichment=enrichment, join_confidence=join_confidence, status=pr_cost_ledger._PR_COST_STATUS_OK,
                        machine=machine_identity, captured_at=captured_at,
                        supersedes=(already["captured_at"] if already else ""),
                        plan_glob=plan_glob, risk_globs=risk_globs, ordinal=ordinal, branch_map=branch_map,
                        review_rounds_cell=review_rounds_cell, review_rounds_absence=rounds_absence,
                        capture_scope=capture_scope,
                    )
                    # A failed check degrades this row to an empty cell instead of costing its scalars or the run's
                    # remaining branches; the loop reports it after the write.
                    failed_breakdown_check: _ModelBreakdownCheckError | None = None
                    try:
                        _check_model_breakdown_cell(new_row["model_breakdown"], new_row)
                    except _ModelBreakdownCheckError as exc:
                        failed_breakdown_check = exc
                        new_row["model_breakdown"] = None
                    if overwrite_captured and already is not None:
                        refusal_reason = _review_rounds_force_refusal(
                            already["review_rounds"], review_rounds_cell, rounds_absence, rounds_build_error_class,
                            prior_capture_scope=already["capture_scope"], new_capture_scope=capture_scope,
                        )
                        if refusal_reason is None and not force and failed_breakdown_check is not None:
                            refusal_reason = f"the per-model breakdown failed its {failed_breakdown_check.rule} check"
                        if refusal_reason is not None:
                            if force:
                                print(
                                    f"pr-cost:   PR #{resolved_pr['number']} for machine={machine_identity}: refusing --force"
                                    f" -- the new row would lose captured review rounds ({refusal_reason});"
                                    " see docs/pr-cost.md",
                                    file=sys.stderr,
                                )
                            else:
                                # A skipped row stays below the rule, so every plain --record retries it and pays one round scan.
                                print(
                                    f"pr-cost:   PR #{resolved_pr['number']} for machine={machine_identity}:"
                                    f" refusing to re-record ({refusal_reason}); see docs/pr-cost.md",
                                    file=sys.stderr,
                                )
                            if target_pr is not None and not all_accounts:
                                sys.exit(1)
                            if force:
                                force_refused = True
                            continue
                    try:
                        updated_rows = pr_cost_ledger._append_pr_cost_ledger_row(
                            current_rows, new_row, already, overwrite_captured,
                        )
                    except ValueError as exc:
                        print(f"pr-cost: {exc}", file=sys.stderr)
                        sys.exit(1)
                    try:
                        ledger_was_upgraded = pr_cost_ledger._write_pr_cost_ledger_file(ledger_path, updated_rows)
                    except pr_cost_ledger._PrCostLedgerParseError as exc:
                        print(f"pr-cost: {exc}", file=sys.stderr)
                        sys.exit(1)
                finally:
                    fcntl.flock(lock_f, fcntl.LOCK_UN)
            existing_rows = updated_rows
            account_recorded_a_row = True
            print(f"pr-cost: recorded PR #{resolved_pr['number']} / {machine_identity}")
            if ledger_was_upgraded:
                ledger_label = f"account-{ordinal}'s ledger" if all_accounts else "the ledger"
                print(
                    f"pr-cost: upgraded {ledger_label} to the current header -- older claude-config checkouts"
                    " refuse this file until they are updated, and there is no supported downgrade; see"
                    " docs/pr-cost.md in the claude-config repo",
                    file=sys.stderr,
                )
            failed_columns: list[str] = []
            if failed_breakdown_check is not None:
                print(
                    f"pr-cost:   PR #{resolved_pr['number']}: per-model breakdown failed its {failed_breakdown_check.rule}"
                    f" check ({failed_breakdown_check.cause}) -- recorded the row without it;"
                    " see docs/pr-cost.md",
                    file=sys.stderr,
                )
                failed_columns.append("model_breakdown")
            rounds_degrade_reason = _review_rounds_degrade_reason(rounds_absence, rounds_build_error_class)
            if rounds_degrade_reason is not None:
                print(
                    f"pr-cost:   PR #{resolved_pr['number']}: review rounds {rounds_degrade_reason}"
                    " -- recorded the row without them; see docs/pr-cost.md",
                    file=sys.stderr,
                )
                failed_columns.append("review_rounds")
            if failed_columns:
                rows_with_failed_cells.append(
                    _failed_cells_count_entry(resolved_pr["number"], failed_columns, ordinal if all_accounts else None)
                )

        if account_recorded_a_row:
            recorded += 1  # counts accounts that wrote a row, not total rows written
        elif all_accounts:
            # Covers every branch-loop skip reason (no PR match, ambiguous
            # match, already captured, asof-window, not-in-corpus) in one
            # place, so an account with zero recorded rows is never absent
            # from all three summary counters below.
            skipped_other += 1

    if record and all_accounts:
        print(
            f"pr-cost: recorded {recorded} of {len(roots)} declared accounts"
            f" ({skipped_no_sentinel} not opted in, {skipped_other} skipped)"
        )
    if rows_with_failed_cells:
        print(
            f"pr-cost: {len(rows_with_failed_cells)} row(s) recorded with failed cells"
            f" ({', '.join(rows_with_failed_cells)}); those rows are valid -- once the cause is fixed, re-capture each"
            " with --record --force --pr N and this run's scope and account flags, only while every session of that PR"
            " is still inside cleanupPeriodDays (see docs/pr-cost.md)",
            file=sys.stderr,
        )
    if rows_with_failed_cells or force_refused or archive_refused:
        sys.exit(1)


def _add_pr_cost_subparser(subparsers: argparse._SubParsersAction) -> None:
    p_pr_cost = subparsers.add_parser(
        "pr-cost",
        help=(
            "Per-PR AI-tooling dollar cost, joined against PR size/rework/review-surface via"
            " gh. Default: list uncaptured merged PRs with activity in this repo's worktrees, removed ones included."
            " --record durably appends one row per captured PR to the pr-cost ledger (see"
            " PR_COST_LEDGER_PATH). Always redacted -- no --no-redact escape hatch. Requires gh."
        ),
    )
    scope._add_project_scope_args(
        p_pr_cost,
        this_repo_help=(
            "Scope to this repo's own worktrees, removed ones included -- pr-cost's default (see docs/pr-cost.md)."
        ),
        repo_scope_default=True,
        projects_help=(
            "Project-dir glob. Default: this repo's own worktrees, removed ones included. An explicit glob, *"
            " included, reads every project directory it matches, and the rows it records carry capture_scope=glob"
            " (see docs/pr-cost.md § \"`--record`'s capture\", which also says which branch names a glob sends to"
            " GitHub)."
        ),
    )
    scope._add_extra_config_dirs_arg(
        p_pr_cost,
        "Additional Claude Code config directory to scan (repeatable). pr-cost refuses"
        " (exit 2) whenever more than one root resolves, unless --all-accounts is given --"
        " see docs/pr-cost.md.",
    )
    p_pr_cost.add_argument(
        "--all-accounts", action="store_true",
        help=(
            "Scan every declared account in one run instead of refusing when more than one root"
            " resolves. Each account's own pr_cost_recording config key still individually"
            " gates whether that account's row is recorded -- see docs/pr-cost.md."
        ),
    )
    p_pr_cost.add_argument(
        "--record", action="store_true",
        help=(
            "Capture ledger rows for eligible merged PRs. Requires the pr_cost_recording config key"
            " to resolve true (set via ./install.sh or claude-config.toml; legacy-file fallback: docs/config-file.md)."
        ),
    )
    p_pr_cost.add_argument(
        "--pr", type=int, metavar="N",
        help="With --record, select PR N's head branch instead of every branch with local corpus activity. Read mode ignores it.",
    )
    p_pr_cost.add_argument(
        "--machine-label", metavar="LABEL",
        help=(
            "Narrow read mode's uncaptured-PR listing to one machine: ^[a-z0-9]{1,8}$. Refused"
            " (exit 1) together with --record -- machine identity is generated and persisted"
            " automatically there; see docs/pr-cost.md."
        ),
    )
    p_pr_cost.add_argument(
        "--force", action="store_true",
        help=(
            "With --record and --pr, append a correcting row for an already-captured PR instead of refusing."
            " A row captured with --projects, or before capture scope was recorded, needs the same --projects"
            " (--projects '*' for the latter), or the new row is scoped to this repo."
        ),
    )
    p_pr_cost.add_argument(
        "--asof-window-days", type=float, metavar="DAYS",
        help=(
            "Close-out window before a merged PR is eligible for capture (default:"
            f" {_PR_COST_ASOF_WINDOW_DAYS_DEFAULT:g}, a provisional placeholder -- see docs/pr-cost.md)."
        ),
    )
    p_pr_cost.add_argument(
        "--plan-file-glob", metavar="GLOB",
        help=(
            "Glob checked against a PR's added files for the plan-slug join cross-check"
            f" (default: {_DEFAULT_PR_COST_PLAN_FILE_GLOB!r})."
        ),
    )
    p_pr_cost.add_argument(
        "--risk-surface-glob", action="append", dest="risk_surface_globs", metavar="GLOB",
        help=(
            "Glob pattern considered risk surface for the risk_surface_flag proxy (repeatable;"
            " replaces the claude-config defaults entirely when given)."
        ),
    )
    p_pr_cost.set_defaults(func=cmd_pr_cost)
