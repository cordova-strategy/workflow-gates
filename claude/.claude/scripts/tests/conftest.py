"""Shared pytest fixtures and test scaffolding, among them:

- suite-wide transcript-corpus isolation (see the autouse fixture below);
- transcript-record fixture builders (e.g. for test_transcript_cost.py and tests/_handoff_nudge_helpers.py;
  see the extraction rationale on _write_jsonl below).

The file names above are examples, not a complete consumer list.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
from config_rows import append_config_rows
from helpers import (
    ARCHIVE_FREE_HOME,
    CLAUDE_DIR,
    HOOKS_DIR,
    install_shell_exec_guard,
    install_unwarmed_stub_guard,
    isolate_transcript_archive,
    stub_git_worktree_listing,
    worktree_porcelain,
)
from helpers import TASK_NOTIFICATION_TEXT as _TASK_NOTIFICATION_TEXT
from transcript_analysis import cost_ledger, ledger_common, pr_cost_ledger, pricing, redaction, scope
from transcript_analysis.corpus import SUBAGENT_SUBDIR

# claude/.claude/ itself, so `hooks.tests...` below resolves, as in _cursor_shim_helpers.py.
sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._cursor_identity_fixtures import clear_adapter_environment  # noqa: E402

from ._ancestor_session_helpers import PARENT_SLUG, WORKTREE_PATH  # noqa: E402


def _write_jsonl(path: Path, records: list[dict]) -> None:
    """Write records as one-JSON-object-per-line, transcript-analysis.py's on-disk shape -- shared
    here (with _asst/_user_msg) so test_transcript_context_composition.py doesn't re-derive its own,
    possibly-drifting copy of the requestId run-merge shape _dedup_turns_by_request_id relies on."""
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n")


def _write_session(path: Path, records: Sequence[dict]) -> None:
    """Write a transcript, creating its project directory first."""
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_jsonl(path, records)


def _seed_session(home: Path, session_id: str, pid: int | None = None, *, config_dir: Path | None = None) -> None:
    """Write $HOME/.claude/sessions/<pid> (or <config_dir>/sessions/<pid>) in the two-line format
    capture-session-id.sh writes -- every review-pr script under test here
    resolves its own session id (and, for the provenance-writing scripts,
    its own Claude PID) by walking process ancestors via
    _lib_resolve_claude_pid, so a test exercising a success path needs a
    live session file for that walk to find.

    pid defaults to this test process's own pid: marker.sh (invoked by
    several of these scripts) resolves its session id by walking process
    ancestors, and when it runs as a subprocess of pytest, that walk
    reaches the pytest process itself.
    """
    target_pid = os.getpid() if pid is None else pid
    sessions_dir = (home / ".claude" if config_dir is None else config_dir) / "sessions"
    sessions_dir.mkdir(parents=True, exist_ok=True)
    start_time = subprocess.run(
        ["ps", "-o", "lstart=", "-p", str(target_pid)],
        env={**os.environ, "TZ": "UTC", "LC_ALL": "C"},
        capture_output=True,
        text=True,
        check=True,
        timeout=60,  # same bound as the _SUBPROCESS_TIMEOUT_SECONDS the review-pr test modules declare
    ).stdout.rstrip("\n")
    (sessions_dir / str(target_pid)).write_text(f"{session_id}\n{start_time}\n")


@pytest.fixture
def reviewer_findings_session() -> Iterator[tuple[str, Path]]:
    """A fresh uuid4 session id and the directory
    review-pr-reviewer-findings-dir.sh derives for it, removed on teardown.

    The directory sits under the literal /tmp, never tmp_path, because the
    helper hard-codes that root. The uuid keeps parallel workers sharing the
    real /tmp apart. Fails with a message naming the precondition when a
    throwaway directory cannot be created and removed under /tmp (for example
    under a sandbox)."""
    try:
        os.rmdir(tempfile.mkdtemp(dir="/tmp"))
    except OSError:
        pytest.fail("this test needs a writable, unsandboxed literal /tmp directory")
    session_id = str(uuid.uuid4())
    findings_dir = Path(f"/tmp/review-pr-reviewer-findings-{session_id}")
    yield session_id, findings_dir
    if findings_dir.is_symlink() or findings_dir.is_file():
        findings_dir.unlink()
    else:
        shutil.rmtree(findings_dir, ignore_errors=True)


def _write_subagent_jsonl(
    proj: Path, session_id: str, agent_id: str, records: list[dict]
) -> None:
    """Write records to the split subagent layout: <session_id>/subagents/<agent_id>.jsonl."""
    subdir = proj / session_id / SUBAGENT_SUBDIR
    subdir.mkdir(parents=True, exist_ok=True)
    _write_jsonl(subdir / f"{agent_id}.jsonl", records)


def _write_subagent_dispatch(
    proj: Path, session_id: str, agent_id: str, tool_use_id: str, records: list[dict],
    *, agent_type: str = "staff-backend-engineer", description: str = "review",
    requested_model: str | None = None, spawn_depth: int = 1,
) -> None:
    """Write both the .jsonl and its paired .meta.json for a synthetic subagent
    dispatch — _write_subagent_jsonl (above) writes only the .jsonl, never the
    meta.json sidecar reviewer-yield's and subagent-mix's dispatch joins read.
    Matches the real on-disk shape: {"agentType", "description", "toolUseId",
    "spawnDepth"}. spawn_depth marks a nested dispatch with a value above 1;
    where nested dispatches are written on disk is described in
    corpus._index_subagent_dispatches.
    requested_model, when given, adds meta.json's own "model" key —
    absent by default, matching a dispatch that requested no explicit model."""
    _write_subagent_jsonl(proj, session_id, agent_id, records)
    subdir = proj / session_id / SUBAGENT_SUBDIR
    meta = {"agentType": agent_type, "description": description, "toolUseId": tool_use_id, "spawnDepth": spawn_depth}
    if requested_model is not None:
        meta["model"] = requested_model
    (subdir / f"{agent_id}.meta.json").write_text(json.dumps(meta))


def _edit_use(tool_id: str, *, path: str = "/foo.py") -> dict:
    return {"type": "tool_use", "id": tool_id, "name": "Edit", "input": {"file_path": path}}


def _write_use(tool_id: str, content: str, *, path: str = "/scratch/findings.md") -> dict:
    return {"type": "tool_use", "id": tool_id, "name": "Write", "input": {"file_path": path, "content": content}}


def _write_cost_root(base: Path, name: str, proj_slug: str, session_id: str, records: list[dict]) -> Path:
    """Build one --config-dir root's project-dir tree — same shape as
    fake_projects' own PROJECTS_DIR (the root directly contains project-slug
    subdirectories, no extra projects/ layer), parameterized so multi-root
    tests can build more than one root under the same tmp_path."""
    root = base / name
    proj = root / proj_slug
    proj.mkdir(parents=True)
    _write_jsonl(proj / f"{session_id}.jsonl", records)
    return root


def _asst(
    model: str,
    *,
    branch: str = "main",
    sidechain: bool = False,
    ts: str | None = None,
    content: list | None = None,
    request_id: str | None = None,
) -> dict:
    rec: dict = {
        "type": "assistant",
        "gitBranch": branch,
        "isSidechain": sidechain,
        "message": {"model": model, "content": content or [], "usage": {}},
    }
    if ts:
        rec["timestamp"] = ts
    if request_id is not None:
        rec["requestId"] = request_id
    return rec


# Spelled out, not imported from pricing: the code under test parses this model ID out of transcripts.
_SYNTHETIC_MODEL = "<synthetic>"


def _usage_drift_records(request_id: str) -> list[dict]:
    first = _asst("claude-sonnet-5", content=[{"type": "thinking", "thinking": "..."}], request_id=request_id)
    first["message"]["usage"] = {"input_tokens": 100, "output_tokens": 3}
    second = _asst("claude-sonnet-5", content=[{"type": "text", "text": "done"}], request_id=request_id)
    second["message"]["usage"] = {"input_tokens": 999, "output_tokens": 50}
    return [first, second]


def _user_msg(content, *, branch: str = "main", ts: str | None = None) -> dict:
    rec: dict = {"type": "user", "gitBranch": branch, "message": {"content": content}}
    if ts:
        rec["timestamp"] = ts
    return rec


def _task_notification_msg(*, branch: str = "main", ts: str | None = None) -> dict:
    """The user record the harness writes when a background task or subagent finishes."""
    return {**_user_msg(_TASK_NOTIFICATION_TEXT, branch=branch, ts=ts), "origin": {"kind": "task-notification"}}


def _bash_use(tool_id: str, command: str) -> dict:
    return {"type": "tool_use", "id": tool_id, "name": "Bash", "input": {"command": command}}


def _skill_block(tool_id: str, skill: str) -> dict:
    return {"type": "tool_use", "id": tool_id, "name": "Skill", "input": {"skill": skill}}


def _slash_user(skill: str, *, branch: str = "main", ts: str | None = None) -> dict:
    return _user_msg(f"<command-name>/{skill}</command-name>", branch=branch, ts=ts)


def _tool_result(tool_id: str, text: str) -> dict:
    return {"type": "tool_result", "tool_use_id": tool_id, "content": text}


def _compact_boundary_rec() -> dict:
    return {"type": "system", "subtype": "compact_boundary"}


def _non_boundary_system_rec() -> dict:
    return {"type": "system", "subtype": "turn_duration"}


# Non-conversation record types the record-type filters must skip.
# attachment stands in for any such type that carries message.content,
# so a filter that skips only api-request-blob fails the parametrized tests.
_NON_CONVERSATION_CONTENT_RECORD_TYPES = ("api-request-blob", "attachment")


def _api_request_blob_rec(
    content: list, *, agent_id: str | None = None, ts: str | None = None, record_type: str = "api-request-blob",
) -> dict:
    """A request-content copy record: carries message.content blocks but, unlike a real
    assistant/user record, has no isSidechain key. `record_type` is one of
    `_NON_CONVERSATION_CONTENT_RECORD_TYPES`.

    An observed blob record has the top-level keys hash and sessionId.
    Its message has a role.
    It has no timestamp or agentId key.
    The `agent_id` and `ts` parameters add keys the observed blob record lacked.
    """
    rec: dict = {"type": record_type, "message": {"content": content}}
    if agent_id is not None:
        rec["agentId"] = agent_id
    if ts:
        rec["timestamp"] = ts
    return rec


_NO_TOOL_USE_RESULT = object()


def _read_result(tool_id: str, content, *, is_error: bool = False, tool_use_result=_NO_TOOL_USE_RESULT) -> dict:
    """A user-record tool_result for a Read call, shared by the read-scope and read-cost tests. `content` is
    either a plain string (a real Read's text output) or a content-block list (e.g. an image result); the
    string-versus-list split is how an image result is told apart from text. `tool_use_result`, when given
    (None included), is the record's top-level `toolUseResult`; it is absent otherwise."""
    record = _user_msg([{"type": "tool_result", "tool_use_id": tool_id, "content": content, "is_error": is_error}])
    if tool_use_result is not _NO_TOOL_USE_RESULT:
        record["toolUseResult"] = tool_use_result
    return record


def _read_truncation_notice(tool_id: str) -> dict:
    """The attachment record the harness writes beside a Read result it truncated at the token cap.

    The call id sits inside the `attachment` object, not on the record's top level.
    That shape matches the harness's records as observed in transcripts. The banner value here is synthetic.
    If a reviewer-reads report's "no read_truncation_notice" count nears its whole token-cap partial count,
    the harness shape has drifted from this one."""
    return {
        "type": "attachment",
        "attachment": {
            "type": "read_truncation_notice",
            "banner": "synthetic truncation banner",
            "toolUseID": tool_id,
        },
    }


def _agent_use(tool_id: str, subagent_type: str, *, tool_name: str = "Agent", prompt: str = "y") -> dict:
    return {
        "type": "tool_use",
        "id": tool_id,
        "name": tool_name,
        "input": {"subagent_type": subagent_type, "description": "x", "prompt": prompt},
    }


# One edge matrix for a `--since 2026-08-10 --until 2026-08-12` window, shared by the ledger and transcript window tests.
# Each triple is (timestamp, ledger expectation, transcript expectation). The ledger expectation is "in", "out" or
# "event_time" (left out under that field): the ledger accepts only the writer's `Z` form, so an offset is left out there,
# while transcripts convert it through corpus._parse_ts. The transcript expectation is "in" or "out".
_WINDOW_EDGE_TIMESTAMPS = (
    ("2026-08-10T00:00:00Z", "in", "in"),
    ("2026-08-12T23:59:59Z", "in", "in"),
    ("2026-08-13T00:00:00Z", "out", "out"),
    ("2026-08-13T00:30:00+02:00", "event_time", "in"),
    ("not-a-timestamp", "event_time", "out"),
)


def _opus(
    content: list, *, out: int = 100, cr: int = 0, ts: str = "2026-05-19T10:00:00.000Z",
    request_id: str | None = None,
) -> dict:
    """Build an Opus assistant record with explicit usage values -- shared by
    audit-routing's and cost's own tests."""
    rec = _asst(
        "claude-opus-4-7",
        branch="main",
        ts=ts,
        content=content,
        request_id=request_id,
    )
    rec["message"]["usage"] = {
        "input_tokens": 50,
        "output_tokens": out,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": cr,
    }
    return rec


def _priced_opus(
    content: list, *, out: int = 100, cr: int = 0, ts: str = "2026-05-19T10:00:00.000Z",
    model: str = "claude-opus-5", request_id: str | None = None,
) -> dict:
    """Build a priced-Opus assistant record (default claude-opus-5, in
    _MODEL_BASE_INPUT_RATES) for audit-routing's dollar-headline tests —
    _opus()'s claude-opus-4-7 is deliberately unpriced."""
    rec = _asst(model, branch="main", ts=ts, content=content, request_id=request_id)
    rec["message"]["usage"] = {
        "input_tokens": 50,
        "output_tokens": out,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": cr,
    }
    return rec


def _priced(
    model: str,
    *,
    input: int = 0,
    cache_read: int = 0,
    ephemeral_1h: int = 0,
    ephemeral_5m: int = 0,
    output: int = 0,
    flat_cache_creation: int | None = None,
    ts: str = "2026-05-19T10:00:00.000Z",
    branch: str = "main",
    request_id: str | None = None,
    content: list | None = None,
    speed: str | None = None,
    inference_geo: str | None = None,
) -> dict:
    """Build an assistant record with explicit priced usage fields for cost tests.

    flat_cache_creation=None (the default) emits the nested cache_creation
    block from ephemeral_1h/ephemeral_5m, with the flat cache_creation_input_tokens
    field set to their sum — matching every real usage record sampled, where the
    two always agree. flat_cache_creation=N omits the nested block entirely and
    emits only the flat field (the pre-nested-block fallback shape), ignoring
    ephemeral_1h/ephemeral_5m. branch="main" by default so every pre-existing
    call site (predating --branches) is unaffected. content=None (the default)
    keeps every pre-existing call site's empty-content shape; rearm-backtest's
    boundary-detection tests pass real tool_use/tool_result blocks instead,
    needing both a realistic content shape and known, priced usage in one record.
    speed/inference_geo default to None (field absent), matching every usage
    record sampled outside fast-mode/data-residency requests.
    """
    rec = _asst(model, branch=branch, ts=ts, content=content if content is not None else [], request_id=request_id)
    usage: dict = {
        "input_tokens": input,
        "output_tokens": output,
        "cache_read_input_tokens": cache_read,
    }
    if flat_cache_creation is not None:
        usage["cache_creation_input_tokens"] = flat_cache_creation
    else:
        usage["cache_creation_input_tokens"] = ephemeral_1h + ephemeral_5m
        usage["cache_creation"] = {
            "ephemeral_1h_input_tokens": ephemeral_1h,
            "ephemeral_5m_input_tokens": ephemeral_5m,
        }
    if speed is not None:
        usage["speed"] = speed
    if inference_geo is not None:
        usage["inference_geo"] = inference_geo
    rec["message"]["usage"] = usage
    return rec


def _priced_sidechain_asst(
    model: str, *, input_tokens: int = 0, output_tokens: int = 0, cache_read_tokens: int = 0,
    ts: str | None = None, branch: str = "main",
) -> dict:
    """Build a sidechain assistant record with explicit, flat-priced usage
    fields, for subagent-mix's Actual $/Counterfactual $ dollar-column tests
    -- a sidechain counterpart to TestCost's own _priced (cache-write-split
    fidelity is irrelevant to these tests' hand-computed input-token math)."""
    rec = _asst(model, branch=branch, sidechain=True, ts=ts, content=[])
    rec["message"]["usage"] = {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cache_read_input_tokens": cache_read_tokens,
        "cache_creation_input_tokens": 0,
    }
    return rec


def _signed_priced_turn(
    record_id: int, *, model: str, branch: str, ts: str, cwd: str | None = None, content: list | None = None,
    sidechain: bool = False,
) -> dict:
    """A priced turn whose output-token count is its record id, a distinct power of two,
    so any token or dollar total decodes back to the set of records that summed into it."""
    rec = _priced(model, output=record_id, branch=branch, ts=ts, content=content)
    if sidechain:
        rec["isSidechain"] = True
    if cwd is not None:
        rec["cwd"] = cwd
    return rec


def _record_ids_in(total_output_tokens: int) -> frozenset[int]:
    return frozenset(1 << bit for bit in range(total_output_tokens.bit_length()) if total_output_tokens >> bit & 1)


def _dollars_per_output_token(model: str) -> float:
    usage = _priced(model, output=1)["message"]["usage"]
    dollars_by_class, _context, _unpriced = pricing._price_turn(model, usage)
    return sum(dollars_by_class.values())


def _record_ids_in_dollars(dollars: float, model: str) -> frozenset[int]:
    return _record_ids_in(round(dollars / _dollars_per_output_token(model)))


def _declare_second_account(tmp_path: Path, monkeypatch, name: str) -> Path:
    """A second call replaces the first declaration rather than adding to it."""
    account = tmp_path / name
    (account / "projects").mkdir(parents=True)
    roots_file = tmp_path / "roots"
    roots_file.write_text(f"{account}\n")
    monkeypatch.setenv("TRANSCRIPT_CONFIG_DIRS_FILE", str(roots_file))
    return account


def _two_declared_roots(tmp_path, monkeypatch) -> list[Path]:
    """Active profile (acct-a) plus one declared root (acct-b, via
    TRANSCRIPT_CONFIG_DIRS_FILE) -- the minimal multi-root setup where a call
    site that forgot to thread `roots` is distinguishable from one that
    threaded it correctly (both look identical at one root, since
    _resolve_project_scope's own internal default is also (PROJECTS_DIR,)).
    Pins both PROJECTS_DIR (_resolve_scan_roots' base, used by 18 of the 19
    funnel subcommands) and CLAUDE_CONFIG_DIR (config_dir(), which
    _resolve_cost_roots reads independently for cost/context-distribution) at
    the same acct-a, so every subcommand agrees on the same two-root list."""
    acct_a = tmp_path / "acct-a"
    (acct_a / "projects").mkdir(parents=True)
    monkeypatch.setattr(scope, "PROJECTS_DIR", acct_a / "projects")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(acct_a))
    acct_b = _declare_second_account(tmp_path, monkeypatch, "acct-b")
    return [acct_a / "projects", acct_b / "projects"]


