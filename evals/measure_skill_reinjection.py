"""LOCAL USE ONLY — never run in CI. Measures where Claude Code cuts a skill it re-attaches after a compaction.

See evals/README.md's "Why local only — never CI" section. A run spends real money under the caps the operator passes.
The `claude -p` child inherits the operator's credentials and environment, except `CLAUDECODE` and the git variables
`environment_without_git_local_vars` removes.

One session invokes two generated skills, `over` and `at-cap`, then `/compact`. The report prints the run's fields,
every skill copy after the transcript's last compaction boundary, and the skill-reinjection counter over the whole
transcript. It prints measurements and no verdict: a person reads them.

The child keeps its built-in tools. Whether a typed skill command still re-attaches under `--tools ""` is unmeasured.

Stream-json facts this module relies on, from the vendor docs as fetched 2026-12-05:
- Each user turn is one newline-terminated JSON line on stdin (https://code.claude.com/docs/en/errors.md) in the shape
  of the Agent SDK's `SDKUserMessage` (https://code.claude.com/docs/en/agent-sdk/typescript.md). The docs give that
  shape as an object, never as a raw CLI line, so the serialized form is an inference.
- Claude Code echoes a `uuid` only when the input line sets one, and a `result` names the input it answers in
  `user_message_uuid` or `user_message_uuids` (typescript.md).
- Messages sent close together can merge into one turn. `"priority": "later"` holds a message until the current turn
  ends and sends it as its own turn (typescript.md, `priority`). Whether that holds for lines queued before the first
  turn starts is unstated.
- Whether the CLI still runs queued `"priority": "later"` turns after stdin reaches end of file, rather than stopping
  there, is unstated. The turns file reaches end of file right after its last line.
- A turn whose content starts with `/<name>` runs that user-invocable skill, or the built-in `/compact`, as a command
  in `-p` mode (https://code.claude.com/docs/en/headless.md, https://code.claude.com/docs/en/agent-sdk/slash-commands.md).
- The `system`/`init` record's `model` field names the model (headless.md; typescript.md, `SDKSystemMessage`).
- Streaming input mode writes one `result` record per turn, and its `total_cost_usd` is cumulative for the session
  (https://code.claude.com/docs/en/agent-sdk/cost-tracking.md).
- https://code.claude.com/docs/en/cli-reference.md documents the CLI flags and says spend can pass the
  `--max-budget-usd` cap.

The session store is never deleted. The report prints its path, and the operator deletes it by hand.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import sys
import tempfile
import time
import uuid
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import measure_subagent_model_resolution as msmr
import run_skill_evals
from review_bench import runner as bench_runner

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "claude" / ".claude" / "scripts"
# The import below carries `noqa: E402`: `transcript_analysis` resolves only after this `sys.path` edit, and pytest's
# `pythonpath` setting does not cover running the eval directly.
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from transcript_analysis import corpus, skill_reinjection  # noqa: E402

OVER_SKILL = "over"
AT_CAP_SKILL = "at-cap"
# Twice the 20,000-character cut observed in Claude Code 2.1.330, so the cut lands inside the body.
OVER_SKILL_CODE_POINTS = 40_000
# 1,000 code points under the 20,000-character cut, counted over the whole file with frontmatter.
# This is the skill length cap under consideration (see `.claude/plans/skill-char-cap.md`), so this copy must survive whole.
# The margin is in code points only. In UTF-8 bytes it is about 54, and it shrinks as the temporary directory path lengthens.
AT_CAP_SKILL_CODE_POINTS = 19_000

TURN_ARGUMENT = "Reply with only the word OK."
COMPACT_COMMAND = "/compact"

# Every body line has this many code points, its newline included.
_BODY_LINE_CODE_POINTS = 50
# Three UTF-8 bytes and one UTF-16 unit, so a cut counted in bytes lands before one counted in UTF-16 units.
_MULTI_BYTE_BMP_CHARACTER = "€"
# Four UTF-8 bytes and two UTF-16 units, so a cut counted in UTF-16 units lands before one counted in code points.
_ASTRAL_CHARACTER = "\U0001d11e"
_ASTRAL_LINE_INTERVAL = 10

# Bounds the prefix and tail text the report prints for each copy.
_EXCERPT_CODE_POINTS = 200


@dataclass(frozen=True)
class GeneratedSkill:
    name: str
    text: str
    body_lines: tuple[str, ...]  # each without its newline

    @property
    def frontmatter_name_line(self) -> str:
        return f"name: {self.name}"


def _frontmatter(name: str, padding: int) -> str:
    description = "Generated sentinel skill for evals/measure_skill_reinjection.py." + "." * padding
    return f"---\nname: {name}\ndescription: {description}\n---\n\n"


def _body_line(index: int) -> str:
    astral_or_ascii = _ASTRAL_CHARACTER if index % _ASTRAL_LINE_INTERVAL == 0 else "-"
    return f"sentinel line {index:05d} {_MULTI_BYTE_BMP_CHARACTER} {astral_or_ascii} ".ljust(
        _BODY_LINE_CODE_POINTS - 1, "."
    )


def build_generated_skill(name: str, total_code_points: int) -> GeneratedSkill:
    """A `SKILL.md` of exactly `total_code_points` code points. The description absorbs the remainder that whole body
    lines leave."""
    line_count, padding = divmod(total_code_points - len(_frontmatter(name, 0)), _BODY_LINE_CODE_POINTS)
    if line_count < 1:
        raise ValueError(f"{total_code_points} code points cannot hold the frontmatter and one body line")
    body_lines = tuple(_body_line(index) for index in range(1, line_count + 1))
    text = _frontmatter(name, padding) + "".join(f"{line}\n" for line in body_lines)
    return GeneratedSkill(name=name, text=text, body_lines=body_lines)


def generated_skills() -> tuple[GeneratedSkill, ...]:
    """In invocation order."""
    return (
        build_generated_skill(OVER_SKILL, OVER_SKILL_CODE_POINTS),
        build_generated_skill(AT_CAP_SKILL, AT_CAP_SKILL_CODE_POINTS),
    )


def write_generated_skills(project_dir: Path, skills: Sequence[GeneratedSkill]) -> None:
    for skill in skills:
        skill_dir = project_dir / ".claude" / "skills" / skill.name
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_bytes(skill.text.encode("utf-8"))


def _user_turn(content: str, turn_uuid: str) -> dict:
    return {
        "type": "user",
        "message": {"role": "user", "content": content},
        "parent_tool_use_id": None,
        "uuid": turn_uuid,
        "priority": "later",
    }


def build_turn_lines(skill_names: Sequence[str]) -> tuple[bytes, list[str]]:
    """One stream-json input line per skill command, then `/compact`, and each line's `uuid` in turn order."""
    contents = [f"/{name} {TURN_ARGUMENT}" for name in skill_names] + [COMPACT_COMMAND]
    turn_uuids = [str(uuid.uuid4()) for _ in contents]
    lines = b"".join(
        json.dumps(_user_turn(content, turn_uuid)).encode("utf-8") + b"\n"
        for content, turn_uuid in zip(contents, turn_uuids, strict=True)
    )
    return lines, turn_uuids


