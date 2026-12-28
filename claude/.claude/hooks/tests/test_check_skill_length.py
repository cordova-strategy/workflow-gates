"""Tests for check-skill-length.sh."""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest
from helpers import (
    HOOKS_DIR,
    SKILL_CHARACTER_CAP,
    assert_cap_engaged,
    bare_remote_with_default_branch,
    bash_input,
    build_conflicted_rebase,
    build_isolated_hook,
    build_path_without,
    edit_input,
    init_git_repo,
    link_bash_into,
    push_conflicting_edit_to_origin,
    resolve_conflicted_rebase,
    run_hook,
    run_hook_reason,
)

from ._lib_sh_helpers import _stage_file, character_lines

CHECK_SKILL_LENGTH_HOOK = HOOKS_DIR / "check-skill-length.sh"
SKILL_PATH = "claude-skills/skills/my-skill/SKILL.md"
PROJECT_LAYER_SKILL_PATH = ".claude/skills/my-skill/SKILL.md"
ROUTING_PATH = "claude-skills/skills/plan-review/ROUTING.md"
DEFAULT_TEMPLATE_PATH = "claude-skills/skills/pr-description/DEFAULT_TEMPLATE.md"
SKILL_PART_PATH = "claude-skills/skills/code-review/parts/ALPHA.md"

ONE_OVER_CAP = SKILL_CHARACTER_CAP + 1
# The size the shared skill_repo commits: under the cap, so a growing edit is the only way over it.
SKILL_REPO_HEAD_CHARACTERS = SKILL_CHARACTER_CAP - 10


def stub_bin_without_timeout(tmp_path: Path) -> Path:
    """Stub PATH with only the binaries this hook's code path invokes
    (`cat`/`jq` via _lib.sh's JSON parsing, `dirname` as a harmless
    superset entry this hook's own bootstrap does not call,
    `sed`/`tr` for _lib_command_concludes_commit's commit-shape match
    (GH-783), `grep` for the path-filter match, `awk` for the line
    count, `tr`/`wc` for the character count, `git` for the
    _lib_capped-wrapped show and diff --cached --name-only calls),
    omitting both timeout(1) and gtimeout(1). Mirrors
    test_require_worktree_for_git_writes.py's test_python3_absent_denies
    shape; skips (does not silently under-symlink) when a needed real
    binary is itself absent from the test machine."""
    stub_bin = tmp_path / "_stub_bin"
    stub_bin.mkdir()
    for tool in ("awk", "cat", "dirname", "git", "grep", "jq", "sed", "tr", "wc"):
        real_path = shutil.which(tool)
        if not real_path:
            pytest.skip(f"{tool} not found in PATH")
        (stub_bin / tool).symlink_to(real_path)
    link_bash_into(stub_bin)
    return stub_bin


def make_line_content(n: int, prefix: str = "line") -> str:
    """Return content with exactly n newline-terminated lines. For the line-capped
    auxiliary files only: a SKILL.md fixture is a character count (`character_lines`)."""
    return "\n".join(f"{prefix} {i + 1}" for i in range(n)) + "\n"


def staged_character_count(repo: Path, relative_path: str) -> int:
    """The staged blob's length in characters, counted by Python rather than by the gate."""
    staged_bytes = subprocess.run(
        ["git", "show", f":{relative_path}"], cwd=repo, check=True, capture_output=True
    ).stdout
    return len(staged_bytes.decode())


def commit_decision(repo: Path, *, extra_env: dict | None = None) -> str:
    return run_hook(
        CHECK_SKILL_LENGTH_HOOK, bash_input("git commit -m foo"), cwd=repo, extra_env=extra_env
    )


def commit_reason(repo: Path) -> str | None:
    return run_hook_reason(CHECK_SKILL_LENGTH_HOOK, bash_input("git commit -m foo"), cwd=repo)


def make_repo_with_file_at(tmp_path: Path, relative_path: str, content: bytes | str) -> Path:
    """Git repo with `content` committed at repo-relative `relative_path`."""
    repo = init_git_repo(tmp_path / "repo")
    _stage_file(repo, relative_path, content)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)
    return repo


def make_repo_with_skill_at(tmp_path: Path, skill_path: str, head_characters: int) -> Path:
    """Git repo with a SKILL.md at repo-relative `skill_path` committed at `head_characters` characters."""
    return make_repo_with_file_at(tmp_path, skill_path, character_lines(head_characters))


def make_repo_with_skill(tmp_path: Path, head_characters: int) -> Path:
    """Git repo with SKILL.md committed at `head_characters` characters."""
    return make_repo_with_skill_at(tmp_path, SKILL_PATH, head_characters)


def make_repo_with_project_layer_skill(tmp_path: Path, head_characters: int) -> Path:
    """Git repo with a project-layer SKILL.md (.claude/skills/**/SKILL.md) committed at `head_characters` characters."""
    return make_repo_with_skill_at(tmp_path, PROJECT_LAYER_SKILL_PATH, head_characters)


@pytest.fixture
def skill_repo(tmp_path):
    """Git repo with SKILL.md committed at 18,990 characters."""
    return make_repo_with_skill(tmp_path, SKILL_REPO_HEAD_CHARACTERS)


@pytest.fixture
def new_skill_repo(tmp_path):
    """Git repo with no committed SKILL.md — SKILL.md will be a new staged file."""
    repo = init_git_repo(tmp_path / "repo")
    (repo / "README.md").write_text("hello\n")
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)
    (repo / "claude-skills" / "skills" / "my-skill").mkdir(parents=True)
    return repo


