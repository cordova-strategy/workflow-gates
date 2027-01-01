---
name: repo-relocation
description: "Walk one machine through relocating the live claude-config checkout: an ordered checklist with a check before and after each step, ending at the after-move checks. Runs only when the engineer asks."
---

# Repo relocation

This skill holds the order and the checks. Everything else is in `docs/repo-relocation.md`, `docs/agent-branch-records.md` § "Setup" and the `docs/scripts.md` import entry, which the steps cite. No step deletes the old copy.

## Rules

- Run only when the engineer asks. Never run a step marked Engineer: hand it over. Never edit `~/.claude/transcript-config-dirs` or run `git worktree prune`.
- Every path you run or hand over is absolute, with `~` expanded and no trailing slash, and is single-quoted (`<home>` is the expanded home). Refuse a path holding a single quote or a newline.
- Compare two paths, the manifest's value included, only in canonical form, `( cd '<path>' && /bin/pwd -P )`. For a path that does not exist yet, use the canonical parent plus the last name. Test containment with a trailing `/` on both sides.
- A step that a hook or permission rule denies stops the runbook. Report the denial verbatim with the gate or rule that gave it, show the command as refused, and let the engineer decide after reading the reason.
- Account forms: `~/.claude` is reached as `env -u CLAUDE_CONFIG_DIR <command>`, and any other account dir as `CLAUDE_CONFIG_DIR='<dir>' <command>`.
- Read `docs/repo-relocation.md` § "Re-linking and recovery" before the first hand-over, and build each hand-over from its rules with literal canonical paths. Copy none of its gate text here. End every relocate line with the start tail. Hand over the gate on its own to end step 1's hand-over, under `~/.claude` and into `<live>`, and otherwise only at step 2's fix of a dir other than `~/.claude` when `~/.claude` needed none. Fill `<account dir>` per step.
- Put each hand-over's shell lines in two files in a new `mktemp -d /tmp/relocate.XXXXXX` directory, `<hand-over dir>`:
  - `start` holds the gate from `docs/repo-relocation.md` § "Re-linking and recovery", rule 1.
  - `handover` holds its commands joined by ` && `, ending in the start tail when it has one. Step 5's rename keeps its own line before them.
  - The start tail is ` && source '<hand-over dir>/start'`, and the gate on its own is `source '<hand-over dir>/start'`.
  - Put no `exit` or `set -e` in either file: the engineer's own shell runs both.
  - Give manual acts as chat text, and put only the commands after the last one in `handover`.
  - Hand over `source '<hand-over dir>/handover'`, and show both files as read back from disk.
- Every hand-over opens with the hand-over lead:
  1. quit every Claude Code session, and run what follows from a plain terminal;
  2. when no session starts, start none by hand;
  3. do what the run's last lines say: run the same line again, or run the command they end with, followed by ` && source '<hand-over dir>/start'`;
  4. if those lines do not settle it, read `docs/repo-relocation.md` § "Re-linking and recovery" in `<dir>`'s copy, or in the old path's copy when nothing moved.

## Resume entry

Every invocation starts here. `<live>` is the checkout `~/.claude-config-source` names, `<peer>` the peer clone's path, `<destination>` where the live checkout ends, and an account dir is `~/.claude` or any other Claude Code config dir the engineer names.

1. Ask for `<peer>`, its path before any rename aside, or none. With a peer, check now that the session's repository is `<live>`: `git rev-parse --path-format=absolute --git-common-dir` in the session's own directory, with no `-C` and never from `<live>` in its place, must print `<live>` plus `/.git` in canonical form. If not, stop before the other questions and have the engineer start a session from a tree of `<live>`, because the import takes the live checkout from its working directory. With no peer, no step reads the session's directory.
2. Ask for `<destination>`, with `<peer>` as the default.
3. Ask for every config dir besides `~/.claude` whose `settings.json` or `hooks` links into a checkout of this repo. "None" is complete. Name each `~/.claude/transcript-config-dirs` entry that answer left out and ask whether it is one. Check that each is an existing directory with a `settings.json` entry, using `[ -e ]` or `[ -L ]`, so a dangling link passes and step 6 routes it. A failure stops the entry: name it, and recheck after the engineer acts. Never search the home directory for more.
4. For each account dir, read whether `~/.claude/transcript-config-dirs` lists it, and where the dir, its `settings.json`, its `hooks` and, for a dir other than `~/.claude`, its `skills/repo-relocation/SKILL.md` resolve. Read each with `python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' '<path>'`, and read `hooks` through `hooks/_lib.sh` so a folded and an unfolded `hooks` read alike. Every phase runs these reads.
5. Derive the phase from the manifest and whether `<peer>` and `<peer>.aside` exist, with no other check. State the phase and the manifest path that decided it before any step runs.
6. Before any hand-over after the move in step 5, ask which account dir this session itself runs under, which is not the question step 5 asks about the next session. With `~/.claude` as the only account dir, skip the question. Otherwise ask with no default, and offer only `~/.claude` and the dirs whose `settings.json` and `skills/repo-relocation/SKILL.md` the reads found resolving into the canonical `<destination>`. Say that any other dir would resolve nowhere or into the old copy.

