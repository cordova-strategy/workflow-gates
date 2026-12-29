"""The transcript-analysis SKILL.md keeps `correction-candidates` routed to its runbook and fenced.

The runbook's own gate sentences are pinned too, because the SKILL.md bullet defers to them. So are the
`/correction-labels` folder notice and the runs of the runbook's `find` line and cross-check command.
"""

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import REPO_ROOT, SCRIPTS_DIR, SKILLS_DIR

from ._correction_candidates_helpers import ask_record, question_spec, run_main, stub_git_check, written_lines
from .conftest import _two_declared_roots

SKILL_TEXT = (SKILLS_DIR / "transcript-analysis" / "SKILL.md").read_text()
RUNBOOK_TEXT = (REPO_ROOT / "docs" / "transcript-analysis-corrections.md").read_text()
LABELS_TEXT = (SKILLS_DIR / "correction-labels" / "SKILL.md").read_text()
SKILL_LINES = SKILL_TEXT.splitlines()
RUNBOOK_LINES = RUNBOOK_TEXT.splitlines()
LABELS_LINES = LABELS_TEXT.splitlines()

ROUTING_ROW = (
    "| Which replies corrected an agent, or which questions could I not answer? (yields a raw file, not an answer)"
    " | `correction-candidates`, only per the Caveats bullet's runbook |"
)
LABELS_ROUTING_ROW = (
    "| What did I do in reply to agents, and which replies point at a problem in an agent's message?"
    " | `/correction-labels`, over the files `correction-candidates` wrote |"
)
CAVEAT_LINES = [
    "- `correction-candidates` writes raw text to a file and classifies nothing."
    ' Run it only by following every step of `docs/transcript-analysis-corrections.md` § "Running on each machine" in order.'
    " A general go-ahead waives none.",
    "  - Never put the file's contents, or those of a hidden `.correction-candidates-*` temp file,"
    " in a session by Read, Grep, Bash or script beyond the runbook's own checks and `/correction-labels`'s steps."
    " An unarmed guard is no permission; a denial is final.",
    "  - Keep everything the runbook's step 6 reports in the session, the header included:"
    " never put any of it in a commit, PR, issue, comment or handoff file.",
]

REUSE_LINE = (
    "   - When the engineer named no other folder, first run"
    " `find \"$HOME\" -maxdepth 1 -name correction-candidates -type d -perm 700`."
    " If it prints that folder's path, use the folder and skip the question, because step 3's confirmation covers it."
)
QUESTION_LINE_START = "   - Otherwise, before the `mkdir`, ask the engineer for the output folder, then end the turn."
QUESTION_GATE_LINE_START = "   - Once the question was asked, step 2 runs nothing further until"
FOLDER_NOTICE_LINES = [
    "   - When step 2 reused the folder, the same message also says all of this:",
    "     - the folder's path, its mode, and every entry in this run's latest `ls -la` of it;",
    "     - that this run neither asked nor checked whether a cloud-sync client, a local or cloud backup agent or a dotfile"
    " manager tracks, syncs or backs up the folder, and that the default folder qualifies only when none of them tracks,"
    " syncs or backs up `$HOME`;",
    "     - that confirming the families also accepts the folder.",
    "   - Any reply about a reused folder that does not accept it is a stop, and the session goes back to step 2's question:"
    " an objection, a report that something tracks, syncs or backs up the folder, or a reply that the engineer does not know.",
]
LABELS_FOLDER_LINE = (
    "- The folder must lie outside any git work tree. Nothing may track, sync or back it up either."
    " Do not ask the engineer about that."
    " The folder notice names each folder that holds the files, and says that this run neither asked nor checked whether"
    " a cloud-sync client, a local or cloud backup agent or a dotfile manager tracks, syncs or backs up that folder,"
    " or `$HOME` when the folder is inside it."
)
LABELS_GO_AHEAD_LINES = [
    "- When plan lists a batch, show the totals line and Step 0's folder notice in one message,"
    " which also says that the go-ahead accepts each folder the notice names."
    " Wait for a later engineer message that gives the go-ahead."
    " The batch count sets the spend, and the main context grows by one return per batch.",
    "  - A reply that objects to a folder, reports that something tracks, syncs or backs it up,"
    " or says that the engineer does not know is not a go-ahead, even when it also says to go ahead."
    " It is a stop: dispatch nothing. The run starts again at Step 0 once the engineer names the files in a folder they accept.",
]
LABELS_DELETION_SENTENCE = (
    "Give Step 0's folder notice with that list,"
    " and say that deleting a file does not recall a copy one of those tools already took."
)

