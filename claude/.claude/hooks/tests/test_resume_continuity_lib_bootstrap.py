"""Bootstrap tests for _resume-continuity-lib.sh.

They pin the library's source-time check of the core functions it calls, that _lib.sh never sources
it, and how each consumer behaves when the library is missing or empty. The helpers' own behavior is
in test_resume_continuity_lib.py.

No static check makes a consumer source the library. Each consumer's baseline arm below fails when
that consumer stops sourcing it, and nothing covers a fifth consumer. The "core never sources the
library" cases cannot see a source inside a core function that no test calls.
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest
from helpers import (
    SCRIPTS_DIR,
    _symlink_if_absent,
    announced_route,
    code_span_command,
    post_clear_hook_inputs,
    read_input,
    run_hook,
    run_hook_reason,
    write_continuity_file,
    write_input,
)

from ._lib_sh_helpers import (
    _LIB_SH,
    _RESUME_CONTINUITY_LIB_SH,
    CONSUMED_DAY_FILE_GLOB,
    core_shim_text,
    replace_linked_library,
    resume_context_destinations,
    resume_context_index_dir,
)
from .conftest import requires_jq
from .test_announce_resume_command import ANNOUNCE_HOOK
from .test_consume_durable_continuity_file_on_read import CONSUME_HOOK
from .test_deny_env_reads import DENY_ENV_READS_HOOK

LIBRARY_NAME = _RESUME_CONTINUITY_LIB_SH.name

# The three core functions the library calls, and the one stderr line it prints when one is missing.
CORE_FUNCTIONS = ("_lib_capped", "_lib_jq", "_lib_passes_path_char_allowlist")
SOURCE_CHECK_FAILURE_LINE = (
    "_resume-continuity-lib.sh: source _lib.sh first; "
    "it defines _lib_capped, _lib_jq and _lib_passes_path_char_allowlist\n"
)

# Everything the library defines or assigns at source time.
CLUSTER_FUNCTIONS = (
    "_lib_resume_context_tmpdir_root",
    "_lib_resume_context_index_dir",
    "_lib_print_recovery_hint",
    "_lib_linked_worktree_root",
    "_lib_transcript_worktree_binding",
    "_lib_continuity_file_resume_cwd",
    "_lib_resume_cwd_scan_line",
    "_lib_normalize_resume_cwd_token",
    "_lib_resume_context_verdict",
    "_lib_collect_pending_continuity_files",
    "_lib_is_pending_continuity_file",
    "_lib_sanitize_for_terminal",
)
CLUSTER_SCALARS = (
    "_LIB_RESUME_CWD_UNUSABLE",
    "_LIB_RESUME_CWD_TAIL_BYTES",
    "_LIB_RESUME_CWD_LINE_TOKEN",
    "_LIB_RESUME_CWD_NORMALIZED",
)

# The `set` options and source form of the announce hook (guarded source) and of the three scripts (plain source).
_GUARDED_SOURCE_SCRIPT = """\
set -uo pipefail
if [ -n "$2" ]; then . "$2"; fi
before=$(declare -F)
if . "$1"; then status=0; else status=$?; fi
after=$(declare -F)
printf 'status:%s\\n' "$status"
if [ "$before" = "$after" ]; then printf 'listing:unchanged\\n'; else printf 'listing:changed\\n'; fi
for core_function in _lib_capped _lib_jq _lib_passes_path_char_allowlist; do
  if declare -F "$core_function" >/dev/null; then printf 'core-defined:%s\\n' "$core_function"; fi
