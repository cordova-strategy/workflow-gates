"""Tests of shared test fixtures and helpers, conftest's among them. This file deliberately loads no transcript-analysis.py shim,
so a fixture that comes to depend on the shim fails here first."""
import os
import subprocess
from pathlib import Path

import pytest
from helpers import ARCHIVE_FREE_HOME, stub_git_worktree_listing, worktree_porcelain
from transcript_analysis import (
    archived_sessions,
    corpus,
    cost_ledger,
    ledger_common,
    pr_cost_ledger,
    redaction,
    scope,
    session_scan,
)

from ._git_worktree_helpers import OTHER_REPOSITORY_CANARY_SKILL, init_repository_tracking, init_repository_tracking_canary_skill
from ._report_args_helpers import _scope_no_redact_extra_dirs_args, _scope_since_args
from ._report_output_helpers import _table_cols
from .conftest import _pin_transcript_corpus_lookups, _stub_one_worktree_repo, _this_repo_args, archive_free_env

_LEDGER_PATH_SENTINEL = "/zz-ledger-path-sentinel/pr-cost-ledger.tsv"


def test_pin_transcript_corpus_lookups_unsets_both_ledger_paths_and_pins_both_corpus_variables(tmp_path, monkeypatch):
    monkeypatch.setenv("PR_COST_LEDGER_PATH", _LEDGER_PATH_SENTINEL)
    monkeypatch.setenv("COST_LEDGER_PATH", _LEDGER_PATH_SENTINEL)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "unpinned")
    monkeypatch.setenv("TRANSCRIPT_CONFIG_DIRS_FILE", "unpinned")

    _pin_transcript_corpus_lookups(tmp_path, monkeypatch)

    assert "PR_COST_LEDGER_PATH" not in os.environ
    assert "COST_LEDGER_PATH" not in os.environ
    assert os.environ["CLAUDE_CONFIG_DIR"] == str(tmp_path / "isolated-claude-config")
    assert os.environ["TRANSCRIPT_CONFIG_DIRS_FILE"] == str(tmp_path / "nonexistent-transcript-config-dirs")


class TestAutouseIsolationAppliesTheCorpusPin:
    """Wires _isolate_transcript_corpus_lookups to the pin helper. The class-scoped fixture sets both ledger-path
    variables before the function-scoped autouse fixture runs, so only that fixture's own call can remove them."""

    @pytest.fixture(scope="class", autouse=True)
    def _ledger_path_set_before_autouse_isolation(self):
        with pytest.MonkeyPatch.context() as class_scoped_monkeypatch:
            class_scoped_monkeypatch.setenv("PR_COST_LEDGER_PATH", _LEDGER_PATH_SENTINEL)
            class_scoped_monkeypatch.setenv("COST_LEDGER_PATH", _LEDGER_PATH_SENTINEL)
            yield

    def test_ledger_paths_are_unset_in_the_test_body(self):
        assert "PR_COST_LEDGER_PATH" not in os.environ
        assert "COST_LEDGER_PATH" not in os.environ


class TestAutouseIsolationPinsTheTranscriptArchive:
    """The class-scoped fixture fills one kept archive and one registry entry before the function-scoped autouse
    fixture runs, so only that fixture's own call can leave the test body with both empty."""

    @pytest.fixture(scope="class", autouse=True)
    def _archive_state_filled_before_autouse_isolation(self):
        kept_archive = archived_sessions.RootArchive(archived_sessions.ArchiveOutcome.NONE, Path("/zz-config"), Path("/zz-root"))
        with pytest.MonkeyPatch.context() as class_scoped_monkeypatch:
            class_scoped_monkeypatch.setitem(archived_sessions._KEPT_ARCHIVES, Path("/zz-config"), kept_archive)
            class_scoped_monkeypatch.setitem(corpus._ARCHIVED_GENERATIONS, Path("/zz-plain"), Path("/zz-generation"))
            yield

    def test_both_are_empty_and_the_archive_home_is_archive_free_in_the_test_body(self):
        assert archived_sessions._KEPT_ARCHIVES == {}
        assert corpus._ARCHIVED_GENERATIONS == {}
        assert session_scan._archive_home() == ARCHIVE_FREE_HOME


@pytest.mark.parametrize("form", ["no-home", "inherited-home", "default-form", "home-the-caller-chose"])
def test_archive_free_env_replaces_an_absent_or_inherited_home_and_keeps_a_chosen_one(monkeypatch, form):
    monkeypatch.setenv("HOME", "/zz-inherited-home")
    passed = {
        "no-home": {"PATH": "/zz-bin"},
        "inherited-home": {"PATH": "/zz-bin", "HOME": "/zz-inherited-home"},
        "default-form": None,
        "home-the-caller-chose": {"PATH": "/zz-bin", "HOME": "/zz-chosen-home"},
    }[form]
    snapshot = None if passed is None else dict(passed)

    result = archive_free_env() if passed is None else archive_free_env(passed)

    assert result["HOME"] == ("/zz-chosen-home" if form == "home-the-caller-chose" else ARCHIVE_FREE_HOME)
    assert result is not passed
    assert passed == snapshot
    assert os.environ["HOME"] == "/zz-inherited-home"


