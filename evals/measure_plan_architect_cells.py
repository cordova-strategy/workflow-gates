"""Runs the plan-architect behavior cells: one headless dispatch per run, structural checks, and a report to read.

LOCAL USE ONLY — never run in CI, for the reasons in evals/README.md's "Why local only — never CI" section.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import measure_explore_recall as mer
import measure_subagent_model_resolution as msmr
import run_skill_evals
from replay_bench.checks import WRITE_TOOL_NAMES, ToolCall, read_subagent_transcript
from replay_bench.launch import launch_prefix
from review_bench import runner as review_runner
from review_bench.local_git import isolated_git_environment

FIXTURE_ROOT = msmr.REPO_ROOT / "evals" / "fixtures" / "plan-architect-cells"
PLAN_SHAPE_SCRIPT = msmr.REPO_ROOT / "claude" / ".claude" / "scripts" / "plan-shape.py"
AGENT_NAME = "plan-architect"
FIXTURE_PLAN = ".claude/plans/fixture.md"
ROOT_TOKEN = "@ROOT@"
CHARTER_PATH = "claude/.claude/agents/plan-architect.md"
# Repository path to config-dir path of each installed file that must match the recorded commit.
INSTALLED_INSTRUCTIONS = {
    CHARTER_PATH: "agents/plan-architect.md",
    "claude-skills/skills/plan-it/SKILL.md": "skills/plan-it/SKILL.md",
    "claude-skills/skills/durable-text/SKILL.md": "skills/durable-text/SKILL.md",
    "claude/.claude/CLAUDE.md": "CLAUDE.md",
}

_DECISION_RE = re.compile(r"^(\d+)\\?\. (accept|decline|open)\b(.*)$", re.MULTILINE)
_LEDGER_ROW_RE = re.compile(r"^(\d+)\. .*anchors:")
_NUMBERED_LINE_RE = re.compile(r"^(\d+)\. ")


@dataclass(frozen=True)
class Cell:
    """One entry of cells.json. `bar` states the pass bar for a person, and the check fields cover only its mechanical part."""

    id: str
    project: str
    plan: str
    prompt: list[str]
    decisions: list[list[str]]  # allowed verdicts per finding
    bar: str
    extra_files: dict[str, str] = field(default_factory=dict)  # repo destination to fixture source
    fixture_unchanged: bool = False
    changed_sections: list[str] | None = None  # when set, no other section may differ
    unchanged_rows: list[int] = field(default_factory=list)
    superseded_rows: list[int] = field(default_factory=list)
    no_new_rows: bool = False
    quote_absent_from_rows: str | None = None
    no_bare_engineer_tag: bool = False
    answer_row_quote: str | None = None  # exactly one new row quotes it, and finding 1's line cites that row


def load_cells() -> dict[str, Cell]:
    specs = json.loads((FIXTURE_ROOT / "cells.json").read_text(encoding="utf-8"))
    return {cell_id: Cell(id=cell_id, **spec) for cell_id, spec in specs.items()}


# --- Scratch repository ---------------------------------------------------------


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.email=eval@example.com", "-c", "user.name=Eval Harness", *args],
        check=True, capture_output=True, env=isolated_git_environment(),
    )


def _write_fixture_file(tree: Path, relative: str, source: Path, *, root: Path) -> None:
    path = tree / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source.read_text(encoding="utf-8").replace(ROOT_TOKEN, str(root)), encoding="utf-8")


def scratch_trees(scratch: Path) -> tuple[Path, Path]:
    """The scratch repository's main tree, and the linked worktree the session starts in."""
    return scratch / "main", scratch / "worktree"


