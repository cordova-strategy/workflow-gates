"""Mid-merge scan scope of the two content scanners, deny-private-project-refs.sh and deny-pii-in-commits.sh.

The header of `_lib_published_merge_diff_base` in `_lib.sh` lists when a scanner skips what a merge brings in.
Every other merge, and a cherry-pick, is scanned against HEAD."""
from __future__ import annotations

import shlex
import subprocess
from pathlib import Path
from typing import NamedTuple

import pytest
from helpers import (
    _LIB_SH,
    REDACTION_OPTIN_MARKER_RELATIVE_PATH,
    _run_git,
    assert_brought_in_file_hidden_from_gate_base,
    bare_remote_with_default_branch,
    bash_input,
    build_conflicted_merge_with_clean_addition,
    push_conflicting_edit_to_origin,
    run_hook,
    run_hook_reason,
    write_arming_marker,
)

from ._commit_scanner_constants import (
    CREDENTIAL_DENY_FRAGMENT,
    DENY_PII_IN_COMMITS_HOOK,
    DENY_PRIVATE_PROJECT_REFS_HOOK,
    GHP_TOKEN,
)


class Scanner(NamedTuple):
    hook: Path
    flagged_line: str
    deny_reason_fragment: str


REDACTION_SCANNER = Scanner(DENY_PRIVATE_PROJECT_REFS_HOOK, "// WIDGET-123 fixed\n", "WIDGET-123")
PII_SCANNER = Scanner(DENY_PII_IN_COMMITS_HOOK, f"token {GHP_TOKEN}\n", CREDENTIAL_DENY_FRAGMENT)

SCANNERS = [
    pytest.param(REDACTION_SCANNER, id="redaction"),
    pytest.param(PII_SCANNER, id="pii"),
]

CONCLUDING_COMMANDS = ["git merge --continue", "git commit --no-edit"]


@pytest.fixture(autouse=True)
def _isolated_scanner_config(isolated_home):
    """Keeps the developer's own blocklist and PII pattern file out of every case."""


def _resolve(repo: Path, content: str = "resolved\n") -> None:
    (repo / "f").write_text(content)
    _run_git(repo, "add", "f")


def _published_merge(tmp_path: Path, brought_in_line: str) -> Path:
    repo = build_conflicted_merge_with_clean_addition(
        tmp_path, clean_file="brought-in.txt", clean_content=brought_in_line
    )
    write_arming_marker(repo, REDACTION_OPTIN_MARKER_RELATIVE_PATH)
    return repo


def _unpublished_merge(tmp_path: Path, brought_in_line: str) -> Path:
    """The published merge with origin's default branch moved back, so no origin ref reaches MERGE_HEAD."""
    repo = _published_merge(tmp_path, brought_in_line)
    _run_git(repo, "update-ref", "refs/remotes/origin/main", "HEAD~1")
    _resolve(repo)
    return repo


def _merge_head_reachable_only_from_head(tmp_path: Path, brought_in_line: str) -> Path:
    """MERGE_HEAD is an ancestor of HEAD and not of origin's default branch."""
    _bare, repo = bare_remote_with_default_branch(tmp_path)
    (repo / "brought-in.txt").write_text(brought_in_line)
    _run_git(repo, "add", "brought-in.txt")
    _run_git(repo, "commit", "-qm", "unpushed work")
    merge_head = _run_git(repo, "rev-parse", "HEAD").strip()
    _run_git(repo, "rm", "-q", "brought-in.txt")
    _run_git(repo, "commit", "-qm", "drop the file again")
    # git will not merge an ancestor, so the in-progress state is written by hand.
    (repo / ".git" / "MERGE_HEAD").write_text(merge_head + "\n")
    (repo / "brought-in.txt").write_text(brought_in_line)
    _run_git(repo, "add", "brought-in.txt")
    return repo


def _assert_denied_for_content(scanner: Scanner, repo: Path, command: str) -> None:
    reason = run_hook_reason(scanner.hook, bash_input(command), cwd=repo)
    # The fragment names what matched, so a fail-closed infrastructure deny cannot satisfy the case.
    assert reason is not None and scanner.deny_reason_fragment in reason, reason


def _lib_diff_base(repo: Path, function_name: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", f'. "{_LIB_SH}"; {function_name} "$1"', "bash", str(repo)],
        capture_output=True, text=True, check=False,
    )


def _assert_no_published_merge_diff_base(repo: Path) -> None:
    result = _lib_diff_base(repo, "_lib_published_merge_diff_base")
    assert result.returncode == 1 and result.stdout == "", (result.returncode, result.stdout, result.stderr)


