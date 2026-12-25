"""select-tests.py past MAX_SELECTED_TEST_FILES: which selected files still run, and what the run prints.
test_select_tests.py covers the rest of the selection.
"""
from __future__ import annotations

import pytest
from pytest import ExitCode

from ._select_tests_helpers import (
    _CEILING,
    _CHECKS,
    _LEFT_TO_CI_PREFIX,
    _SIZE_CHECK,
    _SOURCE,
    _SOURCE_TEST,
    _case_test_files,
    _mod,
    _patch_timing_scan,
    _select,
    _stub_main,
)

_HELPER = "claude/.claude/scripts/tests/_base_helpers.py"
_HELPER_IMPORT = "from ._base_helpers import build\n"
# Sorts after every case test file, so name order alone would cut it.
_LAST_BY_NAME = "claude/.claude/scripts/tests/test_zz_last.py"


class TestSelectionAtTheCeiling:
    def test_a_selection_at_the_ceiling_runs_every_selected_file(self, tmp_path):
        test_files = _case_test_files(_CEILING)

        # The changed check file is selected too, and does not count toward the ceiling.
        result = _select(tmp_path, dict.fromkeys([*test_files, _SIZE_CHECK], ""), [*test_files, _SIZE_CHECK])

        assert result.reason == "selected"
        assert result.target_paths == tuple(sorted([*test_files, *_CHECKS]))
        assert result.left_to_ci == ()


class TestSelectionOverTheCeiling:
    def test_more_edited_tests_than_the_ceiling_run_exactly_the_ceiling(self, tmp_path):
        test_files = _case_test_files(_CEILING + 3)

        result = _select(tmp_path, dict.fromkeys([*test_files, _SIZE_CHECK], ""), [*test_files, _SIZE_CHECK])

        assert result.reason == "over-ceiling"
        assert result.target_paths == tuple(sorted([*test_files[:_CEILING], *_CHECKS]))
        assert result.selected_file_count == _CEILING + 3
        assert result.left_to_ci == tuple(test_files[_CEILING:])

    def test_an_edited_test_runs_ahead_of_narrower_tests_nobody_edited(self, tmp_path):
        """The edited module has importers of its own, so its selection is wider than the helper's."""
        test_files = _case_test_files(2 * _CEILING)
        helper_importers, edited_importers = test_files[:_CEILING], test_files[_CEILING:]
        files = {
            _HELPER: "",
            _LAST_BY_NAME: "",
            **dict.fromkeys(helper_importers, _HELPER_IMPORT),
            **dict.fromkeys(edited_importers, "from .test_zz_last import build\n"),
        }

        result = _select(tmp_path, files, [_HELPER, _LAST_BY_NAME])

        assert result.target_paths == tuple(sorted([_LAST_BY_NAME, *helper_importers[:_CEILING - 1], *_CHECKS]))
        assert result.left_to_ci == (_HELPER, _LAST_BY_NAME)

    def test_the_widest_selection_is_cut_first_and_its_path_is_left_to_ci(self, tmp_path):
        """The helper's selection overlaps the run without being contained in it."""
        importers = _case_test_files(_CEILING)
        files = {_HELPER: "", _SOURCE: "", _SOURCE_TEST: "", **dict.fromkeys(importers, _HELPER_IMPORT)}

        result = _select(tmp_path, files, [_HELPER, _SOURCE])

        assert result.target_paths == tuple(sorted([_SOURCE_TEST, *importers[:_CEILING - 1], *_CHECKS]))
        assert result.selected_file_count == _CEILING + 1
        assert result.left_to_ci == (_HELPER,)

    @pytest.mark.parametrize("narrow_path_first", [False, True], ids=["wide-path-first", "narrow-path-first"])
    def test_a_test_two_paths_select_ranks_by_the_narrower_of_them(self, tmp_path, narrow_path_first):
        importers = _case_test_files(_CEILING)
        narrow_helper = "claude/.claude/scripts/tests/_narrow_helpers.py"
        changed = [narrow_helper, _HELPER] if narrow_path_first else [_HELPER, narrow_helper]
        files = {
            _HELPER: "",
            narrow_helper: "",
            _LAST_BY_NAME: "from ._base_helpers import build\nfrom ._narrow_helpers import build_one\n",
            **dict.fromkeys(importers, _HELPER_IMPORT),
        }

        result = _select(tmp_path, files, changed)

        assert result.target_paths == tuple(sorted([_LAST_BY_NAME, *importers[:_CEILING - 1], *_CHECKS]))
        assert result.left_to_ci == (_HELPER,)


class TestMainOverTheCeiling:
    def test_the_run_says_what_it_leaves_before_pytest_and_ends_with_what_ran(self, monkeypatch, tmp_path, capsys):
        test_files = _case_test_files(_CEILING + 3)
        argvs = _stub_main(monkeypatch, tmp_path, changed=test_files, files=dict.fromkeys(test_files, ""))
        _patch_timing_scan(monkeypatch, marked_files=())
        stderr_before_pytest = []

        def fake_run_pytest(pytest_argv, *, cwd, env):
            argvs.append(pytest_argv)
            stderr_before_pytest.append(capsys.readouterr().err)
            return ExitCode.OK

        monkeypatch.setattr(_mod, "run_pytest", fake_run_pytest)

        exit_code = _mod.main([])

        assert exit_code == ExitCode.OK
        assert argvs == [sorted([*test_files[:_CEILING], *_CHECKS])]
        assert (
            f"select-tests: {_CEILING + 3} test files selected, over the ceiling of {_CEILING}; "
            f"running {_CEILING} and leaving 3 to CI\n"
        ) in stderr_before_pytest[0]
        assert f"{_LEFT_TO_CI_PREFIX}{', '.join(test_files[_CEILING:])}\n" in stderr_before_pytest[0]
        assert capsys.readouterr().err.splitlines()[-1] == (
            f"select-tests: ran {_CEILING} of {_CEILING + 3} selected test files; 3 left to CI"
        )

    def test_a_failing_over_ceiling_run_exits_with_pytests_code(self, monkeypatch, tmp_path):
        test_files = _case_test_files(_CEILING + 1)
        _stub_main(
            monkeypatch, tmp_path, changed=test_files, files=dict.fromkeys(test_files, ""),
            results=[ExitCode.TESTS_FAILED],
        )
        _patch_timing_scan(monkeypatch, marked_files=())

        assert _mod.main([]) == ExitCode.TESTS_FAILED

    def test_a_run_within_the_ceiling_prints_no_ceiling_lines(self, monkeypatch, tmp_path, capsys):
        _stub_main(monkeypatch, tmp_path)

        _mod.main([])

        stderr = capsys.readouterr().err
        assert "over the ceiling" not in stderr
        assert "selected test files" not in stderr
