"""Tests for _named_tests.py: which test files a changed file leads to."""
from __future__ import annotations

import fnmatch
import sys
from pathlib import Path

import _named_tests
import pytest
from helpers import CLAUDE_DIR, REPO_ROOT

from ._select_tests_helpers import _mod
from ._tree_helpers import _real_repo_files, _write_tree

# claude/.claude/ itself, so `hooks.tests...` below resolves, as in conftest.py.
sys.path.insert(0, str(CLAUDE_DIR))
from hooks.tests._bash_floor_copies import FLOOR_COPIES  # noqa: E402

# Sources whose override leaves out tests their name matches, mapped to patterns for the tests left out.
_DELIBERATE_OMISSIONS: dict[str, tuple[str, ...]] = {
    # test_install_sh_* are install.sh's tests, which share the name "install" with this module.
    "claude/.claude/scripts/cursor-adapter/cursor_adapter/install.py": (
        "claude/.claude/hooks/tests/test_install_sh_*.py",
    ),
    # The hooks library's test_lib* files match a plugin's own _lib.sh by name.
    "plugins/lovable-cloud/hooks/_lib.sh": ("claude/.claude/hooks/tests/test_lib*.py",),
    "plugins/npm-semver/hooks/_lib.sh": ("claude/.claude/hooks/tests/test_lib*.py",),
    "plugins/plugin-semver/hooks/_lib.sh": ("claude/.claude/hooks/tests/test_lib*.py",),
    "plugins/skill-management/hooks/_lib.sh": ("claude/.claude/hooks/tests/test_lib*.py",),
}

_HOOK_AND_SCRIPT_ROOTS = (
    "claude/.claude/hooks/",
    "claude/.claude/scripts/",
    "claude/.claude/statusline-command.sh",
    "claude-skills/skills/",
    "plugins/",
    "scripts/",
    "install.sh",
    "install-dev.sh",
)

_HOOK_ALIGNMENT_TEST = "claude/.claude/hooks/tests/test_hook_alignment.py"


def _selected_by_path(tmp_path: Path, files: dict[str, str], changed: list[str]) -> dict[str, set[str]]:
    repo_files = _write_tree(tmp_path, files)
    return _named_tests.tests_for_changed_paths(changed, repo_files, repo_root=tmp_path)