@pytest.mark.parametrize("scanner", SCANNERS)
class TestMidMergeContentScan:
    @pytest.mark.parametrize("command", CONCLUDING_COMMANDS)
    def test_published_brought_in_line_allowed(self, tmp_path, scanner, command):
        repo = _published_merge(tmp_path, scanner.flagged_line)
        _resolve(repo)
        assert_brought_in_file_hidden_from_gate_base(repo, "brought-in.txt")

        assert run_hook(scanner.hook, bash_input(command), cwd=repo) == "allow"

    def test_flagged_line_in_conflict_resolution_denied(self, tmp_path, scanner):
        repo = _published_merge(tmp_path, "clean\n")
        _resolve(repo, scanner.flagged_line)

        _assert_denied_for_content(scanner, repo, "git merge --continue")

    def test_hand_edit_to_brought_in_file_denied(self, tmp_path, scanner):
        repo = _published_merge(tmp_path, "clean\n")
        _resolve(repo)
        (repo / "brought-in.txt").write_text("clean\n" + scanner.flagged_line)
        _run_git(repo, "add", "brought-in.txt")

        _assert_denied_for_content(scanner, repo, "git merge --continue")

    @pytest.mark.parametrize("command", CONCLUDING_COMMANDS)
    def test_unpublished_merge_head_line_denied(self, tmp_path, scanner, command):
        repo = _unpublished_merge(tmp_path, scanner.flagged_line)

        _assert_denied_for_content(scanner, repo, command)

    def test_merge_head_on_non_default_origin_branch_denied(self, tmp_path, scanner):
        repo = _unpublished_merge(tmp_path, scanner.flagged_line)
        _run_git(repo, "push", "-q", "origin", "MERGE_HEAD:refs/heads/parent")

        _assert_denied_for_content(scanner, repo, "git merge --continue")

    def test_merge_driver_added_line_denied(self, tmp_path, scanner):
        repo = _published_merge(tmp_path, "clean\n")
        driver = f"echo {shlex.quote(scanner.flagged_line.rstrip())} >> %A"
        _run_git(repo, "config", "merge.probe.driver", driver)
        (repo / ".git" / "info" / "attributes").write_text("f merge=probe\n")
        # The resolution is exactly the driver's output, so it matches git's own merge result.
        _resolve(repo, "ours-edit\n" + scanner.flagged_line)
        assert_brought_in_file_hidden_from_gate_base(repo, "f")

        _assert_denied_for_content(scanner, repo, "git merge --continue")

    def test_merge_renormalize_configured_denied(self, tmp_path, scanner):
        repo = _published_merge(tmp_path, scanner.flagged_line)
        _run_git(repo, "config", "merge.renormalize", "true")
        _resolve(repo)
        assert_brought_in_file_hidden_from_gate_base(repo, "brought-in.txt")

        _assert_denied_for_content(scanner, repo, "git merge --continue")

    def test_unset_origin_head_denied(self, tmp_path, scanner):
        repo = _published_merge(tmp_path, scanner.flagged_line)
        _run_git(repo, "remote", "set-head", "origin", "-d")
        _resolve(repo)

        _assert_denied_for_content(scanner, repo, "git merge --continue")

    def test_cherry_pick_of_published_commit_denied(self, tmp_path, scanner):
        _bare, repo = bare_remote_with_default_branch(tmp_path)
        (repo / "f").write_text("origin-edit\n")
        (repo / "brought-in.txt").write_text(scanner.flagged_line)
        _run_git(repo, "add", "f", "brought-in.txt")
        _run_git(repo, "commit", "-qm", "published work")
        _run_git(repo, "push", "-q", "origin", "main")
        _run_git(repo, "reset", "-q", "--hard", "HEAD~1")
        (repo / "f").write_text("ours-edit\n")
        _run_git(repo, "add", "f")
        _run_git(repo, "commit", "-qm", "ours edits f")
        _run_git(repo, "fetch", "-q", "origin")
        subprocess.run(["git", "cherry-pick", "origin/main"], cwd=repo, capture_output=True, check=False)
        assert (repo / ".git" / "CHERRY_PICK_HEAD").exists(), "cherry-pick did not leave CHERRY_PICK_HEAD"
        _resolve(repo)
        write_arming_marker(repo, REDACTION_OPTIN_MARKER_RELATIVE_PATH)

        _assert_denied_for_content(scanner, repo, "git cherry-pick --continue")


class TestMidMergeCommitAll:
    """`git commit -a` adds a working-tree diff, which only the PII scanner reads."""

    def test_published_brought_in_line_allowed(self, tmp_path):
        repo = _published_merge(tmp_path, PII_SCANNER.flagged_line)
        _resolve(repo)

        assert run_hook(PII_SCANNER.hook, bash_input("git commit -a --no-edit"), cwd=repo) == "allow"

    def test_unstaged_hand_edit_to_brought_in_file_denied(self, tmp_path):
        repo = _published_merge(tmp_path, "clean\n")
        _resolve(repo)
        (repo / "brought-in.txt").write_text("clean\n" + PII_SCANNER.flagged_line)

        _assert_denied_for_content(PII_SCANNER, repo, "git commit -a --no-edit")


def test_flagged_commit_message_on_clean_published_merge_denied(tmp_path):
    bare, repo = bare_remote_with_default_branch(tmp_path)
    push_conflicting_edit_to_origin(tmp_path, bare, "brought-in.txt", "clean\n")
    _run_git(repo, "fetch", "-q", "origin")
    _run_git(repo, "merge", "-q", "--no-commit", "--no-ff", "origin/main")
    write_arming_marker(repo, REDACTION_OPTIN_MARKER_RELATIVE_PATH)
    assert _lib_diff_base(repo, "_lib_published_merge_diff_base").returncode == 0

    _assert_denied_for_content(REDACTION_SCANNER, repo, "git commit -m 'merge main for WIDGET-123'")


def test_no_diff_base_when_merge_head_reachable_only_from_head(tmp_path):
    repo = _merge_head_reachable_only_from_head(tmp_path, "clean\n")
    assert _lib_diff_base(repo, "_lib_gate_diff_base").returncode == 0

    _assert_no_published_merge_diff_base(repo)


def test_no_diff_base_when_a_rebase_is_in_progress_beside_merge_head(tmp_path):
    repo = _published_merge(tmp_path, "clean\n")
    git_dir = repo / ".git"
    (git_dir / "rebase-merge").mkdir()
    (git_dir / "REBASE_HEAD").write_text((git_dir / "MERGE_HEAD").read_text())

    _assert_no_published_merge_diff_base(repo)
