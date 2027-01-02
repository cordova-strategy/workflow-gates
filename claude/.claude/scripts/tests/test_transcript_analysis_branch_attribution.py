"""Cross-command tests of branch attribution: the branch that subcommands put a record under, and the agreement between
them. test_transcript_branch_attribution.py tests the attribution functions themselves."""
import json
import re
import subprocess
from datetime import date
from pathlib import Path
from typing import NamedTuple

import pytest
from transcript_analysis import (
    buckets,
    corpus,
    cost,
    duration,
    judgment_pair,
    period_cost,
    pr_link,
    review_rounds,
    review_trace,
    skill_invocation,
    skill_pair,
    struggle,
    subagent_mix,
    user_input,
)

from ._report_args_helpers import _cost_args
from ._report_output_helpers import _table_cols
from ._session_signal_helpers import _SONNET, _branch_args, _ui_user, _user_input_args
from ._skill_helpers import _judgment_pair_args, _review_asst, _skill_inv_args, _skill_pair_args, _user_reply
from .conftest import (
    _agent_use,
    _asst,
    _attr_ts,
    _record_ids_in,
    _record_ids_in_dollars,
    _signed_priced_turn,
    _skill_use,
    _skill_use_rec,
    _user_msg,
    _write_jsonl,
    _write_subagent_dispatch,
    _write_subagent_jsonl,
)

# ---------------------------------------------------------------------------
# cross-consumer agreement
# ---------------------------------------------------------------------------

_AGREEMENT_MODEL = "claude-sonnet-5"
_AGREEMENT_BRANCH = "feature-x"
_AGREEMENT_SESSION = "sess"
_AGREEMENT_DISPATCH_TOOL_USE_ID = "dispatch-1"
_AGREEMENT_CWD = "/srv/agreement/checkout"


class _Observation(NamedTuple):
    """What one consumer can see of the agreement fixture, and which of it
    it put under the branch entered."""

    observed: frozenset[int]
    under_branch: frozenset[int]


class _CountObservation(NamedTuple):
    """As _Observation for a consumer that reports only a count per branch."""

    observed: frozenset[int]
    count_under_branch: int


def _agreement_ts(minute: int) -> str:
    return f"2026-08-01T10:{minute:02d}:00.000Z"


def _signed_turn(
    record_id: int, *, branch: str, minute: int, content: list | None = None, sidechain: bool = False,
    cwd: str = _AGREEMENT_CWD,
):
    """A signed priced turn (see conftest._signed_priced_turn) in the agreement model."""
    return _signed_priced_turn(
        record_id, model=_AGREEMENT_MODEL, branch=branch, ts=_agreement_ts(minute), cwd=cwd, content=content,
        sidechain=sidechain,
    )