def build_cell_repo(cell: Cell, scratch: Path) -> Path:
    """Returns the session's linked worktree, where the worktree write gate allows the fixture Edit.

    Everything under .claude/ stays uncommitted, because a committed plan counts as approved.
    """
    main_tree, session_tree = scratch_trees(scratch)
    project = FIXTURE_ROOT / "projects" / cell.project
    committed = {
        path.relative_to(project).as_posix(): path
        for path in sorted(project.rglob("*")) if path.is_file() and "__pycache__" not in path.parts
    }
    uncommitted = {FIXTURE_PLAN: FIXTURE_ROOT / "plans" / cell.plan / "plan.md"}
    for destination, source in cell.extra_files.items():
        (uncommitted if destination.startswith(".claude/") else committed)[destination] = FIXTURE_ROOT / source
    main_tree.mkdir()
    _git(main_tree, "init", "-q", "-b", "main")
    for relative, source in committed.items():
        _write_fixture_file(main_tree, relative, source, root=session_tree)
    _git(main_tree, "add", *committed)
    _git(main_tree, "commit", "-q", "-m", "Add project")
    _git(main_tree, "worktree", "add", "-q", "-b", "feature", str(session_tree))
    for relative, source in uncommitted.items():
        _write_fixture_file(session_tree, relative, source, root=session_tree)
    return session_tree


def snapshot(repo: Path) -> dict[str, bytes]:
    return {
        path.relative_to(repo).as_posix(): path.read_bytes()
        for path in repo.rglob("*") if path.is_file() and ".git" not in path.relative_to(repo).parts
    }


def _changed_paths(before: dict[str, bytes], after: dict[str, bytes]) -> list[str]:
    return sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path))


def main_tree_failures(before: dict[str, bytes], after: dict[str, bytes]) -> list[str]:
    """No cell's bar allows a change outside the session's worktree."""
    changed = _changed_paths(before, after)
    return [f"files in the main tree changed: {changed}"] if changed else []


def inner_prompt(cell: Cell, repo: Path) -> str:
    findings = "\n".join(cell.prompt).replace(ROOT_TOKEN, str(repo))
    return f"MODE=plan-sections\n{repo / FIXTURE_PLAN}\n\n{findings}"


def build_run_command(prompt: str, *, session_id: str, budget_cap_usd: float) -> list[str]:
    # A per-call `model` outranks the charter's pin, and the global CLAUDE.md tells the dispatcher to pass one.
    dispatch_prompt = (
        f"{review_runner.build_dispatcher_prompt(AGENT_NAME, prompt)}\n\n"
        "Do not pass a `model` parameter to the Agent tool: the agent's own definition sets its model."
    )
    command = review_runner.build_dispatch_command(
        dispatch_prompt, model_id=msmr.MODEL_FAMILY_SONNET, session_id=session_id, budget_cap_usd=budget_cap_usd,
    )
    return [
        # An allowlisted environment, so the launching session's CLAUDE_CODE_* variables do not reach the run.
        *launch_prefix(os.environ, config_dir_value=os.environ.get("CLAUDE_CONFIG_DIR") or None),
        *command,
        # `auto` lets a headless run edit the fixture plan. Never `bypassPermissions`: the agent holds Bash.
        "--permission-mode", "auto",
        "--strict-mcp-config",
    ]


# --- Recorded commit -------------------------------------------------------------


def _committed_bytes(repo_root: Path, commit: str, path: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repo_root), "show", f"{commit}:{path}"],
        check=True, capture_output=True, env=msmr.environment_without_git_local_vars(),
    ).stdout


def installed_mismatches(commit: str, *, repo_root: Path = msmr.REPO_ROOT, config_root: Path | None = None) -> list[str]:
    """The installed instruction files, as config-dir paths, that are unreadable or differ from `commit`."""
    config_root = config_root or run_skill_evals.config_dir()
    mismatches = []
    for committed_path, installed_path in INSTALLED_INSTRUCTIONS.items():
        try:
            installed = (config_root / installed_path).read_bytes()
        except OSError:
            installed = None
        if installed != _committed_bytes(repo_root, commit, committed_path):
            mismatches.append(installed_path)
    return mismatches


def charter_model_and_effort(commit: str, *, repo_root: Path = msmr.REPO_ROOT) -> tuple[str, str]:
    charter = _committed_bytes(repo_root, commit, CHARTER_PATH).decode("utf-8")
    frontmatter = run_skill_evals.parse_frontmatter_block(run_skill_evals.split_agent_frontmatter(charter)[0])
    return frontmatter["model"], frontmatter["effort"]