Phases:

- **Before step 5**: the manifest names an existing path other than `<destination>`, and the renamed phase does not hold. Ask the engineer to confirm that the checkout is still to move from the manifest's path to `<destination>`.
  - Yes, as on a first run or with a leftover `<peer>.aside` and the peer in place: run step 2 in full, whose first check is step 1's postcondition, step 3 skipping what its `--check` shows done, and step 4.
  - No, as after a finished stay-in-place move, an undo or a `<peer>.aside` answer for `<peer>`: re-ask `<peer>` and `<destination>`, say that a `<destination>` answer of the manifest's path continues after a finished move, and derive the phase again.
- **Renamed, not moved**: the manifest names an existing path other than `<destination>`, nothing exists at `<peer>`, and `<peer>.aside` exists. For `<destination>` equal to `<peer>`, run step 2 reading the peer at `<peer>.aside`, then step 5 with its block re-handed, whose guarded rename then does nothing. Steps 3 and 4 do not run, and step 5's aside-absent check is the only check of step 5 this phase skips. For any other `<destination>`, stop and say to keep `<peer>` as the destination or rename `<peer>.aside` back first. In both cases step 4's import would refuse `no-peer`.
- **Manifest path missing**: hand over `--repair` per the trigger in step 6, with the start tail.
- **Step 6**: the manifest names `<destination>`. A later phase never reruns the import, which would refuse `no-peer` after the rename and `same-repo` after a move onto `<peer>`.

## Steps

1. Engineer: under the hand-over lead, run `git -C '<live>' pull --ff-only` on `<live>`'s default branch, then `env -u CLAUDE_CONFIG_DIR '<live>/install.sh'`, which brings in `import-peer-worktrees.sh` and updates the installed `relocate-claude-config`.
2. Agent, the checks before the move:
   - Show the path-keyed-state notice, `docs/repo-relocation.md` § "State keyed by path", and suggest the engineer review and push each in-flight branch first.
   - Check that `cmp '<home>/.local/bin/relocate-claude-config' '<live>/claude/.claude/scripts/relocate-claude-config.sh'` matches, that the manifest names `<live>` and, when a peer exists, that `[ -e '<home>/.claude/scripts/import-peer-worktrees.sh' ]`. This is step 1's postcondition. A failure stops: the engineer runs step 1's hand-over again.
   - Show each account dir's entry reads, listing included. For each unlisted dir other than `~/.claude`, point at `docs/repo-relocation.md` § "Re-linking and recovery" on what listing does, and at `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file". The engineer chooses per dir.
   - Stop when an account dir's canonical form is at or under the canonical `<live>` or `<peer>`, and name it: its runtime state sits inside that checkout. Script no moves for it. Its one hand-over:
     - A dir that is a link: replace the link with a real directory, and move into it the untracked content the folded directory holds. Remove the link with plain `rm '<linked dir>'`, with no `-r` and no trailing slash. `<linked dir>` is the account dir's own path as the resume entry collected it, `<home>/.claude` or the dir as named, never its canonical form and never the start gate's `<dir>`, so the rule to build hand-overs with literal canonical paths does not apply to it.
     - Any other such dir has no link to replace: the engineer moves it outside both checkouts and points whatever names it at the new path.
     - Another fixed dir is re-linked from `<live>` with whatever linked it first.
     - End with `--repair '<live>'` and its start tail, with `<account dir>` as `<home>/.claude`, when `~/.claude` was fixed, because `--repair` leaves each untracked entry the engineer did not move unlinked in the checkout and prints a line naming it and where its content is. End with the gate on its own, under `~/.claude` and into `<live>`, when it was not.
