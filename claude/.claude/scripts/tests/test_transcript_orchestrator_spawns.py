"""Tests for transcript_analysis/orchestrator_spawns.py: finding and reading the own transcript of each
review-orchestrator spawn on a round-open record."""
from pathlib import Path

import pytest
from transcript_analysis import orchestrator_spawns

from ._review_round_corpus_helpers import (
    _ORCHESTRATOR_AGENT_TYPE,
    _OTHER_ROUND_AGENT_TYPE,
    _OTHER_ROUND_SKILL,
    _map_another_agent_type_to_another_round_skill,
    _orchestrator_return_record,
    _orchestrator_spawn_record,
    _spy_on_dispatch_index_builds,
    _spy_on_sidecar_parses,
    _write_orchestrator_transcript,
)
from .conftest import _agent_use, _asst, _user_msg, _write_jsonl, _write_subagent_dispatch

_SPAWN_TS = "2026-08-01T10:00:00.000Z"
_RETURN_TS = "2026-08-01T10:01:00.000Z"
_SIDECAR_TS = "2026-08-01T10:00:30.000Z"

_ABSENT = object()


def _write_session(fake_projects: Path, records: list[dict], session_id: str = "sess-1") -> Path:
    jsonl = fake_projects / f"{session_id}.jsonl"
    _write_jsonl(jsonl, records)
    return jsonl


def _single_spawn_records() -> list[dict]:
    return [
        _orchestrator_spawn_record("o1", ts=_SPAWN_TS),
        _orchestrator_return_record("o1", ts=_RETURN_TS),
    ]


def _single_spawn_session(fake_projects: Path) -> tuple[Path, list[dict]]:
    records = _single_spawn_records()
    return _write_session(fake_projects, records), records


def _sidecar_record_with_text(text: str, *, request_id: str) -> dict:
    """A sidechain assistant record, as _write_orchestrator_transcript leaves it on disk."""
    return _asst(
        "claude-sonnet-5", sidechain=True, ts=_SIDECAR_TS, request_id=request_id,
        content=[{"type": "text", "text": text}],
    )


