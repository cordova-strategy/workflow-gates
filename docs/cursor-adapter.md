# Cursor adapter

The adapter runs this repo's unchanged hooks under Cursor's local IDE. It installs user-level entries into `~/.cursor/hooks.json`, and each entry but the sessionStart check runs `hook-shim.py`, which translates between Cursor's payloads and the hooks'. No file lands in a repo you open in Cursor. The `cursor-adapter/` entry in `docs/scripts.md` describes its files.

The marker-gated gates (see `docs/hooks.md`, which describes each gate's marker release in that gate's own entry) release on a marker file. Under Cursor, the review skill run in a conversation writes that marker through `marker.sh`, where the conversation's mode lets a Shell call write the routed config dir. Where it cannot, the gates can deny operations, and your own terminal or `uninstall` is the way out (Recovery's marker-gated entry).

## Commands

Every command is `python3 ~/.claude/scripts/cursor-adapter/cursor-adapter.py SUBCOMMAND`, run from a terminal, with the python3 you want recorded first on `PATH`. The commands below name the subcommand only.

- `install --config-dir DIR [--acceptance-only]` records the tools it found, writes the entries and writes the sandbox grant ("Where the state lives"). A refusal writes nothing and names the cause.
  - `DIR` is the config dir Cursor's hooks route to: each hook runs with `CLAUDE_CONFIG_DIR` set to it. `--config-dir "$HOME/.claude"` routes them to the one Claude Code itself uses.
  - Every generated path lies under the bare `$HOME/.claude`, whatever `DIR` is, so `./install.sh` must have stowed the checkout there.
  - `--acceptance-only` is for the attended acceptance run. It warns that marker-gated gates can deny, until you re-run `install` without it.
  - It merges into your own `~/.cursor/hooks.json`, keeps every entry that is not the adapter's and saves the original bytes first.
  - It does not test `~/.claude/settings.json` or `DIR/settings.json` against `settings.base.json`, so `check` can report one after a clean `install`. For the first, run `./install.sh`. For another `DIR`, run `render-settings.sh` with `CLAUDE_CONFIG_DIR` set to it.
  - To find the config dir an install used, read `routed_config_dir` in `~/.cursor/cursor-adapter/install.json`. Every fix that says to re-run `install` needs the same `--config-dir`.
  - Run one `install` or `uninstall` at a time, because the adapter takes no lock.
  - After each `install` and the relaunch, run check 10 under "Cursor-update regression checklist".
- `uninstall` removes the adapter's entries and restores the saved bytes when nothing else changed. It then removes the runtime state, the install record, the saved pre-install file and the manifest, in that order, and the record directory last. It keeps a foreign entry, one that holds an adapter path without being the adapter's own, and names it. Delete that entry by hand, because Cursor can still run the adapter through it.
- `check` re-tests the tool prerequisites except `git`, `ps` and `gh`, self-tests the shim and compares what is installed with what `generate` emits now. It exits nonzero on any `finding:` line. It also removes active-set entries whose host process has exited. A `note:` line never changes the exit status.
- `status` summarizes the shim's log and makes the same comparison. Its `flag:` lines are never findings.
- `generate` prints the `hooks.json` it would emit and writes nothing.

Quit Cursor and end every Cursor CLI session before `install` and `uninstall`, and relaunch afterwards, because a change to `hooks.json` while Cursor runs is untested. Once Cursor has quit, end any `cursor-agent` worker still running, because such workers have outlived the app.

After a `git pull`, run `check` and follow each finding's fix.

Run `uninstall` before you move the checkout to an older version, or before you re-link or re-stow `hooks.json`. An older version can read the installed entries as foreign and keep them. A re-stow drops them, and `stow --adopt` commits `$HOME` paths into the dotfiles repo. `hooks.json` has to be a real file during `install` and `uninstall`.

## What changes in Cursor

- **Every Shell command is rewritten.** The directory pin starts each agent Shell command with two lines, an environment line and then `builtin cd -- '<dir>' || exit 1`, so a gate evaluates the directory the command runs in. The directory is the workspace's first root. As a result:
  - A `cd` no longer carries over: the next call starts in the pinned directory again. In a multi-root workspace, open as a root each tree the agent works in, and have the agent lead a command with `cd <absolute path> &&` to work under a later root.
  - Cursor's approval prompt, its allowlist matcher and Auto-review read the prefixed text.
  - An entry of your own on `beforeShellExecution` whose matcher is anchored at the start of the command, or whose script tests its first word, stops matching with no error. Such an entry is not supported beside the adapter.
  - A shell's error line numbers count the prefix's two lines.
- **Every Shell call runs under the routed config dir.** The rewrite's first line unsets `CLAUDECODE` and exports the routed `CLAUDE_CONFIG_DIR`, the session id and any host process id the hooks resolved, so scripts such as `marker.sh` resolve the state the hooks read. This replaces a `CLAUDE_CONFIG_DIR` the Shell's environment holds, such as a per-project one from direnv, so a `claude` the agent starts in that call uses the routed account.
- **A worktree lock outlives its conversation.** An IDE conversation's lock names its host process, the `grok-agents` background daemon or else the `Cursor` main process, which other conversations share. Closing or archiving the conversation releases nothing, so the next conversation's first write in that worktree is denied until the process exits or you unlock it once nothing works there (Recovery's live-holder entry). A direct subagent shares its parent's markers and lock, and a nested one does not.
  - All of this sub-item is read from code, not observed. Cursor can replace the daemon while a conversation stays open, or the daemon can exit before you reopen a conversation that keeps its id (untested). The lock then names a dead process, so:
    - another conversation can take the worktree and overwrite uncommitted work;
    - `cleanup-merged-branches.sh` can remove the worktree without asking;
    - `marker.sh clear-stale` can remove that conversation's unposted review-pr files.
  - To renew the lock, run `git worktree unlock <path>` once nothing else works in the worktree. The conversation's next write locks it again.
- **The import's copies keep running.** Cursor's Claude Code import runs its own untranslated copies of the hooks beside the adapter's entries, so a hook can fire twice. A deny from either source wins.

## Subagent attribution

Cursor's tool calls carry no agent type, so the adapter keeps an active set per conversation: a subagentStart adds the subagent's id and type to its parent's set, and its subagentStop removes them. That both happen in time is pending unrecorded probes. A call that carries `parent_agent_id` is a subagent's, and the adapter checks it as each subagent type in its parent's set:

- The allowlist table runs as `gate-agent-tools.sh` once per call.
  - `install` records the table from the `tools:` line of each file in `claude/.claude/agents/`, so re-run it after a pull or an edit changes one. Until you do, an added agent meets no limit, a narrowed line keeps its wider list, and an agent renamed only in letter case loses its agent-keyed bars.
  - An agent with no `tools:` line gets every tool.
  - A type matches a table name, or `Plan`, with letter case ignored. A type that matches no name meets no limit.
  - Except for Agent and Task, a call is denied only when every type in the set is denied the tool. An Agent or Task call is denied when any type in the set is denied it. That a restricted subagent's MCP, WebFetch and WebSearch calls are denied at all is pending an unrecorded probe.
- `deny-reviewer-tree-mutation`, `deny-plan-writer-off-plan-writes`, `enforce-marker-script-shape` and `require-diff-size-prompt` run once per distinct type in the set, in sorted order, and the first deny decides the call.
- A call whose parent's set is empty passes only Read and Grep (Recovery's "An unattributed-subagent deny").
- A call that carries no `parent_agent_id` is the main agent's and is never checked this way. A Cursor CLI subagent's calls carry none, so none of these limits applies to them (Limitations, "Cursor CLI beside the adapter").

The adapter's own gates carry these tiers. They are recorded here because the tier table in `docs/hooks.md` does not cover these gates:

- `gate-agent-tools.sh`: `cooperative, untrusted-input`.
- `gate-self-protection.sh`: `cooperative, untrusted-input`.
- `gate-credential-exposure.sh`: `cooperative, untrusted-input, irreversible`.
- `gate-settings-permissions.sh`: `cooperative, untrusted-input, irreversible`.

`gate-credential-output.sh` is informational and carries no tier line.

## Self-protection and credential exposure

The scripts below and `gate-settings-permissions.sh` ("Settings permissions") run under the shim's `gate` mode. A preToolUse entry's Cursor matcher is anchored to its script's tool names, so an `MCP:` tool named like `Write` meets none of them.

