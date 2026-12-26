#!/usr/bin/env python3
"""Review marks eval runner: asks a model, under one rule text, whether each past review finding should be
fixed in its pull request.

A dry run unless `--execute` is given. Each case launches with the environment `direnv exec` gives its repo, with
tools off, and its result is written under the config dir that holds the case. Stdout carries no case or key
content. evals/README.md's "Review marks eval" section holds the usage.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import measure_subagent_model_resolution as msmr
import review_marks_store as store
from replay_bench import account as account_mod
from replay_bench import launch
from review_bench import runner as review_runner
from review_bench.runner import HarnessInvalidatedError
from run_skill_evals import BlockedPromptError, build_disposition_prompt, raise_if_blocked_prompt_stream

# Borrowed from Claude Code's default API_TIMEOUT_MS of 600000 (https://code.claude.com/docs/en/env-vars). That
# variable bounds only one request's wait for response headers. This bounds a whole call.
DEFAULT_TIMEOUT_S = 600
# Both limits are chosen, not measured. A hunk, or a line of a cut hunk, is near a citation when its line numbers
# are within HUNK_PROXIMITY_LINES of a cited range.
HUNK_PROXIMITY_LINES = 50
MAX_HUNK_CHARS = 20_000
# Without this, the CLI can attach the file that an `@path` in the prompt names, with no tool call
# (https://code.claude.com/docs/en/env-vars).
ATTACHMENTS_OFF = {"CLAUDE_CODE_DISABLE_ATTACHMENTS": "1"}
# The CLI lets this variable override `--effort` (https://code.claude.com/docs/en/env-vars).
EFFORT_LEVEL_VARIABLE = "CLAUDE_CODE_EFFORT_LEVEL"
# `--tools ""` can leave this one, and it reads and modifies nothing
# (https://code.claude.com/docs/en/tools-reference).
HARMLESS_TOOLS = frozenset({"EndConversation"})
# All that a repo's environment capture starts from, so a route, proxy or CA set in the runner's shell reaches no call.
SHELL_VARIABLES = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "LC_ALL", "LC_CTYPE")
_CAPTURE_SNIPPET = "import json, os; print(json.dumps(dict(os.environ)))"

SYSTEM_PROMPT = "You judge one code-review finding at a time. You have no tools. Use only the text you are given."
ARGV_PROMPT = "Do the task described in the piped text."
FRAME = (
    "You are reviewing one code-review finding on a pull request. Decide whether the finding should be fixed in "
    "that pull request, applying the governing rule below. The scenario holds the finding, the location it cites, "
    "an excerpt of the reviewed file and the diff hunks near the cited lines. You cannot read anything else. "
    "Reason first. Then end your reply with exactly one line: 'Verdict: fix' if the finding should be fixed in "
    "this pull request, or 'Verdict: not' if it should not. If the rule names its outcomes differently, map them "
    "to one of these two."
)

_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
_RANGE_RE = re.compile(r"(\d+)(?:-(\d+))?")
_VERDICT_RE = re.compile(r"verdict\s*:\s*(fix|not)\s*\.?", re.IGNORECASE)
_OMITTED = "[... lines omitted ...]"


class ToolAccessError(Exception):
    """The model session offered or used a tool, so it could have read the key folder. A tool name can identify a
    project, so `tools` is never printed."""

    def __init__(self, tools: list) -> None:
        super().__init__()
        self.tools = tools


class _LaunchRefusedError(Exception):
    """Why a repo cannot be launched. The message is a fixed failure class that quotes no child output."""


@dataclass(frozen=True)
class Case:
    """The case content a prompt is built from. Nothing from the key has a field here."""

    finding: str
    source: str
    excerpt: str
    patch: str


@dataclass(frozen=True)
class HunkSelection:
    text: str
    total: int
    near: int
    sent: int
    truncated: bool


@dataclass(frozen=True)
class _Hunk:
    header: str
    lines: list[str]
    new_start: int
    new_count: int


@dataclass(frozen=True)
class _PlannedCase:
    ref: store.CaseRef
    repo: Path
    prompt: str
    prompt_sha256: str
    unruled_prompt_sha256: str
    hunks: HunkSelection


def parse_source(source: str) -> list[tuple[int, int]]:
    """The line ranges of `path:A-B[,C-D...]`."""
    path, _separator, ranges_text = source.rpartition(":")
    if not path:
        raise ValueError("the source cites no path and line range")
    ranges = []
    for part in ranges_text.split(","):
        match = _RANGE_RE.fullmatch(part.strip())
        if match is None:
            raise ValueError("the source's line range does not parse")
        start, end = int(match[1]), int(match[2] or match[1])
        if end < start:
            raise ValueError("the source's line range ends before it starts")
        ranges.append((start, end))
    return ranges


def _parse_hunks(patch: str) -> list[_Hunk]:
    """Raises ValueError for a second file's diff, because hunks are picked by line number alone."""
    hunks: list[_Hunk] = []
    # split("\n"), because splitlines() also breaks on form feeds and Unicode separators inside a diff line.
    for line in patch.removesuffix("\n").split("\n"):
        header = _HUNK_HEADER_RE.match(line)
        if header:
            hunks.append(_Hunk(line, [], int(header[1]), 1 if header[2] is None else int(header[2])))
        elif hunks:
            if line.startswith("diff --git "):
                raise ValueError("hunks.patch holds more than one file's diff")
            hunks[-1].lines.append(line)
    return hunks