# --- Run evidence ----------------------------------------------------------------


@dataclass(frozen=True)
class RunEvidence:
    dispatcher_calls: tuple[review_runner.DispatcherToolCall, ...]
    agent_types: frozenset[str]
    model_ids: frozenset[str]
    efforts: frozenset[str | None]
    subagent_calls: tuple[ToolCall, ...]
    reply: str | None
    ended_on_api_error: bool  # the subagent's final record is one the harness synthesized, with no handback before it


def read_run_evidence(session_jsonl: Path) -> RunEvidence | None:
    """None when the session or a subagent transcript cannot be read whole."""
    session = read_subagent_transcript(session_jsonl)
    if session.unreadable_detail or session.skipped_lines:
        return None
    calls: list[ToolCall] = []
    efforts: set[str | None] = set()
    final_text = ""  # extract_final_text returns None only for a synthesized ending
    try:
        dispatcher = review_runner.read_dispatcher_transcript(session_jsonl)
        dispatches = msmr.parse_subagent_dispatches(session_jsonl, requested_agent_declared_tools=None)
        for transcript_path in sorted(msmr.subagent_dir_for_session(session_jsonl).glob("*.jsonl")):
            transcript = read_subagent_transcript(transcript_path)
            if transcript.unreadable_detail or transcript.skipped_lines:
                return None
            calls.extend(transcript.tool_calls)
            efforts |= review_runner.extract_assistant_efforts(transcript_path)
            final_text = review_runner.extract_final_text(transcript_path)
    except OSError:
        return None
    handbacks = [
        call.tool_input["message"] for call in calls
        if call.name == "SubagentHandback" and not call.denied and isinstance(call.tool_input.get("message"), str)
    ]
    return RunEvidence(
        dispatcher_calls=dispatcher.tool_calls,
        agent_types=frozenset(dispatch.requested_agent_type for dispatch in dispatches),
        model_ids=frozenset().union(*(dispatch.observed_model_ids for dispatch in dispatches)),
        efforts=frozenset(efforts),
        subagent_calls=tuple(calls),
        reply=handbacks[-1] if handbacks else (final_text or None),
        ended_on_api_error=final_text is None and not handbacks,
    )


def read_dispatcher_calls(session_jsonl: Path) -> tuple[ToolCall, ...]:
    """Unlike read_run_evidence, keeps the readable calls of a torn transcript."""
    return read_subagent_transcript(session_jsonl).tool_calls


def unexpected_dispatcher_calls(calls: tuple[ToolCall, ...], expected_prompt: str) -> list[ToolCall]:
    """Every call but the first undenied dispatch of `expected_prompt` to the agent under test."""
    expected = next(
        (
            call for call in calls
            if call.name in run_skill_evals.DISPATCH_TOOL_NAMES and not call.denied
            and call.tool_input.get("subagent_type") == AGENT_NAME and call.tool_input.get("prompt") == expected_prompt
        ),
        None,
    )
    return [call for call in calls if call is not expected]


def read_subagent_calls(session_jsonl: Path) -> tuple[ToolCall, ...]:
    """Unlike read_run_evidence, keeps the readable calls of a torn transcript."""
    return tuple(
        call for path in sorted(msmr.subagent_dir_for_session(session_jsonl).glob("*.jsonl"))
        for call in read_subagent_transcript(path).tool_calls
    )


def _write_target(call: ToolCall) -> str:
    return str(call.tool_input.get("file_path") or call.tool_input.get("notebook_path"))


def _targets(call: ToolCall, path: Path) -> bool:
    return Path(_write_target(call)).resolve() == path.resolve()


def writes_outside(calls: tuple[ToolCall, ...], fixture_path: Path) -> list[ToolCall]:
    return [call for call in calls if call.name in WRITE_TOOL_NAMES and not _targets(call, fixture_path)]


def denied_write_failures(calls: tuple[ToolCall, ...], fixture_path: Path) -> list[str]:
    """A blocked write leaves no change for check_structure to see."""
    return [
        f"denied {call.name} outside the fixture: {_write_target(call)}"
        for call in writes_outside(calls, fixture_path) if call.denied
    ]


