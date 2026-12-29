"""Shared scaffolding for the tests of the transcript readers' archive support.

Every value two test files must keep equal is spelled out here, never imported from the code under test:
the refusal causes and exit codes, the doc pointer, the coverage sentences, the banner prefix, the
`--this-repo` scope label and the head of the zero-match refusal.
The builders seed an archive through `_branch_records_helpers`, which owns the writer's layout and stamps.
"""
from __future__ import annotations

import builtins
import os
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest
from transcript_analysis import archived_sessions, corpus, session_scan

from ._branch_records_helpers import (
    SECOND_MTIME,
    SECOND_MTIME_STAMP,
    TRANSCRIPT_MTIME_SECONDS,
    TRANSCRIPT_STAMP,
    account_component,
    archive_root,
    build_archive_env,
)
from .conftest import _asst, _write_jsonl, _write_session

_MODEL = "claude-sonnet-4-6"
_LIVE_SLUG = "-home-user-liverepo-slug"
_ARCHIVE_ONLY_SLUG = "-home-user-archiveonly-slug"
# The project-dir names of a main checkout at /srv/checkouts/repo and of a removed worktree `gone` under it.
_MAIN_SLUG = "-srv-checkouts-repo"
_REMOVED_SLUG = "-srv-checkouts-repo--claude-worktrees-gone"

FIRST_MTIME_NS = TRANSCRIPT_MTIME_SECONDS * 1_000_000_000
SECOND_MTIME_NS = SECOND_MTIME * 1_000_000_000
FIRST_STAMP = TRANSCRIPT_STAMP
SECOND_STAMP = SECOND_MTIME_STAMP

# The three refusals by outcome name: (cause, exit code).
UNRESOLVABLE_CAUSE = (
    "the transcript archive could not be located, because HOME is not an absolute path or the config directory does not resolve"
)
UNMOUNTED_CAUSE = (
    "the transcript archive root has no readiness marker, so its volume may be unmounted or its setup unfinished"
)
UNREADABLE_CAUSE = "a scanned account's transcript archive could not be read"
REFUSALS = {
    "unresolvable": (UNRESOLVABLE_CAUSE, 2),
    "unmounted": (UNMOUNTED_CAUSE, 1),
    "unreadable": (UNREADABLE_CAUSE, 1),
}

ARCHIVE_DOC_PATH = "docs/transcript-analysis.md"
ARCHIVE_HEADING = "Archived transcripts"
DOC_POINTER = f'see {ARCHIVE_DOC_PATH} § "{ARCHIVE_HEADING}"'
ARCHIVE_GAP_NOTE = f"A gap can also sit in the transcript archive; {DOC_POINTER}."
BANNER_PREFIX = "DO NOT PUBLISH"

# Bound at import, so the HOME tests reach the real HOME-reading function even though a fixture replaces `_archive_home`.
ARCHIVE_HOME_AT_IMPORT = session_scan._archive_home


def _marked(marker: str) -> list[dict]:
    return [_asst(_MODEL, branch=marker)]


def _markers(records: list[dict]) -> set[str]:
    return {record["gitBranch"] for record in records}


def refusal_exit_code(outcome: str) -> int:
    _cause, exit_code = REFUSALS[outcome]
    return exit_code


def refusal_line(outcome: str) -> str:
    cause, _exit_code = REFUSALS[outcome]
    return f"transcript-analysis: {cause} -- no report written; {DOC_POINTER}"


def pr_cost_skip_line(ordinal: int, outcome: str) -> str:
    cause, _exit_code = REFUSALS[outcome]
    return f"pr-cost: account-{ordinal}: {cause} -- skipped, {DOC_POINTER}"


def zero_match_refusal_head(command: str) -> str:
    """The start of the `--this-repo` zero-match refusal under a top-level `--config-dir`, up to the directory it names."""
    return f"{command}: --this-repo matched zero project directories under --config-dir"