def _distance(first: int, last: int, ranges: Sequence[tuple[int, int]]) -> int:
    """The gap in line numbers from `first..last` to the nearest cited range, 0 when they overlap."""
    return min(max(start - last, first - end, 0) for start, end in ranges)


def _hunk_distance(hunk: _Hunk, ranges: Sequence[tuple[int, int]]) -> int:
    return _distance(hunk.new_start, hunk.new_start + max(hunk.new_count, 1) - 1, ranges)


def _excerpt_hunk(hunk: _Hunk, ranges: Sequence[tuple[int, int]], budget: int) -> str:
    """The header plus the lines nearest the cited ranges that fit in `budget` characters, or "" when none does."""
    distances = []
    new_line = hunk.new_start
    for line in hunk.lines:
        distances.append(_distance(new_line, new_line, ranges))
        if not line.startswith(("-", "\\")):
            new_line += 1
    # `used` is the exact length of the block that `kept` renders to.
    marker_cost = len(_OMITTED) + 1
    used = len(hunk.header) + marker_cost
    kept: set[int] = set()
    # A removed line takes the next new-file line's distance, so on a tie it goes last.
    ranks = [(distance, line.startswith("-")) for distance, line in zip(distances, hunk.lines, strict=True)]
    for index in sorted(range(len(hunk.lines)), key=ranks.__getitem__):
        # Keeping a line can split its omitted run in two, shorten it or remove it.
        omitted_neighbors = sum(0 <= beside < len(hunk.lines) and beside not in kept for beside in (index - 1, index + 1))
        used += len(hunk.lines[index]) + 1 + (omitted_neighbors - 1) * marker_cost
        if distances[index] > HUNK_PROXIMITY_LINES or used > budget:
            break
        kept.add(index)
    if not kept:
        return ""
    block = [hunk.header]
    for index, line in enumerate(hunk.lines):
        if index in kept:
            block.append(line)
        elif block[-1] != _OMITTED:
            block.append(_OMITTED)
    return "\n".join(block)


