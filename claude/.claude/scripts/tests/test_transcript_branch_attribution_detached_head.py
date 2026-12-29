"""branch_attribution.py's detached-HEAD step: which main-thread `HEAD` records count toward a branch
(docs/transcript-analysis-attribution.md, "Detached-HEAD attribution").

Every record carries an absolute `cwd` unless its case is about a missing one. Paths are synthetic text, so no
directory has to exist.
"""
import itertools
from pathlib import Path

import pytest
from transcript_analysis import branch_attribution

from ._ancestor_session_helpers import ancestor_scope_for, assistant_turn_with_cwd

_BRANCH = "feature-x"
_OTHER_BRANCH = "feature-y"
_REPO = "/w/repo"
_BRANCH_WORKTREE = f"{_REPO}/.claude/worktrees/feature/a"
_OTHER_BRANCH_WORKTREE = f"{_REPO}/.claude/worktrees/feature/b"
_NESTED_HOME = f"{_REPO}/.claude/worktrees/a/sub"
_LINKED_WORKTREE = "/w/linked"
_OTHER_REPO = "/w/other"
_FOLDER_NAMED_FOR_BRANCH = f"{_REPO}/.claude/worktrees/{_BRANCH}"


def _turn(branch: str, minute: int | None, cwd: str | None = _BRANCH_WORKTREE, *, sidechain: bool = False) -> dict:
    return assistant_turn_with_cwd(cwd, branch=branch, minute=minute, sidechain=sidechain)


def _branches(records: list[dict], **context_arguments) -> list[str | None]:
    context = branch_attribution._session_branch_context(records, **context_arguments)
    return [branch_attribution._attributed_branch(rec, context) for rec in records]


def _recorded_in_order(tags: list[str]) -> list[dict]:
    return [_turn(tag, minute) for minute, tag in enumerate(tags, start=1)]