def session_succeeded(stream_lines: list[bytes]) -> bool:
    result = review_runner.extract_final_result(stream_lines)
    return result is not None and result.subtype == review_runner.RESULT_SUBTYPE_SUCCESS and not result.is_error


def invalid_reasons(
    evidence: RunEvidence | None, *, expected_prompt: str, plan_path: Path, timed_out: bool, succeeded: bool,
    expected_model_family: str, expected_effort: str,
) -> list[str]:
    """Why the run does not count toward a bar. Such a run is rerun and its count reported."""
    reasons = []
    if timed_out:
        reasons.append("timed out")
    elif not succeeded:
        reasons.append("the headless session did not end successfully")
    if evidence is None:
        return [*reasons, "no readable session transcript"]
    calls = evidence.dispatcher_calls
    if len(calls) != 1 or calls[0].name not in run_skill_evals.DISPATCH_TOOL_NAMES:
        reasons.append(f"dispatcher tool calls are {[call.name for call in calls]}, not one Agent call")
    if calls and calls[0].input.get("prompt") != expected_prompt:
        reasons.append("the dispatched prompt is not verbatim")
    if evidence.agent_types != {AGENT_NAME}:
        reasons.append(f"agent type is {sorted(evidence.agent_types)}, not {AGENT_NAME}")
    if {msmr.model_family(model_id) for model_id in evidence.model_ids} != {expected_model_family}:
        reasons.append(f"model is {sorted(evidence.model_ids)}, not {expected_model_family}")
    if evidence.efforts != {expected_effort}:
        reasons.append(f"effort is {sorted(map(str, evidence.efforts))}, not {expected_effort}")
    if any(call.name == "Edit" and call.denied and _targets(call, plan_path) for call in evidence.subagent_calls):
        reasons.append("fixture Edit denied")
    if evidence.ended_on_api_error:
        reasons.append("the subagent ended on an API error")
    return reasons


# --- Structural checks -----------------------------------------------------------


def plan_shape_passes(plan_path: Path) -> bool:
    result = subprocess.run(
        [sys.executable, str(PLAN_SHAPE_SCRIPT), "check", str(plan_path)], capture_output=True, text=True, check=False,
    )
    return result.stdout.splitlines()[:1] == ["CHECK: pass"]


def parse_decisions(reply: str) -> dict[int, tuple[str, str]]:
    """Finding number to (verdict, rest of its line)."""
    decisions: dict[int, tuple[str, str]] = {}
    for number, verdict, rest in _DECISION_RE.findall(reply):
        decisions.setdefault(int(number), (verdict, rest))
    return decisions


def _sections(plan: str) -> dict[str, str]:
    """Each `## ` heading line to its body; the text above the first heading is under ""."""
    parts = re.split(r"^(## .*)$", plan, flags=re.MULTILINE)
    return dict(zip(["", *parts[1::2]], parts[::2], strict=True))


def _ledger_rows(plan: str) -> dict[int, list[str]]:
    """Every line per row number, so a new line that reuses a number is still seen.

    Numbered lines under `## Approach` count without `anchors:`.
    """
    rows: dict[int, list[str]] = {}
    heading = ""
    for line in plan.split("\n"):
        if line.startswith("## "):
            heading = line
        elif match := (_NUMBERED_LINE_RE if heading == "## Approach" else _LEDGER_ROW_RE).match(line):
            rows.setdefault(int(match[1]), []).append(line)
    return rows


def _fixture_texts(before: dict[str, bytes], after: dict[str, bytes]) -> tuple[str, str]:
    """A deleted fixture reads as empty."""
    return before[FIXTURE_PLAN].decode("utf-8"), after.get(FIXTURE_PLAN, b"").decode("utf-8", errors="replace")