def select_hunks(patch: str, ranges: Sequence[tuple[int, int]]) -> HunkSelection:
    """The hunks near a cited range, whole when they fit in MAX_HUNK_CHARS."""
    hunks = _parse_hunks(patch)
    near = [hunk for hunk in hunks if _hunk_distance(hunk, ranges) <= HUNK_PROXIMITY_LINES]
    whole = "\n".join("\n".join([hunk.header, *hunk.lines]) for hunk in near)
    if len(whole) <= MAX_HUNK_CHARS:
        return HunkSelection(whole, len(hunks), len(near), len(near), truncated=False)
    blocks: dict[int, str] = {}
    budget = MAX_HUNK_CHARS
    for index in sorted(range(len(near)), key=lambda position: _hunk_distance(near[position], ranges)):
        block = _excerpt_hunk(near[index], ranges, budget)
        if block:
            blocks[index] = block
            budget -= len(block) + 1
    text = "\n".join(blocks[index] for index in sorted(blocks))
    return HunkSelection(text, len(hunks), len(near), len(blocks), truncated=True)


def build_prompt(case: Case, rule_text: str | None) -> tuple[str, HunkSelection]:
    hunks = select_hunks(case.patch, parse_source(case.source))
    note = " (some omitted or shortened)" if hunks.truncated else ""
    scenario = "\n\n".join((
        f"Finding:\n{case.finding}",
        f"Cited location: {case.source}",
        f"Excerpt of the reviewed file:\n{case.excerpt}",
        f"Diff hunks near the cited lines{note}:\n{hunks.text or '(none)'}",
    ))
    return build_disposition_prompt(FRAME, scenario, rule_text), hunks


def load_case(ref: store.CaseRef) -> Case:
    """Reads the three named files and nothing else in the case directory."""
    directory = ref.directory(store.CASES_DIR_NAME)
    record = store.read_json_object(directory / "finding.json")
    finding, source = record.get("finding"), record.get("source")
    if not isinstance(finding, str) or not isinstance(source, str) or not finding:
        raise ValueError("finding.json lacks a finding or a source")
    return Case(
        finding=finding, source=source,
        excerpt=(directory / "excerpt.txt").read_text(encoding="utf-8", errors="replace"),
        patch=(directory / "hunks.patch").read_text(encoding="utf-8", errors="replace"),
    )


def load_routing(ref: store.CaseRef) -> tuple[Path, str]:
    """The key's `repo`, which picks the account, and `project`, which `--project` matches. No other field leaves."""
    record = store.read_json_object(ref.directory(store.KEYS_DIR_NAME) / "key.json")
    repo, project = record.get("repo"), record.get("project")
    if not isinstance(repo, str) or not os.path.isabs(repo) or not isinstance(project, str):
        raise ValueError("key.json lacks an absolute repo or a project")
    return Path(repo), project


def parse_verdict(output: str) -> str | None:
    lines = [line for line in output.splitlines() if line.strip()]
    if not lines:
        return None
    match = _VERDICT_RE.fullmatch(re.sub(r"[*_`]", "", lines[-1]).strip())
    return match[1].lower() if match else None


