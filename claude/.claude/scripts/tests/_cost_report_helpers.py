"""Report headings, warning lines and section slicing shared by the cost command's tests."""

_NO_PRICED_TURNS_MARKER = "NO PRICED TURNS"
_TURNS_ON_NO_BRANCH_MARKER = "TURNS ON NO BRANCH"
# Each line is spelled out whole because it is public PR-body text that must carry no branch name, count or path.
_NO_PRICED_TURNS_LINE = (
    f"{_NO_PRICED_TURNS_MARKER} — the branch filter left turns out and none of the remaining turns was priced,"
    " so the zero totals below do not show that this work cost nothing, and any zero review-round or"
    " subagent-spawn count in this section does not show that none ran. Ask the PR author to run the full report"
    " locally to check the branch exclusions."
)
_TURNS_ON_NO_BRANCH_LINE = (
    f"{_TURNS_ON_NO_BRANCH_MARKER} — at least one session in the totals below also has turns this report could not"
    " place on a branch, and the totals leave those turns out. Ask the PR author to run the full report locally to"
    " check the branch exclusions."
)

_BY_PROJECT_HEADING = "## Cost by project"
_BRANCH_EXCLUSIONS_HEADING = "## Branch-filter exclusions"
# Each ranked-session heading starts with this, whatever its row count.
_TOP_HEADING_PREFIX = "## Top"


def _by_project_section(out: str) -> str:
    return out.split(_BY_PROJECT_HEADING)[1].split(_TOP_HEADING_PREFIX)[0]
