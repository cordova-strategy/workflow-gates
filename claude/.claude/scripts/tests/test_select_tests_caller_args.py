"""select-tests.py's handling of the caller's pytest arguments: what it refuses or drops, what it passes through, and
what runs when the arguments name files and nothing is selected.
"""
from __future__ import annotations

import pytest
from pytest import ExitCode

from ._select_tests_helpers import (
    _CEILING,
    _CHECKS,
    _EMPTY_DIFF_MESSAGE,
    _SIZE_CHECK,
    _SOURCE,
    _SOURCE_TARGETS,
    _SOURCE_TEST,
    _UNAVAILABLE_EXIT_STATUS,
    _case_test_files,
    _mod,
    _patch_timing_scan,
    _raise_git_unavailable,
    _stub_main,
)
from ._tree_helpers import _write_tree


class TestRefusedArguments:
    @pytest.mark.parametrize(
        "passthrough",
        [
            pytest.param(["."], id="repo-root"),
            pytest.param([""], id="empty-argument-reads-as-the-invocation-directory"),
            pytest.param(["claude/.claude/"], id="directory"),
            pytest.param(["claude/.claude/scripts/tests::x"], id="directory-with-a-node-id"),
            pytest.param(["claude/.claude[x]"], id="directory-with-a-parameter-suffix"),
            pytest.param([".."], id="parent-of-the-repo-root"),
            pytest.param(["--", "claude/.claude"], id="after-a-bare-double-dash"),
            pytest.param(["-k", "x", "--", "claude/.claude"], id="after-a-double-dash-and-an-option"),
        ],
    )
    def test_a_directory_argument_is_refused_without_running_pytest(
        self, monkeypatch, tmp_path, capsys, passthrough,
    ):
        argvs = _stub_main(monkeypatch, tmp_path)

        exit_code = _mod.main(passthrough)

        assert exit_code == ExitCode.USAGE_ERROR
        assert argvs == []
        assert "names a directory" in capsys.readouterr().err

    @pytest.mark.parametrize("spelling", ["outside-directory", "symlink-into-the-tree"])
    def test_a_directory_outside_the_repo_root_is_refused(self, monkeypatch, tmp_path, capsys, spelling):
        repo_root = tmp_path / "repo"
        repo_root.mkdir()
        argvs = _stub_main(monkeypatch, repo_root)
        directory = tmp_path / spelling
        if spelling == "symlink-into-the-tree":
            directory.symlink_to(repo_root / "claude", target_is_directory=True)
        else:
            directory.mkdir()

        exit_code = _mod.main([str(directory)])

        assert exit_code == ExitCode.USAGE_ERROR
        assert argvs == []
        assert "names a directory" in capsys.readouterr().err

    @pytest.mark.parametrize("changed", [(_SOURCE,), ()], ids=["diff", "empty-diff"])
    @pytest.mark.parametrize("node_id", ["", "::test_a"], ids=["path", "node-id"])
    def test_a_python_path_that_names_no_file_is_refused(self, monkeypatch, tmp_path, capsys, changed, node_id):
        argvs = _stub_main(monkeypatch, tmp_path, changed=changed)
        _patch_timing_scan(monkeypatch, marked_files=())

        exit_code = _mod.main([f"claude/.claude/scripts/tests/test_absent.py{node_id}"])

        assert exit_code == ExitCode.USAGE_ERROR
        assert argvs == []
        assert "'claude/.claude/scripts/tests/test_absent.py' names no file" in capsys.readouterr().err

    def test_more_named_files_than_the_ceiling_are_refused(self, monkeypatch, tmp_path, capsys):
        named = _case_test_files(_CEILING + 1)
        argvs = _stub_main(monkeypatch, tmp_path)
        _write_tree(tmp_path, dict.fromkeys(named, ""))

        exit_code = _mod.main(named)

        assert exit_code == ExitCode.USAGE_ERROR
        assert argvs == []
        assert f"select-tests: {_CEILING + 1} files named, over the ceiling of {_CEILING}" in capsys.readouterr().err

    def test_named_files_at_the_ceiling_are_passed_through_and_repeats_count_once(self, monkeypatch, tmp_path):
        named = _case_test_files(_CEILING)
        passthrough = [*named, f"{named[0]}::test_a", f"{named[0]}::test_b"]
        argvs = _stub_main(monkeypatch, tmp_path)
        _write_tree(tmp_path, dict.fromkeys(named, ""))
        _patch_timing_scan(monkeypatch, marked_files=())

        exit_code = _mod.main(passthrough)

        assert exit_code == ExitCode.OK
        assert argvs == [[*_SOURCE_TARGETS, *passthrough]]


