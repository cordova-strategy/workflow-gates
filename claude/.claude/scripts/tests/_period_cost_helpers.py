"""Shared scaffolding for the period_cost tests: record builders, the subprocess double and report parsers."""

import json
import os
import re
import subprocess
from argparse import Namespace
from datetime import date
from pathlib import Path

import pytest
from transcript_analysis import gh_cli, period_cost, redaction

from .conftest import _dollars_per_output_token, _priced, _write_jsonl

_TODAY = date(2026, 10, 2)
_MODEL = "claude-sonnet-5"
_OUTPUT_TOKENS_PER_DOLLAR = round(1 / _dollars_per_output_token(_MODEL))
assert _OUTPUT_TOKENS_PER_DOLLAR * _dollars_per_output_token(_MODEL) == pytest.approx(1), (
    f"{_MODEL}'s output rate no longer divides a dollar into whole tokens; hand-priced turns need a whole-dollar token count"
)
_DEFAULT_CWD = "/srv/work/checkout"
_DEFAULT_BRANCH = "main"
# The report's group heading, and the Other-row label inside it, for spend no repository could be determined for.
_UNDETERMINED_REPOSITORY_GROUP = "Repository not determined"
_UNLINKED_WORK_LABEL = "Work not linked to a repository"
# The leading argv of every git child the origin resolver runs, up to and including the -C flag whose value is the directory.
_GIT_ARGV_PREFIX = ["git", "--no-pager", "-c", "safe.bareRepository=explicit", "-C"]
_DEADLINE = 540.0
_ROW_TAIL_RE = re.compile(r"^(?P<status>[a-z]*)\s*(?P<cost>\$[\d,]+\.\d\d)\s*(?P<markers>[+?]*)$")


def _stamp(position: int, day: int = 15) -> str:
    """A strictly increasing UTC timestamp: one minute per position within a day, positions below 1440."""
    return f"2026-09-{day:02d}T{position // 60:02d}:{position % 60:02d}:00.000Z"


def _hand_priced(
    position: int,
    dollars: int = 1,
    *,
    branch: str | None = _DEFAULT_BRANCH,
    cwd: str | None = _DEFAULT_CWD,
    day: int = 15,
    sidechain: bool = False,
    content: list | None = None,
    model: str = _MODEL,
    request_id: str | None = None,
) -> dict:
    """A priced turn that costs exactly `dollars` on the fixture model."""
    rec = _priced(
        model,
        output=_OUTPUT_TOKENS_PER_DOLLAR * dollars,
        ts=_stamp(position, day),
        branch=branch or "",
        content=content,
        request_id=request_id,
    )
    if branch is None:
        del rec["gitBranch"]
    if cwd is not None:
        rec["cwd"] = cwd
    if sidechain:
        rec["isSidechain"] = True
    return rec


def _write_session(projects: Path, dir_name: str, records: list[dict], session_id: str = "session-1") -> Path:
    project = projects / dir_name
    project.mkdir(parents=True, exist_ok=True)
    _write_jsonl(project / f"{session_id}.jsonl", records)
    return project / f"{session_id}.jsonl"


def _window(since: str = "2026-09-01", until: str = "2026-09-30", today: date = _TODAY):
    return period_cost._validated_window(Namespace(since=since, until=until, sample=False), today)