def _option_help(parser: argparse.ArgumentParser, option_string: str) -> str:
    """The option's own help string, which no terminal width wraps."""
    return parser._option_string_actions[option_string].help


def _hook_deny(
    hook_name: str, *, stringified: bool = False, branch: str = "main", ts: str | None = None
) -> dict:
    """Build an attachment/hook_blocking_error record using the real transcript shape.

    Real transcripts nest the human-readable denial text in a "blockingError" key
    inside the blockingError dict (alongside a "command" key).

    When stringified=True, the outer blockingError value is a JSON-encoded string
    of that dict rather than the dict itself (as seen in some real transcripts).

    branch/ts mirror the sibling _hook_deny_current — a synthetic attachment
    denial carries its own gitBranch/timestamp too, so tests can distinguish an
    implementation that reads the record's own branch from one that only
    exercises the carry-forward path.
    """
    human_message = f"Hook '{hook_name}' blocked the operation"
    error_dict = {"blockingError": human_message, "command": "git commit -m x"}
    blocking_error = json.dumps(error_dict) if stringified else error_dict
    rec: dict = {
        "type": "attachment",
        "gitBranch": branch,
        "attachment": {
            "type": "hook_blocking_error",
            "hookName": hook_name,
            "toolUseID": f"toolu_{hook_name[:8]}",
            "blockingError": blocking_error,
        },
    }
    if ts:
        rec["timestamp"] = ts
    return rec