class TestIterSpawnTranscripts:
    def test_readable_spawn_yields_its_index_id_skill_and_records_without_requestid_dedup(self, fake_projects):
        jsonl, records = _single_spawn_session(fake_projects)
        _write_orchestrator_transcript(fake_projects, "sess-1", "o1", [
            _sidecar_record_with_text("first", request_id="req-1"),
            _sidecar_record_with_text("second", request_id="req-1"),
        ])
        expected_records = [
            _sidecar_record_with_text("first", request_id="req-1"),
            _sidecar_record_with_text("second", request_id="req-1"),
        ]

        items = list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [0]))

        assert items == [orchestrator_spawns.SpawnTranscript(0, "o1", "code-review", expected_records)]

    def test_spawn_block_of_another_mapped_agent_type_yields_that_skill_and_its_records(
        self, fake_projects, monkeypatch,
    ):
        """The generator reads every mapped spawn block's sidecar and reports the skill it maps to,
        leaving the choice of skill to the caller. Guards a literal in place of the mapped skill."""
        _map_another_agent_type_to_another_round_skill(monkeypatch)
        records = [_asst("claude-sonnet-5", ts=_SPAWN_TS, content=[_agent_use("p1", _OTHER_ROUND_AGENT_TYPE)])]
        jsonl = _write_session(fake_projects, records)
        _write_orchestrator_transcript(
            fake_projects, "sess-1", "p1", [_sidecar_record_with_text("plan findings", request_id="req-1")],
            agent_type=_OTHER_ROUND_AGENT_TYPE,
        )
        expected_records = [_sidecar_record_with_text("plan findings", request_id="req-1")]

        items = list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [0]))

        assert items == [orchestrator_spawns.SpawnTranscript(0, "p1", _OTHER_ROUND_SKILL, expected_records)]

    def test_spawn_with_no_sidecar_yields_none_records_and_keeps_its_id(self, fake_projects):
        jsonl, records = _single_spawn_session(fake_projects)

        items = list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [0]))

        assert items == [orchestrator_spawns.SpawnTranscript(0, "o1", "code-review", None)]

    def test_spawn_whose_sidecar_is_empty_yields_none_records(self, fake_projects):
        jsonl, records = _single_spawn_session(fake_projects)
        _write_orchestrator_transcript(fake_projects, "sess-1", "o1", [])

        items = list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [0]))

        assert items == [orchestrator_spawns.SpawnTranscript(0, "o1", "code-review", None)]

    @pytest.mark.parametrize(
        "unusable_id",
        [
            pytest.param(_ABSENT, id="absent"),
            pytest.param("", id="empty-str"),
            pytest.param(7, id="int"),
            pytest.param(["o1"], id="list"),
            pytest.param({"id": "o1"}, id="dict"),
        ],
    )
    def test_spawn_with_an_unusable_id_yields_none_id_and_none_records_even_when_a_sidecar_matches_its_text(
        self, fake_projects, unusable_id,
    ):
        records = _single_spawn_records()
        spawn_block = records[0]["message"]["content"][-1]
        if unusable_id is _ABSENT:
            del spawn_block["id"]
        else:
            spawn_block["id"] = unusable_id
        jsonl = _write_session(fake_projects, records)
        _write_orchestrator_transcript(fake_projects, "sess-1", "7", [_asst("claude-sonnet-5", ts=_SIDECAR_TS)])
        _write_orchestrator_transcript(fake_projects, "sess-1", "o1", [_asst("claude-sonnet-5", ts=_SIDECAR_TS)])

        items = list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [0]))

        assert items == [orchestrator_spawns.SpawnTranscript(0, None, "code-review", None)]

    @pytest.mark.parametrize("path_shape", ["relative_traversal", "absolute"])
    def test_spawn_with_a_path_shaped_str_id_yields_none_records_even_when_a_file_exists_at_that_path(
        self, fake_projects, tmp_path, path_shape,
    ):
        """An id is only an index key. Guards against building a sidecar path from a transcript-derived id, which
        would read any `.jsonl` the process can open."""
        session_dir = fake_projects / "sess-1"
        if path_shape == "relative_traversal":
            path_shaped_id = "../agent-o1"
            decoy_paths = [session_dir / "agent-o1.jsonl", session_dir / "agent-o1"]
        else:
            decoy_stem = tmp_path / "decoy-outside-the-session"
            path_shaped_id = str(decoy_stem)
            decoy_paths = [decoy_stem, decoy_stem.with_suffix(".jsonl")]
        subagents_dir = session_dir / "subagents"
        subagents_dir.mkdir(parents=True, exist_ok=True)
        for decoy_path in decoy_paths:
            _write_jsonl(decoy_path, [_sidecar_record_with_text("decoy", request_id="req-1")])
        # Positive control: the plain joins a regression would build reach a decoy, so the case cannot go vacuous.
        assert (subagents_dir / path_shaped_id).exists()
        assert (subagents_dir / f"{path_shaped_id}.jsonl").exists()
        records = _single_spawn_records()
        records[0]["message"]["content"][-1]["id"] = path_shaped_id
        jsonl = _write_session(fake_projects, records)

        items = list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [0]))

        assert items == [orchestrator_spawns.SpawnTranscript(0, path_shaped_id, "code-review", None)]

    def test_spawn_whose_sidecar_file_stem_shares_nothing_with_its_id_yields_that_files_records(self, fake_projects):
        """The sidecar path comes from the dispatch index entry, not from the spawn id. Guards a path built from the id."""
        jsonl, records = _single_spawn_session(fake_projects)
        _write_subagent_dispatch(
            fake_projects, "sess-1", "agent-unrelated-stem", "o1",
            [_sidecar_record_with_text("indexed file", request_id="req-1")],
            agent_type=_ORCHESTRATOR_AGENT_TYPE,
        )
        expected_records = [_sidecar_record_with_text("indexed file", request_id="req-1")]

        items = list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [0]))

        assert items == [orchestrator_spawns.SpawnTranscript(0, "o1", "code-review", expected_records)]

    def test_spawn_on_an_index_not_passed_yields_nothing(self, fake_projects):
        records = [
            _orchestrator_spawn_record("o1", ts=_SPAWN_TS),
            _asst("claude-sonnet-5", ts=_RETURN_TS),
        ]
        jsonl = _write_session(fake_projects, records)
        _write_orchestrator_transcript(fake_projects, "sess-1", "o1", [_asst("claude-sonnet-5", ts=_SIDECAR_TS)])

        assert list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [])) == []
        assert list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [1])) == []

    def test_non_assistant_record_at_a_passed_index_yields_nothing_and_builds_no_index(
        self, fake_projects, monkeypatch,
    ):
        built_for = _spy_on_dispatch_index_builds(monkeypatch)
        records = [
            _user_msg(
                [{"type": "text", "text": "<command-name>/code-review</command-name>"},
                 _agent_use("o1", _ORCHESTRATOR_AGENT_TYPE)],
                branch="feat", ts=_SPAWN_TS,
            ),
        ]
        jsonl = _write_session(fake_projects, records)
        _write_orchestrator_transcript(fake_projects, "sess-1", "o1", [_asst("claude-sonnet-5", ts=_SIDECAR_TS)])

        assert list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [0])) == []
        assert built_for == []

    @pytest.mark.parametrize(
        "record",
        [
            pytest.param({"type": "assistant", "message": None}, id="message-none"),
            pytest.param({"type": "assistant", "message": {"content": None}}, id="content-none"),
        ],
    )
    def test_assistant_record_with_no_message_or_no_content_yields_nothing(self, fake_projects, record):
        records = [record]
        jsonl = _write_session(fake_projects, records)

        assert list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [0])) == []

    def test_two_spawn_blocks_in_one_record_yield_two_items_sharing_the_spawn_index_in_block_order(
        self, fake_projects,
    ):
        records = [
            _orchestrator_spawn_record(
                "o1", ts=_SPAWN_TS, extra_blocks=(_agent_use("o2", _ORCHESTRATOR_AGENT_TYPE),),
            ),
        ]
        jsonl = _write_session(fake_projects, records)

        items = list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [0]))

        assert [(item.spawn_idx, item.tool_use_id) for item in items] == [(0, "o2"), (0, "o1")]

    def test_repeated_round_open_indices_yield_each_spawn_once_in_ascending_order(self, fake_projects):
        records = [_asst("claude-sonnet-5", ts=_SPAWN_TS) for _ in range(9)]
        records[1] = _orchestrator_spawn_record("o1", ts=_SPAWN_TS)
        records[8] = _orchestrator_spawn_record("o2", ts=_RETURN_TS)
        jsonl = _write_session(fake_projects, records)

        # A CPython set iterates 8 before 1, so only sorted() yields ascending order.
        items = list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [8, 1, 8]))

        assert [(item.spawn_idx, item.tool_use_id) for item in items] == [(1, "o1"), (8, "o2")]

    def test_non_orchestrator_dispatch_block_is_not_yielded(self, fake_projects):
        records = [_asst("claude-sonnet-5", ts=_SPAWN_TS, content=[_agent_use("w1", "code-writer")])]
        jsonl = _write_session(fake_projects, records)

        assert list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [0])) == []