def test_fake_projects_patches_every_config_dir_binding_without_a_shim(fake_projects, tmp_path):
    assert "_mod" not in globals()
    # Reading vars(scope) never triggers the lazy PROJECTS_DIR resolution that attribute access runs.
    # A cached lazy value and the fixture's setattr both leave a real entry.
    # Only a value equal to this test's projects directory therefore proves the patch.
    assert vars(scope)["PROJECTS_DIR"] == fake_projects.parent
    assert scope.config_dir() == tmp_path
    assert cost_ledger.config_dir() == tmp_path
    assert ledger_common.config_dir() == tmp_path
    assert pr_cost_ledger.config_dir() == tmp_path


def test_cost_ledger_fixtures_patch_their_targets_without_a_shim(
    cost_ledger_file, cost_ledger_enabled
):
    assert cost_ledger._cost_ledger_path() == cost_ledger_file
    assert cost_ledger.config_dir() == cost_ledger_enabled
    assert ledger_common.config_dir() == cost_ledger_enabled


class TestStubGitWorktreeListingHelper:
    def test_scope_resolution_sees_the_stubbed_listing_and_working_directory(self, monkeypatch):
        stub_git_worktree_listing(
            monkeypatch, worktree_porcelain("/repo/main", "/repo/wt"), "/repo/wt/nested", "/repo/wt",
        )

        assert scope._repo_scoped_project_slugs("buckets") == ["-repo-main", "-repo-wt"]

    @pytest.mark.parametrize(
        "unstubbed_git_argv",
        [["git", "status"], ["git", "worktree", "list"], ["git", "worktree", "list", "--porcelain", "-z"]],
        ids=["other-subcommand", "listing-without-porcelain", "listing-with-extra-flag"],
    )
    def test_a_git_call_other_than_the_two_it_stubs_fails_the_test(self, monkeypatch, unstubbed_git_argv):
        stub_git_worktree_listing(monkeypatch, worktree_porcelain("/repo/main"), "/repo/main", "/repo/main")

        with pytest.raises(AssertionError):
            scope.subprocess.run(unstubbed_git_argv)


class TestStubOneWorktreeRepoHelper:
    def test_git_and_cwd_answer_for_the_given_worktree_and_another_git_call_fails(self, monkeypatch):
        _stub_one_worktree_repo(monkeypatch, "/repo/solo")

        listing = scope.subprocess.run(["git", "worktree", "list", "--porcelain"])
        toplevel = scope.subprocess.run(["git", "rev-parse", "--show-toplevel"])

        assert [line for line in listing.stdout.splitlines() if line.startswith("worktree ")] == ["worktree /repo/solo"]
        assert toplevel.stdout == "/repo/solo\n"
        assert os.getcwd() == "/repo/solo"
        with pytest.raises(AssertionError):
            scope.subprocess.run(["git", "status"])


class TestScrubbedGitEnvironment:
    """The class-scoped fixture sets every locating variable before the function-scoped monkeypatch the fixture under
    test uses, and tears down after it.

    Its teardown asserts each variable is back to the value it set, which only holds once that monkeypatch has undone.
    """

    @pytest.fixture(scope="class", autouse=True)
    def _locating_variables_set_around_the_fixture(self):
        with pytest.MonkeyPatch.context() as class_scoped_monkeypatch:
            for variable in redaction._REPOSITORY_LOCATING_GIT_VARIABLES:
                class_scoped_monkeypatch.setenv(variable, "/zz-git-variable-sentinel")
            yield
            for variable in redaction._REPOSITORY_LOCATING_GIT_VARIABLES:
                assert os.environ.get(variable) == "/zz-git-variable-sentinel", f"{variable} was not restored"

    @pytest.mark.usefixtures("scrubbed_git_environment")
    def test_every_variable_production_strips_is_absent_in_the_test_body(self):
        assert redaction._REPOSITORY_LOCATING_GIT_VARIABLES.isdisjoint(os.environ)


@pytest.mark.usefixtures("scrubbed_git_environment")
class TestInitRepositoryTracking:
    def _indexed_paths(self, repository_root) -> set[str]:
        listing = subprocess.run(
            ["git", "ls-files", "-z"], cwd=repository_root, capture_output=True, text=True, check=True,
        ).stdout
        return set(listing.split("\0")) - {""}

    def test_index_holds_the_tracked_paths_and_the_tree_also_holds_the_untracked_ones(self, tmp_path):
        repository_root = init_repository_tracking(
            tmp_path / "repo", tracked=["a/tracked.md"], untracked=["b/untracked.md"],
        )

        assert self._indexed_paths(repository_root) == {"a/tracked.md"}
        assert (repository_root / "b" / "untracked.md").is_file()

    def test_canary_repository_tracks_the_canary_skill_as_a_project_skill(self, tmp_path):
        repository_root = init_repository_tracking_canary_skill(tmp_path / "repo")

        assert self._indexed_paths(repository_root) == {f".claude/skills/{OTHER_REPOSITORY_CANARY_SKILL}/SKILL.md"}