class TestWhichNamesLetAHeadTurnCount:
    @pytest.mark.parametrize(
        "tags", [["HEAD", _BRANCH], [_BRANCH, "HEAD", _BRANCH], [_BRANCH, "HEAD"]],
        ids=["before-the-worktree", "during-a-rebase", "after"],
    )
    def test_head_turns_count_toward_the_only_branch_in_any_order(self, tags):
        assert _branches(_recorded_in_order(tags)) == [_BRANCH] * len(tags)

    @pytest.mark.parametrize("default_branch", ["main", "master", "develop"])
    @pytest.mark.parametrize(
        ("tags", "expected"),
        [
            (["default", _BRANCH, "HEAD"], [_BRANCH, _BRANCH, _BRANCH]),
            (["default", "HEAD", _BRANCH], [_BRANCH, _BRANCH, _BRANCH]),
            ([_BRANCH, "default", "HEAD"], [_BRANCH, "default", _BRANCH]),
            ([_BRANCH, "HEAD", "default"], [_BRANCH, _BRANCH, "default"]),
            (["HEAD", "default", _BRANCH], [_BRANCH, _BRANCH, _BRANCH]),
            (["HEAD", _BRANCH, "default"], [_BRANCH, _BRANCH, "default"]),
        ],
    )
    def test_a_default_branch_beside_the_branch_is_not_a_second_branch(self, default_branch, tags, expected):
        def named(names: list[str]) -> list[str]:
            return [default_branch if name == "default" else name for name in names]

        assert _branches(_recorded_in_order(named(tags))) == named(expected)

    @pytest.mark.parametrize(
        "tags",
        [["HEAD", "main", _BRANCH], ["main", "HEAD", "main", _BRANCH]],
        ids=["head-first", "head-inside-the-leading-run"],
    )
    def test_every_leading_main_turn_still_goes_to_the_branch_when_a_head_turn_precedes_it(self, tags):
        """Fails when the pre-branch run is found after the `HEAD` entries are replaced."""
        assert _branches(_recorded_in_order(tags)) == [_BRANCH] * len(tags)

    @pytest.mark.parametrize("tags", list(itertools.permutations([_BRANCH, "HEAD", "worktree-agent-abc123"])))
    def test_a_worktree_agent_name_is_not_a_second_branch_and_keeps_its_own_tag(self, tags):
        expected = [_BRANCH if tag == "HEAD" else tag for tag in tags]
        assert _branches(_recorded_in_order(list(tags))) == expected

    @pytest.mark.parametrize("second_branch_cwd", [_BRANCH_WORKTREE, _OTHER_REPO], ids=["this-repo", "other-repo"])
    @pytest.mark.parametrize("tags", list(itertools.permutations([_BRANCH, "feature-y", "HEAD"])))
    def test_two_branches_leave_the_head_turns_on_no_branch(self, tags, second_branch_cwd):
        records = [
            _turn(tag, minute, second_branch_cwd if tag == "feature-y" else _BRANCH_WORKTREE)
            for minute, tag in enumerate(tags, start=1)
        ]
        assert _branches(records) == list(tags)

    @pytest.mark.parametrize("default_branch", ["main", "master", "develop"])
    @pytest.mark.parametrize(
        "tags", [["default", "HEAD"], ["HEAD", "default"]], ids=["default-then-head", "head-then-default"],
    )
    def test_a_session_with_no_branch_besides_a_default_one_leaves_head_alone(self, default_branch, tags):
        named = [default_branch if tag == "default" else tag for tag in tags]
        assert _branches(_recorded_in_order(named)) == named

    def test_a_session_that_is_only_head_names_no_branch(self):
        assert _branches(_recorded_in_order(["HEAD"])) == ["HEAD"]

    @pytest.mark.parametrize(
        "records",
        [
            [_turn("feature-y", 1), _turn(_BRANCH, 2), _turn("HEAD", 3)],
            [_turn(_BRANCH, 1), _turn("HEAD", 2), _turn("feature-y", 3)],
            [_turn(_BRANCH, 1), _turn("HEAD", 2), _turn("feature-y", None)],
            [_turn(_BRANCH, 1), _turn("HEAD", 2), _turn("feature-y", 3, None)],
        ],
        ids=["before-the-branch", "after-the-last-head-turn", "on-an-untimed-record", "on-a-record-without-a-cwd"],
    )
    def test_a_second_branch_recorded_anywhere_in_the_session_leaves_head_alone(self, records):
        assert _branches(records) == [rec["gitBranch"] for rec in records]

    def test_a_subagent_records_own_branch_never_counts_as_a_second_one(self):
        records = [_turn(_BRANCH, 1), _turn("HEAD", 2), _turn("feature-y", 3, sidechain=True)]
        assert _branches(records) == [_BRANCH, _BRANCH, _BRANCH]


def _in_a_two_branch_session(*records: dict) -> list[dict]:
    """`records` after one record of the other branch in its own worktree, so the session's one-branch rule cannot
    place a `HEAD` turn."""
    return [_turn(_OTHER_BRANCH, 1, _OTHER_BRANCH_WORKTREE), *records]


def _stretch(*, earlier: list[dict] | None = None, later: list[dict] | None = None) -> list[dict]:
    """Left out, a side is one record of the branch in its worktree."""
    earlier = [_turn(_BRANCH, 2)] if earlier is None else earlier
    later = [_turn(_BRANCH, 8)] if later is None else later
    return _in_a_two_branch_session(*earlier, _turn("HEAD", 5), *later)


def _head_branch(records: list[dict]) -> str | None:
    (branch,) = [branch for rec, branch in zip(records, _branches(records), strict=True) if rec["gitBranch"] == "HEAD"]
    return branch