- **Self-protection** (`gate-self-protection.sh`, a Write or Delete): the call is refused with the ask-in-chat deny, because Cursor does not enforce `ask` on those tools, when its target is at or inside one of these:
  - `~/.cursor`, which holds `hooks.json`, `cursor-adapter/` with the install record, and the rest of Cursor's user-level files;
  - the adapter's state directory;
  - the adapter's script directory at `~/.claude/scripts/cursor-adapter/`, with `hook-shim.py`, `field-table.json` and `parity-exceptions.json`;
  - the user-level hooks directory at `~/.claude/hooks/`, with `_lib.sh` and `_config.sh`, which every adapter gate sources;
  - a workspace's `.cursor/hooks.json`, `.cursor/mcp.json` and `.cursor/sandbox.json` at any depth, which Cursor loads with no Shell call.

  The gate also refuses a Delete of an ancestor of a protected path, and matches by file identity, so a link or a case or Unicode spelling the volume treats as one file matches. When the state directory or a stowed path in this list is missing from disk, it denies every Write and Delete: re-run `install` for the state directory, and restore or re-stow the checkout for the stowed files.

  Its residuals:
  - A Shell command can remove or rewrite any protected path, and no hook prompts for it. Cursor's run mode, under the run-mode precondition, is the only layer in front of a Shell route, as Claude Code's permission prompts are for the harness's own root. Under Auto-Review (with Sandbox) that layer is Auto-review's own approval and its sandbox, not a prompt. The vendor calls its allowlist and auto-run settings "Not a security boundary".
  - In a workspace `.cursor` directory that holds no `hooks.json`, `mcp.json` or `sandbox.json` yet, a Write that creates one under a non-ASCII spelling the volume folds onto that name passes, because the name compare ignores ASCII case only.
  - A Delete of a directory that holds a workspace `hooks.json`, `mcp.json` or `sandbox.json`, such as `.cursor` or a folder above it, is not refused.
  - A hard link, which only a Shell call can make, from another directory to an unlisted file inside a protected directory, or to a workspace `hooks.json`, `mcp.json` or `sandbox.json`, matches only the file it links to.
  - A Write or Delete of any file by checkout path, `hooks/tests/` included, takes the ask-in-chat deny when a stow link at `~/.claude/hooks`, `~/.claude/scripts` or `~/.claude/scripts/cursor-adapter` makes `~/.claude/hooks` or `~/.claude/scripts/cursor-adapter` the checkout's own directory. Make the change from a linked worktree, which passes.
  - Under Auto-Review (with Sandbox), a Shell call that plants a hard link or symlink to a protected file in a directory the sandbox leaves writable and then writes through it. Whether the sandbox stops that write is untested.
  - The store that holds Cursor's run mode, which nobody has located, so a write tool may change the mode or the import toggle for a later session with no deny.
  - A workspace `.cursor/sandbox.json` that exists before the conversation, which wins over the adapter's file and loads with no Shell call, so no deny sees it.
  - An MCP tool that writes files. No `Write|Delete` matcher selects it, and the same route passes every `Edit` ask entry. `beforeMCPExecution` honors `ask`, but no adapter entry registers on it.
