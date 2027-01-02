"""Tests for require-worktree-for-git-writes.sh."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys

import pytest
from helpers import (
    HOOKS_DIR,
    absolute_git_dir,
    add_linked_worktree,
    bash_input,
    edit_input,
    init_git_repo_with_commit,
    link_bash_into,
    require_shfmt,
    run_hook,
    run_hook_context,
    run_hook_payload,
    run_hook_reason,
    which_tool,
)

from ._shell_parse_expectations import (
    FILE_WORKAROUND,
    INVALID_BASH_CLAUSE,
    MAX_PARSE_BYTES,
    MODULE_OR_AWK_FAULT_CLAUSE,
    NO_SHFMT_CLAUSE,
    NO_SUBCOMMAND,
    NOT_LINKED_CLAUSE,
    OVERSIZE_CLAUSE,
    TOOL_FAULT_SENTENCE,
    TREE_WITH_AN_UNKNOWN_TYPE,
    TREE_WITHOUT_A_COMMAND,
    UNRECOGNIZED_TREE_CLAUSE,
    VALID_BASH_SENTENCE,
    copy_hook_beside_lib,
    path_with_stub_shfmt,
    path_without_python3_and_shfmt,
    path_without_shfmt,
    tree_real_shfmt_prints_for,
    unlisted_status_clause,
)
from ._shell_syntax_tree_runners import (
    FLAG_AND_PATH,
    RENAMED_FLAG,
    UNGUARDED_DIVERGENCE_MEMBERS,
    call_expr,
    file_tree,
    printed_record,
    shell_syntax_tree,
    stmt,
    tree_json,
)
from .conftest import (
    _DEFER_TO_ENGINEER_TEXT,
    _DIFFERENT_WORKTREE_HINT_TEXT,
    _ENFORCEMENT_EXPLANATION_TEXT,
    _GIT_WORKTREE_UNLOCK_TEXT,
    _NO_SESSION_IDENTITY_TEXT,
    _OPTED_IN_WORKTREE_SESSION_ID,
    _OPTOUT_DEFER_TO_ENGINEER_TEXT,
    _STRAY_MARKER_ENGINEER_DECISION_TEXT,
    _STRAY_MARKER_UNTRACKED_TEXT,
    _WORKTREE_CREATE_CALL_TEXT,
    _build_harness_lock_reason,
    _dead_holder_deny_text,
    _dead_pid,
    _guard_lock_file_bytes,
    _held_by_live_process_deny_text,
    _live_claude_session_deny_text,
    _locked_file_bytes,
    _names_optout_outside_the_deferral,
    _names_unlock_outside_the_deferral,
    _quoted_unlock_command,
    _seed_session,
    _set_worktree_required,
    _worktree_lock_file,
    _worktree_lock_reason,
    _write_repo_optout,
    move_git_dir,
)

WORKTREE_HOOK = HOOKS_DIR / "require-worktree-for-git-writes.sh"

# The text that names which rule denied, so a deny from a failed parse cannot pass a test of another rule.
MAIN_TREE_WRITE = "this write targets the MAIN working tree"
UNCERTAIN_CWD_WRITE = "is a write whose effective working directory cannot be safely determined"


def assert_denies(command, cwd, reason_fragment, **hook_options):
    reason = run_hook_reason(WORKTREE_HOOK, bash_input(command), cwd=cwd, **hook_options)
    assert reason is not None and reason_fragment in reason, reason


class TestRequireWorktreeForGitWrites:
    def test_no_sentinel_denies_push_by_default(self, non_opted_repo, isolated_home):
        assert_denies("git push origin main", non_opted_repo, MAIN_TREE_WRITE)

    def test_opted_in_main_tree_denies_commit(self, opted_in_repo):
        assert_denies("git commit -m foo", opted_in_repo, MAIN_TREE_WRITE)

    def test_opted_in_main_tree_denies_push(self, opted_in_repo):
        assert_denies("git push origin main", opted_in_repo, MAIN_TREE_WRITE)

    def test_opted_in_main_tree_denies_rebase(self, opted_in_repo):
        assert_denies("git rebase origin/main", opted_in_repo, MAIN_TREE_WRITE)

    def test_opted_in_main_tree_denies_reset(self, opted_in_repo):
        assert_denies("git reset --hard HEAD~1", opted_in_repo, MAIN_TREE_WRITE)

    def test_opted_in_main_tree_denies_checkout(self, opted_in_repo):
        assert_denies("git checkout main", opted_in_repo, MAIN_TREE_WRITE)

    def test_stray_untracked_marker_still_denies(self, stray_marker_repo, machine_optout_home):
        """GH-427: an untracked .claude/worktree-required still activates
        enforcement — this test locks that existence-based behavior in place;
        the fix for GH-427 is a deny-message hint, not a logic change.
        The `false` row turns the key off, so the marker alone must produce the deny."""
        assert_denies("git commit -m foo", stray_marker_repo, MAIN_TREE_WRITE)

    def test_stray_untracked_marker_deny_includes_hint(self, stray_marker_repo):
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=stray_marker_repo)
        assert reason is not None
        # The unique hint phrase, not a bare path substring — the boilerplate
        # deny text already mentions .claude/worktree-required twice regardless
        # of whether the hint fired, so that alone wouldn't prove the hint ran.
        assert _STRAY_MARKER_UNTRACKED_TEXT in reason

    def test_stray_untracked_marker_hint_survives_neither_timeout_nor_gtimeout_present(
        self, stray_marker_repo, tmp_path
    ):
        """Fail-open regression for _lib_stray_marker_hint's own _lib_capped
        git ls-files call: with neither binary present, the untracked-marker
        hint must still reach the deny reason rather than silently dropping
        out (see _stub_bin_without_timeout below for the PATH shape)."""
        stub_bin = self._stub_bin_without_timeout(tmp_path)
        reason = run_hook_reason(
            WORKTREE_HOOK,
            bash_input("git commit -m foo"),
            cwd=stray_marker_repo,
            extra_env={"PATH": str(stub_bin)},
        )
        assert reason is not None
        assert _STRAY_MARKER_UNTRACKED_TEXT in reason

    def test_committed_marker_deny_omits_stray_hint(self, opted_in_repo):
        """The hint is GH-427-specific noise for the normal committed case —
        a committed marker must not trigger it."""
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=opted_in_repo)
        assert reason is not None
        assert _STRAY_MARKER_UNTRACKED_TEXT not in reason
        assert "spawn an agent" not in reason
        assert "isolation" not in reason

    def test_staged_not_committed_marker_deny_omits_stray_hint(self, staged_marker_repo):
        """The hint's actual gate is index-tracked (git ls-files --error-unmatch),
        not HEAD-committed — a staged-but-uncommitted marker already satisfies it."""
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=staged_marker_repo)
        assert reason is not None
        assert _STRAY_MARKER_UNTRACKED_TEXT not in reason

    def test_default_enforcement_deny_omits_stray_hint(self, non_opted_repo, isolated_home):
        """Enforcement active through the worktree_required default alone (no repo-root
        .claude/worktree-required at all) must not surface the untracked-repo-
        sentinel hint — the hint's first check ([ -f repo-root marker ]) should
        short-circuit before ever reaching the git ls-files branch."""
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=non_opted_repo)
        assert reason is not None
        assert _STRAY_MARKER_UNTRACKED_TEXT not in reason

    def test_stray_marker_omitted_from_unrelated_deny_path(self, stray_marker_repo):
        """The hint is scoped to the 'not on read-only allowlist' deny site only
        — a stray marker present alongside an unrelated deny (unparseable git
        subcommand) must not pull the hint into that message too."""
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git -C /tmp"), cwd=stray_marker_repo)
        assert reason is not None
        assert NO_SUBCOMMAND in reason
        assert _STRAY_MARKER_UNTRACKED_TEXT not in reason
        assert "spawn an agent" not in reason
        assert "isolation" not in reason

    @pytest.mark.parametrize(
        "command",
        [
            "git status",
            "git log --oneline",
            "git diff HEAD~1",
            "git show HEAD",
            "git fetch origin",
            "git branch",
            "git rev-parse --show-toplevel",
            "git remote -v",
            "git blame file.txt",
        ],
    )
    def test_opted_in_main_tree_allows_readonly(self, isolated_home, opted_in_repo, command):
        assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=opted_in_repo) == "allow"

    def test_opted_in_chained_write_denies(self, opted_in_repo):
        """A read-only fragment followed by a write still denies — the
        write fragment alone is enough."""
        assert_denies("git status && git commit -m foo", opted_in_repo, MAIN_TREE_WRITE)

    def test_opted_in_chained_readonly_allows(self, isolated_home, opted_in_repo):
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("git status && git log --oneline"),
                cwd=opted_in_repo,
            )
            == "allow"
        )

    def test_opted_in_worktree_allows_commit(self, isolated_home, opted_in_with_worktree):
        _, worktree = opted_in_with_worktree
        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree) == "allow"

    def test_opted_in_worktree_allows_push(self, isolated_home, opted_in_with_worktree):
        _, worktree = opted_in_with_worktree
        assert run_hook(WORKTREE_HOOK, bash_input("git push origin feature"), cwd=worktree) == "allow"

    def test_non_git_command_allowed(self, isolated_home, opted_in_repo):
        assert run_hook(WORKTREE_HOOK, bash_input("ls -la"), cwd=opted_in_repo) == "allow"

    def test_outside_git_repo_allowed(self, tmp_path, isolated_home):
        """Not in a git repo — nothing to enforce."""
        non_repo = tmp_path / "not-a-repo"
        non_repo.mkdir()
        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=non_repo) == "allow"

    def test_git_dash_C_flag_stripped(self, opted_in_repo):
        """`git -C /tmp commit` should parse as `commit` — flag and path stripped."""
        assert_denies("git -C /tmp commit -m foo", opted_in_repo, "targets a working directory outside this repository")

    def test_git_no_pager_log_allowed(self, isolated_home, opted_in_repo):
        """`git --no-pager log` parses as `log` — flag stripped."""
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("git --no-pager log"),
                cwd=opted_in_repo,
            )
            == "allow"
        )

    def test_parse_failure_denies(self, opted_in_repo):
        """Fail-closed: if we can't identify the subcommand, deny with a
        recognizable reason (distinguishable from an allowlist miss)."""
        result = subprocess.run(
            [str(WORKTREE_HOOK)],
            input=json.dumps(bash_input("git -C /tmp")),
            capture_output=True,
            text=True,
            cwd=opted_in_repo,
            check=False,
        )
        assert result.stdout.strip(), "expected a deny verdict"
        payload = json.loads(result.stdout)
        assert payload["hookSpecificOutput"]["permissionDecision"] == "deny"
        assert NO_SUBCOMMAND in payload["hookSpecificOutput"]["permissionDecisionReason"]

    def test_worktree_add_allowed_on_main_tree(self, opted_in_repo):
        """`git worktree add` is the bootstrap for this whole mechanism.
        Denying it would strand users whose only escape hatch is creating
        a worktree from the main tree. Explicitly allowlisted."""
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("git worktree add .claude/worktrees/feature -b feature"),
                cwd=opted_in_repo,
            )
            == "allow"
        )

    def test_git_config_denied_on_main_tree(self, opted_in_repo):
        """`git config` can install malicious aliases, pagers, credential
        helpers that execute arbitrary code on next git invocation. Not
        safe as 'read-only' even though it doesn't touch the working tree."""
        assert_denies("git config --get user.email", opted_in_repo, MAIN_TREE_WRITE)

    def test_env_prefix_command_denied(self, opted_in_repo):
        """`env FOO=1 git commit` — after-git strip still yields `commit`."""
        assert_denies("env FOO=1 git commit -m foo", opted_in_repo, MAIN_TREE_WRITE)

    def test_sudo_prefix_command_denied(self, opted_in_repo):
        """Sudo prefix doesn't change subcommand extraction."""
        assert_denies("sudo git commit -m foo", opted_in_repo, MAIN_TREE_WRITE)

    def test_pipe_readonly_allowed(self, isolated_home, opted_in_repo):
        """Pipe-chained read-only commands pass; each fragment parsed separately."""
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("git log --oneline | grep foo"),
                cwd=opted_in_repo,
            )
            == "allow"
        )

    def test_pipe_then_write_denied(self, opted_in_repo):
        """A write after a pipe+&& is still caught — pipe and && both split."""
        assert_denies("git status | head && git commit -m x", opted_in_repo, MAIN_TREE_WRITE)

    def test_background_write_denied(self, opted_in_repo):
        assert_denies("git push &", opted_in_repo, MAIN_TREE_WRITE)

    def test_empty_command_allowed(self, isolated_home, opted_in_repo):
        assert run_hook(WORKTREE_HOOK, bash_input(""), cwd=opted_in_repo) == "allow"

    def test_whitespace_only_command_allowed(self, isolated_home, opted_in_repo):
        assert run_hook(WORKTREE_HOOK, bash_input("   "), cwd=opted_in_repo) == "allow"

    def test_git_dash_c_inline_config_allowed(self, isolated_home, opted_in_repo):
        """`git -c key=val log` — the -c inline config flag consumes the
        next word; subcommand `log` is on the allowlist."""
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("git -c user.email=t@example.invalid log"),
                cwd=opted_in_repo,
            )
            == "allow"
        )

    def test_git_dir_flag_allowed(self, isolated_home, opted_in_repo):
        """`git --git-dir /tmp/.git log` — --git-dir consumes next word."""
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("git --git-dir /tmp/.git log"),
                cwd=opted_in_repo,
            )
            == "allow"
        )

    def test_sentinel_as_directory_does_not_override_optout(self, tmp_path, isolated_home):
        """`-f` is false for directories, so a directory at
        .claude/worktree-required is no sentinel. A real sentinel would
        override the opt-out, so the allow proves the directory does not count."""
        repo = tmp_path / "weird"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
        (repo / ".claude").mkdir()
        (repo / ".claude" / "worktree-required").mkdir()
        _write_repo_optout(repo)
        (repo / "f.txt").write_text("x\n")
        subprocess.run(["git", "add", "."], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)
        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=repo) == "allow"

    def test_malformed_json_stdin_denies(self, opted_in_repo):
        """jq parse failure → fail-closed deny. We skip `run_hook` and feed
        raw non-JSON directly."""
        result = subprocess.run(
            [str(WORKTREE_HOOK)],
            input="this is not JSON at all{",
            capture_output=True,
            text=True,
            cwd=opted_in_repo,
            check=False,
        )
        assert result.stdout.strip(), "expected a deny verdict on malformed JSON"
        payload = json.loads(result.stdout)
        assert payload["hookSpecificOutput"]["permissionDecision"] == "deny"
        assert "could not parse tool-input JSON" in payload["hookSpecificOutput"]["permissionDecisionReason"]

    def test_git_dir_env_var_does_not_bypass(self, opted_in_repo):
        """GIT_DIR=/anything/worktrees/x must NOT make the main tree look
        like a linked worktree. The hook unsets GIT_DIR defensively."""
        env = {**os.environ, "GIT_DIR": "/tmp/fake/worktrees/spoofed"}
        result = subprocess.run(
            [str(WORKTREE_HOOK)],
            input=json.dumps(bash_input("git commit -m foo")),
            capture_output=True,
            text=True,
            cwd=opted_in_repo,
            env=env,
            check=False,
        )
        assert result.stdout.strip(), "expected deny despite GIT_DIR spoof"
        payload = json.loads(result.stdout)
        assert payload["hookSpecificOutput"]["permissionDecision"] == "deny"
        assert MAIN_TREE_WRITE in payload["hookSpecificOutput"]["permissionDecisionReason"]

    def test_non_bash_tool_allowed(self, opted_in_repo):
        """Edit tool inputs have no .tool_input.command — hook no-ops."""
        assert run_hook(WORKTREE_HOOK, edit_input("/tmp/foo.txt"), cwd=opted_in_repo) == "allow"

    # -- Word-boundary false-positive regression ----------------------------
    # Regression: the hook originally used `*git*` substring checks that
    # matched `.github`, `.gitignore`, `github.com`, and similar, blocking
    # harmless `ls .github/workflows/` reads. The fix requires `git` to
    # appear as a command word (bounded by non-alnum or string edges),
    # and each fragment must have a word equal to `git` or ending in
    # `/git` to be treated as a git invocation.

    @pytest.mark.parametrize(
        "command",
        [
            "ls .github/workflows/",
            "cat .gitignore",
            "grep -r github.com /src",
            "find . -name '*.git'",
            "./git-foo",
            "gitk master",
        ],
        ids=[
            "ls-dotgithub",
            "cat-dotgitignore",
            "grep-githubcom",
            "find-dotgit",
            "git-foo-extension",
            "gitk-alnum-trailing",
        ],
    )
    def test_git_substring_in_non_git_command_allowed(self, isolated_home, opted_in_repo, command):
        """Commands that mention `git` only as a path/URL/prefix substring
        must not be treated as git invocations. `gitk` pins the regex's
        both-sides non-alnum requirement — a change that only kept the
        leading boundary would regress this case."""
        assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=opted_in_repo) == "allow"

    def test_chained_dotgithub_read_and_git_log_allowed(self, isolated_home, opted_in_repo):
        """Read-only fragment touching `.github` followed by a read-only
        git command: both fragments must resolve correctly."""
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("ls .github/workflows/ && git log --oneline"),
                cwd=opted_in_repo,
            )
            == "allow"
        )

    def test_chained_dotgitignore_read_and_git_commit_denied(self, opted_in_repo):
        """Fragment mentioning `.gitignore` must not mask a real `git
        commit` in a later fragment."""
        assert_denies("cat .gitignore && git commit -m x", opted_in_repo, MAIN_TREE_WRITE)

    def test_git_log_with_dotgithub_path_arg_allowed(self, isolated_home, opted_in_repo):
        """Real read-only git command whose arguments reference a `.github`
        path must still parse as its subcommand — `git log -- .github/...`
        is `log`, not denied."""
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("git log -- .github/workflows/tests.yml"),
                cwd=opted_in_repo,
            )
            == "allow"
        )

    def test_git_dash_C_readonly_ignores_cwd(self, isolated_home, opted_in_repo):
        """`git -C /tmp log` is a read — the allowlist governs regardless of
        cwd, so an out-of-repo -C target on a read is still allowed. Pins
        that reads never enter cwd/-C resolution at all."""
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("git -C /tmp log"),
                cwd=opted_in_repo,
            )
            == "allow"
        )

    def test_readonly_with_unresolved_dash_C_still_allows(self, isolated_home, opted_in_repo):
        """`git -C "$VAR" log` — the allowlist check must run BEFORE any
        c_status check, so an UNRESOLVED -C on a read still allows. Pins
        the branch order: a future refactor that checks c_status first
        would start denying legitimate reads like this one, and only this
        test (not the sibling literal-`-C` test above) would catch it."""
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input('git -C "$VAR" log'),
                cwd=opted_in_repo,
            )
            == "allow"
        )

    def test_subcommand_dash_C_is_not_global_flag(self, opted_in_repo):
        """`git commit -C HEAD` uses -C as commit's reuse-message flag, not
        the global working-dir flag — the parser must not treat it as a
        cwd-relocating -C, so this denies as a plain main-tree write."""
        assert_denies("git commit -C HEAD", opted_in_repo, MAIN_TREE_WRITE)

    def test_cd_worktree_amp_git_commit_allowed_from_main_tree(self, isolated_home, opted_in_repo, tmp_path):
        """`cd <worktree> && git commit` from a MAIN-tree session — the
        literal cd resolves cleanly to a linked worktree, so the write is
        allowed. This is the headline flip: the old hook blanket-denied
        every `cd ... && git ...` chain regardless of where it led."""
        worktree = tmp_path / "feature-tree"
        subprocess.run(
            ["git", "worktree", "add", str(worktree), "-b", "feature-flip"],
            cwd=opted_in_repo,
            check=True,
            capture_output=True,
        )
        _seed_session(isolated_home, "cd-worktree-amp-commit-session")
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input(f"cd {worktree} && git commit -m foo"),
                cwd=opted_in_repo,
            )
            == "allow"
        )

    def test_cd_expansion_target_denies_write(self, opted_in_repo):
        """`cd "$REPO" && git commit` — the parse never expands $VAR, so the cd
        target is unknown. The write must deny rather than silently keep
        judging at the stale session cwd."""
        assert_denies('cd "$REPO" && git commit -m foo', opted_in_repo, UNCERTAIN_CWD_WRITE)

    def test_cd_tilde_target_denies_write(self, opted_in_repo):
        """`cd ~/repo && git commit` — tilde is never expanded by the
        parse either; same unresolved-target deny as $VAR."""
        assert_denies("cd ~/repo && git commit", opted_in_repo, UNCERTAIN_CWD_WRITE)

    def test_dash_C_var_target_denies_write(self, opted_in_repo):
        """`git -C "$VAR" reset` — an unresolved global -C value must deny
        the write outright, not fall back to the session cwd (falling back
        would silently ignore a flag that genuinely retargets git)."""
        assert_denies('git -C "$VAR" reset --hard', opted_in_repo, UNCERTAIN_CWD_WRITE)

    def test_multiple_dash_C_flags_deny_write(self, opted_in_repo):
        """`git -C /a -C /b commit` — more than one global -C is ambiguous
        about which path git actually resolves against; deny rather than
        pick one."""
        assert_denies("git -C /a -C /b commit", opted_in_repo, UNCERTAIN_CWD_WRITE)

    def test_subshell_cd_does_not_relocate_write(self, opted_in_repo, tmp_path):
        """`(cd <worktree>) && git commit` from a main-tree session — the
        cd is scoped to the subshell and never affects the parent shell's
        cwd, so the write still runs (and is judged) at the main tree."""
        worktree = tmp_path / "feature-tree"
        subprocess.run(
            ["git", "worktree", "add", str(worktree), "-b", "feature-subshell"],
            cwd=opted_in_repo,
            check=True,
            capture_output=True,
        )
        assert_denies(f"(cd {worktree}) && git commit -m foo", opted_in_repo, UNCERTAIN_CWD_WRITE)

    def test_command_substitution_write_denied_on_main_tree(self, opted_in_repo):
        """`$(git reset --hard)` on the main tree — a write reached only
        through command substitution is denied outright, regardless of
        session cwd, since nothing inside the group can be trusted to have
        relocated it."""
        assert_denies("$(git reset --hard)", opted_in_repo, UNCERTAIN_CWD_WRITE)

    def test_or_chain_write_denied(self, opted_in_repo):
        """`cd /bad || git commit` — a write reached via `||` is denied
        regardless of whether the preceding cd would have succeeded or
        failed in a real shell; the parser cannot evaluate that condition,
        so it refuses to guess rather than allow."""
        assert_denies("cd /bad || git commit -m foo", opted_in_repo, UNCERTAIN_CWD_WRITE)

    def test_backgrounded_cd_write_denied(self, opted_in_repo, tmp_path):
        """`cd <worktree> & git push` — the cd is backgrounded (forks a
        subshell that never changes the parent shell's cwd), so the write
        actually runs at the real, unrelocated shell cwd. Verified bypass:
        `bash -c 'cd /tmp & pwd; wait'` prints the original directory, not
        the cd target. Denied regardless of the (wrongly-threaded) cwd."""
        worktree = tmp_path / "feature-tree"
        subprocess.run(
            ["git", "worktree", "add", str(worktree), "-b", "feature-bg"],
            cwd=opted_in_repo,
            check=True,
            capture_output=True,
        )
        assert_denies(f"cd {worktree} & git push", opted_in_repo, UNCERTAIN_CWD_WRITE)

    def test_delimiter_injection_in_subcommand_denied(self, opted_in_repo):
        """A quoted git subcommand token containing an embedded tab/newline
        that spells out a fake CD record (`CD\\t<real-worktree>\\t;\\t0`)
        must not spoof `running_cwd` for a later real write in the same
        command — a confirmed live bypass before the parser guarded the
        subcommand field the same way it already guarded cd-target/-C."""
        assert_denies('git "status\nCD\t/some/real/worktree\t;\t0"\ngit reset --hard', opted_in_repo, NO_SUBCOMMAND)

    def test_time_wrapper_write_still_caught(self, opted_in_repo):
        """`time git commit` — the parse reads the command inside the `time`
        clause, so the keyword in front of it doesn't hide the write."""
        assert_denies("time git commit -m foo", opted_in_repo, MAIN_TREE_WRITE)

    def test_heredoc_prose_mentioning_git_allowed(self, isolated_home, opted_in_repo):
        """A heredoc body that merely mentions `git commit` in prose is not
        a real invocation — the syntax tree holds the body as heredoc text,
        so this allows instead of denying on a phantom match."""
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("cat <<EOF\nthis mentions git commit but is prose\nEOF"),
                cwd=opted_in_repo,
            )
            == "allow"
        )

    def test_quoted_prose_mentioning_git_allowed(self, isolated_home, opted_in_repo):
        """`echo "git subcommands are neat"` — the quoted argument
        is one word, which can never equal the bare word `git`,
        so this is not treated as a git invocation."""
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input('echo "git subcommands are neat"'),
                cwd=opted_in_repo,
            )
            == "allow"
        )

    def test_readonly_allowlist_additions_allowed(self, isolated_home, opted_in_repo):
        """The allowlist completion (merge-base, symbolic-ref, diff-tree,
        grep, ...) added to close the 157-FP read-only bucket."""
        for command in (
            "git merge-base HEAD origin/main",
            "git symbolic-ref HEAD",
            "git diff-tree HEAD~1 HEAD",
            "git grep foo",
        ):
            assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=opted_in_repo) == "allow", command

    def test_python3_absent_denies(self, opted_in_repo, tmp_path):
        """Toolchain failure (python3 missing from PATH) must fail closed —
        this is a gate, not an advisory nudge, unlike nudge-error-mode-
        analysis.sh's fail-open python3 handling. PATH is replaced entirely
        with a stub directory containing only symlinks to the other tools
        this hook's code path actually invokes before ever reaching the
        python3 check (`cat` via _lib_parse_tool_input_or_deny, `dirname`,
        `git`, `jq`, `timeout`), plus `shfmt` so python3 is
        the only parse tool missing. Mirrors
        test_lib.py's pytest.skip precedent: skip (don't silently
        under-symlink) when a required tool isn't found on the test machine."""
        require_shfmt()
        stub_bin = tmp_path / "_stub_bin"
        stub_bin.mkdir()
        for tool in ("cat", "dirname", "git", "jq", "shfmt", "timeout"):
            real_path = which_tool(tool)
            if not real_path:
                pytest.skip(f"{tool} not found in PATH")
            (stub_bin / tool).symlink_to(real_path)
        link_bash_into(stub_bin)
        reason = run_hook_reason(
            WORKTREE_HOOK,
            bash_input("git commit -m foo"),
            cwd=opted_in_repo,
            extra_env={"PATH": str(stub_bin)},
        )
        assert reason is not None
        assert "python3" in reason
        assert _ENFORCEMENT_EXPLANATION_TEXT in reason
        assert _OPTOUT_DEFER_TO_ENGINEER_TEXT in reason
        assert not _names_optout_outside_the_deferral(reason, tmp_path)

    def test_shfmt_absent_denies_a_git_command_and_allows_another(self, opted_in_repo, isolated_home, tmp_path):
        path = path_without_shfmt(tmp_path / "_farm")

        reason = run_hook_reason(
            WORKTREE_HOOK, bash_input("git status"), cwd=opted_in_repo, extra_env={"PATH": path}
        )

        assert reason is not None
        assert f"{NO_SHFMT_CLAUSE}. {TOOL_FAULT_SENTENCE}" in reason
        assert run_hook(WORKTREE_HOOK, bash_input("ls -la"), cwd=opted_in_repo, extra_env={"PATH": path}) == "allow"

    def test_shfmt_absent_allows_under_the_repo_optout(self, repo_with_optout, isolated_home, tmp_path):
        path = path_without_shfmt(tmp_path / "_farm")

        outcome = run_hook(
            WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=repo_with_optout, extra_env={"PATH": path}
        )

        assert outcome == "allow"

    def test_python3_and_shfmt_both_absent_denies_naming_python3(self, opted_in_repo, tmp_path):
        path = path_without_python3_and_shfmt(tmp_path / "_farm")

        reason = run_hook_reason(
            WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=opted_in_repo, extra_env={"PATH": path}
        )

        assert reason is not None
        assert "python3 is required" in reason
        assert NO_SHFMT_CLAUSE not in reason

    def _stub_bin_with_python3_parser_exit(self, tmp_path, parser_exit_code, parser_records=None):
        """Stub PATH whose `python3` exits `parser_exit_code` when asked to run
        the projection module (or runs the real interpreter when the code is
        None), with the other tools this hook's main-tree path invokes
        symlinked in like test_python3_absent_denies, except the capping binary is optional.
        A `parser_records` text is printed to stdout before the exit, as the module's records."""
        require_shfmt()
        stub_bin = tmp_path / "_stub_bin"
        stub_bin.mkdir()
        for tool in ("cat", "dirname", "git", "jq", "shfmt"):
            real_path = which_tool(tool)
            if not real_path:
                pytest.skip(f"{tool} not found in PATH")
            (stub_bin / tool).symlink_to(real_path)
        # Optional: _lib_capped runs the parser uncapped when neither capping binary is on PATH.
        for capping_binary in ("timeout", "gtimeout"):
            real_capping_binary = shutil.which(capping_binary)
            if real_capping_binary:
                (stub_bin / capping_binary).symlink_to(real_capping_binary)
        link_bash_into(stub_bin)
        # A PATH `python3` may be a version-manager shim that cannot run from this narrowed PATH.
        real_python3 = sys.executable
        if parser_exit_code is None:
            (stub_bin / "python3").symlink_to(real_python3)
        else:
            print_records = ""
            if parser_records is not None:
                records_file = tmp_path / "_parser_records"
                records_file.write_text(parser_records)
                # Drains stdin first: under the hook's pipefail an unread pipe could fail the hook's `printf`.
                print_records = f'cat >/dev/null; cat "{records_file}"; '
            python3_stub = stub_bin / "python3"
            python3_stub.write_text(
                f'#!/bin/sh\ncase "$*" in *shell-syntax-tree.py*) {print_records}exit {parser_exit_code} ;; esac\n'
                f'exec "{real_python3}" "$@"\n'
            )
            python3_stub.chmod(0o755)
        return stub_bin

    @pytest.mark.parametrize(
        ("parser_exit_code", "clause"),
        [
            (1, unlisted_status_clause(1)),
            (2, MODULE_OR_AWK_FAULT_CLAUSE),
            (5, UNRECOGNIZED_TREE_CLAUSE),
        ],
        ids=["exit-1", "exit-2", "exit-5"],
    )
    def test_python3_present_but_parser_exits_abnormally_denies_a_read(
        self, opted_in_repo, tmp_path, parser_exit_code, clause
    ):
        """A python3 that is present but whose module exits nonzero (a below-floor
        interpreter, for one) must fail closed, even for a read command that
        the gate would have allowed."""
        stub_bin = self._stub_bin_with_python3_parser_exit(tmp_path, parser_exit_code=parser_exit_code)
        reason = run_hook_reason(
            WORKTREE_HOOK,
            bash_input("git status"),
            cwd=opted_in_repo,
            extra_env={"PATH": str(stub_bin)},
        )
        assert reason is not None
        assert f"{clause}. {TOOL_FAULT_SENTENCE}" in reason
        assert _ENFORCEMENT_EXPLANATION_TEXT in reason
        assert _OPTOUT_DEFER_TO_ENGINEER_TEXT in reason
        assert not _names_optout_outside_the_deferral(reason, tmp_path)

    @pytest.mark.parametrize(
        ("parser_record_fields", "site_phrase"),
        [
            (["GIT", "commit", "", "BOGUS", "", "0"], "carries an unrecognized -C status"),
            (["BOGUS", "ignored"], "received an unrecognized record type"),
        ],
        ids=["unrecognized-c-status", "unrecognized-record-type"],
    )
    def test_parser_record_the_hook_cannot_judge_denies_deferring_the_optout_to_the_engineer(
        self, opted_in_repo, tmp_path, parser_record_fields, site_phrase
    ):
        """A parser that exits 0 but prints a record this hook does not know how to judge must fail closed.
        The record is `\\x1f`-separated, as the parser emits it."""
        stub_bin = self._stub_bin_with_python3_parser_exit(
            tmp_path, parser_exit_code=0, parser_records=printed_record(*parser_record_fields) + "\n"
        )
        reason = run_hook_reason(
            WORKTREE_HOOK,
            bash_input("git status"),
            cwd=opted_in_repo,
            extra_env={"PATH": str(stub_bin)},
        )
        assert reason is not None
        assert site_phrase in reason
        assert _ENFORCEMENT_EXPLANATION_TEXT in reason
        assert _OPTOUT_DEFER_TO_ENGINEER_TEXT in reason
        assert not _names_optout_outside_the_deferral(reason, tmp_path)

    def test_python3_present_and_parser_succeeds_allows_the_same_read(self, opted_in_repo, tmp_path, isolated_home):
        """Allow path paired with the deny above: the same stub PATH and command,
        with the parser exiting normally."""
        stub_bin = self._stub_bin_with_python3_parser_exit(tmp_path, parser_exit_code=None)
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("git status"),
                cwd=opted_in_repo,
                extra_env={"PATH": str(stub_bin)},
            )
            == "allow"
        )

    def test_run_hook_payload_returns_deny_stand_in_on_exit_2(self, tmp_path):
        """run_hook_payload returns {"permissionDecision": "deny"} as a
        stand-in on any exit-2/empty-stdout subprocess, not a real
        deny-JSON parse."""
        script = tmp_path / "exit_2.sh"
        script.write_text("#!/bin/bash\nexit 2\n")
        script.chmod(0o755)
        assert run_hook_payload(script, {}) == {"permissionDecision": "deny"}

    def _stub_bin_without_timeout(self, tmp_path):
        """Stub PATH with only the binaries this hook's code path invokes
        (`cat`/`jq` via _lib.sh's JSON parsing, `dirname` to locate
        the projection module, `git`, `shfmt` and `python3` for the parse,
        `ps` and `tr` for _lib_worktree_collision_guard's session-identity
        ancestor walk on the worktree-allow path, `bash` for the guard's own
        noclobber lock-acquisition write), omitting both timeout(1) and
        gtimeout(1). Mirrors test_python3_absent_denies's shape; skips (does
        not silently under-symlink) when a needed real binary is itself
        absent."""
        require_shfmt()
        stub_bin = tmp_path / "_stub_bin"
        stub_bin.mkdir()
        for tool in ("bash", "cat", "dirname", "git", "jq", "ps", "python3", "shfmt", "tr"):
            real_path = which_tool(tool)
            if not real_path:
                pytest.skip(f"{tool} not found in PATH")
            (stub_bin / tool).symlink_to(real_path)
        return stub_bin

    def test_main_tree_write_denies_when_neither_timeout_nor_gtimeout_present(
        self, opted_in_repo, tmp_path
    ):
        """Fail-open regression: with neither binary present, _lib_capped
        runs the git/shfmt/python3 calls uncapped (see _lib.sh) rather than
        silently skipping — the gate must still catch a main-tree write."""
        stub_bin = self._stub_bin_without_timeout(tmp_path)
        assert_denies("git commit -m foo", opted_in_repo, MAIN_TREE_WRITE, extra_env={"PATH": str(stub_bin)})

    def test_worktree_write_allowed_when_neither_timeout_nor_gtimeout_present(
        self, opted_in_repo, tmp_path, isolated_home
    ):
        """Companion allow case for the deny above: under the same PATH, a
        write that legitimately resolves to a linked worktree must still
        pass — without this, a fallback branch that always returns nonzero
        would masquerade as a working gate. Exercises the full parse path
        (shfmt and python3 parse, cd resolution, effective-cwd rev-parse).

        Seeds an explicit session because this path also runs
        _lib_worktree_collision_guard, whose _lib_resolve_claude_pid needs
        a session file in this subprocess's real process ancestry — not
        guaranteed under CI or a backgrounded test runner."""
        worktree = tmp_path / "feature-tree"
        subprocess.run(
            ["git", "worktree", "add", str(worktree), "-b", "feature-flip"],
            cwd=opted_in_repo,
            check=True,
            capture_output=True,
        )
        _seed_session(isolated_home, "worktree-allow-timeout-fallback-session")
        stub_bin = self._stub_bin_without_timeout(tmp_path)
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input(f"cd {worktree} && git commit -m foo"),
                cwd=opted_in_repo,
                home=isolated_home,
                extra_env={"PATH": str(stub_bin)},
            )
            == "allow"
        )

    # -- Worktree-cwd bypass: chained cd to main tree from worktree session --
    # Regression: a session whose persisted cwd is a linked worktree could run
    # `cd /main-repo && git merge ...` and bypass the hook — the hook read the
    # persisted cwd (worktree shape → exit 0) before ever inspecting the
    # command. The relocation-aware fast path only skips the parser when the
    # command has no cd/-C/group token at all, so any `cd`-containing command
    # still gets threaded — the write here resolves to the main tree and is
    # denied there, not via a blanket deny of every chained cd.

    def test_worktree_cwd_chained_cd_to_main_merge_denied(self, opted_in_with_worktree):
        """Bug regression: persisted cwd = worktree, `cd /main && git merge`
        must be denied — the hook cannot tell the git op runs on the main tree."""
        opted_in_repo, worktree = opted_in_with_worktree
        assert_denies(f"cd {str(opted_in_repo)} && git merge feature", worktree, MAIN_TREE_WRITE)

    def test_worktree_cwd_chained_cd_to_main_push_denied(self, opted_in_with_worktree):
        """Persisted cwd = worktree, `cd /main && git push` → denied."""
        opted_in_repo, worktree = opted_in_with_worktree
        assert_denies(f"cd {str(opted_in_repo)} && git push origin main", worktree, MAIN_TREE_WRITE)

    def test_worktree_cwd_chained_cd_semicolon_denied(self, opted_in_with_worktree):
        """`;` chain operator — same bypass shape, same denial."""
        opted_in_repo, worktree = opted_in_with_worktree
        assert_denies(f"cd {str(opted_in_repo)}; git merge feature", worktree, MAIN_TREE_WRITE)

    def test_worktree_cwd_chained_cd_or_denied(self, opted_in_with_worktree):
        """`||` chain operator — same bypass shape, same denial."""
        opted_in_repo, worktree = opted_in_with_worktree
        assert_denies(f"cd {str(opted_in_repo)} || git merge feature", worktree, UNCERTAIN_CWD_WRITE)

    def test_worktree_cwd_chained_cd_readonly_allowed(self, isolated_home, opted_in_with_worktree):
        """Intentional flip from the old blanket cd-chain deny: a READ is
        cwd-independent regardless of where the cd resolves, so
        `cd <main> && git status` from a worktree session now allows. Only
        writes need the effective-cwd resolution that denies the sibling
        `git merge`/`git push` tests above."""
        opted_in_repo, worktree = opted_in_with_worktree
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input(f"cd {str(opted_in_repo)} && git status"),
                cwd=worktree,
            )
            == "allow"
        )

    def test_worktree_cwd_plain_git_still_allowed(self, isolated_home, opted_in_with_worktree):
        """No inline cd — hook reads the worktree-persisted cwd and allows."""
        _, worktree = opted_in_with_worktree
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("git merge feature"),
                cwd=worktree,
            )
            == "allow"
        )

    def test_worktree_cwd_chain_without_cd_still_allowed(self, isolated_home, opted_in_with_worktree):
        """Non-cd chain from worktree — no inline cd, so hook reads persisted
        cwd (worktree) and allows."""
        _, worktree = opted_in_with_worktree
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("git status && git log --oneline"),
                cwd=worktree,
            )
            == "allow"
        )

    # The main-tree deny message points at worktree-ensure.sh, whose call form
    # takes the branch name inside single quotes (GH-1234).

    @staticmethod
    def _script_call_from_reason(reason):
        """The `<path>/worktree-ensure.sh '<branch>'` call embedded in the main-tree deny reason."""
        match = re.search(r"\S*worktree-ensure\.sh '[^']*'", reason)
        assert match, f"deny reason has no worktree-ensure.sh call: {reason!r}"
        return match.group(0)

    def test_main_tree_deny_points_at_worktree_ensure_script(self, isolated_home, opted_in_repo):
        """GH-1234: the main-tree deny names the one script that creates or finds a
        worktree, with the missing-script remedy and the branch-name character set.
        The creation command lives only in the script."""
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=opted_in_repo)

        assert reason is not None
        assert self._script_call_from_reason(reason) == _WORKTREE_CREATE_CALL_TEXT
        assert "install.sh" in reason
        assert "ASCII letters, digits, ., _, / and -" in reason
        assert "worktree add" not in reason

    def test_main_tree_deny_names_timeout_parameter_not_a_command_prefix(self, isolated_home, opted_in_repo):
        """GH-1234: the hint tells the agent to set the Bash tool's timeout parameter. The
        reading "with the Bash tool's maximum timeout" invites a `timeout N <path>` prefix,
        which the reviewer gate's command-word match does not see."""
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=opted_in_repo)

        assert reason is not None
        assert "timeout parameter" in reason
        assert "with the Bash tool's maximum timeout" not in reason

    @pytest.mark.parametrize(
        "branch",
        ["GH-1/new", "GH-1/fix-git-hooks"],
        ids=["no-git-word-takes-fast-path", "git-inside-a-word-reaches-parser"],
    )
    def test_main_tree_deny_script_call_is_allowed_on_main_tree(self, isolated_home, opted_in_repo, branch):
        """GH-1234: the call the main-tree deny teaches, with the branch filled in, is itself
        allowed from the main root, so following the hint never strands the session. The first
        name has no `git` word and takes the gate's fast path. The second has one, so it reaches
        the parser."""
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=opted_in_repo)
        assert reason is not None
        call = self._script_call_from_reason(reason).replace("<branch>", branch)

        assert run_hook(WORKTREE_HOOK, bash_input(call), cwd=opted_in_repo) == "allow"

    @pytest.mark.parametrize("route", ["direct", "cd_to_main_first"])
    def test_main_tree_deny_script_call_is_allowed_from_linked_worktree(
        self, isolated_home, opted_in_with_worktree, route
    ):
        """GH-1234: the taught call for a branch with a `git` word inside a name is allowed from a
        linked-worktree session, both directly and behind the `cd <main> &&` prefix that reached the
        deny. The `cd` route is where the parser and its allowlist run."""
        main_root, worktree = opted_in_with_worktree
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=main_root)
        assert reason is not None
        call = self._script_call_from_reason(reason).replace("<branch>", "GH-1/fix-git-hooks")
        command = call if route == "direct" else f"cd {main_root} && {call}"

        assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=worktree) == "allow"

    @pytest.mark.parametrize("branch", ["git", "GH-7/git"], ids=["bare-git", "ends-in-slash-git"])
    def test_main_tree_deny_script_call_with_branch_named_git_is_denied_as_sentinel(
        self, isolated_home, opted_in_repo, branch
    ):
        """Known limitation: the gate reads a word that is `git` or ends in `/git` as a git command,
        so such a branch name gets the SENTINEL deny, whose remedy is to rewrite the command, wherever
        the session runs. SKILL.md tells the agent to rename such a branch."""
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=opted_in_repo)
        assert reason is not None
        call = self._script_call_from_reason(reason).replace("<branch>", branch)

        sentinel_reason = run_hook_reason(WORKTREE_HOOK, bash_input(call), cwd=opted_in_repo)

        assert sentinel_reason is not None
        assert "rewrite the command more simply" in sentinel_reason
        assert NO_SUBCOMMAND in sentinel_reason
        assert "worktree-ensure.sh" not in sentinel_reason
        assert "EnterWorktree" not in sentinel_reason

    @pytest.mark.parametrize(
        ("command", "session"),
        [
            ("diff <(git show HEAD:README.md) README.md", "main-tree"),
            ("git diff | tee >(wc -l)", "main-tree"),
            ('f=$(git ls-files); echo "$f"', "main-tree"),
            ("diff <(git show HEAD:README.md) README.md", "linked-worktree"),
        ],
        ids=[
            "input-substitution",
            "output-substitution",
            "closer-fused-with-a-semicolon",
            "linked-worktree-session",
        ],
    )
    def test_git_read_inside_a_substitution_is_allowed(self, isolated_home, request, command, session):
        """A linked-worktree session reaches the parse through the command's `(`, whatever the lock."""
        if session == "main-tree":
            session_cwd = request.getfixturevalue("opted_in_repo")
        else:
            _main_root, session_cwd = request.getfixturevalue("opted_in_with_worktree")

        assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=session_cwd) == "allow"

    def test_write_in_a_case_item_denied_on_main_tree(self, opted_in_repo):
        assert_denies("case x in a) git commit -m y ;; esac", opted_in_repo, MAIN_TREE_WRITE)


