"""Tests for reviewer-yield's scoring of reviewers a main-thread review-orchestrator dispatch runs: admission,
the Orch column, the table-2 share footer, the nested edit threshold and malformed-input handling."""
import pytest
from transcript_analysis import corpus, reviewer_yield

from ._review_round_corpus_helpers import (
    _COVERAGE_LINE_PREFIX,
    _FINDINGS_FOUND_BUCKET,
    _NESTED_DISPATCH_TS,
    _NESTED_RESULT_TS,
    _OTHER_ROUND_AGENT_TYPE,
    _RETURN_TS,
    _SESSION_ID,
    _SHARE_LINE_PREFIX,
    _SPAWN_TS,
    _TABLE2_HEADING,
    _ZERO_FINDING_BUCKET,
    _ZERO_FINDING_VERDICT,
    _compute_reviewer_yield,
    _expected_coverage_line,
    _expected_share_line,
    _map_another_agent_type_to_another_round_skill,
    _nested_reviewer,
    _NestedCodeWriter,
    _NestedReviewer,
    _orchestrator_reviewer_round,
    _orchestrator_spawn_record,
    _shifted_ts,
    _spy_on_dispatch_index_builds,
    _table1_cols,
    _table2_cols,
    _write_inline_reviewer,
    _write_orchestrator_round_session,
    _write_orchestrator_transcript,
)
from .conftest import (
    _agent_use,
    _asst,
    _edit_use,
    _reviewer_yield_args,
    _skill_block,
    _tool_result,
    _user_msg,
    _write_jsonl,
    _write_subagent_dispatch,
)

_EDIT_AFTER_RESULT_TS = "2026-08-01T10:03:00.000Z"
_EDIT_BEFORE_RESULT_TS = "2026-08-01T10:01:30.000Z"
_CITED_PATH = "/repo/src/app.py"
_FINDINGS_VERDICT = f"Found 1 issue in {_CITED_PATH} needing a fix"


def _nested_findings_reviewer(tool_use_id: str = "n1", **overrides) -> _NestedReviewer:
    return _nested_reviewer(tool_use_id, _FINDINGS_VERDICT, **overrides)