TERMINAL_ROUTE_LINE = (
    "  - The session hands over the step-3 previews first. Once the engineer pastes their output,"
    " the session itself runs step 3's check, then runs the families confirmation, then hands over the step-4 commands."
)
CHECK_OPENING_LINE = (
    "   - After every preview, and before anything is asked, run step 3's check,"
    " which is the command below with that preview's glob."
    " This covers a preview that ended in the zero-session warning, and one repeated with another glob or another root list."
)
COUNT_MISMATCH_SENTENCE = "The number of totals must equal the header's root count, and a mismatch is a stop."
STOP_RULE_LINES = [
    "   - A non-zero exit from this command is a stop, before anything is asked or extracted,"
    " because the extractor skips, with no message, an entry it cannot read.",
    "     - Report the stderr in the session only. It names a raw path,"
    " so never put it in a commit, PR, issue, comment or handoff file.",
    "     - Never offer deleting a transcript or a folder that holds one, or removing a declared root, as a way past the stop.",
    "     - Once a later engineer message says that the cause is fixed or gone, step 3 starts over for each glob in use.",
]
RERUN_LINE = (
    "   - After the file check, run step 3's check again with each extracted file's glob, typed unchanged."
    " Step 3's root-count rule, and the stderr and no-deletion rules under its stop, hold for every stop of this run too."
    " A stop on an entry ends only on the engineer's word, as in step 3."
)
CHANGED_ENTRY_LINE = (
    "   - If the command now stops on an entry it cannot read, that entry changed or appeared after step 3's check,"
    " so the extraction may have skipped it. The engineer deletes every file this run extracted,"
    " and step 3 starts over under the same file names, which a preview refuses while an old file remains."
)

ASK_LITERAL = '"name":"AskUserQuestion"'
SCRIPTS_ARGUMENT = '"$HOME/.claude/scripts"'
PLANTED_MESSAGE = "planted argparse module ran"
MATCHING_PROJECT = "-home-example-src-workflow-gates"
SECOND_MATCHING_PROJECT = "-home-example-src-workflow-gates-two"
ENVIRONMENT_VARIABLES_THE_ROOT_LIST_READS = ("CLAUDE_CONFIG_DIR", "TRANSCRIPT_CONFIG_DIRS_FILE")


def _assert_adjacent_run(lines: list[str], expected: list[str]) -> None:
    """Compare a slice of `lines`, because a joined substring still passes after text is added to the last line."""
    start = lines.index(expected[0])
    assert lines[start : start + len(expected)] == expected


def _runbook_command(key: str) -> str:
    """The one runbook command that holds `key`.

    Matches spans and fence lines only, because a whole prose line would hold the key a second time.
    """
    candidates: list[str] = []
    in_fence = False
    for line in RUNBOOK_LINES:
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        elif in_fence:
            candidates.append(line.strip())
        else:
            candidates.extend(re.findall(r"`([^`]+)`", line))
    matches = [candidate for candidate in candidates if key in candidate]
    assert len(matches) == 1, f"the runbook holds {len(matches)} commands with {key!r}, not one"
    return matches[0]


def _run_runbook_command(command: str, *, cwd: Path, **environment: str) -> subprocess.CompletedProcess:
    """Run `command` in bash with PATH and `environment` only, so an inherited PYTHONSAFEPATH cannot hide a dropped `-I`."""
    return subprocess.run(
        ["bash", "-c", command],
        cwd=cwd,
        env={"PATH": os.environ["PATH"], **environment},
        capture_output=True,
        text=True,
        timeout=30,
    )