class TestPassedThroughArguments:
    @pytest.mark.parametrize(
        "passthrough",
        [
            pytest.param(["-k", "claude"], id="option-value"),
            pytest.param(["--deselect", f"{_SOURCE_TEST}::test_a"], id="deselect-in-a-selected-file"),
            pytest.param(["--ignore=claude/.claude/scripts"], id="joined-option"),
            pytest.param(["--ignore", "claude/.claude/scripts"], id="ignore"),
            pytest.param(["--ignore-glob", "claude"], id="ignore-glob"),
            pytest.param(["--rootdir", "."], id="rootdir"),
            pytest.param(["--confcutdir", "claude"], id="confcutdir"),
            pytest.param(["--basetemp", "claude"], id="basetemp"),
            pytest.param(["@claude"], id="argument-file-token"),
        ],
    )
    def test_arguments_that_add_no_directory_target_are_passed_through(self, monkeypatch, tmp_path, passthrough):
        argvs = _stub_main(monkeypatch, tmp_path)
        _patch_timing_scan(monkeypatch, marked_files=())

        exit_code = _mod.main(passthrough)

        assert exit_code == ExitCode.OK
        assert argvs == [[*_SOURCE_TARGETS, *passthrough]]


class TestArgumentsInASelectedFile:
    @pytest.mark.parametrize(
        ("passthrough", "remaining", "dropped"),
        [
            pytest.param([f"{_SOURCE_TEST}::test_a"], [], f"{_SOURCE_TEST}::test_a", id="test-node-id"),
            pytest.param([_SOURCE_TEST], [], _SOURCE_TEST, id="bare-repeat"),
            pytest.param(
                ["-k", "x", f"{_SOURCE_TEST}::test_a[y]"], ["-k", "x"], f"{_SOURCE_TEST}::test_a[y]",
                id="parameterized-node-id-after-an-option",
            ),
            pytest.param(["--", _SOURCE_TEST], [], _SOURCE_TEST, id="file-after-a-bare-double-dash"),
            pytest.param(
                ["--", _SOURCE_TEST, "notes.txt"], ["--", "notes.txt"], _SOURCE_TEST,
                id="file-and-another-argument-after-a-bare-double-dash",
            ),
        ],
    )
    def test_the_argument_is_dropped_and_stderr_says_the_whole_file_runs(
        self, monkeypatch, tmp_path, capsys, passthrough, remaining, dropped,
    ):
        argvs = _stub_main(monkeypatch, tmp_path)
        _patch_timing_scan(monkeypatch, marked_files=())

        exit_code = _mod.main(passthrough)

        assert exit_code == ExitCode.OK
        assert argvs == [[*_SOURCE_TARGETS, *remaining]]
        assert (
            f"select-tests: dropping {dropped!r}, since its file is selected and the whole file runs"
            in capsys.readouterr().err
        )

    @pytest.mark.parametrize(
        "passthrough",
        [
            pytest.param([f"{_SOURCE_TEST}::test_one"], id="test-node-id"),
            pytest.param(["--", _SOURCE_TEST], id="file-after-a-bare-double-dash"),
        ],
    )
    def test_real_pytest_collects_every_test_of_the_selected_file(self, monkeypatch, tmp_path, capfd, passthrough):
        run_real_pytest = _mod.run_pytest
        _stub_main(
            monkeypatch,
            tmp_path,
            files={
                _SOURCE: "",
                _SOURCE_TEST: "def test_one():\n    pass\n\n\ndef test_two():\n    pass\n",
                **dict.fromkeys(_CHECKS, ""),
            },
        )
        monkeypatch.setattr(_mod, "run_pytest", run_real_pytest)
        monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
        _patch_timing_scan(monkeypatch, marked_files=())

        exit_code = _mod.main(["--collect-only", "-q", *passthrough])

        assert exit_code == ExitCode.OK
        collected = capfd.readouterr().out.splitlines()
        assert f"{_SOURCE_TEST}::test_one" in collected
        assert f"{_SOURCE_TEST}::test_two" in collected