class TestPopulation:
    def test_a_nested_reviewer_counts_exactly_once(self, fake_projects, capsys):
        _write_orchestrator_round_session(fake_projects, reviewers=[_nested_findings_reviewer()])

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        cols = _table1_cols(capsys.readouterr().out)
        assert (cols["Dispatches"], cols["Orch"]) == ("1", "1")
        assert _compute_reviewer_yield(fake_projects)["agg"]["staff-sdet"]["dispatches"] == 1

    def test_a_nested_and_an_inline_reviewer_dispatched_under_the_task_tool_name_are_both_scored(self, fake_projects):
        """Guards against narrowing the scoring loop's tool-name check to `Agent`, which would drop both."""
        inline_records = _write_inline_reviewer(fake_projects, _SESSION_ID, "i1", _FINDINGS_VERDICT, tool_name="Task")
        _write_orchestrator_round_session(
            fake_projects, reviewers=[_nested_findings_reviewer(tool_name="Task")], extra_records=inline_records,
        )

        staff_sdet = _compute_reviewer_yield(fake_projects)["agg"]["staff-sdet"]

        assert (staff_sdet["dispatches"], staff_sdet["orchestrated"]) == (2, 1)

    def test_a_nested_reviewer_whose_records_and_findings_write_follow_its_paired_result_stays_inactive(
        self, fake_projects, capsys,
    ):
        """The findings write lands after the paired result, so only the reviewer-write exclusion keeps it from
        counting as a later edit. With no other edit in the session the dispatch stays Cited and not Active."""
        _write_orchestrator_round_session(fake_projects, reviewers=[_nested_findings_reviewer(
            findings_write_path="/repo/agent-reviews/n1.md", records_after_result=True,
        )])

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        cols = _table2_cols(capsys.readouterr().out)
        assert (cols["Dispatches"], cols["Cited"], cols["Active"]) == ("1", "1", "0")

    def test_a_mixed_session_pools_inline_and_nested_dispatches_and_reports_the_orchestrated_active_share(
        self, fake_projects, capsys,
    ):
        inline_records = _write_inline_reviewer(
            fake_projects, _SESSION_ID, "i1", _FINDINGS_VERDICT, result_ts="2026-08-01T09:50:30.000Z",
        )
        _write_orchestrator_round_session(
            fake_projects,
            reviewers=[
                _nested_findings_reviewer("n1"),
                _NestedReviewer("n2", "2026-08-01T10:01:10.000Z", "2026-08-01T10:01:50.000Z", "All done."),
                _NestedReviewer("n3", "2026-08-01T10:01:20.000Z", "2026-08-01T10:01:55.000Z", _ZERO_FINDING_VERDICT),
            ],
            code_writers=[_NestedCodeWriter("cw1", _EDIT_AFTER_RESULT_TS, "/repo/src/other.py")],
            extra_records=inline_records,
        )

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        out = capsys.readouterr().out
        data = _compute_reviewer_yield(fake_projects)
        findings_found = data["agg2"][("staff-sdet", _FINDINGS_FOUND_BUCKET)]
        assert (_table1_cols(out)["Dispatches"], _table1_cols(out)["Orch"]) == ("4", "3")
        assert _table2_cols(out)["Active"] == "2"
        assert (findings_found["orchestrated_active"], findings_found["active"]) == (1, 2)
        assert _expected_share_line((1, 2), (0, 0)) in out

    def test_each_orchestrated_count_of_a_bucket_counts_only_the_nested_dispatches_that_reached_its_step(
        self, fake_projects, capsys,
    ):
        """One session holds a nested dispatch that is Cited only, one Active but not Edited, one Edited, and an
        inline Edited one, so each count the orchestrated columns split out has its own expected value."""
        edited_path, active_only_path, cited_only_path, inline_path = (
            "/repo/src/edited.py", "/repo/src/active_only.py", "/repo/src/cited_only.py", "/repo/src/inline.py",
        )
        inline_records = _write_inline_reviewer(
            fake_projects, _SESSION_ID, "i1", f"Found 1 issue in {inline_path} needing a fix",
            dispatch_ts="2026-08-01T09:50:00.000Z", result_ts="2026-08-01T09:50:30.000Z",
        )
        inline_edit = _asst("claude-opus-4-7", ts="2026-08-01T09:55:00.000Z", content=[_edit_use("e1", path=inline_path)])
        _write_orchestrator_round_session(
            fake_projects,
            reviewers=[
                _nested_reviewer("n-edited", f"Found 1 issue in {edited_path} needing a fix"),
                _nested_reviewer(
                    "n-active", f"Found 1 issue in {active_only_path} needing a fix",
                    dispatch_ts="2026-08-01T10:01:10.000Z", result_ts="2026-08-01T10:02:10.000Z",
                ),
                _nested_reviewer(
                    "n-cited", f"Found 1 issue in {cited_only_path} needing a fix",
                    dispatch_ts="2026-08-01T10:04:00.000Z", result_ts="2026-08-01T10:05:00.000Z",
                ),
            ],
            code_writers=[
                _NestedCodeWriter("cw-edited", _EDIT_AFTER_RESULT_TS, edited_path),
                _NestedCodeWriter("cw-unrelated", "2026-08-01T10:03:30.000Z", "/repo/src/unrelated.py"),
            ],
            extra_records=[*inline_records, inline_edit],
        )

        findings_found = _compute_reviewer_yield(fake_projects)["agg2"][("staff-sdet", _FINDINGS_FOUND_BUCKET)]
        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        assert findings_found == {
            "cited": 4, "active": 3, "edited": 2,
            "orchestrated_cited": 3, "orchestrated_active": 2, "orchestrated_edited": 1,
        }
        assert _expected_share_line((2, 3), (0, 0)) in capsys.readouterr().out

    def test_a_reviewer_nested_under_a_main_thread_general_purpose_dispatch_is_not_counted(self, fake_projects):
        """Guards against admitting every sidechain reviewer block, not only those on an orchestrator transcript.
        The general-purpose parent's reviewer is the only zero-finding dispatch in the corpus."""
        general_purpose_records = [
            _asst("claude-opus-4-7", ts="2026-08-01T09:50:00.000Z", content=[_agent_use("g1", "general-purpose")]),
            _user_msg([_tool_result("g1", "ok")], ts="2026-08-01T09:55:00.000Z"),
        ]
        _write_subagent_dispatch(
            fake_projects, _SESSION_ID, "agent-g1", "g1",
            [_asst("claude-sonnet-5", sidechain=True, ts="2026-08-01T09:51:00.000Z", content=[
                _agent_use("g-n1", "staff-sdet"),
            ])],
            agent_type="general-purpose",
        )
        _write_subagent_dispatch(
            fake_projects, _SESSION_ID, "agent-g-n1", "g-n1",
            [_asst("claude-sonnet-5", sidechain=True, content=[{"type": "text", "text": _ZERO_FINDING_VERDICT}])],
            agent_type="staff-sdet", spawn_depth=2,
        )
        _write_orchestrator_round_session(
            fake_projects, reviewers=[_nested_findings_reviewer()], extra_records=general_purpose_records,
        )

        data = _compute_reviewer_yield(fake_projects)

        assert data["agg"].get("staff-sdet", {}).get("zero_finding", 0) == 0


