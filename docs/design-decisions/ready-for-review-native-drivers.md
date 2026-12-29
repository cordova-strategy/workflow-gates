# `/ready-for-review`: one transition table, with a conditional native hook driver

*2026-12-28.*

The design is a hybrid:

- `claude/.claude/scripts/ready-for-review-run.py` is the one holder of the run's transition table, under both harnesses. [ready-for-review-state-machine.md](ready-for-review-state-machine.md) records the script itself.
- A check inside `marker.sh write ready-for-review` is planned as the gate. It refuses unless the run is at `record`.
- A native settings `Stop` hook is the planned driver that pushes a stalled run to its next step. It is built only if runs are seen to stall.

No Claude Code mod and no program built on Cursor's Agent SDK replaces the script or is added on top of it.

## What each native option offers

Cursor's documentation now calls the product Grok Build. The documentation is served from docs.grok.com, where `https://cursor.com/docs/hooks` redirects. This record keeps the name Cursor for the desktop app and the `cursor-agent` CLI, which the adapter targets.

| | Claude Code settings hooks | Claude Code mod | Cursor hooks | Cursor Agent SDK |
|---|---|---|---|---|
| Acts on the developer's own conversation | yes | yes | yes | not found: it creates or resumes agents of its own |
| Holds state | a script keeps its own files | `$.state`, `$.store` | a script keeps its own files | the calling program holds it |
| Blocks a tool call | yes, `PreToolUse` | yes | yes, `preToolUse` | yes, for its own agent |
| Starts the next step unprompted | `Stop` with `decision: block`, up to 8 in a row without a tool call | yes | `stop` with `followup_message`, desktop app | yes, for its own agent |
| Built-in state machine | no | no | no | not found |

"Not found" means the pages read do not describe it.