class TestEmptyDiffWithNamedFiles:
    @pytest.mark.parametrize(
        "passthrough",
        [
            pytest.param([_SOURCE_TEST], id="test-file"),
            pytest.param(["-k", "foo", f"{_SOURCE_TEST}::test_a"], id="node-id-after-an-option"),
            pytest.param(["--", _SOURCE_TEST], id="after-a-bare-double-dash"),
        ],
    )
    def test_the_named_files_run(self, monkeypatch, tmp_path, passthrough):
        argvs = _stub_main(monkeypatch, tmp_path, changed=())
        _patch_timing_scan(monkeypatch, marked_files=())

        exit_code = _mod.main(passthrough)

        assert exit_code == ExitCode.OK
        assert argvs == [passthrough]

    @pytest.mark.parametrize(
        "passthrough",
        [
            pytest.param(["--log-file", _SOURCE_TEST], id="value-of-a-path-option"),
            pytest.param(["--unlisted-option", "notes.txt"], id="value-of-an-unlisted-option"),
            pytest.param(["@args.txt"], id="argument-file"),
        ],
    )
    def test_pytest_is_not_called_when_no_argument_surely_names_a_python_file(
        self, monkeypatch, tmp_path, capsys, passthrough,
    ):
        """pytest with no path argument collects the whole repo."""
        argvs = _stub_main(monkeypatch, tmp_path, changed=())
        _write_tree(tmp_path, {"notes.txt": "", "args.txt": ""})

        exit_code = _mod.main(passthrough)

        assert exit_code == ExitCode.OK
        assert argvs == []
        assert _EMPTY_DIFF_MESSAGE in capsys.readouterr().err


class TestGitUnavailableWithNamedFiles:
    @pytest.mark.parametrize(
        ("pytest_exit_code", "expected_exit_code"),
        [
            pytest.param(ExitCode.OK, _UNAVAILABLE_EXIT_STATUS, id="passing-run"),
            pytest.param(ExitCode.TESTS_FAILED, 1, id="failing-run"),
        ],
    )
    def test_the_checks_and_named_files_run_and_the_exit_is_non_zero(
        self, monkeypatch, tmp_path, capsys, pytest_exit_code, expected_exit_code,
    ):
        argvs = _stub_main(monkeypatch, tmp_path, results=[pytest_exit_code])
        monkeypatch.setattr(_mod, "compute_changed_paths", _raise_git_unavailable)
        _patch_timing_scan(monkeypatch, marked_files=())

        exit_code = _mod.main([_SOURCE_TEST])

        assert exit_code == expected_exit_code
        assert argvs == [[*_CHECKS, _SOURCE_TEST]]
        assert capsys.readouterr().err.splitlines()[-1] == (
            "select-tests: the selection could not be computed, so no test was selected for your changes; "
            f"exiting {expected_exit_code}"
        )

    def test_a_node_id_in_a_repository_check_is_dropped(self, monkeypatch, tmp_path):
        argvs = _stub_main(monkeypatch, tmp_path)
        _write_tree(tmp_path, {_SIZE_CHECK: ""})
        monkeypatch.setattr(_mod, "compute_changed_paths", _raise_git_unavailable)
        _patch_timing_scan(monkeypatch, marked_files=())

        _mod.main([f"{_SIZE_CHECK}::test_a"])

        assert argvs == [[*_CHECKS]]


class TestWorkerBoundForNamedFiles:
    def test_named_files_add_to_the_file_count_that_bounds_the_workers(self, monkeypatch, tmp_path, capsys):
        named = _case_test_files(2)
        _stub_main(monkeypatch, tmp_path)
        _write_tree(tmp_path, dict.fromkeys(named, ""))
        monkeypatch.setattr(_mod.os, "getloadavg", lambda: (0.0, 0.0, 0.0))

        # Three selected targets, two more named files and one repeat of a target, under a CPU budget of 8.
        _mod.main([*named, _SOURCE_TEST])

        assert f"select-tests: {_mod.XDIST_WORKER_ENV_VAR}=5 " in capsys.readouterr().err