class TestSessionIsolation:
    def test_a_sidechain_reviewer_block_in_a_session_with_no_orchestrator_round_stays_unscored_under_a_reused_id(
        self, fake_projects, capsys,
    ):
        _write_orchestrator_round_session(fake_projects, reviewers=[_nested_findings_reviewer("n1")])
        _write_jsonl(fake_projects / "sess-2.jsonl", [
            _asst("claude-opus-4-7", ts="2026-08-01T11:00:00.000Z", content=[_agent_use("g1", "general-purpose")]),
        ])
        _write_subagent_dispatch(
            fake_projects, "sess-2", "agent-g1", "g1",
            [_asst("claude-sonnet-5", sidechain=True, ts="2026-08-01T11:01:00.000Z", content=[
                _agent_use("n1", "staff-sdet"),
            ])],
            agent_type="general-purpose",
        )
        _write_subagent_dispatch(
            fake_projects, "sess-2", "agent-n1", "n1",
            [_asst("claude-sonnet-5", sidechain=True, content=[{"type": "text", "text": _ZERO_FINDING_VERDICT}])],
            agent_type="staff-sdet", spawn_depth=2,
        )

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        cols = _table1_cols(capsys.readouterr().out)
        assert (cols["Dispatches"], cols["Orch"]) == ("1", "1")

    def test_an_unreadable_spawn_under_an_id_two_sessions_share_counts_once_in_each(self, fake_projects):
        for session_id in ("sess-1", "sess-2"):
            _write_jsonl(fake_projects / f"{session_id}.jsonl", [_orchestrator_spawn_record("u1", ts=_SPAWN_TS)])

        data = _compute_reviewer_yield(fake_projects)

        assert data["orchestrator_transcript_read_errors"] == 2


class TestSidechainTurns:
    def test_sidechain_turns_equals_the_corpus_sidechain_assistant_records(self, fake_projects):
        """Guards against counting only the sidechain records admitted to scoring, which would under-report the
        turns the format-drift warning compares against. A second session with no orchestrator round holds
        sidechain records that are never admitted."""
        _write_orchestrator_round_session(
            fake_projects, reviewers=[_nested_findings_reviewer()],
            code_writers=[_NestedCodeWriter("cw1", _EDIT_AFTER_RESULT_TS, "/repo/src/other.py")],
        )
        _write_jsonl(fake_projects / "sess-2.jsonl", [
            _asst("claude-opus-4-7", ts="2026-08-01T11:00:00.000Z", content=[_agent_use("g1", "general-purpose")]),
        ])
        _write_subagent_dispatch(
            fake_projects, "sess-2", "agent-g1", "g1",
            [_asst("claude-sonnet-5", sidechain=True, ts="2026-08-01T11:01:00.000Z", content=[
                {"type": "text", "text": "done"},
            ])],
            agent_type="general-purpose",
        )
        expected_sidechain_turns = sum(
            1 for _jsonl, records in corpus.iter_sessions(fake_projects.parent, include_subagents=True)
            for rec in records if rec.get("type") == "assistant" and rec.get("isSidechain")
        )

        data = _compute_reviewer_yield(fake_projects)

        assert expected_sidechain_turns > 0
        assert data["sidechain_turns"] == expected_sidechain_turns