3. Agent, optional archive setup:
   - Ask whether to set it up, showing with the question the opening paragraph of `docs/agent-branch-records.md`, which says what the key copies and that it defaults off. Skip is the default, and a skip goes on to step 4.
   - On yes, run `docs/agent-branch-records.md` § "Setup" step 1, its `--check`, once per account dir in that dir's form, with `'<home>/.claude/scripts/setup-branch-records-archive.py'`, and show each result under the dir's path. A run that prints no `Account:` line and no line starting `setup-branch-records-archive.py:` did not start: report it and stop.
   - The engineer chooses the accounts, and you pre-select none. For each, follow `docs/agent-branch-records.md` § "Setup" from step 2 in that account's form. Run each real run as one Bash call with `timeout` 600000, because no call in the script is time-capped, and show its output.
4. Agent, only when a peer exists:
   - Stop when the canonical `<peer>` equals the canonical `<live>`, or is an ancestor or a descendant of it.
   - Relay that the script's own git calls write nothing in the peer, but git may run commands the peer's attributes and config name.
   - Run `'<home>/.claude/scripts/import-peer-worktrees.sh' '<peer>'` from the session's directory as one Bash call with `timeout` 600000.
   - Output without the `Import: complete` line stops the step. When its last line starts `import-peer-worktrees.sh: `, show it verbatim, and for the token `origin` point at the bullet on setting one clone's `origin` URL in `docs/repo-relocation.md` § "Importing a peer clone's worktrees".
   - When the output holds a report line, or its last line does not start `import-peer-worktrees.sh: ` as after a killed run, relay the `docs/scripts.md` import entry's list of what a rerun cannot finish, an unfinished live worktree and stale `*.lock` files included. Removing a lock is the engineer's act, after confirming that no git process runs in `<live>`.
   - Show the report. For each branch the live checkout already holds at the peer worktree's own path, say, only when `<destination>` is `<peer>`, that the live tree takes the peer's ledger rows and diff-size override after the move. On that branch's `; agent-reviews copied` note, also say that the live tree took the peer's `agent-reviews/` files.
   - Name each report item that `docs/repo-relocation.md` § "Importing a peer clone's worktrees" gives a carry route for, and relay the route. A `; live worktree unfinished` note takes the import entry's fix. Acknowledging an item leaves its work in the old copy. Each route's commits, merges, fetches and pushes are the engineer's acts, made during this step, because after a rename `git` must never run in the peer's linked worktrees. A rerun adds no worktree for a branch already imported.
   - The step ends when the engineer acknowledges each item any run in this step printed, because a rerun can drop an earlier run's item. When an earlier session ran the import, say that its items are not shown again and that `docs/repo-relocation.md` § "Keeping the old copy" `diff -r` check still covers the review copies.
5. Agent, then engineer:
   - Refuse a `<destination>` whose canonical form is inside the canonical `<peer>`. One that contains `<peer>` already exists, so the move refuses it.
   - Only when `<destination>` is `<peer>` is the peer renamed aside, and then `<peer>.aside` must not exist. Otherwise the peer stays in place.
   - Alternates stop: read `objects/info/alternates` under the canonical manifest path's `.git` or under `--git-common-dir`, never under `--git-dir`. When the file exists, stop, show it and relay the import entry's alternates paragraph. Go on only when the engineer says it names no path in `<peer>`.
   - Only after that stop passes, name each account dir whose `settings.json` or `hooks` the reads found resolving into the canonical `<peer>`. After a rename and move it runs from the survivor. When the peer stays, the engineer re-links it from `<destination>` after the move with whatever linked it first, because the move skips a link that still resolves, and step 6 rechecks it.
   - Ask which account dir the step-6 session starts under, with `~/.claude` as the default. Offer `~/.claude`, a listed dir whose `settings.json` resolves into the canonical `<live>` and, when renaming, one whose `settings.json` resolves into the canonical `<peer>`. Offer a dir other than `~/.claude` only when its `skills/repo-relocation/SKILL.md` resolves into the same checkout as its `settings.json`, because the start tail checks both. Say that any other dir would resolve nowhere or into the old copy.
   - Hand over the lead, then these items:
     - wait to run the hand-over as `docs/repo-relocation.md` § "Per-machine procedure" says;
     - run `chflags nouchg` first on either checkout the engineer set the macOS hardening flag on, because the flag blocks the rename and the move;
     - when renaming, note that a move refused or failed after the rename leaves the peer at `<peer>.aside`.
   - Then write this block to `handover`, with the canonical `<destination>`, so the manifest the move writes is canonical. Include its first line only when renaming. Its `[ -e '<peer>.aside' ] ||` guard keeps a second `source` from renaming the live checkout:

     ```
     [ -e '<peer>.aside' ] || mv '<peer>' '<peer>.aside'
     env -u CLAUDE_CONFIG_DIR '<home>/.local/bin/relocate-claude-config' '<destination>' <start tail>
     ```