def _run_launch_step(
    command: list[str], *, env: Mapping[str, str], cwd: Path, timeout_s: float, step: str,
) -> str:
    """The command's output can hold secrets, so a failure names only `step` and the failure class."""
    try:
        completed = subprocess.run(
            command, env=env, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise _LaunchRefusedError(f"{step} timed out") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise _LaunchRefusedError(f"{step} could not run: {type(exc).__name__}") from None
    if completed.returncode != 0:
        raise _LaunchRefusedError(f"{step} failed with exit {completed.returncode}")
    return completed.stdout


def _capture_environment(repo: Path, *, cwd: Path, timeout_s: float) -> dict[str, str]:
    """The captured environment holds secrets, so it is never printed, written to disk or put in argv."""
    shell = {name: os.environ[name] for name in SHELL_VARIABLES if name in os.environ}
    output = _run_launch_step(
        ["direnv", "exec", str(repo), sys.executable, "-I", "-c", _CAPTURE_SNIPPET], env=shell, cwd=cwd,
        timeout_s=timeout_s, step="the repo's environment capture",
    )
    try:
        captured = json.loads(output)
    except ValueError:
        captured = None
    if not isinstance(captured, dict) or not all(isinstance(value, str) for value in captured.values()):
        raise _LaunchRefusedError("the repo's environment capture did not parse")
    captured.pop(EFFORT_LEVEL_VARIABLE, None)
    # An empty value is dropped, so the config-dir check and `claude` both see it as unset.
    if not captured.get(launch.CONFIG_DIR_VARIABLE):
        captured.pop(launch.CONFIG_DIR_VARIABLE, None)
    elif not os.path.isabs(captured[launch.CONFIG_DIR_VARIABLE]):
        raise _LaunchRefusedError(f"its repo's {launch.CONFIG_DIR_VARIABLE} is not an absolute path")
    return {**captured, **ATTACHMENTS_OFF}


def _check_cli_version(claude: str, environment: Mapping[str, str], *, cwd: Path) -> None:
    output = _run_launch_step(
        [claude, "--version"], env=environment, cwd=cwd, timeout_s=review_runner._ENVIRONMENT_READ_TIMEOUT_S,
        step="claude --version",
    )
    version = account_mod.parse_cli_version(output)
    if version is None:
        raise _LaunchRefusedError("claude --version printed a version this runner cannot parse")
    if version < account_mod.MIN_CLI_VERSION:
        raise _LaunchRefusedError(f"claude on PATH is older than {'.'.join(map(str, account_mod.MIN_CLI_VERSION))}")


def build_model_command(claude: str, model: str) -> list[str]:
    """`--safe-mode` keeps the account's own instruction files, skills and hooks out of the session
    (`claude --help`), so they do not compete with the rule file. `--tools ""` covers built-in tools only, so
    `--disallowedTools "*"` removes every tool, MCP ones included (https://code.claude.com/docs/en/permissions).
    `--permission-mode dontAsk` overrides the account's default mode and denies a call that would otherwise prompt
    (https://code.claude.com/docs/en/permission-modes)."""
    return [
        claude, "-p", ARGV_PROMPT,
        "--model", model, "--effort", "high",
        "--system-prompt", SYSTEM_PROMPT,
        "--output-format", "stream-json", "--verbose",
        "--safe-mode", "--no-session-persistence", "--strict-mcp-config", "--disable-slash-commands",
        "--permission-mode", "dontAsk",
        "--disallowedTools", "*",
        "--tools", "",  # variadic, so it stays last
    ]


def read_reply(lines: Sequence[bytes]) -> tuple[str | None, str | None, bool]:
    """(result text, model the CLI resolved, succeeded) from a stream-json run. A failed result's text is the CLI's
    error."""
    raise_if_blocked_prompt_stream(lines)
    initialized, resolved_model, reply, is_success = False, None, None, False
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            tools = event.get("tools")
            if not isinstance(tools, list):
                raise ToolAccessError([])
            offered = [tool for tool in tools if tool not in HARMLESS_TOOLS]
            if offered:
                raise ToolAccessError(offered)
            initialized, resolved_model = True, event.get("model")
        elif event.get("type") == "assistant":
            for block in event.get("message", {}).get("content", []):
                if block.get("type") == "tool_use" and block.get("name") not in HARMLESS_TOOLS:
                    raise ToolAccessError([block.get("name")])
        elif event.get("type") == "result":
            reply = event.get("result") if isinstance(event.get("result"), str) else None
            is_success = event.get("subtype") == "success" and not event.get("is_error")
    return reply, resolved_model, initialized and is_success and bool(reply and reply.strip())


def call_model(command: list[str], prompt: str, *, env: Mapping[str, str], cwd: Path, timeout_s: int) -> dict:
    """One model call, as the outcome fields of a result record."""
    outcome = msmr.LaunchOutcome()
    with tempfile.TemporaryFile() as prompt_file:
        prompt_file.write(prompt.encode("utf-8", errors="replace"))
        prompt_file.seek(0)
        lines, timed_out = msmr._run_claude_to_completion(
            command, cwd, timeout_s, outcome=outcome, stdin=prompt_file, env=env,
        )
    reply, resolved_model, succeeded = read_reply(lines)
    verdict = None
    if timed_out:
        status = store.STATUS_TIMEOUT
    elif outcome.exit_status != 0 or not succeeded:
        status = store.STATUS_FAILED
    else:
        verdict = parse_verdict(reply)
        status = store.STATUS_UNPARSED if verdict is None else store.STATUS_OK
    return {
        "status": status, "verdict": verdict, "resolved_model": resolved_model, "output": reply,
        "exit_status": outcome.exit_status, "stderr_tail": outcome.stderr_tail,
    }


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def _plan_cases(
    refs: Sequence[store.CaseRef], rule_text: str, projects: set[str],
) -> tuple[list[_PlannedCase], int, set[str]]:
    """(cases to run, count of unreadable ones, `--project` values that matched)."""
    planned: list[_PlannedCase] = []
    unreadable = 0
    matched_projects: set[str] = set()
    for ref in refs:
        try:
            repo, project = load_routing(ref)
            if projects and project not in projects:
                continue
            matched_projects.add(project)
            case = load_case(ref)
            prompt, hunks = build_prompt(case, rule_text)
            unruled_prompt, _hunks = build_prompt(case, None)
        except (OSError, ValueError):
            unreadable += 1
            continue
        unruled_prompt_sha256 = _sha256(json.dumps([SYSTEM_PROMPT, ARGV_PROMPT, unruled_prompt]))
        planned.append(_PlannedCase(ref, repo, prompt, _sha256(prompt), unruled_prompt_sha256, hunks))
    return planned, unreadable, matched_projects


def _conflicting_records(
    results: Mapping[store.CaseRef, Mapping[int, dict | None]], planned: Sequence[_PlannedCase], *, model: str,
    rule_sha256: str,
) -> int:
    prompts_of = {case.ref: (case.prompt_sha256, case.unruled_prompt_sha256) for case in planned}
    conflicts = 0
    for ref, records in results.items():
        for record in records.values():
            if record is None or record["status"] not in store.ANSWERED_STATUSES:
                continue
            recorded_prompts = (record.get("prompt_sha256"), record.get("unruled_prompt_sha256"))
            same_prompt = ref not in prompts_of or recorded_prompts == prompts_of[ref]
            if record["model"] != model or record["rule_sha256"] != rule_sha256 or not same_prompt:
                conflicts += 1
    return conflicts


def _pending_calls(
    results: Mapping[store.CaseRef, Mapping[int, dict | None]], planned: Sequence[_PlannedCase], *, reps: int,
) -> list[tuple[_PlannedCase, int]]:
    """Unanswered (case, rep) pairs, rep by rep."""
    return [
        (case, rep)
        for rep in range(1, reps + 1)
        for case in planned
        if (results[case.ref].get(rep) or {}).get("status") not in store.ANSWERED_STATUSES
    ]


def _refusal_reason(environment: Mapping[str, str], ref: store.CaseRef) -> str | None:
    config_dir_value = environment.get(launch.CONFIG_DIR_VARIABLE)
    home = Path(environment.get("HOME") or Path.home())
    config_dir = Path(config_dir_value) if config_dir_value else home / ".claude"
    if account_mod.account_key(config_dir) != account_mod.account_key(ref.root):
        return "its repo launches under a config dir other than the one that stores it"
    return None


def _launch_environments(
    cases: Sequence[_PlannedCase], *, claude: str, cwd: Path, direnv_timeout_s: float,
) -> tuple[dict[store.CaseRef, dict[str, str]], int]:
    """(environment per case, count of refused cases). Each repo is captured and its CLI version checked once, before
    any model call."""
    # A repo's captured environment, or why it cannot be launched.
    captures: dict[Path, dict[str, str] | str] = {}
    environments: dict[store.CaseRef, dict[str, str]] = {}
    refused = 0
    for case in cases:
        if case.repo not in captures:
            try:
                environment = _capture_environment(case.repo, cwd=cwd, timeout_s=direnv_timeout_s)
                _check_cli_version(claude, environment, cwd=cwd)
                captures[case.repo] = environment
            except _LaunchRefusedError as exc:
                captures[case.repo] = str(exc)
        capture = captures[case.repo]
        reason = capture if isinstance(capture, str) else _refusal_reason(capture, case.ref)
        if reason is None:
            environments[case.ref] = capture
        else:
            refused += 1
            print(f"refused {case.ref.label}: {reason}", file=sys.stderr)
    return environments, refused


def _execute(
    pending: Sequence[tuple[_PlannedCase, int]], *, arm: str, model: str, rule_sha256: str, timeout_s: int,
    direnv_timeout_s: float | None, resolved_models: set[str | None],
) -> int:
    try:
        account_mod.refuse_unsafe_path(os.environ)
    except HarnessInvalidatedError as exc:
        print(exc, file=sys.stderr)
        return 2
    # Resolved here so that an `.envrc`'s PATH cannot choose which `claude` file gets the prompt.
    claude = shutil.which("claude", path=os.environ["PATH"])
    if claude is None:
        print("claude is not on PATH", file=sys.stderr)
        return 2
    if direnv_timeout_s is None:
        direnv_timeout_s = review_runner._ENVIRONMENT_READ_TIMEOUT_S
    statuses: Counter[str] = Counter()
    with tempfile.TemporaryDirectory(prefix="review-marks-") as empty_directory:
        environments, refused = _launch_environments(
            list({case.ref: case for case, _rep in pending}.values()), claude=claude, cwd=Path(empty_directory),
            direnv_timeout_s=direnv_timeout_s,
        )
        runnable = [(case, rep) for case, rep in pending if case.ref in environments]
        for number, (case, rep) in enumerate(runnable, start=1):
            hunks = {key: value for key, value in asdict(case.hunks).items() if key != "text"}
            provenance = {
                "arm": arm, "rep": rep, "model": model, "rule_sha256": rule_sha256,
                "prompt_sha256": case.prompt_sha256, "unruled_prompt_sha256": case.unruled_prompt_sha256,
                "hunks": hunks,
            }
            try:
                outcome = call_model(
                    build_model_command(claude, model), case.prompt, env=environments[case.ref],
                    cwd=Path(empty_directory), timeout_s=timeout_s,
                )
            except (ToolAccessError, BlockedPromptError) as exc:
                reason = (
                    "the model session offered or used a tool; recording that call as failed"
                    if isinstance(exc, ToolAccessError) else "a hook blocked the claude -p prompt"
                )
                print(f"stopped at {case.ref.label} rep {rep}: {reason}", file=sys.stderr)
                if isinstance(exc, ToolAccessError):
                    store.write_result(case.ref, arm, rep, {
                        **provenance, "status": store.STATUS_FAILED, "verdict": None, "tools": exc.tools,
                    })
                return 2
            if outcome["status"] in store.ANSWERED_STATUSES:
                resolved_models.add(outcome["resolved_model"])
                # The scorer refuses an arm whose answers hold two resolved models.
                if len(resolved_models) > 1:
                    print(
                        f"stopped at {case.ref.label} rep {rep}: the model resolved differently from the arm's earlier "
                        "answers; recording that call as failed",
                        file=sys.stderr,
                    )
                    store.write_result(
                        case.ref, arm, rep, {**provenance, **outcome, "status": store.STATUS_FAILED, "verdict": None},
                    )
                    return 2
            store.write_result(case.ref, arm, rep, {**provenance, **outcome})
            statuses[outcome["status"]] += 1
            print(f"[{number}/{len(runnable)}] {case.ref.label} rep {rep}: {outcome['status']}", flush=True)
    print(f"model calls made: {len(runnable)}")
    for status in store.STATUSES:
        print(f"  {status}: {statuses[status]}")
    print(f"cases refused: {refused}")
    if refused:
        return 2
    return 1 if statuses[store.STATUS_TIMEOUT] or statuses[store.STATUS_FAILED] else 0


def _arm_label(text: str) -> str:
    if not store.is_arm_label(text):
        raise argparse.ArgumentTypeError("use 1 to 64 of letters, digits, '.', '_' and '-', not starting with '.' or '-'")
    return text


def _positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def _positive_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError(f"must be a finite number > 0, got {value}")
    return value


def _parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--arm", required=True, type=_arm_label, help="label the results are filed under")
    parser.add_argument("--rule-file", required=True, type=Path, help="rule text the model applies")
    parser.add_argument("--model", required=True)
    parser.add_argument("--reps", type=_positive_int, default=1, help="calls per case (default 1)")
    parser.add_argument("--project", action="append", default=[], help="limit to this project; repeatable")
    parser.add_argument("--timeout-s", type=_positive_int, default=DEFAULT_TIMEOUT_S, help="bound on one model call")
    parser.add_argument(
        "--direnv-timeout-s", type=_positive_float, default=None,
        help="bound on each repo's environment capture; default: the review bench's environment-read timeout",
    )
    parser.add_argument("--execute", action="store_true", help="make model calls; without it, only print counts")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parse_arguments(argv)
    try:
        return _run(arguments)
    except OSError as exc:
        print(store.os_error_message(exc), file=sys.stderr)
    return 2


def _run(arguments: argparse.Namespace) -> int:
    try:
        rule_bytes = arguments.rule_file.read_bytes()
        rule_text = rule_bytes.decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"--rule-file is unreadable: {type(exc).__name__}", file=sys.stderr)
        return 2
    rule_sha256 = hashlib.sha256(rule_bytes).hexdigest()

    roots = store.discover_roots()
    refs = store.list_cases(roots, store.CASES_DIR_NAME)
    projects = set(arguments.project)
    planned, unreadable, matched_projects = _plan_cases(refs, rule_text, projects)
    if projects - matched_projects:
        print(f"{len(projects - matched_projects)} --project value(s) matched no case", file=sys.stderr)
        return 2
    results = {ref: store.read_results(ref, arguments.arm) for ref in refs}
    conflicts = _conflicting_records(results, planned, model=arguments.model, rule_sha256=rule_sha256)
    if conflicts:
        print(
            f"arm {arguments.arm} already holds {conflicts} result(s) from another model, rule or prompt; "
            "use a new arm label",
            file=sys.stderr,
        )
        return 2
    pending = _pending_calls(results, planned, reps=arguments.reps)

    print(f"cases found: {len(refs)}")
    print(f"cases skipped as unreadable: {unreadable}")
    print(f"cases selected: {len(planned)}")
    print(f"cases with truncated hunks: {sum(case.hunks.truncated for case in planned)}")
    print(f"model calls already answered: {len(planned) * arguments.reps - len(pending)}")
    print(f"model calls planned: {len(pending)}")
    if not arguments.execute:
        print("dry run: no model call made; add --execute to run")
        return 0
    resolved_models = {
        record.get("resolved_model")
        for records in results.values() for record in records.values()
        if record is not None and record["status"] in store.ANSWERED_STATUSES
    }
    return _execute(
        pending, arm=arguments.arm, model=arguments.model, rule_sha256=rule_sha256, timeout_s=arguments.timeout_s,
        direnv_timeout_s=arguments.direnv_timeout_s, resolved_models=resolved_models,
    )


if __name__ == "__main__":
    sys.exit(main())
