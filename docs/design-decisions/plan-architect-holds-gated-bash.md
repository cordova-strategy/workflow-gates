# `plan-architect` holds `Bash` under the reviewer gate's `Bash` checks

*2026-12-16.*

`plan-architect` holds `Read, Grep, Glob, Bash, Edit`. `deny-reviewer-tree-mutation.sh` admits a plan-writer agent's `Bash` calls, and only those, to the `Bash` checks it already runs for review-only agents. The architect so gets the reviewers' command surface under one copy of their rules. A command that settles a fact beats a dispatcher's account of it, so `plan-architect.md` tells the architect to check a dispatcher's account of the diff or the review ledger when its judgment rests on it.

## Why the `Bash` checks join the reviewer gate

A plan-writer's `Bash` follows the same invariant as a reviewer's: no tree write outside `/tmp`. The gate gains a population, not a second invariant, which answers the objection [plan-architect-writes-its-own-plan-sections.md](plan-architect-writes-its-own-plan-sections.md) raised against putting the plan-writer `Edit` rule there. A dedicated plan-writer `Bash` gate, or a `Bash` arm in `deny-plan-writer-off-plan-writes.sh`, would copy the gate's fragment scan, a second copy of the rules.

A frontmatter `hooks:` entry cannot do this, because it does not fire for a dispatched subagent. That claim rests on a 2026-05-14 CLI check (`docs/case-studies/check-runner.md`) that was not re-run for this decision. An earlier plan's research row (`.claude/plans/repo-scoped-issue-triage.md`, row 17) records that a `tools:` line takes whole tool-category names, MCP-server patterns and `Agent(agent_type)` patterns, never a `Bash` subcommand restriction. This decision did not re-check it. A `permissions.deny` rule cannot key on agent identity. Any per-agent `Bash` confinement is therefore a `settings.json` hook that filters on `.agent_type` itself.

A stricter allowlist was set aside for reviewer parity. The OS sandbox is not a lighter primitive, because a subagent uses the parent session's sandbox configuration and frontmatter has no `sandbox` field (`docs/case-studies/claude-code-sandbox-write-boundary.md`).

## Why not the `SubagentStart` facts

`announce-branch-review-history.sh` runs one fixed command as the dispatch starts. It cannot supply a fact the architect needs only after reading the problem, such as `git log -S` on a symbol, `git show <ref>:<path>` or a probe of how a tool parses an input.

## Why the `Edit` stays out of the reviewer gate

The admission is `Bash`-only. The reviewer gate's `Write`/`Edit` arm allows only `/tmp/*` and an ignored `agent-reviews/*` path, so it would deny every plan-file `Edit`. A plan-writer's `Edit`, `Write` and `MultiEdit` exit that gate and stay under `deny-plan-writer-off-plan-writes.sh`. The gate's deny text names both agent classes and each class's sanctioned in-tree write.

## Scope of the grant

- The architect runs no project test or lint command. The engineer chose to drop them from its scope rather than allow them in report-only form.
- The `approved` and `blocking` marks stay the dispatcher's. `Bash` shows commit state, not whether the engineer approved a plan this session.
- `plan-architect.md` carries a subset of each persona's `## Scratch execution` section, because that section is the mitigation the reviewer gate's header names for its `/tmp` link gap. The body carries the `mktemp` directory, the literal path, the new-name rule, the program rule in one sentence, the non-file effects, the bare-command qualifier and the link rule. It drops the link-creating verb list with the plain-`cp` rule, the home-directory rule and the bar on writing into the tree under review. For those shapes the reviewer gate's own checks stand alone.

## Tier

The reviewer gate keeps its `cooperative, irreversible` tier. A steered `plan-architect` is outside this change's threat model, so the shapes that gate does not inspect stay open to it as they do to a reviewer. This decision is the extension of the reviewer gate that [global-claude-md-agent-core-and-main-session-groups.md](global-claude-md-agent-core-and-main-session-groups.md)'s re-review triggers watch. It adds no PR-creation arm, so `gh pr create`, `gh pr edit` and `gh api` are as open to the architect as to a reviewer. The plan-writer gate's header never names the reviewer gate as its backstop, because that would lift the reviewer gate to `untrusted-input` (`docs/hooks.md` § "Threat-model tiers").

## Cursor parity

Under the Cursor adapter, Shell and Delete calls reach the hooks as `Bash`, a Delete as `rm -- <path>`. The agent-keyed hooks run once per subagent type in the parent's active set, so a type's bar also lands on a sibling's call. The difference from Claude Code, which `docs/cursor-adapter.md` records for every agent-keyed gate, follows:

- The plan-writer's `Bash` bar lands on a sibling subagent's Shell and Delete calls while `plan-architect` runs under the same parent. For a Delete the bar is nominal, because `rm` is a shape the reviewer gate does not inspect. A stale active-set entry keeps the bar longer, as `docs/cursor-adapter.md`'s stale-entry bullet records. The engineer accepted that sibling bar. It starts at `git pull`, because the agent-keyed hooks run whatever the recorded table holds.
- `plan-architect`'s own Shell and Delete start when the consumer re-runs `install`, and until then `check` reports the drift. The Shell and Delete its type lends a `Bash`-less sibling through the allowlist gate's union start then too, and are lent while `plan-architect` is active. That lend is a residual of the design. A lent Delete is the unchecked `rm` of the bullet above. The twin-run test for the Delete runs beside `plan-architect` and pins the allowed verdict. The twin-run test for the Shell runs beside `general-purpose` and pins its allowed verdict there.
- A lent call still meets `plan-architect`'s bars, because its type is in the set.