def _hook_deny_current(
    message: str,
    *,
    tool_id: str = "toolu_cur",
    ts: str | None = None,
    branch: str = "main",
    tool_denial_kind: str | None = None,
    is_error: bool = True,
) -> dict:
    """Build a current-format hook denial.

    Newer Claude Code transcripts no longer emit a hook_blocking_error
    attachment record — a denial surfaces only as a user record whose
    tool_result block carries is_error and the denial text. tool_denial_kind
    mirrors the real toolDenialKind field, which lives on this parent user
    record, not on the tool_result block itself.
    """
    rec: dict = {
        "type": "user",
        "gitBranch": branch,
        "isSidechain": False,
        "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": tool_id,
             "content": message, "is_error": is_error},
        ]},
    }
    if ts:
        rec["timestamp"] = ts
    if tool_denial_kind:
        rec["toolDenialKind"] = tool_denial_kind
    return rec


_DENY_GATE_LABEL_DECLARATION_RE = re.compile(r'^DENY_GATE_LABEL="([^"]*)"', re.MULTILINE)


def _deny_gate_label_declarations(hook_name: str) -> list[str]:
    text = (HOOKS_DIR / hook_name).read_text()
    return _DENY_GATE_LABEL_DECLARATION_RE.findall(text)


def _declared_deny_gate_label(hook_name: str) -> str:
    declarations = _deny_gate_label_declarations(hook_name)
    assert len(declarations) == 1, (
        f"{hook_name}: expected exactly one DENY_GATE_LABEL declaration, found {len(declarations)}"
    )
    return declarations[0]


