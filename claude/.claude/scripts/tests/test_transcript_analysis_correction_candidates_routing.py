"""The transcript-analysis SKILL.md keeps `correction-candidates` routed to its runbook and fenced.

The runbook's own gate sentences are pinned too, because the SKILL.md bullet defers to them.
"""

from helpers import REPO_ROOT, SKILLS_DIR

SKILL_TEXT = (SKILLS_DIR / "transcript-analysis" / "SKILL.md").read_text()
RUNBOOK_TEXT = (REPO_ROOT / "docs" / "transcript-analysis.md").read_text()
SKILL_LINES = SKILL_TEXT.splitlines()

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
    ' Run it only by following every step of `docs/transcript-analysis.md` § "Running on each machine" in order.'
    " A general go-ahead waives none.",
    "  - Never put the file's contents, or those of a hidden `.correction-candidates-*` temp file,"
    " in a session by Read, Grep, Bash or script beyond the runbook's own checks and `/correction-labels`'s steps."
    " An unarmed guard is no permission; a denial is final.",
    "  - Keep everything the runbook's step 6 reports in the session, the header included:"
    " never put any of it in a commit, PR, issue, comment or handoff file.",
]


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
    assert "Show each header, any `scanning root` lines, and each families line verbatim." in RUNBOOK_TEXT
    assert (
        "only after a later engineer message confirms every family in each families line. Silence is not confirmation."
    ) in RUNBOOK_TEXT
    assert "On a family the engineer does not confirm, stop." in RUNBOOK_TEXT