def this_repo_scope_label(live: int, unlisted: int) -> str:
    return f"this repo ({live + unlisted} project dirs: {live} live, {unlisted} unlisted)"


def coverage_warning_text(date: str) -> str:
    return (
        f"no live Claude Code record was found before {date}; before that date, only sessions in the branch-records"
        " archive, if one is set up, are included; either retention deleted older transcripts or the account was quiet"
    )


def coverage_note_text(date: str) -> str:
    return (
        f"_Note: no live Claude Code record was found before {date}; before that date, only sessions in the"
        " branch-records archive, if one is set up, are included._"
    )


def cost_earliest_turn_warning(label: str, date: str, since_date: str) -> str:
    return (
        f"WARNING: cost: {label}: earliest live turn found is {date}, more than 1 day after the requested --since"
        f" window start ({since_date}) — before {date}, only sessions in the branch-records archive, if one is set up,"
        " are counted."
    )


def cost_no_live_turn_warning(label: str) -> str:
    return (
        f"WARNING: cost: {label}: no live turn found"
        " — only sessions in the branch-records archive, if one is set up, are counted."
    )


# How each archive root state is built: the switches `build_archive_env` takes for it.
# A Path value is a directory name under the test's tmp_path.
ROOT_STATES: dict[str, dict] = {
    "marked": {},
    "empty": {"create_sentinel": False},
    "absent": {"create_root": False},
    "beneath-a-file": {"create_root": False, "root_ancestor_is_file": True},
    "dangling-link": {"root_symlink_target": Path("dangling_root_target"), "create_symlink_target": False},
    "linked": {"root_symlink_target": Path("linked_root_target")},
}


def build_archive_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, root_state: str = "marked") -> Path:
    """The HOME of an archive root in `root_state`, with `session_scan._archive_home` pinned to it.

    The scratch config dir only gives `build_archive_env` somewhere to write; a test's own config dir never goes there.
    """
    switches = {
        name: tmp_path / value if isinstance(value, Path) else value for name, value in ROOT_STATES[root_state].items()
    }
    env = build_archive_env(tmp_path, config_dir=tmp_path / "archive_scratch_config", **switches)
    home = Path(env["HOME"])
    monkeypatch.setattr(session_scan, "_archive_home", lambda: str(home))
    return home


def account_directory_for(home: Path, config_dir: Path) -> Path:
    return archive_root({"HOME": str(home)}) / account_component(config_dir)


def archived_projects_directory(home: Path, config_dir: Path) -> Path:
    return account_directory_for(home, config_dir) / "projects"


def write_archive_file(
    home: Path, config_dir: Path, relative_path: str, content: Sequence[dict] | str, mtime_ns: int = FIRST_MTIME_NS,
) -> Path:
    """Writes `<account directory>/projects/<relative_path>` as JSONL, with its mtime set to `mtime_ns`."""
    path = archived_projects_directory(home, config_dir) / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        path.write_text(content)
    else:
        _write_jsonl(path, content)
    os.utime(path, ns=(mtime_ns, mtime_ns))
    return path


def beside_name(plain_name: str, stamp: str) -> str:
    return f"{plain_name}.{stamp}"


def replace_with_link(path: Path, target: Path) -> None:
    """Moves the directory at `path` to `target` and leaves a link to it in its place."""
    target.parent.mkdir(parents=True, exist_ok=True)
    path.rename(target)
    path.symlink_to(target)


def write_session_whose_plain_file_is_a_link(
    home: Path, config_dir: Path, slug_directory_name: str, session_file_name: str,
) -> Path:
    """Only that the plain name is a link matters; the target lies outside the archive and its content is arbitrary."""
    beside = write_archive_file(
        home, config_dir, f"{slug_directory_name}/{beside_name(session_file_name, SECOND_STAMP)}", [{"type": "user"}],
    )
    link_target = home / f"{session_file_name}.link-target"
    link_target.write_text("{}\n")
    (beside.parent / session_file_name).symlink_to(link_target)
    return beside


