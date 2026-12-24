"""What the tests that run `review-ledger.sh` share: the schema version, flag values and rejection text it emits,
the argv builders, and the runners.

The texts are spelled out, not derived from the script, so a change to its wording, value set or schema version
fails the tests until this module follows it.
This module holds no test class. The one exception to "spelled out" is `_DEFER_CRITERION_NAMES`, which it derives from
code-review/SKILL.md at import, so the skill file is the single list the tests compare the script against.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
from collections.abc import Sequence
from pathlib import Path

from helpers import (
    CLAUDE_DIR,
    CODE_REVIEW_DEFER_CRITERIA_HEADING,
    CODE_REVIEW_INVALID_DEFER_HEADING,
    SCRIPTS_DIR,
    SKILLS_DIR,
)

from .conftest import _review_ledger_path, _seed_session

CURRENT_SCHEMA_VERSION = 8

PASS_KINDS = ("staged", "cumulative", "review-pr", "other")

PASS_KIND_MISSING_MESSAGE = "--pass-kind is required and missing"

PASS_ONE_OF_PREFIX = "Pass one of: "

PASS_KIND_LISTING = f"{PASS_ONE_OF_PREFIX}{', '.join(PASS_KINDS)}\n"

ROUND_CAP_VERDICTS = ("re-plan", "noise", "one-defect")

ROUND_CAP_VERDICT_LISTING = f"{PASS_ONE_OF_PREFIX}{', '.join(ROUND_CAP_VERDICTS)}"


def pass_kind_unknown_message(value: str) -> str:
    return f"--pass-kind '{value}' is not a pass kind"


def pass_kind_conflict_notice(round: str, stored_kind: str) -> str:
    return (
        f"round {round} already holds a row with pass kind '{stored_kind}', "
        "so the round now reads as an unknown pass kind"
    )


def words_listed_after_pass_one_of(stderr: str) -> set[str]:
    listing = stderr.split(PASS_ONE_OF_PREFIX, 1)[1].splitlines()[0]
    return {word.strip() for word in listing.split(",")}


REVIEW_LEDGER_SCRIPT = SCRIPTS_DIR / "review-ledger.sh"

SID = "test-session-abc"


def _run(
    args: list[str], cwd, home, extra_env: dict | None = None, timeout: float | None = None
) -> subprocess.CompletedProcess:
    env = {**os.environ, "HOME": str(home)}
    env.pop("CLAUDE_CONFIG_DIR", None)
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        ["bash", str(REVIEW_LEDGER_SCRIPT)] + args,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def _git_output(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def _ledger_path(home: Path, repo: Path, session_id: str = SID) -> Path:
    return _review_ledger_path(home, repo, session_id)


def _ledger_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def _logged_id(home: Path, repo: Path) -> str:
    """The id of the one row in the resolved ledger file."""
    (row,) = _ledger_rows(_ledger_path(home, repo))
    return row["id"]


# An ADDRESS row requires a source, so an ADDRESS append that names none cites this one.
_ADDRESS_SOURCE = "foo.py:12"


def _append_prefix(round: str | None, pass_kind: str | None) -> list[str]:
    prefix = ["append", "code-review"]
    for flag, value in (("--round", round), ("--pass-kind", pass_kind)):
        if value is not None:
            prefix += [flag, value]
    return prefix


def _append_args(
    finding: str = "Missing error handling in foo()",
    disposition: str = "ADDRESS",
    rationale: str = "fixed inline",
    source: str | None = None,
    round: str | None = "1",
    pass_kind: str | None = "staged",
    authoring_agent: str | None = None,
    authoring_effort: str | None = None,
    decided_by: str | None = None,
    engineer_quote: str | None = None,
    defer_criterion: str | None = None,
    ref: str | None = None,
    cited_line: str | None = None,
    enforcement_invariant: bool = False,
    carry_forward: bool = False,
    reviewers: Sequence[str] = ("staff-sdet",),
    relog: bool = False,
    stop: str | None = None,
    architect_matched: str | None = None,
) -> list[str]:
    if source is None and disposition == "ADDRESS":
        source = _ADDRESS_SOURCE
    args = [
        *_append_prefix(round, pass_kind),
        "--finding",
        finding,
        "--disposition",
        disposition,
        "--rationale",
        rationale,
    ]
    optional_valued_flags = [
        ("--source", source),
        ("--authoring-agent", authoring_agent),
        ("--authoring-effort", authoring_effort),
        ("--decided-by", decided_by),
        ("--engineer-quote", engineer_quote),
        ("--defer-criterion", defer_criterion),
        ("--ref", ref),
        ("--cited-line", cited_line),
        ("--stop", stop),
        ("--architect-matched", architect_matched),
    ]
    for flag, value in optional_valued_flags:
        if value is not None:
            args += [flag, value]
    for lane in reviewers:
        args += ["--reviewer", lane]
    if enforcement_invariant:
        args.append("--enforcement-invariant")
    if carry_forward:
        args.append("--carry-forward")
    if relog:
        args.append("--relog")
    return args


def _clean_args(round: str | None = "1", pass_kind: str | None = "staged") -> list[str]:
    """A CLEAN append, which the script rejects when it also carries a finding, rationale, source or lane."""
    return [*_append_prefix(round, pass_kind), "--disposition", "CLEAN"]


def _non_finding_args(
    disposition: str, rationale: str, round: str, pass_kind: str = "staged", **extra_flags: str
) -> list[str]:
    """An append of a kind that records no finding: no finding, source or lane is passed."""
    args = [*_append_prefix(round, pass_kind), "--disposition", disposition, "--rationale", rationale]
    for flag, value in extra_flags.items():
        args += [f"--{flag.replace('_', '-')}", value]
    return args


def _flag_removed(args: list[str], flag: str) -> list[str]:
    flag_index = args.index(flag)
    return args[:flag_index] + args[flag_index + 2:]


def _without_source(args: list[str]) -> list[str]:
    return _flag_removed(args, "--source")


# A DEFER criterion and a range-form source are required, so every DEFER append
# in these tests goes through this builder.
_DEFER_CRITERION = "orthogonal-scope"
_DEFER_SOURCE = "file.txt:1-2"


def _defer_args(**overrides) -> list[str]:
    params = {
        "disposition": "DEFER", "source": _DEFER_SOURCE, "defer_criterion": _DEFER_CRITERION,
        "rationale": "orthogonal scope",
    }
    params.update(overrides)
    return _append_args(**params)


def _decide_then_carry_as_another_session(isolated_home, git_repo, decision_args, carry_overrides):
    """Session A logs `decision_args` on a feature branch, then session B appends a
    DEFER carry of it, with `carry_overrides` replacing the carry's flags.
    Returns B's result and the decision's id."""
    _git(git_repo, "checkout", "-q", "-b", "feature")
    _seed_session(isolated_home, "session-a")
    decision = _run(decision_args, cwd=git_repo, home=isolated_home)
    assert decision.returncode == 0, decision.stderr
    decision_id = _logged_id(isolated_home, git_repo)
    _seed_session(isolated_home, "session-b")
    carry = {
        "disposition": "DEFER", "decided_by": "carry", "ref": decision_id, "round": "2", "finding": "raised again",
        "rationale": "same failure mode", "source": "file.txt:1-2", "cited_line": "file.txt:1",
        "defer_criterion": _DEFER_CRITERION, **carry_overrides,
    }
    return _run(_append_args(**carry), cwd=git_repo, home=isolated_home), decision_id


def _code_review_skill_text() -> str:
    """code-review/SKILL.md's text, or empty when the file is missing or unreadable. The parity helpers run at
    import, so a moved skill file must fail only the tests that use them, not collection of the whole test file."""
    try:
        return (SKILLS_DIR / "code-review" / "SKILL.md").read_text()
    except OSError:
        return ""


def _slug(phrase: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", phrase.lower()).strip("-")


def _skill_defer_criterion_names() -> list[str]:
    """The criteria of code-review/SKILL.md's closed DEFER list, each
    named by the slug of its bold lead phrase up to the first comma. Empty
    when the skill file is missing or its markers are gone, so a moved or
    reworded skill fails the parity tests that use it instead of failing
    collection of every test file that imports this module."""
    skill_text = _code_review_skill_text()
    try:
        section = skill_text.split(CODE_REVIEW_DEFER_CRITERIA_HEADING)[1].split(CODE_REVIEW_INVALID_DEFER_HEADING)[0]
    except IndexError:
        return []
    return [_slug(lead.split(",")[0]) for lead in re.findall(r"^\d\. \*\*(.+?)\*\*", section, re.MULTILINE)]


_DEFER_CRITERION_NAMES = _skill_defer_criterion_names()


_LIB_APPEND_JSON_LINE_LOCKED_DEFINITION_RE = re.compile(
    r"^(function\s+)?_lib_append_json_line_locked\s*\(\)"
)


def _iter_lib_append_json_line_locked_call_sites(root: Path = CLAUDE_DIR):
    """Yields (path, dedup_filter_arg) for every _lib_append_json_line_locked
    call site under ROOT (CLAUDE_DIR by default, overridable for a
    synthetic-fixture test), so the DEDUP_KEY_JQ_FILTER static-literal
    invariant TestReviewLedgerDedupFilterIsStaticLiteral pins is checked across claude/.claude/ rather
    than only against review-ledger.sh's own text."""
    # Matched anywhere on a line rather than only at its start, so a call
    # inside `if _lib_append_json_line_locked ...; then`, `x=$(_lib_append_json_line_locked
    # ...)`, or after a `;` is still caught. This deliberately doesn't
    # encode shell command-word grammar to detect those shapes.
    # The trailing whitespace lookahead excludes a bare mention like
    # `# _lib_append_json_line_locked, and ...` or `printf
    # '_lib_append_json_line_locked: dedup check failed...'`, where the
    # identifier is immediately followed by punctuation rather than an
    # argument.
    call_re = re.compile(r"(?<![A-Za-z0-9_])_lib_append_json_line_locked(?=\s)")
    for sh_file in sorted(root.rglob("*.sh")):
        source = sh_file.read_text()
        for match in call_re.finditer(source):
            line_start = source.rfind("\n", 0, match.start()) + 1
            line_end = source.find("\n", match.start())
            line = source[line_start : line_end if line_end != -1 else len(source)]
            # Excludes a #-prefixed usage-comment line (e.g. the
            # `# _lib_append_json_line_locked FILE LOCK_FILE LINE ...`
            # header comment in _lib.sh), which the lookahead above doesn't
            # catch since it's followed by whitespace like a real call.
            if line.lstrip().startswith("#"):
                continue
            # Excludes the function's own definition line
            # (`_lib_append_json_line_locked() {` or `function
            # _lib_append_json_line_locked() {`, with or without a space
            # before the parens).
            if _LIB_APPEND_JSON_LINE_LOCKED_DEFINITION_RE.match(line.lstrip()):
                continue
            rest = source[match.start() :]
            lines = rest.splitlines(keepends=True)
            statement_lines = [lines[0]]
            idx = 0
            while statement_lines[-1].rstrip("\n").rstrip().endswith("\\") and idx + 1 < len(lines):
                idx += 1
                statement_lines.append(lines[idx])
            statement = re.sub(r"\\\s*\n", " ", "".join(statement_lines))
            # posix=False preserves each token's quote characters, which the
            # single-quoted-token extraction below depends on — the default
            # posix=True strips quotes and would break this silently.
            try:
                tokens = shlex.split(statement, posix=False)
            except ValueError as e:
                raise ValueError(f"{sh_file}: could not tokenize statement: {statement!r}") from e
            assert len(tokens) >= 5, (
                f"{sh_file}: _lib_append_json_line_locked call has fewer than 4 arguments: {statement!r}"
            )
            # The dedup-filter argument is the only positional argument the
            # contract requires to be single-quoted, so it's identified by
            # that shape rather than a fixed token index. A fixed index
            # breaks when an earlier double-quoted argument contains a
            # backslash-escaped `"`, since shlex.split(posix=False) doesn't
            # process escapes inside double quotes and splits that argument
            # into two tokens, shifting every later index by one.
            quoted_tokens = [t for t in tokens[1:] if t.startswith("'") and t.endswith("'")]
            assert len(quoted_tokens) == 1, (
                f"{sh_file}: expected exactly one single-quoted argument (the dedup filter) "
                f"in _lib_append_json_line_locked call, found {len(quoted_tokens)}: {statement!r}"
            )
            yield sh_file, quoted_tokens[0]