class TestOrchestratorRoundDiscovery:
    def test_a_main_file_sidechain_record_before_the_spawn_does_not_shift_the_spawn_that_is_read(self, fake_projects):
        records = _write_orchestrator_round_session(
            fake_projects, reviewers=[_nested_findings_reviewer()],
            extra_records=[_asst("claude-opus-4-7", sidechain=True, ts="2026-08-01T09:00:00.000Z")],
        )
        assert records[0]["isSidechain"] is True

        data = _compute_reviewer_yield(fake_projects)

        assert data["agg"]["staff-sdet"]["orchestrated"] == 1

    def test_a_spawn_on_a_record_that_opened_a_plan_review_round_is_read_and_its_reviewer_scored(self, fake_projects):
        """reviewer-yield scores reviewer dispatches in any round, so the round skill that opened the spawn's
        record does not gate the read."""
        round_records = _orchestrator_reviewer_round(
            fake_projects, _SESSION_ID, "o1", spawn_ts=_SPAWN_TS, return_ts=_RETURN_TS,
            reviewers=[_nested_findings_reviewer()],
        )
        round_records[0]["message"]["content"].insert(0, _skill_block("plan-skill", "plan-review"))
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", round_records)

        data = _compute_reviewer_yield(fake_projects)

        assert data["agg"]["staff-sdet"]["orchestrated"] == 1

    def test_a_spawn_whose_agent_type_opens_a_second_round_skill_is_read_and_its_reviewer_scored(
        self, fake_projects, monkeypatch,
    ):
        """reviewer-yield scores reviewer dispatches in any round, so the skill the spawn's own agent type opens
        does not gate the read."""
        _map_another_agent_type_to_another_round_skill(monkeypatch)
        round_records = _orchestrator_reviewer_round(
            fake_projects, _SESSION_ID, "o1", spawn_ts=_SPAWN_TS, return_ts=_RETURN_TS,
            reviewers=[_nested_findings_reviewer()],
        )
        round_records[0]["message"]["content"][-1]["input"]["subagent_type"] = _OTHER_ROUND_AGENT_TYPE
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", round_records)

        data = _compute_reviewer_yield(fake_projects)

        assert data["agg"]["staff-sdet"]["orchestrated"] == 1

    def test_a_spawn_on_a_record_split_across_records_of_one_request_id_is_read_and_its_reviewer_scored(
        self, fake_projects,
    ):
        """Round-open detection consumes only the index of the record carrying the spawn block. Fails if a request-id
        dedup keeps only the first or last record of the request and so drops the spawn block, or if round-open
        indices taken from one record list are applied to another."""
        request_id = "req-split"
        records = _write_orchestrator_round_session(
            fake_projects, reviewers=[_nested_findings_reviewer()], extra_records=[_asst(
                "claude-opus-4-7", ts="2026-08-01T09:59:00.000Z", request_id=request_id,
                content=[{"type": "text", "text": "starting the round"}],
            )],
        )
        spawn_record = records[1]
        spawn_record["requestId"] = request_id
        records.insert(2, _asst(
            "claude-opus-4-7", ts="2026-08-01T10:00:05.000Z", request_id=request_id,
            content=[{"type": "text", "text": "waiting on the round"}],
        ))
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", records)

        data = _compute_reviewer_yield(fake_projects)

        assert data["agg"]["staff-sdet"]["orchestrated"] == 1
        assert data["orchestrator_transcripts_read"] == 1

    def test_a_session_holding_an_orchestrator_round_builds_its_dispatch_index_once(self, fake_projects, monkeypatch):
        """Guards against the spawn read building a second dispatch index for the session."""
        _write_orchestrator_round_session(fake_projects, reviewers=[_nested_findings_reviewer()])
        built_for = _spy_on_dispatch_index_builds(monkeypatch)

        _compute_reviewer_yield(fake_projects)

        assert built_for == [fake_projects / f"{_SESSION_ID}.jsonl"]


