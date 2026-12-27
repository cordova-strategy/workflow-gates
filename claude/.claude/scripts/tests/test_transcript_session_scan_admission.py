"""session_scan.py's --this-repo admission rule, its union across roots, and the live/unlisted project-dir counts."""
import os
from collections import Counter

import pytest
from transcript_analysis import scope, session_scan

from ._worktree_admission_helpers import (
    _MODEL,
    _WORKTREES_INFIX,
    _branches_read,
    _this_repo_args,
    _write_session_dirs,
)
from .conftest import _asst, _write_jsonl


class TestRepoProjectDirMatcherPredicates:
    @pytest.mark.parametrize(
        ("slugs", "name", "admitted", "live"),
        [
            pytest.param(["-repo-main"], "-repo-main", True, True, id="main-slug-is-live"),
            pytest.param(
                ["-repo-main", "-repo-main--claude-worktrees-live"], "-repo-main--claude-worktrees-live", True, True,
                id="live-linked-slug-is-live",
            ),
            pytest.param(["-elsewhere-wt"], "-elsewhere-wt", True, True, id="live-slug-outside-worktrees-dir"),
            pytest.param(["-repo-main"], "-repo-main--claude-worktrees-gone", True, False, id="prefix-extended-is-unlisted"),
            pytest.param(
                ["-repo-main"], "-repo-main--claude-worktrees-live--claude-worktrees-nested", True, False,
                id="nested-worktree-is-unlisted",
            ),
            pytest.param(["-repo-main"], "-repo-main--claude-worktrees-", False, False, id="bare-prefix-is-rejected"),
            pytest.param(["-repo-main"], "-repo-main-fork", False, False, id="sibling-fork-is-rejected"),
            pytest.param(["-repo-main"], "-repo-main-sub", False, False, id="main-subdirectory-is-rejected"),
            pytest.param(
                ["-repo-main"], "-repo-main-fork--claude-worktrees-x", False, False,
                id="sibling-fork-worktree-dir-is-rejected",
            ),
            pytest.param(
                ["-repo-main"], "-repo-main-sub--claude-worktrees-x", False, False,
                id="main-subdirectory-worktree-dir-is-rejected",
            ),
            pytest.param(["-repo-main"], "-Repo-Main", False, False, id="case-variant-of-live-slug-is-rejected"),
            pytest.param(
                ["-repo-main"], "-repo-main--Claude-Worktrees-x", False, False,
                id="case-variant-of-infix-is-rejected",
            ),
            pytest.param(
                ["-repo-main", "-elsewhere-wt"], "-elsewhere-wt--claude-worktrees-x", False, False,
                id="prefix-of-a-non-first-slug-is-rejected",
            ),
            pytest.param(
                ["-work-app"], "-data-work-app--claude-worktrees-x", False, False,
                id="prefix-sitting-mid-name-is-rejected",
            ),
            pytest.param(["-repo-main"], "-home-user-unrelated", False, False, id="unrelated-is-rejected"),
            pytest.param(["-r*-main"], "-rX-main--claude-worktrees-y", False, False, id="glob-metacharacter-is-literal"),
            pytest.param([], "-repo-main--claude-worktrees-gone", False, False, id="empty-slugs-admit-nothing"),
            pytest.param([], "--claude-worktrees-x", False, False, id="empty-slugs-with-infix-only-name"),
        ],
    )
    def test_admits_and_is_live_follow_the_rule(self, slugs, name, admitted, live):
        matcher = session_scan._repo_project_dir_matcher(slugs)

        assert matcher.admits(name) is admitted
        assert matcher.is_live(name) is live


class TestThisRepoAdmitsUnlistedWorktreeDirs:
    def test_prefix_admits_unlisted_worktree_dirs_and_rejects_near_misses(self, tmp_path):
        slugs = ["-repo-main", "-repo-main--claude-worktrees-live", "-elsewhere-wt"]
        root = tmp_path / "projects"
        _write_session_dirs(
            root, *slugs,
            "-repo-main--claude-worktrees-gone",
            "-repo-main--claude-worktrees-live--claude-worktrees-nested",
            "-repo-main--claude-worktrees-",
            "-repo-main-fork",
            "-repo-main-fork--claude-worktrees-x",
            "-elsewhere-wt--claude-worktrees-x",
            "-data-repo-main--claude-worktrees-x",
            "-home-user-unrelated",
        )

        sessions = list(session_scan._iter_scoped_sessions(slugs, False, roots=[root]))

        assert _branches_read(sessions) == sorted([
            *slugs,
            "-repo-main--claude-worktrees-gone",
            "-repo-main--claude-worktrees-live--claude-worktrees-nested",
        ])

    def test_a_glob_metacharacter_in_the_main_slug_is_matched_literally(self, tmp_path):
        root = tmp_path / "projects"
        _write_session_dirs(root, "-r*-main--claude-worktrees-y", "-rX-main--claude-worktrees-y")

        sessions = list(session_scan._iter_scoped_sessions(["-r*-main"], False, roots=[root]))

        assert _branches_read(sessions) == ["-r*-main--claude-worktrees-y"]

    def test_empty_slugs_admit_nothing(self, tmp_path):
        root = tmp_path / "projects"
        _write_session_dirs(root, "-repo-main--claude-worktrees-gone", _WORKTREES_INFIX + "x")

        assert list(session_scan._iter_scoped_sessions([], False, roots=[root])) == []
        assert session_scan._scan_root_transcripts(root, "*", slugs=[]) == (0, 0)
        _sessions, label = scope._resolve_project_scope(_this_repo_args([]), "buckets", roots=[root])
        assert label == "this repo (0 project dirs: 0 live, 0 unlisted)"

    def test_lookalike_sibling_and_foreign_clone_dirs_are_admitted_as_an_accepted_residual(self, tmp_path):
        """Pins a known, accepted residual risk: admission is by directory name alone.
        A sibling directory whose slug starts with the main checkout's slug plus the worktrees infix, and a foreign
        repo cloned under the worktrees directory, are therefore both read as this repo's. A change that alters
        that posture, in either direction, must fail this test."""
        lookalike_sibling = "-repo-main--claude-worktrees-x"
        foreign_clone = "-repo-main--claude-worktrees-clone"
        root = tmp_path / "projects"
        _write_session_dirs(root, lookalike_sibling, foreign_clone)

        sessions = list(session_scan._iter_scoped_sessions(["-repo-main"], False, roots=[root]))

        assert _branches_read(sessions) == sorted([lookalike_sibling, foreign_clone])