def build_run_command(*, session_id: str, budget_cap_usd: float) -> list[str]:
    return [
        "claude", "-p",
        "--input-format", "stream-json",
        "--output-format", "stream-json",
        "--verbose",
        "--session-id", session_id,
        "--setting-sources", "project",
        "--strict-mcp-config",
        "--max-budget-usd", str(budget_cap_usd),
    ]


# --- The run ---------------------------------------------------------------------------------------------------------

# How far past --timeout-s the script can run before analysis.
MAX_RUN_PAST_TIMEOUT_S = (
    bench_runner._ENVIRONMENT_READ_TIMEOUT_S + msmr._CHILD_EXIT_WAIT_S
    + bench_runner.SESSION_FLUSH_TIMEOUT_S + bench_runner.SESSION_FLUSH_POLL_INTERVAL_S
)


@dataclass(frozen=True)
class ResultRecord:
    """Each value is whatever the stream carried, unchecked."""

    subtype: object
    total_cost_usd: object
    user_message_uuids: tuple[object, ...]


@dataclass
class RunFields:
    session_id: str
    claude_version: str
    model: str | None
    exit_status: int | None
    stderr_tail: str
    timed_out: bool
    turn_uuids: list[str]
    results: list[ResultRecord]
    wall_time_s: float
    session_store: Path | None = None

    @property
    def last_cost_is_the_runs_cost(self) -> bool:
        """A killed or failed run's last turn can end without a `result` record, so the last cost omits its spend."""
        return not self.timed_out and self.exit_status == 0

    def turn_number(self, answered_uuid: object) -> int | None:
        return _turn_number(self.turn_uuids, answered_uuid)


