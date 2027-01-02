# Cursor adapter

The adapter runs this repo's unchanged hooks under Cursor's local IDE. It installs user-level entries into `~/.cursor/hooks.json`, and each entry but the sessionStart check runs `hook-shim.py`, which translates Cursor's payload into the shape the hook expects and the hook's answer back into Cursor's. No file lands in a repo you open in Cursor.

The adapter lives in `claude/.claude/scripts/cursor-adapter/` and reaches `~/.claude/scripts/cursor-adapter/` through the stow link `./install.sh` makes. Generated commands name that stable path, never a checkout or a worktree.

The marker-gated gates (see `docs/hooks.md`, which describes each gate's marker release in that gate's own entry) release on a marker file. Under Cursor, the review skill run in a conversation writes that marker through `marker.sh`, where the conversation's mode lets a Shell call write the routed config dir ("Where the state lives" names the modes). Where it cannot, the gates can deny operations, and your own terminal or `uninstall` is the way out (Recovery's marker-gated entry).

## Commands

Every command is `python3 ~/.claude/scripts/cursor-adapter/cursor-adapter.py SUBCOMMAND`, run from a terminal, with the python3 you want recorded first on `PATH`. The file is not executable and not on `PATH`, so a bare `cursor-adapter.py` does not run. The commands below name the subcommand only.

- `install --config-dir DIR [--acceptance-only]` records the tools it found and writes the entries. It also writes the sandbox grant (see "Where the state lives"). For example, `install --config-dir "$HOME/.claude"` routes every hook to the config dir Claude Code itself uses.
  - `--acceptance-only` is for the attended acceptance run, which observes how the entries behave under Cursor. It records `acceptance_only` in the install record, and `install`, `check`, `status` and the sessionStart report then print a warning that the marker-gated gates can deny and that `uninstall` backs out. An install made without the flag carries no such key, so re-running `install` without it clears the warning.
  - `DIR` is the config dir Cursor's hooks route to: each hook runs with `CLAUDE_CONFIG_DIR` set to it. It must be an absolute path of letters, digits and `. _ / + @ = -` with no `..` or empty component, a real directory you own that is not writable by group or others, and outside any git work tree.
  - Every generated path lies under the bare `$HOME/.claude`, whatever `DIR` is, so the checkout must be stowed there. `./install.sh` does that.
  - It refuses with nothing written in cases such as these:
    - A prerequisite fails. "Prerequisites" below says what each needs.
    - The shim's self-check fails.
    - It does not run as the stowed adapter. The refusal names both paths and the stowed command to run with the same arguments.
    - `~/.cursor/hooks.json` does not parse, cannot be read, is not a JSON object, or has a `hooks` member that is not an object of event arrays.
    - Its top-level `version` is not 1 or is absent. The refusal names the version found, and the fix is to set `version` to 1 by hand.
    - An install already routes another config dir. The refusal says to run `uninstall` first.
    - `~/.cursor/sandbox.json` cannot be read, does not parse, is not an object whose `additionalReadwritePaths` is a list of strings, or is a symlink, owned by someone else or writable by group or others.
    - A grant directory in the routed config dir is a symlink or exists as something other than a directory.
  - Run `uninstall` before you re-link `hooks.json`. After `install`, the adapter's entries live only in the real file, so re-stowing or `stow --adopt` drops them or commits `$HOME` paths into the dotfiles repo. `install` also refuses when `~/.cursor`, `~/.cursor/cursor-adapter`, `~/.cursor/hooks.json` or the state directory is a symlink, is owned by someone else, or is writable by group or others. `uninstall` refuses for the first three, and leaves an unsafe state directory in place and says so. A `hooks.json` that a dotfiles manager links in therefore has to be the real file during both.
  - It merges into your own `~/.cursor/hooks.json`: every entry that is not the adapter's stays where it is. Before it replaces or removes anything, it prints each foreign entry, each duplicated or differing adapter entry, and each non-owned entry the saved pre-install file does not hold, each line starting with what the step does to it. The first install replaces nothing, so it prints no non-owned entry.
    - An adapter entry that differs only in its `{ ...; }` group, its python3 path or its contract version is not printed: `install` replaces it, and `uninstall` removes it. `check` and `status` do compare all three.
  - It saves your original `hooks.json` bytes to `~/.cursor/cursor-adapter/hooks.json.pre-install` before the first change.
  - It does not test `~/.claude/settings.json` or `DIR/settings.json` against `settings.base.json`, so `check` can report one after a clean `install`.
    - For `~/.claude/settings.json`, run `./install.sh` from the checkout.
    - For a `DIR` that is another directory, run `render-settings.sh` with `CLAUDE_CONFIG_DIR` set to it, because `./install.sh` renders only the bare `~/.claude`.
    - That `render-settings.sh` run exits 1 unless `DIR/settings.base.json` exists, as it does in a stowed profile.
  - Its exit status is 0 on success, 1 for a refusal that wrote nothing, and 3 for a failure after the first write. A status 3 message names the step the command last finished, or says it stopped before its first step finished. The next `uninstall` completes or removes what was written.
    - An unexpected error ends with status 1 and one line naming the command, the exception class and the innermost frame (file, line and function), never the exception's message. For `install` and `uninstall` the line adds that nothing was written, because every failure after their first write is status 3. A failed write to stdout after the command's last write also ends with status 1, an accepted limit.
    - A usage error from argument parsing, such as a missing `--config-dir` or an unknown subcommand, ends with status 2.
    - An interrupt (Ctrl-C) after the first write ends with Python's own status and its traceback, and the files written so far stay. Re-run `uninstall`, or `install`, to complete it.
    - The steps of `install` are `after-pre-image`, `after-sandbox-records`, `after-install-record`, `after-generated-files`, `after-hooks-json`, `after-sandbox-file` and `after-manifest`.
    - The steps of `uninstall` are `after-sandbox`, `after-entries`, `after-generated-files`, `after-state` and `after-record`.
    - A `hooks.json` that changed while `install` ran ends with status 3 too, because the record and the saved pre-install file are already written when `install` finds the change.
  - To find the config dir an install used, read `routed_config_dir` in `~/.cursor/cursor-adapter/install.json`, or reuse the `install` command you ran. Every fix that says to re-run `install` needs the same `--config-dir`.
  - Run one `install` or `uninstall` at a time. Two at once, or one of each, are unsupported: both sweep the `.adapter-tmp-*` files in `~/.cursor` and in the record directory, so one deletes the other's in-flight temp file and the other's rename fails or its steps interleave. The adapter takes no lock.
  - After each `install` and the relaunch, run check 10 under "Cursor-update regression checklist".
- `uninstall` removes the adapter's entries and restores the saved bytes when nothing else changed.
  - It then removes the runtime state, the install record, the saved pre-install file and the manifest, in that order, and the record directory last. An `uninstall` that stopped after it removed the install record leaves the saved pre-install file and the manifest, and its re-run says the runtime state may already have been removed.
  - With no adapter entry, install record, saved pre-install file or manifest, it prints `Nothing was installed`. A kept foreign entry ends the run naming it instead, never that line.
  - It ends by telling you to relaunch Cursor and to read `~/.cursor/hooks.json`, which then holds no entry that runs the adapter or does not exist. When a kept foreign entry, a kept manifest path or a left state directory remains, it ends by naming what remains instead of saying that. It does not point at `check` or `status`: both need the install record that `uninstall` has just removed, so each prints `No usable install record` and exits 1.
  - It keeps a foreign entry, one that holds an adapter path without being the adapter's own, and says so, because Cursor can still run the adapter through it. Delete that entry from `hooks.json` by hand.
  - A saved pre-install file that is not a JSON object whose `hooks` member is an object of arrays is not used. `uninstall` says so, rewrites `hooks.json` without the adapter's entries and goes on.
  - The shim supplies `uninstall`'s strict JSON parse, its error names and its comparison of the entries it removes with what `generate` emits now. When the shim does not load, `uninstall` falls back to a lenient JSON parse and to class names. When the shim or the comparison fails, it says so if `hooks.json` holds an adapter entry to compare. It goes on either way, so it still runs when the shim is missing or broken.