class TestNameMatching:
    def test_changed_source_selects_its_named_and_seam_test_files_in_any_test_tree(self, tmp_path):
        files = {
            "claude/.claude/scripts/marker.sh": "",
            "claude/.claude/scripts/tests/test_marker.py": "",
            "claude/.claude/hooks/tests/test_marker_script.py": "",
            "claude/.claude/scripts/tests/test_markers_elsewhere.py": "",
        }

        selected = _selected_by_path(tmp_path, files, ["claude/.claude/scripts/marker.sh"])

        assert selected["claude/.claude/scripts/marker.sh"] == {
            "claude/.claude/scripts/tests/test_marker.py",
            "claude/.claude/hooks/tests/test_marker_script.py",
        }

    def test_a_test_file_named_for_a_longer_source_is_not_selected_for_the_shorter_one(self, tmp_path):
        files = {
            "claude/.claude/scripts/review-pr.sh": "",
            "claude/.claude/scripts/review-pr-post.sh": "",
            "claude/.claude/scripts/tests/test_review_pr_lib.py": "",
            "claude/.claude/scripts/tests/test_review_pr_post.py": "",
        }

        selected = _selected_by_path(tmp_path, files, ["claude/.claude/scripts/review-pr.sh"])

        assert selected["claude/.claude/scripts/review-pr.sh"] == {"claude/.claude/scripts/tests/test_review_pr_lib.py"}

    def test_a_leading_underscore_source_matches_with_and_without_it(self, tmp_path):
        files = {
            "claude/.claude/scripts/_records.py": "",
            "claude/.claude/scripts/tests/test__records.py": "",
            "claude/.claude/scripts/tests/test_records_lib.py": "",
        }

        selected = _selected_by_path(tmp_path, files, ["claude/.claude/scripts/_records.py"])

        assert selected["claude/.claude/scripts/_records.py"] == {
            "claude/.claude/scripts/tests/test__records.py",
            "claude/.claude/scripts/tests/test_records_lib.py",
        }

    @pytest.mark.parametrize("changed", ["claude/.claude/hooks/_shared.sh", "claude/.claude/scripts/_shared.py"])
    def test_sources_sharing_a_name_both_own_its_test_file(self, tmp_path, changed):
        files = {
            "claude/.claude/hooks/_shared.sh": "",
            "claude/.claude/scripts/_shared.py": "",
            "claude/.claude/hooks/tests/test_shared_lib.py": "",
        }

        selected = _selected_by_path(tmp_path, files, [changed])

        assert selected[changed] == {"claude/.claude/hooks/tests/test_shared_lib.py"}

    @pytest.mark.parametrize(
        ("source", "test_file"),
        [
            (
                "claude/.claude/scripts/transcript_analysis/cost.py",
                "claude/.claude/scripts/tests/test_transcript_cost_counts.py",
            ),
            ("evals/review_bench/runner.py", "evals/test_review_bench_runner.py"),
            ("evals/replay_bench/runner.py", "evals/test_replay_bench_runner.py"),
        ],
    )
    def test_a_package_module_selects_the_test_file_carrying_the_package_name(self, tmp_path, source, test_file):
        selected = _selected_by_path(tmp_path, {source: "", test_file: ""}, [source])

        assert selected[source] == {test_file}

    def test_a_deleted_source_still_selects_its_tests(self, tmp_path):
        files = {"claude/.claude/scripts/tests/test_removed_tool.py": ""}

        selected = _selected_by_path(tmp_path, files, ["claude/.claude/scripts/removed-tool.sh"])

        assert selected["claude/.claude/scripts/removed-tool.sh"] == {
            "claude/.claude/scripts/tests/test_removed_tool.py"
        }

    def test_an_awk_source_selects_its_named_test(self, tmp_path):
        source = "claude/.claude/hooks/mask-quotes.awk"
        test_file = "claude/.claude/hooks/tests/test_mask_quotes.py"

        selected = _selected_by_path(tmp_path, {source: "", test_file: ""}, [source])

        assert selected[source] == {test_file}

    @pytest.mark.parametrize("changed", ["docs/marker.md", "claude/.claude/scripts/marker.json"])
    def test_a_non_code_file_selects_nothing_by_name(self, tmp_path, changed):
        files = {changed: "", "claude/.claude/scripts/tests/test_marker.py": ""}

        assert _selected_by_path(tmp_path, files, [changed])[changed] == set()

    def test_longest_name_match_returns_none_for_a_bare_shared_prefix(self):
        assert _named_tests.longest_name_match("test_costly", ["test_cost"]) is None