class TestGitVersionLiteral:
    """Only the exact token pair `git --version` is allowed past the flags-only SENTINEL deny.

    The `session_cwd` allow rows and the `git -v` control run in the main tree, an
    unlocked linked worktree and a linked worktree locked by a live foreign session,
    because the latter two reach the parse only after the fast path declines.
    The stays-unlocked row runs in the unlocked worktree only. The substitution
    row and the other deny rows run in the main tree only.
    """

    @pytest.fixture(params=["main-tree", "unlocked-worktree", "foreign-locked-worktree"])
    def session_cwd(self, request, isolated_home):
        if request.param == "main-tree":
            return request.getfixturevalue("opted_in_repo")
        _, worktree = request.getfixturevalue("opted_in_with_worktree")
        if request.param == "foreign-locked-worktree":
            _lock_worktree(worktree, f"claude-code pid {request.getfixturevalue('live_pid')}")
        return worktree

    @pytest.mark.parametrize(
        "command",
        [
            "git --version",
            "git --version | head -1",
            "git --version && git status",
        ],
        ids=["version", "version-piped-to-head", "version-then-status"],
    )
    def test_git_version_literal_allowed(self, session_cwd, command):
        assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=session_cwd) == "allow"

    def test_unlocked_worktree_stays_unlocked_after_the_allow(self, opted_in_with_worktree):
        _, worktree = opted_in_with_worktree

        assert run_hook(WORKTREE_HOOK, bash_input("git --version"), cwd=worktree) == "allow"
        assert _worktree_lock_reason(worktree) is None

    # Control: `git -v` reaches the parse in each context and denies, so the allow rows above are not a fast-path pass.
    def test_git_short_version_flag_denied_in_every_context(self, session_cwd):
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git -v"), cwd=session_cwd)
        assert reason is not None
        assert NO_SUBCOMMAND in reason

    # An id ending in `accepted-over-deny` marks a shape that writes nothing if
    # run: the gate denies it because the segment is not exactly `git --version`.
    @pytest.mark.parametrize(
        "command",
        [
            "git",
            "git -v",
            "git --help",
            "git -c k=v --version",
            "/x/git --version",
            "env git --version",
        ],
        ids=[
            "bare-git-accepted-over-deny",
            "short-version-accepted-over-deny",
            "help-accepted-over-deny",
            "config-flag-then-version-accepted-over-deny",
            "path-qualified-git-accepted-over-deny",
            "env-wrapper-accepted-over-deny",
        ],
    )
    def test_git_flags_only_shape_other_than_the_literal_denied(self, opted_in_repo, command):
        reason = run_hook_reason(WORKTREE_HOOK, bash_input(command), cwd=opted_in_repo)
        assert reason is not None
        assert NO_SUBCOMMAND in reason

    # These parse to a non-allowlisted subcommand, and only the main-tree outcome is pinned.
    @pytest.mark.parametrize(
        "command",
        ["git --version extra", "git --version ''", "git '' --version"],
        ids=[
            "version-with-extra-word-accepted-over-deny",
            "version-then-empty-quote-accepted-over-deny",
            "empty-quote-before-version-accepted-over-deny",
        ],
    )
    def test_shape_other_than_the_exact_pair_denied_on_main_tree(self, opted_in_repo, command):
        reason = run_hook_reason(WORKTREE_HOOK, bash_input(command), cwd=opted_in_repo)
        assert reason is not None
        assert NO_SUBCOMMAND not in reason
        assert "is not on the read-only allowlist" in reason

    # A substitution-supplied command word before the literal leaves a command that is not the literal, so it denies.
    def test_substitution_supplied_command_word_before_the_literal_denied_on_main_tree(self, opted_in_repo):
        assert_denies("$(echo rm) git --version", opted_in_repo, NO_SUBCOMMAND)

    # A write chained after the literal is judged on its own record. Only the main-tree outcome is pinned.
    def test_write_chained_after_git_version_denied_on_main_tree(self, opted_in_repo):
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git --version && git commit -m foo"), cwd=opted_in_repo)
        assert reason is not None
        assert "'git commit' is not on the read-only allowlist" in reason

    # A write inside a substitution beside the literal keeps its in-group record. Only the main-tree outcome is pinned.
    def test_write_inside_a_substitution_beside_git_version_denied_on_main_tree(self, opted_in_repo):
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git --version $(git commit -m foo)"), cwd=opted_in_repo)
        assert reason is not None
        assert "'git commit' is a write whose effective working directory cannot be safely determined" in reason