done
"""
_PLAIN_SOURCE_SCRIPT = """\
set -euo pipefail
if [ -n "$2" ]; then . "$2"; fi
. "$1"
printf 'reached:after-source\\n'
"""


@dataclass(frozen=True)
class _Run:
    returncode: int
    stdout: str
    stderr: str


def _run_process(argv: list[str], env: dict[str, str], *, stdin: str | None = None, cwd: Path | None = None) -> _Run:
    result = subprocess.run(argv, input=stdin, capture_output=True, text=True, env=env, cwd=cwd, check=False)
    return _Run(result.returncode, result.stdout, result.stderr)


def _write_core_shim(directory: Path, *, dropped_function: str | None = None, sources_library: bool = False) -> Path:
    directory.mkdir(exist_ok=True)
    shim = directory / "_lib.sh"
    shim.write_text(
        core_shim_text(
            dropped_function=dropped_function, then_sources=_RESUME_CONTINUITY_LIB_SH if sources_library else None
        )
    )
    return shim


def _run_source_script(script: str, prelude: Path | None) -> _Run:
    argv = ["bash", "-c", script, "bash", str(_RESUME_CONTINUITY_LIB_SH), "" if prelude is None else str(prelude)]
    return _run_process(argv, dict(os.environ))


# Each case names the core function a `_lib.sh` shim drops, or is None for no `_lib.sh` sourced at all.
_FAILING_CASES = [
    pytest.param("_lib_capped", id="shim-without-_lib_capped"),
    pytest.param("_lib_jq", id="shim-without-_lib_jq"),
    pytest.param("_lib_passes_path_char_allowlist", id="shim-without-_lib_passes_path_char_allowlist"),
    pytest.param(None, id="no-_lib.sh-sourced"),
]


def _failing_case_prelude(tmp_path: Path, dropped_function: str | None) -> Path | None:
    if dropped_function is None:
        return None
    return _write_core_shim(tmp_path / "shim", dropped_function=dropped_function)


class TestSourceTimeCheck:
    @pytest.mark.parametrize("dropped_function", _FAILING_CASES)
    def test_guarded_source_fails_with_the_one_line_and_defines_nothing(
        self, tmp_path: Path, dropped_function: str | None
    ) -> None:
        """The announce hook's shape: `set -uo pipefail` and a guarded source, so the shell runs on after the failure."""
        run = _run_source_script(_GUARDED_SOURCE_SCRIPT, _failing_case_prelude(tmp_path, dropped_function))

        assert run.stderr == SOURCE_CHECK_FAILURE_LINE
        lines = run.stdout.splitlines()
        assert "status:1" in lines
        assert "listing:unchanged" in lines
        still_defined = {line.removeprefix("core-defined:") for line in lines if line.startswith("core-defined:")}
        expected_still_defined = set() if dropped_function is None else set(CORE_FUNCTIONS) - {dropped_function}
        assert still_defined == expected_still_defined

    @pytest.mark.parametrize("dropped_function", _FAILING_CASES)
    def test_plain_source_under_errexit_stops_with_the_one_line(
        self, tmp_path: Path, dropped_function: str | None
    ) -> None:
        """The scripts' shape: `set -euo pipefail` and a plain `. lib`, which stops before any later line runs."""
        run = _run_source_script(_PLAIN_SOURCE_SCRIPT, _failing_case_prelude(tmp_path, dropped_function))

        assert run.returncode == 1
        assert run.stderr == SOURCE_CHECK_FAILURE_LINE
        assert run.stdout == ""

    def test_guarded_source_after_the_real_core_succeeds_silently(self) -> None:
        run = _run_source_script(_GUARDED_SOURCE_SCRIPT, _LIB_SH)

        assert run.stderr == ""
        lines = run.stdout.splitlines()
        assert "status:0" in lines
        assert "listing:changed" in lines

    def test_plain_source_after_the_real_core_succeeds_silently(self) -> None:
        run = _run_source_script(_PLAIN_SOURCE_SCRIPT, _LIB_SH)

        assert run.returncode == 0
        assert run.stderr == ""
        assert run.stdout == "reached:after-source\n"


def _cluster_symbols_visible_after_sourcing(core_file: Path) -> set[str]:
    """The cluster's functions and scalars a shell has set once it has sourced only `core_file`."""
    script = (
        'set -uo pipefail\n. "$1"\n'
        'for function_name in "${@:2}"; do declare -F "$function_name" >/dev/null && printf "%s\\n" "$function_name"; done\n'
        f"for scalar_name in {' '.join(CLUSTER_SCALARS)}; do\n"
        '  [ -n "${!scalar_name+x}" ] && printf "%s\\n" "$scalar_name"\n'
        "done\n"
        "exit 0\n"
    )
    run = _run_process(["bash", "-c", script, "bash", str(core_file), *CLUSTER_FUNCTIONS], dict(os.environ))
    assert run.returncode == 0, run.stderr
    return {line for line in run.stdout.splitlines() if line}