class TestTheSameBranchOnBothSidesInTheTurnsOwnDirectory:
    def test_each_worktrees_rebase_goes_to_that_worktrees_branch(self):
        records = [
            _turn(_BRANCH, 1), _turn("HEAD", 2), _turn("HEAD", 3), _turn(_BRANCH, 4),
            _turn(_OTHER_BRANCH, 5, _OTHER_BRANCH_WORKTREE), _turn("HEAD", 6, _OTHER_BRANCH_WORKTREE),
            _turn("HEAD", 7, _OTHER_BRANCH_WORKTREE), _turn(_OTHER_BRANCH, 8, _OTHER_BRANCH_WORKTREE),
        ]
        assert _branches(records) == [_BRANCH] * 4 + [_OTHER_BRANCH] * 4

    @pytest.mark.parametrize(
        ("other_branch_minute", "other_branch_cwd"),
        [(1, _OTHER_BRANCH_WORKTREE), (9, _OTHER_BRANCH_WORKTREE), (9, _OTHER_REPO)],
        ids=["before-the-directory-was-entered", "after-it-was-left", "in-another-repository"],
    )
    def test_a_second_branch_recorded_elsewhere_still_leaves_the_stretch_to_its_branch(
        self, other_branch_minute, other_branch_cwd,
    ):
        records = [
            _turn(_OTHER_BRANCH, other_branch_minute, other_branch_cwd),
            _turn(_BRANCH, 2), _turn("HEAD", 5), _turn(_BRANCH, 8),
        ]
        assert _branches(records) == [_OTHER_BRANCH, _BRANCH, _BRANCH, _BRANCH]

    def test_a_second_branch_recorded_in_another_directory_inside_the_stretch_changes_nothing(self):
        records = [
            _turn(_BRANCH, 2), _turn(_OTHER_BRANCH, 3, _OTHER_BRANCH_WORKTREE), _turn("HEAD", 5), _turn(_BRANCH, 8),
        ]
        assert _branches(records) == [_BRANCH, _OTHER_BRANCH, _BRANCH, _BRANCH]

    def test_a_branch_recorded_afterwards_takes_back_only_the_turn_with_no_record_of_the_first_after_it(self):
        between = [_turn(_BRANCH, 1), _turn("HEAD", 2), _turn(_BRANCH, 3), _turn(_OTHER_BRANCH, 4)]
        after_the_last = [_turn(_BRANCH, 1), _turn("HEAD", 2), _turn(_OTHER_BRANCH, 4)]

        assert _branches(between) == [_BRANCH, _BRANCH, _BRANCH, _OTHER_BRANCH]
        assert _branches(after_the_last) == [_BRANCH, "HEAD", _OTHER_BRANCH]

    def test_file_order_does_not_change_the_branches(self):
        records = _stretch()
        expected = [_OTHER_BRANCH, _BRANCH, _BRANCH, _BRANCH]

        for order in itertools.permutations(range(len(records))):
            assert _branches([records[index] for index in order]) == [expected[index] for index in order]

    @pytest.mark.parametrize("tied_minute", [2, 5, 8], ids=["earlier-record", "the-turn", "later-record"])
    def test_another_record_of_the_branch_at_a_deciding_timestamp_still_counts(self, tied_minute):
        records = [*_stretch(), _turn(_BRANCH, tied_minute)]
        assert _branches(records) == [_OTHER_BRANCH, _BRANCH, _BRANCH, _BRANCH, _BRANCH]

    @pytest.mark.parametrize("name", [_OTHER_BRANCH, "main", "master", "develop", "worktree-agent-abc123"])
    @pytest.mark.parametrize("side", ["earlier", "later"])
    def test_another_name_nearest_on_one_side_leaves_head_alone(self, side, name):
        nearest = {
            "earlier": [_turn(_BRANCH, 2), _turn(name, 3)],
            "later": [_turn(name, 7), _turn(_BRANCH, 8)],
        }[side]

        assert _head_branch(_stretch(**{side: nearest})) == "HEAD"

    @pytest.mark.parametrize("side", ["earlier", "later"])
    def test_a_record_of_the_branch_only_at_the_turns_own_timestamp_is_on_neither_side(self, side):
        assert _head_branch(_stretch(**{side: [_turn(_BRANCH, 5)]})) == "HEAD"

    @pytest.mark.parametrize(
        ("side", "tied"),
        [
            # The other name sorts, and is filed, on the side of the branch's record that a lookup ignoring ties skips.
            ("earlier", [_turn("feature-a", 2), _turn(_BRANCH, 2)]),
            ("later", [_turn(_BRANCH, 8), _turn("feature-z", 8)]),
        ],
        ids=["earlier", "later"],
    )
    def test_another_name_at_the_timestamp_of_the_nearest_record_leaves_head_alone(self, side, tied):
        assert _head_branch(_stretch(**{side: tied})) == "HEAD"

    @pytest.mark.parametrize("side", ["earlier", "later"])
    def test_no_named_record_on_one_side_leaves_head_alone(self, side):
        assert _head_branch(_stretch(**{side: []})) == "HEAD"

    def test_a_default_branch_nearest_on_both_sides_leaves_head_alone(self):
        records = _stretch(earlier=[_turn(_BRANCH, 2), _turn("main", 3)], later=[_turn("main", 7), _turn(_BRANCH, 8)])
        assert _branches(records) == [_OTHER_BRANCH, _BRANCH, "main", "HEAD", "main", _BRANCH]

    @pytest.mark.parametrize("cwd", [
        pytest.param(f"{_BRANCH_WORKTREE}/src", id="subfolder"),
        pytest.param(f"{_REPO}/.claude/worktrees/feature", id="parent"),
    ])
    @pytest.mark.parametrize(("side", "minute"), [("earlier", 2), ("later", 8)])
    def test_a_record_of_the_branch_in_a_neighbouring_directory_is_on_neither_side(self, side, minute, cwd):
        assert _head_branch(_stretch(**{side: [_turn(_BRANCH, minute, cwd)]})) == "HEAD"

    @pytest.mark.parametrize("carrier", [
        pytest.param({"sidechain": True}, id="subagent-record"),
        pytest.param({"minute": None}, id="record-without-a-timestamp"),
        pytest.param({"cwd": None}, id="record-without-a-cwd"),
    ])
    @pytest.mark.parametrize(("side", "minute"), [("earlier", 2), ("later", 8)])
    def test_a_record_that_cannot_be_a_neighbour_is_on_neither_side(self, side, minute, carrier):
        unusable = _turn(_BRANCH, **{"minute": minute, **carrier})

        assert _head_branch(_stretch(**{side: [unusable]})) == "HEAD"

    def test_a_head_turn_without_a_timestamp_stays_on_no_branch(self):
        records = _in_a_two_branch_session(_turn(_BRANCH, 2), _turn("HEAD", None), _turn(_BRANCH, 8))
        assert _branches(records) == [_OTHER_BRANCH, _BRANCH, "HEAD", _BRANCH]

    def test_another_name_at_the_turns_own_timestamp_leaves_head_alone(self):
        records = _stretch(earlier=[_turn(_BRANCH, 2), _turn(_OTHER_BRANCH, 5)])
        assert _head_branch(records) == "HEAD"

    @pytest.mark.parametrize("home", [_REPO, _OTHER_REPO], ids=["main-checkout", "another-repository"])
    def test_the_directory_test_still_applies_to_the_branch_on_both_sides(self, home):
        records = [_turn(_BRANCH, 0, home), *_stretch()]
        assert _branches(records) == [_BRANCH, _OTHER_BRANCH, _BRANCH, "HEAD", _BRANCH]

    def test_a_leading_default_branch_turn_still_goes_to_the_first_branch_entered(self):
        records = [
            _turn("main", 1), _turn(_BRANCH, 2), _turn("HEAD", 3), _turn(_BRANCH, 4),
            _turn(_OTHER_BRANCH, 5, _OTHER_BRANCH_WORKTREE),
        ]
        assert _branches(records) == [_BRANCH, _BRANCH, _BRANCH, _BRANCH, _OTHER_BRANCH]

    def test_a_subagent_turn_during_the_stretch_moves_with_it(self):
        records = _stretch(later=[_turn("HEAD", 6, _OTHER_REPO, sidechain=True), _turn(_BRANCH, 8)])
        assert _branches(records) == [_OTHER_BRANCH, _BRANCH, _BRANCH, _BRANCH, _BRANCH]

    def test_a_stretch_outside_the_listed_worktrees_keeps_its_tag_under_the_blocks_limit(self):
        records = _in_a_two_branch_session(
            _turn(_BRANCH, 2, _OTHER_REPO), _turn("HEAD", 5, _OTHER_REPO), _turn(_BRANCH, 8, _OTHER_REPO),
        )

        assert _branches(records) == [_OTHER_BRANCH, _BRANCH, _BRANCH, _BRANCH]
        assert _branches(records, ancestor_scope=ancestor_scope_for([_REPO])) == [
            _OTHER_BRANCH, _BRANCH, "HEAD", _BRANCH,
        ]