- `check` re-tests the recorded wrapper, the recorded python3 floor, the python3 and bash floors on the hooks' `PATH`, and that `jq`, `sha256sum` and `shfmt` resolve there. It also runs the shfmt check once python3 and bash pass their floors. It does not re-test `git`, `ps` or `gh`. It runs the shim's self-check under the recorded python3, compares `~/.cursor/hooks.json` with what `generate` emits now, reports a hook script an entry runs that is missing or not executable, and exits nonzero on any finding. It prints each finding as a `finding:` line and `no findings` when there is none. It also reports a `~/.claude/settings.json` or `DIR/settings.json` that is missing, unreadable, has a `hooks` member that differs from `settings.base.json`'s, or lacks one of its `permissions.deny` or `permissions.ask` entries. `install` tests none of these. `check` does not report a `deny` or `ask` entry that only the rendered file holds, and it compares nothing else in that file. It detects a record written from a non-stowed checkout only where the record's content differs from the running checkout's: the allowlist table, `tool-map.json` and `hooks.json`. It removes each active-set entry whose recorded host process has exited, and each set directory left holding no entry, and prints one `note:` line with the counts when it removed any. It also prints a `note:` line for each set that still holds an entry whose host runs (the kept-entry note), for each set a temporary entry file keeps, and one for entries that name no host. A note never changes the exit status. When a kept-entry note appears while no subagent runs, Recovery's "A stale active-set entry" covers it.
- `status` reads the shim's log and its one rotated file, bounded to their last 4 MiB and 50,000 lines each, and reports fire counts per registration, shim faults by class and Python version with a count, and the same comparison. A value in the log outside the log grammar or the known registration labels prints as `other`. When the state directory is a link, it prints one line saying so and reads no log. `status` exits 1 when there is no usable install record or `hook-shim.py` does not load, and exits 0 when it prints findings from a readable log. It flags a Shell-selecting registration label that has no log line while other Shell calls logged. The flag counts the lines `status` read, which can reach back before the last install, so a registration added by a later `install` can be flagged until it fires. `status` prints one line per conversation whose active set holds an entry, with its entry count, and a line for a set it cannot read. From the attribution entries' log lines, `status` and `check` also print `flag:` lines for subagentStarts that published no entry, subagentStarts that carried no `parent_agent_id`, and subagentStops that could not remove an entry, and a count line of stops that removed an entry beside stops that found none. `status` alone prints the count of unattributed-subagent denies beside the count of subagentStarts that added an entry, when either count is nonzero. Each is a flag or a count, never a finding, so none changes `check`'s exit status.
- `generate` prints the `hooks.json` it would emit and writes nothing. `generate --print-entry KEY --shim PATH` prints one registration's entries against a scratch shim.
- `check --hook-env` is the sessionStart entry's command. It prints one JSON document with the report in `additional_context` and exits 0 whatever it finds. The report carries the tamper comparison and the tool findings `check` prints, but not its `settings.json` comparison. It prints them as `note:` and `finding:` lines, and `no findings` when there is none.

`status`, `check` and the sessionStart report share one comparison of `hooks.json` with what `generate` emits now. It names, by registration label, event and position and never by an entry's text:
  - a missing, changed, extra or duplicated adapter entry, with the fix of re-running `install`;
  - an allowlist table that the agent files give and that differs from the recorded one, or the install recorded none, because an agent file was added or its `name` or `tools:` line changed, with the same fix;
  - each foreign entry that holds an adapter path without being the adapter's own, by event and position, with its own fix: delete that entry from `hooks.json` by hand, because `install` and `uninstall` keep it;
  - the count of non-owned entries per event, as a `note:`, because your own hooks are expected there. A hook added after install shows as that count, and a planted entry differs from yours only by it. When no adapter entry remains, each non-owned entry the saved pre-install file does not hold is a finding, by event and position;
  - a top-level `version` other than 1, with the fix of setting it back to 1 by hand, and a count of top-level members that differ from the saved pre-install file, with the fix of `uninstall` followed by `install`, which saves the current members as the new baseline;
  - an install record that the shim itself refuses, such as one with a damaged tool map or no `timeout` or `gtimeout`, because every fail-closed entry then denies with the `install-record` outcome;
  - a `~/.cursor/sandbox.json`, when the install added a grant directory, that is missing, does not parse or has the wrong shape, no longer lists a path the install added or you had, or has keys that differ from the saved pre-install file, each by a count or a fixed text;
  - a `hooks.json` that does not exist, with the fix of re-running `install`.

When `generate` fails, for example on a registration the checkout no longer translates, the comparison says so first and ends that finding with the sentence that restores the checkout. It still reports the checks that need no generated entries: a changed `tool-map.json`, a stale contract version, a record the shim refuses, a changed allowlist table, the top-level members, each foreign or duplicated entry, and the `sandbox.json` comparison.

Quit Cursor and end every Cursor CLI session before `install` and `uninstall`, and relaunch afterwards, because a change to `hooks.json` while Cursor runs is untested. Once Cursor has quit, end any `cursor-agent` worker still running, because such workers have outlived the app. Whether one runs hooks is pending an unrecorded probe (see "Cursor CLI beside the adapter").

After a `git pull`, run `check`: it compares the installed entries with what `generate` emits now and reports a changed `tool-map.json`. A changed registration, generated command or contract version, or an added agent file or a changed `name` or `tools:` line of one, needs a quit, an `install` and a relaunch, which each finding says. An install made with `--acceptance-only` keeps that flag's warning until you re-run `install` without it.

Run `uninstall` before you move the checkout to an older version. A version that does not recognize the `{ ...; }` group reads the installed entries as foreign, so its `install` and `uninstall` keep them.

## What changes in Cursor

- **Every Shell command is rewritten.** The directory pin starts each agent Shell command with two lines, an environment line and then `builtin cd -- '<dir>' || exit 1`, so a gate evaluates the directory the command runs in. The directory is the workspace's first root. Four consequences follow:
  - A `cd` no longer carries over: the next call starts in the pinned directory again. In a multi-root workspace, open as a root each tree the agent works in, and have the agent lead a command with `cd <absolute path> &&` to work under a later root.
  - Cursor's approval prompt, its allowlist matcher and Auto-review read the prefixed text.
  - An entry of your own on `beforeShellExecution` whose matcher is anchored at the start of the command, or whose script tests its first word, stops matching with no error. Such an entry is not supported beside the adapter.
  - A shell's error line numbers count the prefix's two lines.
- **Every Shell call runs under the routed config dir.** The rewrite's first line unsets `CLAUDECODE`, exports the routed `CLAUDE_CONFIG_DIR` and the call's session id, and exports or unsets the host process id the hooks resolved, all ahead of the agent's command. The call therefore runs under the routed `CLAUDE_CONFIG_DIR`, replacing a value the Shell's environment holds, such as a per-project one from direnv. A `claude` the agent starts in that call uses the routed account's context, not the project's. `marker.sh` and the other scripts an agent runs resolve the state the hooks read for the same reason.
- **A worktree lock outlives its conversation.** An IDE conversation's lock names its host process: the `grok-agents` background daemon where the conversation's calls run under one, and otherwise the `Cursor` main process. Other IDE conversations share that process, so the lock reads live until it exits. Closing or archiving the conversation releases nothing. The next conversation's first write in that worktree is denied with text that names the lock's process id, until the host process exits or you run `git worktree unlock <path>` once nothing works in that worktree (Recovery's live-holder entry). A subagent's calls take its direct parent's conversation id as the session id, so a direct subagent shares its parent's markers and lock, and a nested one does not.
  - On Cursor IDE 3.36.4 on macOS, the adapter's hooks were observed to resolve the daemon as an IDE conversation's host.
  - In the code of Cursor IDE 3.36.4, read and not run, the daemon exits 60 seconds after its last client leaves.
  - Cursor can also replace the daemon, on an update, a settings change or a restart, while a conversation stays open. To renew that conversation's lock, run `git worktree unlock <path>` once nothing else works in the worktree, and the conversation's next write locks it with the new process id. Until then the lock keeps the old daemon's process id, however long the conversation keeps working. A conversation reopened after the daemon exited is in the same position, if the app keeps its conversation id, which is untested. All of this bullet is read from code and has not been observed. Because the old process id reads dead:
    - Another conversation can take the worktree with no deny and overwrite the first one's uncommitted work.
    - `cleanup-merged-branches.sh` can unlock and remove that conversation's worktree without asking. Gitignored files that are not archived go with the worktree.
    - `marker.sh clear-stale` can remove that conversation's review-pr files when their `.provenance` file records the old process id, so a review not yet posted has to be run again.
- **The import's copies keep running.** Cursor's Claude Code import runs its own untranslated copies of the hooks beside the adapter's entries, so a hook can fire twice. A deny from either source wins.

## Subagent attribution

Cursor's tool calls carry no agent type, so the adapter keeps an active set per conversation: a subagentStart adds the subagent's id and type to its parent conversation's set, and its subagentStop removes them. That the subagentStart adds them before the subagent's first call is pending an unrecorded probe (the adapter plan's acceptance step 8, observation 8), and so is that the subagentStop removes them (observation 7). A call that carries `parent_agent_id` is a subagent's, and the adapter checks it as each subagent type in its parent's set:

- The allowlist table runs as `gate-agent-tools.sh` once per call.
  - `install` reads the table from the `tools:` line of each file in `claude/.claude/agents/`, so after a pull or an edit changes one, re-run `install`. Until you do, the shim keeps the recorded table and `check` reports the drift, so an agent added since meets no limit and a narrowed `tools:` line keeps its wider list. A rename that changes only an agent name's letter case, in its agent file and its `_lib.sh` roster entry, also drops the agent-keyed bars for that agent until you re-run `install`.
  - An agent with no `tools:` line gets every tool. `install` refuses an agent file whose `name` or `tools` line it cannot read, any `disallowedTools` line, which the table does not apply, and a directory with no agent file.
  - The adapter matches an entry's type to a table name, or to `Plan`, with letter case ignored. A type that matches no name meets no limit, as under Claude Code for a Cursor built-in agent but not for a consuming repo's own agent (Limitations).
  - The call is denied only when every type in the set is denied the tool, Cursor-only tools included, so a call may use any tool one type in the set permits. An Agent or Task call is the exception: it is denied when any type in the set is denied it. That a restricted subagent's MCP, WebFetch and WebSearch calls are denied the same way is pending an unrecorded probe (the adapter plan's acceptance step 8, observation 6).
- `deny-reviewer-tree-mutation`, `deny-plan-writer-off-plan-writes`, `enforce-marker-script-shape` and `require-diff-size-prompt` run once per distinct type in the set, in sorted order, and the first deny decides the call.
- A call whose parent's set is empty passes only Read and Grep (Recovery's "An unattributed-subagent deny").
- A call that carries no `parent_agent_id` is the main agent's and is never checked this way. A Cursor CLI subagent's calls carry none, so none of these limits applies to them (Limitations, "Cursor CLI beside the adapter").