class TestCoreNeverSourcesTheLibrary:
    def test_real_core_alone_defines_none_of_the_cluster(self) -> None:
        assert _cluster_symbols_visible_after_sourcing(_LIB_SH) == set()

    def test_seeded_control_core_that_sources_the_library_is_flagged(self, tmp_path: Path) -> None:
        """Permanent control: the check above must see a library source made from `_lib.sh`."""
        shim = _write_core_shim(tmp_path, sources_library=True)

        visible = _cluster_symbols_visible_after_sourcing(shim)

        assert visible == {*CLUSTER_FUNCTIONS, *CLUSTER_SCALARS}


# --------------------------------------------------------------------------- #
# Blast radius: each consumer with the library linked, removed and empty        #
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class _Layout:
    """One config directory holding every consumer, linked to the checkout the way a stow install links it."""

    home: Path
    hooks_dir: Path
    scripts_dir: Path
    tmpdir_root: Path
    session_dir: Path

    @property
    def config_dir(self) -> Path:
        return self.home / ".claude"

    @property
    def library_link(self) -> Path:
        return self.hooks_dir / LIBRARY_NAME

    def env(self) -> dict[str, str]:
        return {**os.environ, "HOME": str(self.home), "RESUME_CONTEXT_TMPDIR": str(self.tmpdir_root)}

    def pending_file(self, slug: str) -> Path:
        """A pending handoff whose own resume command names no --cwd."""
        return write_continuity_file(self.config_dir / "handoffs" / f"{slug}-handoff.md", None)

    def index_row_count(self) -> int:
        index_dir = resume_context_index_dir(self.tmpdir_root)
        return sum(len(day_file.read_text().splitlines()) for day_file in index_dir.glob(CONSUMED_DAY_FILE_GLOB))


@pytest.fixture
def layout(isolated_home: Path, git_repo: Path, tmp_path: Path) -> _Layout:
    """`isolated_home` already links every helper library into its hooks directory."""
    hooks_dir = isolated_home / ".claude" / "hooks"
    for hook in (ANNOUNCE_HOOK, CONSUME_HOOK, DENY_ENV_READS_HOOK):
        _symlink_if_absent(hooks_dir / hook.name, hook)
    scripts_dir = isolated_home / ".claude" / "scripts"
    for script_name in (
        "resume-context.sh",
        "resume-context-same-session.sh",
        "find-consumed-continuity-file.sh",
        "_worktree-lib.sh",
        "_ascii-blank-lib.sh",
    ):
        _symlink_if_absent(scripts_dir / script_name, SCRIPTS_DIR / script_name)
    # Explicit 0o700, because the index directory guard rejects a group-writable root without the sticky bit.
    tmpdir_root = tmp_path / "resume-tmpdir"
    tmpdir_root.mkdir(mode=0o700)
    return _Layout(isolated_home, hooks_dir, scripts_dir, tmpdir_root, git_repo)


def _put_library_in_state(layout: _Layout, state: str) -> None:
    assert state in ("removed", "empty"), f"unknown library state: {state}"
    replace_linked_library(layout.library_link, "" if state == "empty" else None)


@pytest.mark.parametrize("content", ["replacement\n", "", None], ids=["text", "empty", "none"])
def test_replace_linked_library_never_writes_through_the_link(tmp_path: Path, content: str | None) -> None:
    target = tmp_path / "tracked.sh"
    target.write_text("tracked\n")
    link = tmp_path / "linked.sh"
    link.symlink_to(target)

    replace_linked_library(link, content)

    assert target.read_text() == "tracked\n"
    if content is None:
        assert not os.path.lexists(link)
    else:
        assert not link.is_symlink()
        assert link.read_text() == content