class TestWhichDirectoriesLetAHeadTurnCount:
    @pytest.mark.parametrize(
        ("home", "turn_cwd"),
        [
            (_BRANCH_WORKTREE, _BRANCH_WORKTREE),
            (_BRANCH_WORKTREE, f"{_BRANCH_WORKTREE}/src"),
            (_BRANCH_WORKTREE, _REPO),
            (_BRANCH_WORKTREE, f"{_REPO}/src"),
            (_NESTED_HOME, f"{_REPO}/.claude/worktrees/a"),
            (_NESTED_HOME, _NESTED_HOME),
            (_NESTED_HOME, f"{_NESTED_HOME}/deeper"),
            (_NESTED_HOME, _REPO),
            (_NESTED_HOME, f"{_REPO}/src"),
            (_REPO, _REPO),
            (_REPO, f"{_REPO}/src"),
            (f"{_REPO}/sub", f"{_REPO}/sub"),
            (f"{_REPO}/sub", f"{_REPO}/sub/deeper"),
            (_LINKED_WORKTREE, _LINKED_WORKTREE),
            (_LINKED_WORKTREE, f"{_LINKED_WORKTREE}/src"),
            (_REPO, _FOLDER_NAMED_FOR_BRANCH),
            (_REPO, f"{_FOLDER_NAMED_FOR_BRANCH}/src"),
            (f"{_REPO}/sub", _FOLDER_NAMED_FOR_BRANCH),
        ],
    )
    def test_a_head_turn_in_the_branchs_worktree_or_main_checkout_counts(self, home, turn_cwd):
        assert _branches([_turn(_BRANCH, 1, home), _turn("HEAD", 2, turn_cwd)]) == [_BRANCH, _BRANCH]

    @pytest.mark.parametrize(
        ("home", "turn_cwd"),
        [
            (_BRANCH_WORKTREE, f"{_REPO}/.claude/worktrees/feature/b"),
            (_BRANCH_WORKTREE, f"{_REPO}/.claude/worktrees/other"),
            (_BRANCH_WORKTREE, f"{_BRANCH_WORKTREE}/.claude/worktrees/inner"),
            (_BRANCH_WORKTREE, "/w"),
            (_BRANCH_WORKTREE, _OTHER_REPO),
            (_NESTED_HOME, f"{_REPO}/.claude/worktrees/a/other"),
            (_NESTED_HOME, f"{_REPO}/.claude/worktrees/b"),
            (_REPO, _BRANCH_WORKTREE),
            (_REPO, "/w"),
            (_REPO, _OTHER_REPO),
            (_REPO, f"{_REPO}-fork"),
            (_REPO, "repo/src"),
            (_REPO, None),
            (f"{_REPO}/sub", _REPO),
            (f"{_REPO}/sub", _OTHER_BRANCH_WORKTREE),
            (_LINKED_WORKTREE, _REPO),
            (_LINKED_WORKTREE, _FOLDER_NAMED_FOR_BRANCH),
            (_BRANCH_WORKTREE, _FOLDER_NAMED_FOR_BRANCH),
        ],
    )
    def test_a_head_turn_anywhere_else_stays_on_no_branch(self, home, turn_cwd):
        assert _branches([_turn(_BRANCH, 1, home), _turn("HEAD", 2, turn_cwd)]) == [_BRANCH, "HEAD"]

    def test_only_the_repository_the_branch_was_first_recorded_in_counts(self):
        records = [
            _turn(_BRANCH, 1, _REPO), _turn(_BRANCH, 2, _OTHER_REPO),
            _turn("HEAD", 3, _REPO), _turn("HEAD", 4, _OTHER_REPO),
        ]
        assert _branches(records) == [_BRANCH, _BRANCH, _BRANCH, "HEAD"]

    def test_a_branch_first_recorded_in_a_subdirectory_keeps_that_as_its_home(self):
        records = [_turn(_BRANCH, 1, f"{_REPO}/sub"), _turn(_BRANCH, 2, _REPO), _turn("HEAD", 3, _REPO)]
        assert _branches(records) == [_BRANCH, _BRANCH, "HEAD"]

    def test_a_first_branch_record_without_a_cwd_leaves_the_home_to_the_next_one(self):
        records = [_turn(_BRANCH, 1, None), _turn(_BRANCH, 2, _REPO), _turn("HEAD", 3, _REPO)]
        assert _branches(records) == [_BRANCH, _BRANCH, _BRANCH]

    def test_the_home_comes_from_the_recorded_tag_not_the_pre_branch_steps_branch(self):
        """The `main` record counts toward the branch but does not make the main checkout its home."""
        records = [_turn("main", 1, _REPO), _turn(_BRANCH, 2, _LINKED_WORKTREE), _turn("HEAD", 3, _LINKED_WORKTREE)]
        assert _branches(records) == [_BRANCH, _BRANCH, _BRANCH]

    def test_a_subagent_record_never_sets_the_home(self):
        records = [_turn(_BRANCH, 1, _OTHER_REPO, sidechain=True), _turn(_BRANCH, 2, _REPO), _turn("HEAD", 3, _REPO)]
        assert _branches(records) == [_BRANCH, _BRANCH, _BRANCH]

    def test_a_branch_never_recorded_with_an_absolute_cwd_takes_no_head_turn(self):
        records = [_turn(_BRANCH, 1, None), _turn(_BRANCH, 2, "repo"), _turn("HEAD", 3, _REPO)]
        assert _branches(records) == [_BRANCH, _BRANCH, "HEAD"]