class TestImportSelection:
    def test_a_changed_test_file_selects_itself_and_the_tests_importing_it(self, tmp_path):
        changed = "claude/.claude/hooks/tests/test_config_lib.py"
        files = {
            changed: "",
            "claude/.claude/scripts/tests/test_parity.py": "from hooks.tests.test_config_lib import ROWS\n",
            "claude/.claude/scripts/tests/test_unrelated.py": "import os\n# test_config_lib\n",
        }

        selected = _selected_by_path(tmp_path, files, [changed])

        assert selected[changed] == {changed, "claude/.claude/scripts/tests/test_parity.py"}

    def test_a_helper_module_selects_its_importers_directly_and_through_another_helper(self, tmp_path):
        changed = "claude/.claude/scripts/tests/_base_helpers.py"
        files = {
            changed: "",
            "claude/.claude/scripts/tests/_outer_helpers.py": "from ._base_helpers import build\n",
            "claude/.claude/scripts/tests/test_direct.py": "from ._base_helpers import build\n",
            "evals/test_through_helper.py": "from scripts.tests import _outer_helpers\n",
        }

        selected = _selected_by_path(tmp_path, files, [changed])

        assert selected[changed] == {"claude/.claude/scripts/tests/test_direct.py", "evals/test_through_helper.py"}

    def test_a_deleted_helper_module_still_selects_its_importers(self, tmp_path):
        files = {"claude/.claude/scripts/tests/test_user.py": "from ._removed_helpers import build\n"}
        changed = "claude/.claude/scripts/tests/_removed_helpers.py"

        selected = _selected_by_path(tmp_path, files, [changed])

        assert selected[changed] == {"claude/.claude/scripts/tests/test_user.py"}

    def test_helpers_that_import_each_other_select_their_importers_once(self, tmp_path):
        changed = "claude/.claude/scripts/tests/_first_helpers.py"
        files = {
            changed: "from ._second_helpers import build\n",
            "claude/.claude/scripts/tests/_second_helpers.py": "from ._first_helpers import build\n",
            "claude/.claude/scripts/tests/test_user.py": "from ._second_helpers import build\n",
        }

        selected = _selected_by_path(tmp_path, files, [changed])

        assert selected[changed] == {"claude/.claude/scripts/tests/test_user.py"}

    def test_the_evals_helper_module_outside_a_tests_directory_selects_its_importers(self, tmp_path):
        changed = "evals/process_test_helpers.py"
        files = {changed: "", "evals/test_gate.py": "import process_test_helpers\n"}

        assert _selected_by_path(tmp_path, files, [changed])[changed] == {"evals/test_gate.py"}

    @pytest.mark.parametrize(
        "changed", ["claude/.claude/scripts/tests/conftest.py", "claude/.claude/tests/helpers.py"],
    )
    def test_conftest_and_helpers_do_not_fan_out_to_their_importers(self, tmp_path, changed):
        files = {
            changed: "",
            "claude/.claude/scripts/tests/test_user.py": "from .conftest import build\nfrom helpers import REPO_ROOT\n",
        }

        assert _selected_by_path(tmp_path, files, [changed])[changed] == set()

    def test_a_helper_imported_only_through_conftest_selects_nothing(self, tmp_path):
        changed = "claude/.claude/scripts/tests/_base_helpers.py"
        files = {
            changed: "",
            "claude/.claude/scripts/tests/conftest.py": "from ._base_helpers import build\n",
            "claude/.claude/scripts/tests/test_user.py": "from .conftest import build\n",
        }

        assert _selected_by_path(tmp_path, files, [changed])[changed] == set()

    def test_a_deleted_test_file_selects_no_path_that_does_not_exist(self, tmp_path):
        changed = "claude/.claude/scripts/tests/test_removed.py"

        assert _selected_by_path(tmp_path, {}, [changed])[changed] == set()

    def test_an_unparsable_test_module_does_not_break_selection(self, tmp_path):
        changed = "claude/.claude/scripts/tests/_base_helpers.py"
        files = {
            changed: "",
            "claude/.claude/scripts/tests/test_broken.py": "def (:\n",
            "claude/.claude/scripts/tests/test_user.py": "from ._base_helpers import build\n",
        }

        assert _selected_by_path(tmp_path, files, [changed])[changed] == {
            "claude/.claude/scripts/tests/test_user.py"
        }

    def test_a_test_file_under_a_fixtures_directory_is_never_selected(self, tmp_path):
        changed = "evals/fixtures/temp-project/tests/test_calculator.py"

        assert _selected_by_path(tmp_path, {changed: ""}, [changed])[changed] == set()


def _sources_without_a_test(sources: list[str], selected: dict[str, set[str]]) -> list[str]:
    return [source for source in sources if not selected[source] and source not in _named_tests.TEST_OVERRIDES]


def _undeclared_omissions(
    name_matched: dict[str, set[str]], overrides: dict[str, tuple[str, ...]], repo_files: list[str],
) -> dict[str, list[str]]:
    """Name-matched tests that a source's override leaves out without _DELIBERATE_OMISSIONS saying so."""
    omissions = {}
    for source, patterns in overrides.items():
        declared = _named_tests.matching_test_files(_DELIBERATE_OMISSIONS.get(source, ()), repo_files)
        omitted = name_matched.get(source, set()) - _named_tests.matching_test_files(patterns, repo_files) - declared
        if omitted:
            omissions[source] = sorted(omitted)
    return omissions


