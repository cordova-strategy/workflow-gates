"""Unit tests for _resume-continuity-lib.sh's resume-context helpers (_lib_resume_context_tmpdir_root,
_lib_resume_context_index_dir, _lib_print_recovery_hint, _lib_linked_worktree_root,
_lib_transcript_worktree_binding, _lib_continuity_file_resume_cwd,
_lib_resume_context_verdict, _lib_is_pending_continuity_file,
_lib_collect_pending_continuity_files and _lib_sanitize_for_terminal).
"""
from __future__ import annotations

import os
import shlex
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
from helpers import (
    _make_git_exiting_with_status,
    _make_git_recording_argv,
    assert_cap_engaged,
    build_path_without,
    scaled_shim_sleep,
    transcript_line,
    worktree_binding,
    worktree_state_record,
    write_continuity_body,
    write_continuity_named_file,
    write_prewarmed_stub,
    write_scaled_timeout_shim,
    write_session_transcript,
)

from ._lib_sh_helpers import (
    _LIB_SH,
    _RESUME_CONTINUITY_LIB_SH,
    TRANSCRIPT_UNREADABLE_CAUSE,
    TRANSCRIPT_WORKTREE_BINDING_CAUSE_PREFIX,
    WORKTREE_STATE_TYPE_MEMBER_TEXT,
    _run_lib_call,
    resume_context_index_dir,
)
from .conftest import TIMEOUT_SHIM_SLEEP_SECONDS, requires_jq

# The library sources after _lib.sh, as each consumer does.
_SOURCE_RESUME_LIB = f". {_RESUME_CONTINUITY_LIB_SH}"
_SOURCE_BOTH_LIBS = f". {_LIB_SH}\n{_SOURCE_RESUME_LIB}"