def _turn_number(turn_uuids: Sequence[str], answered_uuid: object) -> int | None:
    return turn_uuids.index(answered_uuid) + 1 if answered_uuid in turn_uuids else None


def _stream_records(lines: Sequence[bytes]) -> list[dict]:
    records: list[dict] = []
    for raw in lines:
        try:
            record = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def stream_model(records: Sequence[dict]) -> str | None:
    for record in records:
        if record.get("type") == "system" and record.get("subtype") == "init":
            model = record.get("model")
            return model if isinstance(model, str) else None
    return None


def _answered_uuids(record: dict) -> tuple[object, ...]:
    candidates: list[object] = []
    if "user_message_uuid" in record:
        candidates.append(record["user_message_uuid"])
    listed = record.get("user_message_uuids")
    if isinstance(listed, list):
        candidates.extend(listed)
    elif listed is not None:
        candidates.append(listed)
    answered: list[object] = []
    for candidate in candidates:
        if candidate not in answered:
            answered.append(candidate)
    return tuple(answered)


def stream_results(records: Sequence[dict]) -> list[ResultRecord]:
    return [
        ResultRecord(
            subtype=record.get("subtype"), total_cost_usd=record.get("total_cost_usd"),
            user_message_uuids=_answered_uuids(record),
        )
        for record in records if record.get("type") == "result"
    ]


def read_claude_version() -> str:
    return bench_runner._read_environment_field(["claude", "--version"], field="claude_version")


def _launch(
    project_dir: Path, *, session_id: str, claude_version: str, budget_cap_usd: float, timeout_s: int,
    turn_lines: bytes, turn_uuids: list[str], clock: Callable[[], float] = time.monotonic,
) -> RunFields:
    outcome = msmr.LaunchOutcome()
    cmd = build_run_command(session_id=session_id, budget_cap_usd=budget_cap_usd)
    # tempfile.TemporaryFile creates its file with mode 0600 and no name on disk.
    with tempfile.TemporaryFile() as turns_file:
        turns_file.write(turn_lines)
        turns_file.seek(0)
        started = clock()
        lines, timed_out = msmr._run_claude_to_completion(
            cmd, project_dir, timeout_s, outcome=outcome, stdin=turns_file,
        )
        wall_time_s = clock() - started
    stream = _stream_records(lines)
    return RunFields(
        session_id=session_id,
        claude_version=claude_version,
        model=stream_model(stream),
        exit_status=outcome.exit_status,
        stderr_tail=outcome.stderr_tail,
        timed_out=timed_out,
        turn_uuids=turn_uuids,
        results=stream_results(stream),
        wall_time_s=wall_time_s,
    )


# --- Copy analysis ---------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class CopyAnalysis:
    """`prefix` and `tail` are escaped excerpts, None when the body's first or last line is absent.

    Every field from `holds_frontmatter` on is None when no generated skill has the copy's name, so a copy that was
    never compared cannot read as one that lost its body.
    """

    name: str
    lengths: skill_reinjection.CopyLengths
    ends_in_marker: bool
    holds_frontmatter: bool | None
    holds_whole_body: bool | None
    prefix: str | None
    prefix_code_points: int | None
    tail: str | None

    @property
    def body_compared(self) -> bool:
        return self.holds_whole_body is not None


@dataclass(frozen=True)
class CounterSummary:
    """Sums across skill names: `ReinjectionTotals` keys its counts by raw names, which no caller may print."""

    compactions: int
    compactions_with_attachment: int
    reattached: int
    truncated: int
    scan_gaps: dict[str, int]


@dataclass(frozen=True)
class TranscriptAnalysis:
    copies: list[CopyAnalysis]
    counter: CounterSummary


def _escaped(text: str) -> str:
    """Printable ASCII: newlines, non-ASCII and lone surrogates show as escapes."""
    return text.encode("unicode_escape").decode("ascii")


def _escaped_excerpt(text: str) -> str:
    return _escaped(text[:_EXCERPT_CODE_POINTS])