def _skill_use(tool_id: str, skill: str) -> dict:
    return {"type": "tool_use", "id": tool_id, "name": "Skill", "input": {"skill": skill}}


def _skill_use_rec(skill: str, ts: str, branch: str = "main", tool_id: str = "s1", **asst_kwargs) -> dict:
    """Main-thread assistant record containing a Skill tool_use.

    Pass distinct tool_id values when two invocations appear in the same session
    to match production transcript invariants (tool_use ids are unique per block).
    Extra keyword arguments (e.g. request_id, sidechain) forward to _asst.
    """
    return _asst("claude-sonnet-4-6", branch=branch, ts=ts, content=[_skill_use(tool_id, skill)], **asst_kwargs)


def _attr_ts(minute: int) -> str:
    """Strictly increasing timestamps for branch-attribution fixtures: one minute apart
    within one hour of 2026-05-12 (ISO 2026-W20)."""
    return f"2026-05-12T12:{minute:02d}:00.000Z"


def _read_use(
    tool_id: str, file_path: str, *, offset: int | None = None, limit: int | None = None,
    allow_large: bool | None = None,
) -> dict:
    """Build a Read tool_use block with the given file_path. `allow_large` is absent from the input unless given."""
    tool_input: dict = {"file_path": file_path}
    if offset is not None:
        tool_input["offset"] = offset
    if limit is not None:
        tool_input["limit"] = limit
    if allow_large is not None:
        tool_input["allow_large"] = allow_large
    return {"type": "tool_use", "id": tool_id, "name": "Read", "input": tool_input}