class TestMachineLevelMarker:
    """Tests for the machine-level worktree_required switch."""

    def test_repo_marker_plus_optout_still_enforces(self, opted_in_repo, isolated_home):
        """Committed repo marker + opt-out → still deny (opt-out can't defeat committed marker)."""
        _write_repo_optout(opted_in_repo)
        assert_denies("git commit -m foo", opted_in_repo, MAIN_TREE_WRITE)

    def test_committed_sentinel_enforces_over_a_machine_level_false_row(self, opted_in_repo, machine_optout_home):
        """The committed .claude/worktree-required wins over an explicit `worktree_required = false` row."""
        assert_denies("git commit -m foo", opted_in_repo, MAIN_TREE_WRITE)

    def test_neither_marker_denies_by_default(self, non_opted_repo, isolated_home):
        """No repo marker and no worktree_required row → the key's default `true` denies."""
        assert_denies("git commit -m foo", non_opted_repo, MAIN_TREE_WRITE)

    def test_machine_level_false_row_allows(self, non_opted_repo, machine_optout_home):
        """An explicit `worktree_required = false` row, no repo marker → allow."""
        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=non_opted_repo) == "allow"

    def test_optout_exempts_repo_from_the_default(self, repo_with_optout, isolated_home):
        """Opt-out present, no repo marker and no worktree_required row → the opt-out exempts
        the repo from the key's default, so allow."""
        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=repo_with_optout) == "allow"