class TestDispatchIndexBuiltLazily:
    """The private corpus._index_subagent_dispatches build lists and parses every `.meta.json` in the
    session's subagents/ directory, so the build count is a cost tripwire."""

    def test_no_spawn_block_builds_no_index(self, fake_projects, monkeypatch):
        built_for = _spy_on_dispatch_index_builds(monkeypatch)
        records = [_asst("claude-sonnet-5", ts=_SPAWN_TS, content=[_agent_use("w1", "code-writer")])]
        jsonl = _write_session(fake_projects, records)

        list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [0]))

        assert built_for == []

    def test_two_spawn_blocks_build_the_index_once(self, fake_projects, monkeypatch):
        built_for = _spy_on_dispatch_index_builds(monkeypatch)
        records = [
            _orchestrator_spawn_record("o1", ts=_SPAWN_TS),
            _orchestrator_spawn_record("o2", ts=_RETURN_TS),
        ]
        jsonl = _write_session(fake_projects, records)

        items = list(orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [0, 1]))

        assert len(items) == 2
        assert built_for == [jsonl]

    def test_passed_dispatch_index_is_used_and_no_index_is_built(self, fake_projects, monkeypatch):
        """Exercises the injection seam only: a sidecar outside the spawn's own session stands in
        for an indexed one, since the generator does not check which session an index belongs to."""
        built_for = _spy_on_dispatch_index_builds(monkeypatch)
        jsonl, records = _single_spawn_session(fake_projects)
        _write_orchestrator_transcript(
            fake_projects, "sess-other", "o1", [_sidecar_record_with_text("passed index", request_id="req-1")],
        )
        other_sidecar = next((fake_projects / "sess-other" / "subagents").glob("*.jsonl"))
        expected_records = [_sidecar_record_with_text("passed index", request_id="req-1")]

        items = list(orchestrator_spawns.iter_spawn_transcripts(
            jsonl, records, [0], dispatch_index={"o1": (other_sidecar, None)},
        ))

        assert items == [orchestrator_spawns.SpawnTranscript(0, "o1", "code-review", expected_records)]
        assert built_for == []

    def test_passed_dispatch_index_entry_whose_file_is_missing_yields_none_records_and_keeps_the_id(
        self, fake_projects, monkeypatch,
    ):
        built_for = _spy_on_dispatch_index_builds(monkeypatch)
        jsonl, records = _single_spawn_session(fake_projects)
        missing_sidecar = fake_projects / "sess-1" / "subagents" / "agent-missing.jsonl"

        items = list(orchestrator_spawns.iter_spawn_transcripts(
            jsonl, records, [0], dispatch_index={"o1": (missing_sidecar, None)},
        ))

        assert items == [orchestrator_spawns.SpawnTranscript(0, "o1", "code-review", None)]
        assert built_for == []


class TestSidecarsReadLazily:
    def test_taking_one_item_parses_one_sidecar(self, fake_projects, monkeypatch):
        parsed = _spy_on_sidecar_parses(monkeypatch)
        records = [
            _orchestrator_spawn_record("o1", ts=_SPAWN_TS),
            _orchestrator_spawn_record("o2", ts=_RETURN_TS),
        ]
        jsonl = _write_session(fake_projects, records)
        _write_orchestrator_transcript(fake_projects, "sess-1", "o1", [_asst("claude-sonnet-5", ts=_SIDECAR_TS)])
        _write_orchestrator_transcript(fake_projects, "sess-1", "o2", [_asst("claude-sonnet-5", ts=_SIDECAR_TS)])

        spawn_transcripts = orchestrator_spawns.iter_spawn_transcripts(jsonl, records, [0, 1])
        first_item = next(spawn_transcripts)
        parsed_after_first_item = len(parsed)
        spawn_transcripts.close()

        assert first_item.tool_use_id == "o1"
        assert parsed_after_first_item == 1