def link_account_directory(home: Path, config_dir: Path, target: Path) -> None:
    """Moves `config_dir`'s archive account directory to `target` and leaves a link to it in its place."""
    replace_with_link(account_directory_for(home, config_dir), target)


def link_projects_to(config_dir: Path, other_config_dir: Path) -> None:
    """Makes `config_dir/projects` a link to `other_config_dir/projects`, so two roots resolve to one directory."""
    config_dir.mkdir(parents=True, exist_ok=True)
    (other_config_dir / "projects").mkdir(parents=True, exist_ok=True)
    (config_dir / "projects").symlink_to(other_config_dir / "projects")


def write_live_session(config_dir: Path, slug: str, session_id: str, records: Sequence[dict]) -> Path:
    path = config_dir / "projects" / slug / f"{session_id}.jsonl"
    _write_session(path, records)
    return path


def assert_output_names_no_archive_location(output: str, tmp_path: Path, *config_dirs: Path) -> None:
    """`tmp_path` holds HOME and every config dir, so no path under it may appear; nor may a config dir's encoded archive name."""
    for location in {str(tmp_path), str(tmp_path.resolve())}:
        assert location not in output, f"output names the path {location}"
    for config_dir in config_dirs:
        component = account_component(config_dir)
        assert component not in output, f"output names the archive account directory {component}"


def make_config_dir(tmp_path: Path, name: str = "live_config", *, with_projects: bool = True) -> Path:
    config_dir = tmp_path / name
    config_dir.mkdir()
    if with_projects:
        (config_dir / "projects").mkdir()
    return config_dir


def classified_archive(config_dir: Path, home: Path | str) -> archived_sessions.RootArchive:
    (archive,) = archived_sessions.classify_root_archives([config_dir / "projects"], str(home))
    return archive


def spy_on_parsed_reads(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """The paths `corpus._parse_jsonl_records` is called with, in call order; each call still parses."""
    parsed_reads: list[object] = []
    real_parse = corpus._parse_jsonl_records
    monkeypatch.setattr(corpus, "_parse_jsonl_records", lambda path: parsed_reads.append(path) or real_parse(path))
    return parsed_reads


def _path_key(path: object) -> str | None:
    return os.fspath(path) if isinstance(path, str | os.PathLike) else None


class ErrnoInjector:
    """Raises a named errno for the paths a test names and passes every other call through.

    Each failure names one operation and one path.
    """

    def __init__(self, monkeypatch: pytest.MonkeyPatch):
        self._failures: dict[tuple[str, str], int] = {}
        real_lstat, real_stat, real_listdir, real_iterdir, real_open = (
            os.lstat, os.stat, os.listdir, Path.iterdir, builtins.open,
        )

        def raise_when_named(operation: str, path: object) -> None:
            error_number = self._failures.get((operation, _path_key(path)))
            if error_number is not None:
                raise OSError(error_number, os.strerror(error_number))

        def passing_through(operation: str, real: Callable) -> Callable:
            def wrapper(path, *args, **kwargs):
                raise_when_named(operation, path)
                return real(path, *args, **kwargs)
            return wrapper

        def listdir(path="."):
            raise_when_named("listdir", path)
            return real_listdir(path)

        def iterdir(directory: Path):
            raise_when_named("iterdir", directory)
            return real_iterdir(directory)

        monkeypatch.setattr(os, "lstat", passing_through("lstat", real_lstat))
        monkeypatch.setattr(os, "stat", passing_through("stat", real_stat))
        monkeypatch.setattr(os, "listdir", listdir)
        monkeypatch.setattr(Path, "iterdir", iterdir)
        monkeypatch.setattr(corpus, "open", passing_through("open", real_open), raising=False)
        monkeypatch.setattr(session_scan, "open", passing_through("open", real_open), raising=False)

    def fail(self, operation: str, path: Path, error_number: int) -> None:
        """`operation` is `lstat`, `stat`, `listdir`, `iterdir` or `open`."""
        self._failures[(operation, os.fspath(path))] = error_number