class TestOptoutDenyText:
    """Every deny that names the per-repo opt-out says the engineer creates it and tells the agent not to create it."""

    # The two False rows send the agent to a worktree, and TestWorktreeCreationStep pins their create step as present.
    @pytest.mark.parametrize(
        ("command_template", "site_phrase", "asserts_create_step_absent"),
        [
            ("git -C /tmp", "rewrite the command more simply", True),
            ("git fetch || git commit -m foo", "cannot be safely determined", False),
            ("git -C {tmp}/absent-dir commit -m foo", "does not exist or is unreachable", True),
            ("git -C {tmp}/elsewhere commit -m foo", "targets a working directory outside this repository", True),
            ("git commit -m foo", "is not on the read-only allowlist", False),
        ],
        ids=["sentinel", "ambiguous-write-cwd", "unreachable-c-target", "outside-repository", "main-tree"],
    )
    def test_deny_defers_the_optout_to_the_engineer(
        self, non_opted_repo, isolated_home, tmp_path, command_template, site_phrase, asserts_create_step_absent
    ):
        (tmp_path / "elsewhere").mkdir()
        command = command_template.format(tmp=tmp_path)

        reason = run_hook_reason(WORKTREE_HOOK, bash_input(command), cwd=non_opted_repo)

        assert reason is not None
        assert site_phrase in reason
        assert _ENFORCEMENT_EXPLANATION_TEXT in reason
        assert _OPTOUT_DEFER_TO_ENGINEER_TEXT in reason
        assert not _names_optout_outside_the_deferral(reason, tmp_path)
        if asserts_create_step_absent:
            assert _WORKTREE_CREATE_CALL_TEXT not in reason

    def test_session_git_state_failure_deny_defers_the_optout_to_the_engineer(
        self, non_opted_repo, isolated_home, tmp_path, git_absolute_git_dir_failure_stub
    ):
        """A git stub that fails `rev-parse --absolute-git-dir` reaches the session git-state deny, which no real repo does."""
        reason = run_hook_reason(
            WORKTREE_HOOK,
            bash_input("git commit -m foo"),
            cwd=non_opted_repo,
            extra_env=git_absolute_git_dir_failure_stub(),
        )

        assert reason is not None
        assert "could not determine git state for the session working directory" in reason
        assert _ENFORCEMENT_EXPLANATION_TEXT in reason
        assert _OPTOUT_DEFER_TO_ENGINEER_TEXT in reason
        assert not _names_optout_outside_the_deferral(reason, tmp_path)

    def test_stray_marker_hint_defers_the_optout_to_the_engineer(self, stray_marker_repo, isolated_home, tmp_path):
        """The main-tree deny's stray-marker hint also tells the engineer, not the agent, what to do."""
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=stray_marker_repo)

        assert reason is not None
        assert _STRAY_MARKER_UNTRACKED_TEXT in reason
        assert _STRAY_MARKER_ENGINEER_DECISION_TEXT in reason
        assert _ENFORCEMENT_EXPLANATION_TEXT in reason
        assert _OPTOUT_DEFER_TO_ENGINEER_TEXT in reason
        assert not _names_optout_outside_the_deferral(reason, tmp_path)


class TestOutsideRepositoryDeny:
    """A write aimed at a directory outside the session's repo is denied, whichever tree the session runs in."""

    @pytest.mark.parametrize(
        ("session_tree", "target_kind"),
        [
            ("linked-worktree", "no-repo"),
            ("linked-worktree", "second-repo-worktree"),
            ("main-tree", "second-repo-worktree"),
        ],
    )
    def test_git_c_at_a_directory_outside_the_repository_denies(
        self, opted_in_with_worktree, non_opted_repo, tmp_path, session_tree, target_kind
    ):
        """Deleting the common-dir comparison from the hook's outside-repository check fails the second-repo cases."""
        main_tree, linked_worktree = opted_in_with_worktree
        session_cwd = linked_worktree if session_tree == "linked-worktree" else main_tree
        if target_kind == "no-repo":
            target = tmp_path / "no-repo"
            target.mkdir()
        else:
            target = tmp_path / "second-repo-tree"
            add_linked_worktree(non_opted_repo, target, branch="second")

        reason = run_hook_reason(WORKTREE_HOOK, bash_input(f"git -C {target} commit -m foo"), cwd=session_cwd)

        assert reason is not None
        assert "targets a working directory outside this repository" in reason
        if target_kind == "second-repo-worktree":
            assert not _worktree_lock_file(target).exists()


