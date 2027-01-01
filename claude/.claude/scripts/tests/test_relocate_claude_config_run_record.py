"""Tests for what a relocate-claude-config.sh run records and says, and for its check for running sessions.

Covers the run log, the next-step message an unfinished run ends with, and the refusal while a `claude`
process runs. The primary flow lives in test_relocate_claude_config.py.
Shared fixtures live in _relocate_helpers.py.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
from datetime import datetime
from pathlib import Path

import pytest

from ._relocate_helpers import (
    _AWKWARD_DESTINATION_NAME,
    _CHECKOUT_MOVED_FRAGMENT,
    _COULD_NOT_MOVE_FRAGMENT,
    _DONE_FRAGMENT,
    _LOG_NAME,
    _MARKETPLACE_ADD_FAILED_FRAGMENT,
    _MOVING_FRAGMENT,
    _MV_FAILED_FRAGMENT,
    _NO_PRIMARY_RERUN_FRAGMENT,
    _REAL_DIRECTORY_FRAGMENT,
    _RELINK_FAILED_FOR_FRAGMENT,
    _SCRIPT,
    _STOWING_AT_FRAGMENT,
    _SUBPROCESS_TIMEOUT_SECONDS,
    _UNSTOWING_FRAGMENT,
    _assert_ends_with_repair_command,
    _assert_hooks_link_into,
    _build_real_skills_dir_failure,
    _claude_shim,
    _installed_git_checkout,
    _last_nonempty_line,
    _log_lines,
    _make_basic_tools_dir,
    _make_repo,
    _plant_installed_copy,
    _plant_unusable_backup_dir,
    _repair_command_prefix,
    _run_printed_retry_line,
    _run_script,
    _run_sourced,
    _script_run_env,
    _stow,
    _stow_spy,
    _words_bash_reads_from,
    _write_shim,
    requires_non_root,
)

_NO_SESSION_BY_HAND = "Start no Claude Code session by hand until a run finishes"
_NOTHING_CHANGED = "changed neither the checkout nor its links"
_RUN_SAME_COMMAND = "run the same command again"
_SESSION_CHECK_WARNING = "could not check for running claude sessions"
_PS_LINE_PREFIX = "ps -o pid,tty,lstart -p "
# Phrases that docs/repo-relocation.md or a test reads as the sign of a step, which the next-step and
# session-check messages must not hold.
_RESERVED_PHRASES = (
    _UNSTOWING_FRAGMENT,
    _MOVING_FRAGMENT,
    _MV_FAILED_FRAGMENT,
    _STOWING_AT_FRAGMENT,
    _COULD_NOT_MOVE_FRAGMENT,
    _REAL_DIRECTORY_FRAGMENT,
    _CHECKOUT_MOVED_FRAGMENT,
    _DONE_FRAGMENT,
    _RELINK_FAILED_FOR_FRAGMENT,
)
_TRAPPED_SIGNALS = (signal.SIGHUP, signal.SIGINT, signal.SIGTERM)


def _next_step_message(stderr: str) -> str:
    """The message an unfinished run adds after its errors. `err` lines start with the script name, not a bracket."""
    return "\n".join(line for line in stderr.splitlines() if line.startswith("["))


def _assert_next_step_message(stderr: str, *fragments: str) -> str:
    message = _next_step_message(stderr)
    for fragment in (_NO_SESSION_BY_HAND, *fragments):
        assert fragment in message
    _assert_no_reserved_phrase(message)
    return message


def _assert_no_reserved_phrase(text: str) -> None:
    for phrase in _RESERVED_PHRASES:
        assert phrase not in text


def _assert_run_ended(result: subprocess.CompletedProcess, home: Path, status: int, state: str) -> None:
    assert result.returncode == status, result.stderr
    assert _log_lines(home)[-1].endswith(f" exit={status} state={state}")


def _assert_no_command_to_paste(stderr: str) -> None:
    first_word = _repair_command_prefix(Path())[0]
    assert not [line for line in stderr.splitlines() if line.startswith(f"{first_word} ")]


def _stow_shim_after_unstow(tmp_path: Path, on_other_calls: str) -> Path:
    """A `stow` that unstows for real and runs `on_other_calls` for every other call."""
    unstow = f'[ "$1" = -D ] && exec "{shutil.which("stow")}" "$@"\n'
    return _write_shim(tmp_path / "stow-shim", "stow", unstow + on_other_calls)


class TestRunLog:
    def test_finished_runs_append_matching_start_and_end_records(self, tmp_path: Path) -> None:
        home, _old_repo, bin_dir = _installed_git_checkout(tmp_path)
        destination = home / _AWKWARD_DESTINATION_NAME
        first_args = [str(destination)]
        second_args = ["--repair", str(destination)]

        first_run = _run_script(*first_args, home=home, bin_dir=bin_dir)
        second_run = _run_script(*second_args, home=home, bin_dir=bin_dir)

        assert first_run.returncode == 0, first_run.stderr
        assert second_run.returncode == 0, second_run.stderr
        assert _SESSION_CHECK_WARNING not in first_run.stderr
        assert _next_step_message(first_run.stderr) == ""
        records = _log_lines(home)
        assert len(records) == 4
        for start, end, args in zip(records[0::2], records[1::2], [first_args, second_args], strict=True):
            start_time, start_word, pid_word, *logged_args = _words_bash_reads_from(start)
            end_time, end_word, end_pid_word, exit_word, state_word = end.split(" ")
            assert (start_word, end_word) == ("start", "end")
            assert pid_word.removeprefix("pid=").isdigit()
            assert end_pid_word == pid_word
            assert logged_args == args
            assert (exit_word, state_word) == ("exit=0", "state=done")
            for logged_time in (start_time, end_time):
                assert datetime.strptime(logged_time, "%Y-%m-%dT%H:%M:%S%z").utcoffset() is not None

    def test_failed_marketplace_registration_is_in_the_log_of_a_finished_run(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        _stow(_make_repo(tmp_path, "old-repo"), home)
        failing_bin_dir, _, _ = _claude_shim(tmp_path, fail_subcommands=frozenset({"add"}))

        result = _run_script(str(home / "new-repo"), home=home, bin_dir=failing_bin_dir)

        _assert_run_ended(result, home, 0, "done")
        assert [line for line in _log_lines(home) if _MARKETPLACE_ADD_FAILED_FRAGMENT in line]

    def test_refused_name_with_control_characters_logs_one_record_each(self, tmp_path: Path) -> None:
        home, _old_repo, bin_dir = _installed_git_checkout(tmp_path)
        destination = home / "a\nb\x1bc"
        destination.mkdir()

        result = _run_script(str(destination), home=home, bin_dir=bin_dir)

        _assert_run_ended(result, home, 1, "unchanged")
        records = _log_lines(home)
        assert len(records) == 3
        start, error, _end = records
        assert _words_bash_reads_from(start)[3:] == [str(destination)]
        assert "a?b?c" in error
        assert all(character.isprintable() for record in records for character in record)

    @requires_non_root
    def test_log_that_turns_unwritable_changes_nothing_about_the_run(self, tmp_path: Path) -> None:
        home, old_repo, bin_dir = _installed_git_checkout(tmp_path)
        mv_shim = _write_shim(tmp_path / "mv-shim", "mv", f'chmod 444 "{home / _LOG_NAME}"\nexit 1\n')

        result = _run_script(str(home / "new-repo"), home=home, bin_dir=bin_dir, leading_path_dirs=[mv_shim])

        assert result.returncode == 1, result.stderr
        assert _MV_FAILED_FRAGMENT in result.stderr
        assert "Permission denied" not in result.stderr
        _assert_hooks_link_into(home, old_repo)
        assert len(_log_lines(home)) == 1, "only the start record, written before the log turned read-only"

    @pytest.mark.parametrize("kind", ["symlink", "fifo"])
    def test_log_path_that_is_not_a_regular_file_is_not_written(self, tmp_path: Path, kind: str) -> None:
        """An append to a FIFO with no reader never returns, so an unguarded one fails at the timeout."""
        home, _old_repo, bin_dir = _installed_git_checkout(tmp_path)
        log_path = home / _LOG_NAME
        link_target = tmp_path / "link-target"
        link_target.write_text("untouched\n")
        if kind == "symlink":
            log_path.symlink_to(link_target)
        else:
            os.mkfifo(log_path)

        result = _run_script(
            str(home / "new-repo"), home=home, bin_dir=bin_dir, timeout=_SUBPROCESS_TIMEOUT_SECONDS
        )

        assert result.returncode == 0, result.stderr
        assert link_target.read_text() == "untouched\n"

    @pytest.mark.parametrize(
        ("args", "status"), [([], 2), (["--no-such-flag"], 2), (["--help"], 0)], ids=["none", "unknown-flag", "help"]
    )
    def test_run_that_ends_while_parsing_arguments_writes_no_log(
        self, tmp_path: Path, args: list[str], status: int
    ) -> None:
        home = tmp_path / "home"
        home.mkdir()

        result = _run_script(*args, home=home)

        assert result.returncode == status, result.stderr
        assert not (home / _LOG_NAME).exists()

    def test_sourced_call_that_reports_an_error_writes_no_log(self, tmp_path: Path) -> None:
        home = tmp_path / "home"
        home.mkdir()

        run = _run_sourced(home, [["err", "something failed"]], cwd=tmp_path)

        assert "something failed" in run.stderr
        assert not (home / _LOG_NAME).exists()


class TestNextStepMessage:
    @pytest.mark.parametrize(
        ("mode", "refusal"),
        [
            ("primary", "unusable-backup-dir"),
            ("repair", "unusable-backup-dir"),
            ("primary", "existing-destination"),
            ("primary", "missing-parent"),
            ("repair", "missing-parent"),
            ("primary", "regular-file-parent"),
        ],
    )
    def test_refusal_before_the_first_change_says_nothing_changed(
        self, tmp_path: Path, mode: str, refusal: str
    ) -> None:
        home, old_repo, bin_dir = _installed_git_checkout(tmp_path)
        destination = home / "new-repo"
        flags = []
        if mode == "repair":
            old_repo.rename(destination)
            flags = ["--repair"]
        if refusal == "unusable-backup-dir":
            _plant_unusable_backup_dir(home, tmp_path, "regular file")
        elif refusal == "existing-destination":
            destination.mkdir()
        elif refusal == "regular-file-parent":
            (home / "regular-file").write_text("not a directory\n")
            destination = home / "regular-file" / "new-repo"
        else:
            destination = home / "missing-parent" / "new-repo"
        hooks_link_text = os.readlink(home / ".claude" / "hooks")

        result = _run_script(*flags, str(destination), home=home, bin_dir=bin_dir)

        _assert_run_ended(result, home, 1, "unchanged")
        if refusal.endswith("-parent"):
            assert "destination's parent directory" in result.stderr
        _assert_next_step_message(result.stderr, _NOTHING_CHANGED, str(home / _LOG_NAME))
        _assert_no_command_to_paste(result.stderr)
        assert os.readlink(home / ".claude" / "hooks") == hooks_link_text

    def test_failed_unstow_reports_not_moved(self, tmp_path: Path) -> None:
        home, old_repo, bin_dir = _installed_git_checkout(tmp_path)
        stow_spy_dir, _ = _stow_spy(tmp_path, fail_unstow=True)

        result = _run_script(str(home / "new-repo"), home=home, bin_dir=bin_dir, leading_path_dirs=[stow_spy_dir])

        _assert_run_ended(result, home, 2, "not-moved")
        _assert_next_step_message(result.stderr, f"still at {old_repo}", _RUN_SAME_COMMAND)
        _assert_no_command_to_paste(result.stderr)

    def test_failed_quarantine_reports_repair_incomplete(self, tmp_path: Path) -> None:
        home, old_repo, bin_dir = _installed_git_checkout(tmp_path)
        new_repo = home / "new-repo"
        old_repo.rename(new_repo)
        mv_shim = _write_shim(tmp_path / "mv-shim", "mv", "exit 1\n")

        result = _run_script("--repair", str(new_repo), home=home, bin_dir=bin_dir, leading_path_dirs=[mv_shim])

        _assert_run_ended(result, home, 1, "repair-incomplete")
        _assert_next_step_message(result.stderr, "This --repair run did not finish", _RUN_SAME_COMMAND)
        _assert_no_command_to_paste(result.stderr)

    @pytest.mark.parametrize(("mode", "state"), [("primary", "moved"), ("repair", "repair-incomplete")])
    def test_relink_failure_keeps_its_own_closing_text(self, tmp_path: Path, mode: str, state: str) -> None:
        scenario = _build_real_skills_dir_failure(tmp_path, mode)

        result = _run_script(*scenario.args, home=scenario.home, bin_dir=scenario.bin_dir)

        _assert_run_ended(result, scenario.home, 3, state)
        assert result.stderr.count(_NO_PRIMARY_RERUN_FRAGMENT) == 1
        assert _next_step_message(result.stderr) == ""

    @pytest.mark.parametrize("ending", ["relink-failure", "stow-status-3"])
    def test_printed_repair_command_is_not_logged_and_finishes_the_run(self, tmp_path: Path, ending: str) -> None:
        """A failed claude stow can exit 3, the status of a failed re-link, and still gets the next-step message."""
        if ending == "relink-failure":
            scenario = _build_real_skills_dir_failure(tmp_path, "primary", inside_home=False)
            home, bin_dir, destination = scenario.home, scenario.bin_dir, scenario.resolved_destination
            first_run = _run_script(*scenario.args, home=home, bin_dir=bin_dir)
            _assert_run_ended(first_run, home, 3, "moved")
            (home / ".claude" / "skills").rename(tmp_path / "skills-aside")
        else:
            home, _old_repo, bin_dir = _installed_git_checkout(tmp_path)
            _plant_installed_copy(home)
            destination = tmp_path / _AWKWARD_DESTINATION_NAME
            first_run = _run_script(
                "--allow-outside-home", str(destination),
                home=home, bin_dir=bin_dir, leading_path_dirs=[_stow_shim_after_unstow(tmp_path, "exit 3\n")],
            )
            _assert_run_ended(first_run, home, 3, "moved")
            _assert_next_step_message(first_run.stderr, f"now at {destination}", "run the --repair command below")

        printed_line = _last_nonempty_line(first_run.stderr)
        assert _words_bash_reads_from(printed_line) == [
            *_repair_command_prefix(home), "--allow-outside-home", str(destination.resolve())
        ]
        assert printed_line not in (home / _LOG_NAME).read_text()
        retry = _run_printed_retry_line(first_run.stderr, home, bin_dir)
        assert retry.returncode == 0, retry.stderr
        _assert_hooks_link_into(home, destination)

    def test_partial_copy_reports_unclear_and_repair_of_the_new_copy_finishes(self, tmp_path: Path) -> None:
        home, old_repo, bin_dir = _installed_git_checkout(tmp_path)
        new_repo = home / "new-repo"
        mv_shim = _write_shim(tmp_path / "mv-shim", "mv", 'cp -RP "$2" "$3"\nexit 1\n')

        result = _run_script(str(new_repo), home=home, bin_dir=bin_dir, leading_path_dirs=[mv_shim])

        _assert_run_ended(result, home, 1, "unclear")
        _assert_next_step_message(
            result.stderr, f"{old_repo}: exists", f"{new_repo}: exists", "diff -rq", _RUN_SAME_COMMAND, "--repair"
        )
        _assert_no_command_to_paste(result.stderr)

        old_repo.rename(tmp_path / "old-repo-aside")
        repair = _run_script("--repair", str(new_repo), home=home, bin_dir=bin_dir)

        assert repair.returncode == 0, repair.stderr
        _assert_hooks_link_into(home, new_repo)

    def test_checkout_at_neither_path_reports_unclear(self, tmp_path: Path) -> None:
        home, old_repo, bin_dir = _installed_git_checkout(tmp_path)
        new_repo = home / "new-repo"
        mv_shim = _write_shim(tmp_path / "mv-shim", "mv", f'"{shutil.which("mv")}" "$2" "$2.elsewhere"\nexit 1\n')

        result = _run_script(str(new_repo), home=home, bin_dir=bin_dir, leading_path_dirs=[mv_shim])

        assert result.returncode != 0, result.stderr
        assert _log_lines(home)[-1].endswith(" state=unclear")
        _assert_next_step_message(result.stderr, f"{old_repo}: missing", f"{new_repo}: missing", "Find the checkout")
        _assert_no_command_to_paste(result.stderr)

    def test_status_zero_without_the_closing_text_is_not_done(self, tmp_path: Path) -> None:
        """bash can run the EXIT trap with status 0 when a signal ends it."""
        home = tmp_path / "home"
        home.mkdir()

        run = _run_sourced(
            home, ["CLOSING_TEXT_PRINTED=false FIRST_CHANGE_STARTED=false", ["_run_end_state", "0"]], cwd=tmp_path
        )

        assert run.call_outputs[0].strip() == "unchanged"

    @pytest.mark.parametrize(
        ("sent_signal", "status"), list(zip(_TRAPPED_SIGNALS, (129, 130, 143), strict=True)), ids=["hup", "int", "term"]
    )
    def test_signal_after_the_move_reports_moved(
        self, tmp_path: Path, sent_signal: signal.Signals, status: int
    ) -> None:
        home, _old_repo, bin_dir = _installed_git_checkout(tmp_path)
        new_repo = home / "new-repo"
        blocked_marker = tmp_path / "stow-is-blocking"
        stow_shim = _stow_shim_after_unstow(
            tmp_path, f': > "{blocked_marker}"\nexec sleep {_SUBPROCESS_TIMEOUT_SECONDS}\n'
        )

        def restore_default_signal_actions() -> None:
            # An ignored signal stays ignored across exec, and bash cannot trap one.
            for trapped in _TRAPPED_SIGNALS:
                signal.signal(trapped, signal.SIG_DFL)

        run = subprocess.Popen(
            [str(_SCRIPT), str(new_repo)],
            env=_script_run_env(home, bin_dir=bin_dir, leading_path_dirs=[stow_shim]),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            # Its own process group, so a signal sent to the group never reaches the test runner.
            start_new_session=True, preexec_fn=restore_default_signal_actions,
        )
        try:
            deadline = time.monotonic() + _SUBPROCESS_TIMEOUT_SECONDS
            while not blocked_marker.exists():
                assert run.poll() is None, "the run ended before stow blocked"
                assert time.monotonic() < deadline, "stow never blocked"
                time.sleep(0.01)
            os.killpg(run.pid, sent_signal)
            _stdout, stderr = run.communicate(timeout=_SUBPROCESS_TIMEOUT_SECONDS)
        finally:
            if run.poll() is None:
                os.killpg(run.pid, signal.SIGKILL)
                run.communicate()

        assert run.returncode == status, stderr
        assert _words_bash_reads_from(_log_lines(home)[0])[2] == f"pid={run.pid}"
        assert _log_lines(home)[-1].endswith(f" exit={status} state=moved")
        _assert_next_step_message(stderr, "run the --repair command below")
        _assert_ends_with_repair_command(stderr, home)


class TestSessionCheck:
    def test_running_sessions_refuse_before_any_change(self, tmp_path: Path) -> None:
        home, old_repo, bin_dir = _installed_git_checkout(tmp_path)
        new_repo = home / "new-repo"
        two_sessions = "printf '4242\\n4243\\n'\n"
        hooks_link_text = os.readlink(home / ".claude" / "hooks")

        result = _run_script(str(new_repo), home=home, bin_dir=bin_dir, pgrep_body=two_sessions)

        _assert_run_ended(result, home, 1, "unchanged")
        _assert_next_step_message(result.stderr, _NOTHING_CHANGED)
        _assert_no_reserved_phrase(result.stderr)
        assert "pid 4242,4243" in result.stderr
        assert "Quit those sessions, then run the same command again" in result.stderr
        assert [line for line in result.stderr.splitlines() if line.startswith("ps ")] == [
            f"{_PS_LINE_PREFIX}4242,4243"
        ]
        assert old_repo.is_dir()
        assert not new_repo.exists()
        assert os.readlink(home / ".claude" / "hooks") == hooks_link_text

        repair = _run_script(
            "--repair", "--allow-outside-home", str(old_repo), home=home, bin_dir=bin_dir, pgrep_body=two_sessions
        )

        assert repair.returncode == 0, repair.stderr

    @pytest.mark.parametrize("pgrep", ["absent", "fails"])
    def test_sessions_that_cannot_be_checked_warn_and_the_checkout_relocates(
        self, tmp_path: Path, pgrep: str
    ) -> None:
        # Not a git checkout: the basic-tools PATH has no git to repair linked worktrees with.
        home = tmp_path / "home"
        old_repo = _make_repo(tmp_path, "old-repo")
        _stow(old_repo, home)
        bin_dir, _, _ = _claude_shim(tmp_path)
        new_repo = home / "new-repo"

        if pgrep == "absent":
            # The claude shim needs python3, which this PATH lacks, so the run goes without one.
            result = _run_script(
                str(new_repo), home=home, pgrep_body=None, base_path=str(_make_basic_tools_dir(tmp_path))
            )
        else:
            result = _run_script(str(new_repo), home=home, bin_dir=bin_dir, pgrep_body="exit 2\n")

        _assert_run_ended(result, home, 0, "done")
        assert new_repo.is_dir()
        warnings = [line for line in result.stderr.splitlines() if _SESSION_CHECK_WARNING in line]
        assert len(warnings) == 1
        _assert_no_reserved_phrase(warnings[0])

    @pytest.mark.parametrize(("system", "ancestor_flags"), [("Darwin", ["-a"]), ("Linux", [])])
    def test_query_adds_the_ancestor_flag_everywhere_but_linux(
        self, tmp_path: Path, system: str, ancestor_flags: list[str]
    ) -> None:
        home, _old_repo, bin_dir = _installed_git_checkout(tmp_path)
        uname_shim = _write_shim(tmp_path / "uname-shim", "uname", f"echo {system}\n")
        pgrep_args = tmp_path / "pgrep-args"

        result = _run_script(
            str(home / "new-repo"), home=home, bin_dir=bin_dir, leading_path_dirs=[uname_shim],
            pgrep_body=f'printf \'%s\\n\' "$@" > "{pgrep_args}"\nexit 1\n',
        )

        assert result.returncode == 0, result.stderr
        assert pgrep_args.read_text().splitlines() == [*ancestor_flags, "-u", str(os.geteuid()), "-x", "claude"]

    def test_real_pgrep_names_a_claude_process_that_launched_the_run(self, tmp_path: Path) -> None:
        """The session that starts a run is its ancestor, which pgrep has to list on every system."""
        home, _old_repo, bin_dir = _installed_git_checkout(tmp_path)
        claude_named_bash = tmp_path / "host" / "claude"
        claude_named_bash.parent.mkdir()
        shutil.copy2(shutil.which("bash"), claude_named_bash)

        run = subprocess.Popen(
            # The trailing exit keeps this bash from exec'ing the script in its own place.
            [str(claude_named_bash), "-c", '"$@"; exit $?', "bash", str(_SCRIPT), str(home / "new-repo")],
            env=_script_run_env(home, bin_dir=bin_dir, pgrep_body=None),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            start_new_session=True,
        )
        try:
            _stdout, stderr = run.communicate(timeout=_SUBPROCESS_TIMEOUT_SECONDS)
        finally:
            if run.poll() is None:
                os.killpg(run.pid, signal.SIGKILL)
                run.communicate()

        assert run.returncode == 1, stderr
        ps_lines = [line for line in stderr.splitlines() if line.startswith(_PS_LINE_PREFIX)]
        assert len(ps_lines) == 1
        assert str(run.pid) in ps_lines[0].removeprefix(_PS_LINE_PREFIX).split(",")