class TestConsumersAgreeOnWhichRecordsFallUnderTheBranchEntered:
    """One session opens on the default branch (a plan-review round and an architect
    dispatch whose subagent file holds a prefix turn, a post-boundary turn tagged
    `main` and a turn tagged with a foreign branch), enters feature-x, and later
    records a turn back on `main`. Every priced record carries a distinct
    power-of-two output-token count. Each consumer reports which records it put
    under feature-x; any record two consumers both observe must land on the same
    side."""

    PREFIX_TURN = 1
    ROUND_OPENER = 2
    ARCHITECT_SPAWN = 4
    BRANCH_ENTRY = 8
    LATE_FILED_PREFIX_TURN = 16  # file order after the entry, timestamp before it
    SIDECHAIN_PREFIX_TURN = 32
    SIDECHAIN_POST_BOUNDARY_TURN = 64
    SIDECHAIN_FOREIGN_TAG_TURN = 128
    TURN_AFTER_RETURN_TO_DEFAULT = 256
    HEAD_ROUND_OPENER = 512
    HEAD_SPAWN = 1024
    HEAD_PARENT_DIRECTORY_TURN = 2048
    EVERY_RECORD = frozenset(1 << bit for bit in range(12))
    EXPECTED_UNDER_BRANCH = EVERY_RECORD - {TURN_AFTER_RETURN_TO_DEFAULT, HEAD_PARENT_DIRECTORY_TURN}
    MAIN_THREAD_TURNS = frozenset({
        PREFIX_TURN, ROUND_OPENER, ARCHITECT_SPAWN, BRANCH_ENTRY, LATE_FILED_PREFIX_TURN,
        TURN_AFTER_RETURN_TO_DEFAULT, HEAD_ROUND_OPENER, HEAD_SPAWN, HEAD_PARENT_DIRECTORY_TURN,
    })

    @pytest.fixture()
    def corpus_root(self, fake_projects):
        main_thread = [
            _signed_turn(self.PREFIX_TURN, branch="main", minute=1),
            _signed_turn(
                self.ROUND_OPENER, branch="main", minute=2, content=[_skill_use("round-1", "plan-review")],
            ),
            _signed_turn(
                self.ARCHITECT_SPAWN, branch="main", minute=3,
                content=[_agent_use(_AGREEMENT_DISPATCH_TOOL_USE_ID, "plan-architect", prompt="MODE=consult\nq")],
            ),
            _signed_turn(self.BRANCH_ENTRY, branch=_AGREEMENT_BRANCH, minute=10),
            _signed_turn(self.LATE_FILED_PREFIX_TURN, branch="main", minute=4),
            {**_user_msg("thanks", branch=_AGREEMENT_BRANCH, ts=_agreement_ts(11)), "cwd": _AGREEMENT_CWD},
            _signed_turn(
                self.HEAD_ROUND_OPENER, branch="HEAD", minute=12, content=[_skill_use("round-2", "ready-for-review")],
            ),
            {**_user_msg("thanks", branch="HEAD", ts=_agreement_ts(13)), "cwd": _AGREEMENT_CWD},
            _signed_turn(
                self.HEAD_SPAWN, branch="HEAD", minute=13, content=[_agent_use("dispatch-head", "staff-sdet")],
            ),
            _signed_turn(self.HEAD_PARENT_DIRECTORY_TURN, branch="HEAD", minute=14, cwd="/srv/agreement"),
            _signed_turn(self.TURN_AFTER_RETURN_TO_DEFAULT, branch="main", minute=15),
        ]
        # Every subagent turn resolves to its spawn record's branch: review-round-cost prices a dispatch at its spawn
        # branch, while per-record consumers split one that straddles a switch (docs/transcript-analysis-attribution.md, Limits).
        subagent_turns = [
            _signed_turn(
                self.SIDECHAIN_PREFIX_TURN, branch="main", minute=5, sidechain=True,
                content=[_skill_use("sub-1", "code-review")],
            ),
            _signed_turn(
                self.SIDECHAIN_POST_BOUNDARY_TURN, branch="main", minute=12, sidechain=True,
                content=[_skill_use("sub-2", "skill-review")],
            ),
            _signed_turn(
                self.SIDECHAIN_FOREIGN_TAG_TURN, branch="unrelated-branch", minute=13, sidechain=True,
                content=[_skill_use("sub-3", "agent-review")],
            ),
        ]
        _write_jsonl(fake_projects / f"{_AGREEMENT_SESSION}.jsonl", main_thread)
        _write_subagent_dispatch(
            fake_projects, _AGREEMENT_SESSION, "agent-1", _AGREEMENT_DISPATCH_TOOL_USE_ID, subagent_turns,
            agent_type="plan-architect",
        )
        return fake_projects.parent

    @staticmethod
    def _sessions(corpus_root: Path, *, include_subagents: bool):
        return corpus.iter_sessions(corpus_root, "*", include_subagents=include_subagents)

    def _cost_observation(self, corpus_root, capsys) -> _Observation:
        cost._cost_report(_cost_args(branches=_AGREEMENT_BRANCH), date(2026, 8, 2))
        output_row = re.search(r"^output\s+\S+\s+\S+\s+([\d,]+)$", capsys.readouterr().out, re.MULTILINE)
        assert output_row is not None, "cost report printed no output-token row"
        return _Observation(self.EVERY_RECORD, _record_ids_in(int(output_row.group(1).replace(",", ""))))

    def _pr_cost_observation(self, corpus_root) -> _Observation:
        branch_totals, unbranched = cost._compute_pr_cost_branch_totals(
            self._sessions(corpus_root, include_subagents=True)
        )
        assert unbranched["turn_count"] == 0
        return _Observation(
            self.EVERY_RECORD, _record_ids_in(branch_totals[_AGREEMENT_BRANCH]["tokens"]["output"]),
        )

    def _workstream_cost_observation(self, corpus_root) -> _Observation:
        per_branch = cost._compute_workstream_dollars(self._sessions(corpus_root, include_subagents=True))
        return _Observation(
            self.EVERY_RECORD, _record_ids_in_dollars(per_branch[_AGREEMENT_BRANCH]["total_dollars"], _AGREEMENT_MODEL),
        )

    def _period_cost_observation(self, corpus_root) -> _Observation:
        """period-cost keys branch dollars by (own anchor, successor anchor, branch), so the observation sums every key
        that carries the branch entered."""
        totals = period_cost._period_stream_totals(
            self._sessions(corpus_root, include_subagents=True),
            since_ts=corpus._parse_ts(_agreement_ts(0)) - 600, until_epoch=corpus._parse_ts(_agreement_ts(0)) + 3600,
        )
        dollars_under_branch = sum(
            dollars for key, dollars in totals.branch_dollars.items() if key.branch == _AGREEMENT_BRANCH
        )
        return _Observation(self.EVERY_RECORD, _record_ids_in_dollars(dollars_under_branch, _AGREEMENT_MODEL))

    def _review_round_cost_observation(self, corpus_root) -> _Observation:
        """Rounds price a whole dispatch at its spawn record's branch, so the subagent
        turns are observed through the dispatch, not as records of their own."""
        data = review_rounds.compute_review_round_costs(self._sessions(corpus_root, include_subagents=False))
        return _Observation(
            self.EVERY_RECORD, _record_ids_in_dollars(data["branch_totals"][(None, _AGREEMENT_BRANCH)], _AGREEMENT_MODEL),
        )

    def _review_trace_observation(self, corpus_root) -> _Observation:
        skill_record_ids = {
            "plan-review": self.ROUND_OPENER,
            "ready-for-review": self.HEAD_ROUND_OPENER,
            "code-review": self.SIDECHAIN_PREFIX_TURN,
            "skill-review": self.SIDECHAIN_POST_BOUNDARY_TURN,
            "agent-review": self.SIDECHAIN_FOREIGN_TAG_TURN,
        }
        (_jsonl, records), = self._sessions(corpus_root, include_subagents=True)
        events, _tool_use_commands, _pre_regime = review_trace._review_trace_session_events(records, None, None, None)
        spawn_record_ids = {"architect-consult": self.ARCHITECT_SPAWN, "reviewer-spawn": self.HEAD_SPAWN}
        record_id_by_event = [
            (spawn_record_ids.get(event["kind"]) or skill_record_ids[event["skill"]], event) for event in events
        ]
        return _Observation(
            frozenset(record_id for record_id, _event in record_id_by_event),
            frozenset(record_id for record_id, event in record_id_by_event if event["branch"] == _AGREEMENT_BRANCH),
        )

    def _buckets_observation(self, corpus_root, capsys) -> _CountObservation:
        buckets.cmd_buckets(_branch_args(branches=_AGREEMENT_BRANCH))
        row = _table_cols(capsys.readouterr().out, header_contains="Branch", row_contains=_AGREEMENT_BRANCH, max_labels=8)
        return _CountObservation(self.MAIN_THREAD_TURNS, int(row["Total"]))

    def _cost_counts_rounds_observation(self, corpus_root) -> _CountObservation:
        counts = review_rounds.compute_review_round_counts(
            self._sessions(corpus_root, include_subagents=False), branch_filter={_AGREEMENT_BRANCH},
        )
        return _CountObservation(
            frozenset({self.ROUND_OPENER, self.HEAD_ROUND_OPENER}), counts["plan-review"] + counts["ready-for-review"],
        )

    def _cost_counts_spawns_observation(self, corpus_root) -> _CountObservation:
        counts = subagent_mix._spawn_counts_by_agent_type(
            self._sessions(corpus_root, include_subagents=False), {_AGREEMENT_BRANCH},
        )
        return _CountObservation(
            frozenset({self.ARCHITECT_SPAWN, self.HEAD_SPAWN}),
            counts.get("plan-architect", 0) + counts.get("staff-sdet", 0),
        )

    def _subagent_mix_observation(self, corpus_root, capsys) -> _CountObservation:
        args = type("A", (), {
            "projects": "*", "this_repo": False, "branches": _AGREEMENT_BRANCH, "per_session": False,
            "since": None, "since_date": None, "until_date": None, "reprice_as": None, "extra_config_dirs": None,
        })()
        subagent_mix.cmd_subagent_mix(args)
        out = capsys.readouterr().out
        spawn_cells = [re.search(rf"{agent_type}\((\d+)\)", out) for agent_type in ("plan-architect", "staff-sdet")]
        return _CountObservation(
            frozenset({self.ARCHITECT_SPAWN, self.HEAD_SPAWN}),
            sum(int(cell.group(1)) for cell in spawn_cells if cell),
        )

    def test_cost_puts_every_record_but_the_return_to_the_default_branch_under_the_branch_entered(
        self, corpus_root, capsys,
    ):
        """Anchor for the pairwise checks below: the shared fixture's expected split."""
        assert self._cost_observation(corpus_root, capsys).under_branch == self.EXPECTED_UNDER_BRANCH

    def test_every_record_observed_by_two_or_more_consumers_falls_on_the_same_side_of_the_branch(
        self, corpus_root, capsys,
    ):
        record_set_observations = {
            "cost": self._cost_observation(corpus_root, capsys),
            "pr-cost": self._pr_cost_observation(corpus_root),
            "workstream-cost": self._workstream_cost_observation(corpus_root),
            "period-cost": self._period_cost_observation(corpus_root),
            "review-round-cost": self._review_round_cost_observation(corpus_root),
            "review-trace": self._review_trace_observation(corpus_root),
        }
        for record_id in sorted(self.EVERY_RECORD):
            sides = {
                consumer: record_id in observation.under_branch
                for consumer, observation in record_set_observations.items()
                if record_id in observation.observed
            }
            assert len(set(sides.values())) <= 1, f"record {record_id} lands on different sides: {sides}"

    def test_count_only_consumers_count_exactly_the_observed_records_the_cost_family_puts_under_the_branch(
        self, corpus_root, capsys,
    ):
        reference_under_branch = self._cost_observation(corpus_root, capsys).under_branch
        count_observations = {
            "buckets": self._buckets_observation(corpus_root, capsys),
            "cost-counts rounds": self._cost_counts_rounds_observation(corpus_root),
            "cost-counts spawns": self._cost_counts_spawns_observation(corpus_root),
            "subagent-mix": self._subagent_mix_observation(corpus_root, capsys),
        }
        for consumer, observation in count_observations.items():
            expected_count = len(observation.observed & reference_under_branch)
            assert observation.count_under_branch == expected_count, (
                f"{consumer} counted {observation.count_under_branch} under the branch, "
                f"the cost family puts {expected_count} of its observed records there"
            )