class TestGitDirEndingInASpace:
    """A space that ends a git directory's name is part of the path the hook compares."""

    @pytest.mark.parametrize(
        ("session_git_dir_name", "target_git_dir_name"),
        [("store", "store "), ("store ", "store")],
        ids=["target-ends-in-space", "session-ends-in-space"],
    )
    def test_write_into_a_repository_whose_git_dir_differs_by_a_trailing_space_denies(
        self, isolated_home, tmp_path, session_git_dir_name, target_git_dir_name
    ):
        session_repo = init_git_repo_with_commit(tmp_path / "session-repo")
        move_git_dir(session_repo, tmp_path / session_git_dir_name)
        target_repo = init_git_repo_with_commit(tmp_path / "target-repo")
        move_git_dir(target_repo, tmp_path / target_git_dir_name)
        target = add_linked_worktree(target_repo, tmp_path / "target-tree")
        _seed_session(isolated_home, _OPTED_IN_WORKTREE_SESSION_ID)

        reason = run_hook_reason(WORKTREE_HOOK, bash_input(f"git -C {target} commit -m foo"), cwd=session_repo)

        assert reason is not None
        assert "targets a working directory outside this repository" in reason
        assert not _worktree_lock_file(target).exists()

    def test_write_in_a_linked_worktree_of_a_repository_whose_git_dir_ends_in_a_space_is_allowed(
        self, isolated_home, tmp_path
    ):
        repo = init_git_repo_with_commit(tmp_path / "repo")
        move_git_dir(repo, tmp_path / "store ")
        worktree = add_linked_worktree(repo, tmp_path / "tree")
        _seed_session(isolated_home, _OPTED_IN_WORKTREE_SESSION_ID)

        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree) == "allow"

    def test_write_in_a_foreign_locked_worktree_whose_git_dir_ends_in_a_space_denies(
        self, isolated_home, opted_in_with_worktree, live_pid
    ):
        _, worktree = opted_in_with_worktree
        # `git worktree add` replaces a space in this directory's name, so the layout is renamed by hand.
        git_dir = absolute_git_dir(worktree)
        spaced_git_dir = git_dir.rename(git_dir.with_name(f"{git_dir.name} "))
        (worktree / ".git").write_text(f"gitdir: {spaced_git_dir}\n")
        _lock_worktree(worktree, f"claude-code pid {live_pid}")

        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree)

        assert reason is not None
        assert _live_claude_session_deny_text(live_pid) in reason


class TestWorktreeCreationStep:
    """A deny that sends the agent to a worktree offers a session in the main working tree the script that finds or
    creates the task's worktree."""

    @pytest.mark.parametrize(
        ("command", "site_phrase"),
        [
            ("git fetch || git commit -m foo", "cannot be safely determined"),
            ("git commit -m foo", "is not on the read-only allowlist"),
        ],
        ids=["ambiguous-write-cwd", "main-tree"],
    )
    def test_deny_names_worktree_ensure_script(self, non_opted_repo, isolated_home, command, site_phrase):
        reason = run_hook_reason(WORKTREE_HOOK, bash_input(command), cwd=non_opted_repo)

        assert reason is not None
        assert site_phrase in reason
        assert _WORKTREE_CREATE_CALL_TEXT in reason

    def test_ambiguous_write_cwd_deny_conditions_the_create_step_on_this_repository(
        self, non_opted_repo, isolated_home
    ):
        """An unresolvable target may be another repository, so the deny conditions the create step on the write belonging
        in this repository and on the session's working directory being in the main working tree."""
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git fetch || git commit -m foo"), cwd=non_opted_repo)

        assert reason is not None
        assert (
            "If the write belongs in this repository and your session's working directory is in the main working tree, run "
            f"{_WORKTREE_CREATE_CALL_TEXT}"
        ) in reason

    def test_main_tree_deny_from_a_linked_worktree_conditions_the_create_step(
        self, isolated_home, opted_in_with_worktree
    ):
        """A session in a linked worktree that aims a write at the main tree reaches this deny, which conditions the create
        step on the session's working directory being in the main working tree."""
        main_tree, worktree = opted_in_with_worktree

        reason = run_hook_reason(
            WORKTREE_HOOK, bash_input(f"git -C {main_tree} commit -m foo"), cwd=worktree
        )

        assert reason is not None
        assert "is not on the read-only allowlist" in reason
        assert f"If your session's working directory is in the main working tree, run {_WORKTREE_CREATE_CALL_TEXT}" in reason


class TestOptoutLookupRoot:
    """The opt-out is read from the root of the tree the write runs in. An untracked opt-out exists only in the
    tree it was written in, so a linked worktree of an opted-out repo finds none unless the opt-out is committed."""

    def test_untracked_optout_in_the_main_tree_does_not_exempt_its_linked_worktree(
        self, isolated_home, repo_with_optout_and_worktree
    ):
        """With no opt-out in the linked worktree the key's default enforces there, so the collision guard
        decides. It denies a session with no process identity under the test's home."""
        _, worktree = repo_with_optout_and_worktree

        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree)

        assert reason is not None
        assert _NO_SESSION_IDENTITY_TEXT in reason

    def test_committed_optout_exempts_the_linked_worktree_it_is_checked_out_in(
        self, isolated_home, repo_with_committed_optout_and_worktree
    ):
        _, worktree = repo_with_committed_optout_and_worktree

        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree) == "allow"

    def test_optout_main_tree_session_leaves_a_git_c_write_into_its_linked_worktree_unjudged(
        self, isolated_home, repo_with_optout_and_worktree
    ):
        """The opt-out is read at the session's own tree, so a session in the opted-out main tree is
        unenforced and a write it aims elsewhere goes unjudged. The linked worktree carries no opt-out
        (it is untracked), so it would be enforced if the lookup followed the `-C` target."""
        main_tree, worktree = repo_with_optout_and_worktree

        outcome = run_hook(WORKTREE_HOOK, bash_input(f"git -C {worktree} commit -m foo"), cwd=main_tree)

        assert outcome == "allow"
        assert_denies("git commit -m foo", worktree, _NO_SESSION_IDENTITY_TEXT)

    def test_optout_main_tree_session_leaves_a_git_c_write_into_an_enforced_repository_unjudged(
        self, isolated_home, repo_with_optout, non_opted_repo
    ):
        """The enforced repository denies the same write when the session runs in it, which shows
        the allow comes from the session tree's opt-out and not from that repository."""
        outcome = run_hook(WORKTREE_HOOK, bash_input(f"git -C {non_opted_repo} commit -m foo"), cwd=repo_with_optout)

        assert outcome == "allow"
        assert_denies("git commit -m foo", non_opted_repo, MAIN_TREE_WRITE)


class TestMachineMarkerUnderConfigDir:
    """Only the resolved CLAUDE_CONFIG_DIR's worktree_required row is read, so a row at $HOME/.claude does not count."""

    def test_config_dir_false_row_overrides_home_true_row(
        self, non_opted_repo, user_marker_home, tmp_path
    ):
        """No union, exercised through this hook rather than _config_value
        directly: an explicit `worktree_required = false` row in the resolved
        CLAUDE_CONFIG_DIR's own claude-config.toml turns enforcement off despite
        a `worktree_required = true` row at $HOME/.claude."""
        config_dir = tmp_path / "profile"
        _set_worktree_required(config_dir, "false")
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("git commit -m foo"),
                cwd=non_opted_repo,
                extra_env={"CLAUDE_CONFIG_DIR": str(config_dir)},
            )
            == "allow"
        )


def _lock_worktree(worktree, reason: str) -> None:
    """Fabricate a `git worktree lock` state on `worktree` with an arbitrary
    reason string, standing in for a lock a different (real or fictitious)
    session already holds — the collision-guard tests below need this state
    to exist BEFORE the hook under test ever runs."""
    subprocess.run(
        ["git", "-C", str(worktree), "worktree", "lock", str(worktree), "--reason", reason],
        check=True,
    )