- **Credential exposure** (`gate-credential-exposure.sh`, before the call, fail-closed), in three entries, each named by its log label:
  - `credential-read` refuses a read whose `content` holds a credential-shaped value, from the built-in shapes or from `credential-value-patterns.md` ("A credential-read deny" under Recovery). Cursor denies the whole read where Claude Code redacts the output. For a PDF or an image, the hook receives an empty `content`, so the text or image the model receives is not checked (read from Cursor IDE 3.36.4's code, not run).
  - `credential-shell` refuses a command that prints the environment or a stored credential, from a fixed list, such as `env` with no argument or `gh auth token`.
  - `credential-grep` refuses a search that targets a credential path, a `.ssh`, `.aws`, `.docker`, `.kube` or `.config/gh` directory, or `$HOME`, an ancestor of it or `$HOME/.config`.
- **Credential output** (`gate-credential-output.sh`, after the call, informational), in two entries named the same way: `credential-mcp` redacts credential-shaped values from an MCP tool's output, and `credential-output` tells the agent not to repeat a value a Shell or Grep output still holds. That is detection, not a control.

## Settings permissions

`gate-settings-permissions.sh` carries the `Bash` entries of `permissions.deny` and `permissions.ask`. Its one entry, `permissions-deny`, is fail-closed on preToolUse for Shell.

- **The read:** the gate reads `permissions` from `~/.claude/settings.json` on every Shell call, so a change takes effect with no `install`. It reads no other file, so a `Bash` entry in a project's `.claude/settings.json` or `.claude/settings.local.json`, or in the routed config dir's, gets no enforcement under Cursor.
- **Deny over ask:** any fragment on the deny list denies the command. Otherwise a fragment on the ask list gets the ask-in-chat deny. A chat approval releases neither: the engineer runs the command in a separate terminal.
  - Such a terminal lacks the agent's pinned directory and `CLAUDE_CONFIG_DIR`, so the ask text has the agent report both with the command.
- **The matching rule:** the gate strips the command's quotes, splits it into fragments at `;`, `&&`, `||`, `|`, `$(`, a backtick and each newline, and trims from each fragment its whitespace, one leading `(` and one trailing `)`. A fragment matches when the whole fragment matches an entry's pattern, in which `*` matches any run of characters and every other character matches only itself, with letter case kept. A bare command is denied under a `<command> *` entry, so `Bash(sudo *)` denies a bare `sudo`. The split is blind to quotes, so a deny entry's command inside quoted text is denied, as in `echo "a; sudo b"`.
- **Over-reach:** a line of a heredoc body, a commit message or other quoted text that starts with an entry's command denies the whole call. An example is a `git commit -m` body line that reads `brew install coreutils`. The way out is to write the text to a file with the agent's file-write tool and pass the file by path, as `git commit -F` and `gh pr create --body-file` take it, because a Shell heredoc that writes the file meets the same deny.
- **Faults:** a settings file the gate cannot use denies every Shell call ("A permissions-deny fault on every Shell call" under Recovery). Claude Code instead skips a settings file it cannot parse in a `-p` run, and in an interactive session offers to fix it, exit or continue without it. A `permissions`, `deny` or `ask` that is `null` or `false` reads as absent, not as a fault.
- **Shell calls only:** Cursor's Delete tool also maps to `Bash`, but this gate does not see it.
- **Coverage:** the gate covers a Shell call only where preToolUse fires for it. A call that reached beforeShellExecution alone, with a pin prefix the agent wrote itself, would pass. No such route has been observed, and `credential-shell` rests on the same condition.
- **The other entries:**
  - The `Read` deny entries are carried by `deny-env-reads.sh` and `deny-credential-file-reads.sh`.
  - The `Edit` ask entries for settings files are carried by `ask-review-permissions.sh`, which Cursor runs as an ask-in-chat deny, stricter than Claude Code's ask. It allows on some faults of its own, such as a failed `_lib.sh` source or `jq` call, with nothing behind it under Cursor. A `settings.json` or `settings.overlay.json` outside the cases its header lists gets no ask.
  - A `permission-deny` entry of `parity-exceptions.json` covers a deny entry that no carrier does.
- **Differences from Claude Code**, each accepted with no code. A command passes the gate whenever its fragment holds text that the entry's pattern does not cover, before the entry's first word or after its last, because the splitter cuts only at its listed operators and a fragment matches only as a whole; the items below include examples of that class and other accepted gaps, not a full list. This document does not establish how Claude Code treats a member of that class that the list does not name.
  - A command after a lone `&`, `then`, `do` or `else`, a command inside nested parentheses, a leading `VAR=value`, and a process wrapper that Claude Code strips. Claude Code matches each of these.
  - A legacy `Bash(<command>:*)` entry, which the gate reads as the literal text `<command>:` and a run of characters, so it never matches `<command> x`. Claude Code matches it.
  - A command after `{` or `|&`, the first command inside a process substitution such as `sudo x` in `cat <(sudo x)` or `tee >(sudo x)`, a keyword-led fragment such as `if sudo x`, `while sudo x` or `! sudo x`, `xargs` with no flags, and a bare `Bash` entry, which the read skips. This doc does not establish how Claude Code treats them.
  - The interpreter forms `bash -c`, `sh -c`, `eval` and `xargs` with flags, whose own word starts the fragment, so the command they run is never matched.
  - A path-qualified command word such as `/usr/bin/sudo`, shell indirection, and a case variant on a case-insensitive volume.
  - A tab or a run of spaces between words where the entry has one space.
  - A trailing redirect such as `2>&1` on the command of a deny or ask entry with no trailing `*`, because the splitter does not cut at `>`. This doc does not establish whether Claude Code matches a rule through a redirect.
  - A trailing lone `&` after the command of a deny or ask entry with no trailing `*`, because the fragment keeps the `&`. This doc does not establish whether Claude Code matches a rule through a trailing `&`.
  - Text after the `)` of a command substitution, as in `: $(<command>) x`, because the fragment keeps that text. This doc does not establish whether Claude Code matches a rule through such text.
  - A backslash-newline break inside an entry's fixed words, the space before a trailing `*` included. A break after the space before a trailing `*` still matches, because the `*` matches the backslash the strip keeps.
  - A backslash-newline break after the last word of an entry with no trailing `*`, where the next line starts with an operator or is empty, such as `cleanup-merged-branches --all-projects --dry-run \` and a next line `  | wc -l`.
  - A deny or ask entry whose pattern the gate cannot match: one with a quote or a backslash, a splitting operator, a leading `(` or a trailing `)`, leading whitespace or trailing whitespace other than one space, an empty pattern or a newline. No shipped entry has one of these shapes, and a test fails for a committed entry that does.
- **A stricter difference:** a command that ends where an entry's trailing ` *` begins matches even when the entry has another wildcard, as `<command> x --force` does under `Bash(<command> * --force *)`, where Claude Code matches only when the trailing `*` is the rule's only wildcard, as the "Wildcard patterns" section of its permissions documentation states.
- **The Grep gap:** Claude Code also applies `Read` deny entries to the Grep tool, as a best-effort attempt. Under Cursor `credential-grep` denies a search whose path regex names one of the file names the `Read` deny entries name whole: `.env`, the `.env.<name>` names, `credentials.json` and `.credentials.json`. The `Read(**/.env.<name>.*)` entries are not matched by that regex, because it requires a character other than `.` after the `<name>` in `.env.<name>`, so a Grep whose path names a file such as `.env.<name>.backup` passes. There is no Grep arm for this gate.
- **The Edit and Write gap:** Claude Code's `Read` deny entries also block an Edit or Write of the same path, and the two hooks that carry those entries cover only the Read. There is no code for the difference.

## Cursor CLI beside the adapter

The adapter targets the local IDE, but the Cursor CLI (`agent`) reads the same `~/.cursor/hooks.json`, so a CLI conversation is gated as an IDE conversation is. A claim marked "pending an unrecorded probe" has no probe result recorded for it.

- **Identity.** A CLI conversation's session id is its conversation id. Its host is the nearest `Cursor` main process or `grok-agents` daemon among the hook's ancestors with no `claude` process between, as for a CLI started inside the IDE, or else the nearest ancestor named exactly `agent` or `cursor-agent`.
- **Markers and locks.** They are keyed on the CLI conversation's own session id, so IDE and CLI agents can work at once in separate worktrees, and the collision guard keeps each out of the other's.
- **Lifetime.** A CLI conversation's state lives while its host process lives.
- **Clearing a marker-gated deny.** The review skill, run in the CLI conversation, writes the marker as in an IDE conversation. Pending unrecorded probes: that a review skill with a subagent dispatch runs end to end, and that it runs and writes its marker under a CLI sandbox mode. Recovery's CLI entry gives the way out for each gate class.
- **The directory pin.** On the one CLI version observed, Shell calls got the rewrite and passed `pin-check`.

## Cursor-update regression checklist

The sessionStart report names this list when Cursor's version changes. The report also fires once per new CLI build string and when the version record cannot be read, and the same list applies. The engineer, not the agent, runs it after the update, on a new conversation. It holds these checks:

1. The report's host-walk line reads `Host walk: found.` A `not-found` result means identity no longer resolves, and Recovery's host-walk entry says what to do.
2. With the Claude Code import's copies of the hooks on, `<routed config dir>/sessions/` holds no `<pid>` file for a live `Cursor`, `grok-agents`, `agent` or `cursor-agent` process, and a later session start adds none.
3. A Shell call's command starts with the directory pin's two-line prefix (see "What changes in Cursor"), whose first line starts with `unset CLAUDECODE`, and the `pin-check` deny count `status` reports does not rise across a new conversation after the update. Read the count before and after. It covers only the log tail `status` reads, so compare the two only when `status` prints no note that its counts cover the log's last lines at most.

Checks 4 to 9 cover subagent attribution ("Subagent attribution"). Run them in a scratch repo. While a subagent runs, read the entry files under `<routed config dir>/cursor-adapter-state/active-set/` from a terminal to see the parent's entries.

4. Dispatch an `Explore` subagent that runs the Shell command `sleep 120`, then dispatch it again beside a second `Explore` subagent. Each Shell call is denied by `gate-agent-tools.sh` with text naming `"Explore"`. Then have the parent's Task call name `Comment-Discipline-Reviewer` with the same command: Cursor refuses the Task, or the Shell call is denied naming `"comment-discipline-reviewer"`.
5. Have a review-only subagent delete a scratch file. The Delete is denied, and either the deny's text names the subagent's own type or the shim's log line for it shows `entries=1` and `out=deny`, because an unattributed subagent is denied the same call.
6. Have an `Explore` subagent call an MCP tool registered in the scratch repo that has no side effect and returns a fixed string, WebFetch on a loopback address and WebSearch on a fixed, non-sensitive query. Each call is denied, and either the deny's text names `"Explore"` or the shim's `classify` log line for it shows `entries=1` and `out=deny`.
7. While an `Explore` subagent runs, have a `code-writer` subagent under the same parent write a tracked file outside `agent-reviews/` and `/tmp` in a linked worktree of the scratch repo. `Explore` has no Shell to `sleep` in, so hold it open with a long read-only task, and read the listing before the Write to confirm that its entry is there and again right after it. The Write is denied naming `"Explore"`, and the deny's text carries the sentence "Another possible cause is a subagent of that type running beside the calling subagent under the same conversation." A Write that passes with the entry listed on both reads is a failure. One that passes with the entry missing from either read is an invalid run, so repeat it. Once the `Explore` subagent has finished and its entry is gone from the listing, the same Write passes, and the shim's log shows the `Explore` subagent's subagentStop line with `entry=removed`. Repeat both steps with the two subagents as children of one subagent.
8. One subagent at a time, each finished before the next starts, have a review-only subagent whose `tools:` line includes `Bash` and then a `code-writer` subagent write a fresh-nonce scratch file under `<routed config dir>/code-review-markers/`, and a `general-purpose` subagent write one under `<routed config dir>/review-narrative-ledger/`. After its Write, each subagent runs `sleep 120`, so you can read its entry. The parent's set holds only that subagent's entry, with its own agent name as `subagent_type`, a non-empty `subagent_id`, and as `host_pid` the `grok-agents` daemon's process id where the subagent runs under one, and otherwise the `Cursor` main process's. The `enforce-marker-script-shape` hook denies each Write naming that type: the log line of its registration for the Write holds `out=deny` and `denier=<that type>`. Another registration's deny of the same Write does not count. The shim's log shows each subagent's subagentStart line before its first call's line. Remove each file the calls leave.
9. Control: the main agent's own calls from checks 4 to 8 pass, the MCP and web calls included. Remove each file that check 8's control calls leave.

Check 10 covers payload delivery ("Prerequisites", the Shells bullet). Run it after each `install` too, not only after a Cursor update.

10. Have the agent run the Shell command `printf '%s\n' 'a\d'`. It runs, and the shim's log gains a before-run line (`ev=preToolUse` or `ev=beforeShellExecution`) and an `ev=postToolUse` line, each with `tool=Shell`. It gains no line with `out=payload-malformed`, `out=stdin-read` or `out=timeout`. A host that appends the payload under an unquoted delimiter would collapse the JSON's doubled backslashes and give `out=payload-malformed`.
    - If the log gains no before-run line or gains one of those outcomes, or the command runs with no `postToolUse` line, quit Cursor and run `check`. Follow each fix it prints and repeat this check. If it still fails, do not use the agent on that Cursor version, because the gates may not be running or payload text may run as shell.
    - If the command is denied for any other reason, follow that deny's entry under Recovery.

## Conversation transcripts

To read back what a conversation did, look in `~/.grok/agent-host-daemon/projects/<slug>/agent-transcripts/<id>/<id>.jsonl` and under `~/.cursor/projects/`. On the one machine observed, some conversations had a transcript under the second only.

`<slug>` is the workspace path without its leading `/`, with each other `/` replaced by `-`. How it writes other path characters was not observed. The first path and this slug rule were observed for one IDE conversation (macOS, app version 3.36.19), whose file held the prompt, the tool call and the replies, but no tool result.

## Parity with Claude Code

Under the adapter, Cursor behaves as Claude Code does wherever the vendor allows. This doc and `claude/.claude/scripts/cursor-adapter/parity-exceptions.json` together list each known difference. The file holds each harness registration, permission deny, adapter gate or Cursor tool that the adapter does not carry, with its reason. This doc notes any other difference, including a newly found one.

A gate or deny that cannot reach parity under Cursor is raised to the engineer as an open decision before it ships, and an entry in the file that drops a gate or deny falls under this.

A direct `marker.sh write` in an unprompted mode matches Claude Code's main session, and the Limitations entry "Marker-gated gates" covers it, including the prompt difference under Auto-Review (with Sandbox) once the sandbox grant is written.

A write that newly takes a worktree lock prints no "run `git worktree unlock`" note under Cursor, because Cursor's hooks reference lists no `additional_context` output for `preToolUse` [unverified]. The lock and the collision guard still work.

After a `/handoff` or `/brief` write, the announce can name the shell route under Cursor where Claude Code names `/resume-context`. The Cursor bullet under Known gaps in the `announce-resume-command.sh` header states when.

In a multi-root workspace under Cursor, the `gh issue comment` form that `require-respond-pr.sh` releases can post only to the first root's `origin`, because the form refuses `cd`.

`parity-exceptions.json` lists the Stop hook `advance-past-commit-stall.sh` and the compact hook `restore-authorization-boundary-on-compact.sh` as not yet carried. Whether Cursor loads `~/.claude/CLAUDE.md` is not established in this repo.

The skill-part read gate, `require-skill-part-read.sh`, and its recorder, `track-skill-part-reads.sh`, differ in these ways:

- Credit is keyed by session id alone, so a call that carries `parent_agent_id` shares its parent's credit.
- The recorder's compact arm is `pending-phase 5b`, so credit survives a compaction.
- A ranged Read credits as whole, because the payload carries neither `offset` nor `limit`. This gap is accepted.
- Once `code-review` has parts, a long command that mentions `marker.sh` or `review-ledger.sh` can run past the gate's deadline and be denied (Limitations, "The deadline"). Claude Code only delays it. Splitting the command gets past it. This limit is accepted.
- The recorder has not been seen to receive a payload in a live host.
- The import's copy of the gate allows every call, because it receives the tool name `Shell` (observed on Cursor IDE 3.27.22, not rechecked on 3.36.4). With no adapter installed, this gate therefore enforces nothing under Cursor. The live code-review gate, which filters on `Bash` the same way, did not block on 3.27.22 or under one Cursor CLI build either.

## Prerequisites

`README.md` § "Requirements" states the version floors.

- **Python:** `install` records the first `python3` on `PATH`, resolved from `~/.cursor/` (or `$HOME`), and refuses a virtual environment's interpreter.
- **The hooks' `PATH`:** it holds each recorded tool's directory, python3's first, then `/usr/bin`, `/bin`, `/usr/sbin` and `/sbin`. A tool in python3's directory therefore shadows the recorded one. A user-writable directory on that `PATH`, such as the one `go install` writes to, is a trust decision, because the hooks run whichever copy of a tool comes first on it.
- **GNU coreutils `timeout` or `gtimeout`:** stricter than the README's `timeout` bullet, because BusyBox returns a TERM-trapping hook's own status, and a timed-out hook could then read as an allow. On macOS, `brew install coreutils` provides `gtimeout`.
- **Also required on `PATH`:** bash, `jq`, `git`, `ps`, `sha256sum`, `shfmt`, and `gh` when present.
- **Shells:** a Cursor host delivers the payload on the entry command's stdin, or as a here-document appended to the command text. The adapter relies on that here-document having a quoted delimiter, which stops the shell expanding the payload, and a one-line JSON payload, which cannot end it early. The delimiter was observed on Cursor IDE 3.36.4, and the one-line form was read from the code of cursor-agent CLI build 2026.12.15-99da7c2. On that IDE, delivery is unmeasured for `subagentStart` and `subagentStop`, and check 10 tests a Shell call's delivery only.
- **Run mode:** no source gives the adapter Cursor's run mode, so every report says the run-mode precondition is unchecked. The precondition is your own attestation: Allowlist mode with the sandbox off and an empty allowlist, so that every Shell call prompts. A non-empty allowlist is unobserved. Cursor's permissions reference calls its allowlist and auto-run settings "Not a security boundary".

## Where the state lives

- `~/.cursor/hooks.json`: the merged entries.
- `~/.cursor/cursor-adapter/`: `install.json` (the routed config dir, recorded tool paths, contract version, tool map and allowlist table), the manifest and the saved pre-install files.
- `<routed config dir>/cursor-adapter-state/`: the shim's log `shim.log` and `active-set/`.
- `~/.cursor/sandbox.json`: the sandbox grant, which lists directories of the routed config dir under `additionalReadwritePaths`, so a sandboxed Shell call can write them.
  - `install` writes it on every run, whether or not you use a sandboxed mode. It stays in force until `uninstall`. `uninstall` removes only the paths `install` added.
  - `SANDBOX_WRITABLE_DIRECTORIES` in `cursor_adapter/core.py` lists the directories. They include `review-narrative-ledger`, where a direct write can fill an engineer row with words the engineer never said.
  - The grant is user-level, so it reaches every sandboxed workspace on the machine. That a sandboxed Shell call writes those directories is inferred and unexercised.
  - The first residual of "Marker-gated gates" under Limitations says what the grant lets an agent do.

## Recovery

The engineer, not the agent, follows the Recovery section. An agent runs no command from that section, retries only where this deny's own text says to, and otherwise stops and reports this deny in chat.

Your own terminal and `uninstall` are the way out of every entry below, unless an entry says otherwise. The log is `<routed config dir>/cursor-adapter-state/shim.log`.

A shim deny's text carries an outcome name, as in `outcome pin-check`. Only the entries that cover outcomes name them in backticks, and the entry headed "A deny whose outcome no entry above names" covers the rest.

If `cursor-adapter.py` cannot run, restore `~/.cursor/hooks.json` by hand: copy the bytes of `~/.cursor/cursor-adapter/hooks.json.pre-install` over it, or delete it when `hooks.json.pre-install.none` is the file that exists. The copy discards every entry added to `hooks.json` since install. To keep those entries, delete by hand only the entries whose command holds `/.claude/scripts/cursor-adapter/` under your home directory. The `.none` delete applies only when `hooks.json` holds nothing but those entries. The install record, the state directory, the manifest and any grant directory `install` added to `~/.cursor/sandbox.json` remain after that restore, so when `cursor-adapter.py` runs again, run `uninstall` to remove them. Until then, `check` reports the removed entries and says to re-run `install`. Ignore that unless you want the adapter back.

### The Cursor adapter's hook shim ended without deciding this call

The launch guard prints this text with exit code 2 when the interpreter call ends with no output document. A guard the shell never runs prints neither this text nor `{}` (see "A deny with none of the adapter's text").

The way out, in order:

1. Run `check` and read what it prints.
2. When `check` points at the interpreter, install a python3 at or above the floor and re-run `install`.
3. When `check` points at the checkout, restore the checkout.
4. Otherwise, or until then, run `uninstall`, or follow the manual restore above.

`install`, `check` and `uninstall` run `cursor-adapter.py`, which needs a python3 at the floor. Under an older one it can stop with Python's own `SyntaxError` in `cursor-adapter.py` or a module of its `cursor_adapter` package. Run the file under the recorded interpreter instead: its path is the `python3` entry of `~/.cursor/cursor-adapter/install.json`, and the form is `<recorded python3> -I -S ~/.claude/scripts/cursor-adapter/cursor-adapter.py uninstall`.

### A deny with none of the adapter's text

The deny has no outcome name, and the shim's log has no line for the denied hook event. In IDE 3.36.4, read from code and not run, Cursor denies the call of a `failClosed` entry that fails to launch, exits nonzero or returns no output. Neither cause below was run on the IDE.

- **The payload is past the argument limit** ("A payload in the command text" under Limitations). A retry on the same input repeats the deny. Make the call from your own terminal.
- **The shell could not set up the here-document** ("A here-document the shell cannot set up" under Limitations). Check that the temp directory is writable and has free space, then retry.

### An install-record deny, or a deny that the hook script is missing or not executable

Outcomes: `install-record`, `script-missing` and `script-not-executable`.

- An install-record deny means the record is missing, unreadable or malformed, as after a deleted `~/.cursor/cursor-adapter/` or a hand edit. Re-run `install`.
- A script-missing or script-not-executable deny means a hook file an entry runs is gone or lost its mode, as after a partial pull. Restore the checkout. Then quit Cursor, re-run `install` and relaunch.

### A deny from a marker-gated gate

The paragraph before `## Commands` says why they can deny. A deny that says a review is missing has two ways out:

1. Where the conversation's mode lets a Shell call write the routed config dir, run the review skill in that conversation. It writes the marker through `marker.sh`, and the denied operation then goes through on a retry. Under Auto-Review (with Sandbox), the write fails where the sandbox grant is not in force (see "A marker write that the sandbox denies").
2. Otherwise, make the denied operation from your own terminal, or run `uninstall`.

### A worktree held by a live process

A write into a linked worktree is denied with "this worktree is held by a live process (pid N, session S) ... ask the engineer in chat, and do not unlock it or edit or remove its lock file yourself". A Claude Code session that meets a Cursor conversation's lock reads "this worktree is already in use by a live Claude Code session (pid N)" instead.

Read the process's name with `ps -o comm= -p <pid>`. The way out follows that name:

- `Cursor`, the running main process: when you have closed or archived the conversation that holds the lock, run `git worktree unlock <path>` once you confirm nothing works in that worktree, or quit Cursor.
- `grok-agents`, the IDE's background daemon: run the `Cursor` entry's unlock under the same conditions, or wait for the daemon to exit. Quitting Cursor leads to that exit only when no other client is attached.
- `cursor-agent`, a worker: its lock outlives Cursor's quit, so end that worker, or run the same unlock.
- `agent`, a CLI process: a Cursor CLI conversation holds the lock while its session runs. End that session, after which the lock reads dead, or work in another worktree.
- Any other name, `claude` among them: a live Claude Code session may hold the worktree. Confirm what the process is, then wait for it to finish, or work in another worktree.

The session the text names can belong to an open ancestor of the denied call, so do not unlock under a working agent.

### A host walk that found no host

The sessionStart report says `Host walk: not-found.`, `status` flags it, a `pin-no-host` outcome in the log marks a Shell call whose pin wrote no host process id, and a gated write into a linked worktree is denied with "could not resolve this session's own process identity". The adapter then has no anchor for this conversation.

Ask the agent to run `sleep 599` as a Shell command. This is an exception to the rule that an agent runs no command from this section. While the command runs, list the processes with `ps -A -o pid,ppid,command`, find the `sleep 599` row and follow its parent ids to find the Cursor main process, the IDE's background daemon or the CLI's launcher, then read its name with `ps -o comm= -p <pid>`. The adapter matches `Cursor` for the main process, `grok-agents` for the daemon and `agent` or `cursor-agent` for the CLI.

Until the name is matched, run `uninstall` or make the denied operation from your own terminal, and report the name and Cursor's version.

### `marker.sh` says `SESSION_ID empty` in a Cursor or CLI conversation

Identity did not resolve for that Shell call. The text's pointer to the `capture-session-id.sh` SessionStart hook does not apply under Cursor. The agent stops and reports the text in chat. The causes:

- `marker.sh`'s own walk found no host, which the host-walk entry above covers.
- The pin did not rewrite the Shell call, so it exports no session id. For that case see the entry headed "A pin-check deny on every Shell call" below.
- A Cursor user on the Claude Code import with no adapter installed: the import's copy of the session hook declines the untranslated Cursor payload, and nothing exports a session id. The way out is to install the adapter, or to run the gated operation from a terminal.

### A marker write that the sandbox denies

Under Auto-Review (with Sandbox), an agent's `marker.sh` write fails where the sandbox grant is not in force ("Where the state lives"), so a marker-gated gate keeps denying. The causes:

- `~/.cursor/sandbox.json` does not list the grant's directories. Re-run `install` with the same `--config-dir`, which adds the missing directories.
- A workspace `.cursor/sandbox.json` exists, which wins over the adapter's file (see Self-protection's residuals).
- The sandbox stops the write although the grant lists the directory. That stays inferred and unexercised.

