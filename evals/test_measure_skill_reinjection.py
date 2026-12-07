"""Tests for measure_skill_reinjection.py: the generated skills, the turns and the command, copy analysis, and whole
runs through a stubbed launcher. No test launches `claude`."""
from __future__ import annotations

import inspect
import json
import subprocess
import sys
import uuid
from collections.abc import Callable
from pathlib import Path

import measure_skill_reinjection as msr
import measure_subagent_model_resolution as msmr
import pytest
from review_bench import runner as bench_runner
from transcript_analysis import skill_reinjection

_CLAUDE_DIR = Path(__file__).resolve().parent.parent / "claude" / ".claude"
# The import below carries `noqa: E402`: the scripts test package resolves only once `claude/.claude` is on
# `sys.path`, which pytest's `pythonpath` setting does not list, so this file collects when run alone.
if str(_CLAUDE_DIR) not in sys.path:
    sys.path.insert(0, str(_CLAUDE_DIR))

from scripts.tests._skill_reinjection_helpers import CUT_LENGTH, attachment, boundary, skill_entry  # noqa: E402

TURN_ARGUMENT = "Reply with only the word OK."
PREFIX = "Base directory for this skill: /tmp/skill-reinjection-project/.claude/skills/over\n\n"
ARGUMENTS_TEXT = "\nARGUMENTS: Reply with only the word OK."
ASTRAL_CHARACTER = "\U0001d11e"
MULTI_BYTE_BMP_CHARACTER = "€"
CLAUDE_VERSION = "2.1.999 (Claude Code)"
STREAM_MODEL = "claude-test-model"
# Named unlike the launch directory with only `/` replaced, so a lookup built from the cwd would miss it.
STORE_DIR_NAME = "store-named-unlike-the-cwd"

# Captured before any test patches it, so the stub's signature is checked against the real launcher's.
_REAL_LAUNCHER = msmr._run_claude_to_completion


def _body_text(skill: msr.GeneratedSkill) -> str:
    return "".join(f"{line}\n" for line in skill.body_lines)


def _over() -> msr.GeneratedSkill:
    return msr.generated_skills()[0]


def _at_cap() -> msr.GeneratedSkill:
    return msr.generated_skills()[1]


def _cut_copy(skill: msr.GeneratedSkill, total_code_points: int = CUT_LENGTH) -> str:
    marker_line = "\n" + skill_reinjection.TRUNCATION_MARKER
    return (PREFIX + _body_text(skill))[: total_code_points - len(marker_line)] + marker_line


def _whole_copy(skill: msr.GeneratedSkill) -> str:
    """The body between the prefix and the invocation's arguments, with no final newline."""
    return PREFIX + _body_text(skill) + ARGUMENTS_TEXT


class TestGeneratedSkills:
    def test_the_over_text_is_40000_code_points_and_its_first_cut_length_separates_the_three_units(self) -> None:
        over = _over()
        first_cut = over.text[:CUT_LENGTH]

        assert over.name == "over"
        assert len(over.text) == 40_000
        assert len(first_cut.encode("utf-16-le")) // 2 > len(first_cut)
        assert len(first_cut.encode("utf-8")) > len(first_cut.encode("utf-16-le")) // 2

    def test_the_at_cap_file_written_to_the_project_is_exactly_19000_characters(self, tmp_path: Path) -> None:
        msr.write_generated_skills(tmp_path, msr.generated_skills())

        at_cap_text = (tmp_path / ".claude" / "skills" / "at-cap" / "SKILL.md").read_bytes().decode("utf-8")

        assert len(at_cap_text) == 19_000
        assert at_cap_text.startswith("---\nname: at-cap\n")

    def test_every_body_line_has_one_width_and_the_bmp_character_and_only_every_tenth_the_astral_one(self) -> None:
        body_lines = _over().body_lines

        assert {len(line) for line in body_lines} == {49}
        assert len(set(body_lines)) == len(body_lines)
        assert all(MULTI_BYTE_BMP_CHARACTER in line for line in body_lines)
        assert [index for index, line in enumerate(body_lines, 1) if ASTRAL_CHARACTER in line] == list(
            range(10, len(body_lines) + 1, 10)
        )

    def test_a_total_too_small_for_one_body_line_raises(self) -> None:
        with pytest.raises(ValueError, match="cannot hold"):
            msr.build_generated_skill("tiny", 100)


