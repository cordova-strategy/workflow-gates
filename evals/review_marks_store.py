"""The private review-marks stores under each Claude config dir, shared by the runner and the scorer.

evals/README.md's "Review marks eval" section describes the layout.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "claude" / ".claude" / "scripts"))
from _config_dir import config_dir, declared_roots_matching  # noqa: E402

CASES_DIR_NAME = "review-eval-cases"
KEYS_DIR_NAME = "review-eval-keys"
RESULTS_DIR_NAME = "review-eval-results"

MARK_FIX = "fix"
MARK_NOT = "not"
MARKS = (MARK_FIX, MARK_NOT)

STATUS_OK = "ok"
STATUS_UNPARSED = "unparsed"
STATUS_TIMEOUT = "timeout"
STATUS_FAILED = "failed"
STATUSES = (STATUS_OK, STATUS_UNPARSED, STATUS_TIMEOUT, STATUS_FAILED)
# The model replied, so a rerun keeps these: retrying would resample the answer.
ANSWERED_STATUSES = frozenset({STATUS_OK, STATUS_UNPARSED})

_ITEM_NAME_RE = re.compile(r"item-\d+")
_REP_FILE_RE = re.compile(r"rep-([1-9]\d*)\.json")
_ARM_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


@dataclass(frozen=True)
class CaseRef:
    """`label` is the printable ID. It carries positions, because a repo directory's name can identify a project."""

    root: Path
    repo_name: str
    item_name: str
    label: str

    def directory(self, tree: str) -> Path:
        return self.root / tree / self.repo_name / self.item_name

    def results_directory(self, arm: str) -> Path:
        return self.root / RESULTS_DIR_NAME / arm / self.repo_name / self.item_name


def os_error_message(exc: OSError) -> str:
    """The error without its path, which holds a repo directory's name."""
    return f"stopped: {type(exc).__name__}: {exc.strerror or 'filesystem error'}"


def is_arm_label(text: str) -> bool:
    """An arm label names a directory."""
    return _ARM_RE.fullmatch(text) is not None


def is_active_root(root: Path) -> bool:
    return root.resolve() == config_dir().resolve()


def _holds_a_store(root: Path) -> bool:
    return (root / CASES_DIR_NAME).is_dir() or (root / KEYS_DIR_NAME).is_dir()


def discover_roots() -> list[Path]:
    """The active config dir and every declared one that holds cases or keys. Sorted by real path, so a case keeps
    its label whichever config dir is active."""
    declared = declared_roots_matching(lambda _candidate: True, warn_prefix="review_marks")
    roots: dict[Path, Path] = {}
    for candidate in (config_dir(), *declared):
        if _holds_a_store(candidate):
            roots.setdefault(candidate.resolve(), candidate)
    return [roots[resolved] for resolved in sorted(roots)]


def list_cases(roots: list[Path], tree: str) -> list[CaseRef]:
    cases: list[CaseRef] = []
    for root_number, root in enumerate(roots, start=1):
        tree_directory = root / tree
        if not tree_directory.is_dir():
            continue
        repo_directories = sorted(entry for entry in tree_directory.iterdir() if entry.is_dir())
        for repo_number, repo_directory in enumerate(repo_directories, start=1):
            cases.extend(
                CaseRef(root, repo_directory.name, entry.name, f"r{root_number}/p{repo_number}/{entry.name}")
                for entry in sorted(repo_directory.iterdir())
                if entry.is_dir() and _ITEM_NAME_RE.fullmatch(entry.name)
            )
    return cases


def read_json_object(path: Path) -> dict:
    """Raises OSError for an unreadable file and ValueError for anything but a JSON object."""
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("not a JSON object")
    return value


def _is_well_formed_result(record: dict) -> bool:
    status, verdict = record.get("status"), record.get("verdict")
    if status not in STATUSES or not isinstance(record.get("model"), str) or not isinstance(record.get("rule_sha256"), str):
        return False
    if not all(isinstance(record.get(name), (str, type(None))) for name in ("resolved_model", "unruled_prompt_sha256")):
        return False
    return verdict in MARKS if status == STATUS_OK else verdict is None


def read_results(case: CaseRef, arm: str) -> dict[int, dict | None]:
    """The arm's records for one case, by rep number. A record that does not read back as one is None."""
    directory = case.results_directory(arm)
    results: dict[int, dict | None] = {}
    if not directory.is_dir():
        return results
    for path in sorted(directory.iterdir()):
        match = _REP_FILE_RE.fullmatch(path.name)
        if match is None:
            continue
        try:
            record = read_json_object(path)
        except (OSError, ValueError):
            record = None
        results[int(match[1])] = record if record is not None and _is_well_formed_result(record) else None
    return results


def write_result(case: CaseRef, arm: str, rep: int, record: dict) -> None:
    """Atomic and owner-only: a record holds model output about private code."""
    directory = case.root
    for part in (RESULTS_DIR_NAME, arm, case.repo_name, case.item_name):
        directory = directory / part
        directory.mkdir(mode=0o700, exist_ok=True)
        directory.chmod(0o700)
    descriptor, temporary_name = tempfile.mkstemp(dir=directory, prefix=".rep-", suffix=".tmp")  # created 0600
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(record, stream, indent=1)
        os.replace(temporary_name, directory / f"rep-{rep}.json")
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary_name)