class TestTheFolderNamedForABranchFirstRecordedInTheMainCheckout:
    def test_a_head_turn_there_counts_though_the_session_never_records_the_branch_there(self):
        records = [_turn(_BRANCH, 1, _REPO), _turn("HEAD", 2, _FOLDER_NAMED_FOR_BRANCH)]
        assert _branches(records) == [_BRANCH, _BRANCH]

    def test_a_head_turn_there_counts_when_it_precedes_the_branchs_first_record(self):
        records = [_turn("HEAD", 1, _FOLDER_NAMED_FOR_BRANCH), _turn(_BRANCH, 2, _REPO)]
        assert _branches(records) == [_BRANCH, _BRANCH]

    def test_a_head_turn_between_two_records_there_counts_beside_a_second_branch(self):
        records = _in_a_two_branch_session(
            _turn(_BRANCH, 2, _REPO), _turn(_BRANCH, 3, _FOLDER_NAMED_FOR_BRANCH),
            _turn("HEAD", 5, _FOLDER_NAMED_FOR_BRANCH), _turn(_BRANCH, 8, _FOLDER_NAMED_FOR_BRANCH),
        )
        assert _branches(records) == [_OTHER_BRANCH, _BRANCH, _BRANCH, _BRANCH, _BRANCH]

    @pytest.mark.parametrize("other_branch_turns", [
        pytest.param([], id="the-only-branch"),
        pytest.param([_turn(_OTHER_BRANCH, 1, _OTHER_BRANCH_WORKTREE)], id="beside-a-second-branch"),
    ])
    def test_a_head_turn_in_the_folder_named_for_another_branch_stays_out_though_its_neighbours_carry_the_branch(
        self, other_branch_turns,
    ):
        other_folder = f"{_REPO}/.claude/worktrees/{_OTHER_BRANCH}"
        records = [
            *other_branch_turns,
            _turn(_BRANCH, 2, _REPO), _turn(_BRANCH, 3, other_folder),
            _turn("HEAD", 5, other_folder), _turn(_BRANCH, 8, other_folder),
        ]

        assert _head_branch(records) == "HEAD"

    def test_a_branch_first_recorded_in_a_subdirectory_counts_in_its_folder_but_not_the_rest_of_the_checkout(self):
        records = [
            _turn(_BRANCH, 1, f"{_REPO}/sub"), _turn("HEAD", 2, _FOLDER_NAMED_FOR_BRANCH), _turn("HEAD", 3, _REPO),
        ]
        assert _branches(records) == [_BRANCH, _BRANCH, "HEAD"]