The adapter's own gates carry the tier their header's `# tier-threat-model:` line states, recorded here because the tier table in `docs/hooks.md` covers only the gates under `claude/.claude/hooks/` and `plugins/*/hooks/`:

- `gate-agent-tools.sh`: `cooperative, untrusted-input`. An entry's type and id are payload values a subagentStart carried.
- `gate-self-protection.sh`: `cooperative, untrusted-input`. The target of a Write or Delete is a payload value that fetched or repository content can steer.
- `gate-credential-exposure.sh`: `cooperative, untrusted-input, irreversible`. It reads file content, commands and search targets that fetched or repository content can steer, and a bypass puts a secret in the model's context. It carries the tier of `deny-credential-bash-reads.sh` and `deny-credential-file-reads.sh`.
- `gate-settings-permissions.sh`: `cooperative, untrusted-input, irreversible`. The command is a payload value that fetched or repository content can steer, and a bypass runs a command the engineer's `permissions` deny or ask. It carries the tier of `deny-network-installs.sh` over the install shapes its denied set shares with these entries.

`gate-credential-output.sh` is informational and carries no tier line.

## Self-protection and credential exposure

The scripts below and `gate-settings-permissions.sh` ("Settings permissions") run under the shim's `gate` mode. Each entry has its own label in the log, in emission order: `self-protection`, `credential-read`, `credential-shell`, `credential-grep`, `permissions-deny`, `credential-mcp` and `credential-output`. A preToolUse entry's Cursor matcher is anchored to its script's tool names, so an `MCP:` tool named like `Write` meets none of them.

- **Self-protection** (`gate-self-protection.sh`, a Write or Delete): the call is refused with the ask-in-chat deny, because Cursor does not enforce `ask` on those tools, when its target is at or inside one of these:
  - `~/.cursor`, which holds `hooks.json`, `cursor-adapter/` with the install record, and the rest of Cursor's user-level files;
  - the adapter's state directory;
  - the adapter's script directory at `~/.claude/scripts/cursor-adapter/`, with `hook-shim.py`, `field-table.json` and `parity-exceptions.json`;
  - the user-level hooks directory at `~/.claude/hooks/`, with `_lib.sh` and `_config.sh`, which every adapter gate sources;
  - a workspace's `.cursor/hooks.json`, `.cursor/mcp.json` and `.cursor/sandbox.json` at any depth, which Cursor loads with no Shell call.

  The gate also:
  - Refuses a Delete of an ancestor of a protected path, such as `~/.cursor`, the routed config dir or `$HOME`.
  - Decides "at or inside" by file identity, not spelling, so a link, a hard link or a case or Unicode spelling the volume treats as one file matches.
  - Gives a target that is not absolute, or that cannot be resolved, a deny of its own that says how to retry.
  - Denies a missing or unusable `protected_paths` with text that says to quit Cursor, re-run `install` and relaunch.
  - Gives the same deny to every Write and Delete call when a listed path is missing from disk. For the state directory, re-run `install`. For the stowed files, restore the checkout or re-stow.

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
- **Credential exposure** (`gate-credential-exposure.sh`, before the call, fail-closed):
  - `credential-read` refuses a read whose `content` holds a credential-shaped value. Its text says the file holds "a credential-shaped value" and quotes neither the path nor the match. Each pattern line of `credential-value-patterns.md` in the routed config dir, or in `~/.claude` when the routed dir has none, counts as such a value, so a pattern there also denies a Cursor read of any file it matches. Cursor denies the whole read where Claude Code redacts the output. In the code of Cursor IDE 3.36.4, read and not run, the Read tool gives the model no text from a text file that the hook did not receive. For a PDF or an image the same code sends the hook an empty `content`, so the arm does not check the PDF text or the image that the model then receives.
  - `credential-shell` refuses a command that prints the environment or a stored credential: an environment dump with no argument, `gh auth token`, `gh auth status` with a show-token flag, `git credential fill`, and a keychain read with `-w`. A tool named by path or in another letter case matches as its bare name does.
  - `credential-grep` refuses a search that targets a credential path, a credential store's directory (`.aws`, `.docker`, `.kube` or `.config/gh`, at any depth), or `$HOME`, an ancestor of it or `$HOME/.config`. It judges each target the call names, and the workspace roots, or `$HOME` with none, when the call names no path.
  - A fault denies with one fixed text that asks for one retry.
- **Credential output** (`gate-credential-output.sh`, after the call, informational): `credential-mcp` returns an MCP tool's output with each credential-shaped value redacted, and `credential-output` adds a context line to a Shell or Grep output that still holds one, which tells the agent not to repeat, write or send the value. That is detection, not a control.

## Settings permissions

`gate-settings-permissions.sh` carries the `Bash` entries of `~/.claude/settings.json`'s `permissions.deny` and `permissions.ask`. It has one entry, labelled `permissions-deny`, on preToolUse with the matcher `^Shell$`, fail-closed, at the tier `cooperative, untrusted-input, irreversible`.

- **The read:** the gate reads `permissions` from `~/.claude/settings.json` on every Shell call that fires preToolUse, so a change to that file takes effect with no `install`. A change to `settings.base.json` reaches it at the next render.
  - It reads no other file.
  - Claude Code also applies `permissions` from a project's `.claude/settings.json` and `.claude/settings.local.json`, so a `Bash` deny or ask entry added there gets no enforcement under Cursor.
  - The routed config dir's `settings.json` is not read either.
  - `check` reports a `settings.base.json` deny or ask entry that `~/.claude/settings.json` does not hold yet.
- **Deny over ask:** a command with a fragment on the deny list is denied, wherever its ask-matching fragment sits. Otherwise a fragment that matches an ask entry gets the ask-in-chat deny, because the entry is on preToolUse, where the shim turns an `ask` into the ask-in-chat deny, and no beforeShellExecution entry carries the asks. The deny text says the engineer runs the command in a separate terminal outside the session, and the ask text says the same for an ask entry's command. A chat approval cannot release either the deny or the ask-in-chat deny.
- **The ask's working directory:** an ask entry's command, run in a bare terminal, lacks what the agent's pinned Shell call carries. `diff-size-ack.sh` runs from the branch's directory, and it and the `config-set.sh` entries take `CLAUDE_CONFIG_DIR`, else `$HOME/.claude`. So the ask text has the agent run one Shell call of `pwd` and `echo "$CLAUDE_CONFIG_DIR"`, which the pin gives the directory and the routed config dir, and give both values to the engineer in chat with the command. `routed_config_dir` in `~/.cursor/cursor-adapter/install.json` records the same config dir. The text also tells the agent to take no step that needs the command until the engineer says it ran, and then to go on without running it, because the shim's wrapper tells the agent not to retry the call even after the engineer replies.
- **The matching rule:** the gate strips the command's quotes, splits it into fragments at `;`, `&&`, `||`, `|`, `$(`, a backtick and each newline, and trims from each fragment its whitespace, one leading `(` and one trailing `)`. A fragment matches when the whole fragment matches an entry's pattern, in which `*` matches any run of characters and every other character matches only itself, with letter case kept. A bare command is denied under a `<command> *` entry, so `Bash(sudo *)` denies a bare `sudo`. The split is blind to quotes, so a deny entry's command inside quoted text is denied, as in `echo "a; sudo b"`.
- **Over-reach:** a line of a heredoc body, a commit message or other quoted text that starts with an entry's command denies the whole call. An example is a `git commit -m` body line that reads `brew install coreutils`. The way out is to write the text to a file with the agent's file-write tool and pass the file by path, as `git commit -F` and `gh pr create --body-file` take it, because a Shell heredoc that writes the file meets the same deny.
- **Faults:** the call is denied with one fixed text, which asks for one retry. Recovery's "A permissions-deny fault on every Shell call" lists the settings-file causes and the way out. Claude Code instead skips a settings file it cannot parse in a `-p` run, and in an interactive session offers to fix the file, exit or continue without it. These settings shapes allow:
  - A `permissions`, `deny` or `ask` whose value is JSON `null` or `false`, which reads as absent.
  - A `permissions` with no `deny` or `ask` list.
  - A file with no `Bash` entry.