def _stub_worktree_paths(monkeypatch, worktree_paths: Sequence[str]) -> list[str]:
    """Make `scope._repo_worktree_paths` return `worktree_paths` without asking git, whose fail-closed guards need
    a real checkout. Returns the list each call's command label is appended to."""
    command_labels: list[str] = []

    def worktree_paths_stub(command_label: str) -> list[str]:
        command_labels.append(command_label)
        return list(worktree_paths)

    monkeypatch.setattr(scope, "_repo_worktree_paths", worktree_paths_stub)
    return command_labels


def _exit_plan_mode(tool_id: str = "epm1") -> dict:
    return {"type": "tool_use", "id": tool_id, "name": "ExitPlanMode", "input": {}}


def _thinking_block() -> dict:
    return {"type": "thinking", "thinking": "some thought"}


# The project directory `fake_projects` creates, and the slug `_this_repo_args` seeds as this repo's worktree.
_PROJECT_SLUG = "-home-user-testrepo"


def _this_repo_args(*, this_repo: bool = True, projects: str = "*") -> object:
    """Pre-seeds args._this_repo_slugs -- the cache _resolve_project_scope reads first -- so scope resolution
    does not ask git for this repo's worktrees."""
    return type("A", (), {
        "this_repo": this_repo,
        "projects": projects,
        "_this_repo_slugs": [_PROJECT_SLUG],
    })()