class TestWhatElseMovesWithAPlacedTurn:
    def test_a_head_record_without_a_timestamp_counts(self):
        assert _branches([_turn(_BRANCH, 1), _turn("HEAD", None)]) == [_BRANCH, _BRANCH]

    def test_entries_sharing_a_timestamp_keep_the_order_of_their_recorded_tags(self):
        """Recorded, `HEAD` sorts before `main`, so a subagent turn at the tie takes `main`. Sorted again after the
        rule, `zz-feature` would come last and take it."""
        records = [
            _turn("zz-feature", 1), _turn("HEAD", 2), _turn("main", 2), _turn("zz-feature", 2, sidechain=True),
        ]
        assert _branches(records) == ["zz-feature", "zz-feature", "main", "main"]

    def test_a_subagent_turn_during_a_placed_stretch_moves_with_it_whatever_its_own_cwd_and_tag(self):
        records = [_turn(_BRANCH, 1), _turn("HEAD", 2), _turn("feature-y", 3, _OTHER_REPO, sidechain=True)]
        assert _branches(records) == [_BRANCH, _BRANCH, _BRANCH]

    def test_a_subagent_turn_during_an_unplaced_stretch_stays_out(self):
        records = [_turn(_BRANCH, 1), _turn("HEAD", 2, _OTHER_REPO), _turn(_BRANCH, 3, sidechain=True)]
        assert _branches(records) == [_BRANCH, "HEAD", "HEAD"]


