"""The transcript-analysis SKILL.md keeps `correction-candidates` routed to its runbook and fenced.

The runbook's own gate sentences are pinned too, because the SKILL.md bullet defers to them.
"""

from helpers import REPO_ROOT, SKILLS_DIR

SKILL_TEXT = (SKILLS_DIR / "transcript-analysis" / "SKILL.md").read_text()
RUNBOOK_TEXT = (REPO_ROOT / "docs" / "transcript-analysis.md").read_text()
CAVEAT_START = "- `correction-candidates` writes raw text to a file"
CAVEAT_END = "- `user-input` prints raw prompt text"
CAVEAT = SKILL_TEXT[SKILL_TEXT.index(CAVEAT_START) : SKILL_TEXT.index(CAVEAT_END)]


def test_routing_row_points_at_the_caveat_bullet():
    assert "`correction-candidates`, only per the Caveats bullet's runbook |" in SKILL_TEXT


def test_caveat_binds_every_runbook_step_and_no_go_ahead_waives_one():
    assert "following every step of `docs/transcript-analysis.md` § \"Running on each machine\" in order" in CAVEAT
    assert "A general go-ahead waives none." in CAVEAT


def test_caveat_bars_every_in_session_read_of_the_output():
    assert "Never put the file's contents" in CAVEAT
    assert "`.correction-candidates-*` temp file" in CAVEAT
    assert "Read, Grep, Bash or script" in CAVEAT
    assert "An unarmed guard is no permission; a denial is final." in CAVEAT


def test_caveat_keeps_every_step_6_report_out_of_published_artifacts():
    assert "Keep everything the runbook's step 6 reports in the session" in CAVEAT
    assert "commit, PR, issue, comment or handoff file" in CAVEAT
    assert "in the session, the header included:" in CAVEAT


def test_runbook_step_6_keeps_its_reports_in_session():
    assert (
        "6. Report each path, header, families line, counts line, file-check line and cross-check sum, in session only."
        " Never put them in a commit, PR, issue, comment, or handoff file."
    ) in RUNBOOK_TEXT


def test_runbook_keeps_the_folder_exclusion_and_confirmation_gates():
    assert "Silence and any other reply, such as a bare \"yes\", are not a path" in RUNBOOK_TEXT
    assert "Show each header, any `scanning root` lines, and each families line verbatim." in RUNBOOK_TEXT
    assert (
        "only after a later engineer message confirms every family in each families line. Silence is not confirmation."
    ) in RUNBOOK_TEXT
    assert "On a family the engineer does not confirm, stop." in RUNBOOK_TEXT