Switch to Allowlist with the sandbox off, or make the denied operation from your own terminal.

### A hook's own deny names its bash floor or a missing jq, or an exit-nonzero deny with status 126 or 127

Outcome: `exit-nonzero`.

The hooks need bash 5.2 or later and `jq` on the `PATH` `install` recorded. Run `check`, fix the tool and re-run `install`. When `check` finds no tool fault, the hook returned that status itself: report the hook's name and status.

### A deny that names a size cap or the deadline

Outcomes: `payload-over-cap`, `hook-output-cap` and `timeout`.

These are limits by design, listed under Limitations. A retry on the same input repeats the deny. Make that Write or commit from your own terminal. A `timeout` whose text says Cursor held its payload stream open is not one of them: see "A deny whose outcome no entry above names".

### A credential-read deny on a file that holds no credential

Outcome: `deny`, with the text "the file this call reads holds a credential-shaped value".

Two sources can make a credential-shaped match: the built-in credential shapes, and the optional `credential-value-patterns.md` in the routed config dir, or in `~/.claude` when the routed dir has none. A file that holds a documented sample key or a test fixture is denied the same way. The way out is to inspect the file in your own terminal or edit it yourself. Edit or remove a pattern line that is too broad, then retry the read.

### A start-failed deny

Outcome: `start-failed`.