@pytest.fixture()
def fake_projects(tmp_path, monkeypatch):
    """Isolated single-account corpus: patches scope.PROJECTS_DIR and each package
    module's by-name config_dir binding directly, so a test file needs no shim
    loader to use it.

    _resolve_cost_roots (subagents, subagent-mix, cost, context-distribution)
    derives its default root from a fresh config_dir() call, not from the
    PROJECTS_DIR patch above — without this, a subcommand routed through
    _resolve_cost_roots would silently fall back to this machine's real
    config dir instead of this fixture's isolated tmp_path. cost_ledger,
    ledger_common, and pr_cost_ledger each bind config_dir by name from _config_dir, mirroring
    scope.py's own binding, so all three are patched too -- four bindings of the same initial
    value, each the sole read path for its own still-independent call sites.
    """
    projects = tmp_path / "projects"
    proj = projects / _PROJECT_SLUG
    proj.mkdir(parents=True)
    monkeypatch.setattr(scope, "PROJECTS_DIR", projects)
    monkeypatch.setattr(scope, "config_dir", lambda: tmp_path)
    monkeypatch.setattr(cost_ledger, "config_dir", lambda: tmp_path)
    monkeypatch.setattr(ledger_common, "config_dir", lambda: tmp_path)
    monkeypatch.setattr(pr_cost_ledger, "config_dir", lambda: tmp_path)
    return proj


@pytest.fixture()
def ancestor_project_dir(fake_projects, monkeypatch) -> Path:
    """Make `WORKTREE_PATH` this repo's one worktree and return the project directory, not yet created, of
    sessions started in its parent."""
    _stub_worktree_paths(monkeypatch, [WORKTREE_PATH])
    return fake_projects.parent / PARENT_SLUG


@pytest.fixture()
def scrubbed_git_environment(monkeypatch):
    """Removes every variable production strips before `git -C <checkout>`, so a test that runs real git in a
    scratch repository cannot be redirected to the repository the test run itself sits in."""
    for variable in redaction._REPOSITORY_LOCATING_GIT_VARIABLES:
        monkeypatch.delenv(variable, raising=False)