class TestPerRecordConsumersCreditPrefixToTheBranchEntered:
    """A session that opens on the default branch and then enters a feature branch:
    each shim subcommand credits the leading default-branch records to that branch
    (docs/transcript-analysis-attribution.md, "Pre-branch default-branch attribution")."""

    def test_buckets_date_range_starts_at_prefix_and_main_row_counts_drop(self, fake_projects, capsys):
        _write_jsonl(fake_projects / "sess.jsonl", [
            _asst(_SONNET, branch="main", ts="2026-06-01T10:00:00.000Z"),
            _asst(_SONNET, branch="feature-x", ts="2026-06-02T10:00:00.000Z"),
            _asst(_SONNET, branch="feature-x", ts="2026-06-02T10:05:00.000Z"),
            _asst(_SONNET, branch="main", ts="2026-06-03T10:00:00.000Z"),
        ])
        # Never returns to main, so its main row membership moves entirely to the branch.
        _write_jsonl(fake_projects / "sess-no-return.jsonl", [
            _asst(_SONNET, branch="main", ts="2026-06-01T11:00:00.000Z"),
            _asst(_SONNET, branch="feature-x", ts="2026-06-02T11:00:00.000Z"),
        ])
        buckets.cmd_buckets(_branch_args())
        out = capsys.readouterr().out
        feature_cols = _table_cols(out, header_contains="Branch", row_contains="feature-x", max_labels=8)
        main_cols = _table_cols(out, header_contains="Branch", row_contains="main", max_labels=8)
        assert feature_cols["Total"] == "5"  # each session's prefix turn plus its turns on the branch
        assert feature_cols["Sess"] == "2"
        assert main_cols["Total"] == "1"  # only the turn after the boundary stays
        assert main_cols["Sess"] == "1"
        assert "2026-06-01..2026-06-02" in out
        assert "2026-06-03..2026-06-03" in out

    def test_buckets_branch_filter_keeps_the_prefix_turn(self, fake_projects, capsys):
        _write_jsonl(fake_projects / "sess.jsonl", [
            _asst(_SONNET, branch="main", ts=_attr_ts(1)),
            _asst(_SONNET, branch="feature-x", ts=_attr_ts(5)),
        ])
        buckets.cmd_buckets(_branch_args(branches="feature-x"))
        out = capsys.readouterr().out
        assert _table_cols(out, header_contains="Branch", row_contains="feature-x", max_labels=8)["Total"] == "2"

    def test_duration_span_includes_the_prefix(self, fake_projects, capsys):
        _write_jsonl(fake_projects / "sess.jsonl", [
            _asst(_SONNET, branch="main", ts=_attr_ts(0)),
            _asst(_SONNET, branch="feature-x", ts=_attr_ts(5)),
            _asst(_SONNET, branch="feature-x", ts=_attr_ts(10)),
        ])
        duration.cmd_duration(_branch_args(branches="feature-x"))
        out = capsys.readouterr().out
        cols = _table_cols(out, header_contains="Span(min)", row_contains="feature-x")
        assert cols["Span(min)"] == "10"  # 12:00 to 12:10, not 12:05 to 12:10
        assert cols["Active(min)"] == "10"

    def test_struggle_counts_a_prefix_correction_under_the_branch_entered(self, fake_projects, capsys):
        _write_jsonl(fake_projects / "sess.jsonl", [
            _asst("claude-opus-4-7", branch="main", ts=_attr_ts(1)),
            _user_msg([{"type": "text", "text": "this is the wrong approach"}], branch="main", ts=_attr_ts(2)),
            _asst(_SONNET, branch="feature-x", ts=_attr_ts(5)),
        ])
        struggle.cmd_struggle(_branch_args(branches="feature-x"))
        out = capsys.readouterr().out
        cols = _table_cols(out, header_contains="Branch", row_contains="feature-x")
        assert cols["Opus"] == "1"

    def test_user_input_unfiltered_branchless_prompt_keeps_an_empty_label(self, fake_projects, capsys):
        _write_jsonl(fake_projects / "sess.jsonl", [
            _ui_user("a prompt recorded with no branch", branch="", ts=_attr_ts(1)),
            _asst(_SONNET, branch="", ts=_attr_ts(2)),
        ])
        user_input.cmd_user_input(_user_input_args())
        out = capsys.readouterr().out
        assert "a prompt recorded with no branch" in out
        assert "None" not in out
        assert re.search(r"^### \S+ ·  · \d{4}-\d{2}-\d{2}$", out, re.MULTILINE)

    def test_user_input_branch_filter_counts_the_prefix_first_prompt_as_the_initial_prompt(
        self, fake_projects, capsys
    ):
        _write_jsonl(fake_projects / "sess.jsonl", [
            _ui_user("prefix planning prompt", branch="main", ts=_attr_ts(1)),
            _asst(_SONNET, branch="main", ts=_attr_ts(2)),
            _ui_user("prompt after entering the branch", branch="feature-x", ts=_attr_ts(5)),
            _asst(_SONNET, branch="feature-x", ts=_attr_ts(6)),
        ])
        user_input.cmd_user_input(_user_input_args(branches="feature-x"))
        out = capsys.readouterr().out
        assert re.search(r"INITIAL · \w+\]\*\*\n~~~text\nprefix planning prompt\n~~~", out)
        assert re.search(r"FOLLOWUP · \w+\]\*\*\n~~~text\nprompt after entering the branch\n~~~", out)

    def test_judgment_pair_prints_the_attributed_branch_of_a_prefix_invocation(self, fake_projects, capsys):
        _write_jsonl(fake_projects / "sess.jsonl", [
            _skill_use_rec("code-review", _attr_ts(1), branch="main"),
            _review_asst("Review text recorded before the branch existed.", _attr_ts(2), branch="main"),
            _user_reply("Acknowledged.", branch="main"),
            _review_asst("Work on the branch.", _attr_ts(5), branch="feature-x"),
        ])
        judgment_pair.cmd_judgment_pair(_judgment_pair_args(branches="feature-x"))
        out = capsys.readouterr().out
        assert "Skill: code-review  branch=feature-x" in out

    def test_user_input_since_window_leaves_a_later_default_branch_prompt_on_the_default_branch(
        self, fake_projects, capsys
    ):
        """main -> X -> main -> Y with --since between X and the second main. The session
        context is built before the window filter; one built from in-window prompts would
        see the second main as the leading run and credit its prompt to Y."""
        _write_jsonl(fake_projects / "sess.jsonl", [
            _ui_user("prefix prompt", branch="main", ts="2026-06-01T10:00:00.000Z"),
            _ui_user("prompt on branch x", branch="feature-x", ts="2026-06-02T10:00:00.000Z"),
            _ui_user("later prompt on the default branch", branch="main", ts="2026-06-04T10:00:00.000Z"),
            _ui_user("prompt on branch y", branch="feature-y", ts="2026-06-06T10:00:00.000Z"),
        ])

        user_input.cmd_user_input(_user_input_args(branches="main", since="2026-06-03"))
        main_out = capsys.readouterr().out
        assert "later prompt on the default branch" in main_out
        user_input.cmd_user_input(_user_input_args(branches="feature-y", since="2026-06-03"))
        feature_y_out = capsys.readouterr().out
        assert "prompt on branch y" in feature_y_out
        assert "later prompt on the default branch" not in feature_y_out

    def test_judgment_pair_since_window_leaves_a_later_default_branch_invocation_on_the_default_branch(
        self, fake_projects, capsys
    ):
        """main -> X -> main -> Y with --since between X and the second main: the second
        main's invocation stays on main, as a context built from in-window records would
        not keep it."""
        _write_jsonl(fake_projects / "sess.jsonl", [
            _skill_use_rec("code-review", "2026-06-01T10:00:00.000Z", branch="main", tool_id="s1"),
            _review_asst("Review recorded before the branch existed.", "2026-06-01T10:01:00.000Z", branch="main"),
            _asst(_SONNET, branch="feature-x", ts="2026-06-02T10:00:00.000Z"),
            _skill_use_rec("code-review", "2026-06-04T10:00:00.000Z", branch="main", tool_id="s2"),
            _review_asst("Review recorded on the default branch later.", "2026-06-04T10:01:00.000Z", branch="main"),
            _asst(_SONNET, branch="feature-y", ts="2026-06-06T10:00:00.000Z"),
        ])

        judgment_pair.cmd_judgment_pair(_judgment_pair_args(branches="main", since="2026-06-03"))
        main_out = capsys.readouterr().out
        assert "Skill: code-review  branch=main" in main_out
        assert "Review recorded on the default branch later." in main_out
        judgment_pair.cmd_judgment_pair(_judgment_pair_args(branches="feature-y", since="2026-06-03"))
        assert "Review recorded on the default branch later." not in capsys.readouterr().out

    def test_pr_link_counts_the_prefix_turn_toward_the_branch_model_split(self, fake_projects, monkeypatch, capsys):
        _write_jsonl(fake_projects / "sess.jsonl", [
            _asst("claude-opus-4-7", branch="main", ts=_attr_ts(1)),
            _asst(_SONNET, branch="feature-x", ts=_attr_ts(5)),
        ])

        def fake_run(cmd, *_, **__):
            class Completed:
                stdout = json.dumps([{"number": 77}]) if "list" in cmd else ""
                returncode = 0

            return Completed()

        monkeypatch.setattr(subprocess, "run", fake_run)
        pr_link.cmd_pr_link(_branch_args(repo="owner/repo", branches="feature-x", author="alice"))
        out = capsys.readouterr().out
        cols = _table_cols(out, header_contains="Branch", row_contains="feature-x")
        assert (cols["Opus"], cols["Sonnet"]) == ("1", "1")