class TestWorktreeCollisionGuard:
    """Coverage for _lib_worktree_collision_guard (_lib.sh), called by this
    hook at both the fast-path and slow-path linked-worktree allow points.

    Two branches of the guard cannot be forced deterministically from a
    full-hook, black-box subprocess invocation: the re-read-shows-unlocked
    race (the lock must clear in the narrow window between the guard's own
    failed `lock` attempt and its diagnosis re-read) and a pruned/missing
    worktree root (the guard's own worktree-root resolution would have to
    fail right after this hook's identical-shaped resolution, moments
    earlier, already succeeded against the same path). Both require a live
    race or a git-mocking seam that isn't available here; both are covered
    directly at the function level instead, in
    test_lib_worktree_collision_guard.py, where the target state can be set
    up before the single call under test.
    """

    def test_base_case_acquires_lock_and_allows(self, isolated_home, opted_in_with_worktree):
        """First write into a virgin (never-locked) worktree acquires the
        lock and allows; the lock's reason names this session's own
        resolved pid — the value _lib_resolve_claude_pid found by walking
        up from the hook's own PPID, which for a hook run as a subprocess
        of this test is this test process itself. The fresh-acquisition
        write also carries an additionalContext note naming the worktree
        and the manual unlock remedy."""
        _, worktree = opted_in_with_worktree
        command = bash_input("git commit -m foo")
        payload = run_hook_payload(WORKTREE_HOOK, command, cwd=worktree)
        assert payload is not None, "expected an allow-with-context payload"
        assert payload["permissionDecision"] == "allow"
        context = payload.get("additionalContext")
        assert context is not None
        assert str(worktree) in context
        assert _GIT_WORKTREE_UNLOCK_TEXT in context
        reason = _worktree_lock_reason(worktree)
        assert reason is not None
        assert f"pid {os.getpid()}" in reason

    def test_self_lock_reentry_is_idempotent(self, isolated_home, opted_in_with_worktree):
        """A second write in the same session reads the lock this session
        already holds and allows without re-locking. Whether a second `git
        worktree lock` call was even attempted isn't observable without
        mocking git on PATH; an unchanged lock reason across both writes is
        the closest black-box signal that the guard took the read-only
        self-lock branch rather than releasing and re-acquiring."""
        _, worktree = opted_in_with_worktree
        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree) == "allow"
        reason_after_first_write = _worktree_lock_reason(worktree)
        assert reason_after_first_write is not None

        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m bar"), cwd=worktree) == "allow"
        assert _worktree_lock_reason(worktree) == reason_after_first_write

    def test_foreign_live_lock_denies_naming_pid(self, isolated_home, opted_in_with_worktree, live_pid):
        """A worktree already locked by a different live process denies,
        naming that process's pid. live_pid (a real process this fixture
        owns and terminates on teardown) stands in for "some other live
        session" — distinct from os.getpid(), which opted_in_with_worktree
        already registered as this session's own identity, so it can't
        double as the foreign pid without the guard reading it back as a
        self-lock instead."""
        _, worktree = opted_in_with_worktree
        foreign_pid = live_pid
        _lock_worktree(worktree, f"claude-code pid {foreign_pid}")

        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree)
        assert reason is not None
        assert _live_claude_session_deny_text(foreign_pid) in reason

    def test_foreign_dead_lock_auto_evicted_and_reclaimed(self, isolated_home, opted_in_with_worktree):
        """A lock naming a pid that is no longer running is auto-evicted
        and re-acquired for this session within the same hook invocation
        -- reversing the "hook must not auto-evict a dead-pid lock"
        invariant a prior design iteration pinned here. See
        docs/design-decisions.md §36. The allow is silent, since only a lock
        file absent at the pre-check earns the fresh-lock note."""
        _, worktree = opted_in_with_worktree
        dead_pid = _dead_pid()
        _lock_worktree(worktree, f"claude-code pid {dead_pid} session foreign-dead-their-session")

        assert run_hook_payload(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree) is None
        assert _locked_file_bytes(worktree) == _guard_lock_file_bytes(os.getpid(), _OPTED_IN_WORKTREE_SESSION_ID)

    def test_unparseable_reason_lock_denies_deferring_to_engineer(self, isolated_home, opted_in_with_worktree):
        """A lock reason with no parseable pid (e.g. a human ran `git
        worktree lock` by hand for an unrelated reason) denies deferring to
        the engineer, since the guard cannot tell whether its holder still
        works there."""
        _, worktree = opted_in_with_worktree
        _lock_worktree(worktree, "reviewing")
        lock_before = _locked_file_bytes(worktree)

        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree)
        assert reason is not None
        assert not _names_unlock_outside_the_deferral(reason, worktree), reason
        assert _DEFER_TO_ENGINEER_TEXT in reason, reason
        assert "reviewing" not in reason, reason
        assert _ENFORCEMENT_EXPLANATION_TEXT in reason, reason
        assert _OPTOUT_DEFER_TO_ENGINEER_TEXT not in reason, reason
        assert _WORKTREE_CREATE_CALL_TEXT not in reason, reason
        assert not _names_optout_outside_the_deferral(reason, worktree.parent), reason
        assert _locked_file_bytes(worktree) == lock_before, reason

    def test_foreign_live_lock_still_allows_read_via_fast_path(
        self, isolated_home, opted_in_with_worktree, live_pid, tmp_path
    ):
        """A worktree collision-locked by a different live session must not
        block a read-only command on the fast path -- the guard exists to
        gate writes, not reads. A `git` wrapper counts `worktree list
        --porcelain` calls, proving the guard was actually invoked and fell
        through to the parser's read exemption rather than being bypassed
        entirely. A bare allow assertion on hook stdout can't distinguish
        that from the rejected simpler design (drop the guard from the
        fast path altogether for the present-lock case this test covers).
        That rejected design would produce the same allow verdict with
        zero guard invocations."""
        _, worktree = opted_in_with_worktree
        foreign_pid = live_pid
        _lock_worktree(worktree, f"claude-code pid {foreign_pid}")

        real_git = shutil.which("git")
        assert real_git is not None, "git must be on PATH to build the wrapper"
        fake_bin = tmp_path / "_fake_bin"
        fake_bin.mkdir()
        counter_file = tmp_path / "_porcelain_read_count"
        counter_file.write_text("0")
        wrapper = fake_bin / "git"
        wrapper.write_text(f"""#!/bin/bash
if [ "$1" = "-C" ] && [ "$2" = "{worktree}" ] && [ "$3" = "worktree" ] && [ "$4" = "list" ] && [ "$5" = "--porcelain" ]; then
  count=$(cat "{counter_file}")
  count=$((count + 1))
  printf '%s' "$count" > "{counter_file}"
fi
exec "{real_git}" "$@"
""")
        wrapper.chmod(0o755)

        result = run_hook(
            WORKTREE_HOOK, bash_input("git status"), cwd=worktree, home=isolated_home,
            extra_env={"PATH": f"{fake_bin}:{os.environ['PATH']}"},
        )
        assert result == "allow"
        assert int(counter_file.read_text()) == 2, (
            "the guard makes exactly two `worktree list --porcelain` calls "
            "for this scenario (self-lock check, then the post-failed-lock "
            "diagnosis re-read -- see test_reread_shows_unlocked_still_denies "
            "in test_lib_worktree_collision_guard.py for the same count "
            "pinned at the function level); a different count means either "
            "the guard was bypassed (0) or invoked extra times by a "
            "regression in the fallthrough"
        )

    def test_foreign_dead_lock_still_allows_read_via_fast_path(self, isolated_home, opted_in_with_worktree):
        """Same as above for a dead-pid foreign lock -- a read is allowed
        just like the live-lock case. Unlike that case, the guard here
        doesn't just observe the lock: since it auto-reclaims a dead lock
        as a side effect of being called at all, the lock this read leaves
        behind now names this session, not the dead pid. For a never-locked
        worktree a read takes no lock; see
        test_read_in_freshly_unlocked_worktree_does_not_reacquire_lock."""
        _, worktree = opted_in_with_worktree
        dead_pid = _dead_pid()
        _lock_worktree(worktree, f"claude-code pid {dead_pid}")

        assert run_hook(WORKTREE_HOOK, bash_input("git status"), cwd=worktree) == "allow"
        assert _locked_file_bytes(worktree) == _guard_lock_file_bytes(os.getpid(), _OPTED_IN_WORKTREE_SESSION_ID)

    def test_foreign_dead_lock_reclaimed_via_slow_path_parser(self, isolated_home, opted_in_with_worktree):
        """The two dead-pid cases above both exercise the fast path -- its
        own first guard call succeeds and the hook exits before the parser
        ever runs. This is the only test confirming reclaim also works
        correctly when invoked from the slow path's own
        `COLLISION_REASON=$(...)` command-substitution call site, not a
        bare `if guard; then`. Forced by running the write from the MAIN
        tree's own cwd (`SESSION_IS_WORKTREE` false), which always routes
        through the parser regardless of command content -- the same
        `cd <worktree> && git ...` shape
        test_cd_worktree_amp_git_commit_allowed_from_main_tree uses. The slow
        path is the only one that can send the fresh-lock note. A reclaim
        still allows silently, since only a lock file absent at the pre-check
        earns that note."""
        repo, worktree = opted_in_with_worktree
        dead_pid = _dead_pid()
        _lock_worktree(worktree, f"claude-code pid {dead_pid} session foreign-dead-their-session")

        assert run_hook_payload(WORKTREE_HOOK, bash_input(f"cd {worktree} && git commit -m foo"), cwd=repo) is None
        assert _locked_file_bytes(worktree) == _guard_lock_file_bytes(os.getpid(), _OPTED_IN_WORKTREE_SESSION_ID)

    def test_read_in_freshly_unlocked_worktree_does_not_reacquire_lock(self, isolated_home, opted_in_with_worktree):
        """A read never takes a worktree lock that is absent when the fast
        path checks for it. The fast path calls the collision guard only
        when the lock is already present, so an absent lock falls through
        to full parsing, where the read allowlist allows it with no guard
        call at all. Companion to
        test_foreign_live_lock_still_allows_read_via_fast_path and
        test_foreign_dead_lock_still_allows_read_via_fast_path, which cover
        the present-lock case where the guard is still called for a read."""
        _, worktree = opted_in_with_worktree
        assert _worktree_lock_reason(worktree) is None, "fixture worktree must start unlocked"

        command = bash_input("git status")
        assert run_hook_context(WORKTREE_HOOK, command, cwd=worktree) is None, (
            "a read must never carry an additionalContext reacquisition note"
        )
        # run_hook_context alone can't distinguish a silent allow from a
        # deny (see test_slow_path_self_lock_reentry_allows_silently_with_no_context),
        # so pin the decision explicitly.
        assert run_hook(WORKTREE_HOOK, command, cwd=worktree) == "allow"
        assert _worktree_lock_reason(worktree) is None, (
            "a read must never take an absent worktree lock as a side effect"
        )

    def test_python3_absent_denies_read_against_never_locked_worktree(
        self, isolated_home, opted_in_with_worktree, tmp_path
    ):
        """A read against a never-locked worktree must never invoke the
        collision guard. See test_python3_absent_denies for the PATH-stub
        rationale."""
        _, worktree = opted_in_with_worktree
        assert _worktree_lock_reason(worktree) is None, "fixture worktree must start unlocked"

        real_git = shutil.which("git")
        assert real_git is not None, "git must be on PATH to build the wrapper"
        fake_bin = tmp_path / "_fake_bin"
        fake_bin.mkdir()
        counter_file = tmp_path / "_guard_entry_count"
        counter_file.write_text("0")
        wrapper = fake_bin / "git"
        # Matches every -C <worktree> call, not only the guard's final `worktree list --porcelain`
        # one, since the guard's earlier root/git-common-dir calls also match and would otherwise
        # go uncounted.
        wrapper.write_text(f"""#!/bin/bash
if [ "$1" = "-C" ] && [ "$2" = "{worktree}" ]; then
  count=$(cat "{counter_file}")
  count=$((count + 1))
  printf '%s' "$count" > "{counter_file}"
fi
exec "{real_git}" "$@"
""")
        wrapper.chmod(0o755)

        require_shfmt()
        stub_bin = tmp_path / "_stub_bin"
        stub_bin.mkdir()
        for tool in ("cat", "dirname", "jq", "shfmt", "timeout"):
            real_path = which_tool(tool)
            if not real_path:
                pytest.skip(f"{tool} not found in PATH")
            (stub_bin / tool).symlink_to(real_path)
        link_bash_into(stub_bin)

        reason = run_hook_reason(
            WORKTREE_HOOK,
            bash_input("git status"),
            cwd=worktree,
            home=isolated_home,
            extra_env={"PATH": f"{fake_bin}:{stub_bin}"},
        )
        assert reason is not None
        assert "python3" in reason
        assert int(counter_file.read_text()) == 0, (
            "the guard must never be invoked when the lock is absent"
        )
        assert _worktree_lock_reason(worktree) is None, (
            "a denied read must not acquire the worktree lock"
        )

    def test_python3_absent_allows_write_when_lock_already_self_held(
        self, isolated_home, opted_in_with_worktree, tmp_path
    ):
        """Escape hatch named by test_python3_absent_denies's own deny
        message. Once this session already holds the worktree lock, a
        plain (non-chained) git write allows through the fast path with no
        python3 on PATH. The guard's self-lock read needs `ps`/`tr` for
        session-identity resolution and `git` for a porcelain read/confirm.
        It does not need the parse fallthrough."""
        _, worktree = opted_in_with_worktree
        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree) == "allow"
        assert _worktree_lock_reason(worktree) is not None, (
            "fixture's first write must self-lock the worktree"
        )

        require_shfmt()
        stub_bin = tmp_path / "_stub_bin"
        stub_bin.mkdir()
        for tool in ("cat", "dirname", "git", "jq", "ps", "shfmt", "timeout", "tr"):
            real_path = which_tool(tool)
            if not real_path:
                pytest.skip(f"{tool} not found in PATH")
            (stub_bin / tool).symlink_to(real_path)
        link_bash_into(stub_bin)

        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input("git commit -m bar"),
                cwd=worktree,
                home=isolated_home,
                extra_env={"PATH": str(stub_bin)},
            )
            == "allow"
        )

    def test_python3_absent_against_foreign_lock_gives_misleading_reason(
        self, isolated_home, opted_in_with_worktree, live_pid, tmp_path
    ):
        """Pins this hook's header "Known gaps" entry on a python3-less
        write against an already foreign-locked worktree. The fast path's
        guard call discards the guard's own reason and checks only its exit
        code, so a foreign-lock deny with no python3 on PATH surfaces the
        python3 precondition message instead of the true foreign-lock
        reason. This pins that current, misleading message -- not correct
        behavior."""
        _, worktree = opted_in_with_worktree
        foreign_pid = live_pid
        _lock_worktree(worktree, f"claude-code pid {foreign_pid}")

        require_shfmt()
        stub_bin = tmp_path / "_stub_bin"
        stub_bin.mkdir()
        for tool in ("cat", "dirname", "git", "jq", "ps", "shfmt", "timeout", "tr"):
            real_path = which_tool(tool)
            if not real_path:
                pytest.skip(f"{tool} not found in PATH")
            (stub_bin / tool).symlink_to(real_path)
        link_bash_into(stub_bin)

        reason = run_hook_reason(
            WORKTREE_HOOK,
            bash_input("git commit -m foo"),
            cwd=worktree,
            home=isolated_home,
            extra_env={"PATH": str(stub_bin)},
        )
        assert reason is not None
        assert "python3" in reason
        assert str(foreign_pid) not in reason

    def test_shfmt_absent_allows_write_when_lock_already_self_held(
        self, isolated_home, opted_in_with_worktree, tmp_path
    ):
        _, worktree = opted_in_with_worktree
        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree) == "allow"
        assert _worktree_lock_reason(worktree) is not None, "fixture's first write must self-lock the worktree"
        path = path_without_shfmt(tmp_path / "_farm")

        outcome = run_hook(
            WORKTREE_HOOK,
            bash_input("git commit -m bar"),
            cwd=worktree,
            home=isolated_home,
            extra_env={"PATH": path},
        )

        assert outcome == "allow"

    def test_shfmt_absent_against_foreign_lock_gives_misleading_reason(
        self, isolated_home, opted_in_with_worktree, live_pid, tmp_path
    ):
        """Pins this hook's header "Known gaps" entry on a write against an already foreign-locked worktree where
        the parse cannot run: the deny cites the parse failure, not the lock holder."""
        _, worktree = opted_in_with_worktree
        _lock_worktree(worktree, f"claude-code pid {live_pid}")
        path = path_without_shfmt(tmp_path / "_farm")

        reason = run_hook_reason(
            WORKTREE_HOOK,
            bash_input("git commit -m foo"),
            cwd=worktree,
            home=isolated_home,
            extra_env={"PATH": path},
        )

        assert reason is not None
        assert NO_SHFMT_CLAUSE in reason
        assert str(live_pid) not in reason

    def test_self_lock_reentry_allows_silently_with_no_context(self, isolated_home, opted_in_with_worktree):
        """A second write in the same session recognizes its own
        already-held lock and allows with no additionalContext -- the
        informational note fires only when THIS call is the one that
        acquired the lock, not on every self-lock allow. Companion to
        test_self_lock_reentry_is_idempotent, which pins the lock-state
        side effect. This test pins the messaging behavior."""
        _, worktree = opted_in_with_worktree
        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree) == "allow"

        context = run_hook_context(WORKTREE_HOOK, bash_input("git commit -m bar"), cwd=worktree)
        assert context is None, (
            "self-lock reentry must allow silently, with no additionalContext"
        )

    def test_slow_path_fresh_acquire_via_relocating_write_carries_context(
        self, isolated_home, opted_in_with_worktree
    ):
        """The slow (full-parser) path's write-allow branch gets the same
        pre-check as the fast path -- a relocating `cd <worktree> && git
        commit` from a main-tree session that freshly acquires the lock
        carries the same additionalContext note."""
        opted_in_repo, worktree = opted_in_with_worktree
        assert _worktree_lock_reason(worktree) is None, "fixture worktree must start unlocked"

        context = run_hook_context(
            WORKTREE_HOOK, bash_input(f"cd {worktree} && git commit -m foo"), cwd=opted_in_repo
        )
        assert context is not None, "expected an allow-with-context payload"
        assert str(worktree) in context
        assert _GIT_WORKTREE_UNLOCK_TEXT in context

        assert _worktree_lock_reason(worktree) is not None, (
            "the guard's own call is expected to lock the worktree"
        )

    def test_slow_path_self_lock_reentry_allows_silently_with_no_context(
        self, isolated_home, opted_in_with_worktree
    ):
        """Slow-path companion to test_self_lock_reentry_allows_silently_with_no_context:
        a second relocating write into a worktree this session already
        locked allows with no additionalContext."""
        opted_in_repo, worktree = opted_in_with_worktree
        assert (
            run_hook(
                WORKTREE_HOOK,
                bash_input(f"cd {worktree} && git commit -m foo"),
                cwd=opted_in_repo,
            )
            == "allow"
        )

        second_write = bash_input(f"cd {worktree} && git commit -m bar")
        # Neither a silent allow nor a deny carries additionalContext.
        # run_hook_context alone can't distinguish the two, so pin the
        # decision explicitly.
        assert run_hook(WORKTREE_HOOK, second_write, cwd=opted_in_repo) == "allow"
        context = run_hook_context(WORKTREE_HOOK, second_write, cwd=opted_in_repo)
        assert context is None, (
            "self-lock reentry via the slow path must allow silently, with no additionalContext"
        )

    @pytest.mark.parametrize("path_label", ["fast", "slow"])
    def test_harness_lock_naming_own_pid_allows_silently_and_leaves_lock_untouched(
        self, isolated_home, opted_in_with_worktree, path_label
    ):
        """A harness lock names the Claude Code process hosting the isolated
        subagent, which is this session's own pid, so the write is the lock
        holder's own."""
        opted_in_repo, worktree = opted_in_with_worktree
        if path_label == "fast":
            command, command_cwd = "git commit -m foo", worktree
        else:
            command, command_cwd = f"cd {worktree} && git commit -m foo", opted_in_repo
        _lock_worktree(worktree, _build_harness_lock_reason(os.getpid()))
        lock_before = _locked_file_bytes(worktree)

        assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=command_cwd) == "allow"
        assert run_hook_context(WORKTREE_HOOK, bash_input(command), cwd=command_cwd) is None
        assert _locked_file_bytes(worktree) == lock_before

    def test_harness_lock_naming_live_foreign_pid_denies_naming_pid(
        self, isolated_home, opted_in_with_worktree, live_pid
    ):
        _, worktree = opted_in_with_worktree
        _lock_worktree(worktree, _build_harness_lock_reason(live_pid))
        lock_before = _locked_file_bytes(worktree)

        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree)

        assert reason is not None
        assert _held_by_live_process_deny_text(live_pid) in reason
        assert _DIFFERENT_WORKTREE_HINT_TEXT in reason
        assert _locked_file_bytes(worktree) == lock_before

    def test_harness_lock_naming_dead_pid_denies_deferring_to_engineer(
        self, isolated_home, opted_in_with_worktree
    ):
        _, worktree = opted_in_with_worktree
        dead_pid = _dead_pid()
        _lock_worktree(worktree, _build_harness_lock_reason(dead_pid))
        lock_before = _locked_file_bytes(worktree)

        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree)

        assert reason is not None
        assert _dead_holder_deny_text(dead_pid) in reason
        assert _DEFER_TO_ENGINEER_TEXT in reason
        assert not _names_unlock_outside_the_deferral(reason, worktree)
        assert _ENFORCEMENT_EXPLANATION_TEXT in reason
        assert _OPTOUT_DEFER_TO_ENGINEER_TEXT not in reason
        assert _WORKTREE_CREATE_CALL_TEXT not in reason
        assert not _names_optout_outside_the_deferral(reason, worktree.parent)
        assert _locked_file_bytes(worktree) == lock_before

    def test_slow_path_later_deny_folds_in_earlier_records_fresh_lock_context(
        self, isolated_home, opted_in_with_worktree
    ):
        """An earlier record's real fresh-lock acquisition must not be
        dropped when a LATER record in the same chained command denies for
        an unrelated reason -- emit_deny exits from inside the record loop,
        before the post-loop FRESH_LOCK_CONTEXT emit would otherwise run.
        'git -C <worktree> commit --allow-empty && git push' from the main
        tree: the first record's collision-guard call freshly locks the
        worktree, the second record targets the main tree and denies -- the
        deny reason must still carry the fresh-lock note."""
        opted_in_repo, worktree = opted_in_with_worktree
        assert _worktree_lock_reason(worktree) is None, "fixture worktree must start unlocked"

        reason = run_hook_reason(
            WORKTREE_HOOK,
            bash_input(f"git -C {worktree} commit -m x --allow-empty && git push"),
            cwd=opted_in_repo,
        )
        assert reason is not None, "expected exactly one deny payload"
        assert str(worktree) in reason
        assert _GIT_WORKTREE_UNLOCK_TEXT in reason

        assert _worktree_lock_reason(worktree) is not None, (
            "the earlier record's guard call is expected to lock the worktree "
            "even though the overall command was denied"
        )

    def test_slow_path_two_different_worktrees_fresh_acquire_reports_only_later(
        self, isolated_home, opted_in_with_worktree, tmp_path
    ):
        """Chaining fresh-lock writes into two DIFFERENT worktrees in one
        command still emits exactly one JSON document -- FRESH_LOCK_CONTEXT
        is overwritten per record, not accumulated, so the deferred
        post-loop emit carries only the later worktree's note (see the
        header's "Known gaps" bullet on this exact collapse). Both
        worktrees are genuinely locked on disk regardless -- the collapse
        is in the message, not the lock-acquisition side effect."""
        opted_in_repo, worktree_one = opted_in_with_worktree
        worktree_two = tmp_path / "second-tree"
        subprocess.run(
            ["git", "worktree", "add", str(worktree_two), "-b", "second-tree"],
            cwd=opted_in_repo,
            check=True,
            capture_output=True,
        )
        assert _worktree_lock_reason(worktree_one) is None, "worktree_one must start unlocked"
        assert _worktree_lock_reason(worktree_two) is None, "worktree_two must start unlocked"

        # run_hook_context's own json.loads(result.stdout) call would raise
        # if stdout held two concatenated JSON documents instead of one.
        context = run_hook_context(
            WORKTREE_HOOK,
            bash_input(
                f"cd {worktree_one} && git commit -m a && cd {worktree_two} && git commit -m b"
            ),
            cwd=opted_in_repo,
        )
        assert context is not None, "expected exactly one allow-with-context payload"
        assert str(worktree_two) in context
        assert str(worktree_one) not in context

        assert _worktree_lock_reason(worktree_one) is not None, (
            "worktree_one's own guard call is expected to lock it despite the missing note"
        )
        assert _worktree_lock_reason(worktree_two) is not None, (
            "worktree_two's own guard call is expected to lock it"
        )

    def test_slow_path_two_chained_writes_same_worktree_emits_one_document(
        self, isolated_home, opted_in_with_worktree
    ):
        """The common real-world shape: two chained write records both
        targeting the SAME worktree (e.g. `git add . && git commit`) must
        still emit exactly one JSON document, and the fresh-lock note must
        name that worktree. The two-DIFFERENT-worktrees case above is the
        rarer collapse. This is the everyday one."""
        opted_in_repo, worktree = opted_in_with_worktree
        assert _worktree_lock_reason(worktree) is None, "fixture worktree must start unlocked"

        # run_hook_context's own json.loads(result.stdout) call would raise
        # if stdout held two concatenated JSON documents instead of one.
        context = run_hook_context(
            WORKTREE_HOOK,
            bash_input(f"git -C {worktree} add . && git -C {worktree} commit -m x"),
            cwd=opted_in_repo,
        )
        assert context is not None, "expected exactly one allow-with-context payload"
        assert str(worktree) in context

        assert _worktree_lock_reason(worktree) is not None, (
            "the first record's guard call is expected to lock the worktree"
        )

    def test_read_only_chain_in_unlocked_worktree_does_not_acquire(
        self, isolated_home, opted_in_with_worktree
    ):
        """A compound read-only chain (`git status && git log`) contains
        none of the fast path's relocation-hint tokens (cd, -C, (, backtick),
        so it still reaches the fast path's branch condition. This pins that
        the absent-lock fallthrough covers a multi-record chain, not just a
        single-record command, since neither record here is a write."""
        _, worktree = opted_in_with_worktree
        assert _worktree_lock_reason(worktree) is None, "fixture worktree must start unlocked"

        command = bash_input("git status && git log")
        assert run_hook_context(WORKTREE_HOOK, command, cwd=worktree) is None
        assert run_hook(WORKTREE_HOOK, command, cwd=worktree) == "allow"
        assert _worktree_lock_reason(worktree) is None, (
            "a read-only chain must never acquire the worktree lock"
        )

    def test_read_then_write_chain_in_unlocked_worktree_acquires_once_with_context(
        self, isolated_home, opted_in_with_worktree
    ):
        """A read followed by a write in the same chained command
        (`git status && git commit`) still reaches the slow path's
        write-allow branch and acquires the lock. The absent-lock
        fallthrough routes the whole command through full parsing, and the
        write record — not the read — is what triggers acquisition."""
        _, worktree = opted_in_with_worktree
        assert _worktree_lock_reason(worktree) is None, "fixture worktree must start unlocked"

        context = run_hook_context(
            WORKTREE_HOOK, bash_input("git status && git commit -m x"), cwd=worktree
        )
        assert context is not None, "expected an allow-with-context payload"
        assert str(worktree) in context
        assert _GIT_WORKTREE_UNLOCK_TEXT in context

        assert _worktree_lock_reason(worktree) is not None, (
            "the write record's guard call is expected to lock the worktree"
        )

    def test_fresh_acquire_from_subdirectory_names_worktree_root(self, isolated_home, opted_in_with_worktree):
        """The note's unlock command names the worktree root, since `git worktree unlock` refuses a directory below it."""
        _, worktree = opted_in_with_worktree
        assert _worktree_lock_reason(worktree) is None, "fixture worktree must start unlocked"
        sub = worktree / "sub"
        sub.mkdir()

        context = run_hook_context(WORKTREE_HOOK, bash_input("git commit -m x"), cwd=sub)
        assert context is not None, "expected an allow-with-context payload"
        assert _quoted_unlock_command(worktree) in context, context

    def test_or_chained_write_in_unlocked_worktree_denies_until_lock_held(
        self, isolated_home, opted_in_with_worktree
    ):
        """Documented asymmetry, not an accident (see this hook's header
        "Known gaps" list): `git fetch || git commit -m x` denies while the
        lock is absent, since the slow path's own `||`/`&` write-cwd-
        ambiguity check can't trust a write reached only if a preceding
        command failed. Once a plain write has acquired the lock, the
        identical `||`-chained command allows via the fast path, which
        excludes only cd, -C, (, and backtick -- not `||` or `&`."""
        _, worktree = opted_in_with_worktree
        assert _worktree_lock_reason(worktree) is None, "fixture worktree must start unlocked"

        chained_command = bash_input("git fetch || git commit -m x")
        reason = run_hook_reason(WORKTREE_HOOK, chained_command, cwd=worktree)
        assert reason is not None
        assert "cannot be safely determined" in reason
        assert "'||'" in reason
        assert "spawn an agent" not in reason
        assert "isolation" not in reason
        assert _worktree_lock_reason(worktree) is None, (
            "a denied write must not acquire the worktree lock"
        )

        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree) == "allow"
        assert _worktree_lock_reason(worktree) is not None, (
            "the plain write is expected to acquire the lock"
        )

        assert run_hook(WORKTREE_HOOK, chained_command, cwd=worktree) == "allow"
        assert run_hook_context(WORKTREE_HOOK, chained_command, cwd=worktree) is None, (
            "self-lock reentry via the fast path must allow silently, with no additionalContext"
        )

    def test_and_chained_write_in_unlocked_worktree_denies_until_lock_held(
        self, isolated_home, opted_in_with_worktree
    ):
        """`&`-chained companion to
        test_or_chained_write_in_unlocked_worktree_denies_until_lock_held.
        The hook's `||`/`&` write-cwd-ambiguity check treats both operators
        identically, so `git fetch & git commit -m x` denies while the lock
        is absent and allows once a plain write has acquired it."""
        _, worktree = opted_in_with_worktree
        assert _worktree_lock_reason(worktree) is None, "fixture worktree must start unlocked"

        chained_command = bash_input("git fetch & git commit -m x")
        reason = run_hook_reason(WORKTREE_HOOK, chained_command, cwd=worktree)
        assert reason is not None
        assert "cannot be safely determined" in reason
        assert "backgrounded with '&'" in reason
        assert "spawn an agent" not in reason
        assert "isolation" not in reason
        assert _worktree_lock_reason(worktree) is None, (
            "a denied write must not acquire the worktree lock"
        )

        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree) == "allow"
        assert _worktree_lock_reason(worktree) is not None, (
            "the plain write is expected to acquire the lock"
        )

        assert run_hook(WORKTREE_HOOK, chained_command, cwd=worktree) == "allow"
        assert run_hook_context(WORKTREE_HOOK, chained_command, cwd=worktree) is None, (
            "self-lock reentry via the fast path must allow silently, with no additionalContext"
        )