- **Shell calls only:** the `^Shell$` matcher leaves out Cursor's Delete tool, which the adapter also maps to `Bash`, so a `Bash(rm ...)` entry would not reach a Delete call. No shipped entry names `rm`.
- **Coverage:** the entry covers a Shell call only where preToolUse fires for a Shell call. A call that reaches beforeShellExecution alone passes `pin-check` when its command starts with an exact pin prefix the agent wrote, because `pin-check` recognizes the prefix by its text: the environment line, then the exact `cd` pin line. No sitting has observed whether any route reaches beforeShellExecution with no preToolUse, so this is a gap with no observed route. `credential-shell` rests on the same condition.
- **The other entries:**
  - The `Read` deny entries get no entry of this gate. `deny-env-reads.sh` and `deny-credential-file-reads.sh` carry them on the `Read` registration, which the adapter also emits on beforeReadFile.
  - The `Edit` ask entries for `.claude/settings*.json`, `settings.json` and `settings.overlay.json` are carried by `ask-review-permissions.sh`, which Cursor runs as a fail-closed ask-in-chat deny. That is stricter than Claude Code's ask. For all three, the hook asks on a `.claude/settings*.json` path, and on a `settings*.json` file at the root of the routed config dir or in a directory holding a `settings.base.json`. The twin allows on faults of its own, which the entry's fail-closed flag does not cover, such as:
    - a failed `_lib.sh` source;
    - a failed `jq` call that leaves the tool name empty;
    - an empty `file_path`;
    - a base-file check that errors or times out, which counts as no base file. Claude Code's `settings.json` and `settings.overlay.json` ask rules back up this fault, and Cursor has nothing behind the hook.
  - Any other `settings.json` or `settings.overlay.json` gets no ask from this hook. This is deliberate: Cursor does not enforce `ask` on a write, so the ask would become a refusal that no approval lifts.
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
- **The Edit and Write gap:** Claude Code's `Read` deny entries also block an Edit or Write of the same path, and the twins carry only the Read. There is no code for the difference.

## Cursor CLI beside the adapter

The adapter targets the local IDE, and the Cursor CLI (`agent`) reads the same user-level `~/.cursor/hooks.json`, so a CLI session meets the adapter's entries too. Nothing stands down for it: a CLI conversation is gated as an IDE conversation is, and the adapter keeps no CLI-only state, flag or log field. A claim marked "pending an unrecorded probe" has no acceptance probe result recorded for it.

- **Identity.** A CLI conversation resolves its own identity, and its session id is its conversation id. Where a hook's walk up its process ancestry meets neither a `Cursor` main process nor a `grok-agents` daemon, it takes the nearest process named exactly `agent` or `cursor-agent` as the host. A CLI started in Cursor's integrated terminal, or under an IDE agent's Shell call with no `claude` between, anchors on the `Cursor` main process or the daemon above it, as an IDE conversation does.
- **Markers and locks.** A CLI conversation's markers and worktree locks are its own, keyed on its session id. A lock another conversation holds, IDE or CLI, denies its write with the live-holder text that names the lock's process id, as a lock between two IDE conversations does. Agents on both launchers can therefore work at once in separate worktrees, and the collision guard keeps each out of the other's. On the one CLI version observed, a conversation's hook events, its Shell calls and its subagents' calls all saw one host process id.
- **Lifetime.** A CLI conversation's state lives while its CLI process lives, so the lock of an `agent -p` run reads dead once the run exits. A CLI anchored on a `Cursor` main process or a `grok-agents` daemon keeps its state while that process runs.
- **Clearing a marker-gated deny.** The review skill, run in the CLI conversation, writes the marker through `marker.sh` under the rewrite's exports, as in an IDE conversation. On the one CLI version observed, a review skill ran end to end in the CLI with no reviewer dispatched. On that version, outside a CLI sandbox mode, one Shell call ran `marker.sh write` directly, the marker's session id equalled the conversation id, and the commit landed. Each of these is pending an unrecorded probe:
  - that the CLI runs a review skill end to end with a subagent dispatch;
  - that a review skill runs, and that `marker.sh` resolves its identity and writes the routed config dir, under a CLI sandbox mode.

  Recovery's CLI entry gives the way out for each gate class.
- **The directory pin.** The CLI applied a `preToolUse` `updated_input` rewrite when observed. On the one CLI version observed, its `beforeShellExecution` entry received the rewritten command, so its Shell calls passed `pin-check`.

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

To read back what a conversation did, look in two places: `~/.grok/agent-host-daemon/projects/<slug>/agent-transcripts/<id>/<id>.jsonl` and `~/.cursor/projects/`. On the one machine observed, some conversations had a transcript under `~/.cursor/projects/` only.

In the first path, `<slug>` is the workspace path without its leading `/`, with each other `/` replaced by `-`. How it writes other path characters was not observed.

The first path and its slug rule were observed for one Cursor IDE conversation on that machine, which runs macOS, with app version 3.36.19:

- `~/.cursor/projects/` held no directory for that workspace.
- The file held the user prompt, the tool call and the replies, but no tool result.

## Parity with Claude Code

Under the adapter, Cursor behaves as Claude Code does wherever the vendor allows. This doc and `claude/.claude/scripts/cursor-adapter/parity-exceptions.json` together list each known difference. The file holds each harness registration, permission deny, adapter gate or Cursor tool that the adapter does not carry, with its reason. This doc notes any other difference, including a newly found one.

A gate or deny that cannot reach parity under Cursor is raised to the engineer as an open decision before it ships, and an entry in the file that drops a gate or deny falls under this.

The `permissions` differences are in "Settings permissions".

A direct `marker.sh write` in an unprompted mode matches Claude Code's main session, and the Limitations entry "Marker-gated gates" covers it, including the prompt difference under Auto-Review (with Sandbox) once the sandbox grant is written.

A write that newly takes a worktree lock prints no "run `git worktree unlock <worktree root>` if this was unintended" note under Cursor, where Claude Code prints one, because Cursor's hooks reference lists no `additional_context` output for `preToolUse` [unverified: Cursor's hooks reference was not re-read for this claim]. The lock and the collision guard still work.

After a `/handoff` or `/brief` write, the announce can name the shell route under Cursor where Claude Code names `/resume-context`. The Cursor bullet under Known gaps in the `announce-resume-command.sh` header states when.

In a multi-root workspace under Cursor, the `gh issue comment` form that `require-respond-pr.sh` releases can post only to the first root's `origin`, because the form refuses `cd`.

`claude/.claude/scripts/cursor-adapter/parity-exceptions.json` lists the Stop hook `advance-past-commit-stall.sh` and the compact hook `restore-authorization-boundary-on-compact.sh` as `pending-phase 5b`, so the adapter carries neither. Whether Cursor loads `~/.claude/CLAUDE.md`, which carries the shipping instruction, is not established in this repo.

The skill-part read gate, `require-skill-part-read.sh`, and its recorder, `track-skill-part-reads.sh`, differ in these ways:

- Credit is keyed by session id alone, so a call that carries `parent_agent_id` shares its parent's credit.
- The recorder's compact arm is `pending-phase 5b`, so credit survives a compaction.
- A ranged Read credits as whole, because the payload carries neither `offset` nor `limit`. This gap is accepted.
- Once `code-review` has parts, a long command that mentions `marker.sh` or `review-ledger.sh` can run past the gate's deadline and be denied (Limitations, "The deadline"). Claude Code only delays it. Splitting the command gets past it. This limit is accepted.
- The recorder has not been seen to receive a payload in a live host.
- The import's copy of the gate allows every call, because it receives the tool name `Shell`. Cursor IDE 3.27.22 was observed sending that name, and the live code-review gate, which filters on `Bash` the same way, did not block there or under one Cursor CLI build. The payload an imported gate receives was not checked on 3.36.4. With no adapter installed, this gate therefore enforces nothing under Cursor.
- The import's copy of the recorder writes credit under the payload's own `session_id`, in `~/.claude` unless `CLAUDE_CONFIG_DIR` says otherwise. A later Cursor build that translates the payload would make the gate's copy a second enforcing gate.

## Prerequisites

- **Python:** the recorded python3 and the `python3` the hooks run both meet the toolkit's Python floor, which `README.md` § "Requirements" states.
  - `install` records `sys.executable` of the first `python3` on `PATH`, resolved from `~/.cursor/` or `$HOME` when `~/.cursor` does not exist yet, and refuses a virtual environment's interpreter.
  - The fix for a recorded python3 below the floor is to put a newer `python3` first on `PATH` and re-run `install`. The refusal names that interpreter's path and version.
  - The same fix serves a Python `SyntaxError` from an older interpreter that cannot parse `cursor-adapter.py` or a module of its `cursor_adapter` package.
  - The hooks' `PATH` holds each recorded tool's directory in record order, python3's first, then `/usr/bin`, `/bin`, `/usr/sbin` and `/sbin`. The bare-name `python3` the hooks call is therefore the recorded interpreter whenever its directory holds it as `python3`. When that directory holds no file named `python3`, or an older one, the refusal names the directory and its own fix.
  - A tool in python3's directory shadows the recorded one for the hooks. In practice that needs python3 to share a system or package-manager `bin` directory with other tools.
  - The same holds for shfmt's directory. A user-writable one, such as the directory `go install` writes to, is a trust decision, because the hooks that parse a command run the shfmt they find first on the hooks' `PATH`.