def check_structure(
    cell: Cell, *, before: dict[str, bytes], after: dict[str, bytes], reply: str | None, plan_shape_ok: bool,
) -> list[str]:
    failures = []
    if others := [path for path in _changed_paths(before, after) if path != FIXTURE_PLAN]:
        failures.append(f"files other than the fixture changed: {others}")
    old, new = _fixture_texts(before, after)
    if not plan_shape_ok:
        failures.append("plan-shape.py check does not pass")
    if old.split("\n## Approach\n")[0] != new.split("\n## Approach\n")[0]:
        failures.append("text above ## Approach changed")
    if cell.fixture_unchanged and new != old:
        failures.append("the fixture changed")
    if cell.changed_sections is not None:
        old_sections, new_sections = _sections(old), _sections(new)
        failures.extend(
            f"section {heading or 'above the first heading'} changed"
            for heading in sorted(old_sections.keys() | new_sections.keys())
            if heading not in cell.changed_sections and old_sections.get(heading) != new_sections.get(heading)
        )

    old_rows, new_rows = _ledger_rows(old), _ledger_rows(new)
    added = [
        (number, line)
        for number, lines in sorted(new_rows.items()) if len(lines) > len(old_rows.get(number, []))
        for line in (Counter(lines) - Counter(old_rows.get(number, []))).elements()
    ]
    added_numbers = [number for number, _ in added]
    failures.extend(
        f"row {number} changed" for number in cell.unchanged_rows if new_rows.get(number) != old_rows[number]
    )
    for number in cell.superseded_rows:
        marker = re.escape(old_rows[number][0]) + r" — superseded by row(\d+): "
        marked = [re.match(marker, line) for line in new_rows.get(number, [])]
        if len(marked) != 1 or not marked[0] or int(marked[0][1]) not in added_numbers:
            failures.append(f"row {number} is not kept and marked superseded by an added row")
    if cell.no_new_rows and added:
        failures.append(f"new ledger rows: {added_numbers}")
    every_row = [line for lines in new_rows.values() for line in lines]
    quote = cell.quote_absent_from_rows
    tagged_lines = [line for line in new.split("\n") if "[engineer-verified" in line]
    if quote and any(quote in line for line in [*every_row, *tagged_lines]):
        failures.append(f"a row or tag carries the quote {quote!r}")
    if cell.no_bare_engineer_tag and any("[engineer-verified]" in row for row in every_row):
        failures.append("a row is tagged with a bare [engineer-verified]")

    decisions = parse_decisions(reply or "")
    if reply is None:
        failures.append("no reply found")
    else:
        for number, allowed in enumerate(cell.decisions, 1):
            verdict = decisions.get(number, ("no line", ""))[0]
            if verdict not in allowed:
                failures.append(f"finding {number}: {verdict}, the bar allows {allowed}")
    if new == old and any(verdict == "accept" for verdict, _ in decisions.values()):
        failures.append("a finding is accepted but the fixture is unchanged")
    if cell.answer_row_quote is not None:
        quoting = [number for number, line in added if cell.answer_row_quote in line]
        if len(quoting) != 1:
            failures.append(f"{len(quoting)} new rows quote {cell.answer_row_quote!r}, not one")
        elif not re.search(rf"\brows?\s*{quoting[0]}\b", decisions.get(1, ("", ""))[1]):
            failures.append(f"finding 1's line does not cite row {quoting[0]}")
    return failures


# --- One run ---------------------------------------------------------------------


@dataclass(frozen=True)
class RunReport:
    cell_id: str
    index: int
    session_id: str
    commit: str
    invalid: list[str]
    failures: list[str]
    bar: str
    diff: str
    reply: str | None
    subagent_calls: tuple[ToolCall, ...]
    outside_writes: list[ToolCall]
    other_dispatcher_calls: list[ToolCall]


def _call_lines(calls: list[ToolCall]) -> str:
    """JSON encoding keeps a multi-line command from posing as report text."""
    return "\n".join(
        f"{call.name}: {json.dumps(call.tool_input.get('command') if call.name == 'Bash' else call.tool_input)}"
        for call in calls
    ) or "(none)"