## Accepted residuals

- **Carried reviewer-gate gaps.** The allow-verdict gaps in the reviewer gate's Known gaps list stay open to a plan-writer, by pointer to that list. The engineer's answers support the shapes a cooperative architect can emit. A steered architect's shapes rest on the engineer's statement, "Steered agent is outside of the threat model for sdlc agents."
- **A hard link the architect creates under `.claude/plans/`** passes `deny-plan-writer-off-plan-writes.sh`'s path check. That gate's `Edit` confinement holds against a symlink present when the `Edit` is checked. A hard link under `.claude/plans/` passes the path check whoever created it, as the gate's header says. Whether an `Edit` through such a link changes the linked file is unverified, because the only recorded trial is of the `Write` tool.
- **A new file the architect's `Bash` makes under `.claude/plans/` with a create verb** such as `touch` is a carried gap beside the hard link. `deny-reviewer-tree-mutation.sh` does not inspect that verb, and the plan-writer gate then sees an existing plan file. The engineer accepted both as carried gaps.
- **`~/.claude/scripts/config-set.sh <key> false` on an enforcement key.** The architect's `Bash` reaches it as a reviewer's does, and the engineer kept it open at reviewer parity. It releases a gate, where `marker.sh deactivate` re-arms one, so it is a deliberate exception to the rule that no agent in `_LIB_NO_GATE_RELEASE_AGENTS` may release a gate (`docs/hooks.md` § "Marker keying and gate-release authority"). The setter's premise that an agent's `Bash` could already write the file does not hold for a gated `Bash`. The facts:
  - No hook arm inspects the command.
  - Four `permissions.ask` rules cover `worktree_required`, `round_consult_gate`, `commit_stall_block` and `authorization_boundary_restore`, one exact spelling each. An env prefix, a `bash ` prefix or an absolute path matches none. `docs/config-file.md` § "Writing a value" calls the prompt documented, not observed, and no test pins the allowed verdict for a subagent caller.
  - `CLAUDE_CONFIG_DIR` set to another absolute directory would write that account's `claude-config.toml`. Whether the parent session's sandbox blocks it is unverified.
  - A write lasts for every session on that config dir. The other keys have no ask rule at all. `docs/config-file.md` § "Writing a value" gives union precedence and the keys without a notice.
- **A nested `claude -p` session** carries no agent identity, so it escapes every agent-keyed gate and the architect's `tools:` line (`enforce-marker-script-shape.sh`'s header records the missing identity).
- **Ungated marker commands.** `marker.sh deactivate`, `marker.sh clear-stale` and `review-ledger.sh clear-stale` stay ungated for every roster agent. `enforce-marker-script-shape.sh` already denies the literal text shapes of `marker.sh write`, `activate` and `resume` and of `review-ledger.sh append` to a roster agent. The residuals its header lists, such as variable and function indirection, brace expansion and a copy of the script under another name, stay open. Other shapes are reachable too, so this list is not complete. `require-diff-size-prompt.sh`'s header says its roster bar covers the bare diff-size ack spelling only. `enforce-marker-script-shape.sh`'s header leaves `review-ledger.sh show --out` and `render --out` ungated.
- **Over-deny of read-looking git shapes.** `git branch`, `git fetch`, `git worktree list`, `git stash list`, `git remote -v` and `git config --get` deny for the architect, as for a reviewer. How often an agent needs them was not counted.
- **Wording debt.** The reviewer gate's per-check deny strings still say "review-only agent". Four of the six end with the shared deny text, which names both classes. Rewording the others would widen the change to the transcript classifier's fixtures.
- **Hook budget.** A plan-writer's command of several fragments can exceed the per-fire budget, as a reviewer's can. It was not measured.

## Revisit triggers

- A tree write by `plan-architect` that the gate passed has no automated signal, as for reviewers. A change to a tracked path surfaces only when a session reads `git status` and finds a path its own work did not change.
- An untracked or ignored path, such as another draft plan under `.claude/plans/` or a findings file under `agent-reviews/`, has no signal and no git recovery when such a write removes or changes it.
- A denied command the architect needed appears in its output as an unverified claim naming the command, and the dispatching session relays it. A denial count cannot isolate the architect, because `review-trace` records no agent type on a denial.
- No per-agent transcript report counts `Bash` calls per agent type. After the first five `plan-architect` dispatches that hold `Bash`, count the `Bash` calls in each one's `subagents/agent-<agent id>.jsonl` transcript and sum the size of their results across invocations. If probes, rather than the listed read commands, make up most of the calls, or the summed result size is a large share of the dispatch's tokens, reopen the probe sentence in `plan-architect.md`.
