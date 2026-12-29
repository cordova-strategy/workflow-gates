# Find the Cursor adapter's host under the `grok-agents` daemon

## Context

Make the Cursor adapter's host lookup find its host when agent commands run under the `grok-agents` daemon.

Ask: "Make the Cursor adapter's host lookup find its host when agent commands run under the `grok-agents` daemon" — accepted via label "Yes, plan that (Recommended)"

`_lib_cursor_host_pid` in `claude/.claude/hooks/_lib.sh` recognises a host by the process names `Cursor`, `agent` and `cursor-agent`. On Cursor 3.36.4 the walk meets none of them. Agent Shell commands, and by inference the adapter's hooks, run under a background daemon named `grok-agents` whose parent is PID 1. So the adapter has no host process id. The shim log shows `hostwalk=not-found` and `pin-no-host`. `docs/cursor-adapter.md` § "A host walk that found no host" describes what then breaks. The intended outcome is that the walk returns the daemon's PID, so identity resolves as it did before.

## Approach

Add `grok-agents` to the walk's `Cursor` arm, so the walk stops at the daemon and prints its PID. The rest is three test cases, plus the comments and doc passages that the new host makes wrong.

One edit covers every caller, because the hooks, the shim and `check.py` all run this same function. It also fixes scripts whose own `ps` a sandbox blocks. Those scripts take the PID that the pin exports, which the pin gets from this walk.

**Root problem:** under the daemon, the walk reaches the chain's top without meeting a name it knows, so the adapter has no host PID.

**Givens:**
- Agent commands run in a daemon that is detached from the app's main process. The vendor owns the app's process layout.
- The daemon sets its own process name and decides when it exits. The vendor owns both.

