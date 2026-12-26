"""Tests for guard-settings-session-keys.sh."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess

import pytest
from helpers import (
    HOOKS_DIR,
    SCRIPTS_DIR,
    SETTINGS_BASE_JSON,
    bash_input,
    build_path_without,
    edit_input,
    link_bash_into,
    print_mode_json,
    run_hook,
    run_hook_reason,
    stage_settings,
    write_prelude_then_exec_real_shim,
)

GUARD_SETTINGS_SESSION_KEYS_HOOK = HOOKS_DIR / "guard-settings-session-keys.sh"

# The stderr warning the hook prints when it allows because it could not finish
# comparing the staged file.
_NOT_EVALUATED_WARNING = "did not evaluate this commit"

# The phrase the deny reason carries when the staged file is unreadable or is
# not exactly one JSON object.
_NOT_ONE_JSON_OBJECT_REASON = "is not exactly one JSON object"

# The remedy phrase the deny reason carries to keep a conflicted file's
# incoming side from being dropped by unstaging.
_DO_NOT_UNSTAGE_REMEDY = "do not unstage the file"

# The deny reason is prose; the key list is the only structured part, so
# pull that segment out and compare as a set. Asserting on the raw sentence
# would fail on a reworded message or a reordered GUARDED_KEYS_JSON without
# the hook's behavior having changed.
# Matches up to the literal ". These keys" that follows the list, not the
# first bare ".": a nested guarded key's own dotted path (e.g.
# "env.CLAUDE_CODE_EFFORT_LEVEL") contains a "." that a naive
# stop-at-first-period pattern would truncate on.
# `branch_label` defaults to "main" to match settings_repo's fixture branch —
# pass the actual resolved value (or "the default branch") when testing
# against a different or unresolved default branch.
def names_changed_keys(reason: str | None, branch_label: str = "main") -> set[str]:
    """Return the guarded key names the deny reason reports as changed."""
    assert reason is not None, "hook allowed the commit; expected a deny reason"
    segment = re.compile(rf"differs from {re.escape(branch_label)} on: (.*?)\. These keys")
    match = segment.search(reason)
    assert match is not None, f"deny reason did not name the changed keys: {reason}"
    return set(match.group(1).split())


def _assert_evaluated_allow(repo, command: str, extra_env: dict | None = None) -> None:
    """Assert the hook allowed `command` after comparing the staged file.

    A silent allow is also what a hook that failed to run the comparison
    produces, so the stderr warning for that failure must be absent too.
    """
    env = dict(os.environ)
    if extra_env is not None:
        env.update(extra_env)
    result = subprocess.run(
        [str(GUARD_SETTINGS_SESSION_KEYS_HOOK)],
        input=json.dumps(bash_input(command)),
        capture_output=True,
        text=True,
        cwd=repo,
        env=env,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    assert _NOT_EVALUATED_WARNING not in result.stderr


@pytest.fixture
def settings_repo(tmp_path):
    """Git repo with a main branch and a staged settings.base.json change.

    Mirrors the structure the hook sees at commit time: a committed
    baseline on `main`, then a staged modification in the working tree.
    The repo path matches `claude/.claude/settings.base.json` — the exact
    path the hook checks for. Fakes the origin/main ref (no real remote)
    so the hook's default-branch resolution succeeds against this repo,
    the same as it would against a real clone. The fixture sets up both
    origin/HEAD (a symbolic ref) and origin/main directly, so it
    satisfies whichever of the two resolution paths the hook takes.
    """
    repo = tmp_path / "settings-repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
    subprocess.run(
        ["git", "checkout", "-b", "main"],
        cwd=repo, check=True, capture_output=True,
    )
    # Create the settings.base.json at the repo-relative path the hook checks.
    settings_dir = repo / "claude" / ".claude"
    settings_dir.mkdir(parents=True)
    settings_file = settings_dir / "settings.base.json"
    settings_file.write_text('{"model": "sonnet", "effortLevel": "normal"}\n')
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)
    subprocess.run(
        ["git", "update-ref", "refs/remotes/origin/main", "HEAD"],
        cwd=repo, check=True,
    )
    subprocess.run(
        ["git", "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main"],
        cwd=repo, check=True,
    )
    return repo, settings_file


def _init_settings_repo_on_branch(repo, branch: str, settings_content: str):
    """Same repo shape as `settings_repo`, parameterized on the checked-out
    branch name and initial settings.json content — shared by the fixtures
    below that exercise `_lib_default_branch_or_guess`'s candidate-probe and
    unresolvable paths through the real hook, not just in isolation
    (test_lib_git_refs.py)."""
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", branch], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
    settings_dir = repo / "claude" / ".claude"
    settings_dir.mkdir(parents=True)
    settings_file = settings_dir / "settings.base.json"
    settings_file.write_text(settings_content)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)
    return settings_file


def _advance_origin_main_to_head(repo) -> None:
    """Fast-forward the faked origin/main ref (see settings_repo) to the
    repo's current HEAD. A test that commits a new baseline on local main
    must call this too, or the hook's origin/main comparison (see
    guard-settings-session-keys.sh) still reads the earlier commit instead
    of the baseline the test just established."""
    subprocess.run(
        ["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=repo, check=True
    )


def _commit_unguarded_origin_baseline(repo, settings_file) -> None:
    """Replace the fixture's committed settings.base.json, and origin/main with
    it, by one holding no guarded key. A staged file the hook cannot compare
    then denies for that reason alone, not because main's keys read as changed."""
    settings_file.write_text('{"unrelatedTestKey": "value"}\n')
    subprocess.run(
        ["git", "commit", "-q", "-am", "baseline with no guarded key"],
        cwd=repo, check=True,
    )
    _advance_origin_main_to_head(repo)


@pytest.fixture
def settings_repo_candidate_probe_only(tmp_path):
    """Git repo whose default branch resolves only via the candidate-probe
    fallback: origin/develop exists, but no origin/HEAD symbolic ref does.
    For a test proving that fallback path reaches the real hook, not just
    the isolated _lib_default_branch_or_guess helper (test_lib_git_refs.py)."""
    repo = tmp_path / "settings-repo-develop"
    settings_file = _init_settings_repo_on_branch(
        repo, "develop", '{"model": "sonnet", "effortLevel": "normal"}\n'
    )
    subprocess.run(
        ["git", "update-ref", "refs/remotes/origin/develop", "HEAD"],
        cwd=repo, check=True,
    )
    return repo, settings_file


@pytest.fixture
def settings_repo_unresolvable_default_branch(tmp_path):
    """Git repo with no origin remote configured at all: no origin/HEAD
    symbolic ref and no origin/{main,master,develop} ref. For a test
    proving the hook's fail-safe MAIN_CONTENT="" fallback holds through the
    actual script, not just _lib_default_branch_or_guess in isolation."""
    repo = tmp_path / "settings-repo-no-remote"
    settings_file = _init_settings_repo_on_branch(
        repo, "main", '{"model": "sonnet", "effortLevel": "normal"}\n'
    )
    return repo, settings_file