class TestMainThreadOnlySessions:
    def test_a_main_thread_only_session_reports_zero_orchestrated_and_zero_coverage_counts(self, fake_projects, capsys):
        """Pins the zero orchestrated count and the zero coverage counts in the data, and the Orch cell as "0"."""
        records = _write_inline_reviewer(fake_projects, _SESSION_ID, "i1", _ZERO_FINDING_VERDICT)
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", records)

        data = _compute_reviewer_yield(fake_projects)
        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        assert data["agg"]["staff-sdet"]["orchestrated"] == 0
        assert _table1_cols(capsys.readouterr().out)["Orch"] == "0"
        assert (
            data["orchestrator_transcripts_read"], data["orchestrator_transcript_read_errors"],
            data["orchestrator_reviewer_dispatches_unresolved"],
        ) == (0, 0, 0)

    def test_a_main_thread_only_session_keeps_its_table_cells_and_prints_no_coverage_line_or_footer(
        self, fake_projects, capsys,
    ):
        """Pins table 1's Dispatches, Found, Zero, Unclass and Findings cells and table 2's Dispatches, Cited,
        Active, Edited and Rate cells of a main-thread-only run, which prints no coverage line or footer."""
        inline_records = _write_inline_reviewer(
            fake_projects, _SESSION_ID, "i1", _FINDINGS_VERDICT,
            dispatch_ts="2026-08-01T09:50:00.000Z", result_ts="2026-08-01T09:50:30.000Z",
        )
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [
            *inline_records,
            _asst("claude-opus-4-7", ts="2026-08-01T10:00:00.000Z", content=[_edit_use("e1", path=_CITED_PATH)]),
        ])

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        out = capsys.readouterr().out
        table1 = _table1_cols(out)
        table2 = _table2_cols(out)
        assert [table1[label] for label in ("Dispatches", "Found", "Zero", "Unclass", "Findings")] == [
            "1", "1", "0", "0", "1",
        ]
        assert [table2[label] for label in ("Dispatches", "Cited", "Active", "Edited", "Rate")] == [
            "1", "1", "1", "1", "insufficient",
        ]
        printed_lines = [line.strip() for line in out.splitlines()]
        assert not any(line.startswith(_COVERAGE_LINE_PREFIX) for line in printed_lines)
        assert not any(line.startswith(_SHARE_LINE_PREFIX) for line in printed_lines)


class TestOrchestratedActiveShareLine:
    @staticmethod
    def _two_types_in_each_bucket(
        *, orchestrated_dispatches: int, orchestrated_active_by_type_and_bucket: dict[tuple[str, str], int],
    ) -> dict:
        active_by_type_and_bucket = {
            ("staff-sdet", _FINDINGS_FOUND_BUCKET): 3, ("ciso-reviewer", _FINDINGS_FOUND_BUCKET): 4,
            ("staff-sdet", _ZERO_FINDING_BUCKET): 5, ("ciso-reviewer", _ZERO_FINDING_BUCKET): 6,
        }
        return {
            "agg": {
                "staff-sdet": {"orchestrated": orchestrated_dispatches},
                "ciso-reviewer": {"orchestrated": 0},
            },
            "agg2": {
                key: {"active": active, "orchestrated_active": orchestrated_active_by_type_and_bucket.get(key, 0)}
                for key, active in active_by_type_and_bucket.items()
            },
        }

    def test_each_bucket_sums_across_agent_types(self):
        data = self._two_types_in_each_bucket(orchestrated_dispatches=6, orchestrated_active_by_type_and_bucket={
            ("staff-sdet", _FINDINGS_FOUND_BUCKET): 1, ("ciso-reviewer", _FINDINGS_FOUND_BUCKET): 2,
            ("ciso-reviewer", _ZERO_FINDING_BUCKET): 3,
        })

        assert reviewer_yield._orchestrated_active_share_line(data) == _expected_share_line((3, 7), (3, 11))

    def test_a_line_of_zero_of_n_when_orchestrated_dispatches_exist_and_none_is_active(self):
        """Guards against gating the line on orchestrated Active dispatches instead of orchestrated ones."""
        data = self._two_types_in_each_bucket(orchestrated_dispatches=2, orchestrated_active_by_type_and_bucket={})

        assert reviewer_yield._orchestrated_active_share_line(data) == _expected_share_line((0, 7), (0, 11))

    def test_no_line_when_no_row_holds_an_orchestrated_dispatch(self):
        data = self._two_types_in_each_bucket(orchestrated_dispatches=0, orchestrated_active_by_type_and_bucket={})

        assert reviewer_yield._orchestrated_active_share_line(data) is None