class TestThePrCostBlocksRepositoryLimit:
    """`cost` and `cost-counts` pass their ancestor scope, whose `record_in_repo` test limits which `HEAD` records
    count."""

    def test_a_head_record_outside_the_listed_worktrees_keeps_its_tag_and_so_does_its_subagent_turn(self):
        records = [
            _turn(_BRANCH, 1, _OTHER_REPO), _turn("HEAD", 2, _OTHER_REPO), _turn(_BRANCH, 3, _REPO, sidechain=True),
        ]
        assert _branches(records) == [_BRANCH, _BRANCH, _BRANCH]
        assert _branches(records, ancestor_scope=ancestor_scope_for([_REPO])) == [_BRANCH, "HEAD", "HEAD"]

    def test_a_subagent_turn_after_a_counted_head_turn_counts_even_if_started_during_a_rejected_one(self):
        records = [
            _turn(_BRANCH, 1, _REPO), _turn("HEAD", 2, _OTHER_REPO), _turn("HEAD", 3, _REPO),
            _turn(_BRANCH, 4, _OTHER_REPO, sidechain=True),
        ]
        assert _branches(records, ancestor_scope=ancestor_scope_for([_REPO])) == [_BRANCH, "HEAD", _BRANCH, _BRANCH]


class TestKeptBranchHomes:
    def test_the_homes_kept_for_a_transcript_replace_those_read_from_its_kept_records(self):
        """The reader dropped the other branch's record, so the kept records alone name only one branch."""
        kept_records = [_turn(_BRANCH, 2, _REPO), _turn("HEAD", 3, _REPO)]
        transcript_path = Path("/w/session.jsonl")
        ancestor_scope = ancestor_scope_for([_REPO])
        ancestor_scope.branch_homes_by_transcript[transcript_path] = {_OTHER_BRANCH: _OTHER_REPO, _BRANCH: _REPO}

        assert _branches(kept_records, ancestor_scope=ancestor_scope) == [_BRANCH, _BRANCH]
        assert _branches(kept_records, ancestor_scope=ancestor_scope, transcript_path=transcript_path) == [
            _BRANCH, "HEAD",
        ]

        ancestor_scope.branch_homes_by_transcript[transcript_path] = {_BRANCH: _OTHER_REPO}

        assert _branches(kept_records, ancestor_scope=ancestor_scope, transcript_path=transcript_path) == [
            _BRANCH, "HEAD",
        ]