@pytest.fixture
def settings_repo_file_absent_from_default_branch(tmp_path):
    """Git repo whose resolved default branch (origin/main) never had
    claude/.claude/settings.base.json committed at all -- the realistic shape
    when the file is staged for the first time, never committed to any ref.
    Distinct from settings_repo, where the default branch has the file but
    is simply missing one key."""
    repo = tmp_path / "settings-repo-file-absent"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
    (repo / "README.md").write_text("no settings.json yet\n")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        ["git", "commit", "-q", "-m", "init without settings.json"], cwd=repo, check=True
    )
    subprocess.run(
        ["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=repo, check=True
    )
    settings_dir = repo / "claude" / ".claude"
    settings_dir.mkdir(parents=True)
    settings_file = settings_dir / "settings.base.json"
    return repo, settings_file


@pytest.fixture
def settings_repo_dangling_default_branch_symref_live_main(tmp_path):
    """origin/HEAD symbolically points at refs/remotes/origin/nonexistent,
    which was never created (dangling). Unlike
    settings_repo_unresolvable_default_branch, origin/main exists as a
    real, resolvable ref with committed settings.json content. It is
    reachable only via the candidate-probe fallback, since the
    symbolic-ref path's target-verification step fails on the dangling
    nonexistent ref. For a test proving the hook still denies via its own
    git-show existence check against the guessed name, even though the
    guess happens to name a real, resolvable branch
    (docs/design-decisions.md #54)."""
    repo = tmp_path / "settings-repo-dangling-symref-live-main"
    settings_file = _init_settings_repo_on_branch(
        repo, "main", '{"model": "sonnet", "effortLevel": "normal"}\n'
    )
    subprocess.run(
        ["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=repo, check=True
    )
    subprocess.run(
        ["git", "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/nonexistent"],
        cwd=repo, check=True,
    )
    return repo, settings_file


@pytest.fixture
def settings_repo_dangling_symref_candidate_probe_file_absent(tmp_path):
    """origin/HEAD symbolically points at refs/remotes/origin/nonexistent,
    which was never created (dangling), so the narrow layer fails and
    _lib_default_branch_or_guess falls through to the candidate probe.
    That probe lands on origin/main, a real, resolvable ref -- but one
    that never had claude/.claude/settings.base.json committed at all.
    Distinct from settings_repo_file_absent_from_default_branch, which
    reaches the same "file absent from the resolved branch" state without
    an origin/HEAD ref of any kind, so it never exercises the
    dangling-symref path specifically."""
    repo = tmp_path / "settings-repo-dangling-symref-candidate-file-absent"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
    (repo / "README.md").write_text("no settings.json yet\n")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        ["git", "commit", "-q", "-m", "init without settings.json"], cwd=repo, check=True
    )
    subprocess.run(
        ["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=repo, check=True
    )
    subprocess.run(
        ["git", "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/nonexistent"],
        cwd=repo, check=True,
    )
    settings_dir = repo / "claude" / ".claude"
    settings_dir.mkdir(parents=True)
    settings_file = settings_dir / "settings.base.json"
    return repo, settings_file


class TestGuardSettingsSessionKeys:
    def test_model_change_denies_commit(self, settings_repo):
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'update settings'"),
                cwd=repo,
            )
            == "deny"
        )

    def test_guarded_key_change_with_large_staged_path_list_denied(self, settings_repo):
        """Required regression test: a guarded-key change is still denied when
        settings.base.json sorts first in a staged name list above pipe capacity.
        The mechanism is the one in the LARGE_MULTILINE_TAIL comment in
        tests/helpers.py, with git's staged name list as the writer."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        blob_sha = subprocess.run(
            ["git", "hash-object", "-w", "--stdin"],
            cwd=repo, input="filler\n", capture_output=True, text=True, check=True,
        ).stdout.strip()
        # The list must exceed the pipe capacity plus one grep read so the pipe form misses reliably.
        # 3,000 paths of 70 bytes each sort after "claude/" and total about 210 KB.
        index_entries = "".join(
            f"100644 {blob_sha}\tzz/{path_number:05d}-{'p' * 60}\n" for path_number in range(3_000)
        )
        subprocess.run(
            ["git", "update-index", "--add", "--index-info"],
            cwd=repo, input=index_entries, text=True, check=True,
        )

        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'update settings'"),
            cwd=repo,
        )

        assert names_changed_keys(reason) == {"model"}

    def test_git_failure_on_staged_name_list_allows(self, settings_repo, tmp_path):
        """Fail-open pin: a nonzero `git diff --cached` exit allows the commit
        without scanning the partial name list it printed, even with a
        guarded-key change staged."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        real_git = shutil.which("git")
        shim_dir = tmp_path / "failing-diff-cached-git"
        shim_dir.mkdir()
        shim = shim_dir / "git"
        shim.write_text(
            "#!/bin/bash\n"
            'for arg in "$@"; do [ "$arg" = "--cached" ] && { echo claude/.claude/settings.base.json; exit 1; }; done\n'
            f'exec "{real_git}" "$@"\n'
        )
        shim.chmod(0o755)

        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'update settings'"),
                cwd=repo,
                extra_env={"PATH": f"{shim_dir}:{os.environ['PATH']}"},
            )
            == "allow"
        )

    def test_denies_against_origin_main_not_local_main_when_diverged(self, settings_repo):
        """Regression test: gitrevisions(7) resolves a bare `main` against
        refs/heads/main before refs/remotes/origin/main, so an unqualified
        `git show "$DEFAULT_BRANCH:..."` would read local main's content
        rather than the origin/main content _lib_default_branch_or_guess
        actually verified. The comparison must read origin/main.

        Advances local main past origin/main, then stages a change that
        differs from origin/main's guarded values but not from local
        main's advanced ones -- an unqualified bare-name comparison would
        read local main's non-differing content and incorrectly allow.
        """
        repo, settings_file = settings_repo
        settings_file.write_text('{"model": "sonnet", "effortLevel": "high"}\n')
        subprocess.run(
            ["git", "commit", "-am", "advance local main past origin/main"],
            cwd=repo, check=True, capture_output=True,
        )
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "high", "unrelatedTestKey": "value"}\n',
        )
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'stage against diverged local main'"),
            cwd=repo,
        )
        # unrelatedTestKey is not a guarded key, so it never appears here;
        # effortLevel is the guarded key that actually differs from
        # origin/main's committed "normal" -- model matches on both sides.
        assert names_changed_keys(reason) == {"effortLevel"}

    def test_unrelated_settings_change_allows(self, settings_repo):
        """Changing a key outside the guarded set must not block.

        Uses a name the settings schema will never claim, so the test cannot
        be silently invalidated by that key later becoming guarded.
        """
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "unrelatedTestKey": "value"}\n',
        )
        _assert_evaluated_allow(repo, "git commit -m 'add unrelated key'")

    def test_guarded_key_added_where_main_lacks_it_denies(self, settings_repo):
        """A guarded key absent from main and present in staged must block.

        This is the realistic shape: Claude Code adds a key to a settings.json
        whose committed baseline predates it.
        """
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal", "tui": "fullscreen"}\n',
        )
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'key absent from main'"),
                cwd=repo,
            )
            == "deny"
        )

    def test_guarded_key_denies_when_file_absent_from_default_branch_entirely(
        self, settings_repo_file_absent_from_default_branch
    ):
        """A guarded key staged where settings.json doesn't exist on the
        default branch at all must block.

        Distinct from test_guarded_key_added_where_main_lacks_it_denies,
        where the default branch has the file but lacks the key -- here the
        `git show origin/main:...` existence check itself fails, and the
        comparison falls back to the empty-baseline default.
        """
        repo, settings_file = settings_repo_file_absent_from_default_branch
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'add settings.json'"),
            cwd=repo,
        )
        assert names_changed_keys(reason) == {"model", "effortLevel"}

    def test_unguarded_keys_allow_when_file_absent_from_default_branch_entirely(
        self, settings_repo_file_absent_from_default_branch
    ):
        """The first commit that introduces settings.base.json has no baseline
        on the default branch. A staged file holding no guarded key must still
        allow, or that commit would be blocked for every contributor."""
        repo, settings_file = settings_repo_file_absent_from_default_branch
        stage_settings(repo, settings_file, '{"unrelatedTestKey": "value"}\n')
        _assert_evaluated_allow(repo, "git commit -m 'add settings.base.json'")

    def test_guarded_key_set_to_false_against_absent_denies(self, settings_repo):
        """An explicit false must not read as equal to the key being absent.

        `// ""` would collapse false, null, and absent to one value; the
        comparator distinguishes presence from value so booleans stay guarded.
        """
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "skipWorkflowUsageWarning": false}\n',
        )
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'explicit false'"),
                cwd=repo,
            )
            == "deny"
        )

    def test_guarded_key_set_to_null_against_absent_denies(self, settings_repo):
        """An explicit null must not read as equal to the key being absent."""
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal", "theme": null}\n',
        )
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'explicit null'"),
                cwd=repo,
            )
            == "deny"
        )

    def test_settings_not_staged_allows(self, settings_repo):
        """If settings.json is not staged, the hook has no opinion."""
        repo, settings_file = settings_repo
        # Stage a different file, not settings.json.
        other = repo / "other.txt"
        other.write_text("change\n")
        subprocess.run(["git", "add", "other.txt"], cwd=repo, check=True)
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'other change'"),
                cwd=repo,
            )
            == "allow"
        )

    def test_non_commit_command_allows(self, settings_repo):
        """Hook only fires on git commit; other commands pass through."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus"}\n')
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git status"),
                cwd=repo,
            )
            == "allow"
        )

    def test_non_bash_tool_allows(self, settings_repo):
        """Edit/Write tool calls pass through — hook is Bash-only."""
        repo, settings_file = settings_repo
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                edit_input(str(settings_file)),
                cwd=repo,
            )
            == "allow"
        )

    @pytest.mark.parametrize(
        "command",
        [
            "git merge --continue",
            "git rebase --continue",
            "git cherry-pick --continue",
            "git revert --continue",
            "git -c core.editor=true commit -m 'update settings'",
            "GIT_EDITOR=true git merge --continue",
        ],
    )
    def test_continue_and_concluding_forms_reach_the_guard(self, settings_repo, command):
        """Every commit-concluding shape reaches the guarded-key check,
        including `git rebase --continue` -- this gate's recourse is
        mechanical (unstage the key), so unlike require-code-review.sh it
        stays armed on the one shape the rebase carve-out excludes from the
        marker gates."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus"}\n')
        assert run_hook(GUARD_SETTINGS_SESSION_KEYS_HOOK, bash_input(command), cwd=repo) == "deny"

    @pytest.mark.parametrize(
        "command",
        [
            "git merge origin/main",
            "git rebase --abort",
            "git rebase --skip",
            "git commit-tree abc123",
        ],
    )
    def test_non_concluding_forms_do_not_reach_the_guard(self, settings_repo, command):
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus"}\n')
        assert run_hook(GUARD_SETTINGS_SESSION_KEYS_HOOK, bash_input(command), cwd=repo) == "allow"

    def test_deny_message_mentions_settings_json(self, settings_repo):
        """Deny reason must reference settings.base.json so the agent knows what to unstage."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'update settings'"),
            cwd=repo,
        )
        assert reason is not None
        assert "git restore --staged claude/.claude/settings.base.json" in reason
        assert names_changed_keys(reason) == {"model"}

    def test_deny_message_scopes_never_commit_to_any_base_env_key_without_proceed_clause(
        self, settings_repo
    ):
        """The gate has no proceed path, so the reason must not tell the engineer to commit the changed keys if intended."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus"}\n')
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'update settings'"),
            cwd=repo,
        )
        assert reason is not None
        assert "only if intentional" not in reason
        assert "proceed" not in reason
        assert "deliberate update" not in reason
        assert "Never commit autoMode, skillListingBudgetFraction, or any env key in base" in reason
        assert "render-settings.sh refuses to render" in reason

    def test_deny_message_names_slash_model_and_slash_effort_as_the_writers(self, settings_repo):
        """The reason tells the engineer which Claude Code commands write the
        guarded keys, so a staged value reads as local state, not a hand edit."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus"}\n')
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'update settings'"),
            cwd=repo,
        )
        assert reason is not None
        assert "model from /model" in reason
        assert "modelSettings from /effort" in reason

    def test_deny_message_names_multiple_changed_keys(self, settings_repo):
        """Every guarded key that differs is named, and no key that does not."""
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "opus", "effortLevel": "normal", "tui": "fullscreen"}\n',
        )
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'model and tui'"),
            cwd=repo,
        )
        assert names_changed_keys(reason) == {"model", "tui"}

    def test_deny_message_names_both_nested_keys(self, settings_repo):
        """Nested mirror of test_deny_message_names_multiple_changed_keys."""
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"CLAUDE_CODE_EFFORT_LEVEL": "high", "ANTHROPIC_MODEL": "opus"}}\n',
        )
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'nested routing override'"),
            cwd=repo,
        )
        assert names_changed_keys(reason) == {
            "env.CLAUDE_CODE_EFFORT_LEVEL", "env.ANTHROPIC_MODEL",
        }

    def test_object_valued_guarded_key_ignores_key_order(self, settings_repo):
        """Reordering an object-valued guarded key's own keys is not a change.

        Comparing stringified values would report this as changed, since
        neither jq's tostring nor tojson canonicalizes object key order.
        """
        repo, settings_file = settings_repo
        settings_file.write_text('{"model": "sonnet", "tui": {"a": 1, "b": 2}}\n')
        subprocess.run(["git", "add", "."], cwd=repo, check=True)
        subprocess.run(
            ["git", "commit", "-q", "-m", "object-valued baseline"],
            cwd=repo, check=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo, settings_file, '{"model": "sonnet", "tui": {"b": 2, "a": 1}}\n'
        )
        _assert_evaluated_allow(repo, "git commit -m 'reorder object keys'")

    def test_malformed_staged_settings_denies(self, settings_repo):
        """A truncated staged file denies for being unreadable, not for a key diff.

        The fixture's main carries `model` and `effortLevel`, so a hook that
        read the content as {} would still deny, but with a changed-keys reason.
        """
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "sonnet", "effortLev')
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'truncated settings'"),
            cwd=repo,
        )
        assert reason is not None
        assert _NOT_ONE_JSON_OBJECT_REASON in reason
        assert "differs from" not in reason

    def test_malformed_staged_file_denies_against_base_without_guarded_key(self, settings_repo):
        """A truncated staged file carrying a guarded key denies even when
        origin/main holds none, the case a {} reading would have allowed."""
        repo, settings_file = settings_repo
        _commit_unguarded_origin_baseline(repo, settings_file)
        stage_settings(repo, settings_file, '{"model": "opus", "effortLev')
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'truncated settings'"),
            cwd=repo,
        )
        assert reason is not None
        assert _NOT_ONE_JSON_OBJECT_REASON in reason

    def test_malformed_staged_file_denies_when_file_absent_from_default_branch(
        self, settings_repo_file_absent_from_default_branch
    ):
        """A truncated staged file carrying a guarded key denies when origin/main
        has no settings.base.json at all."""
        repo, settings_file = settings_repo_file_absent_from_default_branch
        stage_settings(repo, settings_file, '{"model": "opus", "effortLev')
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'add truncated settings'"),
            cwd=repo,
        )
        assert reason is not None
        assert _NOT_ONE_JSON_OBJECT_REASON in reason

    @pytest.mark.parametrize(
        "staged_content",
        [
            "",
            "[]",
            '"x"\n',
            "5\n",
            "null\n",
            "false\n",
            '{"model": "opus"}\n{"unrelatedTestKey": "value"}\n',
        ],
        ids=["empty_file", "array", "string", "number", "null", "false", "two_documents"],
    )
    def test_staged_file_that_is_not_one_json_object_denies(self, settings_repo, staged_content):
        """Empty content, a top-level non-object, and several documents each deny
        against a base with no guarded key. The two-document case is one a bare
        `jq -e 'type == "object"'` accepts, because the last document is an object.
        `null` and `false` are the documents jq's `//` operator reads as `{}`."""
        repo, settings_file = settings_repo
        _commit_unguarded_origin_baseline(repo, settings_file)
        stage_settings(repo, settings_file, staged_content)
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'unusable settings'"),
            cwd=repo,
        )
        assert reason is not None
        assert _NOT_ONE_JSON_OBJECT_REASON in reason

    def test_staged_deletion_of_settings_denies(self, settings_repo):
        """A staged deletion makes `git show :<path>` fail, which denies even
        against a base with no guarded key."""
        repo, settings_file = settings_repo
        _commit_unguarded_origin_baseline(repo, settings_file)
        subprocess.run(
            ["git", "rm", "-q", "--cached", "claude/.claude/settings.base.json"],
            cwd=repo, check=True,
        )
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'delete settings'"),
            cwd=repo,
        )
        assert reason is not None
        assert _NOT_ONE_JSON_OBJECT_REASON in reason

    def test_staged_move_of_settings_away_denies(self, settings_repo):
        """A staged move lists only the destination under git's default rename
        detection, so the hook must turn renames off to see the base file go.
        The repo-local `diff.renames` pins the setting the hook must override."""
        repo, settings_file = settings_repo
        _commit_unguarded_origin_baseline(repo, settings_file)
        subprocess.run(["git", "config", "diff.renames", "copies"], cwd=repo, check=True)
        subprocess.run(
            [
                "git", "mv",
                "claude/.claude/settings.base.json",
                "claude/.claude/settings.moved.json",
            ],
            cwd=repo, check=True,
        )
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'move settings'"),
            cwd=repo,
        )
        assert reason is not None
        assert _NOT_ONE_JSON_OBJECT_REASON in reason

    def test_unmerged_settings_denies_with_do_not_unstage_remedy(self, settings_repo):
        """A conflicted merge leaves no stage-0 index entry, so the staged file is
        unreadable. Unstaging it there keeps only the HEAD side, so the deny
        reason must steer a merge in progress away from that remedy."""
        repo, settings_file = settings_repo
        _commit_unguarded_origin_baseline(repo, settings_file)
        original_branch = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=repo, check=True, capture_output=True, text=True,
        ).stdout.strip()
        subprocess.run(
            ["git", "checkout", "-q", "-b", "side"], cwd=repo, check=True
        )
        settings_file.write_text('{"unrelatedTestKey": "side value"}\n')
        subprocess.run(
            ["git", "commit", "-q", "-am", "side value"], cwd=repo, check=True
        )
        subprocess.run(
            ["git", "checkout", "-q", original_branch], cwd=repo, check=True
        )
        settings_file.write_text('{"unrelatedTestKey": "head value"}\n')
        subprocess.run(
            ["git", "commit", "-q", "-am", "head value"], cwd=repo, check=True
        )
        subprocess.run(
            ["git", "merge", "side"], cwd=repo, check=False, capture_output=True
        )
        unmerged = subprocess.run(
            ["git", "ls-files", "-u"],
            cwd=repo, check=True, capture_output=True, text=True,
        ).stdout
        assert "claude/.claude/settings.base.json" in unmerged

        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit --no-edit"),
            cwd=repo,
        )

        assert reason is not None
        assert _NOT_ONE_JSON_OBJECT_REASON in reason
        assert _DO_NOT_UNSTAGE_REMEDY in reason

    @pytest.mark.parametrize(
        "look_alike_path",
        [
            "vendor/x/claude/.claude/settings.base.json",
            "claude/.claude/settings.base.json.orig",
            "claude/.claude/settings-base.json",
        ],
        ids=["prefixed_path", "suffixed_path", "dot_replaced_path"],
    )
    def test_staged_look_alike_path_allows_when_real_path_not_staged(
        self, settings_repo_file_absent_from_default_branch, look_alike_path
    ):
        """A staged path that contains the guarded path after a prefix or before a
        suffix, or that differs from it only where it has a dot, is not the
        guarded file, so a commit staging only it is not denied for an unreadable
        index entry."""
        repo, _ = settings_repo_file_absent_from_default_branch
        look_alike = repo / look_alike_path
        look_alike.parent.mkdir(parents=True, exist_ok=True)
        look_alike.write_text('{"model": "opus"}\n')
        subprocess.run(["git", "add", look_alike_path], cwd=repo, check=True)
        _assert_evaluated_allow(repo, "git commit -m 'stage a look-alike path'")

    def test_outside_git_repo_allows(self, tmp_path):
        non_repo = tmp_path / "not-a-repo"
        non_repo.mkdir()
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m foo"),
                cwd=non_repo,
            )
            == "allow"
        )

    def test_reads_payload_cwd_not_ambient_cwd(self, settings_repo, tmp_path):
        """Run the hook process from an unrelated directory while the
        payload's `.cwd` points at the staged repo. Ambient resolution
        would find no repo and exit 0 (allow); payload resolution finds
        the guarded-key diff and denies."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        elsewhere = tmp_path / "unrelated"
        elsewhere.mkdir()
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'update settings'", cwd=str(repo)),
                cwd=elsewhere,
            )
            == "deny"
        ), "hook resolved its repo from ambient cwd instead of the payload"

    def test_allows_using_payload_cwd_even_when_ambient_cwd_has_a_guarded_diff(
        self, settings_repo, tmp_path
    ):
        """The ambient cwd sits in a repo WITH a guarded-key diff staged, while
        the payload cwd points outside any repo. Keying off ambient state
        would deny; keying off the payload allows."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        non_repo = tmp_path / "not-a-repo"
        non_repo.mkdir()
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'update settings'", cwd=str(non_repo)),
                cwd=repo,
            )
            == "allow"
        ), "hook denied using the ambient repo's staged diff rather than the payload's"

    def test_empty_string_payload_cwd_falls_back_to_ambient_cwd(self, settings_repo):
        """An explicit `"cwd": ""` in the payload must fall back to ambient
        $PWD identically to an absent cwd key, not read as an outside-repo
        cwd -- the hook's `[ -z "$CWD" ] && CWD="$PWD"` fallback treats an
        empty string the same as absent."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'update settings'", cwd=""),
                cwd=repo,
            )
            == "deny"
        )

    def test_non_string_payload_cwd_allows_rather_than_erroring(self, settings_repo):
        """A non-string `.cwd` stringifies, fails the git work-tree check, and
        the gate allows. The harness populates `.cwd` as a string, so the gap
        is accepted."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        payload = {
            "tool_name": "Bash",
            "tool_input": {"command": "git commit -m 'update settings'"},
            "cwd": 12345,
        }
        assert run_hook(GUARD_SETTINGS_SESSION_KEYS_HOOK, payload, cwd=repo) == "allow"

    def test_chained_add_commit_with_already_staged_model_change_denies(self, settings_repo):
        """The file is already in the index, so the chain's `git add` changes
        nothing the gate reads. This pins the pre-staged form only; the next
        test pins the chain with an unstaged edit."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "haiku", "effortLevel": "normal"}\n')
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git add . && git commit -m update"),
                cwd=repo,
            )
            == "deny"
        )

    def test_chained_add_of_an_unstaged_guarded_edit_bypasses_the_gate(self, settings_repo):
        """Known, accepted gap: the gate reads the index before the chain's
        `git add` runs, so a guarded-key edit that is modified but not staged
        goes unseen. deny-invisible-commit-content.sh denies the chain itself;
        see test_deny_invisible_commit_content.py::test_chained_add_then_commit_denied."""
        repo, settings_file = settings_repo
        settings_file.write_text('{"model": "haiku", "effortLevel": "normal"}\n')
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git add . && git commit -m update"),
                cwd=repo,
            )
            == "allow"
        )

    def test_empty_staged_diff_allows(self, settings_repo):
        """No staged changes → let git decide (nothing staged case)."""
        repo, settings_file = settings_repo
        # Ensure nothing is staged.
        subprocess.run(["git", "reset", "HEAD", "--", "."], cwd=repo, check=True)
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m foo"),
                cwd=repo,
            )
            == "allow"
        )

    def test_candidate_probe_only_default_branch_reaches_hook_and_denies(
        self, settings_repo_candidate_probe_only
    ):
        """No origin/HEAD symbolic ref, only origin/develop — the hook must
        resolve the default branch via _lib_default_branch_or_guess's
        candidate-probe fallback and name it correctly in the deny
        message, not fall back to "main"."""
        repo, settings_file = settings_repo_candidate_probe_only
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'update settings'"),
            cwd=repo,
        )
        assert reason is not None
        assert "differs from develop on:" in reason
        assert "differs from main on:" not in reason

    def test_unresolvable_default_branch_reaches_hook_and_denies_with_fallback_text(
        self, settings_repo_unresolvable_default_branch
    ):
        """No origin remote at all, so _lib_default_branch_or_guess returns
        empty and MAIN_CONTENT falls back to "", running the guarded-key
        comparison against an empty baseline.
        Proves the fail-safe fallback holds through the actual script, not
        just _lib_default_branch_or_guess in isolation (test_lib_git_refs.py).
        Asserts the deny message carries the literal "the default branch"
        fallback text from ${DEFAULT_BRANCH:-the default branch}."""
        repo, settings_file = settings_repo_unresolvable_default_branch
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'update settings'"),
            cwd=repo,
        )
        assert reason is not None
        assert "differs from the default branch on:" in reason

    def test_unchanged_guarded_value_still_denies_when_default_branch_unresolvable(
        self, settings_repo_unresolvable_default_branch
    ):
        """Pins the documented false-positive tradeoff: with no default
        branch resolvable, MAIN_CONTENT falls back to "", so a guarded key
        registers as "changed" even when its value is byte-identical to
        what was committed locally -- only an unrelated, non-guarded key
        actually changed in this staged diff."""
        repo, settings_file = settings_repo_unresolvable_default_branch
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal", "unrelatedTestKey": "value"}\n',
        )
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'add unrelated key'"),
            cwd=repo,
        )
        assert names_changed_keys(reason, branch_label="the default branch") == {
            "model", "effortLevel",
        }

    def test_unrelated_settings_change_allows_when_default_branch_unresolvable(
        self, settings_repo_unresolvable_default_branch
    ):
        """With no default branch resolvable, the empty-baseline comparison
        reads as unchanged, so a settings.base.json holding only a non-guarded
        key still allows. The fallback denies on content, not unconditionally."""
        repo, settings_file = settings_repo_unresolvable_default_branch
        stage_settings(repo, settings_file, '{"unrelatedTestKey": "value"}\n')
        _assert_evaluated_allow(repo, "git commit -m 'add unrelated key'")

    def test_dangling_symref_falls_through_to_live_main_guess_and_denies(
        self, settings_repo_dangling_default_branch_symref_live_main
    ):
        """origin/HEAD's symbolic ref dangles, so
        _lib_default_branch_or_guess's narrow layer fails and it falls
        through to the candidate probe, which lands on the real, resolvable
        origin/main -- a wrong-but-verified guess in a repo whose actual
        default branch is unknown. The hook's own line-87 git-show
        existence check has nothing to reject here (origin/main exists and
        has the file), so this pins that the hook still denies on the
        guessed branch's actual content, not on a resolution failure
        (docs/design-decisions.md #54)."""
        repo, settings_file = settings_repo_dangling_default_branch_symref_live_main
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'update settings'"),
            cwd=repo,
        )
        assert reason is not None
        assert "differs from main on:" in reason
        assert names_changed_keys(reason) == {"model"}

    def test_dangling_symref_falls_through_to_candidate_missing_settings_denies(
        self, settings_repo_dangling_symref_candidate_probe_file_absent
    ):
        """Sibling of test_dangling_symref_falls_through_to_live_main_guess_and_denies
        for the case where the guessed branch lacks settings.json entirely,
        matching test_guarded_key_denies_when_file_absent_from_default_branch_entirely's
        assertion shape but reached via the dangling-symref candidate-probe
        path rather than an absent origin/HEAD ref. Both guarded keys read
        as changed against the empty baseline, since origin/main -- the
        guessed branch -- has no settings.json to diff against at all."""
        repo, settings_file = settings_repo_dangling_symref_candidate_probe_file_absent
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'add settings.json'"),
            cwd=repo,
        )
        assert reason is not None
        assert "differs from main on:" in reason
        assert names_changed_keys(reason) == {"model", "effortLevel"}

    def test_dangling_symref_candidate_missing_settings_allows_unguarded_keys(
        self, settings_repo_dangling_symref_candidate_probe_file_absent
    ):
        """The guessed default branch has no settings.base.json and the staged
        file holds no guarded key, so the commit allows."""
        repo, settings_file = settings_repo_dangling_symref_candidate_probe_file_absent
        stage_settings(repo, settings_file, '{"unrelatedTestKey": "value"}\n')
        _assert_evaluated_allow(repo, "git commit -m 'add settings.base.json'")

    def test_dangling_symref_wrong_guess_matching_staged_value_allows(
        self, settings_repo_dangling_default_branch_symref_live_main
    ):
        """Pins the accepted false-negative narrowing documented in
        docs/design-decisions.md #54: origin/HEAD dangles and the
        candidate probe lands on origin/main, a real but verified-only-in-
        the-sense-of-existing branch -- the repo's true default branch is
        still unknown. The staged guarded-key values happen to match what
        origin/main already has, so the hook allows rather than denying,
        even though it cannot tell this guess is actually correct."""
        repo, settings_file = settings_repo_dangling_default_branch_symref_live_main
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal", "unrelatedTestKey": "value"}\n',
        )
        _assert_evaluated_allow(repo, "git commit -m 'add unrelated key'")

    def _stub_bin_without_timeout(self, tmp_path):
        """Stub PATH with only the binaries this hook's code path invokes
        (`cat`/`jq` via _lib.sh's JSON parsing, `dirname` as a harmless
        superset entry this hook's own bootstrap does not call,
        `sed`/`tr` for _lib_command_concludes_commit's commit-shape match
        (GH-783), `grep` for the staged-file match, `git` for the
        _lib_capped-wrapped diff/show calls), omitting both timeout(1) and
        gtimeout(1). Mirrors test_require_worktree_for_git_writes.py's
        test_python3_absent_denies shape; asserts (does not silently
        under-symlink) when a needed real binary is itself absent."""
        stub_bin = tmp_path / "_stub_bin"
        stub_bin.mkdir()
        for tool in ("cat", "dirname", "git", "grep", "jq", "sed", "tr"):
            real_path = shutil.which(tool)
            assert real_path is not None, f"{tool} must be installed to run this test"
            (stub_bin / tool).symlink_to(real_path)
        link_bash_into(stub_bin)
        return stub_bin

    def test_guarded_key_change_denies_when_neither_timeout_nor_gtimeout_present(
        self, settings_repo, tmp_path
    ):
        """Fail-open regression: with neither binary present, _lib_capped
        runs git uncapped (see _lib.sh) rather than silently skipping — the
        gate must still catch a guarded-key change under this PATH."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        stub_bin = self._stub_bin_without_timeout(tmp_path)
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'update settings'"),
                cwd=repo,
                extra_env={"PATH": str(stub_bin)},
            )
            == "deny"
        )

    def test_unrelated_settings_change_allows_when_neither_timeout_nor_gtimeout_present(
        self, settings_repo, tmp_path
    ):
        """With neither timeout(1) nor gtimeout(1) on PATH, a non-guarded
        change must still pass. The test fails if the fallback makes the hook
        deny a change that touches no guarded key."""
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "unrelatedTestKey": "value"}\n',
        )
        stub_bin = self._stub_bin_without_timeout(tmp_path)
        _assert_evaluated_allow(
            repo, "git commit -m 'add unrelated key'", extra_env={"PATH": str(stub_bin)}
        )

    def test_sed_absent_from_path_still_allows(self, settings_repo, tmp_path):
        """Hooks that check _lib_command_concludes_commit's status deny on
        status 2 when sed is absent. This hook calls the same broad predicate
        and is deliberately, correctly unchecked on its status (see its
        header's fail-open posture), so a guarded-key change under a sed-absent PATH
        must still ALLOW -- the fast-reject can't determine a match,
        treats that the same as "no match", and the guarded-key check
        below never runs. Pins the accepted fail-open posture as an
        executable invariant rather than leaving it implicit."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        farm_dir = tmp_path / "path-without-sed"
        farm_dir.mkdir()
        restricted_path = build_path_without("sed", farm_dir)
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'update settings'"),
                cwd=repo,
                extra_env={"PATH": restricted_path},
            )
            == "allow"
        )

    def test_embedded_cd_to_a_different_repo_bypasses_the_gate(self, settings_repo, tmp_path):
        """Known, accepted gap, not a regression: the hook resolves its repo
        from the payload's static `.cwd` snapshot, not the gated command's
        own `cd`/`-C`/`--git-dir`, so an embedded `cd <dir> &&` that diverts
        the commit elsewhere goes undetected (same gap as
        require-plan-review.sh/require-code-review.sh).

        `session_repo` has no settings.json staged and is what the payload
        `.cwd` names. In a real Bash-tool payload, `.cwd` reflects the
        session's tracked directory, not the command's own `cd` target. The
        command's `cd` actually targets `settings_repo`, which has the
        guarded-key diff staged."""
        other_repo, settings_file = settings_repo
        stage_settings(other_repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        session_repo = tmp_path / "session-repo"
        session_repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=session_repo, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=session_repo, check=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=session_repo, check=True)
        (session_repo / "README.md").write_text("unrelated project\n")
        subprocess.run(["git", "add", "."], cwd=session_repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=session_repo, check=True)
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input(
                    f"cd {other_repo} && git commit -m 'update settings'",
                    cwd=str(session_repo),
                ),
                cwd=session_repo,
            )
            == "allow"
        ), "hook evaluated payload .cwd only; an embedded cd diverted the real commit undetected"

    def test_nested_effort_level_changed_denies(self, settings_repo):
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"CLAUDE_CODE_EFFORT_LEVEL": "high"}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline with nested env"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"CLAUDE_CODE_EFFORT_LEVEL": "low"}}\n',
        )
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'change nested effort level'"),
                cwd=repo,
            )
            == "deny"
        )

    def test_nested_keys_both_changed_denies(self, settings_repo):
        """Both nested keys changed against pre-existing values in one
        commit — the production shape (`/effort` and a model override both
        landing on top of an existing `env` block), not just both added."""
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"CLAUDE_CODE_EFFORT_LEVEL": "high", "ANTHROPIC_MODEL": "opus"}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline with both nested keys"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"CLAUDE_CODE_EFFORT_LEVEL": "low", "ANTHROPIC_MODEL": "sonnet"}}\n',
        )
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'change both nested keys'"),
                cwd=repo,
            )
            == "deny"
        )

    def test_nested_effort_level_null_against_leaf_absent_denies(self, settings_repo):
        """Nested mirror of test_guarded_key_set_to_null_against_absent_denies:
        an explicit null leaf must not read as equal to the leaf being absent
        from an `env` object that otherwise exists."""
        repo, settings_file = settings_repo
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal", "env": {}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline with empty env"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"CLAUDE_CODE_EFFORT_LEVEL": null}}\n',
        )
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'explicit null leaf'"),
                cwd=repo,
            )
            == "deny"
        )

    def test_nested_effort_level_false_against_leaf_absent_denies(self, settings_repo):
        """Nested mirror of test_guarded_key_set_to_false_against_absent_denies:
        completes the false/null-vs-absent parity the guarded_value header
        comment claims holds at every path depth, not just the top level."""
        repo, settings_file = settings_repo
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal", "env": {}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline with empty env"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"CLAUDE_CODE_EFFORT_LEVEL": false}}\n',
        )
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'explicit false leaf'"),
                cwd=repo,
            )
            == "deny"
        )

    def test_env_staged_as_non_object_against_real_value_denies(self, settings_repo):
        """A corrupted `env` (staged as a non-object) must fall through to
        "leaf absent" rather than erroring the whole jq program — and must
        still deny here, since main's side has a real guarded value."""
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"CLAUDE_CODE_EFFORT_LEVEL": "high"}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline with real nested value"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal", "env": "corrupted"}\n',
        )
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'corrupt env'"),
                cwd=repo,
            )
            == "deny"
        )

    def test_env_on_main_as_non_object_against_real_staged_value_denies(self, settings_repo):
        """A corrupted `env` on main falls through to "leaf absent" rather
        than erroring, and still denies because the staged side has a real
        guarded value."""
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal", "env": "corrupted"}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline with corrupted env"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"CLAUDE_CODE_EFFORT_LEVEL": "high"}}\n',
        )
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'stage real env value'"),
                cwd=repo,
            )
            == "deny"
        )

    def test_env_staged_as_non_object_against_absent_main_env_denies(self, settings_repo):
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": "ANTHROPIC_AUTH_TOKEN=sk-ant-live-XXX"}\n',
        )
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'corrupt env as string'"),
            cwd=repo,
        )
        assert names_changed_keys(reason) == {"env"}
        assert "sk-ant-live-XXX" not in reason

    def test_env_staged_as_array_against_absent_main_env_denies(self, settings_repo):
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": ["ANTHROPIC_AUTH_TOKEN=sk-ant-live-XXX"]}\n',
        )
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'corrupt env as array'"),
            cwd=repo,
        )
        assert names_changed_keys(reason) == {"env"}
        assert "sk-ant-live-XXX" not in reason

    def test_env_staged_as_false_against_real_main_value_denies(self, settings_repo):
        """A real credential-shaped env value on main still denies when
        staged corrupts env to `false`, regardless of the false-side's own
        collapse to null -- the differing value on main's side is what
        drives the denial here, not the collapse itself."""
        repo, settings_file = settings_repo
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"ANTHROPIC_AUTH_TOKEN": "sk-ant-example"}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline with real env value"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal", "env": false}\n',
        )
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'corrupt env as false'"),
                cwd=repo,
            )
            == "deny"
        )

    @pytest.mark.parametrize(
        "staged_env_json",
        ["false", "{}", "null"],
        ids=["false", "empty_object", "null"],
    )
    def test_env_staged_as_falsy_or_empty_against_absent_main_env_denies(
        self, settings_repo, staged_env_json
    ):
        """A top-level `env` key staged against a main with no `env` key at
        all (the settings_repo fixture's own baseline) denies whatever its
        value, because presence differs."""
        repo, settings_file = settings_repo
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            f' "env": {staged_env_json}}}\n',
        )
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'stage falsy env'"),
            cwd=repo,
        )

        assert names_changed_keys(reason) == {"env"}

    @pytest.mark.parametrize(
        ("main_env_json", "expected_names"),
        [
            ("false", {"env"}),
            ("{}", {"env"}),
            ("null", {"env"}),
            ('{"SOME_OTHER_VAR": "value"}', {"env.SOME_OTHER_VAR"}),
        ],
        ids=["false", "empty_object", "null", "object_with_var"],
    )
    def test_env_absent_in_staged_denies_naming_what_main_carried(
        self, settings_repo, main_env_json, expected_names
    ):
        """Staged drops the top-level `env` key main carries, so presence
        differs. A bare `env` is named only when main's `env` holds no variable
        to name: the variable's own name replaces it otherwise."""
        repo, settings_file = settings_repo
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            f' "env": {main_env_json}}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline carrying env"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal"}\n',
        )
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'drop env key'"),
            cwd=repo,
        )

        assert names_changed_keys(reason) == expected_names

    @pytest.mark.parametrize(
        "main_env_json",
        ["{}", '{"SOME_OTHER_VAR": "value"}'],
        ids=["empty_object", "object_with_non_guarded_path_var"],
    )
    @pytest.mark.parametrize(
        "staged_env_json",
        ['"ANTHROPIC_AUTH_TOKEN=sk-ant-live-XXX"', '["ANTHROPIC_AUTH_TOKEN=sk-ant-live-XXX"]'],
        ids=["string", "array"],
    )
    def test_non_object_staged_env_against_object_main_env_denies(
        self, settings_repo, main_env_json, staged_env_json
    ):
        """A non-object staged `env` denies naming `env` when main also has an
        object `env` with no GUARDED_KEYS_JSON env path, so presence is equal
        and only the non-object handling can catch it."""
        repo, settings_file = settings_repo
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            f' "env": {main_env_json}}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline carrying object env"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            f' "env": {staged_env_json}}}\n',
        )
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'corrupt env over object env'"),
            cwd=repo,
        )

        assert names_changed_keys(reason) == {"env"}
        assert "sk-ant-live-XXX" not in reason

    @pytest.mark.parametrize(
        "staged_env_json",
        ["{}", '{"SOME_OTHER_VAR": "value"}'],
        ids=["empty_object", "object_with_non_guarded_path_var"],
    )
    @pytest.mark.parametrize(
        "main_env_json",
        ['"ANTHROPIC_AUTH_TOKEN=sk-ant-live-XXX"', '["ANTHROPIC_AUTH_TOKEN=sk-ant-live-XXX"]'],
        ids=["string", "array"],
    )
    def test_object_staged_env_against_non_object_main_env_denies(
        self, settings_repo, main_env_json, staged_env_json
    ):
        """An object staged `env` with no GUARDED_KEYS_JSON env path denies
        naming `env` when main's `env` is a non-object, so presence is equal
        and only the non-object handling can catch it."""
        repo, settings_file = settings_repo
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            f' "env": {main_env_json}}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline carrying non-object env"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            f' "env": {staged_env_json}}}\n',
        )
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'replace corrupt env with object env'"),
            cwd=repo,
        )

        assert names_changed_keys(reason) == {"env"}
        assert "sk-ant-live-XXX" not in reason

    def test_env_absent_in_staged_against_non_object_main_env_denies(self, settings_repo):
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": ["ANTHROPIC_AUTH_TOKEN=sk-ant-live-XXX"]}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline with non-object env"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal"}\n',
        )
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'drop corrupted env key'"),
            cwd=repo,
        )
        assert names_changed_keys(reason) == {"env"}
        assert "sk-ant-live-XXX" not in reason

    def test_env_key_removed_relative_to_main_denies(self, settings_repo):
        """A non-enumerated env key present on main and dropped from staged
        must deny -- the "removed" leg of the namespace-wide contract."""
        repo, settings_file = settings_repo
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"SOME_OTHER_VAR": "value"}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline with env var"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal", "env": {}}\n',
        )
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'remove env var'"),
                cwd=repo,
            )
            == "deny"
        )

    def test_existing_non_enumerated_env_key_value_changed_denies(self, settings_repo):
        """A non-enumerated env key present on both sides with a changed
        value must deny -- the "changed" leg of the namespace-wide contract."""
        repo, settings_file = settings_repo
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"SOME_OTHER_VAR": "value"}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline with env var"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"SOME_OTHER_VAR": "changed-value"}}\n',
        )
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'change env var value'"),
                cwd=repo,
            )
            == "deny"
        )

    def test_new_nested_env_key_denies_against_existing_env_object(self, settings_repo):
        """`env` is guarded as a whole namespace, so a key with no dedicated
        GUARDED_KEYS_JSON entry (e.g. a credential-shaped one a future
        overlay could write) still denies. Shape: `env` already exists on
        main."""
        repo, settings_file = settings_repo
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal", "env": {}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline with empty env"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"ANTHROPIC_AUTH_TOKEN": "sk-ant-example"}}\n',
        )
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'add credential-shaped env var'"),
                cwd=repo,
            )
            == "deny"
        )

    def test_new_nested_env_key_denies_against_fresh_env_object(self, settings_repo):
        """`env` does not exist on main at all, and the staged commit creates
        it solely for a credential-shaped var, so it denies."""
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"ANTHROPIC_AUTH_TOKEN": "sk-ant-example"}}\n',
        )
        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'add credential-shaped env var'"),
                cwd=repo,
            )
            == "deny"
        )

    def test_credential_shaped_env_deny_reason_never_echoes_the_staged_value(self, settings_repo):
        """A value-interpolating edit to the deny text would put a staged
        secret into the transcript, so the reason may name the key only."""
        repo, settings_file = settings_repo
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"ANTHROPIC_AUTH_TOKEN": "sk-ant-example"}}\n',
        )
        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'add credential-shaped env var'"),
            cwd=repo,
        )
        assert reason is not None
        assert "env.ANTHROPIC_AUTH_TOKEN" in reason
        assert "sk-ant-example" not in reason

    def test_unchanged_env_object_allows(self, settings_repo):
        """The namespace-wide env guard must not spuriously deny when the
        staged env object is byte-for-byte the same as main's."""
        repo, settings_file = settings_repo
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"SOME_OTHER_VAR": "value"}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline with env var"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo,
            settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            ' "env": {"SOME_OTHER_VAR": "value"}, "unrelatedTestKey": "value"}\n',
        )
        _assert_evaluated_allow(repo, "git commit -m 'unrelated change alongside unchanged env'")

    @pytest.mark.parametrize(
        "non_object_content",
        ["[]", '"x"', "5"],
        ids=["array", "string", "number"],
    )
    def test_main_top_level_non_object_denies_without_a_jq_failure(
        self, settings_repo, non_object_content
    ):
        """Unlike `test_staged_file_that_is_not_one_json_object_denies`, the
        non-object is main's baseline, so every guarded key staged reads as
        added, `env` included."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, non_object_content + "\n")
        subprocess.run(
            ["git", "commit", "-am", "baseline with non-object settings"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal", "env": {}}\n',
        )

        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'object over non-object main'"),
            cwd=repo,
        )

        assert names_changed_keys(reason) == {"model", "effortLevel", "env"}

    @pytest.mark.parametrize("env_json", ["{}", "false"], ids=["empty_object", "false"])
    def test_env_present_on_both_sides_with_the_same_falsy_value_allows(
        self, settings_repo, env_json
    ):
        """Presence matches and neither side holds a variable, so a commit
        touching only an unrelated key must not be blocked."""
        repo, settings_file = settings_repo
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            f' "env": {env_json}}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline carrying env"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            f' "env": {env_json}, "unrelatedTestKey": "added"}}\n',
        )

        _assert_evaluated_allow(repo, "git commit -m 'unrelated change alongside falsy env'")

    @pytest.mark.parametrize(
        ("main_env_json", "staged_env_json"),
        [("false", "{}"), ("null", "false")],
        ids=["false_to_empty_object", "null_to_false"],
    )
    def test_env_present_on_both_sides_with_different_falsy_values_allows(
        self, settings_repo, main_env_json, staged_env_json
    ):
        """Known accepted residual: neither side holds any env variable, and
        render-settings.sh refuses any base `env` key the overlay does not
        override whatever its value, so this allow delivers nothing the render
        would not already refuse.
        TestBaseOverlayDisjointness.test_base_top_level_keys_disjoint_from_overlay_allowed_keys
        in test_render_settings.py is the CI backstop that keeps a top-level
        `env` of any value out of the real base."""
        repo, settings_file = settings_repo
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            f' "env": {main_env_json}}}\n',
        )
        subprocess.run(
            ["git", "commit", "-am", "baseline carrying env"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo, settings_file,
            '{"model": "sonnet", "effortLevel": "normal",'
            f' "env": {staged_env_json}}}\n',
        )

        _assert_evaluated_allow(repo, "git commit -m 'change falsy env value'")

    def test_staged_object_dropping_main_env_false_denies_naming_env(self, settings_repo):
        """A staged object without the `env` key main carries reads as dropped.
        Main holds no other guarded key, which leaves `env` as the only name."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"env": false}\n')
        subprocess.run(
            ["git", "commit", "-am", "baseline carrying only env"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(repo, settings_file, "{}\n")

        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'stage an empty settings object'"),
            cwd=repo,
        )

        assert names_changed_keys(reason) == {"env"}


# The guarded set, pinned independently of the hook's own list: a key deleted
# from GUARDED_KEYS_JSON must fail this suite, not shrink the matrix below.
EXPECTED_GUARDED_KEYS = (
    "model",
    "effortLevel",
    "skipAutoPermissionPrompt",
    "skipWorkflowUsageWarning",
    "modelSettings",
    "fastMode",
    "theme",
    "tui",
    "agentPushNotifEnabled",
    "autoMode",
    "skillListingBudgetFraction",
    "enabledPlugins",
    "extraKnownMarketplaces",
    "disableAllHooks",
    "apiKeyHelper",
    "awsAuthRefresh",
    "awsCredentialExport",
    "customHeadersHelper",
    "gcpAuthRefresh",
    "otelHeadersHelper",
    "processWrapper",
    "proxyAuthHelper",
    "skipDangerousModePermissionPrompt",
    "enableAllProjectMcpServers",
    "fileSuggestion",
    "subagentStatusLine",
    "enabledMcpjsonServers",
    "env.CLAUDE_CODE_EFFORT_LEVEL",
    "env.ANTHROPIC_MODEL",
)


def _guarded_keys_from_hook() -> list[str]:
    """The hook's own GUARDED_KEYS_JSON, via its --print-guarded-keys mode."""
    return print_mode_json(GUARD_SETTINGS_SESSION_KEYS_HOOK, "--print-guarded-keys")


def _settings_json_with(base: dict, dotted_key: str, value: object) -> str:
    """`base` with `dotted_key` set to `value`; a dotted key becomes nested objects."""
    content = json.loads(json.dumps(base))
    *parents, leaf = dotted_key.split(".")
    node = content
    for parent in parents:
        node = node.setdefault(parent, {})
    node[leaf] = value
    return json.dumps(content) + "\n"


class TestEveryGuardedKeyDenies:
    """One deny and one allow case for every key in EXPECTED_GUARDED_KEYS."""

    BASELINE = {"model": "sonnet", "effortLevel": "normal"}

    def test_the_hooks_guarded_set_is_exactly_the_expected_set(self):
        hook_keys = _guarded_keys_from_hook()

        assert len(hook_keys) == len(set(hook_keys)), f"duplicate guarded keys: {hook_keys}"
        assert set(hook_keys) == set(EXPECTED_GUARDED_KEYS)

    @pytest.mark.parametrize("guarded_key", EXPECTED_GUARDED_KEYS)
    def test_changing_the_guarded_key_denies_and_names_it(self, settings_repo, guarded_key):
        repo, settings_file = settings_repo
        stage_settings(
            repo, settings_file, _settings_json_with(self.BASELINE, guarded_key, "changed-by-test")
        )

        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'touch a guarded key'"),
            cwd=repo,
        )

        assert names_changed_keys(reason) == {guarded_key}

    @pytest.mark.parametrize("guarded_key", EXPECTED_GUARDED_KEYS)
    def test_leaving_the_guarded_key_unchanged_allows(self, settings_repo, guarded_key):
        """The key is on the default branch and byte-identical in the staged
        file while an unrelated key changes."""
        repo, settings_file = settings_repo
        with_guarded_key = _settings_json_with(self.BASELINE, guarded_key, "same-on-both-sides")
        stage_settings(repo, settings_file, with_guarded_key)
        subprocess.run(
            ["git", "commit", "-q", "-m", "baseline carrying the guarded key"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        stage_settings(
            repo,
            settings_file,
            _settings_json_with(json.loads(with_guarded_key), "unrelatedTestKey", "added"),
        )

        _assert_evaluated_allow(repo, "git commit -m 'unrelated change'")

    def test_removing_a_guarded_key_the_default_branch_carries_denies(self, settings_repo):
        """The removed leg: the key is on the default branch and absent from
        the staged file, which is the shape of moving a key out of base."""
        repo, settings_file = settings_repo
        settings_file.write_text('{"model": "sonnet", "effortLevel": "normal", "theme": "dark"}\n')
        subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "baseline with theme"], cwd=repo, check=True)
        _advance_origin_main_to_head(repo)
        stage_settings(repo, settings_file, json.dumps(self.BASELINE) + "\n")

        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'drop theme'"),
            cwd=repo,
        )

        assert names_changed_keys(reason) == {"theme"}

    def test_diff_relative_config_does_not_hide_a_staged_settings_file(self, settings_repo):
        """With diff.relative=true and a payload cwd below the repo root,
        `git diff --cached --name-only` would print root-relative names as
        cwd-relative ones, so the staged-file check would miss the file."""
        repo, settings_file = settings_repo
        subprocess.run(["git", "config", "diff.relative", "true"], cwd=repo, check=True)
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')

        assert (
            run_hook(
                GUARD_SETTINGS_SESSION_KEYS_HOOK,
                bash_input("git commit -m 'update settings'"),
                cwd=repo / "claude" / ".claude",
            )
            == "deny"
        )