def _with_paths(command: str, main_tree, worktree) -> str:
    """`str.format` would read a shell `{ }`."""
    return command.replace("<main>", str(main_tree)).replace("<wt>", str(worktree))


class TestCwdAcrossCompoundCommands:
    """A write is judged at the directory a `cd` moved to only where bash is sure to have run that `cd`."""

    @pytest.mark.parametrize(
        "command",
        [
            "{ cd <wt>; } & echo x; git push",
            "{ cd <wt>; } | cat; git push",
            "time cd <wt> | cat; git push",
            "{ cd <wt> && git push; }",
            "time cd <wt> && git push",
            "[ -d <wt> ] && cd <wt>; git push",
            "npm test && cd <wt> && npm run build || { echo x; git commit -m x; }",
            "cd <wt> && for i in 1 2; do git commit -qm x; cd ..; done",
            "cd <wt>/absent || { echo x; git commit -m x; }",
            "if cd <wt>; then true; fi; git push",
            "if true; then cd <wt>; fi; git push",
            "while cd <wt>; do break; done; git push",
            "for i in 1; do cd <wt>; done; git push",
            "case x in x) cd <wt> ;; esac; git push",
            "f() { cd <wt>; }; git push",
            "cd <wt> | cat; git push",
            "cd <wt> | cat; git reset --hard",
            "cd <wt> || for c in git push; do :; done",
        ],
        ids=[
            "backgrounded-group",
            "piped-group",
            "timed-cd-piped",
            "cd-and-write-inside-braces",
            "timed-cd-then-write",
            "conditional-and-list",
            "or-block-after-a-later-operand",
            "loop-that-leaves-its-directory",
            "or-block-after-a-failing-cd",
            "conditional-condition",
            "conditional-body",
            "loop-condition",
            "loop-body",
            "case-item",
            "function-body",
            "pipe-side",
            "pipe-side-before-reset",
            "for-list-after-or",
        ],
    )
    def test_write_after_a_cd_that_may_not_have_run_denied(self, opted_in_with_worktree, command):
        main_tree, worktree = opted_in_with_worktree

        assert_denies(_with_paths(command, main_tree, worktree), main_tree, UNCERTAIN_CWD_WRITE)

    COMPOUND_WRITES = [
        "for i in 1; do git commit -qm x; done",
        "if true; then git commit -qm x; fi",
        "{ git commit -qm x; }",
        "time git commit -qm x",
    ]
    COMPOUND_WRITE_IDS = ["for", "if", "braces", "time"]

    @pytest.mark.parametrize("write", COMPOUND_WRITES, ids=COMPOUND_WRITE_IDS)
    def test_write_inside_a_compound_command_allowed_after_a_cd(self, opted_in_with_worktree, write):
        main_tree, worktree = opted_in_with_worktree

        command = f"cd {worktree} && {write}"

        assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=main_tree) == "allow"

    @pytest.mark.parametrize("write", COMPOUND_WRITES, ids=COMPOUND_WRITE_IDS)
    def test_write_inside_a_compound_command_denied_on_main_tree(self, opted_in_repo, write):
        assert_denies(write, opted_in_repo, MAIN_TREE_WRITE)

    @pytest.mark.parametrize(
        "command",
        ["cd <wt> && git push", "cd <wt> && \\\ngit push"],
        ids=["one-line", "continued-line"],
    )
    def test_cd_then_write_allowed_from_main_tree(self, opted_in_with_worktree, command):
        main_tree, worktree = opted_in_with_worktree
        command = _with_paths(command, main_tree, worktree)

        assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=main_tree) == "allow"

    def test_write_split_by_a_continuation_denied_on_main_tree(self, opted_in_repo):
        assert_denies("git commit \\\n-m x", opted_in_repo, MAIN_TREE_WRITE)


