"""Tests for select-tests.py. test_named_tests.py covers the _named_tests.py lookup behind its selection.
test_select_tests_ceiling.py covers the selection ceiling, test_select_tests_caller_args.py the caller's arguments,
and test_select_tests_selection_log.py the selection log.

compute_changed_paths and list_repo_files are tested against throwaway git repos (via conftest's
_init_repo/_commit/_make_repo_with_remote), since the real git plumbing can't be faked without losing
the thing under test. main() runs with git and pytest replaced, so no test here starts a pytest run.
"""
from __future__ import annotations

import importlib.util
import os
import shlex
import signal
import subprocess
import sys
from pathlib import Path

import pytest
from _timing_split import (
    PARALLEL_PASS,
    SATURATES_CPU_MARKER,
    SERIAL_PASS,
    PytestPass,
    TimingMarkScan,
    plan_passes,
)
from helpers import ci_test_slice_job
from pytest import ExitCode

from ._select_tests_helpers import (
    _CHECKS,
    _EMPTY_DIFF_MESSAGE,
    _LEFT_TO_CI_PREFIX,
    _MARKED_FILE_STUB,
    _SOURCE,
    _SOURCE_TARGETS,
    _SOURCE_TEST,
    _UNAVAILABLE_EXIT_STATUS,
    _mod,
    _patch_timing_scan,
    _raise_git_unavailable,
    _select,
    _stub_main,
    _worker_sizing_line,
)
from ._tree_helpers import _write_tree
from .conftest import _commit, _init_repo, _make_repo_with_remote

# Anchors the real-tree tests to this checkout's root through the module's own repo-root resolution.
_REPO_ROOT = _mod.resolve_repo_root(cwd=Path(__file__).parent)


class TestSelectPytestTargets:
    def test_named_tests_run_alongside_the_two_checks(self, tmp_path):
        result = _select(tmp_path, {_SOURCE: "", _SOURCE_TEST: ""}, [_SOURCE])

        assert list(result.target_paths) == _SOURCE_TARGETS
        assert result.reason == "selected"
        assert result.selected_file_count == 1
        assert result.left_to_ci == ()

    def test_empty_diff_selects_nothing(self, tmp_path):
        result = _select(tmp_path, {_SOURCE: ""}, [])

        assert result.target_paths == ()
        assert result.reason == "empty-diff"

    @pytest.mark.parametrize(
        "changed",
        ["pyproject.toml", "claude/.claude/tests/helpers.py", "claude/.claude/scripts/tests/conftest.py", "LICENSE"],
    )
    def test_a_path_with_no_matching_test_runs_only_the_checks_and_is_left_to_ci(self, tmp_path, changed):
        files = {changed: "", "claude/.claude/scripts/tests/test_user.py": "from helpers import REPO_ROOT\n"}

        result = _select(tmp_path, files, [changed])

        assert result.target_paths == _CHECKS
        assert result.left_to_ci == (changed,)

    def test_left_to_ci_names_only_the_paths_with_no_local_test(self, tmp_path):
        result = _select(tmp_path, {_SOURCE: "", _SOURCE_TEST: "", "pyproject.toml": ""}, [_SOURCE, "pyproject.toml"])

        assert result.left_to_ci == ("pyproject.toml",)

    def test_a_test_file_outside_the_ci_roots_is_not_selected(self, tmp_path):
        changed = "tools/tests/test_local_only.py"

        result = _select(tmp_path, {changed: ""}, [changed])

        assert result.target_paths == _CHECKS
        assert result.left_to_ci == (changed,)


class TestRepositoryChecks:
    def test_both_checks_exist_under_a_ci_root(self):
        assert set(_mod.REPOSITORY_CHECKS) == set(_CHECKS)
        for check in _CHECKS:
            assert (_REPO_ROOT / check).is_file()
            assert check.startswith(_mod.FULL_SUITE_TARGETS)


_CI_PYTEST_COMMAND = ("pytest",)
_CI_LINT_COMMAND = ("ruff", "check")
_CI_PYTEST_STEP_COUNT = 2


def _leading_positional_roots(run_command: str, command_words: tuple[str, ...]) -> frozenset[str]:
    """The `rstrip("/")` roots between `command_words` and the first
    option-looking token of a shell command line."""
    tokens = shlex.split(run_command)
    assert tuple(tokens[:len(command_words)]) == command_words, run_command
    roots: list[str] = []
    for token in tokens[len(command_words):]:
        if token.startswith("-"):
            break
        roots.append(token.rstrip("/"))
    return frozenset(roots)


def _steps_running(steps: list[dict], command_words: tuple[str, ...]) -> list[dict]:
    return [step for step in steps if tuple(step.get("run", "").split()[:len(command_words)]) == command_words]


def _ci_step_roots(steps: list[dict]) -> list[tuple[str, frozenset[str]]]:
    """A (step name, positional roots) pair for every pytest step plus the
    lint step. Each is found by its command (`pytest`, `ruff check`), not by
    its step name, so a rename cannot hide a step from the parity check."""
    pytest_steps = _steps_running(steps, _CI_PYTEST_COMMAND)
    assert len(pytest_steps) == _CI_PYTEST_STEP_COUNT, (
        f"expected {_CI_PYTEST_STEP_COUNT} pytest steps in tests.yml's test-slice job, "
        f"found {[step.get('name') for step in pytest_steps]}"
    )
    lint_steps = _steps_running(steps, _CI_LINT_COMMAND)
    assert len(lint_steps) == 1, (
        f"expected exactly one `{' '.join(_CI_LINT_COMMAND)}` step in tests.yml's test-slice job, "
        f"found {[step.get('name') for step in lint_steps]}"
    )
    (lint_step,) = lint_steps
    return [
        (
            step.get("name", step["run"]),
            _leading_positional_roots(step["run"], _CI_LINT_COMMAND if step is lint_step else _CI_PYTEST_COMMAND),
        )
        for step in [*pytest_steps, lint_step]
    ]


def _steps_whose_roots_differ_from(
    steps: list[dict], expected_roots: frozenset[str],
) -> list[tuple[str, frozenset[str]]]:
    return [(name, roots) for name, roots in _ci_step_roots(steps) if roots != expected_roots]