class TestBuildTurnLines:
    def test_one_newline_terminated_user_turn_per_skill_then_compact(self) -> None:
        data, turn_uuids = msr.build_turn_lines(["over", "at-cap"])

        assert data.endswith(b"\n")
        turns = [json.loads(line) for line in data.split(b"\n")[:-1]]
        assert [turn["message"]["content"] for turn in turns] == [
            f"/over {TURN_ARGUMENT}", f"/at-cap {TURN_ARGUMENT}", "/compact",
        ]
        for turn in turns:
            assert turn["type"] == "user"
            assert turn["message"]["role"] == "user"
            assert turn["parent_tool_use_id"] is None
            assert turn["priority"] == "later"
            assert uuid.UUID(turn["uuid"]).version == 4
        assert [turn["uuid"] for turn in turns] == turn_uuids
        assert len(set(turn_uuids)) == 3


class TestCommandLine:
    def test_the_built_command_is_the_expected_argument_list(self) -> None:
        assert msr.build_run_command(session_id="session-under-test", budget_cap_usd=2.5) == [
            "claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            "--session-id", "session-under-test", "--setting-sources", "project", "--strict-mcp-config",
            "--max-budget-usd", "2.5",
        ]

    @pytest.mark.parametrize(
        "argv",
        [["--timeout-s", "60"], ["--budget-cap-usd", "2.5"], ["--budget-cap-usd", "0", "--timeout-s", "60"],
         ["--budget-cap-usd", "2.5", "--timeout-s", "-1"], ["--budget-cap-usd", "nan", "--timeout-s", "60"],
         ["--budget-cap-usd", "inf", "--timeout-s", "60"], ["--budget-cap-usd", "1e999", "--timeout-s", "60"]],
        ids=["no-budget-cap", "no-timeout", "zero-budget-cap", "negative-timeout", "nan-budget-cap",
             "infinite-budget-cap", "overflowing-budget-cap"],
    )
    def test_the_parser_rejects_a_missing_non_positive_or_non_finite_cap(self, argv: list[str]) -> None:
        with pytest.raises(SystemExit):
            msr.build_arg_parser().parse_args(argv)


class TestRunFields:
    @pytest.mark.parametrize(
        ("timed_out", "exit_status", "expected"),
        [(False, 0, True), (False, 1, False), (False, None, False), (False, -9, False),
         (True, 0, False), (True, 1, False), (True, None, False), (True, -9, False)],
    )
    def test_the_last_cost_is_the_runs_cost_only_for_an_untimed_clean_exit(
        self, timed_out: bool, exit_status: int | None, expected: bool,
    ) -> None:
        run = msr.RunFields(
            session_id="session-under-test", claude_version=CLAUDE_VERSION, model=STREAM_MODEL,
            exit_status=exit_status, stderr_tail="", timed_out=timed_out, turn_uuids=[], results=[], wall_time_s=1.0,
        )

        assert run.last_cost_is_the_runs_cost is expected


class TestStreamParsing:
    def test_non_json_undecodable_and_non_object_lines_are_skipped(self) -> None:
        lines = [b"not json", b"\x80 not utf-8", b"[1, 2]", b'{"type": "result"}']

        assert msr._stream_records(lines) == [{"type": "result"}]

    @pytest.mark.parametrize(
        "records",
        [
            [{"type": "system", "subtype": "status", "model": STREAM_MODEL}, {"type": "result"}],
            [{"type": "system", "subtype": "init", "model": None}],
            [],
        ],
        ids=["no-init-record", "non-string-model", "empty-stream"],
    )
    def test_a_stream_without_a_string_init_model_has_no_model(self, records: list[dict]) -> None:
        assert msr.stream_model(records) is None

    def test_a_result_naming_a_uuid_in_both_fields_answers_it_once_in_field_order(self) -> None:
        record = {"type": "result", "user_message_uuid": "turn-a", "user_message_uuids": ["turn-a", "turn-b"]}

        assert msr._answered_uuids(record) == ("turn-a", "turn-b")

    def test_a_result_naming_no_uuid_answers_none(self) -> None:
        assert msr._answered_uuids({"type": "result"}) == ()