@pytest.fixture()
def stub_repo_tracked_agent_types(monkeypatch):
    """Opt-in factory: calling it with agent type names makes redaction treat exactly those, plus the built-in
    types, as this repo's tracked agent types, so a test needs no git repo or cache_clear to isolate the
    allowlist."""
    def _stub(*extra_names: str) -> None:
        tracked = redaction._BUILT_IN_AGENT_TYPES | frozenset(extra_names)
        monkeypatch.setattr(redaction, "_repo_tracked_agent_type_names", lambda: tracked)
    return _stub


@pytest.fixture
def default_int_str_digit_limit():
    """Pins the interpreter's default 4300-digit limit so a contributor's PYTHONINTMAXSTRDIGITS cannot change the outcome."""
    previous_limit = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(4300)
    try:
        yield
    finally:
        sys.set_int_max_str_digits(previous_limit)


@pytest.fixture()
def fake_config_dir_factory(tmp_path):
    """Factory for extra --config-dir roots: each call builds a fresh config
    dir (with its own projects/ subdirectory) under tmp_path, independent of
    fake_projects' own PROJECTS_DIR — cost's multi-root tests use this to
    build a second (and third) account profile."""
    def _make(name: str) -> Path:
        config_dir_path = tmp_path / name
        (config_dir_path / "projects").mkdir(parents=True)
        return config_dir_path
    return _make


@pytest.fixture()
def cost_ledger_file(tmp_path, monkeypatch):
    """Isolated docs/cost-ledger.md: a fresh file with the canonical header/
    separator and zero data rows, matching the real committed file's own
    shape. _cost_ledger_path is monkeypatched (on `cost_ledger`) so every test in
    this section reads/writes this file, never this repo's own tracked ledger."""
    ledger_path = tmp_path / "cost-ledger.md"
    ledger_path.write_text(
        "# Cost-trend ledger\n\n"
        + cost_ledger._COST_LEDGER_HEADER_LINE + "\n"
        + cost_ledger._COST_LEDGER_SEPARATOR_LINE + "\n"
    )
    monkeypatch.setattr(cost_ledger, "_cost_ledger_path", lambda: ledger_path)
    return ledger_path


def _seed(ledger: Path, *lines: str) -> None:
    ledger.write_text(ledger.read_text() + "".join(f"{line}\n" for line in lines))


def _opt_in_cost_ledger(config_dir: Path) -> None:
    append_config_rows(config_dir, "cost_ledger_recording = true\n")


_COST_LEDGER_MACHINE = "7e57c0de"


@pytest.fixture()
def cost_ledger_enabled(tmp_path, monkeypatch, fake_projects):
    """Isolated config dir carrying a `cost_ledger_recording = true` row and a
    seeded machine identity.

    - Sets `CLAUDE_CONFIG_DIR` explicitly rather than relying on
      `_isolate_transcript_corpus_lookups`'s coincidental tmp-path match.
      `_cost_ledger_report`'s sentinel check resolves `config_dir` through
      `_config.py`'s own binding, so patching
      `cost_ledger.config_dir` alone has no effect on it.
    - The env var alone is not sufficient either. `fake_projects`
      monkeypatches `cost_ledger.config_dir` to its own `tmp_path`,
      which wins over the env var since it never re-reads the environment.
    - Declaring `fake_projects` as this fixture's own parameter (not just
      requested alongside it) makes pytest's fixture graph run it first,
      regardless of a test's own parameter order.
    - `cost_ledger.config_dir` and `ledger_common.config_dir` are
      both patched again here so they and `_config.config_enabled()`'s
      env-var-based resolution all agree on the same directory.
    """
    cfg_dir = tmp_path / "isolated-claude-config"
    cfg_dir.mkdir()
    _opt_in_cost_ledger(cfg_dir)
    (cfg_dir / ledger_common._MACHINE_IDENTITY_FILENAME).write_text(_COST_LEDGER_MACHINE)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg_dir))
    monkeypatch.setattr(cost_ledger, "config_dir", lambda: cfg_dir)
    monkeypatch.setattr(ledger_common, "config_dir", lambda: cfg_dir)
    return cfg_dir


@pytest.fixture(autouse=True)
def _guard_shell_exec(monkeypatch, tmp_path_factory):
    """Fail a test that execs a shell file in a way that can pass without the file running.
    The wrapper lives in helpers.install_shell_exec_guard; each test tree defines its own
    fixture because importing one into a conftest trips ruff F401.
    It also fails a launch under the scaled timeout shim whose PATH holds a stub write_prewarmed_stub did not write."""
    install_shell_exec_guard(monkeypatch)
    install_unwarmed_stub_guard(monkeypatch, tmp_path_factory.getbasetemp())