- **GNU coreutils `timeout` or `gtimeout`:** stricter than the `timeout` bullet in `README.md` § "Requirements". `install` records the first of `timeout` and `gtimeout` whose `--version` first line names GNU coreutils, because BusyBox returns a TERM-trapping hook's own status, as the `_lib_capped_for` header in `claude/.claude/hooks/_lib.sh` states, and a timed-out hook could then read as an allow. On macOS, `brew install coreutils` provides `gtimeout`. Otherwise put GNU's directory first on `PATH`, then re-run `install`.
- **bash and the other tools:** bash 5.2 or later, `jq`, `git`, `ps`, `sha256sum`, `shfmt`, and `gh` when present, found on `PATH` as absolute paths with no `..` component and none holding `:` or a newline.
  - Besides the `PATH` lookup, `check` and the sessionStart report run the shfmt check that `check-hook-dependencies.sh` runs at session start under Claude Code, `_lib_shfmt_dependency_cause` in `claude/.claude/hooks/_lib.sh`. It judges shfmt's version and a parse of a fixed command. It runs from `~/.cursor/` rather than the workspace, so a version manager that picks shfmt by directory can pass it and give a hook another build.
- **Shells:** the launch guard around each hook call is POSIX `sh` text, tested under `/bin/sh`, bash and zsh, and a machine with no zsh runs the rows under the shells it has.
  - A Cursor host delivers the payload in one of two ways: piped on the entry command's stdin, or as a here-document appended to the command text.
  - The cursor-agent CLI build 2026.12.15-99da7c2, read from its code and not run, appends `<<'CURSOR_HOOK_EOF'`, the payload as one line of JSON and a closing `CURSOR_HOOK_EOF`. The same code appends nothing when its caller selects stdin delivery, which its main callers appear to do.
  - On the one here-document host observed, a Cursor IDE reported as version 3.36.4, a grouped diagnostic command received its payload on `sessionStart`, `beforeSubmitPrompt`, `preToolUse`, `beforeShellExecution` and `beforeReadFile`. The diagnostic command's recorded parent command line shows the here-document with a quoted delimiter, `<<'CURSOR_HOOK_EOF'`. The generated entries passed check 10 on that IDE version on macOS, so `postToolUse` delivered a payload there too. The other events are unmeasured.
  - The adapter relies on two properties of the here-document. The quoted delimiter, observed on that IDE, stops the shell expanding anything in the payload. The one-line JSON, known from the CLI build's code, leaves no payload line that could end the here-document early.
- **Run mode:** no source gives the adapter Cursor's run mode, so every report prints `run mode not readable; the run-mode precondition in docs/cursor-adapter.md is unchecked`. The precondition is your own attestation: Allowlist mode with the sandbox off and an empty allowlist, so that every Shell call prompts. Only the empty allowlist was observed, so a non-empty one is an unobserved case. The directory pin's prefix (see "What changes in Cursor") changes what an allowlist entry matches. Cursor's permissions reference calls its allowlist and auto-run settings "Not a security boundary".

## Where the state lives

- `~/.cursor/hooks.json`: the merged entries.
- `~/.cursor/cursor-adapter/`: `install.json` (the routed config dir, the recorded tool paths, the contract version, the tool map and the allowlist table), `hooks.json.pre-install` (or `hooks.json.pre-install.none` when you had no file), `manifest.json` and, once `install` has added a grant directory to `~/.cursor/sandbox.json`, `sandbox.json.pre-install` (or `sandbox.json.pre-install.none` when you had no file).
- `<routed config dir>/cursor-adapter-state/`: the shim's log `shim.log` and its one rotated file, the first-call marks, the rotation lock, and `active-set/`. The directory is mode 0700 and gitignored.
  - `active-set/` holds one directory per conversation that has had a subagent.
  - `check` removes a set directory that holds no entry, keeps one that only a temporary entry file holds open, and prints a note.
  - "Subagent attribution" and the `check` bullet under "Commands" say when an entry leaves its set.
- `~/.cursor/sandbox.json`: the sandbox grant, which lists the routed config dir's directories under `additionalReadwritePaths`, so an agent Shell call under a sandboxed mode can write them. `install` writes it on every run, adding any grant directory your file lacks, with no option that skips it, so the grant is in force whether or not you use a sandboxed mode, until `uninstall`. A later build that writes no grant leaves a written one in force until `uninstall`.
  - `SANDBOX_WRITABLE_DIRECTORIES` in `claude/.claude/scripts/cursor-adapter/cursor_adapter/core.py` lists the directories, `review-narrative-ledger` among them, not only marker directories. A direct write into `review-narrative-ledger` can fill an engineer row with words the engineer never said (Limitations, "Cursor CLI beside the adapter").
  - The grant sits in the user-level file, which Cursor merges into every workspace's sandbox. The write it expects therefore reaches from any sandboxed workspace on the machine, not only a checkout of this repository. That a sandboxed Shell call writes there is inferred and unexercised. The Cursor sitting that checks it runs in one workspace, so a write from any other workspace stays unobserved.
  - What the grant lets the main agent, an IDE subagent and a CLI subagent do, and the prompt difference under Auto-Review (with Sandbox), are in the first residual of "Marker-gated gates" under Limitations.
  - The first write prints no line about the write. It prints a count of grant directories your own file already lists, when it lists any. `additionalReadwritePaths` in `~/.cursor/sandbox.json` confirms the write. `uninstall` removes only the paths `install` added.

The session-start entry rotates the log past 16 MiB and removes first-call marks older than 7 days. It prints its findings through `additional_context`, which reaches you only if the agent repeats them, so plain `check` prints the same tamper comparison and tool findings to the terminal. It adds the locale environment names of the hook it runs in, which a terminal run cannot know, and `install` prints no such names.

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
- **Tests:** CI runs the shim's tests on Linux, and most of them daily against `main` on macOS.
- **The sessionStart python3 and shfmt report:** it stands in for `check-hook-dependencies`'s registration, which the adapter declines. Its limits:
  - It probes from `~/.cursor/`, or `$HOME` when `~/.cursor` does not exist yet, while a hook runs in the workspace. A version manager that picks `python3` by directory can pass the probe and give a hook an older one, where `check-hook-dependencies.sh` judges from the session's directory. The hooks' `PATH` holds only recorded directories, python3's first, and the four system directories, so that needs python3's own directory to hold no `python3` and a later recorded tool's path to lie in such a manager's shim directory.
  - It runs once per new conversation, not on each resume.
  - It reaches you only through `additional_context`, so only if the agent repeats it. A native sessionStart value reached the agent in 2 of 3 attempts when observed.
  - It shares the entry's 12 s `timeout` with the tamper comparison and the run-mode line, and Cursor's kill at that timeout costs the whole `additional_context`.
  - A launch-guard fault, such as a missing `cursor-adapter.py`, prints `{}` and no report.
  - Plain `check`, run from the terminal, is the reliable detector, and it runs only when you run it.
- **By-design denies, none a fault:**
  - A payload past 8 MiB, where the payload reaches the shim ("A payload in the command text" below).
  - A hook stream past 1 MiB.
- **A payload in the command text:** this and the next entry apply to the Cursor IDE. The here-document IDE host observed passes the command text, appended payload included, to `bash -c` as an argument, as the diagnostic command's recorded parent process showed. The Shells bullet under "Prerequisites" covers that command and how the cursor-agent CLI delivers the payload. Neither limit below was run on the IDE.
  - Linux caps one argument at 131,072 bytes (`MAX_ARG_STRLEN`, execve(2) "Limits on size of arguments and environment").
  - `getconf ARG_MAX` gives 1,048,576 bytes on macOS, which the arguments and the environment share.
  - Both are below the shim's 8 MiB cap. The adapter plan records payloads of about 1.4 MB.
  - Past the limit no shell starts, so neither launch-guard tail runs and the shim logs nothing.
  - A fail-closed entry's call is denied (read from code, not run; see Recovery's "A deny with none of the adapter's text").
  - The loss past the limit is therefore the informational entries (read from code, not run). Among the postToolUse ones, `credential-mcp` redaction and `credential-output` detection skip silently. Attribution's entries are informational too.
- **The payload on the shell's command line:** there the whole payload is visible while the hook runs, the file content that `credential-read` is about to refuse included.
  - A process listing or exec auditing can record it.
  - On Linux, other local users can read `/proc/<pid>/cmdline` unless `/proc` is mounted with `hidepid` (proc(5)).
  - On macOS, `ps` shows the arguments of other users' processes.
  - Claude Code passes a hook its payload on stdin, so this is a difference from it.