class TestCheckSkillLength:
    def test_non_commit_command_allows(self, isolated_home, skill_repo):
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        assert commit_decision(skill_repo) == "deny", "control: the same staged fixture denies a commit"
        assert (
            run_hook(CHECK_SKILL_LENGTH_HOOK, bash_input("git status"), cwd=skill_repo)
            == "allow"
        )

    def test_non_bash_tool_allows(self, isolated_home, skill_repo):
        assert (
            run_hook(CHECK_SKILL_LENGTH_HOOK, edit_input("/tmp/foo.txt"), cwd=skill_repo)
            == "allow"
        )

    def test_outside_git_repo_allows(self, isolated_home, tmp_path):
        non_repo = tmp_path / "not-a-repo"
        non_repo.mkdir()
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=non_repo,
            )
            == "allow"
        )

    def test_git_absent_from_path_allows(self, isolated_home, skill_repo, tmp_path):
        """With git unresolvable, REPO_ROOT resolution yields nothing and the
        gate allows. The same over-limit staged commit denies on the real PATH,
        so the allow cannot come from a file that was never over the limit."""
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        assert commit_decision(skill_repo) == "deny"
        farm_dir = tmp_path / "path-without-git"
        farm_dir.mkdir()
        assert (
            commit_decision(skill_repo, extra_env={"PATH": build_path_without("git", farm_dir)})
            == "allow"
        )

    def test_no_staged_skill_files_allows(self, isolated_home, skill_repo):
        (skill_repo / "other.txt").write_text("something\n")
        subprocess.run(["git", "add", "other.txt"], cwd=skill_repo, check=True)
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=skill_repo,
            )
            == "allow"
        )

    def test_quoted_form_reaches_same_verdict_as_bare_form(self, isolated_home, skill_repo):
        """A quote-adjacent split (`"git" commit -m x`) must reach the same
        deny verdict as the unquoted form."""
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input('"git" commit -m foo'),
                cwd=skill_repo,
            )
            == "deny"
        )

    def test_sed_absent_from_path_denies(self, isolated_home, skill_repo, tmp_path):
        """Status-2 propagation on the predicate this hook calls,
        _lib_command_concludes_commit: an undetermined match must deny
        rather than silently falling through to allow. Asserts the
        distinguishing reason text, not just the verdict, so this test
        cannot be satisfied by an ordinary over-limit deny reaching "deny"
        for the wrong reason."""
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        farm_dir = tmp_path / "path-without-sed"
        farm_dir.mkdir()
        restricted_path = build_path_without("sed", farm_dir)
        reason = run_hook_reason(
            CHECK_SKILL_LENGTH_HOOK,
            bash_input("git commit -m foo"),
            cwd=skill_repo,
            extra_env={"PATH": restricted_path},
        )
        assert reason is not None
        assert "could not determine" in reason

    @pytest.mark.parametrize(
        ("working_dir_fixture", "inside_repository"),
        [
            pytest.param("shipping_repo", True, id="repo-staging-no-gated-path"),
            pytest.param("non_repo_dir", False, id="outside-any-repo"),
        ],
    )
    def test_missing_character_unit_denies_every_commit_once_and_allows_non_commits(
        self, isolated_home, tmp_path, request, working_dir_fixture, inside_repository
    ):
        """A `_lib.sh` without the character unit would read `limit_for`'s character cap as no limit, so the
        hook denies every commit.

        - Both cases: the commit's stdout parses as exactly one JSON decision, so the guard denies once.
        - Both cases: `git status` gets empty stdout while the commit is denied, which places the guard after
          the commit-shape check.
        - `outside-any-repo`: the deny places the guard before the repository filter.
        - `repo-staging-no-gated-path`: `returncode == 0` pins the guard's own `exit 0`, because a fall-through
          aborts at the staged length gate's bare read of the unit under `set -u`.

        The isolated `_lib.sh` is a new regular file that sources the real one and then unsets the unit, never a
        write through the symlink the builder creates."""
        working_dir = request.getfixturevalue(working_dir_fixture)
        premise_run = subprocess.run(
            ["git", "-C", str(working_dir), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert (premise_run.returncode == 0) == inside_repository, (
            "premise: the working directory is inside a git repository only in the repo case"
        )
        tracked_lib_before = (HOOKS_DIR / "_lib.sh").read_bytes()
        isolated_hook = build_isolated_hook(tmp_path, CHECK_SKILL_LENGTH_HOOK)
        isolated_lib = isolated_hook.parent / "_lib.sh"
        isolated_lib.unlink()
        isolated_lib.write_text(f". {shlex.quote(str(HOOKS_DIR / '_lib.sh'))}\nunset _LIB_LENGTH_UNIT_CHARACTERS\n")

        def run_isolated_hook(command: str) -> subprocess.CompletedProcess:
            return subprocess.run(
                [str(isolated_hook)],
                input=json.dumps(bash_input(command)),
                capture_output=True,
                text=True,
                cwd=working_dir,
                check=False,
            )

        commit_run = run_isolated_hook("git commit -m foo")
        status_run = run_isolated_hook("git status")

        assert commit_run.returncode == 0, commit_run.stderr
        decision = json.loads(commit_run.stdout)["hookSpecificOutput"]
        assert decision["permissionDecision"] == "deny"
        assert "different versions of the checkout" in decision["permissionDecisionReason"]
        assert status_run.returncode == 0, status_run.stderr
        assert status_run.stdout.strip() == ""
        assert (HOOKS_DIR / "_lib.sh").read_bytes() == tracked_lib_before

    @pytest.mark.parametrize(
        "command",
        [
            "git merge --continue",
            "git rebase --continue",
            "git cherry-pick --continue",
            "git revert --continue",
            "git -c core.editor=true commit -m foo",
            "GIT_EDITOR=true git merge --continue",
        ],
    )
    def test_continue_and_concluding_forms_reach_the_length_check(
        self, isolated_home, skill_repo, command
    ):
        """Every commit-concluding shape reaches the length check, including
        `git rebase --continue` -- this gate's recourse is mechanical
        (shorten the file), so unlike require-code-review.sh it stays armed
        on the one shape the rebase carve-out excludes from the marker
        gates."""
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        assert run_hook(CHECK_SKILL_LENGTH_HOOK, bash_input(command), cwd=skill_repo) == "deny"

    @pytest.mark.parametrize(
        "command",
        [
            "git merge origin/main",
            "git rebase --abort",
            "git rebase --skip",
            "git commit-tree abc123",
        ],
    )
    def test_non_concluding_forms_do_not_reach_the_length_check(
        self, isolated_home, skill_repo, command
    ):
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        assert commit_decision(skill_repo) == "deny", "control: the same staged fixture denies a commit"
        assert run_hook(CHECK_SKILL_LENGTH_HOOK, bash_input(command), cwd=skill_repo) == "allow"

    def test_new_skill_over_limit_denies(self, isolated_home, new_skill_repo):
        """New file with no HEAD version staged at 19,001 characters — old defaults to 0 → deny."""
        _stage_file(new_skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=new_skill_repo,
            )
            == "deny"
        )

    def test_already_over_limit_growing_denies(self, isolated_home, tmp_path):
        """HEAD at 19,100 characters, staged at 19,150: growing while over limit → deny."""
        repo = make_repo_with_skill(tmp_path, 19100)
        _stage_file(repo, SKILL_PATH, character_lines(19150))
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "deny"
        )

    def test_project_layer_skill_already_over_limit_growing_denies(
        self, isolated_home, tmp_path
    ):
        """Project-layer SKILL.md (.claude/skills/**/SKILL.md) is gated like
        stowed and plugin-scoped skills: HEAD at 19,100 characters, staged at
        19,150: growing while over limit → deny."""
        repo = make_repo_with_project_layer_skill(tmp_path, 19100)
        _stage_file(repo, PROJECT_LAYER_SKILL_PATH, character_lines(19150))
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "deny"
        )

    def test_already_over_limit_reducing_allows(self, isolated_home, tmp_path):
        """HEAD at 19,100 characters, staged at 19,050: reducing while over limit → allow."""
        repo = make_repo_with_skill(tmp_path, 19100)
        _stage_file(repo, SKILL_PATH, character_lines(19050))
        assert staged_character_count(repo, SKILL_PATH) > SKILL_CHARACTER_CAP, "premise: the staged file is over the cap"
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "allow"
        )

    def test_already_over_limit_same_size_allows(self, isolated_home, tmp_path):
        """HEAD at 19,100 characters, staged at 19,100 (different content, same count): not growing → allow."""
        repo = make_repo_with_skill(tmp_path, 19100)
        _stage_file(repo, SKILL_PATH, character_lines(19100, character="è"))
        assert staged_character_count(repo, SKILL_PATH) > SKILL_CHARACTER_CAP, "premise: the staged file is over the cap"
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "allow"
        )

    def test_staged_deletion_of_skill_allows(self, isolated_home, skill_repo):
        """git rm-staged SKILL.md: git show ":$f" produces empty output → new=0, which is never over the limit → allow."""
        subprocess.run(["git", "rm", "-q", SKILL_PATH], cwd=skill_repo, check=True)
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=skill_repo,
            )
            == "allow"
        )

    def test_deny_message_includes_filename_and_counts(self, isolated_home, skill_repo):
        """Deny reason must name the file, new character count, old character count, and limit."""
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        reason = commit_reason(skill_repo)
        assert reason is not None
        assert f"{SKILL_PATH}: 19001 characters (was 18990, limit 19000)" in reason

    @pytest.mark.parametrize(
        "skill_path",
        [
            "claude-skills/skills/code-review/SKILL.md",
            "claude-skills/skills/plan-review/SKILL.md",
            "claude-skills/skills/pr-description/SKILL.md",
            "claude-skills/skills/subagent-delegation/SKILL.md",
            "claude-skills/skills/handoff/SKILL.md",
            "claude-skills/skills/ai-instruction-and-memory-files/SKILL.md",
            "vendor/claude-skills/skills/code-review/SKILL.md",
        ],
    )
    def test_sampled_skill_md_paths_all_take_the_one_cap(self, isolated_home, tmp_path, skill_path):
        """No sampled SKILL.md path has its own cap: at the cap, one more character denies. The
        `vendor/` copy also pins that the gate's path pattern reaches a prefixed copy."""
        repo = make_repo_with_skill_at(tmp_path, skill_path, SKILL_CHARACTER_CAP)
        _stage_file(repo, skill_path, character_lines(ONE_OVER_CAP))
        reason = commit_reason(repo)
        assert reason is not None
        assert f"{skill_path}: 19001 characters (was 19000, limit 19000)" in reason
        assert "compaction" in reason

    def test_plan_review_routing_md_uses_override(self, isolated_home, tmp_path):
        """plan-review/ROUTING.md keeps its 500-line cap: at/under it, growing → allow."""
        repo = make_repo_with_file_at(tmp_path, ROUTING_PATH, make_line_content(290))
        _stage_file(repo, ROUTING_PATH, make_line_content(300))
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "allow"
        )

    def test_plan_review_routing_md_over_override_denies(self, isolated_home, tmp_path):
        """plan-review/ROUTING.md over the 500-line cap and growing → deny.

        This fixture holds far fewer than 19,000 characters, so a deny proves
        the file keeps its line cap instead of folding into the SKILL.md
        character cap."""
        repo = make_repo_with_file_at(tmp_path, ROUTING_PATH, make_line_content(490))
        _stage_file(repo, ROUTING_PATH, make_line_content(501))
        reason = commit_reason(repo)
        assert reason is not None
        assert ROUTING_PATH in reason
        assert "501 lines" in reason
        assert "limit 500" in reason

    def test_plan_review_routing_md_at_override_cap_allows(self, isolated_home, tmp_path):
        """plan-review/ROUTING.md at exactly 500 lines and growing → allow."""
        repo = make_repo_with_file_at(tmp_path, ROUTING_PATH, make_line_content(490))
        _stage_file(repo, ROUTING_PATH, make_line_content(500))
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "allow"
        )

    def test_pr_description_default_template_md_uses_line_cap(self, isolated_home, tmp_path):
        """pr-description/DEFAULT_TEMPLATE.md keeps its 200-line cap: at/under it, growing → allow."""
        repo = make_repo_with_file_at(tmp_path, DEFAULT_TEMPLATE_PATH, make_line_content(190))
        _stage_file(repo, DEFAULT_TEMPLATE_PATH, make_line_content(200))
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "allow"
        )

    def test_pr_description_default_template_md_over_line_cap_denies(self, isolated_home, tmp_path):
        """pr-description/DEFAULT_TEMPLATE.md over its 200-line cap and growing → deny.

        This fixture holds far fewer than 19,000 characters, so a deny proves
        the file keeps its line cap instead of folding into the SKILL.md
        character cap."""
        repo = make_repo_with_file_at(tmp_path, DEFAULT_TEMPLATE_PATH, make_line_content(190))
        _stage_file(repo, DEFAULT_TEMPLATE_PATH, make_line_content(201))
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "deny"
        )

    def test_pr_description_unregistered_sibling_md_over_default_limit_allows(self, isolated_home, tmp_path):
        """An unregistered sibling in the template's skill directory is not gated.

        Only the exact registered paths are length-capped: REFERENCES.md sits
        beside DEFAULT_TEMPLATE.md, so staging it over 19,000 characters and
        growing must be allowed."""
        sibling_path = "claude-skills/skills/pr-description/REFERENCES.md"
        repo = make_repo_with_file_at(tmp_path, sibling_path, character_lines(19500))
        _stage_file(repo, sibling_path, character_lines(19600))
        assert staged_character_count(repo, sibling_path) > SKILL_CHARACTER_CAP, "premise: the staged file is over the cap"
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "allow"
        )

    def test_registered_basename_under_non_root_prefix_over_default_limit_allows(
        self, isolated_home, tmp_path
    ):
        """A registered path nested under another prefix is not gated.

        The registered paths are anchored at the repo root: a vendored copy of
        pr-description/DEFAULT_TEMPLATE.md over 19,000 characters and growing
        must be allowed."""
        nested_path = "vendor/claude-skills/skills/pr-description/DEFAULT_TEMPLATE.md"
        repo = make_repo_with_file_at(tmp_path, nested_path, character_lines(19500))
        _stage_file(repo, nested_path, character_lines(19600))
        assert staged_character_count(repo, nested_path) > SKILL_CHARACTER_CAP, "premise: the staged file is over the cap"
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "allow"
        )

    def test_byte_limit_never_fires_for_this_caller(self, isolated_home, new_skill_repo):
        _stage_file(new_skill_repo, SKILL_PATH, b"a" * 40000 + b"\n")  # must exceed check-claude-md-length.sh's byte cap
        reason = commit_reason(new_skill_repo)
        assert reason is not None
        assert "40001 characters" in reason
        assert "bytes" not in reason

    def test_cwd_not_repo_root_does_not_cause_false_negative(
        self, isolated_home, skill_repo
    ):
        """Hook run from a repo subdirectory must still catch over-limit SKILL.md.

        Regression test: `git diff --cached --name-only` emits repo-root-relative
        paths. An earlier version had `[ -f "$f" ] || continue` which resolved
        those paths against CWD — if CWD was a subdirectory the check failed
        and the file was silently skipped (false negative, bloated skill slips
        through). The guard was removed; `git show ":$f"` reads from the index
        directly and doesn't depend on CWD.
        """
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        subdir = skill_repo / "claude-skills"
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=subdir,
            )
            == "deny"
        )

    # --- Fail-open regression: neither timeout(1) nor gtimeout(1) present ---

    def test_growing_over_limit_denies_when_neither_timeout_nor_gtimeout_present(
        self, isolated_home, skill_repo, tmp_path
    ):
        """Fail-open regression: with neither binary present, _lib_capped
        runs the git show calls uncapped (see _lib.sh) rather than silently
        skipping — the gate must still catch a growing over-limit SKILL.md."""
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        stub_bin = stub_bin_without_timeout(tmp_path)
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=skill_repo,
                extra_env={"PATH": str(stub_bin)},
            )
            == "deny"
        )

    def test_at_limit_allows_when_neither_timeout_nor_gtimeout_present(
        self, isolated_home, skill_repo, tmp_path
    ):
        """Companion allow case for the deny above: under the same PATH, a
        SKILL.md at the limit (not growing past it) must still pass —
        without this, a fallback branch that always returns nonzero would
        masquerade as a working gate. The same PATH denies one character
        over, so the allow does not come from a gate that never counts."""
        stub_bin = stub_bin_without_timeout(tmp_path)
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        assert commit_decision(skill_repo, extra_env={"PATH": str(stub_bin)}) == "deny"
        _stage_file(skill_repo, SKILL_PATH, character_lines(SKILL_CHARACTER_CAP))
        assert commit_decision(skill_repo, extra_env={"PATH": str(stub_bin)}) == "allow"

    # --- Repo-root plugin layout (`skills/<name>/SKILL.md`) ---

    def test_repo_root_skill_growing_to_19001_characters_denies(self, isolated_home, tmp_path):
        """Repo-root layout (`skills/<name>/SKILL.md`, used when a
        marketplace declares "source": "./"): HEAD at 18,990 characters,
        staged at 19,001 → deny. Regression test for the third staged-path
        alternative."""
        repo_root_path = "skills/my-skill/SKILL.md"
        repo = make_repo_with_skill_at(tmp_path, repo_root_path, SKILL_REPO_HEAD_CHARACTERS)
        _stage_file(repo, repo_root_path, character_lines(ONE_OVER_CAP))
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "deny"
        )

    def test_repo_root_skill_at_exactly_19000_characters_allows(self, isolated_home, tmp_path):
        """Repo-root layout at exactly the 19,000-character cap: allow. There is
        no per-skill override path for a repo-root skill, so it always
        resolves to the shared cap."""
        repo_root_path = "skills/my-skill/SKILL.md"
        repo = make_repo_with_skill_at(tmp_path, repo_root_path, SKILL_REPO_HEAD_CHARACTERS)
        _stage_file(repo, repo_root_path, character_lines(SKILL_CHARACTER_CAP))
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "allow"
        )

    @pytest.mark.parametrize(
        ("characters", "decision"), [(SKILL_CHARACTER_CAP, "allow"), (ONE_OVER_CAP, "deny")], ids=["at-cap", "over"]
    )
    def test_a_skill_part_is_held_to_the_skill_md_cap(self, isolated_home, tmp_path, characters, decision):
        repo = make_repo_with_skill_at(tmp_path, SKILL_PART_PATH, SKILL_REPO_HEAD_CHARACTERS)
        _stage_file(repo, SKILL_PART_PATH, character_lines(characters))

        assert commit_decision(repo) == decision

    def test_vendored_skills_dir_not_anchored_at_repo_root_allows(
        self, isolated_home, tmp_path
    ):
        """`vendor/thing/skills/x/SKILL.md` staged at 19,001 characters must allow:
        the new repo-root alternative (`^skills/.+/SKILL\\.md$`) is anchored
        at the start of the path, so it must not also match a `skills/`
        directory nested under an unrelated prefix. The only test in this
        set that fails if the new alternative were written unanchored —
        every other test here passes whether or not anchoring is correct."""
        repo = init_git_repo(tmp_path / "repo")
        _stage_file(repo, "vendor/thing/skills/x/SKILL.md", character_lines(ONE_OVER_CAP))
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "allow"
        )

    def test_project_layer_skills_dir_not_anchored_at_repo_root_allows(
        self, isolated_home, tmp_path
    ):
        """`claude/.claude/skills/x/SKILL.md` staged at 19,001 characters must allow:
        the project-layer alternative (`^\\.claude/skills/.+/SKILL\\.md$`) is
        anchored at the start of the path, so it must not also match the
        stowed source tree's `claude/.claude/skills/` prefix. The only test
        in this set that fails if the new alternative were written
        unanchored — every other test here passes whether or not anchoring
        is correct."""
        repo = init_git_repo(tmp_path / "repo")
        _stage_file(repo, "claude/.claude/skills/x/SKILL.md", character_lines(ONE_OVER_CAP))
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "allow"
        )

    def test_plugin_path_skill_growing_to_19001_characters_denies(self, isolated_home, tmp_path):
        """`plugins/some-plugin/skills/x/SKILL.md`: HEAD at 18,990 characters,
        staged at 19,001 → deny. Pins the pre-existing `plugins/[^/]+/skills/`
        alternative, which had no test coverage before this change — adding
        a third `|`-joined alternative to the same combined pattern is
        exactly the edit class that can silently corrupt a sibling
        alternative (misplaced pipe, unbalanced paren, changed precedence)
        with nothing else in this suite to catch it."""
        plugin_path = "plugins/some-plugin/skills/x/SKILL.md"
        repo = make_repo_with_skill_at(tmp_path, plugin_path, SKILL_REPO_HEAD_CHARACTERS)
        _stage_file(repo, plugin_path, character_lines(ONE_OVER_CAP))
        assert (
            run_hook(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "deny"
        )

    # --- Newly-capped `git diff --cached --name-only` and `git rev-parse
    # --is-inside-work-tree` (_lib_staged_length_gate) ---
    #
    # Every git call in _lib_staged_length_gate runs as
    # `git -C "$repo_root" <subcommand> <operand>`, so from the shim's
    # perspective $1/$2 are always `-C`/the repo path; predicates below
    # match the subcommand and operand on $3/$4, not $1/$2.

    @pytest.mark.timing
    def test_staged_diff_git_timeout_engages_cap(
        self, isolated_home, skill_repo, git_timeout_shim, tmp_path
    ):
        """`git diff --cached --name-only`'s _lib_capped wrap (added to
        _lib_staged_length_gate alongside the shared driver) must actually
        engage its 5s cap rather than hang, mirroring the `git show` calls'
        pre-existing _lib_capped wrap. A capped, empty file list means no
        staged SKILL.md is scanned, so the gate degrades to allow rather
        than hanging — same degrade-not-hang shape the header comment
        documents for a machine lacking timeout(1)/gtimeout(1) entirely.
        Without the shim the same staged commit denies."""
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        assert commit_decision(skill_repo) == "deny"
        env = git_timeout_shim('[ "$3" = "diff" ]')
        with assert_cap_engaged(tmp_path, production_cap=5):
            decision = commit_decision(skill_repo, extra_env=env)
        assert decision == "allow"

    @pytest.mark.timing
    def test_repo_detection_git_timeout_engages_cap(
        self, isolated_home, skill_repo, git_timeout_shim, tmp_path
    ):
        """`git rev-parse --is-inside-work-tree`'s _lib_capped wrap (added to
        _lib_staged_length_gate alongside the shared driver) must actually
        engage its 5s cap rather than hang, mirroring the `git diff` cap
        coverage immediately above it. A capped, empty result isn't the
        literal string "true", so the gate degrades to allow rather than
        hanging — same degrade-not-hang shape. One instance here suffices
        for both check-skill-length.sh and check-claude-md-length.sh: the
        capped call is caller-invariant, running identically for both hooks
        before either caller's own logic. The predicate matches on both
        subcommand and operand, so it targets only this call and not the
        `rev-parse --show-toplevel` REPO_ROOT-resolution call each hook
        makes earlier. That call's cap is pinned by
        `test_repo_root_resolution_git_timeout_engages_cap`. Without the shim
        the same staged commit denies."""
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        assert commit_decision(skill_repo) == "deny"
        env = git_timeout_shim('[ "$3" = "rev-parse" ] && [ "$4" = "--is-inside-work-tree" ]')
        with assert_cap_engaged(tmp_path, production_cap=5):
            decision = commit_decision(skill_repo, extra_env=env)
        assert decision == "allow"

    # The test below pins the hook's own `git -C "$CWD" rev-parse
    # --show-toplevel` call in check-skill-length.sh, which runs outside
    # _lib_staged_length_gate. Each gate hook duplicates that call
    # (check-claude-md-length.sh has its own), so this pin covers
    # check-skill-length.sh's copy only.
    @pytest.mark.timing
    def test_repo_root_resolution_git_timeout_engages_cap(
        self, isolated_home, skill_repo, git_timeout_shim, tmp_path
    ):
        """`git rev-parse --show-toplevel`'s _lib_capped wrap must engage its
        5s cap rather than hang. A capped, empty result leaves REPO_ROOT
        unset, so the hook allows without reaching the length check. Without
        the shim the same staged commit denies."""
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        assert commit_decision(skill_repo) == "deny"
        env = git_timeout_shim('[ "$3" = "rev-parse" ] && [ "$4" = "--show-toplevel" ]')
        with assert_cap_engaged(tmp_path, production_cap=5):
            decision = commit_decision(skill_repo, extra_env=env)
        assert decision == "allow"

    # --- Newly-tested `git show` calls (_lib_staged_length_gate) ---
    #
    # These calls run as `git -C "$repo_root" show <operand>`, so predicates
    # below match the subcommand and operand on $3/$4, not $1/$2.

    @pytest.mark.timing
    def test_new_content_show_git_timeout_engages_cap(
        self, isolated_home, skill_repo, git_timeout_shim, tmp_path
    ):
        """`git show ":$f"`'s pre-existing _lib_capped wrap (the new-revision
        read feeding the character count) must actually engage its 5s cap
        rather than hang -- previously an admitted gap in this function's own
        header comment. A capped, empty read means new=0, which is never
        over the limit regardless of old, so the gate degrades to allow.
        Without the shim the same staged commit denies."""
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        assert commit_decision(skill_repo) == "deny"
        env = git_timeout_shim(f'[ "$3" = "show" ] && [ "$4" = ":{SKILL_PATH}" ]')
        with assert_cap_engaged(tmp_path, production_cap=5):
            decision = commit_decision(skill_repo, extra_env=env)
        assert decision == "allow"

    @pytest.mark.timing
    def test_old_content_show_git_timeout_engages_cap(
        self, isolated_home, skill_repo, git_timeout_shim, tmp_path
    ):
        """`git show "HEAD:$f"`'s pre-existing _lib_capped wrap (the
        old-revision read feeding the character count) must actually engage
        its 5s cap rather than hang -- previously an admitted gap in this
        function's own header comment. A capped, empty read means old=0; the
        staged file (19,001 characters) is still over the limit and still
        greater than 0, so the gate reaches the same deny it would reach
        without the timeout -- unlike the shrinking-file scenario
        characterized below in test_head_timeout_false_denies_shrinking_file,
        this growing-file case is not an instance of the HEAD-timeout
        false-deny defect."""
        _stage_file(skill_repo, SKILL_PATH, character_lines(ONE_OVER_CAP))
        env = git_timeout_shim(f'[ "$3" = "show" ] && [ "$4" = "HEAD:{SKILL_PATH}" ]')
        with assert_cap_engaged(tmp_path, production_cap=5):
            decision = commit_decision(skill_repo, extra_env=env)
        assert decision == "deny"

    @pytest.mark.timing
    def test_head_timeout_false_denies_shrinking_file(
        self, isolated_home, tmp_path, git_timeout_shim
    ):
        """KNOWN-BUG PIN, not a spec: `git show "HEAD:$f"` timing out yields
        empty stdout, so `old` computes to 0 -- and a file that is shrinking
        but still over the limit (HEAD at 25,000 characters, staged at
        20,000, limit 19,000) flips from its correct allow to a false deny
        reading "was 0" instead of "was 25000". Asserts the deny-reason text
        itself (that it names the zeroed old value), not just the verdict, so
        this test cannot be satisfied by an ordinary over-limit deny for the
        wrong reason -- mirrors test_sed_absent_from_path_denies's
        reason-text-assertion shape in test_check_claude_md_length.py. The
        actual fix (telling _lib_capped's exit 124 apart from a legitimately
        new file with no HEAD ancestor, via PIPESTATUS) is out of scope here
        and belongs in its own PR; this test exists so that fix shows up as a
        visible, intentional edit to this assertion rather than a silent
        behavior flip."""
        repo = make_repo_with_skill(tmp_path, 25000)
        _stage_file(repo, SKILL_PATH, character_lines(20000))
        env = git_timeout_shim(f'[ "$3" = "show" ] && [ "$4" = "HEAD:{SKILL_PATH}" ]')
        with assert_cap_engaged(tmp_path, production_cap=5):
            reason = run_hook_reason(
                CHECK_SKILL_LENGTH_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
                extra_env=env,
            )
        assert reason is not None
        assert "was 0" in reason

    @pytest.mark.parametrize(
        ("missing_tool", "gated_path", "head_content", "staged_content"),
        [
            pytest.param(
                "grep", SKILL_PATH, character_lines(SKILL_REPO_HEAD_CHARACTERS), character_lines(ONE_OVER_CAP), id="grep"
            ),
            pytest.param(
                "wc", SKILL_PATH, character_lines(SKILL_REPO_HEAD_CHARACTERS), character_lines(ONE_OVER_CAP), id="wc"
            ),
            pytest.param("awk", ROUTING_PATH, make_line_content(490), make_line_content(501), id="awk"),
        ],
    )
    def test_missing_awk_grep_or_wc_allows_growing_over_limit_file(
        self, isolated_home, tmp_path, missing_tool, gated_path, head_content, staged_content
    ):
        """KNOWN-BUG PIN, not a spec: with one of these tools unresolvable, a commit
        that grows a gated file past its limit is silently allowed instead of denied.

        - grep: cannot filter staged paths
        - wc: cannot count a SKILL.md's characters
        - awk: cannot count ROUTING.md's lines

        The same commit denies on the real PATH, so the allow comes from the missing tool. A fix that
        fails closed shows up as a visible, intentional edit to this assertion
        rather than a silent behavior flip."""
        repo = make_repo_with_file_at(tmp_path, gated_path, head_content)
        _stage_file(repo, gated_path, staged_content)
        assert commit_decision(repo) == "deny"
        farm_dir = tmp_path / f"path-without-{missing_tool}"
        farm_dir.mkdir()
        assert (
            commit_decision(repo, extra_env={"PATH": build_path_without(missing_tool, farm_dir)})
            == "allow"
        )


def _build_clean_merge_growing_skill(tmp_path: Path) -> Path:
    """A conflict-free merge where only upstream grows SKILL.md past the
    limit: the clone's own commit touches an unrelated file, so the merge
    cannot fast-forward and leaves MERGE_HEAD, but SKILL.md itself was never
    independently edited on the clone's side."""
    bare, clone = bare_remote_with_default_branch(tmp_path)
    skill_dir = clone / "claude-skills" / "skills" / "my-skill"
    skill_dir.mkdir(parents=True)
    (clone / SKILL_PATH).write_bytes(character_lines(SKILL_REPO_HEAD_CHARACTERS))
    subprocess.run(["git", "add", SKILL_PATH], cwd=clone, check=True)
    subprocess.run(["git", "commit", "-qm", "add skill at 18,990 characters"], cwd=clone, check=True)
    subprocess.run(["git", "push", "-q", "origin", "main"], cwd=clone, check=True)

    (clone / "own.txt").write_text("own\n")
    subprocess.run(["git", "add", "own.txt"], cwd=clone, check=True)
    subprocess.run(["git", "commit", "-qm", "own edit"], cwd=clone, check=True)

    push_clone = tmp_path / "push_clone"
    subprocess.run(["git", "clone", "-q", str(bare), str(push_clone)], check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=push_clone, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=push_clone, check=True)
    (push_clone / SKILL_PATH).write_bytes(character_lines(25000))
    subprocess.run(["git", "add", SKILL_PATH], cwd=push_clone, check=True)
    subprocess.run(["git", "commit", "-qm", "origin grows skill"], cwd=push_clone, check=True)
    subprocess.run(["git", "push", "-q", "origin", "main"], cwd=push_clone, check=True)

    subprocess.run(["git", "fetch", "-q", "origin"], cwd=clone, check=True)
    result = subprocess.run(
        ["git", "merge", "--no-commit", "-q", "origin/main"], cwd=clone, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (clone / ".git" / "MERGE_HEAD").exists()
    return clone


def _build_conflicted_rebase_with_growing_skill(tmp_path: Path) -> Path:
    """A conflicted rebase (on an unrelated file) with SKILL.md separately
    grown past the limit as part of the staged resolution -- REBASE_HEAD
    reaches neither anchor in this ordinary case, so the base stays empty
    and `old` falls back to mid-rebase HEAD."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
    skill_dir = repo / "claude-skills" / "skills" / "my-skill"
    skill_dir.mkdir(parents=True)
    (repo / SKILL_PATH).write_bytes(character_lines(5000))
    subprocess.run(["git", "add", SKILL_PATH], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "seed skill at 5,000 characters"], cwd=repo, check=True)

    build_conflicted_rebase(repo)
    resolve_conflicted_rebase(repo)
    (repo / SKILL_PATH).write_bytes(character_lines(25000))
    subprocess.run(["git", "add", SKILL_PATH], cwd=repo, check=True)
    return repo


def _build_clean_merge_growing_skill_with_second_skill_file(tmp_path: Path) -> Path:
    """Same fixture as _build_clean_merge_growing_skill, with a second,
    independently-staged skill file added on top -- two staged paths
    matching the length gate's pattern, so its per-file loop over staged
    paths iterates twice against a single resolved base."""
    clone = _build_clean_merge_growing_skill(tmp_path)
    second_skill_dir = clone / "claude-skills" / "skills" / "my-second-skill"
    second_skill_dir.mkdir(parents=True)
    (second_skill_dir / "SKILL.md").write_bytes(character_lines(500))
    subprocess.run(
        ["git", "add", "claude-skills/skills/my-second-skill/SKILL.md"], cwd=clone, check=True
    )
    return clone


def _build_delete_modify_conflict_growing_skill(tmp_path: Path) -> Path:
    """SKILL.md-specific instance of
    test_require_code_review.py::_build_delete_modify_conflict_via_origin's
    fixture shape: the clone deletes SKILL.md, origin independently grows
    it to 30,000 characters (past the 19,000-character cap), and the merge
    surfaces a delete/modify conflict -- distinct from a two-sided content
    conflict, since one side has no blob at all to three-way-merge against.
    Resolved by staging content at 25,000 characters: over the cap either way
    `old` is read, but strictly between the merge-tree base's `old` (30,000,
    origin's surviving content) and a regressed literal-HEAD fallback's `old`
    (0, since the file doesn't exist at literal HEAD in the clone's own
    delete commit). That places the two candidate bases on opposite sides
    of _lib_staged_length_gate's `new > old` deny condition, so the
    resulting allow/deny outcome discriminates which base the gate
    actually used -- see
    test_delete_modify_conflict_growing_skill_allows's own docstring for
    the two resulting outcomes."""
    bare, clone = bare_remote_with_default_branch(tmp_path)
    skill_dir = clone / "claude-skills" / "skills" / "my-skill"
    skill_dir.mkdir(parents=True)
    (clone / SKILL_PATH).write_bytes(character_lines(5000))
    subprocess.run(["git", "add", SKILL_PATH], cwd=clone, check=True)
    subprocess.run(["git", "commit", "-qm", "add skill at 5,000 characters"], cwd=clone, check=True)
    subprocess.run(["git", "push", "-q", "origin", "main"], cwd=clone, check=True)

    subprocess.run(["git", "rm", "-q", SKILL_PATH], cwd=clone, check=True)
    subprocess.run(["git", "commit", "-qm", "clone deletes skill"], cwd=clone, check=True)

    # ASCII text, because push_conflicting_edit_to_origin writes it in the process's default encoding.
    push_conflicting_edit_to_origin(
        tmp_path, bare, SKILL_PATH, character_lines(30000, character="x").decode()
    )
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=clone, check=True)
    result = subprocess.run(
        ["git", "merge", "-q", "origin/main"], cwd=clone, capture_output=True, text=True
    )
    assert result.returncode != 0, result.stdout + result.stderr
    assert (clone / ".git" / "MERGE_HEAD").exists()
    (clone / SKILL_PATH).write_bytes(character_lines(25000))
    subprocess.run(["git", "add", SKILL_PATH], cwd=clone, check=True)
    return clone


def _build_clean_merge_mode_bit_only_skill(tmp_path: Path) -> Path:
    """SKILL.md-specific instance of
    test_require_code_review.py::_build_clean_merge_mode_bit_only_change's
    fixture shape: upstream's only contribution to SKILL.md is a mode-bit
    flip (chmod +x, no content change), auto-resolved with no conflict
    since the clone's own side never touched the file -- so `new` and
    `old` read back byte-identical through _lib_staged_length_gate's git
    show pair. The file is over the cap, so only the equal counts keep it
    from denying."""
    bare, clone = bare_remote_with_default_branch(tmp_path)
    skill_dir = clone / "claude-skills" / "skills" / "my-skill"
    skill_dir.mkdir(parents=True)
    (clone / SKILL_PATH).write_bytes(character_lines(25000))
    subprocess.run(["git", "add", SKILL_PATH], cwd=clone, check=True)
    subprocess.run(["git", "commit", "-qm", "add skill at 25,000 characters"], cwd=clone, check=True)
    subprocess.run(["git", "push", "-q", "origin", "main"], cwd=clone, check=True)

    (clone / "own.txt").write_text("own\n")
    subprocess.run(["git", "add", "own.txt"], cwd=clone, check=True)
    subprocess.run(["git", "commit", "-qm", "own edit"], cwd=clone, check=True)

    push_clone = tmp_path / "push_clone"
    subprocess.run(["git", "clone", "-q", str(bare), str(push_clone)], check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=push_clone, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=push_clone, check=True)
    os.chmod(push_clone / SKILL_PATH, 0o755)
    subprocess.run(["git", "add", SKILL_PATH], cwd=push_clone, check=True)
    subprocess.run(["git", "commit", "-qm", "origin marks skill executable"], cwd=push_clone, check=True)
    subprocess.run(["git", "push", "-q", "origin", "main"], cwd=push_clone, check=True)

    subprocess.run(["git", "fetch", "-q", "origin"], cwd=clone, check=True)
    result = subprocess.run(
        ["git", "merge", "--no-commit", "-q", "origin/main"], cwd=clone, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (clone / ".git" / "MERGE_HEAD").exists()
    return clone


class TestCheckSkillLengthMergeAwareBase:
    """_lib_staged_length_gate's `old` comparison is measured against
    _lib_gate_diff_base's resolved base, and mid-merge vs. mid-rebase differ
    in which base gets used."""

    def test_mid_merge_pure_upstream_growth_does_not_fail(self, isolated_home, tmp_path):
        """Mid-merge, a file that only upstream grew past the limit does not
        fail the gate: `old` is the resolved base, not the pre-merge feature
        tip, which never saw the growth at all."""
        repo = _build_clean_merge_growing_skill(tmp_path)
        assert staged_character_count(repo, SKILL_PATH) > SKILL_CHARACTER_CAP, "premise: the merged file is over the cap"
        assert commit_decision(repo) == "allow"

    def test_mid_rebase_growth_past_mid_rebase_head_still_denies(
        self, isolated_home, tmp_path
    ):
        """Mid-rebase, with the base empty, the gate's `new > old` comparison
        uses mid-rebase HEAD as `old`."""
        repo = _build_conflicted_rebase_with_growing_skill(tmp_path)
        assert commit_decision(repo) == "deny"

    def test_delete_modify_conflict_growing_skill_allows(self, isolated_home, tmp_path):
        """A delete/modify conflict on SKILL.md itself, resolved at 25,000
        characters -- over the 19,000-character cap either way `old` is read,
        but strictly between the merge-tree base's `old` (30,000) and a
        regressed literal-HEAD fallback's `old` (0, the file doesn't
        exist at literal HEAD in the clone's own delete commit). At the
        correct merge-tree base, 25,000 > 30,000 is false, so the gate allows;
        this discriminates the correct base from a regressed
        literal-HEAD fallback, where 25,000 > 0 is true and the gate would
        instead deny."""
        repo = _build_delete_modify_conflict_growing_skill(tmp_path)
        assert staged_character_count(repo, SKILL_PATH) > SKILL_CHARACTER_CAP, "premise: the resolution is over the cap"
        assert commit_decision(repo) == "allow"

    def test_mode_bit_only_upstream_change_to_skill_does_not_deny(self, isolated_home, tmp_path):
        """Upstream's only contribution to SKILL.md is a mode-bit flip --
        the merge auto-resolves with no conflict, and since the content is
        byte-identical, `new` never exceeds `old`."""
        repo = _build_clean_merge_mode_bit_only_skill(tmp_path)
        assert staged_character_count(repo, SKILL_PATH) > SKILL_CHARACTER_CAP, "premise: the file is over the cap"
        assert commit_decision(repo) == "allow"

    def test_diff_base_resolved_once_across_multiple_staged_skill_files(
        self, isolated_home, tmp_path
    ):
        """_lib_staged_length_gate resolves _lib_gate_diff_base once above
        its per-file loop, not once per staged file -- a per-file
        resolution would spawn state detection and a full merge-tree
        --write-tree once per staged SKILL.md instead of once per hook run
        (see _lib_staged_length_gate's own docstring in _lib.sh)."""
        repo = _build_clean_merge_growing_skill_with_second_skill_file(tmp_path)
        real_git = shutil.which("git")
        stub_dir = tmp_path / "stub-bin"
        stub_dir.mkdir()
        stub = stub_dir / "git"
        invocation_log = tmp_path / "git-merge-tree-invocations"
        stub.write_text(
            '#!/bin/bash\n'
            'for arg in "$@"; do\n'
            '  if [ "$arg" = "merge-tree" ]; then\n'
            f'    echo "$@" >> "{invocation_log}"\n'
            '  fi\n'
            'done\n'
            f'exec {real_git} "$@"\n'
        )
        stub.chmod(0o755)
        extra_env = {"PATH": f"{stub_dir}:{os.environ['PATH']}"}

        run_hook(CHECK_SKILL_LENGTH_HOOK, bash_input("git commit -m foo"), cwd=repo, extra_env=extra_env)

        invocations = invocation_log.read_text().splitlines() if invocation_log.exists() else []
        assert len(invocations) == 1, (
            f"expected exactly one merge-tree invocation across both staged "
            f"SKILL.md files, got: {invocations}"
        )