class TestGitWordSpellingsAndWrappers:
    @pytest.mark.parametrize(
        ("command", "reason_fragment"),
        [
            ("$HOME/bin/git push", MAIN_TREE_WRITE),
            ("\\git push", MAIN_TREE_WRITE),
            ('"git" push', MAIN_TREE_WRITE),
            ("'git' push", MAIN_TREE_WRITE),
            ('"$HOME"/bin/git push', MAIN_TREE_WRITE),
            ("$(brew --prefix)/bin/git push", MAIN_TREE_WRITE),
            ("command git push", MAIN_TREE_WRITE),
            ("env X=1 git push", MAIN_TREE_WRITE),
            ("xargs git push", MAIN_TREE_WRITE),
            ('git -C "$X" push', UNCERTAIN_CWD_WRITE),
            ('git -C /a"$X" push', UNCERTAIN_CWD_WRITE),
            ('cd /a"$X" && git push', UNCERTAIN_CWD_WRITE),
            ('git "$X" push', MAIN_TREE_WRITE),
            ("git $X", MAIN_TREE_WRITE),
            ('c=(git push)\n"${c[@]}"', UNCERTAIN_CWD_WRITE),
            ('c=(git -C <main> push)\n"${c[@]}"', UNCERTAIN_CWD_WRITE),
            ('for c in git; do "$c" push; done', NO_SUBCOMMAND),
        ],
        ids=[
            "home-qualified",
            "backslash",
            "double-quoted",
            "single-quoted",
            "quoted-home-qualified",
            "substitution-qualified",
            "command",
            "env",
            "xargs",
            "expanded-c-path",
            "partly-expanded-c-path",
            "partly-expanded-cd-target",
            "expanded-subcommand",
            "bare-expanded-subcommand",
            "array",
            "array-with-c-flag",
            "for-list",
        ],
    )
    def test_git_write_reached_through_the_spelling_denied_on_main_tree(
        self, opted_in_repo, command, reason_fragment
    ):
        assert_denies(command.replace("<main>", str(opted_in_repo)), opted_in_repo, reason_fragment)

    def test_array_of_a_read_allowed(self, isolated_home, opted_in_repo):
        assert run_hook(WORKTREE_HOOK, bash_input('c=(git status)\n"${c[@]}"'), cwd=opted_in_repo) == "allow"

    @pytest.mark.parametrize(
        "command",
        ["g\\it push", 'gi""t push', "gi\\\nt push"],
        ids=["backslash", "empty-quotes", "continuation"],
    )
    def test_split_git_word_allowed_as_a_known_gap(self, isolated_home, opted_in_repo, command):
        """The gate's `git` prefilter reads the raw text, so it exits before any parse."""
        assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=opted_in_repo) == "allow"


class TestRelocationFromALockedWorktree:
    """The session runs in a linked worktree whose lock it already holds, so only the fast path can skip the parse."""

    @pytest.fixture
    def locked_trees(self, opted_in_with_worktree):
        main_tree, worktree = opted_in_with_worktree
        assert run_hook(WORKTREE_HOOK, bash_input("git commit -m foo"), cwd=worktree) == "allow"
        assert _worktree_lock_reason(worktree) is not None
        return main_tree, worktree

    @pytest.mark.parametrize(
        "command",
        [
            "if [ -d x ]; then cd x; fi; git commit -m y",
            "pushd <main> && git push",
            "popd && git push",
            "builtin cd <main> && git push",
        ],
        ids=["conditional-cd", "pushd", "popd", "builtin-cd"],
    )
    def test_write_after_a_relocation_denied(self, locked_trees, command):
        main_tree, worktree = locked_trees

        assert_denies(_with_paths(command, main_tree, worktree), worktree, UNCERTAIN_CWD_WRITE)

    def test_write_after_an_uncertain_cd_names_a_separate_bash_call(self, locked_trees):
        _, worktree = locked_trees

        assert_denies(
            f"[ -d x ] && cd x; cd {worktree} && git add -A", worktree, "Run this in its own Bash call"
        )

    @pytest.mark.parametrize(
        "command",
        ["c\\d <main> && git push", "c\\\nd <main> && git push", "git -\\\nC <main> push"],
        ids=["backslash-in-cd", "continuation-in-cd", "continuation-in-c-flag"],
    )
    def test_split_relocation_word_allowed_as_a_known_gap(self, locked_trees, command):
        """The fast path reads the raw text, so it allows the write without a parse."""
        main_tree, worktree = locked_trees
        command = _with_paths(command, main_tree, worktree)

        assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=worktree) == "allow"

    def test_heredoc_commit_message_allowed(self, locked_trees):
        _, worktree = locked_trees
        command = "git commit -m \"$(cat <<'EOF'\nfirst line\n\nsecond line\nEOF\n)\""

        assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=worktree) == "allow"


# The two members that deny: shfmt's tree still shows a git write beside the text it reads differently from bash.
_CUT_RESIDUAL_MEMBERS_THAT_DENY = frozenset(
    {
        "delimiter-mismatch-delimiter-quoted-in-a-non-last-part",
        "backslash-newline-single-quoted-words-split-inside-backticks",
    }
)
# A renamed-flag member hides no line, and a flush-comment member hides only the rest of one.
_CUT_RESIDUAL_MEMBERS_HIDING_A_LINE = [
    member
    for member in UNGUARDED_DIVERGENCE_MEMBERS
    if member.outcome != RENAMED_FLAG and not member.id.startswith("flush-comment")
]
_CUT_RESIDUAL_MEMBERS_DENIED = [
    member for member in _CUT_RESIDUAL_MEMBERS_HIDING_A_LINE if member.id in _CUT_RESIDUAL_MEMBERS_THAT_DENY
]
_CUT_RESIDUAL_MEMBERS_ALLOWED = [
    member for member in _CUT_RESIDUAL_MEMBERS_HIDING_A_LINE if member.id not in _CUT_RESIDUAL_MEMBERS_THAT_DENY
]


class TestCutResidual:
    """Pins the header's Known gaps line on text shfmt reads differently from bash.

    docs/design-decisions/tokenizing-gates-parse-with-shfmt.md § "Cut residual" records why the gates accept it.
    """

    @pytest.mark.parametrize(
        "member", _CUT_RESIDUAL_MEMBERS_DENIED, ids=[member.id for member in _CUT_RESIDUAL_MEMBERS_DENIED]
    )
    def test_git_write_still_in_the_tree_denied_on_main_tree(self, opted_in_repo, member):
        assert_denies(member.command, opted_in_repo, UNCERTAIN_CWD_WRITE)

    @pytest.mark.parametrize(
        "member", _CUT_RESIDUAL_MEMBERS_ALLOWED, ids=[member.id for member in _CUT_RESIDUAL_MEMBERS_ALLOWED]
    )
    def test_git_push_in_a_hidden_line_allowed_on_main_tree(self, isolated_home, opted_in_repo, member):
        assert FLAG_AND_PATH in member.command
        command = member.command.replace(FLAG_AND_PATH, "git push")

        assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=opted_in_repo) == "allow"

    @pytest.mark.parametrize(
        "command",
        ['( echo "x"#; git push\n)\n', 'cd <wt> && case x in x) echo "a"#; cd <main>\n;; esac; git push'],
        ids=["subshell", "hidden-cd-in-a-case-arm"],
    )
    def test_flush_comment_hiding_the_rest_of_a_line_allowed(self, opted_in_with_worktree, command):
        main_tree, worktree = opted_in_with_worktree
        command = _with_paths(command, main_tree, worktree)

        assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=main_tree) == "allow"


class TestParseFailureDenies:
    @pytest.mark.parametrize(
        "command",
        ['git commit -m "unbalanced', "git status <<EOF\nno terminator"],
        ids=["unbalanced-quote", "unterminated-heredoc"],
    )
    def test_command_shfmt_rejects_denies(self, opted_in_repo, command):
        require_shfmt()

        assert_denies(command, opted_in_repo, f"{INVALID_BASH_CLAUSE}. {VALID_BASH_SENTENCE}")

    def test_carriage_return_denies_with_the_valid_bash_sentence(self, opted_in_repo):
        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git status\r"), cwd=opted_in_repo)

        assert reason is not None
        assert f"{INVALID_BASH_CLAUSE}. {VALID_BASH_SENTENCE}" in reason
        assert FILE_WORKAROUND not in reason
        assert TOOL_FAULT_SENTENCE not in reason

    def test_over_cap_command_denies(self, opted_in_repo):
        assert_denies("git status " + "#" * MAX_PARSE_BYTES, opted_in_repo, OVERSIZE_CLAUSE)

    def test_unread_parser_records_deny(self, opted_in_repo):
        """A failed here-string redirect skips the record loop. The exported `read` shim stands in for that failure."""
        require_shfmt()
        shim = {"BASH_FUNC_read%%": '() { [[ "${2-}" == rec_type ]] && return 1; builtin read "$@"; }'}

        reason = run_hook_reason(WORKTREE_HOOK, bash_input("git status"), cwd=opted_in_repo, extra_env=shim)

        assert reason is not None and "the parsed records of this command could not be read" in reason, reason
        assert _OPTOUT_DEFER_TO_ENGINEER_TEXT in reason
        assert run_hook(WORKTREE_HOOK, bash_input("git status"), cwd=opted_in_repo) == "allow"

    @pytest.mark.parametrize(
        "command", ["git status " + "#" * MAX_PARSE_BYTES, "git status\r"], ids=["over-cap", "carriage-return"]
    )
    def test_unlinked_module_denies_naming_the_link(self, opted_in_repo, tmp_path, command):
        hook = copy_hook_beside_lib(tmp_path / "hooks", WORKTREE_HOOK, module_source=None)

        reason = run_hook_reason(hook, bash_input(command), cwd=opted_in_repo)

        assert reason is not None
        assert f"{NOT_LINKED_CLAUSE}. {TOOL_FAULT_SENTENCE}" in reason

    def test_shfmt_receives_the_module_argv(self, opted_in_repo, tmp_path):
        path, stub = path_with_stub_shfmt(tmp_path / "_stub_shfmt", tree=TREE_WITHOUT_A_COMMAND)

        run_hook(WORKTREE_HOOK, bash_input("git status"), cwd=opted_in_repo, extra_env={"PATH": path})

        assert [call.argv for call in stub.calls()] == [list(shell_syntax_tree.SHFMT_ARGV[1:])]

    def test_tree_with_an_unknown_node_type_denies(self, opted_in_repo, tmp_path):
        path, _stub = path_with_stub_shfmt(tmp_path / "_stub_shfmt", tree=TREE_WITH_AN_UNKNOWN_TYPE)

        assert_denies("git status", opted_in_repo, UNRECOGNIZED_TREE_CLAUSE, extra_env={"PATH": path})

    @pytest.mark.parametrize("session", ["main-tree", "unlocked-worktree"])
    def test_tree_of_no_input_denies_a_write(self, opted_in_with_worktree, tmp_path, session):
        """A shfmt wrapper that reads none of the command prints a tree with no root `Pos`."""
        main_tree, worktree = opted_in_with_worktree
        path, _stub = path_with_stub_shfmt(tmp_path / "_stub_shfmt", tree=TREE_WITHOUT_A_COMMAND)

        assert_denies(
            "git push",
            main_tree if session == "main-tree" else worktree,
            f"{UNRECOGNIZED_TREE_CLAUSE}. {TOOL_FAULT_SENTENCE}",
            extra_env={"PATH": path},
        )

    def test_statement_without_its_command_key_allows_the_write_as_a_known_gap(self, opted_in_repo, tmp_path):
        """Pins the header's dropped-key line: a key shfmt stops writing takes the write with it.

        docs/design-decisions/tokenizing-gates-parse-with-shfmt.md § "Dropped key" records the limit.
        """
        statement = stmt(call_expr("git", "push"))
        tree = file_tree(statement)
        path, _stub = path_with_stub_shfmt(tmp_path / "_stub_shfmt", tree=tree_json(tree).decode())
        assert_denies("git push", opted_in_repo, MAIN_TREE_WRITE, extra_env={"PATH": path})

        del statement["Cmd"]
        path, _stub = path_with_stub_shfmt(tmp_path / "_stub_shfmt_dropped", tree=tree_json(tree).decode())

        assert run_hook(WORKTREE_HOOK, bash_input("git push"), cwd=opted_in_repo, extra_env={"PATH": path}) == "allow"

    def test_tree_without_the_background_key_allows_the_write_as_a_known_gap(
        self, opted_in_with_worktree, tmp_path
    ):
        """Pins the header's dropped-key line: without `Background`, the `cd` reads as one that moved the shell."""
        main_tree, worktree = opted_in_with_worktree
        command = f"cd {worktree} & git push"
        tree = json.loads(tree_real_shfmt_prints_for(command))
        assert_denies(command, main_tree, UNCERTAIN_CWD_WRITE)
        del tree["Stmts"][0]["Background"]
        path, _stub = path_with_stub_shfmt(tmp_path / "_stub_shfmt", tree=json.dumps(tree))

        assert run_hook(WORKTREE_HOOK, bash_input(command), cwd=main_tree, extra_env={"PATH": path}) == "allow"