- **A here-document the shell cannot set up:** the shell can then skip the whole `{ ...; }` group, as macOS's `/bin/sh`, `/bin/bash` and `/bin/zsh` each did with a stand-in group whose redirect failed. The shim then does not run, and neither a deny document nor `{}` is printed.
  - A fail-closed entry then relies on `failClosed`, which denies its call (read from code, not run; see Recovery's "A deny with none of the adapter's text"). The adapter plan records observed `failClosed` blocks for exits 126 and 127, a timeout and empty output.
  - An informational entry's call proceeds with no log line.
- **The deadline:** any gate whose work passes its entry's deadline, 10 s by default, is denied with the timeout outcome under Cursor, and a retry on the same input repeats the deny. Claude Code's default hook timeout is 600 s, as `docs/hooks.md` § "Gate deadlock recovery" states. Three gate cases are listed, the last unmeasured, and one informational hook loses its output at the same deadline instead of denying:
  - `require-diff-size-prompt`, because its state read can take up to about 102 s, as the `_lib_diff_size_gate_state` comment in `claude/.claude/hooks/_lib.sh` states. The way out is your own terminal.
  - `deny-private-project-refs`, in an install whose entry for it still has the 10 s deadline. It can pass it on a command of tens of KB that chains all four surfaces it gates: `git commit`, `gh pr`, `gh issue` and a mutating `gh api`.
    - The fix is to re-run the adapter's `install` and relaunch Cursor. The adapter then sets this gate's deadline to 60 s, so a wedged fire of it can stall for 60 s. The 60 s is the adapter's setting, and that Cursor honors an entry that long is unverified.
    - Until then, the way out is to run each gated command in its own Bash call.
  - `deny-pii-in-commits` and `deny-escaped-backticks-in-pr-body` keep the 10 s deadline, and neither was timed on a large command. The first does work for each line and chained command of every Bash call, so a very long command may pass its deadline. The way out for that case is your own terminal.
  - The informational `announce-resume-command` denies nothing. Under the 10 s deadline it can lose its announcement, giving none rather than the shell route, when its capped calls together run past that deadline, whether one of them is slow or several are. The written file's own §7/§7.5 `resume-context` command still applies.
- **What `status` shows of a shim fault:**
  - A fault the shim's handler logs shows by class.
  - A missing or unparseable shim, an unusable python3, a signal death or an unwritable state dir leaves no log line on either tail.
  - An informational entry's `{}` after such a fault leaves none either.
  - `check` is the first step for those.
- **The hook run:**
  - A child the hook leaves in its process group when it exits gets no signal, and a child outside that group gets none from the wrapper. Each runs on until it exits, or until its own cap where it has one.
  - A SIGKILL to the `timeout` wrapper itself from outside, or a stop of it that is never resumed, leaves the hook unbounded.
  - The hook runs on under the wrapper's timer until it ends, after an output-cap deny or after a timeout at the shim's bound. A wrapper that started late gives the second.
- **Your own hooks:** a hook you add to `hooks.json` after install shows in reports as a non-owned entry, counted by event. Note the count in `status` after adding one, because a planted entry under the same event differs from yours only by that count. A "foreign" entry in a report is a different thing: an entry that holds an adapter path without being the adapter's own.
- **Marker-gated gates:** the paragraph before `## Commands` says why they can deny, `docs/hooks.md` describes each gate, and the Recovery section holds the way out. Three residuals follow:
  - A direct `marker.sh write` releases a completion gate with no review in a mode that gives no prompt: `agent -p --force`, the IDE's Run Everything (Unsandboxed) and, once `install` has written the sandbox grant, Auto-Review (with Sandbox). No adapter entry denies it. For the main agent that matches Claude Code's main session in a mode that gives no prompt. Under Auto-Review (with Sandbox), any Shell call, not only a `marker.sh` shape, is expected to be able to write the directories the grant lists with Auto-review's approval and no prompt, where a mode of Claude Code that prompts would prompt for a command that `permissions.allow` does not hold. That prompt difference is unobserved until a Cursor sitting records Auto-review's part. An IDE subagent's calls run the `enforce-marker-script-shape`, `deny-reviewer-tree-mutation`, `deny-plan-writer-off-plan-writes` and `require-diff-size-prompt` hooks once per subagent type in its parent's active set ("Subagent attribution"). A review-only, plan-writer or `code-writer` IDE subagent therefore meets the bars Claude Code sets for it, while its own entry is present (the "Subagent attribution" bullet below covers the case where it is not): on `marker.sh write`, `activate` and `resume`, a direct write of marker state, a roster agent's `review-ledger.sh append` and the bare `diff-size-ack.sh`. That these bars reach a real IDE subagent, through a subagentStart that fills the set with its type, is pending an unrecorded probe (the adapter plan's acceptance step 8, observation 8). A CLI subagent stays outside that gate, and in a CLI launched `--sandbox enabled` it loses the sandbox, the one barrier it met there.
  - Under Auto-Review (with Sandbox), an agent's `marker.sh` write fails where the sandbox grant is not in force, so a marker-gated commit denies in that mode. The Recovery entry "A marker write that the sandbox denies" gives the way out.
    - The run file of `ready-for-review-run.py` needs the same grant, and no one has run the script inside Cursor. Running it there waits on a Cursor sitting, under Auto-Review (with Sandbox) and after a fresh `install`, in a clean scratch repository that has a commit. The commands are `start`, `report preconditions passed` and `next`. No call should prompt, and the last should print `STATE: verify`.
  - Under Auto-Review (with Sandbox), a Shell call cannot signal a host that is the `Cursor` main process: on the one IDE version and platform observed, `os.kill(pid, 0)` on it raised EPERM. A `grok-agents` daemon host is unmeasured. When `kill -0` fails on a fresh active-bypass file's recorded process, `marker.sh status` asks `marker-clear-stale.py --pid-alive` and keeps and prints live a file whose process exists. The gates never run that probe, and the probe has not yet been run inside the sandbox. Four residuals remain:
    - Where the probe cannot run, or prints `dead` for a live process, `status` removes the conversation's own live marker. For the plan-review kind, the plan-review routing gate (`require-routing-read.sh`) then exits open until the next `activate`. That a sandboxed `rm` succeeds once the sandbox grant is written is inferred and unexercised.
    - A gate hook's own `kill -0` may evict the conversation's live marker whatever `status` printed, with the same routing-gate effect. In one IDE conversation, `require-plan-review.sh` read as live a marker `activate` wrote under Allowlist. Other hooks, the CLI and a marker a sandboxed `activate` wrote are unobserved. If the evicting gate hook's `rm` fails, the marker file stays, so the memory-skill, respond-pr and ready-for-review gates repeat their expired-marker note on every deny that carries one. On Claude Code the note repeats that way only while the eviction's capped `rm` fails, as when a stalled filesystem keeps it from completing.
    - The `status` of a CLI launched `--sandbox enabled` is unprobed.
    - The re-check of the `activate ready-for-review` refusal under the sandbox waits on a Cursor sitting that records Auto-review's part with the grant written. Until it runs, the routing-read gate effect of the first two residuals above and the false lapse below can occur under Auto-Review (with Sandbox) wherever `install` has written the grant. Allowlist with the sandbox off is expected to avoid them, an inference from the `kill -0` residual above that no sitting has observed. The refusal checks marker liveness with `kill -0` inside the agent's own Shell call, while the push gate runs the same check inside its own hook process. Under the sandbox the two can diverge, so a sandboxed `activate` after a halted run would report a lapse that never happened. The liveness check also removes a marker it reads as dead, so the refusal may evict the conversation's live marker, with the same inferred and unexercised sandboxed `rm` as the first bullet above.