def _write_session_with_one_ask(path: Path) -> None:
    """Compact JSON, because the literal the command counts has no space after its colon."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ask_record([question_spec("Which one?")]), separators=(",", ":")) + "\n")
    assert path.read_bytes().count(ASK_LITERAL.encode()) == 1


def _build_cross_check_corpus(tmp_path: Path, monkeypatch) -> Path:
    """Two roots whose active one has no `projects` folder, plus a declared line naming a missing path.

    The missing path makes the `declared root 2 unreadable` stderr line. Returns the declared root's `projects` folder.
    """
    active_projects, declared_projects = _two_declared_roots(tmp_path, monkeypatch)
    active_projects.rmdir()
    roots_file = Path(os.environ["TRANSCRIPT_CONFIG_DIRS_FILE"])
    roots_file.write_text(roots_file.read_text() + f"{tmp_path / 'no-such-account'}\n")
    for project in (MATCHING_PROJECT, SECOND_MATCHING_PROJECT):
        _write_session_with_one_ask(declared_projects / project / "sess.jsonl")
    # Each decoy holds the literal where the command must not count it.
    _write_session_with_one_ask(declared_projects / "-home-example-src-other" / "sess.jsonl")
    _write_session_with_one_ask(declared_projects / MATCHING_PROJECT / "notes.txt")
    _write_session_with_one_ask(declared_projects / f"{MATCHING_PROJECT}-file")
    _write_session_with_one_ask(declared_projects / MATCHING_PROJECT / "sess" / "subagents" / "agent.jsonl")
    return declared_projects


def _run_cross_check(tmp_path: Path, *, keep_isolation_flag: bool = True) -> subprocess.CompletedProcess:
    """Run the runbook's cross-check from a folder holding a planted `argparse.py`, which only a dropped `-I` imports."""
    command = _runbook_command("scope.resolve_scan_roots(")
    assert command.startswith("python3 ") and SCRIPTS_ARGUMENT in command
    command = command.replace("python3", shlex.quote(sys.executable), 1)
    command = command.replace(SCRIPTS_ARGUMENT, shlex.quote(str(SCRIPTS_DIR)))
    if not keep_isolation_flag:
        command = command.replace(" -I ", " ", 1)
    plant_dir = tmp_path / "plant"
    plant_dir.mkdir(exist_ok=True)
    (plant_dir / "argparse.py").write_text(f"raise SystemExit({PLANTED_MESSAGE!r})\n")
    root_list_environment = {name: os.environ[name] for name in ENVIRONMENT_VARIABLES_THE_ROOT_LIST_READS}
    return _run_runbook_command(command, cwd=plant_dir, HOME=str(tmp_path), **root_list_environment)


def _restore_modes(declared_projects: Path) -> None:
    declared_projects.chmod(0o755)
    (declared_projects / MATCHING_PROJECT).chmod(0o755)
    (declared_projects / MATCHING_PROJECT / "sess.jsonl").chmod(0o644)


def test_routing_row_is_the_exact_table_row():
    assert ROUTING_ROW in SKILL_LINES


def test_labels_routing_row_is_the_exact_table_row_after_the_candidates_row():
    assert SKILL_LINES.index(LABELS_ROUTING_ROW) == SKILL_LINES.index(ROUTING_ROW) + 1


def test_caveat_bullet_and_its_two_sub_bullets_are_exact_and_adjacent():
    start = SKILL_LINES.index(CAVEAT_LINES[0])
    assert SKILL_LINES[start : start + len(CAVEAT_LINES)] == CAVEAT_LINES


def test_runbook_step_6_keeps_its_reports_in_session():
    assert (
        "6. Report each path, header, families line, counts line, file-check line and cross-check sum, in session only."
        " Never put them in a commit, PR, issue, comment, or handoff file."
    ) in RUNBOOK_TEXT


def test_runbook_keeps_the_folder_exclusion_and_confirmation_gates():
    assert "Silence and any other reply, such as a bare \"yes\", are not a path" in RUNBOOK_TEXT
    assert (
        "Show each header, any `declared root` or `scanning root` lines, and each families line verbatim."
    ) in RUNBOOK_TEXT
    assert (
        "only after a later engineer message confirms every family in each families line. Silence is not confirmation."
    ) in RUNBOOK_TEXT
    assert "On a family the engineer does not confirm, stop." in RUNBOOK_TEXT


def test_reused_folder_is_put_to_the_engineer_in_step_3_and_in_the_labels_go_ahead():
    reuse_start = RUNBOOK_LINES.index(REUSE_LINE)
    assert RUNBOOK_LINES[reuse_start + 1].startswith(QUESTION_LINE_START)
    assert RUNBOOK_LINES[reuse_start + 2].startswith(QUESTION_GATE_LINE_START)
    _assert_adjacent_run(RUNBOOK_LINES, FOLDER_NOTICE_LINES)
    assert LABELS_FOLDER_LINE in LABELS_LINES
    _assert_adjacent_run(LABELS_LINES, LABELS_GO_AHEAD_LINES)
    assert LABELS_DELETION_SENTENCE in LABELS_TEXT


