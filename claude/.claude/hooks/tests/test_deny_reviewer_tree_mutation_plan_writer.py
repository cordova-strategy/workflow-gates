"""Tests for deny-reviewer-tree-mutation.sh's Bash arm as a plan-writer agent meets it."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import pytest
from helpers import (
    HOOKS_DIR,
    bash_input,
    edit_input,
    init_git_repo,
    multiedit_input,
    plan_writer_agents,
    run_hook,
    run_hook_reason,
    write_input,
)

from .test_agent_roster import assert_deny_reason_names_sanctioned_alternative

HOOK = HOOKS_DIR / "deny-reviewer-tree-mutation.sh"


class TestPlanWriterBash:
    """A plan-writer agent's Bash calls take this gate's Bash checks, and its
    Edit, Write and MultiEdit calls are left to deny-plan-writer-off-plan-writes.sh."""

    @pytest.mark.parametrize("agent", plan_writer_agents())
    @pytest.mark.parametrize(
        "command",
        [
            "git checkout -- x",
            "cat > src/x",
            "sed -i s/a/b/ src/x",
            "scripts/venv-run.sh ruff format x.py",
            # The Bash arm has no agent-reviews/ exemption for any agent, a plan-writer included.
            "echo x > agent-reviews/x.md",
        ],
        ids=[
            "git-write",
            "raw-redirect-into-tree",
            "sed-in-place",
            "ruff-format",
            "findings-file-redirect",
        ],
    )
    def test_plan_writer_tree_mutating_bash_denied(self, agent, command):
        assert run_hook(HOOK, bash_input(command, agent_type=agent)) == "deny"

    # The Bash arm has no .claude/plans/ exemption: a plan-writer's one sanctioned write is Edit to an existing plan
    # file, which deny-plan-writer-off-plan-writes.sh confines. The target is a real file in a real repo, so a carve-out
    # in the raw-write loop that mirrors that Edit gate (absolute path, file must exist) flips the absolute-path redirect
    # into plan.md. The redirect into the nonexistent missing.md is the control that stays deny.
    @pytest.mark.parametrize("agent", plan_writer_agents())
    @pytest.mark.parametrize(
        "command_template, plan_file_name",
        [
            ("echo x >> {plan}", "plan.md"),
            ("sed -i s/a/b/ {plan}", "plan.md"),
            ("echo x >> {plan}", "missing.md"),
        ],
        ids=["redirect-into-plan-file", "sed-in-place-on-plan-file", "redirect-into-nonexistent-plan-file"],
    )
    @pytest.mark.parametrize("spelling", ["absolute", "relative"])
    def test_plan_writer_bash_write_to_plan_file_denied(self, request, agent, command_template, plan_file_name, spelling):
        # The hook allows a redirect to any literal /tmp/ target, and pytest's tmp_path is under /tmp/ on Linux, so the
        # repo sits under /var/tmp, whose absolute path never starts with /tmp/.
        scratch_dir = Path(tempfile.mkdtemp(dir="/var/tmp"))
        request.addfinalizer(lambda: shutil.rmtree(scratch_dir, ignore_errors=True))
        repo = init_git_repo(scratch_dir / "repo")
        plans_dir = repo / ".claude" / "plans"
        plans_dir.mkdir(parents=True)
        (plans_dir / "plan.md").write_text("plan\n")
        plan_path = plans_dir / plan_file_name if spelling == "absolute" else Path(".claude/plans") / plan_file_name
        assert not str(plan_path).startswith("/tmp/")
        payload = bash_input(command_template.format(plan=plan_path), agent_type=agent, cwd=str(repo))
        assert run_hook(HOOK, payload, cwd=repo) == "deny"

    @pytest.mark.parametrize("agent", plan_writer_agents())
    @pytest.mark.parametrize(
        "command",
        [
            "git diff",
            "git --no-optional-locks status",
            "git log",
            "git show HEAD:README.md",
            "wc -l README.md",
            "~/.claude/scripts/review-ledger.sh show",
            "mktemp -d /tmp/plan-architect.XXXXXX",
            "echo x > /tmp/plan-architect.abc123/out.txt",
        ],
        ids=[
            "git-diff",
            "git-no-optional-locks-status",
            "git-log",
            "git-show-ref-path",
            "wc",
            "review-ledger-show",
            "mktemp-scratch-directory",
            "literal-tmp-write",
        ],
    )
    def test_plan_writer_read_only_or_scratch_bash_allowed(self, agent, command):
        assert run_hook(HOOK, bash_input(command, agent_type=agent)) == "allow"

    # The Bash arm reads agent_type only to admit a plan-writer, so the allow-verdict gaps in the hook header's Known
    # gaps list stay open to a plan-writer. These rows are a sample, and the arm having no agent branch carries the rest.
    @pytest.mark.parametrize("agent", plan_writer_agents())
    @pytest.mark.parametrize(
        "command",
        [
            # Accepted gap: a hard link into .claude/plans/ is not inspected. Pinned so a later closure is deliberate.
            "ln src/x .claude/plans/x.md",
            # Accepted gap: a create verb such as `touch` is not inspected, so a plan-writer can make a new file under
            # .claude/plans/ that the plan-writer gate then sees as an existing plan file. Pinned so a later closure is
            # deliberate.
            "touch .claude/plans/new.md",
            # Accepted gap: `rm` is not inspected, as for reviewers. Pinned so a later closure is deliberate.
            "rm -- src/x",
            # Accepted gaps carried from the reviewer gate. Pinned so a later closure is deliberate.
            "git diff --output=src/x",
            "git log --output=src/x",
            "git show --output=src/x HEAD",
            "sed -ni s/a/b/p x.txt",
            'bash -c "sed -i s/a/b/ x"',
            "if true; then sed -i s/x/y/ f; fi",
            "git log & git checkout -- x",
            # Accepted gaps: an interpreter, a git option that runs a program and a git subcommand that reaches the
            # network are not inspected, and neither is a nested agent. Pinned so a later closure is deliberate.
            "python3 -c \"open('src/x', 'w').write('x')\"",
            "git grep -Oless pattern",
            "git ls-remote https://example.invalid/repo.git",
            "claude -p 'write src/x'",
            # GH-1295: a link under /tmp launders the /tmp exemption. The plan-writer's persona text is the only
            # other control. When GH-1295 closes the gap, flip these to deny.
            "ln src/x /tmp/y",
            "ln -s src/x /tmp/y",
            "ln -s src /tmp/d",
        ],
        ids=[
            "ln-into-plans-directory",
            "touch-into-plans-directory",
            "rm-in-tree",
            "git-output-flag",
            "git-log-output-flag",
            "git-show-output-flag",
            "sed-combined-short-option-cluster",
            "quoted-command-name",
            "reserved-word-body",
            "bare-ampersand-after-read-only-git",
            "python-inline-write",
            "git-grep-program-flag",
            "git-ls-remote",
            "nested-claude-print-mode",
            "hard-link-into-tmp",
            "file-symlink-into-tmp",
            "directory-symlink-into-tmp",
        ],
    )
    def test_plan_writer_carried_gap_bash_allowed(self, agent, command):
        assert run_hook(HOOK, bash_input(command, agent_type=agent)) == "allow"

    @pytest.mark.parametrize("agent", plan_writer_agents())
    @pytest.mark.parametrize(
        "payload_builder, path",
        [
            (edit_input, "/repo/src/main.py"),
            (write_input, "/repo/src/main.py"),
            (multiedit_input, "/repo/src/main.py"),
            (edit_input, "/repo/.claude/plans/plan.md"),
        ],
        ids=["edit-in-tree", "write-in-tree", "multiedit-in-tree", "edit-plan-file"],
    )
    def test_plan_writer_file_tools_get_no_verdict_from_this_hook(self, agent, payload_builder, path):
        assert run_hook(HOOK, payload_builder(path, agent_type=agent)) == "allow"

    @pytest.mark.parametrize("agent_type", ["plan-architect-x", "Plan-Architect"])
    def test_near_miss_plan_writer_agent_type_gets_no_verdict(self, agent_type):
        assert run_hook(HOOK, bash_input("sed -i s/a/b/ src/x", agent_type=agent_type)) == "allow"

    @pytest.mark.parametrize("agent", plan_writer_agents())
    @pytest.mark.parametrize(
        "command",
        [
            "sed -i s/a/b/ src/x",
            "cat > src/x",
            "~/.claude/scripts/worktree-ensure.sh x",
        ],
        ids=["bash-arm", "raw-write-target-arm", "worktree-ensure-arm"],
    )
    def test_plan_writer_deny_reason_names_both_sanctioned_writes(self, agent, command):
        reason = run_hook_reason(HOOK, bash_input(command, agent_type=agent))
        assert_deny_reason_names_sanctioned_alternative(reason)
        assert "agent-reviews/<agent>-<epoch>-<slug>.md" in reason, "denial reason lost the reviewer's findings-file clause"
        assert ".claude/plans/" in reason, "denial reason lost the plan-file path"
        assert "MODE=plan-sections" in reason, "denial reason lost the plan-writer mode"