class TestPrintedPlacement:
    def test_the_coverage_line_prints_under_table_one_and_the_share_footer_under_table_two(
        self, fake_projects, capsys,
    ):
        _write_orchestrator_round_session(
            fake_projects, reviewers=[_nested_findings_reviewer()],
            extra_records=[_orchestrator_spawn_record("u1", ts="2026-08-01T09:30:00.000Z")],
        )

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        lines = [line.strip() for line in capsys.readouterr().out.splitlines()]
        table_two_heading = next(
            index for index, line in enumerate(lines) if line.startswith(_TABLE2_HEADING)
        )
        reviewer_row_indices = [index for index, line in enumerate(lines) if line.startswith("staff-sdet")]
        coverage_index = lines.index(_expected_coverage_line(1, 1, 0))
        share_index = lines.index(_expected_share_line((0, 0), (0, 0)))
        assert max(index for index in reviewer_row_indices if index < table_two_heading) < coverage_index
        assert coverage_index < table_two_heading
        assert max(reviewer_row_indices) < share_index


class TestNestedEditThreshold:
    @pytest.mark.parametrize(
        ("edit_ts", "expected_active", "expected_edited"),
        [(_EDIT_AFTER_RESULT_TS, "1", "1"), (_EDIT_BEFORE_RESULT_TS, "0", "0")],
        ids=["edit_after_the_paired_result", "edit_between_dispatch_and_paired_result"],
    )
    def test_a_nested_code_writer_edit_of_a_cited_path_counts_only_after_the_paired_result(
        self, edit_ts, expected_active, expected_edited, fake_projects, capsys,
    ):
        _write_orchestrator_round_session(
            fake_projects, reviewers=[_nested_findings_reviewer()],
            code_writers=[_NestedCodeWriter("cw1", edit_ts, _CITED_PATH)],
        )

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        out = capsys.readouterr().out
        cols = _table2_cols(out)
        assert (cols["Cited"], cols["Active"], cols["Edited"]) == ("1", expected_active, expected_edited)
        assert _expected_share_line((int(expected_active), int(expected_active)), (0, 0)) in out

    def test_an_edit_in_the_second_of_a_background_run_reviewers_own_last_record_counts_as_active(
        self, fake_projects, capsys,
    ):
        """Characterizes the documented bias: a background-run reviewer's paired result can be its launch
        acknowledgement, as observed on one harness version and not measured. The fixture places the reviewer's
        own records and findings write one second after that result, and the code-writer's edit in that same
        second. The edit follows the paired result and does not follow the reviewer's last record, so a
        threshold keyed to that record would leave the dispatch not Active."""
        reviewers_last_record_ts = _shifted_ts(_NESTED_RESULT_TS, 1)
        _write_orchestrator_round_session(
            fake_projects,
            reviewers=[_nested_findings_reviewer(
                findings_write_path="/repo/agent-reviews/n1.md", records_after_result=True,
            )],
            code_writers=[_NestedCodeWriter("cw1", reviewers_last_record_ts, _CITED_PATH)],
        )

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        cols = _table2_cols(capsys.readouterr().out)
        assert (cols["Cited"], cols["Active"], cols["Edited"]) == ("1", "1", "1")

    @pytest.mark.parametrize(
        ("sibling_kind", "expected_active"), [("staff-sdet", "0"), ("code-writer", "1")],
        ids=["sibling_reviewer_findings_write", "identical_write_by_a_nested_code_writer"],
    )
    def test_a_sibling_reviewers_findings_write_is_not_an_edit_but_a_code_writers_identical_write_is(
        self, sibling_kind, expected_active, fake_projects, capsys,
    ):
        """The write follows the first reviewer's paired result, because in the default shape a reviewer's own
        write precedes its own paired result and so could not test the exclusion."""
        sibling_write_path = "/repo/agent-reviews/sibling.md"
        sibling_dispatch_ts, sibling_result_ts = "2026-08-01T10:03:00.000Z", "2026-08-01T10:04:00.000Z"
        if sibling_kind == "staff-sdet":
            reviewers = [
                _nested_findings_reviewer("n1"),
                _NestedReviewer(
                    "n2", sibling_dispatch_ts, sibling_result_ts, _ZERO_FINDING_VERDICT,
                    findings_write_path=sibling_write_path,
                ),
            ]
            code_writers = []
        else:
            reviewers = [_nested_findings_reviewer("n1")]
            code_writers = [_NestedCodeWriter("cw1", "2026-08-01T10:03:01.000Z", sibling_write_path)]
        _write_orchestrator_round_session(fake_projects, reviewers=reviewers, code_writers=code_writers)

        reviewer_yield.cmd_reviewer_yield(_reviewer_yield_args())

        cols = _table2_cols(capsys.readouterr().out)
        assert (cols["Cited"], cols["Active"]) == ("1", expected_active)