def _completed(cmd, returncode: int = 0, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(cmd, returncode, stdout, stderr)


def _fake_period_cost_run(
    *,
    origins_by_dir: dict,
    pr_lists_by_repo: dict,
    hosts_without_working_login=(),
    list_failure_stderr_by_repo: dict | None = None,
    list_stdout_override_by_repo: dict | None = None,
    call_log: list | None = None,
    env_log: list | None = None,
):
    """A subprocess.run double answering exactly the three command shapes period-cost issues, and raising
    AssertionError on any other -- `gh repo view`, `gh pr view`, and a `gh auth status` for github.com included.

    git ... remote get-url origin answers from origins_by_dir (a str is the URL, an exception instance is raised) and
    exits 2 for an unknown directory; gh auth status exits 1 for a host in hosts_without_working_login; gh pr list is
    keyed by its host-qualified --repo argument and returns only the requested --json fields. Repositories named in
    list_failure_stderr_by_repo fail with that stderr, and list_stdout_override_by_repo replaces a repository's stdout.
    env_log, when given, receives one (argv prefix, effective environment) pair per gh call: the explicit env argument,
    or a copy of os.environ for a call that passes none, as a real child would inherit it.
    """
    failures = list_failure_stderr_by_repo or {}
    overrides = list_stdout_override_by_repo or {}

    def fake_run(cmd, *args, **kwargs):
        if call_log is not None:
            call_log.append(list(cmd))
        env = kwargs.get("env")
        if (
            len(cmd) == 9
            and cmd[:5] == _GIT_ARGV_PREFIX
            and cmd[6:] == ["remote", "get-url", "origin"]
        ):
            assert env is not None, "the git child must get an explicit environment"
            leaked = set(env) & (set(redaction.GIT_LOCAL_ENV_VARS) | set(gh_cli._GH_TOKEN_ENV_VARS))
            assert not leaked, f"git child environment leaks {sorted(leaked)}"
            assert "GIT_CEILING_DIRECTORIES" in env, "the git child must pin GIT_CEILING_DIRECTORIES"
            origin = origins_by_dir.get(cmd[5])
            if isinstance(origin, BaseException):
                raise origin
            if origin is None:
                return _completed(cmd, returncode=2, stderr="fatal: not a git repository\n")
            return _completed(cmd, stdout=f"{origin}\n")
        if len(cmd) == 5 and cmd[:4] == ["gh", "auth", "status", "--hostname"]:
            assert cmd[4] != "github.com", "github.com repositories are listed with no auth check"
            assert env is not None and not set(env) & set(gh_cli._GH_TOKEN_ENV_VARS), (
                "the gh auth check must get an explicit environment without a gh token variable"
            )
            if env_log is not None:
                env_log.append((tuple(cmd[:3]), env))
            return _completed(cmd, returncode=1 if cmd[4] in hosts_without_working_login else 0)
        if cmd[:3] == ["gh", "pr", "list"]:
            if env_log is not None:
                env_log.append((tuple(cmd[:3]), dict(os.environ) if env is None else env))
            assert cmd[cmd.index("--state") + 1] == "all", f"gh pr list must pass --state all: {cmd!r}"
            assert cmd[cmd.index("--limit") + 1] == "1000", f"gh pr list must pass --limit 1000: {cmd!r}"
            repo = cmd[cmd.index("--repo") + 1]
            assert repo in pr_lists_by_repo or repo in failures or repo in overrides, f"unexpected list for {repo}"
            if repo in failures:
                return _completed(cmd, returncode=1, stderr=failures[repo])
            if repo in overrides:
                return _completed(cmd, stdout=overrides[repo])
            fields = cmd[cmd.index("--json") + 1].split(",")
            return _completed(cmd, stdout=json.dumps([{name: pr[name] for name in fields} for pr in pr_lists_by_repo[repo]]))
        raise AssertionError(f"unexpected command: {cmd!r}")

    return fake_run


def _install_fake(monkeypatch, **kwargs) -> list:
    """Install _fake_period_cost_run and return its call log."""
    call_log: list = []
    monkeypatch.setattr(subprocess, "run", _fake_period_cost_run(call_log=call_log, **kwargs))
    return call_log


def _lines_for(lines: list[str], tag: str) -> list[str]:
    prefix = f"period-cost: {tag}: "
    return [line[len(prefix) :] for line in lines if line.startswith(prefix)]


def _project_directories_line(project_directories: int, transcripts: int, read_failure_floor: int) -> str:
    return (
        f"project directories: {project_directories}; transcripts: {transcripts}; read failures: at least"
        f" {read_failure_floor} (subagent files are not counted in that floor)"
    )


def _run_report(projects_root=None, *, window=None, today=_TODAY, deadline=_DEADLINE, account_source="CLAUDE_CONFIG_DIR"):
    """(stdout report, stderr notice lines) of _period_cost_report for the fixture account."""
    return period_cost._period_cost_report(
        window or _window(),
        today,
        deadline,
        projects_root or period_cost._projects_root(),
        account_source,
    )


def _group_blocks(report: str) -> dict[str, list[str]]:
    """Each group's name line mapped to the code-block lines under it (the header row first)."""
    lines = report.splitlines()
    blocks: dict[str, list[str]] = {}
    for index, line in enumerate(lines):
        if line.startswith("*") and line.endswith(("*", ")")) and lines[index + 1] == "```":
            name = line[1:].split("*")[0]
            end = lines.index("```", index + 2)
            blocks[name] = lines[index + 2 : end]
    return blocks


def _parsed_rows(report: str) -> dict[str, list[tuple[str, str, str, str, str]]]:
    """Per group, each row as (label, title, status, cost, markers), cut by the header row's column offsets."""
    parsed: dict[str, list[tuple[str, str, str, str, str]]] = {}
    for name, block in _group_blocks(report).items():
        header, *rows = block
        title_at, status_at = header.index("Title"), header.index("Status")
        parsed[name] = []
        for row in rows:
            tail = _ROW_TAIL_RE.match(row[status_at:])
            assert tail is not None, row
            parsed[name].append(
                (row[:title_at].strip(), row[title_at:status_at].strip(), tail["status"], tail["cost"], tail["markers"])
            )
    return parsed