class TestOverrides:
    def test_an_override_replaces_the_name_match(self, tmp_path, monkeypatch):
        source = "plugins/demo/hooks/_lib.sh"
        monkeypatch.setattr(
            _named_tests, "TEST_OVERRIDES", {source: ("plugins/demo/tests/test_*.py",)},
        )
        files = {
            source: "",
            "plugins/demo/tests/test_first.py": "",
            "plugins/demo/tests/test_second.py": "",
            "claude/.claude/hooks/tests/test_lib_other.py": "",
        }

        selected = _selected_by_path(tmp_path, files, [source])

        assert selected[source] == {"plugins/demo/tests/test_first.py", "plugins/demo/tests/test_second.py"}

    def test_every_override_names_an_existing_source_and_existing_test_files(self):
        repo_files = _real_repo_files()

        for source, patterns in _named_tests.TEST_OVERRIDES.items():
            assert source in repo_files, f"TEST_OVERRIDES names {source}, which does not exist"
            for pattern in patterns:
                assert _named_tests.matching_test_files((pattern,), repo_files), (
                    f"TEST_OVERRIDES[{source!r}] pattern {pattern!r} matches no test file"
                )

    def test_every_override_test_file_sits_under_a_ci_root(self):
        repo_files = _real_repo_files()

        for source, patterns in _named_tests.TEST_OVERRIDES.items():
            for test_file in _named_tests.matching_test_files(patterns, repo_files):
                assert test_file.startswith(_mod.FULL_SUITE_TARGETS), (
                    f"TEST_OVERRIDES[{source!r}] names {test_file}, which the selector drops"
                )

    def test_no_override_shadows_a_name_matched_test_without_saying_so(self, monkeypatch):
        repo_files = _real_repo_files()
        overrides = _named_tests.TEST_OVERRIDES
        monkeypatch.setattr(_named_tests, "TEST_OVERRIDES", {})
        monkeypatch.setattr(_named_tests, "ADDED_TESTS", {})
        name_matched = _named_tests.tests_for_changed_paths(overrides, repo_files, repo_root=REPO_ROOT)

        assert _undeclared_omissions(name_matched, overrides, repo_files) == {}, (
            "add the test to the source's TEST_OVERRIDES entry, or declare it in _DELIBERATE_OMISSIONS"
        )

    def test_an_override_that_shadows_a_name_matched_test_is_reported(self):
        source = "claude/.claude/scripts/check.py"
        named = "claude/.claude/scripts/tests/test_check.py"
        other = "claude/.claude/scripts/tests/test_other.py"

        omissions = _undeclared_omissions({source: {named}}, {source: (other,)}, [named, other])

        assert omissions == {source: [named]}

    @pytest.mark.parametrize(
        ("changed", "pinning_test"),
        [
            (".github/workflows/tests.yml", "claude/.claude/tests/test_ci_workflow_gates.py"),
            (".github/workflows/tests.yml", "claude/.claude/tests/test_ci_path_filter.py"),
            (".github/workflows/tests.yml", "claude/.claude/scripts/tests/test_select_tests.py"),
            (".github/workflows/tests.yml", "claude/.claude/hooks/tests/test_git_floor.py"),
            (".github/workflows/tests.yml", "claude/.claude/hooks/tests/test_shfmt_version.py"),
            (".github/workflows/tests.yml", "claude/.claude/hooks/tests/test_python_floor.py"),
            (".github/workflows/tests.yml", "claude/.claude/scripts/tests/test_ci_python_pin_lib.py"),
            (".github/workflows/tests.yml", "claude/.claude/tests/test_ci_python_matches_dev_interpreter.py"),
            (".github/workflows/tests.yml", "claude/.claude/tests/test_ci_fresh_install.py"),
            (".github/workflows/macos-gate-tests.yml", "claude/.claude/tests/test_ci_macos_gate_workflow.py"),
            (".github/workflows/macos-gate-tests.yml", "claude/.claude/tests/test_ci_python_matches_dev_interpreter.py"),
            (".github/workflows/macos-gate-tests.yml", "claude/.claude/hooks/tests/test_shfmt_version.py"),
            ("scripts/ci-install-pinned-shfmt.sh", "claude/.claude/hooks/tests/test_shfmt_version.py"),
            (".claude/settings.json", "claude/.claude/hooks/tests/test_hook_alignment.py"),
            (".claude/settings.json", "claude/.claude/hooks/tests/test_claude_md_excludes.py"),
            (".claude/settings.json", "claude/.claude/scripts/tests/test_review_pr_post.py"),
            (".claude/settings.json", "claude/.claude/scripts/tests/test_select_tests_ask_rules.py"),
            ("claude/.claude/settings.base.json", "claude/.claude/hooks/tests/test_hook_alignment.py"),
            ("claude/.claude/settings.base.json", "claude/.claude/hooks/tests/test_config_lib.py"),
            ("claude/.claude/settings.base.json", "claude/.claude/hooks/tests/test_claude_md_excludes.py"),
            ("claude/.claude/settings.base.json", "claude/.claude/hooks/tests/test_doc_counts.py"),
            ("claude/.claude/settings.base.json", "claude/.claude/scripts/tests/test_claude_enable_tool.py"),
            ("claude/.claude/settings.base.json", "claude/.claude/scripts/tests/test_review_pr_post.py"),
            ("claude/.claude/hooks/config-keys.psv", "claude/.claude/hooks/tests/test_config_lib.py"),
            (".claude/private-projects-optin", "claude/.claude/hooks/tests/test_deny_private_project_refs.py"),
            (".claude/claude-config-identity", "claude/.claude/hooks/tests/test_require_stow_reminder.py"),
            ("plugins/npm-semver/hooks/hooks.json", "claude/.claude/hooks/tests/test_hook_alignment.py"),
            ("plugins/skill-management/hooks/hooks.json", "claude/.claude/hooks/tests/test_require_skill_review.py"),
            (
                "plugins/skill-management/hooks/hooks.json",
                "claude/.claude/hooks/tests/test_provision_validator_venv.py",
            ),
            (
                "claude/.claude/scripts/cursor-adapter/tool-map.json",
                "claude/.claude/scripts/tests/test_cursor_adapter_gates_self_protection.py",
            ),
            (
                "claude/.claude/scripts/cursor-adapter/field-table.json",
                "claude/.claude/scripts/tests/test_cursor_adapter_translate.py",
            ),
            (
                "claude/.claude/scripts/cursor-adapter/parity-exceptions.json",
                "claude/.claude/hooks/tests/test_cursor_adapter_gate_matrix_arms.py",
            ),
            ("claude/.claude/agents/Explore.md", "claude/.claude/hooks/tests/test_agent_roster.py"),
            ("claude/.claude/agents/ciso-reviewer.md", "claude-skills/skills/tests/test_review_dispatch_contracts.py"),
            (
                "claude-skills/skills/durable-text/SKILL.md",
                "claude-skills/skills/tests/test_durable_text_skill.py",
            ),
            (
                "claude-skills/skills/resume-context/SKILL.md",
                "claude-skills/skills/tests/test_handoff_and_resume_skills.py",
            ),
        ],
    )
    def test_a_workflow_gate_or_permission_file_selects_the_tests_pinning_it(self, changed, pinning_test):
        selected = _named_tests.tests_for_changed_paths([changed], _real_repo_files(), repo_root=REPO_ROOT)

        assert pinning_test in selected[changed]

    def test_every_file_carrying_the_bash_floor_copy_selects_the_below_floor_tests(self):
        """The Ubuntu CI job has no bash below the floor, so only a machine that has one,
        such as the macOS job's runner, checks these files under it."""
        repo_files = _real_repo_files()
        floor_copies = [path.relative_to(REPO_ROOT).as_posix() for path in FLOOR_COPIES]
        assert {"claude/.claude/hooks/_config.sh", "plugins/npm-semver/hooks/_lib.sh"} <= set(floor_copies)

        selected = _named_tests.tests_for_changed_paths(floor_copies, repo_files, repo_root=REPO_ROOT)

        floor_test = "claude/.claude/hooks/tests/test_bash_floor.py"
        assert [path for path in floor_copies if floor_test not in selected[path]] == [], (
            "give each file a TEST_OVERRIDES entry in _named_tests.py that names test_bash_floor.py"
        )
        # test_install_sh_bash_floor.py runs the real _config.sh under a below-floor bash, and no plugin copy.
        install_floor_test = "claude/.claude/hooks/tests/test_install_sh_bash_floor.py"
        assert install_floor_test in selected["claude/.claude/hooks/_config.sh"]

    def test_every_hook_registration_adapter_table_and_agent_has_an_override(self):
        """Neither a file name nor an import leads from these to a test."""
        patterns = (
            "plugins/*/hooks/hooks.json",
            "claude/.claude/scripts/cursor-adapter/*.json",
            "claude/.claude/agents/*.md",
            "plugins/*/agents/*.md",
        )
        config_files = [
            path for path in _real_repo_files() if any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)
        ]
        assert {
            "plugins/npm-semver/hooks/hooks.json",
            "claude/.claude/scripts/cursor-adapter/tool-map.json",
            "claude/.claude/agents/Explore.md",
        } <= set(config_files)

        assert [path for path in config_files if not _named_tests.TEST_OVERRIDES.get(path)] == [], (
            "give each file a TEST_OVERRIDES entry in _named_tests.py naming the tests that pin it"
        )

    def test_every_package_prefix_names_an_existing_package(self):
        for package in _named_tests.PACKAGE_TEST_PREFIXES:
            assert (REPO_ROOT / package / "__init__.py").is_file(), f"PACKAGE_TEST_PREFIXES names {package}"

    def test_every_hook_and_script_has_a_named_test_or_an_override(self, monkeypatch):
        # An added test would give every hooks/*.sh file a test, named for it or not.
        monkeypatch.setattr(_named_tests, "ADDED_TESTS", {})
        repo_files = _real_repo_files()
        sources = [
            path for path in repo_files
            if path.startswith(_HOOK_AND_SCRIPT_ROOTS) and _named_tests.is_named_source(path)
        ]
        assert {
            "claude/.claude/hooks/_lib.sh",
            "claude/.claude/scripts/select-tests.py",
            "install-dev.sh",
            "install.sh",
            "plugins/lovable-cloud/scripts/new-migration",
            "scripts/list-shell-files.sh",
        } <= set(sources)

        selected = _named_tests.tests_for_changed_paths(sources, repo_files, repo_root=REPO_ROOT)

        assert _sources_without_a_test(sources, selected) == [], (
            "name a test file for each source, or give it a TEST_OVERRIDES entry in _named_tests.py"
        )

    def test_a_source_with_no_named_test_and_no_override_is_reported(self, tmp_path):
        source = "claude/.claude/hooks/unnamed-gate.sh"
        selected = _selected_by_path(tmp_path, {source: ""}, [source])

        assert _sources_without_a_test([source], selected) == [source]