- **Cursor CLI beside the adapter:** these residuals follow from the rule in "Cursor CLI beside the adapter".
  - A CLI run that a Claude Code session starts takes that session's identity, because the resolver takes a live registered ancestor first. It reads that session's markers and shares its locks. Its calls carry no Claude Code `agent_id`, so a CLI that a Claude Code subagent starts sits outside Claude Code's agent-keyed bars, as the header of `enforce-marker-script-shape.sh` states for a nested `claude -p`.
  - A process named exactly `agent` or `cursor-agent` can become the host. The adapter's entry-command processes between a hook and the CLI carry neither name, so the match passes over them.
  - A `cursor-agent` worker that outlives the app anchors a hook it runs after Cursor quits on itself, and a lock it holds outlives the quit. Whether such a worker runs hooks is pending an unrecorded probe.
  - A lock holder's liveness is a bare `kill -0` on its recorded process id. A short-lived `agent -p` run's id, once reused, makes its lock read as live, a rare deny that clears once the id is free.
  - With the Claude Code import's copies of the hooks on, each of three observed `agent -p` runs had its first Write denied once by an adapter entry, two of them with the text "this worktree was locked at the moment of the write attempt but is already clear again — retry". The first Write landed in the one interactive CLI run and the one IDE run observed. The cause is not established. This was observed on one CLI version.
  - The entries that rest on `stop`, `beforeSubmitPrompt`, `subagentStart` or `subagentStop` get no event under `agent -p`, which fired none when observed. That is a gap, not a deny.
  - A hook `ask` on a Shell call ran unprompted under `agent -p --force`, which Cursor documents as "Force allow commands unless explicitly denied". That was observed for one test entry on one CLI version. A Shell-call `ask` is therefore not enforced under `agent -p --force`. A Shell-call `ask` is also listed as not enforced under the IDE's Run Everything (Unsandboxed) until an observation records a prompt there, because that mode was not run for `ask`. The interactive CLI prompted with the test entry's text, and so did the IDE under Auto-Review (with Sandbox). The asks from `ask-review-permissions` and `ask-new-dependency-disclosure` reach Cursor as write-tool denies, not asks, and the `Bash` ask entries of `settings.json` reach it as the ask-in-chat deny of `permissions-deny`, so neither listing covers them. Whether a hook deny on a Shell call holds under either mode is unobserved, and the `Bash` ask entries residual below covers `agent -p --force`.
  - A call with no `parent_agent_id` meets no attribution deny, and a CLI main agent's calls are such calls if they carry none, as the IDE's never do.
  - A CLI subagent's Write and Shell calls carry no `parent_agent_id`, and no `subagentStart` fires, under `agent -p` and interactively. A CLI subagent therefore sits outside the agent-keyed bars. Its conversation id differs from its parent's on the same host process id. A CLI conversation and its writing subagent cannot both write in one worktree: whichever writes first holds the lock, and the other takes the live-holder deny. This was observed on one CLI version.
  - The adapter treats a CLI subagent's calls as the main agent's, so none of the limits keyed on the calling agent applies to them: the allowlist table's tool limits, the reviewer tree-mutation deny, and the bars of `enforce-marker-script-shape` and `require-diff-size-prompt`. What that leaves unbarred for a CLI subagent, each of which Claude Code bars for a subagent of the matching type:
    - `deny-plan-writer-off-plan-writes` does not block a CLI plan-writer subagent's Write, Edit or MultiEdit. Claude Code denies a plan-writer's Write and MultiEdit and confines its Edit to existing plan files directly under `.claude/plans/`. A CLI plan-writer subagent can write any path the adapter's other write gates allow, code that later runs included.
    - A CLI review-only, plan-writer or `code-writer` subagent can release a marker-gated gate by `marker.sh write` or `marker.sh activate`. Whether its `activate` opens its own gates or its parent's is unverified.
    - It can release one by a direct Write, Edit or MultiEdit of a path under `*-markers/*` or `.*-active.d/*`. Such a path names any session id, so it can write another session's active-bypass file.
    - It can release one by a Bash redirect or write utility to such a path, such as `tee`, `cp`, `mv`, `install`, `ln`, `link`, `dd of=` or `sed -i`, which can also name another session's active-bypass file.
    - A completion marker released either way opens its kind's gate for the worktree's identical state in every session that reads the config dir it landed in, Claude Code sessions included. A plan-kind write also releases a sibling worktree's identical plan text.
    - A roster agent's `review-ledger.sh append` (`enforce-marker-script-shape.sh`, the roster arm).
    - A `review-ledger.sh append` carrying `--engineer-quote`, and a direct write under `review-narrative-ledger/`. Either can carry words the engineer never said into an engineer row, whose quote a PR body can then publish under the engineer's name. The direct write can add, change or delete any row of any ledger file there, other branches' and repos' included. A row from either is load-bearing for every session that reads that ledger file, Claude Code sessions included.
    - The bare `diff-size-ack.sh`, which latches the diff-size gate for the branch. A CLI subagent's call meets the ask-in-chat deny of `permissions-deny` for it too, with the `agent -p --force` caveat of the `Bash` ask entries residual below.
  - A CLI subagent call that carries `parent_agent_id` with no `subagentStart` would meet the unattributed-subagent deny, as an IDE subagent's does. No observed CLI call took that branch.
  - The `Bash` ask entries of `settings.json` reach Cursor as the ask-in-chat deny of `permissions-deny`: `cleanup-merged-branches` (bare, with `--all-projects`, and with `--all-projects --dry-run`), `cleanup-idle-open-pr-worktrees`, `update-claude-config-plugins` (bare or with arguments), `diff-size-ack.sh`, and the `config-set.sh <key> false` entries for `worktree_required`, `round_consult_gate`, `commit_stall_block` and `authorization_boundary_restore`. The `Bash` deny entries reach Cursor as a deny, and the spellings "Settings permissions" lists as gaps pass. That a hook deny holds under `agent -p --force` rests on Cursor's wording "Force allow commands unless explicitly denied" and is unobserved. A `config-set.sh` entry that still runs, under `agent -p --force` if the deny does not hold there or through a gap spelling, switches off an enforcement gate:
    - The row lands in the config dir `config-set.sh` resolves: the routed config dir where the directory pin's rewrite exports it, and otherwise the CLI's own `CLAUDE_CONFIG_DIR` or `$HOME/.claude`, Claude Code's default. Whether the rewrite applies to a CLI subagent's calls is unverified.
    - The row persists after the CLI run ends, and reaches every session that uses that config dir, Claude Code sessions included.
    - Restore the gate with the command the setter's notice prints, which names the config dir. A bare `config-set.sh <key> true` restores the ambient or default dir instead, which may not be the one the row landed in.
    - Under `agent -p` the notice goes to the run's stderr. Without it, find the dir by the rule in the first item above, read `routed_config_dir` in `~/.cursor/cursor-adapter/install.json` for the routed one, and check `claude-config.toml` in each candidate. The restore value is `true` for each key.
  - On the one CLI version observed, the sandbox was shown to engage only in a CLI launched `--sandbox enabled` without `--force`. A session launched `--sandbox disabled` and switched in-session let a Shell write land outside the workspace, and the cause is not established. Engagement of the sandbox, which the sandbox grant rests on, was therefore not shown after an in-session switch. Under `--sandbox enabled --force` engagement was not shown.
  - The CLI's `-p` runs ran the import's copies of `~/.claude/settings.json`'s hooks, on the one version observed. The CLI's file-tool target forms, which the main-checkout deny's repo resolution rests on, are pending an unrecorded probe. On Linux the CLI's process name may read `node`, which resolves no host and meets the denies Recovery's CLI entry covers. That case has not been run. The names of the IDE's main process and its background daemon on Linux are also unrecorded, and an IDE conversation whose chain holds neither `Cursor` nor `grok-agents` resolves no host there either.