class TestAnalyseCopy:
    def test_a_cut_copy_reports_its_lengths_its_marker_and_its_prefix(self) -> None:
        over = _over()
        content = _cut_copy(over)

        analysis = msr.analyse_copy("over", content, over)

        assert analysis.lengths.code_points == CUT_LENGTH
        assert analysis.lengths.utf16_units == CUT_LENGTH + content.count(ASTRAL_CHARACTER)
        assert analysis.lengths.utf8_bytes == len(content.encode("utf-8"))
        assert analysis.ends_in_marker is True
        assert analysis.holds_frontmatter is False
        assert analysis.holds_whole_body is False
        assert analysis.prefix == "Base directory for this skill: /tmp/skill-reinjection-project/.claude/skills/over\\n\\n"
        assert analysis.prefix_code_points == len(PREFIX)
        assert analysis.tail is None

    def test_a_shortened_copy_with_no_marker_reads_as_not_whole_and_its_tail_as_none(self) -> None:
        over = _over()

        analysis = msr.analyse_copy("over", (PREFIX + _body_text(over))[:5_000], over)

        assert analysis.ends_in_marker is False
        assert analysis.holds_whole_body is False
        assert analysis.tail is None

    def test_a_copy_missing_one_interior_line_reads_as_not_whole(self) -> None:
        at_cap = _at_cap()
        lines = list(at_cap.body_lines)
        del lines[5]

        analysis = msr.analyse_copy("at-cap", PREFIX + "".join(f"{line}\n" for line in lines), at_cap)

        assert analysis.ends_in_marker is False
        assert analysis.holds_whole_body is False
        assert analysis.tail == "\\n"

    def test_a_copy_holding_every_line_with_two_swapped_reads_as_not_whole(self) -> None:
        at_cap = _at_cap()
        lines = list(at_cap.body_lines)
        lines[5], lines[6] = lines[6], lines[5]

        analysis = msr.analyse_copy("at-cap", PREFIX + "".join(f"{line}\n" for line in lines), at_cap)

        assert analysis.ends_in_marker is False
        assert analysis.holds_whole_body is False

    def test_every_body_line_between_a_prefix_and_arguments_text_reads_as_whole(self) -> None:
        at_cap = _at_cap()

        analysis = msr.analyse_copy("at-cap", _whole_copy(at_cap), at_cap)

        assert analysis.holds_whole_body is True
        assert analysis.holds_frontmatter is False
        assert analysis.prefix_code_points == len(PREFIX)
        assert analysis.tail == "\\n\\nARGUMENTS: Reply with only the word OK."

    def test_a_copy_carrying_the_frontmatter_reports_it_inside_the_prefix(self) -> None:
        at_cap = _at_cap()

        analysis = msr.analyse_copy("at-cap", at_cap.text, at_cap)

        assert analysis.holds_frontmatter is True
        assert analysis.holds_whole_body is True
        assert analysis.prefix is not None
        assert analysis.prefix.startswith("---\\nname: at-cap\\n")

    def test_the_prefix_and_tail_excerpts_are_cut_to_200_code_points(self) -> None:
        at_cap = _at_cap()

        analysis = msr.analyse_copy("at-cap", "p" * 500 + _body_text(at_cap) + "t" * 500, at_cap)

        assert analysis.prefix == "p" * 200
        assert analysis.prefix_code_points == 500
        assert analysis.tail == "\\n" + "t" * 199

    def test_a_copy_under_a_name_no_generated_skill_has_is_measured_and_left_uncompared(self) -> None:
        analysis = msr.analyse_copy("other", "plain body", None)

        assert analysis.lengths.code_points == 10
        assert analysis.ends_in_marker is False
        assert analysis.body_compared is False
        assert (
            analysis.holds_frontmatter, analysis.holds_whole_body, analysis.prefix, analysis.prefix_code_points,
            analysis.tail,
        ) == (None, None, None, None, None)