class TestCiRoots:
    def test_full_suite_targets_equal_the_roots_of_every_ci_pytest_and_lint_step(self):
        steps = ci_test_slice_job()["steps"]
        expected_roots = frozenset(root.rstrip("/") for root in _mod.FULL_SUITE_TARGETS)
        assert _steps_whose_roots_differ_from(steps, expected_roots) == []

    def test_a_ci_step_missing_a_root_is_reported_by_name(self):
        steps = [
            {"name": "Run tests (parallel)", "run": 'pytest a/ b/ -v -m "not timing"'},
            {"name": "Run tests (timing, serial)", "run": "pytest a/ -v -m timing -n0"},
            {"name": "Lint", "run": "ruff check a/ b/"},
        ]
        differing = _steps_whose_roots_differ_from(steps, frozenset({"a", "b"}))
        assert differing == [("Run tests (timing, serial)", frozenset({"a"}))]

    def test_a_renamed_lint_step_is_still_found_by_its_command(self):
        steps = [
            {"name": "Run tests (parallel)", "run": "pytest a/ -v"},
            {"name": "Run tests (timing, serial)", "run": "pytest a/ -v -n0"},
            {"name": "Static analysis", "run": "ruff check a/ b/"},
        ]
        differing = _steps_whose_roots_differ_from(steps, frozenset({"a"}))
        assert differing == [("Static analysis", frozenset({"a", "b"}))]

    @pytest.mark.parametrize(
        "steps",
        [
            pytest.param(
                [{"name": "Run tests (parallel)", "run": "pytest a/ -v"}, {"name": "Lint", "run": "ruff check a/"}],
                id="one-pytest-step",
            ),
            pytest.param(
                [
                    {"name": "Run tests (parallel)", "run": "pytest a/ -v"},
                    {"name": "Run tests (timing, serial)", "run": "pytest a/ -v -n0"},
                    {"name": "Format", "run": "ruff format a/"},
                ],
                id="no-lint-step",
            ),
            pytest.param(
                [
                    {"name": "Run tests (parallel)", "run": "pytest a/ -v"},
                    {"name": "Run tests (timing, serial)", "run": "pytest a/ -v -n0"},
                    {"name": "Lint", "run": "ruff check a/"},
                    {"name": "Lint again", "run": "ruff check b/"},
                ],
                id="two-lint-steps",
            ),
        ],
    )
    def test_ci_roots_extraction_rejects_an_unexpected_workflow_shape(self, steps):
        with pytest.raises(AssertionError):
            _ci_step_roots(steps)

    def test_leading_positional_roots_rejects_a_command_with_a_different_prefix(self):
        with pytest.raises(AssertionError):
            _leading_positional_roots("ruff format a/", _CI_LINT_COMMAND)


class TestRunPytest:
    def test_invokes_resolved_pytest_executable_with_constructed_argv(self, tmp_path, monkeypatch):
        """No .venv-shaped sibling next to sys.executable in this fixture,
        so the fallback bare "pytest" name is what should reach the stubbed
        run() -- the real pytest subprocess is never shelled out to."""
        recorded = {}

        def fake_run(cmd, *, cwd, check, env):
            recorded["cmd"] = cmd
            recorded["cwd"] = cwd
            recorded["check"] = check
            recorded["env"] = env
            return _FakeCompletedProcess(returncode=7)

        monkeypatch.setattr(sys, "executable", str(tmp_path / "python3"))
        exit_code = _mod.run_pytest(["claude/.claude/hooks/tests"], cwd=tmp_path, run=fake_run)

        assert exit_code == 7
        assert recorded["cmd"] == ["pytest", "claude/.claude/hooks/tests"]
        assert recorded["cwd"] == tmp_path
        assert recorded["check"] is False
        assert recorded["env"] is None

    def test_forwards_the_env_kwarg_to_run(self, tmp_path, monkeypatch):
        """The env dict pytest_subprocess_env builds must reach the actual
        pytest subprocess, not just get computed and discarded."""
        recorded = {}

        def fake_run(cmd, *, cwd, check, env):
            recorded["env"] = env
            return _FakeCompletedProcess()

        monkeypatch.setattr(sys, "executable", str(tmp_path / "python3"))
        fake_env = {"PATH": "/usr/bin", _mod.XDIST_WORKER_ENV_VAR: "4"}

        _mod.run_pytest([], cwd=tmp_path, run=fake_run, env=fake_env)

        assert recorded["env"] == fake_env

    def test_resolves_pytest_from_the_sys_executable_sibling_when_present(self, tmp_path, monkeypatch):
        venv_bin = tmp_path / "venv_bin"
        venv_bin.mkdir()
        fake_python = venv_bin / "python3"
        fake_python.write_text("")
        fake_pytest = venv_bin / "pytest"
        fake_pytest.write_text("")
        monkeypatch.setattr(sys, "executable", str(fake_python))

        recorded = {}

        def fake_run(cmd, *, cwd, check, env):
            recorded["cmd"] = cmd
            return _FakeCompletedProcess()

        _mod.run_pytest([], cwd=tmp_path, run=fake_run)

        assert recorded["cmd"][0] == str(fake_pytest)


class TestCpuBudget:
    def test_psutil_is_not_importable(self):
        """Checks psutil importability directly, matching xdist's own `try:
        import psutil` check (xdist/plugin.py:26-53) rather than
        requirements-dev.txt's manifest text, as a tripwire against a
        transitive psutil dependency silently diverging `_cpu_budget()` from
        `-n auto`'s actual behavior."""
        assert importlib.util.find_spec("psutil") is None, (
            "psutil is importable in this environment -- _cpu_budget() mirrors "
            "xdist's non-psutil `-n auto` provider chain (sched_getaffinity / "
            "cpu_count), so its computed budget now diverges from what "
            "`-n auto` would actually pick"
        )

    def test_returns_a_positive_int(self):
        assert _mod._cpu_budget() >= 1

    def test_falls_back_to_cpu_count_when_sched_getaffinity_is_unavailable(self, monkeypatch):
        """Forces the ImportError branch (e.g. macOS, where sched_getaffinity
        doesn't exist) by deleting os.sched_getaffinity itself."""
        monkeypatch.delattr(os, "sched_getaffinity", raising=False)
        monkeypatch.setattr(os, "cpu_count", lambda: 4)

        assert _mod._cpu_budget() == 4

    def test_zero_affinity_result_floors_at_one(self, monkeypatch):
        """Forces the `n if n else 1` guard by returning an empty affinity set."""
        monkeypatch.setattr(os, "sched_getaffinity", lambda pid: set(), raising=False)

        assert _mod._cpu_budget() == 1

    def test_cpu_count_none_floors_at_one(self, monkeypatch):
        """Forces the ImportError branch's own `n if n else 1` guard.
        os.cpu_count() returns None when the CPU count is undeterminable,
        per its own docs."""
        monkeypatch.delattr(os, "sched_getaffinity", raising=False)
        monkeypatch.setattr(os, "cpu_count", lambda: None)

        assert _mod._cpu_budget() == 1