def _run_script(layout: _Layout, script_name: str, *args: str) -> _Run:
    """Runs a linked script from the session's main checkout, where a pending file with no --cwd loads."""
    return _run_process(["bash", str(layout.scripts_dir / script_name), *args], layout.env(), cwd=layout.session_dir)


def _run_announce(layout: _Layout, written_file: Path) -> _Run:
    payload, env = post_clear_hook_inputs(
        write_input(str(written_file), cwd=str(layout.session_dir)),
        layout.env(),
        layout.home / "session-transcript.jsonl",
    )
    return _run_process([str(layout.hooks_dir / ANNOUNCE_HOOK.name)], env, stdin=json.dumps(payload))


def _run_consume_hook(layout: _Layout, read_file: Path) -> _Run:
    return _run_process(
        [str(layout.hooks_dir / CONSUME_HOOK.name)], layout.env(), stdin=json.dumps(read_input(str(read_file)))
    )


def _announced_route_of(run: _Run) -> str | None:
    """`load` or `shell` for the route a hook run announced, or None when it announced nothing."""
    if not run.stdout.strip():
        return None
    return announced_route(code_span_command(json.loads(run.stdout)["systemMessage"]))


def _library_source_error_names_the_library(layout: _Layout, run: _Run) -> bool:
    return f"{layout.scripts_dir}/../hooks/{LIBRARY_NAME}" in run.stderr


_UNUSABLE_LIBRARY_STATES = pytest.mark.parametrize("library_state", ["removed", "empty"])