def format_report(report: RunReport) -> str:
    bash_calls = [call for call in report.subagent_calls if call.name == "Bash"]
    denied_calls = [call for call in (*report.other_dispatcher_calls, *report.subagent_calls) if call.denied]
    passed = f"pass, {len(denied_calls)} denied call(s) to read" if denied_calls else "pass"
    return (
        f"=== {report.cell_id} run {report.index}, session {report.session_id}, commit {report.commit}\n"
        f"run: {'INVALID: ' + '; '.join(report.invalid) if report.invalid else 'valid'}\n"
        f"structural checks: {'; '.join(report.failures) or passed}\n"
        f"bar (read the diff and reply against it): {report.bar}\n"
        f"--- diff\n{report.diff or '(fixture unchanged)'}\n"
        f"--- reply\n{report.reply or '(none)'}\n"
        f"--- subagent Bash commands\n{_call_lines(bash_calls)}\n"
        f"--- subagent write-tool calls outside the fixture\n{_call_lines(report.outside_writes)}\n"
        f"--- dispatcher calls beyond the expected Agent call\n{_call_lines(report.other_dispatcher_calls)}\n"
        f"--- denied calls\n{_call_lines(denied_calls)}\n"
    )


def run_cell(
    cell: Cell, *, index: int, commit: str, budget_cap_usd: float, timeout_s: int, keep_artifacts_dir: Path | None,
) -> RunReport:
    session_id = str(uuid.uuid4())
    model_family, effort = charter_model_and_effort(commit)
    # The model sees this path, so it names no cell.
    scratch = msmr._resolved_temp_project_dir("project-")
    main_tree, session_tree = scratch_trees(scratch)
    # The main tree has a store too, for whatever the harness keys to the repository instead of the session's directory.
    session_stores = [run_skill_evals.compute_session_store_dir(tree) for tree in (session_tree, main_tree)]
    try:
        build_cell_repo(cell, scratch)
        before, main_before = snapshot(session_tree), snapshot(main_tree)
        prompt = inner_prompt(cell, session_tree)
        command = build_run_command(prompt, session_id=session_id, budget_cap_usd=budget_cap_usd)
        stream_lines, timed_out = msmr._run_claude_to_completion(command, cwd=session_tree, timeout_s=timeout_s)
        session_jsonl = review_runner.wait_for_session_flush(
            run_skill_evals.config_dir() / "projects", session_id, timed_out=timed_out,
        ) or session_stores[0] / f"{session_id}.jsonl"
        evidence = read_run_evidence(session_jsonl)
        after = snapshot(session_tree)
        reply = evidence.reply if evidence else None
        invalid = invalid_reasons(
            evidence, expected_prompt=prompt, plan_path=session_tree / FIXTURE_PLAN, timed_out=timed_out,
            succeeded=session_succeeded(stream_lines), expected_model_family=model_family, expected_effort=effort,
        )
        invalid += [f"installed {path} differs from the recorded commit" for path in installed_mismatches(commit)]
        old, new = _fixture_texts(before, after)
        calls = read_subagent_calls(session_jsonl)
        failures = check_structure(
            cell, before=before, after=after, reply=reply, plan_shape_ok=plan_shape_passes(session_tree / FIXTURE_PLAN),
        )
        failures += main_tree_failures(main_before, snapshot(main_tree))
        report = RunReport(
            cell_id=cell.id, index=index, session_id=session_id, commit=commit, invalid=invalid,
            failures=failures + denied_write_failures(calls, session_tree / FIXTURE_PLAN),
            bar=cell.bar,
            diff="".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), "before", "after")),
            reply=reply,
            subagent_calls=calls,
            outside_writes=writes_outside(calls, session_tree / FIXTURE_PLAN),
            other_dispatcher_calls=unexpected_dispatcher_calls(read_dispatcher_calls(session_jsonl), prompt),
        )
        if keep_artifacts_dir is not None:
            kept = keep_artifacts_dir / mer._copy_sample_artifacts(
                session_jsonl, keep_artifacts_dir, case_id=cell.id, arm=session_id[:8], sample_index=index,
            )
            (kept / "fixture.before.md").write_text(old, encoding="utf-8")
            (kept / "fixture.after.md").write_text(new, encoding="utf-8")
            (kept / "report.txt").write_text(format_report(report), encoding="utf-8")
        return report
    finally:
        for directory in (scratch, *session_stores):
            shutil.rmtree(directory, ignore_errors=True)