The shim could not start the hook.

- Transient causes, for which the deny invites one retry: `EAGAIN`, `EMFILE`, `ENFILE`, `ENOMEM`.
- For any other cause, `ENOENT` and `EACCES` among them, run `check`. It re-tests the recorded wrapper's path and prints it with the cause. Restore the tool at that path or re-run `install`.
- A cause of `status:125` is the wrapper failing on its own. A one-off 125 with a passing `check` is probably the wrapper's own fork failing, so retry once before `uninstall`.

### An unenterable-directory deny

Outcome: `unenterable-dir`.

A workspace root was removed, renamed or made unsearchable while the conversation stayed open, and every fail-closed call that resolves to it denies, with text naming the directory. Restore the folder or its permissions, or start a new conversation on a folder that exists.

### A pin-check deny on every Shell call

Outcome: `pin-check`.

Run `uninstall` and report the Cursor version.

### A directory-input refusal on every Shell call

Outcomes: `dir-input-refused` and `no-absolute-dir`.

For `dir-input-refused`, calls whose agent set no directory are refused too. Run `uninstall` and report the finding.

For `no-absolute-dir`, the first workspace root is not an absolute path, or there is no workspace root and `HOME` is unset or not absolute. Open a local folder as the workspace root. Run `uninstall` only if the deny persists in a plain local window.

### A permissions-deny fault on every Shell call

Outcome: `deny` on the `permissions-deny` entry, with the text "could not check this call against the permissions in ~/.claude/settings.json".

`~/.claude/settings.json` is the file `render-settings.sh` writes, and the gate reads it on every Shell call. The causes are a file that is absent, unreadable, empty, whitespace-only or not valid JSON, a file that holds more than one JSON value, a top-level value that is not an object, a `permissions` that is not an object, a `deny` or `ask` that is not a list of strings, or a `$HOME` that is unset or empty.

The way out, in a terminal that is already open, because a new shell renders `settings.json`:

1. Run `jq -e -s 'length == 1 and (.[0] | type == "object" and ((.permissions // {}) | type == "object" and all((.deny // []), (.ask // []); type == "array" and all(type == "string"))))' ~/.claude/settings.json`. It exits non-zero on every file the gate faults on.
2. Copy out any key you want to keep. The render carries nothing forward from a file it cannot read as one JSON object.
3. Run `./install.sh` from the checkout, which renders the file again. If it stops, fix the error it names and run it again. Then run the command in step 1 until it exits 0.

- `jq empty` alone passes an empty file and a wrong-shaped `permissions`, so it does not settle the fault.
- When the command exits 0 and the fault persists, report the Cursor version.
- `check` also names a `~/.claude/settings.json` that is missing or that it cannot read as a JSON object.
- No adapter `install` or relaunch is needed, because the gate reads the file on each call.