class TestRealBaseShape:
    """The changed-keys program on the shipped settings.base.json, which the
    two-to-four-key documents above do not resemble. A jq runtime error on
    real content takes the warn-and-allow branch, so these assert an
    evaluated allow, not just a missing deny."""

    @pytest.fixture
    def repo_with_real_base_on_default_branch(self, settings_repo):
        repo, settings_file = settings_repo
        real_base_text = SETTINGS_BASE_JSON.read_text()
        stage_settings(repo, settings_file, real_base_text)
        subprocess.run(
            ["git", "commit", "-q", "-m", "baseline carrying the real settings.base.json"],
            cwd=repo, check=True, capture_output=True,
        )
        _advance_origin_main_to_head(repo)
        return repo, settings_file, json.loads(real_base_text)

    def test_unrelated_key_added_to_the_real_base_allows(self, repo_with_real_base_on_default_branch):
        repo, settings_file, real_base = repo_with_real_base_on_default_branch
        stage_settings(repo, settings_file, json.dumps({**real_base, "unrelatedTestKey": "added"}) + "\n")

        _assert_evaluated_allow(repo, "git commit -m 'unrelated change'")

    def test_theme_added_to_the_real_base_denies_naming_only_theme(
        self, repo_with_real_base_on_default_branch
    ):
        repo, settings_file, real_base = repo_with_real_base_on_default_branch
        stage_settings(repo, settings_file, json.dumps({**real_base, "theme": "dark"}) + "\n")

        reason = run_hook_reason(
            GUARD_SETTINGS_SESSION_KEYS_HOOK,
            bash_input("git commit -m 'add theme'"),
            cwd=repo,
        )

        assert names_changed_keys(reason) == {"theme"}