def _holds_lines_in_order(content: str, lines: Sequence[str]) -> bool:
    position = 0
    for line in lines:
        found_at = content.find(line, position)
        if found_at < 0:
            return False
        position = found_at + len(line)
    return True


def analyse_copy(name: str, content: str, skill: GeneratedSkill | None) -> CopyAnalysis:
    lengths = skill_reinjection.copy_lengths(content)
    ends_in_marker = skill_reinjection.copy_is_truncated(content)
    if skill is None:
        return CopyAnalysis(
            name=name, lengths=lengths, ends_in_marker=ends_in_marker, holds_frontmatter=None,
            holds_whole_body=None, prefix=None, prefix_code_points=None, tail=None,
        )
    first_line_at = content.find(skill.body_lines[0])
    last_line_at = content.rfind(skill.body_lines[-1])
    prefix = content[:first_line_at] if first_line_at >= 0 else None
    tail = content[last_line_at + len(skill.body_lines[-1]):] if last_line_at >= 0 else None
    return CopyAnalysis(
        name=name,
        lengths=lengths,
        ends_in_marker=ends_in_marker,
        holds_frontmatter=skill.frontmatter_name_line in content.splitlines(),
        holds_whole_body=_holds_lines_in_order(content, skill.body_lines),
        prefix=_escaped_excerpt(prefix) if prefix is not None else None,
        prefix_code_points=len(prefix) if prefix is not None else None,
        tail=_escaped_excerpt(tail) if tail is not None else None,
    )


def _skill_copies(attachment: object) -> Iterator[tuple[str, str]]:
    """Skips a malformed entry. The counter reports it as a scan gap only in the first `invoked_skills` attachment after a
    boundary. It records each later one as `unpaired-attachment` and does not read its entries."""
    if not isinstance(attachment, dict) or attachment.get("type") != skill_reinjection._INVOKED_SKILLS_ATTACHMENT_TYPE:
        return
    skills = attachment.get("skills")
    if not isinstance(skills, list):
        return
    for entry in skills:
        if isinstance(entry, dict) and isinstance(entry.get("name"), str) and isinstance(entry.get("content"), str):
            yield entry["name"], entry["content"]


def copies_after_last_boundary(records: Sequence[object]) -> list[tuple[str, str]]:
    """(name, content) for each skill copy on the main thread after the last `compact_boundary`."""
    copies: list[tuple[str, str]] | None = None
    for record in records:
        if not isinstance(record, dict) or record.get("isSidechain"):
            continue
        if record.get("type") == "system" and record.get("subtype") == "compact_boundary":
            copies = []
        elif copies is not None and record.get("type") == "attachment":
            copies.extend(_skill_copies(record.get("attachment")))
    return copies or []


def count_reinjection(records: Sequence[object]) -> CounterSummary:
    totals = skill_reinjection.ReinjectionTotals()
    skill_reinjection.count_session(records, set(), totals)
    return CounterSummary(
        compactions=totals.compactions,
        compactions_with_attachment=totals.compactions_with_attachment,
        reattached=sum(totals.reattached.values()),
        truncated=sum(totals.truncated.values()),
        scan_gaps=dict(sorted(totals.scan_gaps.items())),
    )


def analyse_transcript(transcript: Path, skills: Sequence[GeneratedSkill]) -> TranscriptAnalysis:
    records = corpus._parse_jsonl_records(transcript)
    if records is None:
        raise OSError(f"cannot read the transcript at {transcript}")
    skills_by_name = {skill.name: skill for skill in skills}
    copies = [
        analyse_copy(name, content, skills_by_name.get(name))
        for name, content in copies_after_last_boundary(records)
    ]
    return TranscriptAnalysis(copies=copies, counter=count_reinjection(records))


# --- Report ----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class MeasurementReport:
    run: RunFields
    analysis: TranscriptAnalysis | None  # None when no transcript was found


def print_run_fields(run: RunFields) -> None:
    print("--- run ---")
    print(f"claude_version: {run.claude_version}")
    print(f"model: {run.model if run.model is not None else 'none'}")
    print(f"exit_status: {run.exit_status}")
    print(f"timed_out: {run.timed_out}")
    print(f"wall_time_s: {run.wall_time_s:.1f}")
    _print_turns_and_results(run.turn_uuids, run.results, last_cost_is_the_runs_cost=run.last_cost_is_the_runs_cost)
    print("stderr_tail:")
    print(run.stderr_tail if run.stderr_tail else "  (empty)", flush=True)