def _run_resume_context_tmpdir_root(env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-c", f"{_SOURCE_BOTH_LIBS}; _lib_resume_context_tmpdir_root"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


class TestLibResumeContextTmpdirRoot:
    def test_uses_resume_context_tmpdir_when_set(self) -> None:
        result = _run_resume_context_tmpdir_root(
            {"RESUME_CONTEXT_TMPDIR": "/custom-root", "TMPDIR": "/other-tmp", "PATH": os.environ["PATH"]}
        )
        assert result.stdout.strip() == "/custom-root"

    def test_falls_back_to_tmpdir_when_resume_context_tmpdir_unset(self) -> None:
        result = _run_resume_context_tmpdir_root({"TMPDIR": "/other-tmp", "PATH": os.environ["PATH"]})
        assert result.stdout.strip() == "/other-tmp"

    def test_falls_back_to_slash_tmp_when_both_unset(self) -> None:
        result = _run_resume_context_tmpdir_root({"PATH": os.environ["PATH"]})
        assert result.stdout.strip() == "/tmp"


def _run_resume_context_index_dir(env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-c", f"{_SOURCE_BOTH_LIBS}; _lib_resume_context_index_dir"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


class TestLibResumeContextIndexDir:
    """Different-owner pre-creation can't be reproduced in single-uid CI:
    mkdir(2)'s atomicity plus the `[ -O ]` check closes the race regardless
    (see `_lib_resume_context_index_dir`), so it's recorded here rather than
    exercised. A future edit weakening the guard (e.g. `[ -O ]` -> `[ -w ]`)
    should break this documented intent instead of silently reopening the
    gap."""

    def test_creates_0700_directory_and_prints_it(self, tmp_path: Path) -> None:
        result = _run_resume_context_index_dir(
            {"RESUME_CONTEXT_TMPDIR": str(tmp_path), "PATH": os.environ["PATH"]}
        )
        assert result.returncode == 0, result.stderr
        expected_dir = resume_context_index_dir(tmp_path)
        assert result.stdout.strip() == str(expected_dir)
        assert stat.S_IMODE(expected_dir.stat().st_mode) == 0o700

    def test_returns_1_when_tmpdir_root_is_world_writable_without_sticky_bit(
        self, tmp_path: Path
    ) -> None:
        """A world-writable, non-sticky root breaks the mkdir-to-chmod
        race-closure argument the guard rests on: another local user could
        unlink/rename the directory entry in that window. See the guard's
        own comment in _lib_resume_context_index_dir for the mechanism."""
        tmp_path.chmod(0o777)
        result = _run_resume_context_index_dir(
            {"RESUME_CONTEXT_TMPDIR": str(tmp_path), "PATH": os.environ["PATH"]}
        )
        assert result.returncode == 1
        assert result.stdout == ""

    def test_succeeds_when_tmpdir_root_is_world_writable_with_sticky_bit(
        self, tmp_path: Path
    ) -> None:
        """Mirrors production /tmp's 1777 mode -- the sticky bit is what
        keeps a world-writable root safe for this guard."""
        tmp_path.chmod(0o1777)
        result = _run_resume_context_index_dir(
            {"RESUME_CONTEXT_TMPDIR": str(tmp_path), "PATH": os.environ["PATH"]}
        )
        assert result.returncode == 0, result.stderr
        expected_dir = resume_context_index_dir(tmp_path)
        assert result.stdout.strip() == str(expected_dir)

    def test_returns_1_when_tmpdir_root_is_group_writable_without_sticky_bit(
        self, tmp_path: Path
    ) -> None:
        """A group-writable, non-sticky root presents the same
        unlink/rename race to a same-group different-uid attacker as the
        world-writable case above. See the guard's own comment in
        _lib_resume_context_index_dir for the mechanism."""
        tmp_path.chmod(0o770)
        result = _run_resume_context_index_dir(
            {"RESUME_CONTEXT_TMPDIR": str(tmp_path), "PATH": os.environ["PATH"]}
        )
        assert result.returncode == 1
        assert result.stdout == ""

    def test_returns_1_and_prints_nothing_when_directory_is_a_symlink(self, tmp_path: Path) -> None:
        real_dir = tmp_path / "elsewhere"
        real_dir.mkdir()
        symlinked = resume_context_index_dir(tmp_path)
        symlinked.symlink_to(real_dir)
        result = _run_resume_context_index_dir(
            {"RESUME_CONTEXT_TMPDIR": str(tmp_path), "PATH": os.environ["PATH"]}
        )
        assert result.returncode == 1
        assert result.stdout == ""

    def test_repairs_a_preexisting_0755_directory_to_0700(self, tmp_path: Path) -> None:
        """Mirrors the file-level 0644->0600 repair pass a pre-existing
        looser-mode day-file gets from record_consumed_destination -- the
        directory's own `chmod 700` is unconditional, not gated on the mode
        already being wrong, so it needs the same symmetric coverage."""
        preexisting_dir = resume_context_index_dir(tmp_path)
        preexisting_dir.mkdir()
        preexisting_dir.chmod(0o755)
        result = _run_resume_context_index_dir(
            {"RESUME_CONTEXT_TMPDIR": str(tmp_path), "PATH": os.environ["PATH"]}
        )
        assert result.returncode == 0, result.stderr
        assert stat.S_IMODE(preexisting_dir.stat().st_mode) == 0o700

    def test_second_call_under_set_e_does_not_abort_via_command_substitution(self, tmp_path: Path) -> None:
        """The function's doc comment states its unguarded `mkdir` is safe
        under `set -e` only because every call happens inside a `$(...)`
        command substitution, never called directly -- the second call's
        expected EEXIST must not abort the calling script. Calls the
        function twice via `x=$(...)` under `set -euo pipefail`, matching
        resume-context.sh's own `set -euo pipefail` then `. _lib.sh` and
        `. _resume-continuity-lib.sh` order,
        and asserts both calls succeed."""
        script = (
            "set -euo pipefail\n"
            f"{_SOURCE_BOTH_LIBS}\n"
            "first=$(_lib_resume_context_index_dir)\n"
            'printf "first:%s\\n" "$first"\n'
            "second=$(_lib_resume_context_index_dir)\n"
            'printf "second:%s\\n" "$second"\n'
        )
        result = subprocess.run(
            ["bash", "-c", script],
            capture_output=True,
            text=True,
            env={"RESUME_CONTEXT_TMPDIR": str(tmp_path), "PATH": os.environ["PATH"]},
            check=False,
        )
        assert result.returncode == 0, result.stderr
        expected_dir = resume_context_index_dir(tmp_path)
        assert f"first:{expected_dir}" in result.stdout
        assert f"second:{expected_dir}" in result.stdout


def test_lib_print_recovery_hint_prints_reload_command_to_stderr_only() -> None:
    result = subprocess.run(
        ["bash", "-c", f'{_SOURCE_BOTH_LIBS}; _lib_print_recovery_hint "$1"', "bash", "/tmp/some-dest-path"],
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"]},
        check=False,
    )
    assert result.stdout == ""
    assert result.stderr.strip() == "reload with: claude --append-system-prompt-file /tmp/some-dest-path"


def _linked_worktree_root(
    directory: str, env_extra: dict[str, str] | None = None
) -> tuple[int, str]:
    """(status, stdout) of `_lib_linked_worktree_root DIR` under `set -euo pipefail`,
    captured the way production callers do: `if root=$(...); then ... else rc=$?; fi`."""
    script = (
        "set -euo pipefail\n"
        f"{_SOURCE_BOTH_LIBS}\n"
        'if root=$(_lib_linked_worktree_root "$1"); then\n'
        '  printf "0\\n%s" "$root"\n'
        "else\n"
        '  printf "%s\\n%s" "$?" "$root"\n'
        "fi\n"
    )
    env = {**os.environ, **(env_extra or {})}
    result = subprocess.run(
        ["bash", "-c", script, "bash", directory], capture_output=True, text=True, env=env, check=False
    )
    assert result.returncode == 0, result.stderr
    status, _, root = result.stdout.partition("\n")
    return int(status), root


def _add_linked_worktree(repo: Path, worktree: Path, branch: str) -> Path:
    subprocess.run(["git", "worktree", "add", "-q", "-b", branch, str(worktree)], cwd=repo, check=True)
    return worktree


_REV_PARSE_ARGV_SHAPES = {
    "git-dir": "--git-dir",
    "absolute-git-dir": "--absolute-git-dir",
    "git-common-dir": "--git-common-dir",
    "show-toplevel": "--show-toplevel",
}
# `git -C <dir> rev-parse <flag>` puts the flag at $4, except --git-common-dir,
# whose --path-format=absolute prefix takes $4 and pushes the flag to $5.
_REV_PARSE_SHIM_PREDICATES = {
    "git-dir": '[ "$3" = "rev-parse" ] && [ "$4" = "--git-dir" ]',
    "absolute-git-dir": '[ "$3" = "rev-parse" ] && [ "$4" = "--absolute-git-dir" ]',
    "git-common-dir": '[ "$3" = "rev-parse" ] && [ "$5" = "--git-common-dir" ]',
    "show-toplevel": '[ "$3" = "rev-parse" ] && [ "$4" = "--show-toplevel" ]',
}


class TestLibLinkedWorktreeRoot:
    """Exit 0 with a root is a linked worktree, exit 0 with empty output is
    "not linked", and exit 1 with empty output is "unknown"."""

    def test_empty_dir_is_unknown_and_runs_no_git(self, tmp_path: Path) -> None:
        git_log = tmp_path / "git-argv.log"
        stub_bin = tmp_path / "recording-bin"
        _make_git_recording_argv(stub_bin, git_log)
        status, root = _linked_worktree_root(
            "", {"PATH": f"{stub_bin}:{os.environ['PATH']}", "REAL_GIT": shutil.which("git") or "git"}
        )
        assert (status, root) == (1, "")
        assert not git_log.exists() or git_log.read_text() == ""

    def test_directory_outside_any_repository_is_not_linked(self, tmp_path: Path) -> None:
        outside = tmp_path / "outside"
        outside.mkdir()
        status, root = _linked_worktree_root(str(outside), {"GIT_CEILING_DIRECTORIES": str(tmp_path)})
        assert (status, root) == (0, "")

    def test_main_checkout_is_not_linked(self, git_repo: Path) -> None:
        assert _linked_worktree_root(str(git_repo)) == (0, "")

    def test_main_checkout_with_separate_git_dir_is_not_linked(self, tmp_path: Path) -> None:
        checkout = tmp_path / "separate-checkout"
        checkout.mkdir()
        subprocess.run(
            ["git", "init", "-q", f"--separate-git-dir={tmp_path / 'detached-git-dir'}", str(checkout)],
            check=True,
        )
        assert _linked_worktree_root(str(checkout)) == (0, "")

    def test_linked_worktree_prints_its_root(self, git_repo: Path, tmp_path: Path) -> None:
        worktree = _add_linked_worktree(git_repo, tmp_path / "linked-wt", "linked-branch")
        assert _linked_worktree_root(str(worktree)) == (0, str(worktree.resolve()))

    def test_subdirectory_of_a_linked_worktree_prints_the_worktree_root(
        self, git_repo: Path, tmp_path: Path
    ) -> None:
        worktree = _add_linked_worktree(git_repo, tmp_path / "linked-wt", "linked-branch")
        subdirectory = worktree / "nested" / "deeper"
        subdirectory.mkdir(parents=True)
        assert _linked_worktree_root(str(subdirectory)) == (0, str(worktree.resolve()))

    def test_git_common_dir_with_an_extra_absolute_line_is_unknown(
        self, git_repo: Path, tmp_path: Path
    ) -> None:
        """An output that starts with `/` but spans two lines passes the leading-`/` check,
        so the newline check is what must reject it."""
        worktree = _add_linked_worktree(git_repo, tmp_path / "linked-wt", "linked-branch")
        stub_bin = tmp_path / "stray-line-git-bin"
        stub_bin.mkdir()
        stray_line_git = stub_bin / "git"
        stray_line_git.write_text(
            "#!/bin/bash\n"
            'if [ "$4" = "--path-format=absolute" ]; then\n'
            "  printf '%s\\n' /stray\n"
            "fi\n"
            'exec "$REAL_GIT" "$@"\n'
        )
        stray_line_git.chmod(0o755)
        env = {"PATH": f"{stub_bin}:{os.environ['PATH']}", "REAL_GIT": shutil.which("git") or "git"}
        assert _linked_worktree_root(str(worktree), env) == (1, "")

    def test_linked_root_failing_the_path_allowlist_is_unknown(self, git_repo: Path, tmp_path: Path) -> None:
        worktree = _add_linked_worktree(git_repo, tmp_path / "linked wt with space", "spaced-branch")
        assert _linked_worktree_root(str(worktree)) == (1, "")

    @pytest.mark.parametrize("shape", sorted(_REV_PARSE_ARGV_SHAPES))
    def test_failing_rev_parse_shape_is_unknown_with_empty_stdout(
        self, shape: str, git_repo: Path, tmp_path: Path
    ) -> None:
        """Each rev-parse call must fail closed on its own: the
        --absolute-git-dir leg in particular must not read as "not linked"."""
        worktree = _add_linked_worktree(git_repo, tmp_path / "linked-wt", "linked-branch")
        stub_bin = tmp_path / "failing-git-bin"
        _make_git_exiting_with_status(stub_bin, _REV_PARSE_ARGV_SHAPES[shape], 1)
        env = {"PATH": f"{stub_bin}:{os.environ['PATH']}", "REAL_GIT": shutil.which("git") or "git"}
        assert _linked_worktree_root(str(worktree), env) == (1, "")

    @pytest.mark.parametrize(
        "shape", ["absolute-git-dir", "git-common-dir", "show-toplevel"]
    )
    def test_rev_parse_shape_exiting_0_with_empty_output_is_unknown(
        self, shape: str, git_repo: Path, tmp_path: Path
    ) -> None:
        """An empty answer with a success status must not read as "linked" or "not linked"."""
        worktree = _add_linked_worktree(git_repo, tmp_path / "linked-wt", "linked-branch")
        stub_bin = tmp_path / "empty-output-git-bin"
        _make_git_exiting_with_status(stub_bin, _REV_PARSE_ARGV_SHAPES[shape], 0)
        env = {"PATH": f"{stub_bin}:{os.environ['PATH']}", "REAL_GIT": shutil.which("git") or "git"}
        assert _linked_worktree_root(str(worktree), env) == (1, "")

    def test_git_dir_exiting_128_is_not_linked(self, git_repo: Path, tmp_path: Path) -> None:
        """Pins the accepted residual: 128 is git's status for "not a repository" and for
        other fatal errors (dubious ownership, a removed directory, a pruned worktree)."""
        worktree = _add_linked_worktree(git_repo, tmp_path / "linked-wt", "linked-branch")
        stub_bin = tmp_path / "fatal-git-bin"
        _make_git_exiting_with_status(stub_bin, "--git-dir", 128)
        env = {"PATH": f"{stub_bin}:{os.environ['PATH']}", "REAL_GIT": shutil.which("git") or "git"}
        assert _linked_worktree_root(str(worktree), env) == (0, "")

    @pytest.mark.timing
    @pytest.mark.parametrize("shape", sorted(_REV_PARSE_SHIM_PREDICATES))
    def test_timed_out_rev_parse_shape_is_unknown_with_empty_stdout(
        self, shape: str, git_repo: Path, tmp_path: Path, git_timeout_shim
    ) -> None:
        worktree = _add_linked_worktree(git_repo, tmp_path / "linked-wt", "linked-branch")
        env = git_timeout_shim(_REV_PARSE_SHIM_PREDICATES[shape])
        with assert_cap_engaged(tmp_path, production_cap=5):
            assert _linked_worktree_root(str(worktree), env) == (1, "")


def _transcript_worktree_binding(
    transcript: str, env_extra: dict[str, str] | None = None, *, shell_options: str = "set -euo pipefail"
) -> tuple[int, str, str]:
    """(status, stdout, stderr) of `_lib_transcript_worktree_binding TRANSCRIPT` under `shell_options`,
    captured the way production callers do: `if path=$(...); then ... else rc=$?; fi`."""
    script = (
        f"{shell_options}\n"
        f"{_SOURCE_BOTH_LIBS}\n"
        'if binding=$(_lib_transcript_worktree_binding "$1"); then\n'
        '  printf "0\\n%s" "$binding"\n'
        "else\n"
        '  printf "%s\\n%s" "$?" "$binding"\n'
        "fi\n"
    )
    env = {**os.environ, **(env_extra or {})}
    result = subprocess.run(
        ["bash", "-c", script, "bash", transcript], capture_output=True, text=True, env=env, check=False
    )
    assert result.returncode == 0, result.stderr
    status, _, binding = result.stdout.partition("\n")
    return int(status), binding, result.stderr


def _bound_line(worktree_path: str) -> str:
    return transcript_line(worktree_state_record(worktree_binding(worktree_path)))


def _assert_binding(transcript: Path | str, expected_path: str) -> None:
    status, binding, stderr = _transcript_worktree_binding(str(transcript))
    assert (status, binding) == (0, expected_path)
    # Sourcing the two libraries prints nothing, so any stderr here leaked from the function itself.
    assert stderr == ""


def _assert_binding_fails(
    transcript: Path | str, cause_line: str, env_extra: dict[str, str] | None = None, **options
) -> None:
    status, binding, stderr = _transcript_worktree_binding(str(transcript), env_extra, **options)
    assert (status, binding) == (1, "")
    assert stderr == f"{cause_line}\n"


def _read_failed_cause(status: int) -> str:
    return f"{TRANSCRIPT_WORKTREE_BINDING_CAUSE_PREFIX}transcript read failed (status {status})"


_RESHAPED_CAUSE = f"{TRANSCRIPT_WORKTREE_BINDING_CAUSE_PREFIX}last worktree-state record reshaped"
_NO_RECORD_PARSED_CAUSE = f"{TRANSCRIPT_WORKTREE_BINDING_CAUSE_PREFIX}no top-level worktree-state record parsed"


def _path_without_timeout_binaries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """A PATH mirroring the real one with neither `timeout` nor `gtimeout`, so `_lib_capped_for` takes its uncapped fallback.
    `build_path_without` omits one name per call, so the second farm mirrors the first."""
    farms = [tmp_path / "farm-without-timeout", tmp_path / "farm-without-either"]
    for farm in farms:
        farm.mkdir()
    monkeypatch.setenv("PATH", build_path_without("timeout", farms[0]))
    path = build_path_without("gtimeout", farms[1])
    assert shutil.which("timeout", path=path) is None
    return path


@requires_jq
class TestLibTranscriptWorktreeBinding:
    """Exit 0 with a path is an active binding, exit 0 with empty output is no binding, and exit 1 with empty
    output and one cause line on stderr is unknown."""

    _FIRST_PATH = "/work/first-worktree"
    _SECOND_PATH = "/work/second-worktree"

    def test_transcript_with_no_worktree_state_record_has_no_binding(self, tmp_path: Path) -> None:
        _assert_binding(write_session_transcript(tmp_path / "t.jsonl"), "")

    def test_a_null_record_after_a_bound_one_clears_the_binding(self, tmp_path: Path) -> None:
        lines = [_bound_line(self._FIRST_PATH), transcript_line(worktree_state_record(None))]
        _assert_binding(write_session_transcript(tmp_path / "t.jsonl", lines), "")

    def test_a_bound_record_after_a_null_one_is_the_binding(self, tmp_path: Path) -> None:
        lines = [transcript_line(worktree_state_record(None)), _bound_line(self._FIRST_PATH)]
        _assert_binding(write_session_transcript(tmp_path / "t.jsonl", lines), self._FIRST_PATH)

    @pytest.mark.parametrize(
        "earlier_record",
        [worktree_state_record("bound"), worktree_state_record(None, binding_key=False)],
        ids=["string-binding", "no-binding-key"],
    )
    def test_only_the_last_record_shape_decides(self, tmp_path: Path, earlier_record: dict) -> None:
        lines = [transcript_line(earlier_record), _bound_line(self._FIRST_PATH)]
        _assert_binding(write_session_transcript(tmp_path / "t.jsonl", lines), self._FIRST_PATH)

    def test_other_directory_members_beside_the_worktree_path_do_not_change_the_binding(self, tmp_path: Path) -> None:
        decoy_path_members = {"originalCwd": "/work/original-directory", "extensionRoot": "/work/extension-root"}
        binding_with_decoys = worktree_binding(self._FIRST_PATH, decoy_path_members=decoy_path_members)
        assert self._FIRST_PATH not in decoy_path_members.values()
        line = transcript_line(worktree_state_record(binding_with_decoys))
        _assert_binding(write_session_transcript(tmp_path / "t.jsonl", [line]), self._FIRST_PATH)

    def test_a_record_further_back_than_a_tail_window_is_still_read(self, tmp_path: Path) -> None:
        """45,000 later lines, over 4 MiB, rule out a `tail -n` window of up to 45,000 lines and a `tail -c` window
        of up to 4 MiB in front of the grep."""
        bound_line = _bound_line(self._FIRST_PATH)
        transcript = write_session_transcript(tmp_path / "t.jsonl", [bound_line], trailing_ordinary=45_000)
        _, _, trailing_content = transcript.read_bytes().partition(f"{bound_line}\n".encode())
        assert len(trailing_content) > 4 * 1024 * 1024
        _assert_binding(transcript, self._FIRST_PATH)

    def test_a_record_quoted_inside_a_later_record_string_escapes_the_grep_needle(self, tmp_path: Path) -> None:
        """JSON escaping of the quoted record keeps its line from matching the grep, so it never reaches jq."""
        quoted_line = _bound_line(self._SECOND_PATH)
        quoting_line = transcript_line({"type": "user", "message": {"content": quoted_line}})
        assert WORKTREE_STATE_TYPE_MEMBER_TEXT in quoted_line
        assert WORKTREE_STATE_TYPE_MEMBER_TEXT not in quoting_line
        lines = [_bound_line(self._FIRST_PATH), quoting_line]
        _assert_binding(write_session_transcript(tmp_path / "t.jsonl", lines), self._FIRST_PATH)

    def test_a_record_nested_below_the_top_level_is_ignored(self, tmp_path: Path) -> None:
        nested_record = worktree_state_record(worktree_binding(self._SECOND_PATH))
        nesting_line = transcript_line({"type": "assistant", "toolResult": nested_record})
        assert transcript_line(nested_record) in nesting_line
        lines = [_bound_line(self._FIRST_PATH), nesting_line]
        _assert_binding(write_session_transcript(tmp_path / "t.jsonl", lines), self._FIRST_PATH)

    def test_a_record_inside_a_top_level_array_is_ignored(self, tmp_path: Path) -> None:
        nested_record = worktree_state_record(worktree_binding(self._SECOND_PATH))
        array_line = transcript_line([nested_record])
        assert transcript_line(nested_record) in array_line
        lines = [_bound_line(self._FIRST_PATH), array_line]
        _assert_binding(write_session_transcript(tmp_path / "t.jsonl", lines), self._FIRST_PATH)

    def test_a_torn_final_record_is_ignored(self, tmp_path: Path) -> None:
        """Only the closing brace is cut, so the torn line still holds the text the grep matches."""
        torn_tail = _bound_line(self._SECOND_PATH)[:-1]
        transcript = write_session_transcript(tmp_path / "t.jsonl", [_bound_line(self._FIRST_PATH)], torn_tail=torn_tail)
        _assert_binding(transcript, self._FIRST_PATH)

    @pytest.mark.parametrize("shape", ["nested-record", "record-inside-an-array", "torn-record"])
    def test_matching_lines_with_no_top_level_record_are_unknown(self, tmp_path: Path, shape: str) -> None:
        """Each line passes the grep and reaches jq, so only this row covers the filter's no-parsed-record outcome.
        The no-record row returns at grep's status 1 instead.
        The array shape also discriminates the object guard."""
        record = worktree_state_record(worktree_binding(self._FIRST_PATH))
        if shape == "nested-record":
            matching_line = transcript_line({"type": "assistant", "toolResult": record})
        elif shape == "record-inside-an-array":
            matching_line = transcript_line([record])
        else:
            matching_line = transcript_line(record)[:-1]
        assert WORKTREE_STATE_TYPE_MEMBER_TEXT in matching_line
        transcript = tmp_path / "t.jsonl"
        if shape == "torn-record":
            write_session_transcript(transcript, torn_tail=matching_line)
        else:
            write_session_transcript(transcript, [matching_line])
        _assert_binding_fails(transcript, _NO_RECORD_PARSED_CAUSE)

    def test_matching_lines_past_one_mebibyte_still_yield_the_last_record(self, tmp_path: Path) -> None:
        """Feeding jq the matching lines on stdin, not as an `--arg` value, keeps this working past an
        argument's size limit."""
        earlier_line = _bound_line(self._FIRST_PATH)
        earlier_line_count = 1024 * 1024 // len(earlier_line) + 1
        lines = [*([earlier_line] * earlier_line_count), _bound_line(self._SECOND_PATH)]
        transcript = write_session_transcript(tmp_path / "t.jsonl", lines)
        matching_bytes = sum(
            len(line.encode()) + 1
            for line in transcript.read_text(encoding="utf-8").splitlines()
            if WORKTREE_STATE_TYPE_MEMBER_TEXT in line
        )
        assert matching_bytes > 1024 * 1024
        _assert_binding(transcript, self._SECOND_PATH)

    def test_a_bound_record_is_read_with_neither_timeout_nor_gtimeout_on_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The uncapped fallback's stderr note must not leak, so the empty stderr pins the redirects on each capped call."""
        transcript = write_session_transcript(tmp_path / "t.jsonl", [_bound_line(self._FIRST_PATH)])
        path = _path_without_timeout_binaries(tmp_path, monkeypatch)
        status, binding, stderr = _transcript_worktree_binding(str(transcript), {"PATH": path})
        assert (status, binding, stderr) == (0, self._FIRST_PATH, "")

    def test_a_reshaped_record_is_unknown_with_neither_timeout_nor_gtimeout_on_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        lines = [_bound_line(self._FIRST_PATH), transcript_line(worktree_state_record("bound"))]
        transcript = write_session_transcript(tmp_path / "t.jsonl", lines)
        path = _path_without_timeout_binaries(tmp_path, monkeypatch)
        _assert_binding_fails(transcript, _RESHAPED_CAUSE, {"PATH": path})

    def test_nul_bytes_inside_a_matching_line_do_not_hide_its_record(self, tmp_path: Path) -> None:
        """The NUL bytes reach the grep capture, so the empty stderr also pins that capture's group redirect."""
        lines = [_bound_line(self._FIRST_PATH), "\x00\x00" + _bound_line(self._SECOND_PATH)]
        _assert_binding(write_session_transcript(tmp_path / "t.jsonl", lines), self._SECOND_PATH)

    def test_a_raw_nul_byte_inside_the_worktree_path_drops_out_of_the_printed_path(self, tmp_path: Path) -> None:
        """A JSON-escaped U+0000 there is reshaped instead (the path-holding-a-nul row below)."""
        raw_nul_line = _bound_line(self._SECOND_PATH).replace(self._SECOND_PATH, "/work/second\x00worktree")
        lines = [_bound_line(self._FIRST_PATH), raw_nul_line]
        _assert_binding(write_session_transcript(tmp_path / "t.jsonl", lines), "/work/secondworktree")

    @pytest.mark.parametrize(
        "last_record",
        [
            worktree_state_record(worktree_binding("relative/worktree")),
            worktree_state_record(worktree_binding("/work/has space")),
            worktree_state_record(worktree_binding("/work/first\x00worktree")),
            worktree_state_record(worktree_binding("")),
            worktree_state_record(worktree_binding("/work/first\n/work/second")),
            worktree_state_record(worktree_binding("/work/ends-in-newline\n")),
            worktree_state_record(worktree_binding(None)),
            worktree_state_record(None, binding_key=False),
            worktree_state_record("bound"),
            worktree_state_record(7),
            worktree_state_record(["/work/first-worktree"]),
            worktree_state_record(True),
            worktree_state_record(False),
        ],
        ids=[
            "relative-path",
            "path-with-a-space",
            "path-holding-a-nul",
            "empty-path",
            "path-spanning-two-absolute-lines",
            "path-ending-in-a-newline",
            "no-worktree-path",
            "no-worktree-session-key",
            "string-binding",
            "number-binding",
            "array-binding",
            "true-binding",
            "false-binding",
        ],
    )
    def test_a_reshaped_last_record_is_unknown(self, tmp_path: Path, last_record: dict) -> None:
        lines = [_bound_line(self._FIRST_PATH), transcript_line(last_record)]
        _assert_binding_fails(write_session_transcript(tmp_path / "t.jsonl", lines), _RESHAPED_CAUSE)

    def test_other_directory_members_without_a_worktree_path_are_unknown(self, tmp_path: Path) -> None:
        decoy_path_members = {"originalCwd": "/work/original-directory", "extensionRoot": "/work/extension-root"}
        decoy_only_record = worktree_state_record(worktree_binding(None, decoy_path_members=decoy_path_members))
        lines = [_bound_line(self._FIRST_PATH), transcript_line(decoy_only_record)]
        _assert_binding_fails(write_session_transcript(tmp_path / "t.jsonl", lines), _RESHAPED_CAUSE)

    @pytest.mark.parametrize(
        "shape", ["empty-argument", "missing-file", "directory", "zero-byte-file", "mode-0-file"]
    )
    def test_an_unreadable_transcript_is_unknown(self, tmp_path: Path, shape: str) -> None:
        transcript = tmp_path / "t.jsonl"
        if shape == "empty-argument":
            transcript = ""
        elif shape == "directory":
            transcript.mkdir()
        elif shape == "zero-byte-file":
            transcript.write_bytes(b"")
        elif shape == "mode-0-file":
            if os.geteuid() == 0:
                pytest.skip("root reads a mode-0 file")
            write_session_transcript(transcript, [_bound_line(self._FIRST_PATH)]).chmod(0)
        _assert_binding_fails(transcript, TRANSCRIPT_UNREADABLE_CAUSE)

    @pytest.mark.parametrize("shell_options", ["set -euo pipefail", ""], ids=["strict", "no-options"])
    @pytest.mark.parametrize("grep_status", [2, 124, 137, 143, 127])
    def test_a_failing_grep_is_unknown_even_after_printing_a_bound_record(
        self, tmp_path: Path, grep_status: int, shell_options: str
    ) -> None:
        transcript = write_session_transcript(tmp_path / "t.jsonl", [_bound_line(self._FIRST_PATH)])
        shim_bin = tmp_path / "failing-grep-bin"
        shim_bin.mkdir()
        write_prewarmed_stub(
            shim_bin / "grep",
            f"#!/bin/bash\nprintf '%s\\n' {shlex.quote(_bound_line(self._FIRST_PATH))}\nexit {grep_status}\n",
        )
        _assert_binding_fails(
            transcript,
            _read_failed_cause(grep_status),
            {"PATH": f"{shim_bin}:{os.environ['PATH']}"},
            shell_options=shell_options,
        )

    @pytest.mark.timing
    def test_a_grep_past_its_cap_is_unknown_even_after_printing_a_bound_record(self, tmp_path: Path) -> None:
        transcript = write_session_transcript(tmp_path / "t.jsonl", [_bound_line(self._FIRST_PATH)])
        shim_bin = tmp_path / "sleeping-grep-bin"
        shim_bin.mkdir()
        if not write_scaled_timeout_shim(shim_bin):
            pytest.skip("neither timeout(1) nor gtimeout(1) available — BSD/macOS without coreutils")
        write_prewarmed_stub(
            shim_bin / "grep",
            f"#!/bin/bash\nprintf '%s\\n' {shlex.quote(_bound_line(self._FIRST_PATH))}\n"
            f"exec sleep {scaled_shim_sleep(TIMEOUT_SHIM_SLEEP_SECONDS)}\n",
        )
        with assert_cap_engaged(shim_bin, production_cap=5, command="grep"):
            status, binding, stderr = _transcript_worktree_binding(
                str(transcript), {"PATH": f"{shim_bin}:{os.environ['PATH']}"}
            )
        assert (status, binding) == (1, "")
        assert stderr in [f"{_read_failed_cause(cap_status)}\n" for cap_status in (124, 137, 143)]

    @pytest.mark.parametrize("jq_status", [5, 124])
    def test_a_failing_jq_is_unknown_even_after_printing_the_binding(self, tmp_path: Path, jq_status: int) -> None:
        real_jq = shutil.which("jq")
        assert real_jq is not None
        transcript = write_session_transcript(tmp_path / "t.jsonl", [_bound_line(self._FIRST_PATH)])
        shim_bin = tmp_path / "failing-jq-bin"
        shim_bin.mkdir()
        write_prewarmed_stub(shim_bin / "jq", f'#!/bin/bash\n{shlex.quote(real_jq)} "$@"\nexit {jq_status}\n')
        _assert_binding_fails(
            transcript,
            f"{TRANSCRIPT_WORKTREE_BINDING_CAUSE_PREFIX}record parse failed (status {jq_status})",
            {"PATH": f"{shim_bin}:{os.environ['PATH']}"},
        )


def _continuity_file_resume_cwd(continuity_file: Path) -> tuple[int, str]:
    script = f'set -euo pipefail\n{_SOURCE_BOTH_LIBS}\n_lib_continuity_file_resume_cwd "$1"\n'
    result = subprocess.run(
        ["bash", "-c", script, "bash", str(continuity_file)],
        capture_output=True,
        text=True,
        env=dict(os.environ),
        check=False,
    )
    return result.returncode, result.stdout


def _write_continuity_file_body(tmp_path: Path, body: str) -> Path:
    """Writes `body` as handoffs/own-handoff.md, substituting {file} with its own path."""
    return write_continuity_body(tmp_path / "handoffs" / "own-handoff.md", body)


_UNUSABLE = "unknown"


class TestLibContinuityFileResumeCwd:
    """Fixtures copy the shapes handoff/SKILL.md §7 and brief/SKILL.md §7.5 prescribe.
    The answer is empty (the file holds no `--cwd` text), a path (usable), or "unknown"
    (`--cwd` text that no own command turns into one path)."""

    def test_backticked_command_with_cwd_returns_the_cwd(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(
            tmp_path, "## §7 Resume command\n`resume-context --cwd /work/tree-a {file}`\n"
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, "/work/tree-a")

    def test_command_without_cwd_returns_empty(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(tmp_path, "## §7 Resume command\n`resume-context {file}`\n")
        assert _continuity_file_resume_cwd(continuity_file) == (0, "")

    def test_brief_resume_section_after_out_of_scope_section_is_found(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(
            tmp_path,
            "## §7 Out of scope\nDo not touch resume-context.\n\n"
            "## §7.5 Resume command\n`resume-context --cwd /work/tree-a {file}`\n",
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, "/work/tree-a")

    def test_cwd_text_only_on_a_command_naming_another_file_is_unusable(self, tmp_path: Path) -> None:
        """The file holds `--cwd` text but no own command carries it, so "absent" is not proven."""
        continuity_file = _write_continuity_file_body(
            tmp_path, "`resume-context --cwd /work/other-tree /handoffs/other-handoff.md`\n"
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, _UNUSABLE)

    def test_own_command_followed_by_another_files_command_keeps_the_own_cwd(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(
            tmp_path,
            "`resume-context --cwd /work/mine {file}`\n"
            "`resume-context --cwd /work/theirs /handoffs/other-handoff.md`\n",
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, "/work/mine")

    def test_a_line_naming_the_own_file_after_another_file_behind_a_cwd_is_unusable(self, tmp_path: Path) -> None:
        """A line is an own command when it holds a `resume-context` word and names FILE's
        basename anywhere. With `--cwd`, the basename must directly follow the token, so
        here the token is not applied to FILE and the file reads unusable, beside a valid own line."""
        continuity_file = _write_continuity_file_body(
            tmp_path,
            "`resume-context --cwd /work/mine {file}`\n`resume-context --cwd /x other.md {file}`\n",
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, _UNUSABLE)

    def test_a_line_that_never_names_the_own_file_is_ignored_beside_a_valid_own_line(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(
            tmp_path,
            "`resume-context --cwd /work/mine {file}`\n`resume-context --cwd /x other.md`\n",
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, "/work/mine")

    def test_a_later_own_command_without_cwd_does_not_override_an_earlier_cwd(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(
            tmp_path,
            "`resume-context --cwd /work/first {file}`\nRun resume-context {file} when ready.\n",
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, "/work/first")

    def test_two_own_commands_naming_the_same_cwd_agree(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(
            tmp_path,
            "`resume-context --cwd /work/tree-a {file}`\n`resume-context --cwd /work/tree-a/ {file}`\n",
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, "/work/tree-a")

    def test_two_own_commands_naming_different_cwds_are_unusable(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(
            tmp_path,
            "`resume-context --cwd /work/first {file}`\n`resume-context --cwd /work/second {file}`\n",
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, _UNUSABLE)

    def test_one_trailing_slash_is_stripped(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(
            tmp_path, "`resume-context --cwd /work/tree-a/ {file}`\n"
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, "/work/tree-a")

    @pytest.mark.parametrize(
        "cwd_token",
        [".", "../W", "~", "~/work/a", '"/work/a"', "'/work/a'", "/work/a;rm", "/work/$(id)", "/*", "<worktree", "-elsewhere"],
        ids=[
            "dot", "relative-parent", "tilde", "tilde-path", "double-quoted", "single-quoted",
            "semicolon", "command-substitution", "asterisk", "template-placeholder", "leading-dash",
        ],
    )
    def test_unusable_cwd_token_is_unusable(self, tmp_path: Path, cwd_token: str) -> None:
        continuity_file = _write_continuity_file_body(
            tmp_path, f"`resume-context --cwd {cwd_token} {{file}}`\n"
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, _UNUSABLE)

    def test_a_cwd_token_is_never_glob_expanded(self, tmp_path: Path) -> None:
        """`?` fails the allowlist, so only a glob expansion could make the token usable."""
        workdir = tmp_path / "workdir"
        workdir.mkdir()
        continuity_file = _write_continuity_file_body(
            tmp_path, f"`resume-context --cwd {tmp_path}/workdir {{file}}`\n"
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, str(workdir))

        continuity_file = _write_continuity_file_body(
            tmp_path, f"`resume-context --cwd {tmp_path}/workdi? {{file}}`\n"
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, _UNUSABLE)

    @pytest.mark.parametrize(
        "body",
        [
            "`resume-context --cwd=/work/a {file}`\n",
            "`resume-context {file} --cwd`\n",
            "`resume-context --cwd {file}`\n",
            "`resume-context --cwd /work/a {file} --cwd /work/b`\n",
        ],
        ids=["equals-form", "flag-without-token", "file-name-as-token", "two-tokens-on-one-line"],
    )
    def test_malformed_cwd_flag_is_unusable(self, tmp_path: Path, body: str) -> None:
        continuity_file = _write_continuity_file_body(tmp_path, body)
        assert _continuity_file_resume_cwd(continuity_file) == (0, _UNUSABLE)

    @pytest.mark.parametrize(
        "body",
        [
            "`resume-context --cwd /work/a {file}`.\n",
            "`resume-context --cwd /work/a {file}`,\n",
            "(`resume-context --cwd /work/a {file}`)\n",
            '"resume-context --cwd /work/a {file}"\n',
            "`resume-context --cwd /work/a \\\n  {file}`\n",
            "`resume-context --cwd /work/a {file}`\r\n",
            "resume-context --cwd /work/a {file}",
        ],
        ids=[
            "trailing-period", "trailing-comma", "parenthesized", "double-quoted-command",
            "backslash-continuation", "crlf", "bare-line-without-newline",
        ],
    )
    def test_surrounding_punctuation_and_line_shapes_still_yield_the_cwd(self, tmp_path: Path, body: str) -> None:
        continuity_file = _write_continuity_file_body(tmp_path, body)
        assert _continuity_file_resume_cwd(continuity_file) == (0, "/work/a")

    def test_file_with_no_resume_command_returns_empty(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(tmp_path, "Just prose, no command here.\n")
        assert _continuity_file_resume_cwd(continuity_file) == (0, "")

    def test_unreadable_file_is_unusable(self, tmp_path: Path) -> None:
        assert _continuity_file_resume_cwd(tmp_path / "handoffs" / "absent-handoff.md") == (0, _UNUSABLE)

    def test_nul_byte_in_the_file_is_read_without_a_bash_warning_on_stderr(self, tmp_path: Path) -> None:
        """Bash warns "ignored null byte in input" when a command substitution captures a NUL."""
        continuity_file = _write_continuity_file_body(
            tmp_path, "\x00\n`resume-context --cwd /work/a {file}`\n"
        )
        script = f'set -euo pipefail\n{_SOURCE_BOTH_LIBS}\n_lib_continuity_file_resume_cwd "$1"\n'

        result = subprocess.run(
            ["bash", "-c", script, "bash", str(continuity_file)],
            capture_output=True,
            text=True,
            env=dict(os.environ),
            check=False,
        )

        assert result.returncode == 0
        assert result.stdout == "/work/a"
        assert result.stderr == ""

    @pytest.mark.parametrize(
        ("shell_override", "body", "expected_cwd", "expected_verdict"),
        [
            ("grep() { return 2; }", "Just prose, no command here.\n", _UNUSABLE, "shell"),
            ("grep() { return 127; }", "Just prose, no command here.\n", _UNUSABLE, "shell"),
            ("tail() { return 1; }", "`resume-context --cwd /work/a {file}`\n", _UNUSABLE, "shell"),
            ("tail() { cat; return 1; }", "`resume-context --cwd /work/a {file}`\n", _UNUSABLE, "shell"),
            ("", "Just prose, no command here.\n", "", "load"),
        ],
        ids=[
            "search-exits-2", "search-cannot-run", "tail-fails", "tail-fails-after-printing-an-own-command",
            "no-override-names-no-worktree",
        ],
    )
    def test_only_a_whole_file_search_finding_no_cwd_text_reads_as_naming_no_worktree(
        self, tmp_path: Path, shell_override: str, body: str, expected_cwd: str, expected_verdict: str
    ) -> None:
        """A present file whose search or tail read fails must reach a `not-linked` session
        as `shell`, never `load`. A function override stands in for the failing command so the
        case does not depend on file modes, which a root-run suite ignores."""
        continuity_file = _write_continuity_file_body(tmp_path, body)
        script = (
            f"set -euo pipefail\n{_SOURCE_BOTH_LIBS}\n{shell_override}\n"
            't=$(_lib_continuity_file_resume_cwd "$1")\n'
            "printf '%s\\n' \"$t\"\n"
            '_lib_resume_context_verdict not-linked "" "$t"\n'
        )
        result = subprocess.run(
            ["bash", "-c", script, "bash", str(continuity_file)],
            capture_output=True,
            text=True,
            env=dict(os.environ),
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert result.stdout.splitlines() == [expected_cwd, expected_verdict]

    def test_command_inside_the_scanned_tail_of_a_long_file_is_found(self, tmp_path: Path) -> None:
        filler = "x " * 20000 + "\n"
        continuity_file = _write_continuity_file_body(
            tmp_path, filler + "## §7 Resume command\n`resume-context --cwd /work/tree-a {file}`\n"
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, "/work/tree-a")

    def test_command_before_the_scanned_tail_of_a_long_file_is_unusable_not_absent(self, tmp_path: Path) -> None:
        """A file longer than the scanned tail that shows no own command there may still
        hold one earlier, so it must not read as "names no worktree"."""
        filler = "x " * 20000 + "\n"
        continuity_file = _write_continuity_file_body(
            tmp_path, "`resume-context --cwd /work/tree-a {file}`\n" + filler
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, _UNUSABLE)

    def test_long_file_with_a_bare_own_command_in_the_tail_and_no_cwd_text_is_absent(self, tmp_path: Path) -> None:
        filler = "x " * 20000 + "\n"
        continuity_file = _write_continuity_file_body(
            tmp_path, filler + "## §7 Resume command\n`resume-context {file}`\n"
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, "")

    def test_cwd_command_before_the_tail_with_a_bare_own_line_in_it_is_unusable(self, tmp_path: Path) -> None:
        filler = "x " * 20000 + "\n"
        continuity_file = _write_continuity_file_body(
            tmp_path,
            "`resume-context --cwd /work/tree-a {file}`\n" + filler + "## §7 Resume command\n`resume-context {file}`\n",
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, _UNUSABLE)

    @pytest.mark.parametrize(
        "body",
        [
            "**resume-context --cwd /w/a {file}**\n",
            "resume-context.sh --cwd /w/a {file}\n",
            "`resume-context --cwd /work/my tree {file}`\n",
        ],
        ids=["markdown-bold-decoration", "script-name-as-command-word", "unquoted-space-in-the-directory"],
    )
    def test_cwd_text_that_no_own_command_carries_as_a_whole_is_unusable(self, tmp_path: Path, body: str) -> None:
        """A line the parser cannot read as `--cwd TOKEN FILE` must not read as "names no worktree"."""
        continuity_file = _write_continuity_file_body(tmp_path, body)
        assert _continuity_file_resume_cwd(continuity_file) == (0, _UNUSABLE)

    def test_cwd_prose_beside_a_bare_own_command_is_unusable(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(
            tmp_path, "Run `yarn --cwd pkg build` first.\n## §7 Resume command\n`resume-context {file}`\n"
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, _UNUSABLE)

    def test_cwd_prose_beside_an_own_cwd_command_returns_the_own_cwd(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(
            tmp_path,
            "Run `yarn --cwd pkg build` first.\n## §7 Resume command\n`resume-context --cwd /work/tree-a {file}`\n",
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, "/work/tree-a")

    def test_an_earlier_own_command_without_cwd_does_not_hide_a_later_one_with_it(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(
            tmp_path,
            "Run resume-context {file} when ready.\n`resume-context --cwd /work/later {file}`\n",
        )
        assert _continuity_file_resume_cwd(continuity_file) == (0, "/work/later")

    def test_short_file_with_no_command_is_absent_not_unusable(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(tmp_path, "short body\n")
        assert _continuity_file_resume_cwd(continuity_file) == (0, "")

    def test_caller_ifs_does_not_change_the_tokenizing(self, tmp_path: Path) -> None:
        continuity_file = _write_continuity_file_body(tmp_path, "`resume-context --cwd /work/tree-a {file}`\n")
        script = (
            f"set -euo pipefail\n{_SOURCE_BOTH_LIBS}\nIFS=/\n_lib_continuity_file_resume_cwd \"$1\"\n"
        )
        result = subprocess.run(
            ["bash", "-c", script, "bash", str(continuity_file)],
            capture_output=True,
            text=True,
            env=dict(os.environ),
            check=False,
        )
        assert (result.returncode, result.stdout) == (0, "/work/tree-a")


def _resume_context_verdict(state: str, root: str, file_target: str) -> str:
    script = f'set -euo pipefail\n{_SOURCE_BOTH_LIBS}\n_lib_resume_context_verdict "$1" "$2" "$3"\n'
    result = subprocess.run(
        ["bash", "-c", script, "bash", state, root, file_target],
        capture_output=True,
        text=True,
        env=dict(os.environ),
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


@pytest.mark.parametrize(
    ("state", "root", "file_target", "expected"),
    [
        ("linked", "/w/a", "/w/a", "load"),
        ("linked", "/w/a", "/w/b", "shell"),
        ("linked", "/w/a", "", "shell"),
        ("not-linked", "", "", "load"),
        ("not-linked", "", "/w/a", "shell"),
        ("unknown", "", "", "shell"),
        ("unknown", "", "/w/a", "shell"),
        ("linked", "", "", "shell"),
        ("linked", "", "/w/a", "shell"),
        ("linked", "/w/a", _UNUSABLE, "shell"),
        ("not-linked", "", _UNUSABLE, "shell"),
        ("unknown", "", _UNUSABLE, "shell"),
        ("unrecognized-state", "/w/a", "/w/a", "shell"),
        ("linked", "/w/a", "/w/a/nested", "shell"),
        ("linked", "/w/a", "/w/ab", "shell"),
        ("linked", "/w/ab", "/w/a", "shell"),
    ],
    ids=[
        "linked-file-targets-this-root",
        "linked-file-targets-another-root",
        "linked-file-names-no-cwd",
        "not-linked-file-names-no-cwd",
        "not-linked-file-names-a-cwd",
        "unknown-file-names-no-cwd",
        "unknown-file-names-a-cwd",
        "linked-with-empty-root-and-no-cwd",
        "linked-with-empty-root-and-a-cwd",
        "linked-file-cwd-unreadable",
        "not-linked-file-cwd-unreadable",
        "unknown-file-cwd-unreadable",
        "unrecognized-state",
        "linked-file-targets-a-directory-inside-this-root",
        "linked-file-target-extends-this-root-name",
        "linked-file-target-is-a-prefix-of-this-root-name",
    ],
)
def test_resume_context_verdict_matrix(state: str, root: str, file_target: str, expected: str) -> None:
    assert _resume_context_verdict(state, root, file_target) == expected


def _is_pending_continuity_file(config_dir: Path, candidate: str, *, caller_shell_state: str = "") -> bool:
    """`caller_shell_state` is bash run after sourcing the lib and before the call."""
    script = (
        "set -euo pipefail\n"
        f"{_SOURCE_BOTH_LIBS}\n"
        f"{caller_shell_state}\n"
        'if _lib_is_pending_continuity_file "$1" "$2"; then printf pending; else printf not-pending; fi\n'
    )
    result = subprocess.run(
        ["bash", "-c", script, "bash", str(config_dir), candidate],
        capture_output=True,
        text=True,
        env=dict(os.environ),
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout in ("pending", "not-pending"), f"stdout={result.stdout!r} stderr={result.stderr!r}"
    return result.stdout == "pending"


def _glob_state(
    *,
    noglob: int = 0,
    dotglob: int = 0,
    nocaseglob: int = 0,
    nullglob: int = 0,
    failglob: int = 0,
    globignore: str = "unset",
) -> str:
    return (
        f"noglob={noglob} dotglob={dotglob} nocaseglob={nocaseglob} "
        f"nullglob={nullglob} failglob={failglob} globignore={globignore}"
    )


def _collected_pending_paths(config_dir: Path) -> list[str]:
    """The collector's array, read back through a NUL-delimited dump so a name's own bytes survive."""
    script = (
        "set -euo pipefail\n"
        f"{_SOURCE_BOTH_LIBS}\n"
        '_lib_collect_pending_continuity_files "$1"\n'
        "for collected_path in \"${_LIB_PENDING_CONTINUITY_FILES[@]}\"; do printf '%s\\0' \"$collected_path\"; done\n"
    )
    result = subprocess.run(
        ["bash", "-c", script, "bash", str(config_dir)],
        capture_output=True,
        env=dict(os.environ),
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return [os.fsdecode(entry) for entry in result.stdout.split(b"\0")[:-1]]


def _glob_state_after_collect(config_dir: Path, caller_shell_state: str, after_collect: str = "") -> str:
    """Runs the collector from `caller_shell_state` (bash run after sourcing the lib), then `after_collect`,
    and reports the glob state in `_glob_state`'s format."""
    script = (
        "set -euo pipefail\n"
        f"{_SOURCE_BOTH_LIBS}\n"
        f"{caller_shell_state}\n"
        '_lib_collect_pending_continuity_files "$1"\n'
        f"{after_collect}\n"
        "case \"$-\" in *f*) printf 'noglob=1 ' ;; *) printf 'noglob=0 ' ;; esac\n"
        "for option in dotglob nocaseglob nullglob failglob; do\n"
        "  if shopt -q \"$option\"; then printf '%s=1 ' \"$option\"; else printf '%s=0 ' \"$option\"; fi\n"
        "done\n"
        "printf 'globignore=%s' \"${GLOBIGNORE-unset}\"\n"
    )
    result = subprocess.run(
        ["bash", "-c", script, "bash", str(config_dir)],
        capture_output=True,
        text=True,
        env={name: value for name, value in os.environ.items() if name != "GLOBIGNORE"},
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


class TestLibIsPendingContinuityFile:
    """A path is pending only when it is, spelled exactly, a regular non-symlink direct child glob match."""

    @pytest.fixture
    def config_dir(self, tmp_path: Path) -> Path:
        (tmp_path / "handoffs" / "nested").mkdir(parents=True)
        (tmp_path / "briefs").mkdir()
        return tmp_path

    @pytest.mark.parametrize(
        "relative_path",
        ["handoffs/example-handoff.md", "briefs/example-task.md", "handoffs/-handoff.md"],
        ids=["direct-child-handoff", "direct-child-brief", "leading-dash-name"],
    )
    def test_a_regular_direct_child_is_pending(self, config_dir: Path, relative_path: str) -> None:
        (config_dir / relative_path).write_text("body\n")
        assert _is_pending_continuity_file(config_dir, f"{config_dir}/{relative_path}")

    @pytest.mark.parametrize(
        "relative_path",
        [
            "handoffs/.hidden-handoff.md",
            "briefs/.hidden-task.md",
            "handoffs/nested/example-handoff.md",
            "handoffs/example-task.md",
            "briefs/example-handoff.md",
            "handoffs/example-handoff.txt",
        ],
        ids=[
            "leading-dot-handoff",
            "leading-dot-brief",
            "nested",
            "task-suffix-in-handoffs",
            "handoff-suffix-in-briefs",
            "wrong-suffix",
        ],
    )
    def test_a_name_the_glob_never_matches_is_not_pending(self, config_dir: Path, relative_path: str) -> None:
        (config_dir / relative_path).write_text("body\n")
        assert not _is_pending_continuity_file(config_dir, f"{config_dir}/{relative_path}")

    @pytest.mark.parametrize(
        "spelling",
        ["handoffs/../handoffs/example-handoff.md", "handoffs//example-handoff.md", "handoffs/./example-handoff.md"],
        ids=["dot-dot", "double-slash", "dot-segment"],
    )
    def test_a_non_literal_spelling_of_a_pending_file_is_not_pending(self, config_dir: Path, spelling: str) -> None:
        (config_dir / "handoffs" / "example-handoff.md").write_text("body\n")
        assert _is_pending_continuity_file(config_dir, f"{config_dir}/handoffs/example-handoff.md")
        assert not _is_pending_continuity_file(config_dir, f"{config_dir}/{spelling}")

    @pytest.mark.parametrize(
        "target_rel_path",
        ["handoffs/first-handoff.md", "handoffs/second-handoff.md", "briefs/only-task.md"],
        ids=["first-handoff", "second-handoff", "brief-after-handoffs"],
    )
    def test_each_of_several_pending_files_is_pending(self, config_dir: Path, target_rel_path: str) -> None:
        for relative_path in ("handoffs/first-handoff.md", "handoffs/second-handoff.md", "briefs/only-task.md"):
            (config_dir / relative_path).write_text("body\n")
        assert _is_pending_continuity_file(config_dir, f"{config_dir}/{target_rel_path}")

    @pytest.mark.parametrize(
        "sibling_rel_path",
        ["handoffs/.hidden-handoff.md", "handoffs/nested/inner-handoff.md", "briefs/.hidden-task.md"],
        ids=["dot-prefixed-handoff", "nested-handoff", "dot-prefixed-brief"],
    )
    def test_a_non_pending_sibling_does_not_change_the_answer_for_a_pending_target(
        self, config_dir: Path, sibling_rel_path: str
    ) -> None:
        (config_dir / sibling_rel_path).write_text("body\n")
        (config_dir / "handoffs" / "example-handoff.md").write_text("body\n")
        assert _is_pending_continuity_file(config_dir, f"{config_dir}/handoffs/example-handoff.md")
        assert not _is_pending_continuity_file(config_dir, f"{config_dir}/{sibling_rel_path}")

    def test_a_symlink_leaf_is_not_pending(self, config_dir: Path) -> None:
        link = write_continuity_named_file(config_dir, "handoffs/linked-handoff.md", symlink_leaf=True)
        assert not _is_pending_continuity_file(config_dir, str(link))

    def test_a_missing_file_is_not_pending(self, config_dir: Path) -> None:
        assert not _is_pending_continuity_file(config_dir, f"{config_dir}/handoffs/absent-handoff.md")

    def test_a_directory_with_a_pending_name_is_not_pending(self, config_dir: Path) -> None:
        (config_dir / "handoffs" / "x-handoff.md").mkdir()
        assert not _is_pending_continuity_file(config_dir, f"{config_dir}/handoffs/x-handoff.md")

    def test_a_config_dir_with_no_handoffs_or_briefs_directories_has_nothing_pending(self, tmp_path: Path) -> None:
        assert not _is_pending_continuity_file(tmp_path, f"{tmp_path}/handoffs/example-handoff.md")

    @pytest.mark.parametrize(
        "caller_shell_state",
        [
            "set -f",
            "GLOBIGNORE=x",
            "shopt -s dotglob nullglob failglob",
            "GLOBIGNORE='*' ; set -f",
            "shopt -s nocaseglob",
        ],
        ids=["noglob", "globignore", "dotglob-nullglob-failglob", "globignore-and-noglob", "nocaseglob"],
    )
    def test_the_pending_set_does_not_depend_on_the_callers_glob_options(
        self, config_dir: Path, caller_shell_state: str
    ) -> None:
        (config_dir / "handoffs" / "example-handoff.md").write_text("body\n")
        (config_dir / "handoffs" / ".hidden-handoff.md").write_text("body\n")
        (config_dir / "handoffs" / "UPPER-HANDOFF.md").write_text("body\n")
        assert _is_pending_continuity_file(
            config_dir, f"{config_dir}/handoffs/example-handoff.md", caller_shell_state=caller_shell_state
        )
        assert not _is_pending_continuity_file(
            config_dir, f"{config_dir}/handoffs/.hidden-handoff.md", caller_shell_state=caller_shell_state
        )
        assert not _is_pending_continuity_file(
            config_dir, f"{config_dir}/handoffs/UPPER-HANDOFF.md", caller_shell_state=caller_shell_state
        )

    @pytest.mark.parametrize(
        ("caller_shell_state", "after_collect", "expected_state"),
        [
            ("", "", _glob_state()),
            ("set -f", "", _glob_state(noglob=1)),
            ("shopt -s dotglob", "", _glob_state(dotglob=1)),
            ("shopt -s nocaseglob", "", _glob_state(nocaseglob=1)),
            ("shopt -s nullglob", "", _glob_state(nullglob=1)),
            ("shopt -s failglob", "", _glob_state(failglob=1)),
            ("GLOBIGNORE=''", "", _glob_state(globignore="")),
            ("shopt -s dotglob; GLOBIGNORE=''", "", _glob_state(dotglob=1, globignore="")),
            ("GLOBIGNORE=x", "", _glob_state(dotglob=1, globignore="x")),
            ("GLOBIGNORE=x", "unset GLOBIGNORE", _glob_state()),
            ("GLOBIGNORE=x; shopt -u dotglob", "", _glob_state(dotglob=0, globignore="x")),
            (
                "set -f; shopt -s dotglob nocaseglob nullglob failglob; GLOBIGNORE=x",
                "",
                _glob_state(noglob=1, dotglob=1, nocaseglob=1, nullglob=1, failglob=1, globignore="x"),
            ),
        ],
        ids=[
            "defaults-stay-defaults",
            "noglob-alone",
            "dotglob-alone",
            "nocaseglob-alone",
            "nullglob-alone",
            "failglob-alone",
            "globignore-empty-stays-empty",
            "dotglob-with-empty-globignore",
            "globignore-non-empty-stays-non-empty",
            "globignore-leaves-dotglob-off-once-unset",
            "globignore-with-dotglob-explicitly-off",
            "every-option-at-once",
        ],
    )
    def test_the_collector_restores_the_callers_glob_options(
        self, config_dir: Path, caller_shell_state: str, after_collect: str, expected_state: str
    ) -> None:
        assert _glob_state_after_collect(config_dir, caller_shell_state, after_collect) == expected_state

    def test_an_exported_globignore_stays_exported_to_child_processes(self, config_dir: Path) -> None:
        """Unsetting and re-assigning GLOBIGNORE in the caller's shell would drop its export attribute."""
        script = (
            "set -euo pipefail\n"
            f"{_SOURCE_BOTH_LIBS}\n"
            "export GLOBIGNORE=x\n"
            '_lib_collect_pending_continuity_files "$1"\n'
            "bash -c 'printf %s \"${GLOBIGNORE-unset}\"'\n"
        )
        result = subprocess.run(
            ["bash", "-c", script, "bash", str(config_dir)],
            capture_output=True,
            text=True,
            env=dict(os.environ),
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert result.stdout == "x"

    @pytest.mark.parametrize(
        ("file_name", "degraded_spelling", "glob_sibling_name"),
        [
            ("nl\nname-handoff.md", "nl", None),
            ("back\\slash-handoff.md", "backslash-handoff.md", None),
            ("has space-handoff.md", "has", None),
            ("star*-handoff.md", "star-handoff.md", "starX-handoff.md"),
        ],
        ids=["newline", "backslash", "space", "asterisk"],
    )
    def test_a_name_with_a_shell_special_byte_is_collected_as_one_exact_entry(
        self, config_dir: Path, file_name: str, degraded_spelling: str, glob_sibling_name: str | None
    ) -> None:
        """The NUL-delimited hand-off from the collector's subshell must not split, unescape or expand a name.

        A glob-character name needs a sibling the pattern would match, or an expanding transport returns the same file.
        """
        exact_path = f"{config_dir}/handoffs/{file_name}"
        (config_dir / "handoffs" / file_name).write_text("body\n")
        expected_paths = [exact_path]
        if glob_sibling_name is not None:
            (config_dir / "handoffs" / glob_sibling_name).write_text("body\n")
            expected_paths.append(f"{config_dir}/handoffs/{glob_sibling_name}")

        assert sorted(_collected_pending_paths(config_dir)) == sorted(expected_paths)
        assert _is_pending_continuity_file(config_dir, exact_path)
        assert not _is_pending_continuity_file(config_dir, f"{config_dir}/handoffs/{degraded_spelling}")

    def test_every_pending_handoff_precedes_every_pending_brief(self, config_dir: Path) -> None:
        for relative_path in ("briefs/a-task.md", "handoffs/z-handoff.md", "briefs/b-task.md", "handoffs/y-handoff.md"):
            (config_dir / relative_path).write_text("body\n")

        collected_paths = _collected_pending_paths(config_dir)

        handoff_positions = [i for i, path in enumerate(collected_paths) if "/handoffs/" in path]
        brief_positions = [i for i, path in enumerate(collected_paths) if "/briefs/" in path]
        assert len(handoff_positions) == 2
        assert len(brief_positions) == 2
        assert max(handoff_positions) < min(brief_positions)


# _lib_sanitize_for_terminal — direct unit coverage of all three documented
# stripped ranges (0x01-0x08, 0x0a-0x1f, 0x7f) plus the tab exemption. The
# channel-level tests in test_resume_context.py and
# test_find_consumed_continuity_file.py only exercise \x1b (middle range);
# this pins the other two ranges' boundary bytes and the tab carve-out
# directly against the helper, independent of any caller.
def test_lib_sanitize_for_terminal_strips_all_three_ranges_and_preserves_tab() -> None:
    result = _run_lib_call(
        rf"{_SOURCE_RESUME_LIB}; _lib_sanitize_for_terminal $'a\x01b\x08c\x0ad\x1fe\x7ff\tg'",
        env=dict(os.environ),
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == "abcdef\tg"


# Multi-byte UTF-8 must pass through unchanged -- the property that makes
# the byte-wise C0/DEL strip safe on a filesystem path that isn't
# guaranteed to be valid UTF-8. See _lib_sanitize_for_terminal's own header
# comment for why `local LC_ALL=C` byte-wise indexing never splits a
# multi-byte sequence at a strip point.
def test_lib_sanitize_for_terminal_passes_through_multibyte_utf8() -> None:
    result = _run_lib_call(
        f"{_SOURCE_RESUME_LIB}; _lib_sanitize_for_terminal 'café-handoff.md'",
        env=dict(os.environ),
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == "café-handoff.md"


# _lib_sanitize_for_terminal's C1 range (0x80-0x9f) pass-through is an
# accepted residual, not an oversight -- see docs/scripts.md's
# find-consumed-continuity-file.sh entry for the full rationale.
# Pinned here so a future edit that starts (or stops) stripping it shows up
# as a visible test diff instead of a silent behavior change.
# A raw 0x9b byte is not valid standalone UTF-8, so this bypasses
# _run_lib_call's text-mode decoding (which would raise UnicodeDecodeError
# on it) and captures stdout as bytes instead.
def test_lib_sanitize_for_terminal_does_not_strip_c1_bytes() -> None:
    result = subprocess.run(
        ["bash", "-c", rf"{_SOURCE_BOTH_LIBS}; _lib_sanitize_for_terminal $'a\x9bb'"],
        capture_output=True,
        env=dict(os.environ),
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == b"a\x9bb"