@pytest.fixture(autouse=True)
def _clear_adapter_env(monkeypatch):
    """_lib_adapter_session_pair reads CLAUDE_CONFIG_ADAPTER_SESSION_ID and
    CLAUDE_CONFIG_ADAPTER_HOST_PID from its own environment. A suite run from a
    Cursor agent's Shell call inherits both, and the builders that copy the
    parent environment would pass a real value to the scripts under test.
    test_cursor_adapter_scripts_env_scrub.py runs this fixture's own test.
    """
    clear_adapter_environment(monkeypatch)


def _pin_transcript_corpus_lookups(tmp_path, monkeypatch):
    """Pin both env vars transcript-analysis.py's root resolution reads, so no
    test in this suite can accidentally scan or declare against this
    workstation's real ~/.claude. Also unset PR_COST_LEDGER_PATH and COST_LEDGER_PATH, each of which replaces
    a ledger's path and so would send a ledger reader or writer to a workstation's exported ledger.

    Pinning only TRANSCRIPT_CONFIG_DIRS_FILE is insufficient:
    _resolve_scan_roots/_resolve_cost_roots' base is PROJECTS_DIR/config_dir()
    (config_dir()/"projects" at import), and config_dir() reads $HOME when
    CLAUDE_CONFIG_DIR is unset — on a real workstation with a populated
    ~/.claude, an unpinned test would scan the real corpus; in CI, where
    $HOME/.claude is simply absent, the same test would pass for an unrelated
    reason. Both must be pinned for the isolation to be real rather than
    CI-only. TRANSCRIPT_CONFIG_DIRS_FILE points at a nonexistent path by
    default (declared_transcript_roots() treats a missing file as a silent
    single-root no-op), so an ordinary test never sees a declared root unless
    it opts in by writing that path itself.

    test_post_crash_sessions.py's own
    test_main_smoke_against_live_environment_no_traceback is a deliberate,
    documented exception to this isolation (it asserts no hardcoded counts,
    only a clean run) — this fixture does not special-case it, since pinning
    CLAUDE_CONFIG_DIR to an empty tmp dir still satisfies that test's actual
    assertions.

    It also calls helpers.isolate_transcript_archive, so an in-process reader sees no transcript archive.
    """
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "isolated-claude-config"))
    monkeypatch.setenv("TRANSCRIPT_CONFIG_DIRS_FILE", str(tmp_path / "nonexistent-transcript-config-dirs"))
    monkeypatch.delenv("PR_COST_LEDGER_PATH", raising=False)
    monkeypatch.delenv("COST_LEDGER_PATH", raising=False)
    isolate_transcript_archive(monkeypatch)


def archive_free_env(env: dict[str, str] | None = None) -> dict[str, str]:
    """A copy of `env` (default `os.environ`) whose HOME is `ARCHIVE_FREE_HOME`, for a test that spawns the CLI.

    A HOME the caller chose stays: only an absent HOME or the inherited one is replaced.
    """
    spawn_env = dict(os.environ if env is None else env)
    if "HOME" not in spawn_env or spawn_env["HOME"] == os.environ.get("HOME"):
        spawn_env["HOME"] = ARCHIVE_FREE_HOME
    return spawn_env


@pytest.fixture(autouse=True)
def _isolate_transcript_corpus_lookups(tmp_path, monkeypatch):
    """The helper's docstring owns the rationale."""
    _pin_transcript_corpus_lookups(tmp_path, monkeypatch)


@pytest.fixture(autouse=True)
def _reset_pricing_format_drift_flags(monkeypatch):
    """Reset pricing's two per-process format-drift flags before every test.

    pytest-xdist's default --dist=load doesn't group by file, so a test that
    trips _warn_if_run_usage_drift or _warn_if_subagent_format_drift (e.g.
    test_transcript_subagents_format_drift.py's and test_transcript_reviewer_yield.py's own
    drift-canary tests) would otherwise leak a fired flag into a later
    _cost_report test sharing the same worker, intermittently tripping its
    PRICING INTEGRITY banner for an unrelated reason. monkeypatch.setattr
    (not a bare assignment) so the prior value is restored on teardown too.
    """
    monkeypatch.setattr(pricing, "_usage_drift_warned", False)
    monkeypatch.setattr(pricing, "_subagent_format_drift_detected", False)


def _stub_one_worktree_repo(monkeypatch: pytest.MonkeyPatch, worktree: str) -> None:
    stub_git_worktree_listing(monkeypatch, worktree_porcelain(worktree), worktree, worktree)