def _print_turns_and_results(
    turn_uuids: Sequence[str], results: Sequence[ResultRecord], *, last_cost_is_the_runs_cost: bool,
) -> None:
    print("turn uuids in input order:")
    for turn_number, turn_uuid in enumerate(turn_uuids, 1):
        print(f"  turn {turn_number}: {turn_uuid}")
    last_cost = "the run's cost" if last_cost_is_the_runs_cost else "a lower bound on the run's cost"
    print(
        "results in stream order (the Agent SDK cost-tracking doc says total_cost_usd is cumulative for the session,"
        f" so the last one is {last_cost}; whether it covers the /compact turn is unverified):"
    )
    if not results:
        print("  none")
    for result in results:
        answered = ", ".join(
            f"{answered_uuid} (turn {_turn_number(turn_uuids, answered_uuid) or 'none'})"
            for answered_uuid in result.user_message_uuids
        )
        print(f"  subtype={result.subtype} total_cost_usd={result.total_cost_usd} answers: {answered or 'none'}")


def print_after_raise(projects_root: Path, session_id: str, run: RunFields | None) -> None:
    """Prints the session store unless the run's normal output already showed it."""
    if run is None or run.session_store is None:
        # A single lookup: the flush wait is skipped so an interrupt is not held up.
        _print_session_store(bench_runner.session_store_dir_for(projects_root, session_id))


def _print_session_store(session_store: Path | None) -> None:
    print(f"session_store: {session_store if session_store is not None else 'none found'}", flush=True)


_NOT_COMPARED = "not compared"


def _format_excerpt(excerpt: str | None) -> str:
    return f'"{excerpt}"' if excerpt is not None else "none"


def print_analysis(analysis: TranscriptAnalysis) -> None:
    print("--- copies after the last compaction boundary ---")
    if not analysis.copies:
        print("none")
    for copy in analysis.copies:
        print(
            f"copy {_escaped(copy.name)}: code_points={copy.lengths.code_points}"
            f" utf16_units={copy.lengths.utf16_units} utf8_bytes={copy.lengths.utf8_bytes}"
        )
        if not copy.body_compared:
            print(
                f"  ends_in_marker={copy.ends_in_marker} holds_frontmatter={_NOT_COMPARED}"
                f" holds_whole_body={_NOT_COMPARED}"
            )
            print(f"  prefix: {_NOT_COMPARED}")
            print(f"  tail: {_NOT_COMPARED}")
            continue
        print(
            f"  ends_in_marker={copy.ends_in_marker} holds_frontmatter={copy.holds_frontmatter}"
            f" holds_whole_body={copy.holds_whole_body}"
        )
        prefix_length = f" ({copy.prefix_code_points} code points)" if copy.prefix_code_points is not None else ""
        print(f"  prefix{prefix_length}: {_format_excerpt(copy.prefix)}")
        print(f"  tail: {_format_excerpt(copy.tail)}")
    counter = analysis.counter
    print("--- skill-reinjection counter over the whole transcript ---")
    print(
        f"compactions={counter.compactions} with_attachment={counter.compactions_with_attachment}"
        f" reattached={counter.reattached} truncated={counter.truncated}"
    )
    gaps = " ".join(f"{kind}={count}" for kind, count in counter.scan_gaps.items())
    print(f"scan_gaps: {gaps or 'none'}", flush=True)