class TestThisRepoArgs:
    def test_seeded_slug_names_the_project_directory_the_fake_projects_fixture_creates(self, fake_projects):
        assert fake_projects.name == _this_repo_args()._this_repo_slugs[0]


class TestScopeSinceArgs:
    def test_each_named_option_is_filled_with_the_value_passed(self):
        args = _scope_since_args(projects="proj-*", this_repo=True, since="7d")

        assert (args.projects, args.this_repo, args.since) == ("proj-*", True, "7d")


class TestScopeNoRedactExtraDirsArgs:
    @pytest.mark.parametrize(("this_repo", "no_redact"), [(True, False), (False, True)])
    def test_each_named_option_is_filled_with_the_value_passed(self, this_repo, no_redact):
        args = _scope_no_redact_extra_dirs_args(
            projects="proj-*", this_repo=this_repo, no_redact=no_redact, extra_config_dirs=["/extra"],
        )

        assert (args.projects, args.this_repo, args.no_redact, args.extra_config_dirs) == (
            "proj-*", this_repo, no_redact, ["/extra"],
        )


class TestTableColsHelper:
    """Unit tests for the _table_cols helper — verifies the safety properties
    the refactor depends on."""

    def test_basic_column_lookup(self):
        out = "Branch Lead Main\nfeat   1    0  \n"
        cols = _table_cols(out, header_contains="Lead", row_contains="feat")
        assert cols["Lead"] == "1"
        assert cols["Main"] == "0"

    def test_drop_leading_labels(self):
        out = "Branch Thread Opus Sonnet\nmain   main   1    2\n       sidechain 0  1\n"
        # sidechain row has Branch suppressed — one fewer leading token
        cols = _table_cols(out, header_contains="Thread", row_contains="sidechain",
                           drop_leading_labels=1)
        assert cols["Thread"] == "sidechain"
        assert cols["Opus"] == "0"
        assert cols["Sonnet"] == "1"

    def test_row_not_unique_raises(self):
        out = "Branch Lead\nfeat   1\nfeat   2\n"
        with pytest.raises(AssertionError, match="not unique"):
            _table_cols(out, header_contains="Lead", row_contains="feat")

    def test_row_too_few_tokens_raises(self):
        out = "Branch Lead Main\nfeat   1\n"
        with pytest.raises(AssertionError, match="fewer cells"):
            _table_cols(out, header_contains="Lead", row_contains="feat")

    def test_max_labels_excludes_trailing_multiword_header(self):
        # "Top subagent types" is 3 header tokens but 1 data token (—); max_labels=4
        # limits to Branch/Sess/Spawns/CR so the assertion len(values)>=len(labels) passes.
        out = "Branch Sess Spawns CR Top subagent types\nfeat   1    0      2 —\n"
        cols = _table_cols(out, header_contains="Spawns", row_contains="feat", max_labels=4)
        assert cols["Spawns"] == "0"
        assert cols["CR"] == "2"

    def test_row_startswith_excludes_indented_lines(self):
        # "code-review" appears at column 0 in the data row and indented in the summary.
        out = "skill  top-level user-slash\ncode-review  1  0\n  code-review (1 top)\n"
        cols = _table_cols(out, header_contains="user-slash", row_contains="code-review",
                           row_startswith=True)
        assert cols["top-level"] == "1"
        assert cols["user-slash"] == "0"

    def test_header_not_unique_raises(self):
        # Two lines both contain "Lead" → header ambiguity must raise, not silently pick one.
        out = "Bin Lead Main\n2026-W20 1 0\nLead row duplicate 0 1\n"
        with pytest.raises(AssertionError, match="not unique"):
            _table_cols(out, header_contains="Lead", row_contains="2026-W20")

    def test_occurrence_scoping_excludes_content_after_the_selected_block(self):
        """occurrence=N must stop its row/header search at its own table's
        boundary (next blank line or next header-containing line), not
        search to the end of `out` — every existing occurrence= call site
        (reviewer-yield's Table 2, always the last table printed, with a
        composite row_contains already globally unique) would stay green
        even if that boundary were dropped, since there is nothing after
        Table 2 for an unscoped search to leak into. This fixture puts a
        second occurrence directly after the first's true boundary, with a
        row that would also satisfy `row_contains` if the boundary weren't
        enforced — occurrence=1 must select only the first table's row."""
        out = "\n".join([
            "Header      Count",
            "------------------",
            "alpha           1",
            "",
            "Header      Count",
            "------------------",
            "alpha           2",
        ])
        cols = _table_cols(out, header_contains="Header", row_contains="alpha", occurrence=1)
        assert cols["Count"] == "1"