6. Agent, in a new session under `<destination>`:
   - Read `'<home>/.claude-config-relocate.log'`, and judge by the last run in it that names `<destination>` and is not `state=unchanged`. One ending in an earlier second than `~/.claude-config-source`'s last write counts as no such run. Take no command from the log.
     - It finished when its end line has the start line's pid, `exit=0` and `state=done`. Show the engineer that run's lines, since exit 0 can leave things undone.
     - Any other end line, or none, means it did not finish. Show its lines, point at `docs/repo-relocation.md` § "Re-linking and recovery" for the cause they or its output name, then hand over `--repair` in the trigger's form. Route no failed run yourself.
     - With no log or no such run, ask whether a relocate run printed `Done.` since the move. Treat an unconfirmed run as one that did not finish.
   - Scan for dangling links: `find -H '<scanned dir>' -type l ! -exec test -e {} ';' -print -exec readlink {} ';'` over `~/.claude`, `~/.local/bin` and each listed dir.
   - `--repair` trigger: "Run `env -u CLAUDE_CONFIG_DIR '<home>/.local/bin/relocate-claude-config' --repair '<destination>'` when `~/.claude-config-source` names a path that does not exist, or when the scan finds a dangling link whose text ends in `/claude/.claude/<p>`, `/claude/.local/bin/<p>` or `/claude-skills/<p>`, where `<p>` is the link's path below the scanned dir and that same package path exists under `<destination>`." Hand it over with the start tail, and never with the old copy or a path inside it as the path. Report any other dangling link and leave it, because `--repair` would not restore it.
   - Check each account dir, as the entry read it, two ways, name each that fails and re-read it after the engineer acts:
     - Step 2's containment test, which a dir first named now never met. A dir that fails takes step 2's fix.
     - Its `settings.json` and `hooks` resolve under the canonical `<destination>`. A link that dangles takes the route in `docs/repo-relocation.md` § "Re-linking and recovery": list the dir, then `--repair`. A link that still resolves into another copy was skipped by the move, and the engineer re-links it from `<destination>` with whatever linked it first.
   - Marketplace check: run `claude plugin marketplace list --json` for each account dir in its form, `~/.claude` included. Offer `register-marketplace` for every account dir whose list holds a `claude-config` entry at a path other than the canonical `<destination>`, and for `~/.claude` also when its list holds no `claude-config` entry, because the move may have skipped or failed registering. Say first that when the registered path differs it repoints this repo's marketplace in place, then that it registers the account's declared GitHub marketplaces and installs each missing enabled plugin whose marketplace is registered, at user scope. Run it as `<account form> '<home>/.local/bin/register-marketplace'`, one Bash call with `timeout` 600000, only for the accounts the engineer chooses. Report a run that exits non-zero or is killed and rerun it if the engineer chooses. Show its output, which names each enabled plugin as installed, already installed or skipped, and rerun the check, which passes when the list holds a `claude-config` entry and each such entry's path is the canonical `<destination>`. When the recheck fails, name each dir that fails with the path its list holds, or none, and re-read its list after the engineer acts. A run that printed `nothing to register` found no resolving `settings.json` in that dir, which the account check above routes.
   - Close with three pointers, none a hand-over: the per-project directory copy in `docs/repo-relocation.md` § "State keyed by path", each `transcript-config-dirs` entry, which keeps its effects until the engineer removes it, and `docs/repo-relocation.md` § "Keeping the old copy". The runbook ends here.