class TestComputeWorkerCount:
    @pytest.mark.parametrize(
        ("cpu_budget", "load_one_minute", "file_count", "expected"),
        [
            pytest.param(16, 0.4, 50, 16, id="idle-machine-returns-cpu-budget-unchanged"),
            pytest.param(1, 0.0, 50, 1, id="cpu-budget-one-returns-one-not-the-floor"),
            pytest.param(2, 0.0, 50, 2, id="floor-and-cap-arms-coincide-at-cpu-budget-two"),
            pytest.param(8, 3.0, 50, 5, id="mid-range-load-lands-strictly-between-floor-and-cap"),
            pytest.param(8, 6.5, 50, 2, id="moderate-contention-lands-at-the-floor"),
            pytest.param(8, 6.9, 50, 2, id="proportional-term-alone-would-land-under-two"),
            pytest.param(8, 20.0, 50, 2, id="extreme-overload-floors-at-two"),
            pytest.param(16, 0.0, 3, 3, id="file-count-bounds-an-idle-machine"),
            pytest.param(16, 0.0, 1, 2, id="one-file-keeps-the-floor-so-the-run-can-still-split"),
            pytest.param(1, 0.0, 3, 1, id="one-cpu-is-not-raised-by-the-file-count"),
        ],
    )
    def test_formula_table(self, cpu_budget, load_one_minute, file_count, expected):
        assert _mod.compute_worker_count(
            cpu_budget=cpu_budget, load_one_minute=load_one_minute, file_count=file_count,
        ) == expected

    def test_never_exceeds_cpu_budget(self):
        """Never more workers than -n auto would have picked is an invariant,
        not an emergent property of the table above -- checked directly
        across a spread of budgets and loads."""
        for cpu_budget in range(1, 17):
            for load_one_minute in (-5.0, 0.0, cpu_budget / 2, cpu_budget * 2):
                workers = _mod.compute_worker_count(
                    cpu_budget=cpu_budget, load_one_minute=load_one_minute, file_count=50,
                )
                assert workers <= cpu_budget

    def test_round_half_to_even_boundary_is_pinned(self):
        """Pins round()'s tie-breaking rule at a .5 boundary so a later
        change to _MIN_LOAD_AWARE_WORKERS or the formula shape can't
        silently invert it."""
        assert round(2.5) == 2
        assert _mod.compute_worker_count(cpu_budget=8, load_one_minute=5.5, file_count=50) == 2


class TestPytestSubprocessEnv:
    def test_computes_worker_count_from_load_average_when_unset(self, monkeypatch):
        """_cpu_budget is stubbed so the expected value is a hand-derived
        literal, independent of the real machine's CPU count.
        TestComputeWorkerCount already covers the formula; this test covers
        only the wiring -- base_env preserved, the right key set from the
        right call."""
        monkeypatch.setattr(_mod, "_cpu_budget", lambda: 8)
        base_env = {"PATH": "/usr/bin"}

        result = _mod.pytest_subprocess_env(base_env, file_count=50, getloadavg=lambda: (2.0, 1.0, 0.5))

        assert result.outcome == _mod.WORKER_SIZING_COMPUTED
        assert result.env[_mod.XDIST_WORKER_ENV_VAR] == "6"
        assert result.env["PATH"] == "/usr/bin"
        assert result.worker_count == 6
        assert result.load_average == 2.0

    def test_preset_non_empty_value_passes_through_untouched(self):
        base_env = {_mod.XDIST_WORKER_ENV_VAR: "3", "PATH": "/usr/bin"}

        def fail_getloadavg():
            raise AssertionError("getloadavg must not be called when the var is already set")

        result = _mod.pytest_subprocess_env(base_env, file_count=50, getloadavg=fail_getloadavg)

        assert result.outcome == _mod.WORKER_SIZING_ALREADY_SET
        assert result.env == base_env
        assert result.env is not base_env
        assert result.worker_count is None
        assert result.load_average is None

    def test_empty_string_value_does_not_count_as_set(self):
        """xdist treats an empty-string PYTEST_XDIST_AUTO_NUM_WORKERS as
        unset, so an empty-string base_env value must still compute a fresh
        one."""
        base_env = {_mod.XDIST_WORKER_ENV_VAR: "", "PATH": "/usr/bin"}

        result = _mod.pytest_subprocess_env(base_env, file_count=50, getloadavg=lambda: (1.0, 0.0, 0.0))

        assert result.outcome == _mod.WORKER_SIZING_COMPUTED
        assert result.env[_mod.XDIST_WORKER_ENV_VAR] != ""

    def test_oserror_from_getloadavg_still_bounds_the_workers_by_cpu_and_file_counts(self, monkeypatch):
        monkeypatch.setattr(_mod, "_cpu_budget", lambda: 8)
        base_env = {"PATH": "/usr/bin"}

        def raising_getloadavg():
            raise OSError("no load average on this platform")

        result = _mod.pytest_subprocess_env(base_env, file_count=3, getloadavg=raising_getloadavg)

        assert result.outcome == _mod.WORKER_SIZING_UNAVAILABLE
        assert result.env == {**base_env, _mod.XDIST_WORKER_ENV_VAR: "3"}
        assert result.worker_count == 3
        assert result.load_average is None