class TestCopiesAfterLastBoundary:
    def test_only_main_thread_copies_after_the_last_boundary_count(self) -> None:
        records = [
            attachment(skill_entry("before-any-boundary")),
            boundary("boundary-1"),
            attachment(skill_entry("under-the-earlier-boundary")),
            boundary("boundary-2"),
            attachment(skill_entry("sidechain-copy"), sidechain=True),
            attachment(skill_entry("kept", "kept body")),
        ]

        assert msr.copies_after_last_boundary(records) == [("kept", "kept body")]

    def test_a_sidechain_boundary_after_the_last_main_boundary_leaves_its_copies_in_place(self) -> None:
        records = [
            boundary("boundary-1"),
            attachment(skill_entry("kept", "kept body")),
            boundary("sidechain-boundary", sidechain=True),
            attachment(skill_entry("also-kept", "also kept body")),
        ]

        assert msr.copies_after_last_boundary(records) == [("kept", "kept body"), ("also-kept", "also kept body")]

    def test_a_transcript_with_no_boundary_has_no_copies(self) -> None:
        assert msr.copies_after_last_boundary([attachment(skill_entry("before-any-boundary"))]) == []


def _two_compaction_transcript(over_content: str) -> list[dict]:
    """A decoy copy under an earlier boundary, and both generated copies under the last one."""
    return [
        boundary("boundary-1"),
        attachment(skill_entry("decoy", "decoy body")),
        boundary("boundary-2"),
        attachment(skill_entry("over", over_content), skill_entry("at-cap", _whole_copy(_at_cap()))),
    ]


def _parameter_shape(function: Callable) -> list[tuple[str, object]]:
    return [(parameter.name, parameter.kind) for parameter in inspect.signature(function).parameters.values()]