def _valid_reviewer_dispatch_record() -> dict:
    return _asst("claude-sonnet-5", sidechain=True, ts=_NESTED_DISPATCH_TS, content=[
        _agent_use("valid-id", "staff-sdet"),
    ])


def _code_writer_agent_blocks_with_unusable_ids() -> list[dict]:
    """Agent tool_use blocks typed code-writer whose ids are an int, a list, a dict and an empty str."""
    return [_agent_use(unusable_id, "code-writer") for unusable_id in (7, ["x"], {"x": 1}, "")]


class TestSpawnToolUseIds:
    def test_a_task_block_and_a_non_reviewer_agent_block_count_and_a_non_spawn_tool_use_does_not(self):
        records = [_asst("claude-sonnet-5", sidechain=True, content=[
            _agent_use("task-id", "staff-sdet", tool_name="Task"),
            _agent_use("general-purpose-id", "general-purpose"),
            _edit_use("edit-id"),
        ])]

        assert reviewer_yield._spawn_tool_use_ids(records) == {"task-id", "general-purpose-id"}


class TestMalformedInput:
    @pytest.mark.parametrize(
        "malformed_records",
        [
            [
                "not a record",
                {"type": "assistant", "message": "not a message"},
                {"type": "assistant", "message": {"content": ["not a block", 5]}},
                {"type": "assistant", "message": {"content": "a str content"}},
                {"type": "assistant", "message": {"content": {"a": "dict content"}}},
            ],
            [{"type": "assistant", "message": {"content": _code_writer_agent_blocks_with_unusable_ids()}}],
        ],
        ids=["malformed_shapes", "code_writer_agent_blocks_with_unusable_ids"],
    )
    def test_spawn_tool_use_ids_keeps_only_the_valid_staff_sdet_agent_blocks_id(self, malformed_records):
        records = [*malformed_records, _valid_reviewer_dispatch_record()]

        assert reviewer_yield._spawn_tool_use_ids(records) == {"valid-id"}

    def test_a_run_over_an_orchestrator_transcript_with_malformed_blocks_scores_its_valid_nested_reviewer(
        self, fake_projects,
    ):
        orchestrator_records = [
            _asst("claude-sonnet-5", sidechain=True, ts=_NESTED_DISPATCH_TS, content=["not a block", 5]),
            _asst("claude-sonnet-5", sidechain=True, ts=_NESTED_DISPATCH_TS, content="a str content"),
            _asst("claude-sonnet-5", sidechain=True, ts=_NESTED_DISPATCH_TS, content={"a": "dict content"}),
            _asst(
                "claude-sonnet-5", sidechain=True, ts=_NESTED_DISPATCH_TS,
                content=_code_writer_agent_blocks_with_unusable_ids(),
            ),
            _valid_reviewer_dispatch_record(),
            _user_msg([_tool_result("valid-id", "ok")], ts=_NESTED_RESULT_TS),
        ]
        _write_orchestrator_transcript(fake_projects, _SESSION_ID, "o1", orchestrator_records)
        _write_subagent_dispatch(
            fake_projects, _SESSION_ID, "agent-valid-id", "valid-id",
            [_asst("claude-sonnet-5", sidechain=True, content=[{"type": "text", "text": _FINDINGS_VERDICT}])],
            agent_type="staff-sdet", spawn_depth=2,
        )
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [
            _asst("claude-opus-4-7", ts=_SPAWN_TS, content=[_agent_use("o1", "review-orchestrator")]),
        ])

        data = _compute_reviewer_yield(fake_projects)

        assert data["agg"]["staff-sdet"]["orchestrated"] == 1

    @pytest.mark.parametrize(
        "malformed_main_thread_record",
        [_user_msg([{"type": "text", "text": 7}]), {"type": "user", "message": "not a message"}],
        ids=["text_block_with_a_non_str_text", "untimestamped_non_dict_message"],
    )
    def test_a_malformed_main_thread_record_beside_an_orchestrator_round_leaves_its_nested_reviewer_scored(
        self, malformed_main_thread_record, fake_projects,
    ):
        """Guards against round-open detection reading the text of a main-thread record it cannot read, which
        raises and aborts the whole run. The non-dict `message` record carries no timestamp, because a timestamped
        one aborts the run earlier, in the tool-result timestamp map."""
        _write_orchestrator_round_session(
            fake_projects, reviewers=[_nested_findings_reviewer()], extra_records=[malformed_main_thread_record],
        )

        data = _compute_reviewer_yield(fake_projects)

        assert data["agg"]["staff-sdet"]["orchestrated"] == 1

    def test_a_spawn_record_with_a_non_str_text_block_is_dropped_whole_and_its_nested_reviewer_is_not_scored(
        self, fake_projects,
    ):
        """Characterizes the documented limitation: render._is_interpretable drops the whole main-thread record, so
        its spawn block opens no round and the readable sidecar beside it is never attributed. The well-formed
        round beside it, of another reviewer type, is still scored: the drop is record-scoped, neither run-scoped
        (which would score 0) nor repaired at block level (which would score both)."""
        malformed_spawn_record, malformed_return_record = _write_orchestrator_round_session(
            fake_projects, reviewers=[_nested_findings_reviewer()],
        )
        malformed_spawn_record["message"]["content"].append({"type": "text", "text": 7})
        well_formed_round_records = _orchestrator_reviewer_round(
            fake_projects, _SESSION_ID, "o2", spawn_ts=_SPAWN_TS, return_ts=_RETURN_TS,
            reviewers=[_nested_findings_reviewer("n2", agent_type="staff-backend-engineer")],
        )
        _write_jsonl(fake_projects / f"{_SESSION_ID}.jsonl", [
            malformed_spawn_record, malformed_return_record, *well_formed_round_records,
        ])

        data = _compute_reviewer_yield(fake_projects)

        assert "staff-sdet" not in data["agg"]
        assert data["agg"]["staff-backend-engineer"]["orchestrated"] == 1
        assert (
            data["orchestrator_transcripts_read"],
            data["orchestrator_transcript_read_errors"],
            data["orchestrator_reviewer_dispatches_unresolved"],
        ) == (1, 0, 0)

    def test_an_unhashable_id_on_a_code_writer_block_in_a_general_purpose_sidecar_leaves_the_counts_unchanged(
        self, fake_projects,
    ):
        """Guards against a membership test of the id in the orchestrated ids that lacks the isinstance guard and
        runs before the reviewer-type filter, which raises TypeError on an unhashable id."""
        _write_orchestrator_round_session(fake_projects, reviewers=[_nested_findings_reviewer()], extra_records=[
            _asst("claude-opus-4-7", ts="2026-08-01T09:50:00.000Z", content=[_agent_use("g1", "general-purpose")]),
        ])
        general_purpose_text = [{"type": "text", "text": "done"}]
        _write_subagent_dispatch(
            fake_projects, _SESSION_ID, "agent-g1", "g1",
            [_asst("claude-sonnet-5", sidechain=True, ts="2026-08-01T09:51:00.000Z", content=general_purpose_text)],
            agent_type="general-purpose",
        )
        without_block = _compute_reviewer_yield(fake_projects)
        _write_subagent_dispatch(
            fake_projects, _SESSION_ID, "agent-g1", "g1",
            [_asst("claude-sonnet-5", sidechain=True, ts="2026-08-01T09:51:00.000Z", content=[
                _agent_use(["x"], "code-writer"), *general_purpose_text,
            ])],
            agent_type="general-purpose",
        )

        with_block = _compute_reviewer_yield(fake_projects)

        assert with_block["agg"] == without_block["agg"]
        assert with_block["agg2"] == without_block["agg2"]