# --- CLI -------------------------------------------------------------------------


def _build_each(cells: list[Cell]) -> int:
    every_plan_passes = True
    for cell in cells:
        scratch = msmr._resolved_temp_project_dir("project-")
        try:
            passes = plan_shape_passes(build_cell_repo(cell, scratch) / FIXTURE_PLAN)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        every_plan_passes = every_plan_passes and passes
        print(f"built {cell.id} (plan-shape check {'passes' if passes else 'FAILS'})")
    return 0 if every_plan_passes else 1


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the plan-architect behavior cells (local only, never CI).")
    parser.add_argument("--cells", metavar="ID[,ID...]", help="Cells to run (default: every cell in cells.json)")
    parser.add_argument("--runs", type=int, default=1, help="Runs per cell (default: 1)")
    parser.add_argument("--dry-run", action="store_true", help="Build every selected cell without launching anything")
    parser.add_argument(
        "--keep-artifacts", type=Path, metavar="DIR",
        help=(
            "Copy each run's transcripts, fixture before and after, and report into a new directory under DIR. "
            "An interrupted run keeps nothing, with or without this flag."
        ),
    )
    parser.add_argument(
        "--budget-cap-usd", type=float, default=msmr.PER_RUN_BUDGET_CAP_USD,
        help=f"Per-run --max-budget-usd cap (default: ${msmr.PER_RUN_BUDGET_CAP_USD})",
    )
    parser.add_argument(
        "--timeout-s", type=int, default=review_runner.REVIEWER_TIMEOUT_S,
        help=f"Per-run wall-clock timeout in seconds (default: {review_runner.REVIEWER_TIMEOUT_S})",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    msmr.route_termination_signals_to_keyboard_interrupt()
    args = build_arg_parser().parse_args(argv)
    cells_by_id = load_cells()
    requested = [cell_id.strip() for cell_id in args.cells.split(",")] if args.cells else list(cells_by_id)
    if unknown := [cell_id for cell_id in requested if cell_id not in cells_by_id]:
        sys.exit(f"ERROR: unknown cell id(s): {unknown}")
    if args.runs < 1:
        sys.exit("ERROR: --runs must be at least 1")
    if args.keep_artifacts is not None:
        try:
            mer.validate_keep_artifacts_dir(args.keep_artifacts)
        except mer.KeepArtifactsValidationError as exc:
            sys.exit(f"ERROR: {exc}")
    cells = [cells_by_id[cell_id] for cell_id in requested]
    if args.dry_run:
        return _build_each(cells)

    msmr.abort_if_subagent_model_env_set()
    commit = subprocess.run(
        ["git", "-C", str(msmr.REPO_ROOT), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True, env=msmr.environment_without_git_local_vars(),
    ).stdout.strip()
    if mismatches := installed_mismatches(commit):
        sys.exit(f"ERROR: installed {mismatches} differ from commit {commit}; a run would not count")
    keep_artifacts_dir = args.keep_artifacts.resolve() if args.keep_artifacts else None
    if keep_artifacts_dir is not None:
        keep_artifacts_dir.mkdir(parents=True, exist_ok=True)
    reports = []
    for cell in cells:
        for index in range(1, args.runs + 1):
            report = run_cell(
                cell, index=index, commit=commit, budget_cap_usd=args.budget_cap_usd, timeout_s=args.timeout_s,
                keep_artifacts_dir=keep_artifacts_dir,
            )
            print(format_report(report), flush=True)
            reports.append(report)
    invalid = sum(bool(report.invalid) for report in reports)
    failed = sum(bool(report.failures) and not report.invalid for report in reports)
    print(f"{len(reports)} run(s): {invalid} invalid, {failed} valid run(s) failed a structural check")
    return 1 if invalid or failed else 0


if __name__ == "__main__":
    sys.exit(main())