class TestHookFailurePosture:
    """PATH stubs that make one external command misbehave while every other
    call reaches the real binary, so each test reaches a single branch of the
    hook's fail posture."""

    def _stub_bin_dir(self, tmp_path):
        stub_dir = tmp_path / "_failure_stub_bin"
        stub_dir.mkdir()
        return stub_dir

    def _run_hook_with_stub_first_on_path(self, repo, stub_dir):
        env = dict(os.environ)
        env["PATH"] = f"{stub_dir}{os.pathsep}{env['PATH']}"
        return subprocess.run(
            [str(GUARD_SETTINGS_SESSION_KEYS_HOOK)],
            input=json.dumps(bash_input("git commit -m 'update settings'")),
            capture_output=True,
            text=True,
            cwd=repo,
            env=env,
            check=False,
            timeout=60,
        )

    def test_a_staged_name_list_past_the_pipe_buffer_still_denies_a_guarded_key(
        self, settings_repo, tmp_path
    ):
        """With the settings path first in a staged list over a 64 KiB pipe
        buffer, grep exits on the first match while the producer still writes,
        so SIGPIPE plus pipefail would read as "not staged" and allow. The shim
        fixes the write size and records that it served the call, so a drifted
        git argv fails the test instead of passing against a short real list."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        stub_dir = self._stub_bin_dir(tmp_path)
        names_over_pipe_buffer_bytes = 300_000
        served_sentinel = stub_dir / "staged_names_call_served"
        write_prelude_then_exec_real_shim(
            stub_dir,
            "git",
            'case " $* " in\n'
            '  *" diff --cached --name-only "*)\n'
            f"    : > '{served_sentinel}'\n"
            "    printf '%s\\n' claude/.claude/settings.base.json\n"
            "    yes filler-name | head -c " + str(names_over_pipe_buffer_bytes) + "\n"
            "    exit $? ;;\n"
            "esac",
        )

        result = self._run_hook_with_stub_first_on_path(repo, stub_dir)

        assert served_sentinel.exists(), "the hook's staged-names git call no longer matches the shim"
        assert result.returncode == 0
        decision = json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"]
        assert decision == "deny"

    def test_a_failing_changed_keys_jq_call_allows_and_warns_on_stderr(
        self, settings_repo, tmp_path
    ):
        """The changed-keys jq call is the one failure that allows with a
        warning. The shim fails only the call that binds --argjson guarded, so
        the tool-input parse still succeeds and the hook reaches that branch."""
        repo, settings_file = settings_repo
        stage_settings(repo, settings_file, '{"model": "opus", "effortLevel": "normal"}\n')
        stub_dir = self._stub_bin_dir(tmp_path)
        write_prelude_then_exec_real_shim(
            stub_dir,
            "jq",
            'case " $* " in *" --argjson guarded "*) exit 3 ;; esac',
        )

        result = self._run_hook_with_stub_first_on_path(repo, stub_dir)

        assert result.returncode == 0
        assert result.stdout == ""
        assert _NOT_EVALUATED_WARNING in result.stderr

    def test_a_failing_one_object_check_on_valid_staged_settings_denies(
        self, settings_repo, tmp_path
    ):
        """The shim fails only the call carrying -cs, the one-object check, on a
        staged file that is one valid object whose keys match main's, so a hook
        that let that check fail open would allow. The shim records that it
        served the call, so a respelled hook call fails the test on that."""
        repo, settings_file = settings_repo
        _commit_unguarded_origin_baseline(repo, settings_file)
        stage_settings(repo, settings_file, '{"unrelatedTestKey": "changed"}\n')
        stub_dir = self._stub_bin_dir(tmp_path)
        served_sentinel = stub_dir / "one_object_check_served"
        write_prelude_then_exec_real_shim(
            stub_dir,
            "jq",
            'case " $* " in\n'
            '  *" -cs "*)\n'
            f"    : > '{served_sentinel}'\n"
            "    exit 3 ;;\n"
            "esac",
        )

        result = self._run_hook_with_stub_first_on_path(repo, stub_dir)

        assert served_sentinel.exists(), "the hook's one-object jq call no longer matches the shim"
        assert result.returncode == 0
        reason = json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        assert _NOT_ONE_JSON_OBJECT_REASON in reason


class TestPrintGuardedKeysMode:
    """--print-guarded-keys: a direct-invocation escape hatch giving
    tests a real artifact to compare against instead of source-scanning
    GUARDED_KEYS_JSON."""

    def test_print_guarded_keys_prints_json_and_exits_zero_with_no_stdin(self):
        guarded_keys = print_mode_json(GUARD_SETTINGS_SESSION_KEYS_HOOK, "--print-guarded-keys")
        assert "model" in guarded_keys
        assert "env.CLAUDE_CODE_EFFORT_LEVEL" in guarded_keys
        assert "env.ANTHROPIC_MODEL" in guarded_keys


class TestBaseKeyPlacementDisjointness:
    """See test_render_settings.py's TestBaseOverlayDisjointness for the
    sibling check of base's top-level keys against the overlay's allowed key
    set."""

    def test_base_sets_none_of_the_guarded_key_paths(self):
        """A key that base defines overwrites the consumer's own live-file
        value on every render, so base must not define app-written keys such
        as `model`."""
        guarded_keys = _guarded_keys_from_hook()
        base_settings = json.loads(SETTINGS_BASE_JSON.read_text())
        overlap = {key for key in guarded_keys if self._path_present(base_settings, key)}
        assert overlap == set(), f"settings.base.json sets guarded key(s): {overlap}"

    @staticmethod
    def _path_present(settings: dict, dotted_key: str) -> bool:
        """Whether a dot-separated guarded key (e.g. env.ANTHROPIC_MODEL) is
        set in `settings`, so a dotted entry is checked by path and not only
        by its top-level segment."""
        current: object = settings
        for segment in dotted_key.split("."):
            if not isinstance(current, dict) or segment not in current:
                return False
            current = current[segment]
        return True

    def test_every_overlay_allowed_key_is_guarded_as_a_top_level_key_or_as_the_env_namespace(self):
        """The overlay owns these keys, so base must never carry them: the
        commit gate guards each one, with `env` covered as a whole namespace
        by the hook's changed-keys program rather than by a list entry."""
        overlay_allowed_keys = print_mode_json(SCRIPTS_DIR / "render-settings.sh", "--print-overlay-allowed-keys")
        guarded_keys = set(_guarded_keys_from_hook())

        unguarded = {key for key in overlay_allowed_keys if key != "env" and key not in guarded_keys}
        assert unguarded == set(), f"overlay-allowed key(s) the commit gate does not guard: {unguarded}"

    def test_path_present_finds_top_level_and_nested_keys_and_rejects_absent_ones(self):
        settings = {"model": "opus", "env": {"ANTHROPIC_MODEL": "x"}, "tui": None}

        assert self._path_present(settings, "model")
        assert self._path_present(settings, "env.ANTHROPIC_MODEL")
        assert self._path_present(settings, "tui")
        assert not self._path_present(settings, "env.CLAUDE_CODE_EFFORT_LEVEL")
        assert not self._path_present(settings, "model.nested")
        assert not self._path_present(settings, "theme")