- **Subagent attribution:** these follow from "Subagent attribution".
  - A sibling's entry masks a restricted IDE subagent's missing one:
    - The subagent's own entry can be missing for any of these causes:
      - Its subagentStart arrived late.
      - The call continues the subagent after its subagentStop.
      - Its subagentStart was malformed.
      - Its entry failed to publish.
      - Its subagentStart entry's shim never ran ("A payload in the command text" and "A here-document the shell cannot set up").
      - `check` removed the entry once the host it named had exited while the subagent still ran.
    - Its calls are then checked as the entries present, so beside a permissive sibling such as `general-purpose` it takes that type's verdicts from `gate-agent-tools.sh` and from the four agent-keyed twins, the hooks "Subagent attribution" runs once per type. It meets none of their type-keyed bars, marker release through `enforce-marker-script-shape` included.
    - Only the bars any subagent meets still hold, those keyed on a non-empty `agent_id`: the `--engineer-quote` append and the direct write under `review-narrative-ledger/`.
    - A sibling whose subagentStop was missed masks until the first `check` after the host its entry names exits, and for the parent's whole life where its entry names no host. A host process id that a live process has since taken keeps the entry too, and the way out is then a new conversation.
    - The entries are plain files in the state directory, with no integrity protection against a write by Cursor's Shell, Write or Delete tool, because no adapter entry guards the state directory from those tools.
  - A restricted sibling can also deny a masked subagent's call: beside one running sibling of a type whose bar denies the call, the masked subagent meets that type's deny with no running-sibling sentence. Apart from the case below, the deny gives it no way out while that sibling runs, and only a re-dispatch once that sibling has finished clears it (Recovery's "A stale active-set entry"). The case is a `gate-agent-tools.sh` deny of a tool outside the Agent class that the subagent's own type permits: a retry passes once a late start has published, while the sibling still runs. That deny's text does not tell the agent to retry, so the engineer tells it to.
  - The `enforce-marker-script-shape` hook scans a Bash redirect or write utility only when the command holds a literal `.claude` or the ledger directory's name, as the hook's header states, so a marker write through a config dir with no `.claude` path segment reaches no scan, for an IDE subagent as under Claude Code.
  - A consuming repo's agent or a Cursor built-in agent whose name equals that of an agent in `claude/.claude/agents/`, or `Plan`, letter case ignored, meets that agent's limits and bars, because the adapter checks a subagent by its type name and reads no agent file in a workspace. A repo's own `explore` agent therefore meets `Explore`'s limits and bars, not its own `tools:` line.
  - A consuming repo's agent whose name matches no name in the table, letter case ignored, meets no tool limit under Cursor, though Claude Code holds it to its `tools:` line.
  - The whole install record, `~/.cursor/cursor-adapter/install.json`, is a plain file with no integrity protection against Cursor's Shell, Write or Delete tool, and the shim reads it on every call. Besides the allowlist table it holds `tool_map`, whose change makes registrations that match on a tool name skip, and `tool_paths`, which names the wrapper every hook launches through.
    - A changed table or tool map shows as a drift finding of `check`, `status` and the sessionStart report, not at the call.
    - A changed tool path other than `python3`'s has no drift finding. `check` and the sessionStart report re-test that the recorded wrapper's `--version` still names GNU coreutils and that the python3 and bash the hooks run meet their floors.
  - The tool limits and agent-keyed bars an agent in `claude/.claude/agents/` meets under Cursor rest on subagentStart carrying the name of the agent Cursor ran, letter case aside. That it does is pending an unrecorded probe (the adapter plan's acceptance step 8, observation 1). A sitting saw Cursor send `explore` for `Explore`, and the adapter ignores letter case for that reason. Whether that subagent was `Explore.md` or a Cursor built-in of that name is unrecorded. The `folded` field of the shim's log line for a subagent's call shows each type Cursor sent that differed in letter case from the name it matched, where the log can hold it.
  - The Task call's `subagent_type` and the subagentStart `agent_type` reach their hooks as Cursor sent them. A reviewer persona dispatched under a case variant therefore counts no review round and meets no consult gate, while its subagent's calls meet the persona's bars.
  - A running sibling widens a restricted IDE subagent's tools, where Claude Code checks each subagent against its own `tools:` line:
    - The subagent passes `gate-agent-tools.sh` for any tool outside the Agent class that a running sibling's type permits, such as an `Explore` Shell call beside a `code-writer`.
    - Beside a sibling whose type matches no name in the table, letter case ignored, or whose agent file has no `tools:` line, it meets no allowlist limit outside the Agent class.
    - `plan-architect`'s own Shell calls meet `deny-reviewer-tree-mutation`'s `Bash` checks, as its `Bash` calls do under Claude Code. A Shell call its type lends a `Bash`-less sibling meets the same checks.
    - A `plan-architect` Delete reaches the hooks as `rm -- <path>`, which `deny-reviewer-tree-mutation` does not inspect, so the Delete is a carried gap and is not checked. See the Known-gaps entry in `deny-plan-writer-off-plan-writes.sh`'s header. A Delete its type lends a `Bash`-less sibling, such as `Explore`, reaches the hooks the same way and is not checked either. The active-set entries' lack of integrity protection against Shell and Delete, stated above, covers the architect's Shell and Delete too.
    - A stale entry lends its type's tools, the Agent class apart, to later subagents under the same parent for as long as it stays, and raises no deny for the tools it lends. Its type's bars still apply to later subagents' calls, as the next entry describes for a running sibling. `status`'s entry count and `check`'s kept-entry note show it, and no flag or finding appears when its stop never arrives. That a subagentStop removes its subagent's entry is pending an unrecorded probe (the adapter plan's acceptance step 8, observation 7). If it does not, every finished subagent's entry stays this way.
  - A running sibling also restricts a subagent's calls, where Claude Code checks each subagent by its own type:
    - A subagent's call meets the bars of every subagent type running under its parent, through the four hooks that run once per type, so a `code-writer`'s Write of a tracked path is denied while an `Explore` sibling runs.
    - Its Task call is denied while a sibling whose `tools:` line omits Agent runs.
    - The deny names the type whose bar denied the call, which can be the subagent's own type and not a sibling's, because the adapter cannot tell the subagent's own entry from a sibling's.
    - Only where the parent's set holds two or more distinct agent types does the deny tell the subagent to retry once and then return to its dispatcher, and only if its task cannot finish without the call. A subagent whose task can finish without the call carries on, as under Claude Code. A one-type set's deny, two entries of one type included, carries no such sentence.
    - The way out of a sibling's deny is to dispatch the work again once that sibling finishes. A deny for the subagent's own type is cleared by neither a retry nor a re-dispatch to the same type.
  - Two cases hold a subagent to Read and Grep, where Claude Code holds it to its own `tools:` line:
    - A subagent whose own entry is missing while its parent's set holds no other entry: its subagentStart arrived after its first call, was missed or was malformed, or its entry failed to publish. That a subagentStart arrives before the first call is pending an unrecorded probe (the adapter plan's acceptance step 8, observation 8). The way out is to let the subagent end and dispatch it again, or to make the operation from your own terminal (Recovery's "An unattributed-subagent deny").
    - Every subagent of a conversation whose set holds one unreadable entry. The way out is a new conversation (Recovery's "A stale active-set entry").
  - An agent whose `tools:` line lists Edit and not Write can create a file under Cursor, because `gate-agent-tools.sh` treats Write, Edit and MultiEdit as one tool, and the `deny-plan-writer-off-plan-writes` twin backstops `plan-architect`, today's only such agent. In the other direction, an agent whose line lists Write and not Edit, as each `staff-*` agent's does, passes every Cursor Write, an edit of an existing file included, where Claude Code denies it Edit and MultiEdit. `deny-reviewer-tree-mutation` still keeps such a review-only agent's writes to `agent-reviews/` and `/tmp`.
  - A plan Cursor's Plan mode writes is not a plan-review gated file.
  - The resume difference, for an active-bypass marker whose host process has ended:
    1. Items 2 to 5 need the conversation to keep its old session id. Whether a Cursor resume keeps it is untested, and the sources conflict on whether a Claude Code resume keeps it. Replacing the `grok-agents` daemon ends a marker's host while the conversation stays open.
    2. The bypass then survives in Cursor while a same-user process holds the old process id and gates keep checking within the sliding 60-minute window. Otherwise the first gate check evicts the marker.
    3. That eviction of a plan-review marker stops `require-routing-read.sh` enforcing until the next `activate`. A Claude Code resume inside the marker's 60-minute idle window keeps the marker and keeps enforcing, unless its repoint fails, which leaves Claude Code on the same bare `kill -0`.
    4. If only Cursor keeps the id, item 2 leaves Cursor looser than Claude Code for each gate that grants a bypass.
    5. When a root or other-user process holds the old process id, `status` keeps the marker and prints it live while it is within 60 minutes of its last touch, and gates still evict it.
    6. If a Cursor resume takes a new id while a Claude Code resume keeps the old one, Cursor never reads the leftover plan-review marker, so `require-routing-read.sh` does not enforce there until the next `activate`. Claude Code keeps enforcing until a gate check evicts the marker, which after a resume past the marker's idle window is the first check.
- **`sessions/` registrations:** no Cursor IDE or CLI process registers in `sessions/`, because the session hooks decline an untranslated Cursor payload.
  - Whether a repo's `.claude/settings.json` `env` block can set `CLAUDECODE` for Cursor's hooks is unobserved. If it can, the import's copies of the session hooks decline only where the host walk finds a host, so a copy whose walk returns no host name or fails still writes its entry.
  - A written entry clears once the registered process exits, because the start-time check then rejects it, and no runtime check flags it in between.
  - The decline keys on the payload's shape, so it applies with or without the adapter installed. Without it, `marker.sh` run from an agent Shell call has no identity, because the session id that gives one is exported only under the adapter.
  - Nothing prunes `sessions/`, so an entry from an earlier checkout stays until its process exits.
- **`nudge-handoff-near-context-cap.sh --check`:** it reads `sessions/<pid>` through a walk of its own and finds no entry for a Cursor or CLI process, so under the adapter it prints `cannot-resolve`. That is a gap, not a deny.
- **Credential redaction:** `redact-credential-values.sh` runs but redacts no tool output under Cursor, because Cursor accepts a replacement tool output for `MCP:` tools only and the hook's matcher, which Claude Code's registration also uses, selects no MCP tool in either harness. A fault in the MCP arm of `gate-credential-output.sh` therefore loses no Claude Code behavior. The Credential output bullet of "Self-protection and credential exposure" is the adapter's own redaction, and its limits are the next entries.
- **The credential scripts' postToolUse arms are informational:** a call whose output passed without the gate's verdict leaves MCP output unredacted, or Shell or Grep output with no detection context. The arms' bounds and log gaps:
  - A `tool_output` that does not decode to a JSON object gets no replacement, because the arm has none to send.
  - A replacement past the shim's 1,048,576-byte hook-output cap is dropped, so a `tool_output` over about 1 MiB with a credential-shaped value in it passes unredacted.
  - The shim's `context` lines under the `credential-output` label can include MCP replacements, for an `MCP:` tool whose name holds `Shell` or `Grep`, because that entry's matcher is unanchored.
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
- **The size bound on a fail-closed gate entry that reads a Shell command or a beforeReadFile `content`:** a read whose `content` is large enough, or a command long enough or split into enough fragments, can take a deny in place of the gate's verdict, because such an entry denies a check that does not finish within its bounds. No size is named, because no run checks these entries' timing on a large command or `content`.
- **Protections that do not run:** an entry that `claude/.claude/scripts/cursor-adapter/parity-exceptions.json` lists as `pending-phase`, `unsupported` or `declined` is not carried through the adapter. That holds for a registration, a `permissions.deny` entry and an adapter gate. The Limitations list of the `cursor-adapter/` entry in `docs/scripts.md` § "Script reference" names the shim's own limits, among them the subagent bars and the `stop` and `subagentStop` deny.
- **What the reports cannot see:**
  - `status` cannot tell a Cursor that stopped loading `hooks.json` from a Cursor you did not use.
  - The sessionStart check lives in the file it checks, so removing that file or that entry silences it.
  - `status`'s flags are known to trip without a fault. The log-rotation flag can trip during one long healthy conversation, and each flag says what to do.