class _WholeRun:
    """Drives `main()` with `claude --version`, the signal routing and the launcher stubbed, and the transcript flush
    wait recorded and set to one check."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.config_dir = tmp_path / "config"
        self.json_path = tmp_path / "report.json"
        self.monkeypatch = monkeypatch
        self.seen: dict = {}
        self.launched_session_ids: list[str] = []
        self.version_exit_status = 0
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(self.config_dir))
        monkeypatch.setattr(bench_runner, "SESSION_FLUSH_TIMEOUT_S", 0.0)
        monkeypatch.setattr(
            msmr, "route_termination_signals_to_keyboard_interrupt",
            lambda: self.seen.update(launches_before_signal_routing=list(self.launched_session_ids)),
        )

        def fake_version_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess:
            assert cmd == ["claude", "--version"]
            self.seen["version_timeout"] = kwargs.get("timeout")
            if self.version_exit_status != 0:
                return subprocess.CompletedProcess(cmd, self.version_exit_status, stdout="", stderr="synthetic failure")
            return subprocess.CompletedProcess(cmd, 0, stdout=f"{CLAUDE_VERSION}\n", stderr="")

        monkeypatch.setattr(subprocess, "run", fake_version_run)

        real_flush_wait = bench_runner.wait_for_session_flush

        def recording_flush_wait(projects_root: Path, session_id: str, **kwargs: bool) -> Path | None:
            self.seen["flush_wait"] = (projects_root, session_id, kwargs)
            return real_flush_wait(projects_root, session_id, **kwargs)

        monkeypatch.setattr(bench_runner, "wait_for_session_flush", recording_flush_wait)

    @property
    def store_dir(self) -> Path:
        return self.config_dir / "projects" / STORE_DIR_NAME

    @property
    def session_id(self) -> str:
        return self.launched_session_ids[-1]

    def run_main(self, *, budget_cap_usd: str = "1", timeout_s: str = "60", json_path: Path | None = None) -> int:
        self.monkeypatch.setattr(sys, "argv", [
            "measure_skill_reinjection.py", "--budget-cap-usd", budget_cap_usd, "--timeout-s", timeout_s,
            "--json", str(json_path or self.json_path),
        ])
        return msr.main()

    def stub_launch(
        self, *, transcript_records: list[dict] | None, timed_out: bool = False, exit_status: int = 0,
        stderr_tail: str = "", result_records: Callable[[list[str]], list[dict]] = lambda _turn_uuids: [],
        model: str | None = STREAM_MODEL, raise_after_transcript: BaseException | None = None,
    ) -> None:
        """`result_records` builds the stream's `result` records from the turn uuids the stub reads on stdin. A None
        `model` leaves out the `system`/`init` record. `raise_after_transcript` is raised once the transcript is
        written, as an interrupt arriving mid-launch would be."""

        def fake_run_claude(
            cmd: list[str], cwd: Path, timeout_s: int, *, outcome: msmr.LaunchOutcome | None = None,
            stdin: object = subprocess.DEVNULL,
        ) -> tuple[list[bytes], bool]:
            session_id = cmd[cmd.index("--session-id") + 1]
            self.launched_session_ids.append(session_id)
            self.seen.update(cmd=cmd, cwd=cwd, timeout_s=timeout_s)
            # Reads through the file descriptor, as Popen does, so a stdin with no descriptor fails here too.
            with open(stdin.fileno(), "rb", closefd=False) as stdin_reader:
                turns = [json.loads(line) for line in stdin_reader.read().splitlines()]
            self.seen["turns"] = [turn["message"]["content"] for turn in turns]
            self.seen["turn_uuids"] = [turn["uuid"] for turn in turns]
            self.seen["skill_files"] = sorted(path.relative_to(cwd).as_posix() for path in cwd.rglob("SKILL.md"))
            if transcript_records is not None:
                self.store_dir.mkdir(parents=True, exist_ok=True)
                (self.store_dir / f"{session_id}.jsonl").write_text(
                    "".join(json.dumps(record) + "\n" for record in transcript_records)
                )
            if raise_after_transcript is not None:
                raise raise_after_transcript
            init_records = [{"type": "system", "subtype": "init", "model": model}] if model is not None else []
            stream_lines = [
                json.dumps(record).encode() for record in [*init_records, *result_records(self.seen["turn_uuids"])]
            ]
            outcome.exit_status = exit_status
            outcome.stderr_tail = stderr_tail
            return stream_lines, timed_out

        assert _parameter_shape(fake_run_claude) == _parameter_shape(_REAL_LAUNCHER)
        self.monkeypatch.setattr(msmr, "_run_claude_to_completion", fake_run_claude)

    def report(self) -> dict:
        return json.loads(self.json_path.read_text())


@pytest.fixture
def whole_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _WholeRun:
    return _WholeRun(tmp_path, monkeypatch)


class TestWholeRun:
    def test_a_run_prints_and_writes_every_field_and_only_the_last_compactions_copies(
        self, whole_run: _WholeRun, capsys: pytest.CaptureFixture[str],
    ) -> None:
        over_content = _cut_copy(_over())
        over_utf16_units = CUT_LENGTH + over_content.count(ASTRAL_CHARACTER)
        over_utf8_bytes = len(over_content.encode("utf-8"))
        escaped_prefix = PREFIX.replace("\n", "\\n")
        whole_run.stub_launch(
            transcript_records=_two_compaction_transcript(over_content),
            result_records=lambda turn_uuids: [
                {"type": "result", "subtype": "success", "total_cost_usd": 0.25, "user_message_uuid": turn_uuids[0]},
                {
                    "type": "result", "subtype": "error_during_execution", "total_cost_usd": 0.5,
                    "user_message_uuids": [turn_uuids[1], "unsent-uuid"],
                },
            ],
        )

        assert whole_run.run_main(budget_cap_usd="2.5", timeout_s="321") == 0

        out = capsys.readouterr().out
        turn_uuids = whole_run.seen["turn_uuids"]
        assert whole_run.seen["launches_before_signal_routing"] == []
        assert whole_run.seen["version_timeout"] > 0
        assert whole_run.seen["turns"] == [f"/over {TURN_ARGUMENT}", f"/at-cap {TURN_ARGUMENT}", "/compact"]
        assert whole_run.seen["skill_files"] == [".claude/skills/at-cap/SKILL.md", ".claude/skills/over/SKILL.md"]
        assert whole_run.seen["timeout_s"] == 321
        assert whole_run.seen["cmd"][-2:] == ["--max-budget-usd", "2.5"]
        assert whole_run.seen["flush_wait"] == (
            whole_run.config_dir / "projects", whole_run.session_id,
            {"timed_out": False, "requires_subagent_sidecar": False},
        )
        for printed in (
            f"session_id: {whole_run.session_id}", f"claude_version: {CLAUDE_VERSION}", f"model: {STREAM_MODEL}",
            "exit_status: 0", "timed_out: False", "wall_time_s: ",
            "the Agent SDK cost-tracking doc says total_cost_usd is cumulative for the session, so the last one is"
            " the run's cost; whether it covers the /compact turn is unverified):",
            f"  turn 1: {turn_uuids[0]}\n  turn 2: {turn_uuids[1]}\n  turn 3: {turn_uuids[2]}\n",
            f"session_store: {whole_run.store_dir}", "copy at-cap: ", "holds_whole_body=True",
            '  tail: "\\n\\nARGUMENTS: Reply with only the word OK."\n',
            "compactions=2 with_attachment=2 reattached=3 truncated=1", "scan_gaps: none",
        ):
            assert printed in out
        assert (
            f"copy over: code_points=20000 utf16_units={over_utf16_units} utf8_bytes={over_utf8_bytes}\n"
            "  ends_in_marker=True holds_frontmatter=False holds_whole_body=False\n"
            f'  prefix ({len(PREFIX)} code points): "{escaped_prefix}"\n'
            "  tail: none\n"
        ) in out
        assert out.index(f"subtype=success total_cost_usd=0.25 answers: {turn_uuids[0]} (turn 1)") < out.index(
            f"subtype=error_during_execution total_cost_usd=0.5 answers: {turn_uuids[1]} (turn 2),"
            " unsent-uuid (turn none)"
        )
        assert "decoy" not in out

        report = whole_run.report()
        assert report["session_id"] == whole_run.session_id
        assert (report["claude_version"], report["model"]) == (CLAUDE_VERSION, STREAM_MODEL)
        assert (report["exit_status"], report["timed_out"], report["stderr_tail"]) == (0, False, "")
        assert isinstance(report["wall_time_s"], float)
        assert report["turn_uuids"] == turn_uuids
        assert report["results"] == [
            {
                "subtype": "success", "total_cost_usd": 0.25, "user_message_uuids": [turn_uuids[0]],
                "turn_numbers": [1],
            },
            {
                "subtype": "error_during_execution", "total_cost_usd": 0.5,
                "user_message_uuids": [turn_uuids[1], "unsent-uuid"], "turn_numbers": [2, None],
            },
        ]
        assert report["session_store"] == str(whole_run.store_dir)
        assert [copy["name"] for copy in report["copies"]] == ["over", "at-cap"]
        assert report["copies"][0] == {
            "name": "over", "code_points": CUT_LENGTH, "utf16_units": over_utf16_units, "utf8_bytes": over_utf8_bytes,
            "ends_in_marker": True, "holds_frontmatter": False, "holds_whole_body": False,
            "prefix": escaped_prefix, "prefix_code_points": len(PREFIX), "tail": None,
        }
        assert report["copies"][1]["holds_whole_body"] is True
        assert report["counter"] == {
            "compactions": 2, "compactions_with_attachment": 2, "reattached": 3, "truncated": 1, "scan_gaps": {},
        }
        assert whole_run.store_dir.is_dir(), "the eval never deletes the session store"
        assert not whole_run.seen["cwd"].exists(), "the temp project is removed"

    def test_a_timed_out_run_reads_as_timed_out_and_its_last_cost_as_a_lower_bound(
        self, whole_run: _WholeRun, capsys: pytest.CaptureFixture[str],
    ) -> None:
        whole_run.stub_launch(transcript_records=_two_compaction_transcript(_cut_copy(_over())), timed_out=True)

        assert whole_run.run_main() == 0

        out = capsys.readouterr().out
        assert "timed_out: True" in out
        assert "so the last one is a lower bound on the run's cost;" in out
        assert whole_run.report()["timed_out"] is True
        assert whole_run.seen["flush_wait"][2] == {"timed_out": True, "requires_subagent_sidecar": False}

    def test_a_boundary_with_no_attachment_reports_no_copies_and_a_zero_counter(
        self, whole_run: _WholeRun, capsys: pytest.CaptureFixture[str],
    ) -> None:
        whole_run.stub_launch(transcript_records=[boundary()])

        assert whole_run.run_main() == 0

        out = capsys.readouterr().out
        assert "--- copies after the last compaction boundary ---\nnone\n" in out
        assert "compactions=1 with_attachment=0 reattached=0 truncated=0" in out
        report = whole_run.report()
        assert report["copies"] == []
        assert (report["counter"]["reattached"], report["counter"]["truncated"]) == (0, 0)

    def test_a_copy_under_an_unknown_name_prints_and_writes_its_body_fields_as_not_compared(
        self, whole_run: _WholeRun, capsys: pytest.CaptureFixture[str],
    ) -> None:
        whole_run.stub_launch(transcript_records=[boundary(), attachment(skill_entry("other", "plain body"))])

        assert whole_run.run_main() == 0

        assert (
            "copy other: code_points=10 utf16_units=10 utf8_bytes=10\n"
            "  ends_in_marker=False holds_frontmatter=not compared holds_whole_body=not compared\n"
            "  prefix: not compared\n"
            "  tail: not compared\n"
        ) in capsys.readouterr().out
        copy = whole_run.report()["copies"][0]
        assert (copy["ends_in_marker"], copy["holds_frontmatter"], copy["holds_whole_body"]) == (False, None, None)
        assert (copy["prefix"], copy["prefix_code_points"], copy["tail"]) == (None, None, None)

    def test_a_long_unmarked_copy_ending_in_a_lone_high_surrogate_shows_its_three_lengths_and_a_scan_gap(
        self, whole_run: _WholeRun, capsys: pytest.CaptureFixture[str],
    ) -> None:
        over = _over()
        content = PREFIX + _body_text(over) + "\ud83d"
        whole_run.stub_launch(transcript_records=[boundary(), attachment(skill_entry("over", content))])
        code_points = len(content)
        utf16_units = code_points + content.count(ASTRAL_CHARACTER)
        utf8_bytes = len(content[:-1].encode("utf-8")) + 3  # surrogatepass writes a lone surrogate as three bytes

        assert whole_run.run_main() == 0

        out = capsys.readouterr().out
        assert f"code_points={code_points} utf16_units={utf16_units} utf8_bytes={utf8_bytes}" in out
        assert "scan_gaps: unmarked-long-copy=1\n" in out
        report = whole_run.report()
        copy = report["copies"][0]
        assert (copy["code_points"], copy["utf16_units"], copy["utf8_bytes"]) == (code_points, utf16_units, utf8_bytes)
        assert copy["tail"] == "\\n\\ud83d"
        assert report["counter"]["scan_gaps"] == {"unmarked-long-copy": 1}

    def test_a_raise_in_analysis_still_prints_the_session_id_and_run_fields_and_removes_the_project(
        self, whole_run: _WholeRun, capsys: pytest.CaptureFixture[str],
    ) -> None:
        whole_run.stub_launch(transcript_records=_two_compaction_transcript(_cut_copy(_over())))

        def failing_analysis(*_args: object) -> None:
            raise RuntimeError("synthetic analysis failure")

        whole_run.monkeypatch.setattr(msr, "analyse_transcript", failing_analysis)

        with pytest.raises(RuntimeError, match="synthetic analysis failure"):
            whole_run.run_main()

        out = capsys.readouterr().out
        assert f"session_id: {whole_run.session_id}" in out
        assert f"claude_version: {CLAUDE_VERSION}" in out
        assert "exit_status: 0" in out
        assert out.count("session_store: ") == 1
        assert f"session_store: {whole_run.store_dir}" in out
        assert not whole_run.seen["cwd"].exists()
        assert not whole_run.json_path.exists(), "--json is written only after analysis"

    @pytest.mark.parametrize("writes_transcript", [True, False], ids=["transcript-on-disk", "no-transcript"])
    def test_an_interrupt_during_launch_prints_the_store_and_removes_the_project(
        self, whole_run: _WholeRun, capsys: pytest.CaptureFixture[str], writes_transcript: bool,
    ) -> None:
        whole_run.stub_launch(
            transcript_records=[boundary()] if writes_transcript else None, raise_after_transcript=KeyboardInterrupt(),
        )

        with pytest.raises(KeyboardInterrupt):
            whole_run.run_main()

        out = capsys.readouterr().out
        assert f"session_id: {whole_run.session_id}" in out
        expected_store = str(whole_run.store_dir) if writes_transcript else "none found"
        assert out.endswith(f"session_store: {expected_store}\n")
        assert not whole_run.seen["cwd"].exists()
        assert not whole_run.json_path.exists()

    def test_a_raise_in_the_flush_wait_prints_the_run_fields_and_the_store_from_one_lookup(
        self, whole_run: _WholeRun, capsys: pytest.CaptureFixture[str],
    ) -> None:
        whole_run.stub_launch(transcript_records=[boundary()])

        def interrupted_flush_wait(*_args: object, **_kwargs: object) -> None:
            raise KeyboardInterrupt

        whole_run.monkeypatch.setattr(bench_runner, "wait_for_session_flush", interrupted_flush_wait)

        with pytest.raises(KeyboardInterrupt):
            whole_run.run_main()

        out = capsys.readouterr().out
        assert "exit_status: 0" in out
        assert out.count("results in stream order") == 1
        assert out.endswith(f"session_store: {whole_run.store_dir}\n")

    def test_a_non_zero_exit_with_no_init_record_or_transcript_prints_no_model_and_no_store_path(
        self, whole_run: _WholeRun, capsys: pytest.CaptureFixture[str],
    ) -> None:
        whole_run.stub_launch(transcript_records=None, exit_status=1, stderr_tail="synthetic stderr text", model=None)

        assert whole_run.run_main() == 0

        out = capsys.readouterr().out
        assert f"session_id: {whole_run.session_id}" in out
        assert "model: none\n" in out
        assert "exit_status: 1" in out
        assert "synthetic stderr text" in out
        assert "so the last one is a lower bound on the run's cost;" in out
        assert "session_store: none found" in out
        assert "compactions=" not in out
        assert str(whole_run.config_dir) not in out
        report = whole_run.report()
        assert (report["model"], report["exit_status"], report["stderr_tail"]) == (None, 1, "synthetic stderr text")
        assert report["session_store"] is None
        assert (report["copies"], report["counter"]) == ([], None)
        assert not whole_run.seen["cwd"].exists()

    def test_two_runs_launch_under_different_session_ids(self, whole_run: _WholeRun) -> None:
        whole_run.stub_launch(transcript_records=None)

        whole_run.run_main()
        whole_run.run_main()

        assert len(set(whole_run.launched_session_ids)) == 2


class TestLaunch:
    def test_the_wall_time_is_the_clock_difference_across_the_launch(self, whole_run: _WholeRun, tmp_path: Path) -> None:
        whole_run.stub_launch(transcript_records=None)
        turn_lines, turn_uuids = msr.build_turn_lines(["over"])
        clock_readings = iter([100.0, 102.5])

        run = msr._launch(
            tmp_path, session_id="session-under-test", claude_version=CLAUDE_VERSION, budget_cap_usd=1.0,
            timeout_s=60, turn_lines=turn_lines, turn_uuids=turn_uuids,
            clock=lambda: next(clock_readings),
        )

        assert run.wall_time_s == 2.5


class TestChecksBeforeLaunch:
    def test_a_failing_version_probe_raises_after_the_session_id_and_before_launch(
        self, whole_run: _WholeRun, capsys: pytest.CaptureFixture[str],
    ) -> None:
        whole_run.stub_launch(transcript_records=None)
        whole_run.version_exit_status = 1

        with pytest.raises(bench_runner.HarnessInvalidatedError, match="exited 1: synthetic failure"):
            whole_run.run_main()

        assert capsys.readouterr().out.startswith("session_id: ")
        assert whole_run.launched_session_ids == []

    def test_a_relative_config_dir_raises_before_launch(self, whole_run: _WholeRun) -> None:
        whole_run.stub_launch(transcript_records=None)
        whole_run.monkeypatch.setenv("CLAUDE_CONFIG_DIR", "relative/config")

        with pytest.raises(ValueError, match="absolute"):
            whole_run.run_main()

        assert whole_run.launched_session_ids == []

    def test_a_json_path_in_a_missing_directory_is_rejected_before_launch(
        self, whole_run: _WholeRun, tmp_path: Path, capsys: pytest.CaptureFixture[str],
    ) -> None:
        whole_run.stub_launch(transcript_records=None)

        with pytest.raises(SystemExit):
            whole_run.run_main(json_path=tmp_path / "missing" / "report.json")

        assert "is not a writable directory" in capsys.readouterr().err
        assert whole_run.launched_session_ids == []