class TestThisRepoUnionsAcrossRoots:
    """--this-repo (and, at the _iter_scoped_sessions layer it shares, every
    other slug-scoped caller) unions across every resolved root, whether
    those roots came from a declared-roots file or from cost's own explicit
    --config-dir extras -- the union mechanism at this layer is the same
    regardless of which resolver assembled `roots`."""

    def test_multi_root_slug_match_is_name_only_and_dedupes_across_roots(self, tmp_path):
        """Direct coverage of _iter_scoped_sessions(roots=[a, b]): the same
        slug present under two roots unions both sessions, and a third root
        that's a symlink alias to one of the first two contributes no
        duplicate (dedup spans every root, not just identical-path roots)."""
        root_a = tmp_path / "acct-a"
        proj_a = root_a / "-repo-main"
        proj_a.mkdir(parents=True)
        _write_jsonl(proj_a / "sess-a.jsonl", [_asst("claude-sonnet-4-6", branch="from-root-a")])

        root_b = tmp_path / "acct-b"
        proj_b = root_b / "-repo-main"
        proj_b.mkdir(parents=True)
        _write_jsonl(proj_b / "sess-b.jsonl", [_asst("claude-sonnet-4-6", branch="from-root-b")])

        root_c_alias = tmp_path / "acct-a-alias"
        root_c_alias.symlink_to(root_a)

        sessions = list(session_scan._iter_scoped_sessions(
            ["-repo-main"], False, roots=[root_a, root_b, root_c_alias],
        ))
        branches_seen = {rec["gitBranch"] for _jsonl, records in sessions for rec in records}
        assert branches_seen == {"from-root-a", "from-root-b"}
        assert len(sessions) == 2  # root_c_alias contributes no duplicate of root_a's session

    def test_this_repo_excludes_foreign_project_dirs_under_extra_root(self, tmp_path):
        """The minimization guard that replaces the (out-of-scope-here)
        refusal on cost's --this-repo + --config-dir combination — must not
        be skipped: a directory under a declared
        root that isn't one of the resolved worktree slugs stays excluded,
        proving the union doesn't widen matching to every project on that root."""
        root_a = tmp_path / "acct-a"
        proj_a = root_a / "-repo-main"
        proj_a.mkdir(parents=True)
        _write_jsonl(proj_a / "sess-a.jsonl", [_asst("claude-sonnet-4-6", branch="from-root-a")])

        root_b = tmp_path / "acct-b"
        proj_b_matching = root_b / "-repo-main"
        proj_b_matching.mkdir(parents=True)
        _write_jsonl(proj_b_matching / "sess-b.jsonl", [_asst("claude-sonnet-4-6", branch="from-root-b")])
        proj_b_foreign = root_b / "-home-user-unrelated-secret-clientname"
        proj_b_foreign.mkdir(parents=True)
        _write_jsonl(proj_b_foreign / "sess-foreign.jsonl", [_asst("claude-sonnet-4-6", branch="foreign-branch")])

        sessions = list(session_scan._iter_scoped_sessions(["-repo-main"], False, roots=[root_a, root_b]))
        branches_seen = {rec["gitBranch"] for _jsonl, records in sessions for rec in records}
        assert branches_seen == {"from-root-a", "from-root-b"}
        assert "foreign-branch" not in branches_seen

    def test_slug_match_excludes_a_sibling_directory_whose_name_extends_the_slug(self, tmp_path):
        """The name match is equality: a slug plus a suffix, or a strict prefix of the slug, is a different project."""
        root = tmp_path / "acct"
        exact_dir = root / "-r-main"
        near_miss_sibling = root / "-r-main-fork"
        parent_path_sibling = root / "-r"
        for project_dir in (exact_dir, near_miss_sibling, parent_path_sibling):
            project_dir.mkdir(parents=True)
        _write_jsonl(exact_dir / "s.jsonl", [_asst("claude-sonnet-4-6", branch="from-exact-dir")])
        _write_jsonl(near_miss_sibling / "s.jsonl", [_asst("claude-sonnet-4-6", branch="from-near-miss-sibling")])
        _write_jsonl(parent_path_sibling / "s.jsonl", [_asst("claude-sonnet-4-6", branch="from-parent-path-dir")])
        sessions = list(session_scan._iter_scoped_sessions(["-r-main"], False, roots=[root]))
        branches_seen = {rec["gitBranch"] for _jsonl, records in sessions for rec in records}
        assert branches_seen == {"from-exact-dir"}

    def test_slug_is_matched_as_a_literal_name_not_a_glob(self, tmp_path):
        """A slug holding `*` selects only that exact name: the iterator's literal-name contract for caller-supplied slugs."""
        root = tmp_path / "acct"
        literal_dir = root / "-r*-main"
        glob_sibling = root / "-rX-main"
        literal_dir.mkdir(parents=True)
        glob_sibling.mkdir(parents=True)
        _write_jsonl(literal_dir / "s.jsonl", [_asst("claude-sonnet-4-6", branch="from-literal-dir")])
        _write_jsonl(glob_sibling / "s.jsonl", [_asst("claude-sonnet-4-6", branch="from-glob-sibling")])
        sessions = list(session_scan._iter_scoped_sessions(["-r*-main"], False, roots=[root]))
        branches_seen = {rec["gitBranch"] for _jsonl, records in sessions for rec in records}
        assert branches_seen == {"from-literal-dir"}