def test_cross_check_runs_after_every_preview_and_again_after_the_extraction_with_the_extractors_roots(
    tmp_path, monkeypatch, capsys,
):
    stub_git_check(monkeypatch)
    _build_cross_check_corpus(tmp_path, monkeypatch)

    check = _run_cross_check(tmp_path)

    assert check.returncode == 0, check.stderr
    assert check.stdout == "[0, 2] 2\n"
    unreadable_lines = check.stderr.splitlines()
    assert len(unreadable_lines) == 1
    assert unreadable_lines[0].endswith("declared root 2 unreadable")
    extracted = tmp_path / "run.jsonl"
    status, _stdout, stderr = run_main(monkeypatch, capsys, "--projects", "*-workflow-gates*", "--out", str(extracted))
    assert status == 0
    assert any("2 roots" in line for line in stderr.splitlines())
    assert written_lines(extracted)[0]["counts"]["ask_user_question_calls"] == 2
    without_flag = _run_cross_check(tmp_path, keep_isolation_flag=False)
    assert without_flag.returncode != 0
    assert PLANTED_MESSAGE in without_flag.stderr
    for line in (TERMINAL_ROUTE_LINE, CHECK_OPENING_LINE, RERUN_LINE, CHANGED_ENTRY_LINE):
        assert line in RUNBOOK_LINES
    assert COUNT_MISMATCH_SENTENCE in RUNBOOK_TEXT
    _assert_adjacent_run(RUNBOOK_LINES, STOP_RULE_LINES)


@pytest.mark.parametrize(
    ("broken_entry", "named_entry", "error_name", "break_entry", "changes_mode"),
    [
        pytest.param("", "", "PermissionError", lambda entry: entry.chmod(0o000), True, id="projects-folder-mode-000"),
        pytest.param(
            MATCHING_PROJECT, MATCHING_PROJECT, "PermissionError", lambda entry: entry.chmod(0o000), True,
            id="matching-project-mode-000",
        ),
        pytest.param(
            MATCHING_PROJECT, f"{MATCHING_PROJECT}/sess.jsonl", "PermissionError", lambda entry: entry.chmod(0o444), True,
            id="matching-project-mode-0444-names-its-transcript",
        ),
        pytest.param(
            f"{MATCHING_PROJECT}/sess.jsonl", f"{MATCHING_PROJECT}/sess.jsonl", "PermissionError",
            lambda entry: entry.chmod(0o000), True, id="transcript-mode-000",
        ),
        pytest.param(
            f"{MATCHING_PROJECT}/stray.jsonl", f"{MATCHING_PROJECT}/stray.jsonl", "IsADirectoryError",
            lambda entry: entry.mkdir(), False, id="folder-named-jsonl",
        ),
        pytest.param(
            f"{MATCHING_PROJECT}/dangling.jsonl", f"{MATCHING_PROJECT}/dangling.jsonl", "FileNotFoundError",
            lambda entry: entry.symlink_to("no-such-target"), False, id="broken-link-named-jsonl",
        ),
    ],
)
def test_cross_check_command_exits_non_zero_naming_an_entry_it_cannot_read(
    tmp_path, monkeypatch, broken_entry, named_entry, error_name, break_entry, changes_mode,
):
    if changes_mode and os.geteuid() == 0:
        pytest.skip("root bypasses file permission bits")
    declared_projects = _build_cross_check_corpus(tmp_path, monkeypatch)
    before_break = _run_cross_check(tmp_path)
    assert (before_break.returncode, before_break.stdout) == (0, "[0, 2] 2\n"), before_break.stderr

    try:
        break_entry(declared_projects / broken_entry)
        after_break = _run_cross_check(tmp_path)
    finally:
        _restore_modes(declared_projects)

    assert after_break.returncode != 0
    last_stderr_line = after_break.stderr.splitlines()[-1]
    assert error_name in last_stderr_line
    assert str(declared_projects / named_entry) in last_stderr_line


@pytest.mark.parametrize(
    ("kind", "mode", "is_found"),
    [
        pytest.param("folder", 0o700, True, id="owner-only-folder-is-found"),
        pytest.param("folder", 0o755, False, id="looser-folder-is-not"),
        pytest.param("link", 0o700, False, id="link-to-owner-only-folder-is-not"),
        pytest.param("file", 0o700, False, id="regular-file-is-not"),
        pytest.param("missing", None, False, id="missing-folder-is-not"),
    ],
)
def test_reuse_find_line_prints_the_path_only_for_an_owner_only_real_folder(tmp_path, kind, mode, is_found):
    home = tmp_path / "home"
    home.mkdir()
    default_folder = home / "correction-candidates"
    target = default_folder
    if kind == "link":
        target = tmp_path / "linked-folder"
        default_folder.symlink_to(target)
    if kind in ("folder", "link"):
        target.mkdir()
    elif kind == "file":
        target.touch()
    if mode is not None:
        target.chmod(mode)

    result = _run_runbook_command(_runbook_command("-name correction-candidates"), cwd=tmp_path, HOME=str(home))

    assert result.returncode == 0
    assert result.stdout == (f"{default_folder}\n" if is_found else "")