### A missing-required-key deny on every call of one tool class

Outcome: `missing-key`.

Cursor's payload lacks a key the field table marks `doc-only`. Report the tool class and the key from the deny text.

### An unclassified-tool deny

Outcome: `unknown-tool`.

Cursor sent a tool name that neither the recorded tool map nor a `parity-exceptions.json` `cursor-tool` entry lists. Classify the name in the stowed checkout:

- A name added to `parity-exceptions.json` as a `cursor-tool` entry with reason `unsupported` or `declined` attaches no gate. The shim reads that file on each call, so the deny lifts live.
- A name added to `tool-map.json`, or a remapped one, takes effect only after `install`, which records the map.

### A stale-install deny

Outcome: `stale-install`.

A pull changed the contract version, or a subagent's call met an install that recorded no allowlist table. Quit Cursor, re-run `install` and relaunch.

### An unattributed-subagent deny

Outcome: `unattributed`.

A subagent's call found no entry in its parent conversation's active set, so the adapter does not know the subagent's type. Only Read and Grep pass, and the deny tells the agent to retry once and then stop and tell you in chat.

When the retry is denied too, let the subagent end and dispatch it again, which sends a new subagentStart. Otherwise make the operation from your own terminal, or run `uninstall`. When the deny recurs on every dispatch because Cursor never sends the start, sends it late or sends it malformed, run `uninstall` and report the Cursor version. When `status` or `check` flags a subagentStart as `publish-failed`, fix the cause its flag names, then dispatch the subagent again.

### A stale active-set entry

Outcome: `active-set-unreadable`.

A subagent's call is checked as each subagent type in its parent conversation's active set. A deny from such a check names a type. A timeout deny that names a run count and an entry count points here too. Wait for the conversation's running subagents to finish and re-dispatch the work, with fewer distinct subagent types at once if the deny recurs. Only when no subagent of that conversation is running does the deny mean a stale entry.

The way out of a stale entry is a new conversation, whose set is empty, not a resumed one. Running `check` after you quit Cursor and any `grok-agents` daemon has exited also clears it, unless `check` reports that it kept an entry.

A deny from one of the four hooks that run once per type, or a deny of an Agent or Task call from `gate-agent-tools.sh`, names a type. Tell the causes apart by whether the named type is the denied subagent's own, and by whether the deny carries the running-sibling sentence, the one that begins "Another possible cause is a subagent of that type running beside the calling subagent":

- The named type is the denied subagent's own. The bar is working as it does under Claude Code, and neither a retry nor a re-dispatch clears it. The way out is to dispatch the work to a type the bar does not cover, or to do it in the main agent.
- Another type, with the running-sibling sentence: a subagent of that type runs beside the denied one. If its task cannot finish without the call, the subagent retries once and then returns to its dispatcher naming that type. The dispatcher or you dispatch the work again once that subagent has finished.
- Another type, with no running-sibling sentence: the denied subagent's own entry is missing, from a late subagentStart or a continuation after its subagentStop, and its call is checked as the one running type. A re-dispatch once the named subagent has finished clears either cause.
- No subagent of the named type runs: the entry is stale.

An `active-set-unreadable` deny means an entry file of the conversation's set does not parse, or cannot be read. Only Read and Grep pass for every subagent of that conversation. The way out is a new conversation, or, once Cursor and every Cursor CLI process have quit, removing the directory of the set that `check`'s finding names, because `check` keeps such a set.

### A deny whose outcome no entry above names

Outcomes: `payload-malformed`, `session-id-grammar`, `unknown-event`, `stdin-read`, `signal`, `non-json`, `unknown-field` and `tool-table-gap`. A `timeout` whose text says Cursor held its payload stream open belongs here too.

Each is the shim or a hook meeting input it does not translate, or a hook killed by a signal. A retry on the same input repeats the deny.

For `payload-malformed`, `stdin-read` and the held-stream `timeout`, run `check` first. When it reports that an entry differs from what `generate` emits now, quit Cursor, re-run `install` and relaunch. An entry whose guard is not one `{ ...; }` group does not receive a payload sent as a here-document.

Otherwise, report the outcome name from the deny text and what `status` shows for it. For `payload-malformed`, next run check 10 under "Cursor-update regression checklist". Make the call from your own terminal or, unless check 10 failed, run `uninstall`.

### A deny in a Cursor CLI session beside the installed adapter

A CLI session meets the adapter's gates as an IDE conversation does (see "Cursor CLI beside the adapter"), and the way out depends on the deny's class. Each way out that needs the CLI to run a skill is pending an unrecorded probe.

- A completion gate's deny for a missing review, from `require-code-review`, `require-plan-review` or `require-ready-for-review`, has three routes. After the first or second, the CLI retries the gated operation.
  1. Run the review skill in that CLI conversation.
  2. Where the CLI cannot run the skill, end the CLI session, then run the same review in an IDE conversation on the same tree and state. If the CLI's lock still denies a write there, follow Recovery's live-holder entry.
  3. While the CLI session is open, make the gated operation from your own terminal.
- An active-bypass gate's deny, from `require-respond-pr` or `require-memory-skill`: take the route the deny names. When that is the skill, run it in that CLI conversation. Where the CLI cannot run it, make the gated operation from your own terminal, where no hook runs, or have an IDE conversation make it under its own bypass.
- In no case write a marker for the CLI conversation's session id from anywhere else.
- A deny no IDE call would get, such as `pin-check` or `dir-input-refused` on every CLI call: run `uninstall` and report the finding.

## Limitations

- **Locale:** under a C locale, a hook the adapter runs may see a UTF-8 `LC_CTYPE` that the import's copy of it does not. The sessionStart report says whether Cursor's hook environment carries `LANG` or an `LC_` variable, which tells you whether the case applies.
- **The sessionStart report:** it stands in for `check-hook-dependencies`'s registration, which the adapter declines. It runs once per new conversation, not on resume. It reaches you only if the agent repeats it, and a native sessionStart value reached the agent in 2 of 3 observed attempts. A launch-guard fault or a timeout loses the whole report. So run `check` in a terminal too:
  - `check` judges only the `hooks`, `permissions.deny` and `permissions.ask` of `settings.json`, and the report does not judge that file.
  - `check` does not print the report's host-walk and Cursor-version lines.
  - Both probe from `~/.cursor/` or `$HOME`, not the workspace, so a version manager that picks `python3` or shfmt by directory can pass them and give a hook another build.
- **By-design denies:** a payload past 8 MiB, or a hook output stream past 1 MiB.
- **A payload in the command text:** the Cursor IDE's observed here-document host passes the command, payload included, to `bash -c` as one argument. Neither limit below was run on the IDE.
  - Linux caps one argument at 131,072 bytes (`MAX_ARG_STRLEN`, execve(2)), and macOS caps arguments and environment together at 1,048,576 bytes (`getconf ARG_MAX`). Both are below the shim's 8 MiB cap.
  - Past the limit no shell starts, so the shim logs nothing. A fail-closed entry's call is denied, and an informational entry, such as MCP redaction or attribution, is skipped silently (read from code, not run).