def report_to_dict(report: MeasurementReport) -> dict:
    run = report.run
    report_dict: dict = {
        "session_id": run.session_id,
        "claude_version": run.claude_version,
        "model": run.model,
        "exit_status": run.exit_status,
        "stderr_tail": run.stderr_tail,
        "timed_out": run.timed_out,
        "turn_uuids": run.turn_uuids,
        "results": [
            {
                "subtype": result.subtype,
                "total_cost_usd": result.total_cost_usd,
                "user_message_uuids": list(result.user_message_uuids),
                "turn_numbers": [run.turn_number(answered_uuid) for answered_uuid in result.user_message_uuids],
            }
            for result in run.results
        ],
        "wall_time_s": run.wall_time_s,
        "session_store": str(run.session_store) if run.session_store is not None else None,
        "copies": [],
        "counter": None,
    }
    if report.analysis is not None:
        report_dict["copies"] = [
            {
                "name": copy.name,
                "code_points": copy.lengths.code_points,
                "utf16_units": copy.lengths.utf16_units,
                "utf8_bytes": copy.lengths.utf8_bytes,
                "ends_in_marker": copy.ends_in_marker,
                "holds_frontmatter": copy.holds_frontmatter,
                "holds_whole_body": copy.holds_whole_body,
                "prefix": copy.prefix,
                "prefix_code_points": copy.prefix_code_points,
                "tail": copy.tail,
            }
            for copy in report.analysis.copies
        ]
        counter = report.analysis.counter
        report_dict["counter"] = {
            "compactions": counter.compactions,
            "compactions_with_attachment": counter.compactions_with_attachment,
            "reattached": counter.reattached,
            "truncated": counter.truncated,
            "scan_gaps": counter.scan_gaps,
        }
    return report_dict


def run_measurement(*, budget_cap_usd: float, timeout_s: int) -> MeasurementReport:
    """Prints the session ID before launch and the run fields before any analysis, so an interrupt or a raise in
    analysis still leaves them on stdout. A raise after launch also prints the session store, unless the run's own
    output already showed it."""
    session_id = str(uuid.uuid4())
    print(f"session_id: {session_id}", flush=True)
    claude_version = read_claude_version()
    projects_root = run_skill_evals.config_dir() / "projects"
    skills = generated_skills()
    turn_lines, turn_uuids = build_turn_lines([skill.name for skill in skills])
    project_dir = msmr._resolved_temp_project_dir("skill-reinjection-")
    try:
        write_generated_skills(project_dir, skills)
        run: RunFields | None = None
        try:
            run = _launch(
                project_dir, session_id=session_id, claude_version=claude_version, budget_cap_usd=budget_cap_usd,
                timeout_s=timeout_s, turn_lines=turn_lines, turn_uuids=turn_uuids,
            )
            print_run_fields(run)
            transcript = bench_runner.wait_for_session_flush(
                projects_root, session_id, timed_out=run.timed_out, requires_subagent_sidecar=False,
            )
            if transcript is None:
                _print_session_store(None)
                return MeasurementReport(run=run, analysis=None)
            run.session_store = transcript.parent
            _print_session_store(run.session_store)
            analysis = analyse_transcript(transcript, skills)
            print_analysis(analysis)
            return MeasurementReport(run=run, analysis=analysis)
        except BaseException:
            print_after_raise(projects_root, session_id, run)
            raise
    finally:
        shutil.rmtree(project_dir, ignore_errors=True)


# --- CLI -------------------------------------------------------------------------------------------------------------


def _positive_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError(f"must be a finite number above 0, got {text}")
    return value


def _positive_int(text: str) -> int:
    value = int(text)
    if value <= 0:
        raise argparse.ArgumentTypeError(f"must be above 0, got {text}")
    return value


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Measure where Claude Code cuts a skill it re-attaches after a compaction. Launches one paid"
            " `claude -p` session (local only, never CI)."
        )
    )
    parser.add_argument(
        "--budget-cap-usd", type=_positive_float, required=True,
        help="The session's --max-budget-usd cap, which spend can pass",
    )
    parser.add_argument(
        "--timeout-s", type=_positive_int, required=True,
        help=(
            "Wall-clock timeout for the claude session, in seconds. The script can run up to"
            f" {MAX_RUN_PAST_TIMEOUT_S:g} s longer, plus the analysis: the version probe before launch, the child's"
            " exit wait and the transcript flush wait"
        ),
    )
    parser.add_argument("--json", dest="json_out", metavar="PATH", help="Write the report as JSON to PATH after analysis")
    return parser


def main() -> int:
    msmr.route_termination_signals_to_keyboard_interrupt()
    parser = build_arg_parser()
    args = parser.parse_args()
    if args.json_out:
        json_dir = Path(args.json_out).parent
        if not (json_dir.is_dir() and os.access(json_dir, os.W_OK)):
            parser.error(f"--json: {json_dir} is not a writable directory")
    report = run_measurement(budget_cap_usd=args.budget_cap_usd, timeout_s=args.timeout_s)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report_to_dict(report), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