Both harnesses also have workflows, which are JavaScript files that decide which subagent runs next ([Claude Code](https://code.claude.com/docs/en/workflows), [Grok Build](https://docs.grok.com/build/features/workflows)). Claude Code's runs in the background, has no shell or filesystem access of its own, and takes no user input mid-run. That rules it out for `/ready-for-review`, which fixes code and stops for the engineer. It could fit the reviewer fan-out in `/code-review`.

Sources:

- Claude Code: [hooks](https://code.claude.com/docs/en/hooks); mods [overview](https://code.claude.com/docs/en/plugins/mods/overview), [events](https://code.claude.com/docs/en/plugins/mods/events), [API](https://code.claude.com/docs/en/plugins/mods/api), [administration](https://code.claude.com/docs/en/plugins/mods/admin).
- Cursor: [TypeScript SDK](https://docs.grok.com/build/agents-window/sdk/typescript), [hooks](https://docs.grok.com/build/agents-window/hooks), [third-party hooks](https://docs.grok.com/build/agents-window/reference/third-party-hooks), [plugins](https://docs.grok.com/build/agents-window/reference/plugins).

## Cursor runs no mod

The plugin loaders in the desktop app (3.36.4) and the CLI (build 2026.12.23-045d656) read a plugin's `hooks/hooks.json` and take only its `hooks` key. A mod is named under `modules`, so its code gets no hook from either loader. This comes from reading both loaders' code.

## What was run

On Claude Code 2.1.358 under `claude -p`:

- A throwaway mod's slash command ran `start`, `report preconditions passed` and `next` through `$.process.run`, and the run reached `verify`.
- The mod's `tool.call` hook read `next` and denied a Bash call because no run existed yet.
- A throwaway `Stop` hook that counted its own firings continued the turn twice and then let the agent stop.

Inside Cursor 3.36.4, in Allowlist mode with the sandbox off, the agent ran `start`, `report preconditions passed` and `next`, and the run reached `verify`.

Nothing from Cursor's Agent SDK was run, since it needs a package install and an API key.

## Why not a mod or the SDK

- **Neither brings a state machine.** The mod's code would be the machine, so the table would be rewritten in TypeScript or the mod would call the script.
- **Neither adds enforcement.** A `PreToolUse` hook already blocks a call, and a check inside `marker.sh write` is reached by the same command in both harnesses.
- **A mod is Claude Code only.** It needs version 2.1.287 or later in the terminal ([overview](https://code.claude.com/docs/en/plugins/mods/overview)). The managed `allowManagedModsOnly` option can stop it while settings hooks keep running ([administration](https://code.claude.com/docs/en/plugins/mods/admin)). A mod's own `$.process` calls can skip permission rules and `PreToolUse` hooks (same page).
- **The SDK moves the run** out of the developer's conversation into an agent the program starts, with an API key.

## The driver

The driver is new code: a hook, its own state file with eviction, a session field in the run file, a kill switch, a `stop` entry in the Cursor adapter, and tests. It removes none of the existing machinery. These are its requirements:

- It reads the saved run without writing. It never calls `next`, which moves a finished run back to `verify` once HEAD changes.
- It stays silent with no run, a finished run, a run at `preconditions`, another session's run, a subagent, or a live `/handoff` marker.
- It nudges at most once per session, state and commit, and claims that in its own state file before it emits. A `stop_hook_active` guard does not work, because Cursor has no such field ([observations](../../.claude/plans/cursor-adapter.md)).
- When the saved commit differs from HEAD, the nudge says only to run `next`.
- Before `record`, it stays silent while a background task is running. A stall at `hygiene` after the CI watch starts is therefore missed. Cursor's `stop` payload names no background task ([observations](../../.claude/plans/cursor-adapter.md)), so this rule does not hold there.
- The nudge lists its exceptions first: end the turn if a step said to stop, the engineer redirected the work, or the agent is waiting.
- It uses `decision: block`, because the Cursor adapter drops added context on `stop`.
- `start` writes a session field for it, null when the session cannot be resolved. No gate refuses on that field: a forked or new session may rely on a run another session finished.
- It takes its working directory only from an absolute `cwd` in the event payload, so that it stays silent under Cursor's import of `~/.claude/settings.json`. By default Cursor puts no continuation limit on an imported hook ([hooks](https://docs.grok.com/build/agents-window/hooks)). The Cursor adapter's probes on IDE 3.27.22 recorded no absolute `cwd` in any Cursor payload, imported hooks included ([observations](../../.claude/plans/cursor-adapter.md)). 3.36.4 was not checked.

A smaller aid for Claude Code alone is to have `restore-session-state-on-compact.sh` print the saved run state. It helps the agent find its place after compaction and does not restart a stalled one.

## Cursor parity

The table and the gate are the same in both harnesses. The driver is weaker in Cursor:

| Surface | Driver |
|---|---|
| Desktop app, through the adapter | one nudge per user turn |
| Desktop app, through the hook import | none, by the working-directory requirement |
| Interactive `cursor-agent` CLI | not checked |
| Cursor CLI `agent -p` | none; no `stop` event fired in the adapter's probes of CLI 2026.10.22-27dcf5f ([observations](../../.claude/plans/cursor-adapter.md)) |
| New Grok Build CLI, the documented update from `cursor-agent` ([what's new](https://docs.grok.com/build/whats-new)) | none; only `PreToolUse` and `UserPromptSubmit` can block ([hooks](https://docs.grok.com/build/features/hooks)) |

The engineer accepted this gap on 2026-12-28. The adapter's behavior under the new CLI has not been checked.

## When the driver is built

It follows the planned change in the series in [`gate-state-machine.md`](../../.claude/plans/gate-state-machine.md) that moves pushes after the run's `record` step, so that the run's active marker no longer releases them. That change alters the stops the driver must recognize.

Build it if two or more runs stall with no explanation: the agent ends its turn mid-run with no halt, background wait or engineer redirection. Decide on 2027-01-11 from the transcripts since the script merged.

If runs still skip or reorder steps once the check inside `marker.sh write` ships, that calls for a stronger gate, not for the driver.

Before `record`, the run has not yet marked the current commit, so the push gate denies `gh pr create` unless an earlier run already marked it. The gate still releases `git push` while the run's active marker is live. Until the active marker stops releasing pushes, a stalled run can therefore push to an open PR.

## Reopen when

- Cursor loads a mod's `modules` entry.
- Either harness ships a run object that attaches to the developer's conversation and survives a restart.