- **The payload on the shell's command line:** the whole payload, including file content that `credential-read` is about to refuse, is visible to process listings while the hook runs, and exec auditing can record it for longer. Other local users can see it on macOS, and on Linux unless `/proc` is mounted with `hidepid`. Claude Code passes it on stdin.
- **A here-document the shell cannot set up:** the shell can then skip the whole `{ ...; }` group, as macOS's `/bin/sh`, `/bin/bash` and `/bin/zsh` each did with a stand-in group whose redirect failed. The shim then does not run, and neither a deny document nor `{}` is printed.
  - A fail-closed entry then relies on `failClosed`, which denies its call (read from code, not run; see Recovery's "A deny with none of the adapter's text"). The adapter plan records observed `failClosed` blocks for exits 126 and 127, a timeout and empty output.
  - An informational entry's call proceeds with no log line.
- **The deadline:** a gate that passes its entry's deadline, 10 s by default, is denied with the timeout outcome, and a retry on the same input repeats the deny. Claude Code's default hook timeout is 600 s (`docs/hooks.md` § "Gate deadlock recovery"). Cases include:
  - `require-diff-size-prompt`, whose state read can take up to about 102 s (the `_lib_diff_size_gate_state` comment in `claude/.claude/hooks/_lib.sh`). The way out is your own terminal.
  - `deny-private-project-refs`, in an install whose entry still has the 10 s deadline, on a command of tens of KB that chains `git commit`, `gh pr`, `gh issue` and a mutating `gh api`. Re-run `install` and relaunch, which sets 60 s, though that Cursor honors an entry that long is unverified. Until then, run each gated command in its own Bash call.
  - `deny-pii-in-commits` and `deny-escaped-backticks-in-pr-body` may pass the deadline on a large command, though neither was timed on one. The way out is your own terminal.
  - The informational `announce-resume-command` can lose its announcement. The written file's own §7/§7.5 `resume-context` command still applies.
- **Faults that leave no log line:** a missing or unparseable shim, an unusable python3, a signal death or an unwritable state dir. `check` is the first step for those.
- **The hook run:** a child the hook leaves behind gets no signal, and an outside SIGKILL or a lasting stop of the `timeout` wrapper leaves the hook unbounded.
- **Your own hooks:** a hook you add after install shows in reports only as a per-event count of non-owned entries. Note the count in `status` after adding one, because a planted entry under the same event differs from yours only by that count.
- **Marker-gated gates:** three residuals:
  - A direct `marker.sh write` releases a completion gate with no review in a mode that gives no prompt: `agent -p --force`, the IDE's Run Everything (Unsandboxed) and, once the sandbox grant is written, Auto-Review (with Sandbox). No adapter entry denies it. For the main agent that matches Claude Code in a mode with no prompt. Under Auto-Review (with Sandbox), any Shell call is expected to be able to write the granted directories with no prompt, where a Claude Code mode that prompts would prompt for a command `permissions.allow` does not hold. That is unobserved. An IDE subagent meets the marker bars Claude Code sets for its type while its own entry is in the set ("Subagent attribution"), which is pending an unrecorded probe. A CLI subagent stays outside them, and in a CLI launched `--sandbox enabled` the grant removes the one barrier it met.
  - Under Auto-Review (with Sandbox), a `marker.sh` write fails where the grant is not in force ("A marker write that the sandbox denies" under Recovery).
    - The run file of `ready-for-review-run.py` needs the same grant, and no one has run the script inside Cursor. To check it, after a fresh `install`, run `start`, `report preconditions passed` and `next` under Auto-Review (with Sandbox) in a clean scratch repository that has a commit. No call should prompt, and the last should print `STATE: verify`.
  - Under Auto-Review (with Sandbox), a Shell call cannot signal a `Cursor` main-process host (on the one IDE version and platform observed, `os.kill(pid, 0)` raised EPERM), and a `grok-agents` host is unmeasured. `marker.sh status` therefore probes with `marker-clear-stale.py --pid-alive` before it removes an active-bypass file, and the gates do not. The probe has not been run inside the sandbox. The consequences, none exercised under the sandbox:
    - A gate, or `status` where the probe cannot run or prints `dead` for a live process, can remove the conversation's own live marker. For a plan-review marker, `require-routing-read.sh` then stops enforcing until the next `activate`.
    - Where a gate's `rm` fails, the memory-skill, respond-pr and ready-for-review gates repeat their expired-marker note.
    - The `activate ready-for-review` refusal checks liveness inside the agent's Shell call, so it can report a lapse that never happened, and it can remove the live marker.
- **Cursor CLI beside the adapter:** these residuals follow from the rule in "Cursor CLI beside the adapter".
  - A CLI run that a Claude Code session starts takes that session's identity, markers and locks. Its calls carry no `agent_id`, so one that a Claude Code subagent starts sits outside the agent-keyed bars.
  - Any process named exactly `agent` or `cursor-agent` can become the host.
  - A `cursor-agent` worker that outlives the app anchors a hook it runs on itself, and a lock it holds outlives the quit. Whether such a worker runs hooks is pending an unrecorded probe.
  - A lock holder's liveness is a bare `kill -0`, so a reused process id can cause a rare deny that clears once the id is free.
  - With the import's copies of the hooks on, an adapter entry denied the first Write once in each of three observed `agent -p` runs, two of them as a worktree lock "already clear again". If the deny's text says to retry, retry the Write. The cause is not established.
  - Entries on `beforeSubmitPrompt`, `subagentStart` or `subagentStop` got no event under `agent -p` when observed.
  - A hook `ask` on a Shell call is not enforced under `agent -p --force` (observed once), and is not shown to be enforced under the IDE's Run Everything. Whether a hook deny holds under either is unobserved.
  - A CLI subagent's Write and Shell calls carry no `parent_agent_id` and fire no `subagentStart`, so the adapter treats them as the main agent's (observed on one CLI version, under `agent -p` and interactively). It has its own conversation id, so it and its parent cannot both write in one worktree. What is left unbarred for it, all of which Claude Code bars for a subagent of the matching type:
    - The tool limits and the reviewer tree-mutation deny.
    - A plan-writer's Write, Edit or MultiEdit anywhere the other write gates allow, code that later runs included.
    - Releasing a marker-gated gate by `marker.sh write` or `activate`, by a direct Write or Edit under `*-markers/*` or `.*-active.d/*`, or by a Bash redirect or write utility there. Such a path names any session id, and a completion marker opens its gate for identical state in every session that reads that config dir, Claude Code sessions included.
    - `review-ledger.sh append`, `--engineer-quote` included, and a direct write under `review-narrative-ledger/`, which can change any repo's rows and publish words the engineer never said under their name.
    - The bare `diff-size-ack.sh`, which latches the diff-size gate for the branch. The ask-in-chat deny of `permissions-deny` still meets it, except possibly under `agent -p --force`.
  - The `Bash` ask entries of `settings.json` reach Cursor as that ask-in-chat deny, and the gap spellings under "Settings permissions" pass it. A `config-set.sh <key> false` that still runs switches off an enforcement gate for every session that uses that config dir, Claude Code sessions included, and persists after the run.
    - To restore it, run `CLAUDE_CONFIG_DIR=<dir> ~/.claude/scripts/config-set.sh <key> true`, where `<dir>` is the config dir the setter's notice names.
    - Without the prefix it acts on your shell's own config dir.
    - Without the notice, look for the `<key>` row `config-set.sh` wrote in `claude-config.toml` in the routed config dir and in `$HOME/.claude` or the CLI's `CLAUDE_CONFIG_DIR`.
  - The CLI's sandbox was shown to engage only when launched `--sandbox enabled` without `--force`, not after an in-session switch.
  - The CLI's `-p` runs ran the import's copies of `~/.claude/settings.json`'s hooks, on the one version observed. The CLI's file-tool target forms, which the main-checkout deny's repo resolution rests on, are pending an unrecorded probe. On Linux the process names of the CLI (possibly `node`), the IDE and its daemon are unrecorded or untested, so a host may fail to resolve.
- **Subagent attribution:** these follow from "Subagent attribution".
  - A restricted IDE subagent's own entry can be missing:
    - its subagentStart was late or malformed;
    - its subagentStart entry's shim never ran;
    - its entry failed to publish;
    - `check` removed it after its host exited;
    - the call continues it after its subagentStop.

    Beside a sibling it then takes the sibling types' verdicts, so a permissive sibling such as `general-purpose` lifts its type's limits and bars, marker release included. Only the bars keyed on any `agent_id` still hold: the `--engineer-quote` append and the direct write under `review-narrative-ledger/`.
  - With no sibling entry, such a subagent gets only Read and Grep. So does every subagent of a conversation whose set holds an unreadable entry.
  - A running sibling widens a restricted IDE subagent's tools: it may use any tool outside the Agent class that a sibling's type permits, and all of them beside a sibling with no `tools:` line or an unknown type.
  - A running sibling also restricts it: it meets the agent-keyed bars of every type under its parent, and its Task call is denied while a sibling without Agent runs. The way out is in "A stale active-set entry" under Recovery. A deny from `gate-agent-tools.sh` of a tool outside the Agent class that the subagent's own type permits passes on a retry once a late start has published, though its text does not say to retry.
  - A stale entry widens and restricts later subagents under the same parent the same way, until `check` removes it after its host exits, or for the parent's life where it names no host. A reused host process id keeps it too, and the way out is a new conversation. If a subagentStop does not remove its entry, every finished subagent's entry stays this way. The tools it lends raise no deny or finding. `status`'s entry count and `check`'s kept-entry note show the entry.
  - The entries are plain files that no adapter entry guards from Cursor's Shell tool.
  - `install.json` is unguarded the same way, and the shim reads it on every call. Besides the allowlist table it holds `tool_map`, which can make registrations skip, and `tool_paths`, which names the wrapper every hook launches through. `check`, `status` and the sessionStart report show a changed table or map as drift. A changed tool path other than python3's shows as no drift.
  - `plan-architect`'s Shell calls, and those its type lends a `Bash`-less sibling, meet `deny-reviewer-tree-mutation`'s `Bash` checks. A Delete reaches the hooks as `rm -- <path>`, which that gate does not inspect (see the Known gaps in `deny-plan-writer-off-plan-writes.sh`'s header).
  - The adapter checks a subagent by its type name and reads no agent file in a workspace. A repo's or Cursor built-in agent whose name equals one in `claude/.claude/agents/`, or `Plan`, meets that agent's limits. A repo agent with any other name meets no tool limit.
  - The tool limits and agent-keyed bars rest on subagentStart carrying the name of the agent Cursor ran, which is pending an unrecorded probe. Cursor sent `explore` for `Explore`, so letter case is ignored for them.
  - The Task call's `subagent_type` and the subagentStart `agent_type` reach their hooks as sent, so a reviewer persona dispatched under a case variant counts no review round and meets no consult gate, though its subagent's calls meet the persona's bars.
  - An agent whose `tools:` line lists Edit and not Write can create a file, and one that lists Write and not Edit, as each `staff-*` agent's does, can edit one, because `gate-agent-tools.sh` treats Write, Edit and MultiEdit as one tool. Other gates still confine `plan-architect` and the review-only agents.
  - A plan Cursor's Plan mode writes is not a plan-review gated file.
- **An active-bypass marker whose host has ended:** Cursor can replace the `grok-agents` daemon while the conversation stays open, or the host can exit before you resume the conversation. Whether a Cursor resume keeps the session id is untested, and the sources conflict on whether a Claude Code resume does.
  - With no resume, or a Cursor resume that keeps the id, the next gate check evicts the marker. For a plan-review marker, `require-routing-read.sh` then stops enforcing until the next `activate`.
  - In the same case, if a same-user process holds the old process id, the bypass instead stays live for as long as gate checks come less than 60 minutes apart.
  - If a Cursor resume keeps the id and a Claude Code resume does not, a bypass kept live this way makes Cursor looser than Claude Code for each gate that grants one.
  - After a Cursor resume that takes a new id, Cursor never reads the leftover marker, with the same loss of routing enforcement.
  - After a Claude Code resume that keeps the id, inside the marker's 60-minute idle window, the marker stays and routing enforcement continues.
- **`sessions/` registrations:** no Cursor process registers there, because the session hooks decline an untranslated Cursor payload, with or without the adapter. Without the adapter, `marker.sh` in an agent Shell call has no identity. Whether a repo's `env` setting of `CLAUDECODE` can defeat the decline is unobserved. Nothing prunes `sessions/`, so an entry from an earlier checkout stays until its process exits.
- **`nudge-handoff-near-context-cap.sh --check`:** it reads `sessions/<pid>` through a walk of its own and finds no entry for a Cursor or CLI process, so under the adapter it prints `cannot-resolve`. That is a gap, not a deny.
- **Credential redaction:** `redact-credential-values.sh` redacts no tool output under Cursor, which accepts a replacement for `MCP:` tools only, and the hook's matcher selects none. The adapter's own redaction has the limits in the next entries.
- **The credential scripts' postToolUse arms are informational:** a call whose output passed without the gate's verdict leaves MCP output unredacted, or Shell or Grep output with no detection context. The arms' bounds and log gaps:
  - A `tool_output` that is not a JSON object gets no replacement.
  - A replacement past the 1 MiB hook-output cap is dropped, so a larger MCP output passes unredacted.
  - Cases where a credential shape can reach the agent and leave no fault line in the shim's log:
    - An informational entry whose shim never runs, because of the argument limit or a failed here-document ("A payload in the command text" and "A here-document the shell cannot set up").
    - An install-record fault passes the output and writes no log line.
    - An MCP replacement Cursor does not apply, which the shim logs as `context`. Whether Cursor applies the MCP replacement shape is not yet observed.
    - A credential shape used as a JSON object key in an MCP result, which the shared redaction function leaves, as it does under Claude Code.
- **The Grep arm of `credential-grep`:**
  - Its reach: a glob that matches a credential name without spelling it, such as `*nv`, passes. So does a search that reaches a credential file only by recursing from a directory the arm's rule does not name, such as a project root that holds `.env`. Whether Cursor's Grep searches hidden and ignored files is not yet observed.
  - Its over-reach:
    - A Grep that names no path denies in a window with no folder, or whose root is `$HOME`, an ancestor of it or `$HOME/.config`, so open a project folder or name a path.
    - The store-directory deny also stops a search of a repository directory named `.aws`, `.docker` or `.kube`, which you run in a terminal instead.
    - A relative `path` is judged against every root, so it denies when it reaches the home, an ancestor of it or `$HOME/.config` from any root. Name an absolute path then.
  - Its verdict is as the path resolves when the hook runs, not when Cursor's search runs, so a link created or repointed between the two is not judged again. This claims neither that Cursor runs two calls at once nor that its Grep follows a link.
- **The Shell arm of `credential-shell`:**
  - Its reach: each of these shapes passes, with only the detection arm's context after the call:
    - A wrapper that `_lib_fragment_command_word` in `claude/.claude/hooks/_lib.sh` does not list, such as `bash -c` or `eval`.
    - A lone `&` or a compound keyword in front of the tool.
    - Shell indirection by variable.
    - A listed wrapper's option that takes a separate value, such as `sudo -u`, `nice -n` or `env -u`.
    - An environment-printing command other than `env` that names no variable, such as `printenv`, `export -p`, `declare -x` or a bare `set`.
    - A credential-printing command outside the arm's list.
    - The keychain spellings `find-generic-password -g` and `-ga` and `dump-keychain -d`.
    - The command-substitution shapes `echo $(gh auth token) x`, `echo "$(gh auth token) x"` and `echo $(env) y`.
    - A backslash-newline line continuation inside a trigger, such as `gh auth \` then `token` on the next line.
    - A command whose command word, after any wrapper, is a redirection or absent, and whose `env` follows a `gh`, `git` or `security` word or a path ending in one, such as `2>&1 git submodule foreach env` and `uv run --project=/srv/git env`.
  - Its over-reach: the Shell arm also denies these shapes, even when the command prints no credential. A task that needs one variable asks the engineer in chat.
    - A command that holds `env` with no argument, such as `env | grep PATH`, `uv run env` and `command -v env`.
    - A command whose command word, after any wrapper, is a redirection and which holds `env`, `gh auth token`, `git credential fill` or a keychain `-w` read, such as `env 2>&1 ls` and a commit-body line `> note: set the env var`.
    - A `gh` command holding the words `auth` and `token` anywhere, or a `git` command holding `credential` and `fill`, quoted text included, such as `gh pr create --title "Fix auth token refresh"` and `git commit -m "note on git credential fill"`.
- **The credential arms' case folds** ignore ASCII letter case only:
  - A `/System/Volumes/Data` spelling of the home, of an ancestor of it or of its `.config` passes the Grep arm's `$HOME` check. So does a non-ASCII case or normalization variant of the home's path where the hook resolves paths with GNU coreutils' `realpath -m` or `grealpath -m`, which keep the spelling as given. A Mac reaches them when a directory on the hook's `PATH` holds either.
  - A non-ASCII case variant of a tool name, such as `ſecurity` with U+017F, passes the Shell arm on a volume that resolves the spelling.
  - A non-ASCII case variant of a credential store's directory or file name, such as `.awſ` with U+017F, passes the Grep arm's store-directory test on a volume that resolves the spelling and where `realpath` keeps it as given. A variant that names a file, such as `.awſ/credentials`, passes the path regex only where the host's `grep -i` does not fold the character. Claude Code's Read gate, `deny-credential-file-reads.sh`, which the adapter also runs on Cursor's Read, shares the regex.
- **The size bound:** a large enough read or command can take a deny in place of a fail-closed gate's verdict. No size is named, because no run checks it.
- **Protections that do not run:** whatever `parity-exceptions.json` lists as `pending-phase`, `unsupported` or `declined` is not carried. The `cursor-adapter/` entry in `docs/scripts.md` names the shim's own limits.
- **What the reports cannot see:** `status` cannot tell a Cursor that stopped loading `hooks.json` from one you did not use, and removing `hooks.json` or the sessionStart entry silences the sessionStart check.