class TestThisRepoProjectDirCounts:
    def test_live_count_follows_the_dirs_present_not_the_number_of_live_slugs(self, tmp_path):
        slugs = ["-repo-main", "-repo-main--claude-worktrees-live", "-repo-main--claude-worktrees-nodir"]
        root = tmp_path / "projects"
        _write_session_dirs(root, slugs[0], slugs[1], "-repo-main--claude-worktrees-gone")

        _sessions, label = scope._resolve_project_scope(_this_repo_args(slugs), "buckets", roots=[root])

        assert label == "this repo (3 project dirs: 2 live, 1 unlisted)"

    def test_counts_follow_resolved_paths_across_roots(self, tmp_path):
        root_a = tmp_path / "acct-a"
        root_b = tmp_path / "acct-b"
        root_a_alias = tmp_path / "acct-a-alias"
        _write_session_dirs(root_a, "-repo-main", "-repo-main--claude-worktrees-gone")
        _write_session_dirs(root_b, "-repo-main--claude-worktrees-gone", "-repo-main--claude-worktrees-other")
        root_a_alias.symlink_to(root_a)

        sessions, label = scope._resolve_project_scope(
            _this_repo_args(["-repo-main"]), "buckets", roots=[root_a, root_b, root_a_alias],
        )

        assert len(list(sessions)) == 4
        assert label == "this repo (4 project dirs: 1 live, 3 unlisted)"

    def test_scan_and_session_counts_are_per_file_while_the_header_counts_directories(self, tmp_path):
        root = tmp_path / "projects"
        _write_session_dirs(
            root, "-repo-main", "-repo-main--claude-worktrees-gone", "-repo-main--claude-worktrees-", "-repo-main-fork",
        )
        _write_jsonl(
            root / "-repo-main--claude-worktrees-gone" / "second.jsonl",
            [_asst(_MODEL, branch="-repo-main--claude-worktrees-gone")],
        )
        (root / "-repo-main--claude-worktrees-file").write_text("not a directory")
        (root / "-repo-main--claude-worktrees-alias").symlink_to(root / "-repo-main--claude-worktrees-gone")
        args = _this_repo_args(["-repo-main"])

        scanned, _skipped = session_scan._scan_root_transcripts(root, "*", slugs=["-repo-main"])
        sessions, label = scope._resolve_project_scope(args, "buckets", roots=[root])

        assert scanned == 3
        assert len(list(sessions)) == 3
        assert label == "this repo (2 project dirs: 1 live, 1 unlisted)"

    @pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
    def test_an_unreadable_admitted_dir_counts_and_the_read_records_its_gap(self, tmp_path):
        root = tmp_path / "projects"
        _write_session_dirs(root, "-repo-main--claude-worktrees-gone")
        scan_gaps: Counter[str] = Counter()
        os.chmod(root, 0o444)  # listable, but its entries cannot be stat-ed
        try:
            sessions, label = scope._resolve_project_scope(
                _this_repo_args(["-repo-main"]), "buckets", roots=[root], scan_gaps=scan_gaps,
            )
            assert list(sessions) == []
        finally:
            os.chmod(root, 0o755)

        assert label == "this repo (1 project dirs: 0 live, 1 unlisted)"
        assert scan_gaps == Counter({session_scan._SCAN_GAP_PROJECT_DIR: 1})