class TestSubagentRecordsFollowTheDispatchingBranch:
    """skill-invocation --include-subagents and skill-pair attribute every subagent
    record to the branch its dispatching main thread was on at the record's time."""

    @staticmethod
    def _run_skill_invocation(capsys, **kw) -> str:
        skill_invocation.cmd_skill_invocation(_skill_inv_args(include_subagents=True, **kw))
        return capsys.readouterr().out

    def test_prefix_late_and_isolated_sidechain_invocations_count_under_the_branch_entered(
        self, fake_projects, capsys
    ):
        session_id = "sess-prefix"
        _write_jsonl(fake_projects / f"{session_id}.jsonl", [
            _asst(_SONNET, branch="main", ts=_attr_ts(1)),
            _asst(_SONNET, branch="feature-x", ts=_attr_ts(5)),
        ])
        _write_subagent_jsonl(fake_projects, session_id, "agent-1", [
            _asst(_SONNET, branch="main", sidechain=True, ts=_attr_ts(2),
                  content=[_skill_use("p1", "plan-it")]),
            _asst(_SONNET, branch="main", sidechain=True, ts=_attr_ts(8),
                  content=[_skill_use("p2", "plan-review")]),
            _asst(_SONNET, branch="worktree-agent-abc123", sidechain=True, ts=_attr_ts(9),
                  content=[_skill_use("p3", "code-review")]),
        ])
        out = self._run_skill_invocation(capsys, branches="feature-x")
        for skill in ("plan-it", "plan-review", "code-review"):
            assert re.search(rf"^{skill}\s+sidechain", out, re.MULTILINE), f"{skill} missing: {out}"

    def test_sidechain_invocation_in_a_later_branch_stretch_counts_under_that_branch_whatever_its_tag(
        self, fake_projects, capsys
    ):
        session_id = "sess-switch"
        _write_jsonl(fake_projects / f"{session_id}.jsonl", [
            _asst(_SONNET, branch="feature-x", ts=_attr_ts(1)),
            _asst(_SONNET, branch="feature-y", ts=_attr_ts(5)),
        ])
        _write_subagent_jsonl(fake_projects, session_id, "agent-1", [
            _asst(_SONNET, branch="feature-x", sidechain=True, ts=_attr_ts(8),
                  content=[_skill_use("s1", "code-review")]),
        ])
        under_y = self._run_skill_invocation(capsys, branches="feature-y")
        under_x = self._run_skill_invocation(capsys, branches="feature-x")
        assert "code-review" in under_y
        assert "No skill invocations found." in under_x

    def test_skill_pair_counts_isolated_and_foreign_tagged_sidechain_followers_under_the_branch_entered(
        self, fake_projects, capsys
    ):
        leader_use = [_skill_use("l1", "plan-it")]
        for session_id, follower_tag in (("sess-a", "worktree-agent-abc123"), ("sess-b", "unrelated-branch")):
            _write_jsonl(fake_projects / f"{session_id}.jsonl", [
                _asst(_SONNET, branch="main", ts=_attr_ts(1), content=leader_use),
                _asst(_SONNET, branch="feature-x", ts=_attr_ts(5)),
            ])
            _write_subagent_jsonl(fake_projects, session_id, "agent-1", [
                _asst(_SONNET, branch=follower_tag, sidechain=True, ts=_attr_ts(8),
                      content=[_skill_use("f1", "plan-review")]),
            ])
        skill_pair.cmd_skill_pair(_skill_pair_args(branches="feature-x"))
        out = capsys.readouterr().out
        cols = _table_cols(out, header_contains="Lead", row_contains="2026-W20")
        assert (cols["Lead"], cols["Main"], cols["Side"]) == ("2", "0", "2")

    def test_foreign_cwd_sidechain_skill_name_counts_under_the_dispatching_branch(
        self, fake_projects, capsys
    ):
        """Pins a disclosed flow: a subagent dispatched into another repo has its skill
        names counted under the dispatching branch, so --branches X --include-subagents
        prints them whatever the subagent's own cwd (docs/transcript-analysis-attribution.md, Limits)."""
        session_id = "sess-cross-repo"
        _write_jsonl(fake_projects / f"{session_id}.jsonl", [
            _asst(_SONNET, branch="feature-x", ts=_attr_ts(1)),
            _asst(_SONNET, branch="feature-x", ts=_attr_ts(5)),
        ])
        foreign_record = _asst(_SONNET, branch="other-repo-branch", sidechain=True, ts=_attr_ts(3),
                               content=[_skill_use("f1", "privateco-plugin:internal-runbook")])
        foreign_record["cwd"] = "/elsewhere/other-repo"
        _write_subagent_jsonl(fake_projects, session_id, "agent-1", [foreign_record])
        out = self._run_skill_invocation(capsys, branches="feature-x")
        assert re.search(r"^privateco-plugin:internal-runbook\s+sidechain", out, re.MULTILINE), out