**Ledger:**
1. The observed chain is a bash shell, then `grok-agents`, then PID 1. The walk matches only `Cursor`, `claude`, `agent` and `cursor-agent`, so it returns 2 there. `[verified: the parent walk run in the app's agent chat; the name case in _lib_cursor_host_pid]` anchors: root
2. The lookup treats the `grok-agents` process as a host, with no handling for other unseen names. `[engineer-verified: "Yes, plan that (Recommended)"]` anchors: root
3. `ps -o comm=` prints exactly `grok-agents` for the daemon, with no path, because the app launches it with that process title. `[verified: the launcher's argument list and the title default in the app bundle, version 3.36.4; a live process list on macOS]` anchors: row1
4. **Mechanism: the name joins the `Cursor` arm, which returns at once.** A CLI that an IDE agent's Shell call starts under the daemon then shares the daemon as its host. That is the rule `docs/cursor-adapter.md` states for such a CLI under `Cursor`. A `claude` nearer than the daemon still stops the walk first. anchors: row1, row2, row3
5. Every conversation the daemon serves shares its PID. It exits 60 seconds after its last client leaves, even with work running. `[verified: one daemon process held the session databases of two open conversations; the 60000 ms grace and 0 unattended limit in the launcher's arguments, read with the daemon's own usage text]` So a lock or marker that names the daemon can read live for about a minute after the app quits. anchors: row4 — superseded by row8: the app's quit as what ends the daemon
6. The adapter's hooks run under the daemon too. `[unverified]` The daemon's bundle holds the code that runs hooks, and the shim log's `hostwalk=not-found` fits. But the log prints that same token for a failed `ps` read and for a timeout. The last check under Verification settles it. anchors: root
7. The change is live on `git pull`, with no `install`, because the shim and `check.py` source `_lib.sh` on each call. `[verified: host_walk_pid in hook-shim.py; host_walk_result in check.py]` anchors: row4
8. The daemon's life follows its clients, not the app. Another client can keep it running after the app quits. The app can also replace it, on an update, a settings change or a restart, while a conversation stays open. `[verified: a review's read of the daemon's usage text and of the app bundle's agent-host extension; neither case was observed live]` anchors: row4, row5
9. After a replacement, the open conversation's lock names a dead PID, because a session-id match never re-stamps it. Another conversation can then take that worktree without a deny and overwrite uncommitted work. This gap is accepted and documented. `[engineer-verified: "Accept and document (Recommended)"]` anchors: row4, row8
10. After a replacement, a skill's active-bypass marker also reads dead, so the next gate check evicts it. For a plan-review marker, `require-routing-read.sh` then stops enforcing until the skill re-activates. This gap is accepted and documented too. `[engineer-verified: "Accept and document (Recommended)"]` anchors: row4, row8

**Alternatives set aside:**
- **The `agent | cursor-agent` arm.** The walk would then prefer a CLI below the daemon, which breaks the shared-host rule in row 4.
- **Taking the chain's top process, whatever its name.** Row 2 excludes unseen names, and an ordinary terminal would become a host.
- **Finding the `Cursor` main process by name, outside the caller's ancestry.** Nothing would tie that PID to the caller.
- **Reading the exported host PID when the walk returns 2.** The pin fills that variable from this same walk, so it is empty in this case.

## Critical files

One `code-writer` dispatch covers all five files.

- `claude/.claude/hooks/_lib.sh`, `_lib_cursor_host_pid`:
  - The case arm becomes `Cursor | grok-agents)`.
  - The header comment must say that the daemon is also a host, and that its chain holds no `Cursor`. It now says every IDE record descends from the `Cursor` main process, which is no longer true.
  - The header's note on observed names must say that the daemon's name is a title, not a path, and that its name on Linux is unrecorded.
- `claude/.claude/hooks/tests/test_lib_cursor_identity.py`: two rows in `HOST_WALK_ROWS`, reusing `WalkRow` and the existing parametrized test. Give both ids containing `grok-agents`.
  - The daemon alone: status 0, printing the daemon.
  - `agent` below the daemon: status 0, printing the daemon. This row fails if the name goes in the CLI arm.
- `claude/.claude/hooks/tests/_cursor_identity_fixtures.py`: add `grok-agents.bak` to `HOST_NAME_LOOKALIKES`, which the walk rows already expand. That row fails if the name is later widened to a pattern.
- `code-file-size-exceptions.toml`: the `ceiling` of `_lib.sh` and of `test_lib_cursor_identity.py`, where the line count changes, set to the value the size check prints. The check requires an exact match.
- `docs/cursor-adapter.md`, the passages that say which process is the host or how long it lives:
  - § "What changes in Cursor", the worktree-lock bullet: under the daemon, the lock names the daemon and reads live until the daemon exits. This bullet is the one place that states row 5's 60 seconds, counted from the last client leaving. It also states row 9's gap, as read from code and not observed.
  - § "Cursor CLI beside the adapter", the Identity bullet: the daemon counts as `Cursor` does, both for a CLI with neither above it and for a CLI that runs under one.
  - The same section, the Lifetime bullet: a CLI anchored on the daemon keeps its state while the daemon runs, not while the app does.
  - § "Cursor-update regression checklist", check 2: add the daemon to the processes that must have no `sessions/` file.
  - The same section, check 8: `host_pid` is the daemon's id when the subagent runs under the daemon.
  - § "A worktree held by a live process": add a `grok-agents` entry. The way out is the `Cursor` entry's unlock under the same conditions, or waiting for the daemon to exit. Quitting the app leads to that exit only when no other client is attached.
  - § "A host walk that found no host": add the daemon to the processes to look for and the names the adapter matches.
  - § "A stale active-set entry", the sentence on quitting Cursor and running `check`: the daemon must also have exited, or `check` keeps the entry. The section's other way out, removing the set's directory, does not change. Nor do the two `check` notes that give it. Removing the directory clears the set even while the daemon runs.
  - Limitations, the Auto-Review bullet on signalling the host process: the process measured was the `Cursor` main process, and the daemon is unmeasured.
  - Limitations, "Cursor CLI beside the adapter", the bullet on a process named exactly `agent` or `cursor-agent`: that process is the host only when the walk meets neither `Cursor` nor the daemon.
  - The same Limitations entry, the last sentence of the bullet on Linux process names: `grok-agents` also resolves a host, and the daemon's name on Linux is unrecorded.
  - Limitations, "Subagent attribution", the resume difference's first item: replacing the daemon also ends a marker's host, so items 2 and 3 can happen with no resume.

Projected diff: about 45 lines.

## Verification

1. Add the test cases first and run `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_lib_cursor_identity.py -n 2 -k grok-agents`. The two host rows fail and the lookalike row passes. After the `_lib.sh` edit, all three pass.
2. Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. It selects the changed test file and always runs the file-size check.
3. Run the two lint commands in `CLAUDE.md` § "Commands".
4. Before merge, the engineer checks the hook side and the Shell side in the app. The live checkout holds this branch's commit, up to date with `main`, for the length of the check. It is a detached checkout, because the worktree holds the branch.
   - In a new conversation, the sessionStart report reads `Host walk: found.`, and a gated write into a free linked worktree goes through.
   - In two separate turns of that conversation, the agent runs this outside the sandbox: `bash -c 'echo "hook=$CLAUDE_CONFIG_ADAPTER_HOST_PID"; . ~/.claude/hooks/_lib.sh; _lib_cursor_host_pid; echo " status=$?"'`. Each run prints `status=0` and the same PID twice, and both turns print the same PID. `ps -o comm= -p <that PID>` prints `grok-agents`.
   - Any other result holds the merge for a diagnosis. A `not-found` can mean that row 6 is wrong, that a `ps` read failed, or that the walk timed out.

## Out of scope

- **Other unseen host names**, including the daemon's name on Linux and any title a remote daemon uses. Row 2 limits this change to `grok-agents`.
- **Keeping a lock or an active-bypass marker live when the daemon is replaced.** Rows 9 and 10 accept those gaps.
- **The advice to quit Cursor before `install` and `uninstall`.** The daemon can outlive the quit by about a minute, so that advice may need a wait. It concerns when `hooks.json` is safe to change, not the host lookup, and this change needs no `install`.
- **Telling a failed `ps` read or a timeout apart from "no host" in the shim log.** It would help diagnosis, but the lookup does not need it.