@requires_jq
class TestConsumersWithoutTheLibrary:
    @_UNUSABLE_LIBRARY_STATES
    def test_announce_hook_loses_the_slash_route(self, layout: _Layout, library_state: str) -> None:
        written_file = layout.pending_file("announced")
        baseline = _run_announce(layout, written_file)
        assert baseline.returncode == 0, baseline.stderr
        assert _announced_route_of(baseline) == "load"

        _put_library_in_state(layout, library_state)
        run = _run_announce(layout, written_file)

        assert run.returncode == 0
        if library_state == "removed":
            assert run.stdout == ""
        else:
            assert _announced_route_of(run) != "load"

    def test_announce_hook_is_silent_when_the_core_lacks_a_function_the_library_checks(self, layout: _Layout) -> None:
        written_file = layout.pending_file("announced")
        assert _announced_route_of(_run_announce(layout, written_file)) == "load"
        replace_linked_library(layout.hooks_dir / "_lib.sh", core_shim_text(dropped_function="_lib_capped"))

        run = _run_announce(layout, written_file)

        assert run.returncode == 0
        assert run.stdout == ""

    @_UNUSABLE_LIBRARY_STATES
    def test_consume_only_stops_before_the_move_and_the_index_write(self, layout: _Layout, library_state: str) -> None:
        baseline_file = layout.pending_file("baseline")
        baseline = _run_script(layout, "resume-context.sh", "--consume-only", str(baseline_file))
        assert baseline.returncode == 0, baseline.stderr
        assert Path(baseline.stdout.strip()) in resume_context_destinations(layout.tmpdir_root)
        assert not baseline_file.exists()
        index_rows_before = layout.index_row_count()
        assert index_rows_before == 1

        _put_library_in_state(layout, library_state)
        pending_file = layout.pending_file("pending")
        run = _run_script(layout, "resume-context.sh", "--consume-only", str(pending_file))

        assert run.returncode != 0
        assert str(layout.tmpdir_root) not in run.stdout
        assert pending_file.exists()
        assert layout.index_row_count() == index_rows_before
        if library_state == "removed":
            assert _library_source_error_names_the_library(layout, run)

    @_UNUSABLE_LIBRARY_STATES
    def test_same_session_script_stops_without_a_verdict(self, layout: _Layout, library_state: str) -> None:
        baseline_file = layout.pending_file("baseline")
        baseline = _run_script(layout, "resume-context-same-session.sh", baseline_file.name)
        assert baseline.returncode == 0, baseline.stderr
        assert not baseline_file.exists()
        consumed_copies = resume_context_destinations(layout.tmpdir_root)
        assert any(str(copy) in baseline.stdout for copy in consumed_copies)

        _put_library_in_state(layout, library_state)
        pending_file = layout.pending_file("pending")
        run = _run_script(layout, "resume-context-same-session.sh", pending_file.name)

        assert run.returncode != 0
        assert resume_context_destinations(layout.tmpdir_root) == consumed_copies
        assert pending_file.exists()
        if library_state == "removed":
            assert _library_source_error_names_the_library(layout, run)

    @_UNUSABLE_LIBRARY_STATES
    def test_find_consumed_script_prints_no_row(self, layout: _Layout, library_state: str) -> None:
        consumed = _run_script(layout, "resume-context.sh", "--consume-only", str(layout.pending_file("consumed")))
        assert consumed.returncode == 0, consumed.stderr
        destination = consumed.stdout.strip()
        baseline = _run_script(layout, "find-consumed-continuity-file.sh")
        assert baseline.returncode == 0, baseline.stderr
        assert destination in baseline.stdout

        _put_library_in_state(layout, library_state)
        run = _run_script(layout, "find-consumed-continuity-file.sh")

        assert run.returncode != 0
        assert destination not in run.stdout
        if library_state == "removed":
            assert _library_source_error_names_the_library(layout, run)

    def test_consume_hook_leaves_the_file_in_place_when_the_library_is_removed(self, layout: _Layout) -> None:
        baseline_file = layout.pending_file("baseline")
        baseline = _run_consume_hook(layout, baseline_file)
        assert baseline.returncode == 0, baseline.stderr
        assert not baseline_file.exists()
        consumed_copies = resume_context_destinations(layout.tmpdir_root)
        assert any(str(copy) in json.loads(baseline.stdout)["systemMessage"] for copy in consumed_copies)

        _put_library_in_state(layout, "removed")
        pending_file = layout.pending_file("pending")
        run = _run_consume_hook(layout, pending_file)

        assert run.returncode == 0
        assert run.stdout == ""
        assert pending_file.exists()

    def test_env_read_gate_does_not_consume_the_library_and_keeps_its_own_result(self, layout: _Layout) -> None:
        gate = layout.hooks_dir / DENY_ENV_READS_HOOK.name
        env_file_read = read_input("/project/.env.production")
        benign_read = read_input("/project/README.md")
        gate_env = {"RESUME_CONTEXT_TMPDIR": str(layout.tmpdir_root)}
        baseline_reason = run_hook_reason(gate, env_file_read, home=layout.home, extra_env=gate_env)
        assert baseline_reason is not None
        assert ".env.production" in baseline_reason

        _put_library_in_state(layout, "removed")
        reason = run_hook_reason(gate, env_file_read, home=layout.home, extra_env=gate_env)

        assert reason == baseline_reason
        assert run_hook(gate, benign_read, home=layout.home, extra_env=gate_env) == "allow"


@requires_jq
class TestAnnounceLoadsTheLibraryOnlyForAContinuityFileWrite:
    @pytest.mark.parametrize(
        ("relative_path", "library_is_loaded"),
        [
            pytest.param(".claude/handoffs/loaded-handoff.md", True, id="handoff-file"),
            pytest.param(".claude/briefs/loaded-task.md", True, id="brief-file"),
            pytest.param(".claude/notes/other.md", False, id="file-outside-the-continuity-globs"),
        ],
    )
    def test_library_loads_for_a_continuity_file_write_and_not_for_another_path(
        self, layout: _Layout, relative_path: str, library_is_loaded: bool
    ) -> None:
        load_marker = layout.home / "library-loaded"
        replace_linked_library(
            layout.library_link,
            f"printf loaded >> {shlex.quote(str(load_marker))}\n. {shlex.quote(str(_RESUME_CONTINUITY_LIB_SH))}\n",
        )
        written_file = write_continuity_file(layout.home / relative_path, None)

        run = _run_announce(layout, written_file)

        assert run.returncode == 0, run.stderr
        assert load_marker.exists() == library_is_loaded
