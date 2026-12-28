# `/ready-for-review`: no native per-harness state machine

*2026-12-27.*

`claude/.claude/scripts/ready-for-review-run.py` stays the one holder of the run's transition table, under both harnesses. Neither a Claude Code mod nor a program built on Cursor's Agent SDK replaces it or is added on top of it now. [ready-for-review-state-machine.md](ready-for-review-state-machine.md) records the script itself.

## What each native option offers

Cursor's documentation now calls the product Grok Build. The documentation is served from docs.grok.com, where `https://cursor.com/docs/hooks` redirects. This record keeps the name Cursor for the desktop app and the `cursor-agent` CLI, which the adapter targets.

| | Claude Code mod | Cursor Agent SDK | Cursor hooks |
|---|---|---|---|
| Acts on the developer's own conversation | yes | not found: it creates or resumes agents of its own | yes |
| Holds state | `$.state` for the session, `$.store` across sessions | the calling program holds it | no store found; a script keeps its own files |
| Blocks a tool call | yes | yes, for its own agent, through `hooks.json` hooks | yes, `preToolUse` |
| Starts the next step unprompted | yes | yes, for its own agent | `stop` returns `followup_message` in the desktop app, 5 times per script by default |
| Built-in state machine | no; the mod's code is the machine | not found | no |

"Not found" means the pages read do not describe it.

Sources:

- Mods: [overview](https://code.claude.com/docs/en/plugins/mods/overview), [events](https://code.claude.com/docs/en/plugins/mods/events), [API](https://code.claude.com/docs/en/plugins/mods/api), [administration](https://code.claude.com/docs/en/plugins/mods/admin).
- Cursor: [TypeScript SDK](https://docs.grok.com/build/agents-window/sdk/typescript), [hooks](https://docs.grok.com/build/agents-window/hooks), [plugins](https://docs.grok.com/build/agents-window/reference/plugins).

## Cursor runs no mod

The plugin loaders in the desktop app (3.36.4) and the CLI (build 2026.12.23-045d656) read a plugin's `hooks/hooks.json` and take only its `hooks` key. A mod is named under `modules`, so its code gets no hook from either loader. This comes from reading both loaders' code; no mod was loaded into Cursor.

## What was run

On Claude Code 2.1.358, a throwaway mod loaded with `--plugin-dir` under `claude -p`:

- A slash command of the mod's ran `start`, `report preconditions passed` and `next` through `$.process.run`, and the run reached `verify`.
- A `tool.call` hook read `next` and denied a Bash call because no run existed yet.

Nothing from the Cursor Agent SDK was run. It needs a package install and an API key ([TypeScript SDK](https://docs.grok.com/build/agents-window/sdk/typescript)).

## The answers

**One transition table or two?** One. A mod can call the script, as the run above did. A Cursor hook script or an SDK program can start it as a subprocess.

**Does a native option change enforcement?** No. A mod's deny blocks a call, and so does a `PreToolUse` hook, which the Cursor adapter already carries. A check inside `marker.sh write` is reached by the same command in both harnesses. A mod also brings risks:

- The managed `allowManagedModsOnly` option stops a user's installed mod and leaves the user's settings hooks running ([administration](https://code.claude.com/docs/en/plugins/mods/admin)).
- A mod's own `$.process` calls can skip permission rules and `PreToolUse` hooks ([administration](https://code.claude.com/docs/en/plugins/mods/admin)).
- A mod that answers `tool.call` without calling `next` keeps every `PreToolUse` hook outside managed settings from running ([events](https://code.claude.com/docs/en/plugins/mods/events)).

**What does each cost someone who installs this repository?**

- **Mod:** a plugin to install, on Claude Code 2.1.287 or later in the terminal ([overview](https://code.claude.com/docs/en/plugins/mods/overview)), with TypeScript to maintain against its mod API. Cursor users get nothing from it.
- **Cursor SDK:** Node.js or Python packages, an API key, and billing as for any other agent run. The run would move out of the developer's conversation into an agent the program starts.
- **Script:** `python3`, which the repository already requires.

## What follows

- The PR series in [`gate-state-machine.md`](../../.claude/plans/gate-state-machine.md) goes on unchanged. The planned write check, under which `marker.sh write ready-for-review` refuses unless the run is at `record`, requires an in-Cursor run of the script first.
- A driver that starts the next step unprompted stays possible later: a mod for Claude Code and a `stop` hook for the Cursor desktop app, both calling the script. Each is a second thing to maintain, so it needs a problem that advising plus the write check leaves open.
- Cursor's documentation offers the new Grok Build CLI as an update from `cursor-agent` ([what's new](https://docs.grok.com/build/whats-new)). The new CLI lets only `PreToolUse` and `UserPromptSubmit` block and ignores the output of other events ([hooks](https://docs.grok.com/build/features/hooks)). A `stop` follow-up would therefore not drive a run there. The adapter's behavior under that new CLI has not been checked.

## Reopen when

- Cursor loads a mod's `modules` entry.
- Either harness ships a run or workflow object that attaches to the developer's conversation and survives a restart.
- Skipped or out-of-order steps keep happening after the write check ships.
