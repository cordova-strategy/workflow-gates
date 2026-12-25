"""The command line of a real `review-ledger.sh append code-review`, for scripts tests that run the writer."""
from helpers import SCRIPTS_DIR

_REVIEW_LEDGER_SH = SCRIPTS_DIR / "review-ledger.sh"


def review_ledger_append_argv(*args: str) -> list[str]:
    """The writer requires `--pass-kind`, and no scripts test that runs it depends on which kind it gets."""
    return ["bash", str(_REVIEW_LEDGER_SH), "append", "code-review", "--pass-kind", "staged", *args]