class TestAddedTests:
    def test_an_added_test_joins_a_name_match_and_an_override(self, tmp_path, monkeypatch):
        named = "demo/hooks/named-gate.sh"
        overridden = "demo/hooks/overridden-gate.sh"
        unmatched = "demo/docs/notes.md"
        monkeypatch.setattr(_named_tests, "TEST_OVERRIDES", {overridden: ("demo/tests/test_override.py",)})
        monkeypatch.setattr(_named_tests, "ADDED_TESTS", {"demo/hooks/*.sh": ("demo/tests/test_added.py",)})
        files = {
            named: "",
            overridden: "",
            unmatched: "",
            "demo/tests/test_named_gate.py": "",
            "demo/tests/test_override.py": "",
            "demo/tests/test_added.py": "",
        }

        selected = _selected_by_path(tmp_path, files, [named, overridden, unmatched])

        assert selected == {
            unmatched: set(),
            named: {"demo/tests/test_named_gate.py", "demo/tests/test_added.py"},
            overridden: {"demo/tests/test_override.py", "demo/tests/test_added.py"},
        }

    def test_every_hook_shell_file_selects_the_hook_alignment_test(self):
        hook_files = [
            path.relative_to(REPO_ROOT).as_posix()
            for pattern in ("claude/.claude/hooks/*.sh", "plugins/*/hooks/*.sh")
            for path in REPO_ROOT.glob(pattern)
        ]
        assert {
            "claude/.claude/hooks/require-code-review.sh",
            "plugins/npm-semver/hooks/require-npm-version-bump.sh",
            "claude/.claude/hooks/_lib.sh",
            "claude/.claude/hooks/_config.sh",
            "plugins/npm-semver/hooks/_lib.sh",
        } <= set(hook_files)

        selected = _named_tests.tests_for_changed_paths(hook_files, _real_repo_files(), repo_root=REPO_ROOT)

        assert [path for path in hook_files if _HOOK_ALIGNMENT_TEST not in selected[path]] == []
