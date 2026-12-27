#!/usr/bin/env python3
"""Labelled findings replay check: asks a model, under one rule text, whether each finding in
evals/fixtures/labelled-findings/records.json should be fixed in its pull request, and prints how the answers compare
with each finding's hand label. It sets no pass bar. Compare two runs, one on the rule before a change and one after.
evals/README.md's "Labelled findings replay check" section holds the usage.
A dry run unless `--execute` is given. A run launches from the calling shell, so it uses that shell's account, with
git's local variables, `CLAUDECODE` and `CLAUDE_CODE_EFFORT_LEVEL` removed and attachments and tools turned off. Each
answered call prints its full reply, so only public rule text belongs in `--rule-file`.

Exit status:
  0  every call got a reply, whatever the answers say.
  1  a call failed or timed out. The report still prints.
  2  the run was refused or stopped, with a one-line reason on stderr and no report. The causes are a failed preflight
     check, an unreadable or non-UTF-8 rule file, a session that offered or used a tool, and a hook that blocked the
     prompt. Any other I/O error also ends the run with exit 2 and prints its class name.

  - A finding is undecided when its parsed verdicts tie, or when none of its calls gave a parsed verdict.
  - A resolved-model count above 1 means the run mixed models, so a comparison that uses it is not valid.
  - A failed call prints no CLI text. Run `claude -p` by hand in the same shell to see the error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import measure_subagent_model_resolution as msmr
import review_marks_store as store
from replay_bench import account as account_mod
from review_bench.runner import HarnessInvalidatedError
from run_review_marks import (
    ATTACHMENTS_OFF,
    DEFAULT_TIMEOUT_S,
    EFFORT_LEVEL_VARIABLE,
    FRAME,
    ToolAccessError,
    _check_cli_version,
    _LaunchRefusedError,
    _positive_int,
    build_model_command,
    call_model,
)
from run_skill_evals import BlockedPromptError, build_disposition_prompt
from score_review_marks import ArmResults

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "labelled-findings" / "records.json"
EXPECTED_MARK_BY_LABEL = {
    "fix in this PR": store.MARK_FIX,
    "non-blocking FYI": store.MARK_NOT,
    "should not be raised": store.MARK_NOT,
}
AGREES, DIFFERS, UNDECIDED = "agrees", "differs", "undecided"
NOT_RECORDED = "not recorded, apart from what the excerpt shows"
REPORT_TITLE = "labelled findings replay"


@dataclass(frozen=True)
class RecordRow:
    record_id: str
    label: str
    expected_mark: str
    fix_count: int
    not_count: int
    result: str


@dataclass
class _Calls:
    verdicts: dict[str, list[str]]
    resolved_models: set = field(default_factory=set)
    unanswered: int = 0


def build_prompt(record: Mapping[str, str], rule_text: str) -> str:
    """Sends `FRAME` unchanged, because the stored review-marks arms are tied to its bytes. The two sections that
    the fixture cannot fill say so, and `FRAME` still names them."""
    scenario = "\n\n".join((
        f"Finding:\n{record['description']}",
        f"Cited location: {NOT_RECORDED}",
        f"Excerpt of the reviewed file:\n{record['excerpt']}",
        f"Diff hunks near the cited lines: {NOT_RECORDED}",
    ))
    return build_disposition_prompt(FRAME, scenario, rule_text)


def _child_environment() -> dict[str, str]:
    environment = msmr.environment_without_git_local_vars()
    for name in ("CLAUDECODE", EFFORT_LEVEL_VARIABLE):
        environment.pop(name, None)
    return {**environment, **ATTACHMENTS_OFF}


def _launchable_claude(environment: Mapping[str, str], *, cwd: Path) -> str | None:
    """The `claude` to launch, or None after printing why the run is refused."""
    try:
        account_mod.refuse_unsafe_path(os.environ)
        claude = shutil.which("claude", path=os.environ["PATH"])
        if claude is None:
            raise _LaunchRefusedError("claude is not on PATH")
        _check_cli_version(claude, environment, cwd=cwd)
    except (HarnessInvalidatedError, _LaunchRefusedError) as exc:
        print(exc, file=sys.stderr)
        return None
    return claude


def _make_calls(
    records: Sequence[Mapping[str, str]], rule_text: str, *, model: str, reps: int, claude: str,
    environment: Mapping[str, str], cwd: Path,
) -> _Calls | None:
    """None when a session offered a tool or a hook blocked the prompt, after printing the stop."""
    prompts = {record["id"]: build_prompt(record, rule_text) for record in records}
    command = build_model_command(claude, model)
    calls = _Calls(verdicts={record["id"]: [] for record in records})
    total = len(records) * reps
    number = 0
    for rep in range(1, reps + 1):
        for record in records:
            number += 1
            record_id = record["id"]
            try:
                outcome = call_model(command, prompts[record_id], env=environment, cwd=cwd, timeout_s=DEFAULT_TIMEOUT_S)
            except (ToolAccessError, BlockedPromptError) as exc:
                reason = (
                    "the model session offered or used a tool" if isinstance(exc, ToolAccessError)
                    else "a hook blocked the claude -p prompt"
                )
                print(f"stopped at {record_id} rep {rep}: {reason}", file=sys.stderr)
                return None
            status = outcome["status"]
            prefix = f"[{number}/{total}] {record_id} rep {rep}: {status}"
            if status in store.ANSWERED_STATUSES:
                calls.resolved_models.add(outcome["resolved_model"])
                if outcome["verdict"] is not None:
                    calls.verdicts[record_id].append(outcome["verdict"])
                print(f"{prefix}\n{outcome['output']}", flush=True)
            else:
                calls.unanswered += 1
                print(f"{prefix}, exit {outcome['exit_status']}", flush=True)
    return calls


def _build_rows(records: Sequence[Mapping[str, str]], verdicts: Mapping[str, list[str]]) -> list[RecordRow]:
    arm = ArmResults(name="labelled-findings", verdicts=dict(verdicts))
    rows = []
    for record in records:
        record_id, label = record["id"], record["label"]
        expected_mark = EXPECTED_MARK_BY_LABEL[label]
        majority = arm.majority(record_id)
        result = UNDECIDED if majority is None else AGREES if majority == expected_mark else DIFFERS
        votes = Counter(verdicts[record_id])
        rows.append(RecordRow(
            record_id, label, expected_mark, votes[store.MARK_FIX], votes[store.MARK_NOT], result,
        ))
    return rows


def _print_report(rows: Sequence[RecordRow], *, model: str, resolved_model_count: int, reps: int, rule_sha256: str) -> None:
    print(REPORT_TITLE)
    print(f"requested model: {model}")
    print(f"resolved models: {resolved_model_count}")
    print(f"reps: {reps}")
    print(f"rule file sha256: {rule_sha256[:12]}")
    print()
    for row in rows:
        print(
            f"{row.record_id} | {row.label} | expects {row.expected_mark} | "
            f"fix {row.fix_count}, not {row.not_count} | {row.result}"
        )


def run_check(arguments: argparse.Namespace) -> tuple[int, list[RecordRow]]:
    """The exit status and the report's rows. The rows are empty when the run is a dry run, refused or stopped."""
    rule_bytes = arguments.rule_file.read_bytes()
    rule_text = rule_bytes.decode("utf-8")
    records = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    print(f"model calls planned: {len(records) * arguments.reps}")
    if not arguments.execute:
        print("dry run: no model call made; add --execute to run")
        return 0, []
    environment = _child_environment()
    with tempfile.TemporaryDirectory(prefix="labelled-findings-") as empty_directory:
        claude = _launchable_claude(environment, cwd=Path(empty_directory))
        if claude is None:
            return 2, []
        calls = _make_calls(
            records, rule_text, model=arguments.model, reps=arguments.reps, claude=claude, environment=environment,
            cwd=Path(empty_directory),
        )
    if calls is None:
        return 2, []
    rows = _build_rows(records, calls.verdicts)
    _print_report(
        rows, model=arguments.model, resolved_model_count=len(calls.resolved_models), reps=arguments.reps,
        rule_sha256=hashlib.sha256(rule_bytes).hexdigest(),
    )
    return (1 if calls.unanswered else 0), rows


def parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rule-file", required=True, type=Path, help="rule text the model applies")
    parser.add_argument("--model", required=True, help="a full model ID, so that two runs name the same model")
    parser.add_argument("--reps", type=_positive_int, default=1, help="calls per finding (default 1)")
    parser.add_argument("--execute", action="store_true", help="make model calls; without it, only print the count")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = parse_arguments(argv)
    try:
        status, _rows = run_check(arguments)
    except (OSError, UnicodeDecodeError) as exc:
        # An error's own text can hold a path.
        print(type(exc).__name__, file=sys.stderr)
        return 2
    return status


if __name__ == "__main__":
    sys.exit(main())