# CI's serial step runs saturates_cpu tests, so this suffix is the one intended difference between select-tests.py's
# serial pass and tests.yml.
_SERIAL_PASS_CPU_EXCLUSION_SUFFIX = f" and not {SATURATES_CPU_MARKER}"


def _tokens_contain_run(tokens: list[str], run: tuple[str, ...]) -> bool:
    return any(tuple(tokens[start:start + len(run)]) == run for start in range(len(tokens) - len(run) + 1))


def _pass_option_mismatches(pytest_steps: list[dict], planned_passes: tuple[PytestPass, ...]) -> list[str]:
    """Every way the passes' added options fail to map one-to-one onto the CI pytest steps."""
    mismatches: list[str] = []
    step_tokens = [shlex.split(step["run"]) for step in pytest_steps]
    matched_steps: list[list[int]] = []
    for planned_pass in planned_passes:
        options = list(planned_pass.added_options)
        if planned_pass.name == SERIAL_PASS:
            if not options[1].endswith(_SERIAL_PASS_CPU_EXCLUSION_SUFFIX):
                mismatches.append(f"{planned_pass.name} pass -m {options[1]!r} lacks {_SERIAL_PASS_CPU_EXCLUSION_SUFFIX!r}")
                continue
            options[1] = options[1].removesuffix(_SERIAL_PASS_CPU_EXCLUSION_SUFFIX)
        matching = [index for index, tokens in enumerate(step_tokens) if _tokens_contain_run(tokens, tuple(options))]
        matched_steps.append(matching)
        if len(matching) != 1:
            mismatches.append(f"{planned_pass.name} pass options {options} match {len(matching)} CI steps")
    for index, step in enumerate(pytest_steps):
        matching_passes = sum(index in matching for matching in matched_steps)
        if matching_passes != 1:
            mismatches.append(f"CI step {step['run']!r} matches {matching_passes} passes")
    return mismatches


class TestPassOptionsMatchCiPytestSteps:
    """select-tests.py's pass options and tests.yml's pytest steps are two copies of one split."""

    @staticmethod
    def _live_passes() -> tuple[PytestPass, ...]:
        plan = plan_passes(
            [], auto_num_workers=None, scan_selection=lambda: TimingMarkScan(("a/test_marked.py",)),
        )
        return plan.passes

    def test_passes_map_one_to_one_onto_the_ci_steps_apart_from_the_cpu_exclusion(self):
        pytest_steps = _steps_running(ci_test_slice_job()["steps"], _CI_PYTEST_COMMAND)

        mismatches = _pass_option_mismatches(pytest_steps, self._live_passes())

        assert not mismatches, (
            f"select-tests.py's pass options and tests.yml's pytest steps are two copies of one split, which change "
            f"together apart from the named {_SERIAL_PASS_CPU_EXCLUSION_SUFFIX!r} suffix: {mismatches}"
        )

    @pytest.mark.parametrize(
        ("steps", "passes", "expected_mismatch_text"),
        [
            pytest.param(
                [
                    {"run": 'pytest a/ -v -m "not timing"'},
                    {"run": "pytest a/ -v -m timing"},
                ],
                None,
                "serial pass options ['-m', 'timing', '-n0'] match 0 CI steps",
                id="serial-step-without-n0",
            ),
            pytest.param(
                [
                    {"run": 'pytest a/ -v -m "not timing and not slow"'},
                    {"run": "pytest a/ -v -m timing -n0"},
                ],
                None,
                "parallel pass options ['-m', 'not timing'] match 0 CI steps",
                id="parallel-step-with-a-different-marker-expression",
            ),
            pytest.param(
                [
                    {"run": 'pytest a/ -v -m "not timing" -m timing -n0'},
                    {"run": "pytest a/ -v"},
                ],
                None,
                "matches 2 passes",
                id="one-step-holding-both-passes-options",
            ),
            pytest.param(
                [
                    {"run": 'pytest a/ -v -m "not timing"'},
                    {"run": "pytest a/ -v -m timing -n0"},
                ],
                (
                    PytestPass(PARALLEL_PASS, ("-m", "not timing"), []),
                    PytestPass(SERIAL_PASS, ("-m", "timing and not slow", "-n0"), []),
                ),
                f"lacks {_SERIAL_PASS_CPU_EXCLUSION_SUFFIX!r}",
                id="serial-pass-with-a-different-exclusion",
            ),
        ],
    )
    def test_reports_a_mismatch_for_a_seeded_drift(self, steps, passes, expected_mismatch_text):
        planned_passes = passes if passes is not None else self._live_passes()

        mismatches = _pass_option_mismatches(steps, planned_passes)

        assert mismatches
        assert any(expected_mismatch_text in mismatch for mismatch in mismatches), mismatches


class TestComputeChangedPathsGitSmoke:
    """Exercises the real git codepath against throwaway fixture repos
    (not a local-only stand-in for merge-base(HEAD, origin/main))."""

    def test_committed_diff_against_merge_base_is_included(self, tmp_path):
        local, _bare = _make_repo_with_remote(tmp_path)
        subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=local, check=True)
        hooks_dir = local / "claude" / ".claude" / "hooks"
        hooks_dir.mkdir(parents=True)
        (hooks_dir / "new-hook.sh").write_text("#!/usr/bin/env bash\n")
        subprocess.run(["git", "add", "claude/.claude/hooks/new-hook.sh"], cwd=local, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add hook"], cwd=local, check=True)

        changed = _mod.compute_changed_paths(local)

        assert "claude/.claude/hooks/new-hook.sh" in changed

    def test_modified_tracked_file_is_included(self, tmp_path):
        """An uncommitted modification to an already-tracked, already-pushed
        file must appear in the changed-set. This exercises `git diff
        --name-only HEAD`'s tracked-modification path, the sibling case to
        `test_working_tree_dirty_file_is_included`'s untracked-file path."""
        local, _bare = _make_repo_with_remote(tmp_path)
        hooks_dir = local / "claude" / ".claude" / "hooks"
        hooks_dir.mkdir(parents=True)
        tracked_file = hooks_dir / "existing-hook.sh"
        tracked_file.write_text("#!/usr/bin/env bash\necho original\n")
        subprocess.run(["git", "add", "claude/.claude/hooks/existing-hook.sh"], cwd=local, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add hook"], cwd=local, check=True)
        subprocess.run(["git", "push", "-q", "origin", "main"], cwd=local, check=True)

        tracked_file.write_text("#!/usr/bin/env bash\necho modified\n")

        changed = _mod.compute_changed_paths(local)

        assert "claude/.claude/hooks/existing-hook.sh" in changed

    def test_working_tree_dirty_file_is_included(self, tmp_path):
        """An uncommitted (here: untracked) file must show up in the
        computed changed-set even with no committed divergence from
        origin/main at all -- this is the half that makes the tool useful
        pre-commit."""
        local, _bare = _make_repo_with_remote(tmp_path)
        scripts_dir = local / "claude" / ".claude" / "scripts"
        scripts_dir.mkdir(parents=True)
        (scripts_dir / "new-script.py").write_text("")

        changed = _mod.compute_changed_paths(local)

        assert "claude/.claude/scripts/new-script.py" in changed

    def test_deleted_tracked_file_is_included(self, tmp_path):
        """A deleted-but-committed-then-deleted-again path must still show
        up in the computed changed-set. `git diff --name-only` reports
        deletions the same way it reports modifications."""
        local, _bare = _make_repo_with_remote(tmp_path)
        hooks_dir = local / "claude" / ".claude" / "hooks"
        hooks_dir.mkdir(parents=True)
        tracked_file = hooks_dir / "removed-hook.sh"
        tracked_file.write_text("#!/usr/bin/env bash\n")
        subprocess.run(["git", "add", "claude/.claude/hooks/removed-hook.sh"], cwd=local, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add hook"], cwd=local, check=True)
        subprocess.run(["git", "push", "-q", "origin", "main"], cwd=local, check=True)

        tracked_file.unlink()

        changed = _mod.compute_changed_paths(local)

        assert "claude/.claude/hooks/removed-hook.sh" in changed

    def test_gitignored_trash_path_excluded_from_changed_set(self, tmp_path):
        """Regression test for the `claude-skills/skills/.trash/` .gitignore
        line: an untracked file there must not resurface in the changed-set
        on every unrelated change.

        The fixture hand-copies the production .gitignore line, so an edit
        to the real line will not fail this test.

        git honors an uncommitted, untracked .gitignore already present in
        the working tree, so the fixture file is never staged or committed.
        """
        local, _bare = _make_repo_with_remote(tmp_path)
        (local / ".gitignore").write_text("claude-skills/skills/.trash/\n")
        trash_dir = local / "claude-skills" / "skills" / ".trash"
        trash_dir.mkdir(parents=True)
        (trash_dir / "deleted-skill.md").write_text("")

        changed = _mod.compute_changed_paths(local)

        assert "claude-skills/skills/.trash/deleted-skill.md" not in changed

    @pytest.mark.parametrize("committed", [True, False], ids=["committed", "staged"])
    def test_a_renamed_file_contributes_its_old_and_new_paths(self, tmp_path, committed):
        local, _bare = _make_repo_with_remote(tmp_path)
        _write_tree(local, {"old-name.sh": "#!/usr/bin/env bash\necho unchanged\n"})
        subprocess.run(["git", "add", "old-name.sh"], cwd=local, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add script"], cwd=local, check=True)
        subprocess.run(["git", "push", "-q", "origin", "main"], cwd=local, check=True)
        subprocess.run(["git", "mv", "old-name.sh", "new-name.sh"], cwd=local, check=True)
        if committed:
            subprocess.run(["git", "commit", "-q", "-m", "rename script"], cwd=local, check=True)

        assert _mod.compute_changed_paths(local) == ["new-name.sh", "old-name.sh"]

    def test_a_non_ascii_changed_path_matches_no_test_and_is_left_to_ci(self, tmp_path):
        local, _bare = _make_repo_with_remote(tmp_path)
        subprocess.run(["git", "config", "core.quotePath", "true"], cwd=local, check=True)
        test_file = "claude/.claude/scripts/tests/test_marker.py"
        _write_tree(local, {test_file: ""})
        subprocess.run(["git", "add", test_file], cwd=local, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add test"], cwd=local, check=True)
        subprocess.run(["git", "push", "-q", "origin", "main"], cwd=local, check=True)
        _write_tree(local, {"claude/.claude/scripts/é/marker.sh": ""})

        changed = _mod.compute_changed_paths(local)
        result = _mod.select_pytest_targets(changed, repo_files=_mod.list_repo_files(local), repo_root=local)

        assert len(changed) == 1
        assert result.target_paths == _CHECKS
        assert result.left_to_ci == tuple(changed)

    def test_merge_base_lookup_failure_raises_for_caller_to_handle(self, tmp_path):
        """No origin remote configured at all (so origin/main can't
        resolve) plus a detached HEAD -- compute_changed_paths must raise
        rather than silently produce a bad selection or crash."""
        local = tmp_path / "detached-no-origin"
        _init_repo(local)
        _commit(local, "init")
        subprocess.run(["git", "checkout", "-q", "--detach", "HEAD"], cwd=local, check=True)

        with pytest.raises(_mod.GitDiffUnavailable):
            _mod.compute_changed_paths(local)


class TestListRepoFiles:
    def test_lists_tracked_and_untracked_files_and_drops_ignored_and_deleted_ones(self, tmp_path):
        local, _bare = _make_repo_with_remote(tmp_path)
        _write_tree(local, {".gitignore": "ignored.py\n", "tracked.py": "", "removed.py": ""})
        subprocess.run(["git", "add", ".gitignore", "tracked.py", "removed.py"], cwd=local, check=True)
        _write_tree(local, {"untracked.py": "", "ignored.py": ""})
        (local / "removed.py").unlink()

        listed = _mod.list_repo_files(local)

        assert {"tracked.py", "untracked.py"} <= set(listed)
        assert not {"ignored.py", "removed.py"} & set(listed)

    def test_git_failure_raises_git_diff_unavailable(self, tmp_path):
        def fake_run(cmd, **kwargs):
            return _FakeCompletedProcess(returncode=1)

        with pytest.raises(_mod.GitDiffUnavailable):
            _mod.list_repo_files(tmp_path, run=fake_run)


class _FakeCompletedProcess:
    def __init__(self, *, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _run_with_outcome(outcome):
    def fake_run(cmd, **kwargs):
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    return fake_run


class TestResolveRepoRoot:
    @pytest.mark.parametrize(
        "outcome",
        [
            pytest.param(_FakeCompletedProcess(returncode=1), id="non-zero-exit"),
            pytest.param(OSError("git executable not found"), id="oserror"),
            pytest.param(subprocess.TimeoutExpired(cmd="git", timeout=15.0), id="timeout"),
        ],
    )
    def test_falls_back_to_cwd_when_git_rev_parse_fails(self, tmp_path, outcome):
        result = _mod.resolve_repo_root(cwd=tmp_path, run=_run_with_outcome(outcome))

        assert result == tmp_path

    def test_returns_git_rev_parse_stdout_when_it_succeeds(self, tmp_path):
        """Direct unit test of the success branch, distinct from the
        module-level _REPO_ROOT dogfood call above, which exercises the
        same branch only indirectly against a real git checkout."""
        toplevel = tmp_path / "some-repo-root"

        def fake_run(cmd, **kwargs):
            return _FakeCompletedProcess(stdout=f"{toplevel}\n")

        result = _mod.resolve_repo_root(cwd=tmp_path, run=fake_run)

        assert result == toplevel


class TestRunGitFailureModes:
    @pytest.mark.parametrize(
        ("outcome", "cause"),
        [
            pytest.param(
                _FakeCompletedProcess(returncode=128, stderr="fatal: bad object HEAD\n"),
                "fatal: bad object HEAD", id="git-stderr",
            ),
            pytest.param(_FakeCompletedProcess(returncode=1), "git exited 1", id="empty-stderr"),
            pytest.param(OSError("git executable not found"), "git executable not found", id="oserror"),
            pytest.param(
                subprocess.TimeoutExpired(cmd="git", timeout=15.0), "git timed out after 15s", id="timeout",
            ),
        ],
    )
    def test_a_failed_call_raises_with_the_lookup_and_its_cause(self, tmp_path, outcome, cause):
        with pytest.raises(_mod.GitDiffUnavailable) as raised:
            _mod._run_git(["status"], failure="lookup failed", cwd=tmp_path, run=_run_with_outcome(outcome))

        assert str(raised.value) == f"lookup failed: {cause}"


class TestComputeChangedPathsFailureModes:
    """compute_changed_paths' GitDiffUnavailable branches for the dirty-diff
    and untracked-list calls, exercised via the run= DI seam —
    TestComputeChangedPathsGitSmoke's real-git fixtures cover only the
    merge-base-lookup failure, not these two."""

    def test_dirty_diff_failure_raises_git_diff_unavailable(self, tmp_path):
        def fake_run(cmd, **kwargs):
            if "merge-base" in cmd:
                return _FakeCompletedProcess(stdout="deadbeef\n")
            if "diff" in cmd and "HEAD" in cmd:
                return _FakeCompletedProcess(returncode=1, stderr="fatal: bad object HEAD\n")
            return _FakeCompletedProcess(stdout="")

        with pytest.raises(_mod.GitDiffUnavailable, match="git diff against HEAD failed: fatal: bad object HEAD"):
            _mod.compute_changed_paths(tmp_path, run=fake_run)

    def test_untracked_list_failure_raises_git_diff_unavailable(self, tmp_path):
        def fake_run(cmd, **kwargs):
            if "merge-base" in cmd:
                return _FakeCompletedProcess(stdout="deadbeef\n")
            if "ls-files" in cmd:
                return _FakeCompletedProcess(returncode=1)
            return _FakeCompletedProcess(stdout="")

        with pytest.raises(_mod.GitDiffUnavailable):
            _mod.compute_changed_paths(tmp_path, run=fake_run)


_PARALLEL_PASS_OPTIONS = ["-m", "not timing"]
_SERIAL_PASS_OPTIONS = ["-m", "timing and not saturates_cpu", "-n0"]


class TestMainComposition:
    def test_named_tests_and_checks_reach_run_pytest_with_passthrough_args(self, monkeypatch, tmp_path, capsys):
        argvs = _stub_main(monkeypatch, tmp_path)
        scan_calls = _patch_timing_scan(monkeypatch)

        exit_code = _mod.main(["-k", "foo"])

        assert exit_code == ExitCode.OK
        assert argvs == [
            [*_SOURCE_TARGETS, "-k", "foo", *_PARALLEL_PASS_OPTIONS],
            [*_SOURCE_TARGETS, "-k", "foo", *_SERIAL_PASS_OPTIONS],
        ]
        assert scan_calls == [
            {"target_paths": _SOURCE_TARGETS, "caller_args": ["-k", "foo"], "repo_root": tmp_path},
        ]
        assert f"select-tests: running {', '.join(_SOURCE_TARGETS)}\n" in capsys.readouterr().err

    @pytest.mark.parametrize("failing_lookup", ["compute_changed_paths", "list_repo_files"])
    def test_git_unavailable_runs_only_the_checks_and_exits_non_zero(
        self, monkeypatch, tmp_path, capsys, failing_lookup,
    ):
        argvs = _stub_main(monkeypatch, tmp_path)
        monkeypatch.setattr(_mod, failing_lookup, _raise_git_unavailable)
        _patch_timing_scan(monkeypatch, marked_files=())

        exit_code = _mod.main([])

        assert exit_code == _UNAVAILABLE_EXIT_STATUS
        assert argvs == [list(_CHECKS)]
        assert "select-tests: stub failure; running only the repository checks" in capsys.readouterr().err

    @pytest.mark.parametrize("passthrough", [[], ["-k", "foo"]], ids=["no-args", "passthrough-args"])
    def test_empty_diff_never_calls_pytest(self, monkeypatch, tmp_path, capsys, passthrough):
        """pytest with no path argument collects the whole repo."""
        argvs = _stub_main(monkeypatch, tmp_path, changed=())

        def fail_getloadavg():
            raise AssertionError("getloadavg must not be called when nothing runs")

        monkeypatch.setattr(os, "getloadavg", fail_getloadavg)

        exit_code = _mod.main(passthrough)

        assert exit_code == ExitCode.OK
        assert argvs == []
        assert _EMPTY_DIFF_MESSAGE in capsys.readouterr().err

    def test_argv_none_falls_back_to_sys_argv(self, monkeypatch, tmp_path):
        argvs = _stub_main(monkeypatch, tmp_path)
        monkeypatch.setattr(sys, "argv", ["select-tests.py", "-k", "bar"])
        _patch_timing_scan(monkeypatch, marked_files=())

        exit_code = _mod.main(None)

        assert exit_code == ExitCode.OK
        assert argvs == [[*_SOURCE_TARGETS, "-k", "bar"]]

    def test_left_to_ci_paths_are_printed(self, monkeypatch, tmp_path, capsys):
        _stub_main(monkeypatch, tmp_path, changed=("pyproject.toml", "LICENSE"))

        _mod.main([])

        assert f"{_LEFT_TO_CI_PREFIX}pyproject.toml, LICENSE\n" in capsys.readouterr().err

    def test_nothing_is_printed_as_left_to_ci_when_every_path_has_a_test(self, monkeypatch, tmp_path, capsys):
        _stub_main(monkeypatch, tmp_path)

        _mod.main([])

        assert "left to CI" not in capsys.readouterr().err


class TestPassSummary:
    def test_two_passes_report_each_exit_code_and_duration_and_the_merged_code(self):
        summary = _mod._pass_summary(
            [ExitCode.TESTS_FAILED, ExitCode.INTERNAL_ERROR], [12.34, 5.0], ExitCode.TESTS_FAILED,
        )

        assert summary == "select-tests: parallel pass exited 1 in 12.3s, serial pass exited 3 in 5.0s; exiting 1"

    def test_a_skipped_serial_pass_is_named_and_a_signal_death_keeps_its_negative_code(self):
        summary = _mod._pass_summary([-signal.SIGKILL], [0.04], -signal.SIGKILL)

        assert summary == "select-tests: parallel pass exited -9 in 0.0s; serial pass skipped; exiting -9"


class TestMainPassPlanning:
    """main()'s split into a parallel and a serial pytest pass, with run_pytest faked so each test controls the pass
    exit codes."""

    def test_first_failing_pass_in_run_order_decides_the_exit_code_and_both_headers_print(
        self, monkeypatch, tmp_path, capsys,
    ):
        _stub_main(monkeypatch, tmp_path, results=[ExitCode.TESTS_FAILED, ExitCode.INTERNAL_ERROR])
        _patch_timing_scan(monkeypatch)

        exit_code = _mod.main([])

        stderr = capsys.readouterr().err
        assert exit_code == ExitCode.TESTS_FAILED
        assert "select-tests: parallel pass: -m 'not timing'\n" in stderr
        assert "select-tests: serial pass: -m 'timing and not saturates_cpu' -n0\n" in stderr
        assert "select-tests: parallel pass exited 1 in " in stderr
        assert ", serial pass exited 3 in " in stderr
        assert "s; exiting 1" in stderr

    def test_pass_that_collected_no_tests_defers_to_the_other_pass(self, monkeypatch, tmp_path):
        argvs = _stub_main(monkeypatch, tmp_path, results=[ExitCode.NO_TESTS_COLLECTED, ExitCode.OK])
        _patch_timing_scan(monkeypatch)

        exit_code = _mod.main([])

        assert exit_code == ExitCode.OK
        assert len(argvs) == 2

    @pytest.mark.parametrize(
        "parallel_exit_code",
        [
            pytest.param(ExitCode.INTERNAL_ERROR, id="internal-error"),
            pytest.param(ExitCode.USAGE_ERROR, id="usage-error"),
            pytest.param(-signal.SIGKILL, id="killed-by-signal"),
        ],
    )
    def test_serial_pass_is_skipped_after_a_pytest_error_or_a_kill(self, monkeypatch, tmp_path, parallel_exit_code):
        argvs = _stub_main(monkeypatch, tmp_path, results=[parallel_exit_code])
        _patch_timing_scan(monkeypatch)

        exit_code = _mod.main([])

        assert len(argvs) == 1
        assert exit_code == parallel_exit_code

    def test_interrupt_in_the_parallel_pass_propagates_before_the_serial_pass_and_the_summary(
        self, monkeypatch, tmp_path, capsys,
    ):
        argvs = _stub_main(monkeypatch, tmp_path, results=[KeyboardInterrupt()])
        _patch_timing_scan(monkeypatch)

        with pytest.raises(KeyboardInterrupt):
            _mod.main([])

        assert len(argvs) == 1
        assert "pass exited" not in capsys.readouterr().err

    @pytest.mark.parametrize(
        ("caller_args", "worker_env", "marked_files", "reason", "scan_calls"),
        [
            pytest.param(
                ["-n", "0", "-k", "foo"], None, (_MARKED_FILE_STUB,),
                "the caller's -n starts one or fewer workers", 0, id="caller-n-zero",
            ),
            pytest.param(
                ["-n", "1", "-k", "foo"], None, (_MARKED_FILE_STUB,),
                "the caller's -n starts one or fewer workers", 0, id="caller-n-one",
            ),
            pytest.param(
                ["-k", "foo"], "0", (_MARKED_FILE_STUB,),
                "PYTEST_XDIST_AUTO_NUM_WORKERS sets one or fewer workers", 0, id="environment-workers-zero",
            ),
            pytest.param(
                ["-k", "foo"], "1", (_MARKED_FILE_STUB,),
                "PYTEST_XDIST_AUTO_NUM_WORKERS sets one or fewer workers", 0, id="environment-workers-one",
            ),
            pytest.param(
                ["@args.txt"], None, (_MARKED_FILE_STUB,),
                "a caller argument starts with @", 0, id="argument-file",
            ),
            pytest.param(
                ["--", _SOURCE_TEST], None, (_MARKED_FILE_STUB,),
                "a caller argument is --", 0, id="bare-double-dash",
            ),
            pytest.param(
                ["-k", "foo"], None, (),
                "no selected file contains mark.timing", 1, id="no-marked-file",
            ),
        ],
    )
    def test_unsplit_run_makes_one_call_with_the_callers_arguments_verbatim(
        self, monkeypatch, tmp_path, capsys, caller_args, worker_env, marked_files, reason, scan_calls,
    ):
        argvs = _stub_main(monkeypatch, tmp_path)
        if worker_env is not None:
            monkeypatch.setenv(_mod.XDIST_WORKER_ENV_VAR, worker_env)
        recorded_scans = _patch_timing_scan(monkeypatch, marked_files=marked_files)

        exit_code = _mod.main(caller_args)

        stderr = capsys.readouterr().err
        assert exit_code == ExitCode.OK
        assert argvs == [[*_SOURCE_TARGETS, *caller_args]]
        assert len(recorded_scans) == scan_calls
        assert f"select-tests: one pass, not split: {reason}\n" in stderr
        assert "pass exited" not in stderr

    def test_a_one_cpu_budget_runs_one_unsplit_pass_without_reading_any_file(self, monkeypatch, tmp_path, capsys):
        argvs = _stub_main(monkeypatch, tmp_path)
        monkeypatch.setattr(_mod, "_cpu_budget", lambda: 1)
        monkeypatch.setattr(os, "getloadavg", lambda: (0.0, 0.0, 0.0))
        recorded_scans = _patch_timing_scan(monkeypatch)

        exit_code = _mod.main([])

        stderr = capsys.readouterr().err
        assert exit_code == ExitCode.OK
        assert argvs == [_SOURCE_TARGETS]
        assert recorded_scans == []
        assert "select-tests: one pass, not split: PYTEST_XDIST_AUTO_NUM_WORKERS sets one or fewer workers\n" in stderr

    def test_scan_over_a_real_tree_gives_both_passes_the_whole_selection_with_no_ignore_option(
        self, monkeypatch, tmp_path,
    ):
        files = {_SOURCE: "", _SOURCE_TEST: "import pytest\n\n@pytest.mark.timing\ndef test_a(): pass\n"}
        argvs = _stub_main(monkeypatch, tmp_path, files=files)

        exit_code = _mod.main([])

        assert exit_code == ExitCode.OK
        assert argvs == [
            [*_SOURCE_TARGETS, *_PARALLEL_PASS_OPTIONS],
            [*_SOURCE_TARGETS, *_SERIAL_PASS_OPTIONS],
        ]

    def test_scan_over_a_real_tree_with_no_marked_file_runs_one_unsplit_pass(self, monkeypatch, tmp_path, capsys):
        argvs = _stub_main(monkeypatch, tmp_path)

        exit_code = _mod.main([])

        assert exit_code == ExitCode.OK
        assert argvs == [_SOURCE_TARGETS]
        assert "select-tests: one pass, not split: no selected file contains mark.timing\n" in capsys.readouterr().err


class TestMainWorkerSizingStderr:
    """main()'s three worker-sizing stderr branches (already-set / computed /
    unreadable), each pinned against the other two so a copy-paste bug that
    prints one branch's message from another branch's code path fails a test
    rather than passing silently. os.getloadavg is monkeypatched directly
    since main() looks it up fresh at call time and passes it to
    pytest_subprocess_env explicitly, so the monkeypatch reaches the real
    code path."""

    def test_computed_worker_count_names_the_count_and_load_average(self, monkeypatch, tmp_path, capsys):
        _stub_main(monkeypatch, tmp_path)
        monkeypatch.setattr(os, "getloadavg", lambda: (2.0, 1.0, 0.5))

        _mod.main(["-k", "foo"])

        stderr = capsys.readouterr().err
        # The 3 targets bound the count.
        assert _worker_sizing_line(3, 2.0) in stderr
        assert "already set to" not in stderr
        assert "could not read" not in stderr

    def test_already_set_value_defers_and_names_it(self, monkeypatch, tmp_path, capsys):
        _stub_main(monkeypatch, tmp_path)
        monkeypatch.setenv(_mod.XDIST_WORKER_ENV_VAR, "3")

        def fail_getloadavg():
            raise AssertionError("getloadavg must not be called when the var is already set")

        monkeypatch.setattr(os, "getloadavg", fail_getloadavg)

        _mod.main(["-k", "foo"])

        stderr = capsys.readouterr().err
        assert "select-tests: PYTEST_XDIST_AUTO_NUM_WORKERS already set to 3; leaving it alone" in stderr
        assert "1-minute load average" not in stderr
        assert "could not read" not in stderr

    @pytest.mark.parametrize("preset", [None, ""], ids=["unset", "empty-string-preset"])
    def test_load_average_unavailable_degrades_and_says_so(self, monkeypatch, tmp_path, capsys, preset):
        """The empty-string preset is falsy, so it routes to the unavailable-load-average message rather than
        printing a malformed 'PYTEST_XDIST_AUTO_NUM_WORKERS=' line."""
        _stub_main(monkeypatch, tmp_path)
        if preset is not None:
            monkeypatch.setenv(_mod.XDIST_WORKER_ENV_VAR, preset)

        def raising_getloadavg():
            raise OSError("no load average on this platform")

        monkeypatch.setattr(os, "getloadavg", raising_getloadavg)

        _mod.main(["-k", "foo"])

        stderr = capsys.readouterr().err
        assert (
            "select-tests: could not read the 1-minute load average; "
            "PYTEST_XDIST_AUTO_NUM_WORKERS=3 from the CPU and file counts"
        ) in stderr
        assert "already set to" not in stderr
        assert "(1-minute load average" not in stderr

    def test_computed_env_reaches_run_pytest_unchanged(self, monkeypatch, tmp_path):
        """main() forwards the sizing decision's own env dict into run_pytest's env kwarg, not the unmodified
        os.environ."""
        _stub_main(monkeypatch, tmp_path)
        monkeypatch.setattr(os, "getloadavg", lambda: (2.0, 1.0, 0.5))
        recorded_envs = []

        def fake_run_pytest(pytest_argv, *, cwd, env):
            recorded_envs.append(env)
            return 0

        monkeypatch.setattr(_mod, "run_pytest", fake_run_pytest)
        _patch_timing_scan(monkeypatch)

        _mod.main(["-k", "foo"])

        assert len(recorded_envs) == 2
        for recorded_env in recorded_envs:
            assert recorded_env[_mod.XDIST_WORKER_ENV_VAR] == "3"
            assert recorded_env != dict(os.environ)
