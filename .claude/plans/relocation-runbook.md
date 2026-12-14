# Relocation runbook for stow users

## Context

Goal: give every stow user a self-contained, agent-executable runbook for relocating the live `claude-config` checkout once per machine, including optional branch-records archive setup, without putting the runbook in the README.

Ask: (carried from a handoff) "Yeah, start PR3 now." (carried from a handoff) "I'm moving all accounts." (carried from a handoff) "I need to take live work trees from both Claude config and workflow gates and merge them." (carried from a handoff) "I need to do it on 3 different machines, just me. So let's plan on doing that." (carried from a handoff) "I think that you should have a runbook for managing this, or if you already have one, you should update it. And like it needs steps basically, because I need to do this on every single machine, and I need to have this runbook for stowed users as well."

Why now: `relocate-claude-config` (PRs #1559, #1590, #1624) is merged, so the move itself is supported. What is missing is the ordered procedure around it. Today the only procedure is the README "Repo relocation" section, which is a script reference, not a per-machine checklist. It also omits the path-keyed review-ledger and marker state, the peer clone, and the order of the steps.

Intended outcome: one runbook an agent can execute step by step on each machine, with a check before and after every step. The steps that must run from a plain terminal with every Claude session quit are marked as the engineer's, and the agent hands them over with exact commands. The README keeps one pointer line.

Decisions the engineer stated, quoted in the rows below:
- The README keeps a one-line pointer (row34).
- The surviving checkout ends at the peer clone's current path, on every machine (row35, row42). The plan treats that path as the default `<destination>`, and a user with no peer clone chooses their own.
- The reviewer's cut list for the skill's checks is approved (row38).
- The engineer wants the archive key on, on their own machines, for one account they named. They have not decided about their other accounts (row39, row48).
- The runbook has no deletion step (row47).
- A permanent integration test for the move behavior is a follow-up, not part of this PR (row49).
- The archive setup gets an account selector (row40).
- Archive setup is opt-in for other stow users, with skip as the default (row41).

Not decided: a README-versus-docs altitude rule. The engineer said they have not written it (row4).

## Approach

This PR, PR 3, is the last of three. It moves the README's "Repo relocation" section into a new `docs/repo-relocation.md`, changing only its headings and links, and leaves one pointer line in the README (row34, row29). It adds a name-only `/repo-relocation` skill that walks one machine through an ordered checklist (row2, row30). Each step has a check before and after it, so a rerun on a half-done machine skips the finished steps. The checklist ends after the after-move checks and keeps the peer clone's old copy. The doc says what deleting that copy loses and when deleting it is unsafe (row47, row50).

The skill's multi-step work runs through two scripts, each merged in its own PR (row17, row27, row28):

- PR 1 (#1679) added `setup-branch-records-archive.py`, which sets up one account's archive per run and turns that account's key on. `docs/agent-branch-records.md` § "Setup" is its agent procedure (row3, row18, row31, row40, row61).
- PR 2 (#1699) added `import-peer-worktrees.sh`, which brings each worktree of a second clone of this repo (a *peer clone*) into the live checkout. It serves the Ask's "take live work trees from both ... and merge them" (row25).

The skill and doc rely on the two scripts only through what their own docs and tests state, and defer to those docs rather than restating them (M4). This PR also makes the import's one fetch pass `--no-auto-maintenance`, with a test, so no background git maintenance the import started is still writing the live checkout when the move runs (row58, row60). The skill never runs a step marked as the engineer's. It hands each one over under one set of session-start rules, which the doc states once and every hand-over cites (M3).

Three rules hold in every step (M2):

- Every path the skill runs or hands over is absolute, with `~` expanded and no trailing slash, and is single-quoted. The skill refuses a path holding a single quote or a newline.
- Every equality or containment check between two paths compares the canonical form of both sides, the manifest's value included (row66):
  - The canonical form is what `( cd '<path>' && /bin/pwd -P )` prints (row70). The subshell leaves the session's own directory where it was, which the common-dir check and the import both read.
  - For a path that does not exist yet, it is the canonical parent plus the last name.
  - A containment check compares with a trailing `/` on both sides.
- A step that a hook or permission rule denies stops the runbook. The skill reports the denial verbatim with the gate or rule that gave it, and shows the command as refused, not as the next step. The engineer decides after reading the reason.

The per-machine order (M3). `<live>` is the checkout `~/.claude-config-source` (the manifest) names, `<peer>` is the peer clone's path, and `<destination>` is where the live checkout ends. An *account dir* is `~/.claude` or any other Claude Code config dir the engineer names at the resume entry.

The relocate script carries `~/.claude` and every listed account dir: it re-stows `~/.claude` and re-points each account dir that `~/.claude/transcript-config-dirs` lists (row51). An unlisted dir keeps its links into the old path until it is listed and `--repair` runs (`README.md:507` today). Step 6's account check names any account left on the old copy.

Step 2's stop concerns only an account dir that itself sits inside a checkout, in one of two forms (row96):

- a link into a checkout's `claude/.claude`, the legacy tree-folded layout;
- more rarely, a real directory inside a checkout.

An account dir that is a real directory outside both checkouts, the layout `install.sh` makes (`README.md:94`), passes step 2's stop with no fix.


1. Engineer: pull the live checkout's default branch and run `./install.sh`, which brings in the skill and both scripts and updates the installed `relocate-claude-config`.
2. Agent, at the gate:
   - Show the notice, which is the doc's § "State keyed by path", its archive bullet included (row9). Suggest the engineer review and push each in-flight branch first.
   - Check the prerequisites (M2): the `cmp` and the manifest read. The session's directory was checked at the resume entry, when a peer exists.
   - For each account dir the resume entry collected, show the entry's reads: whether `~/.claude/transcript-config-dirs` lists it, and where the dir, its `settings.json` and its `hooks` resolve.
   - An account dir whose canonical form is at or under the canonical `<live>` or `<peer>` stops the step, and the skill names it (row63). Its runtime state sits inside that checkout (`.gitignore:130-162`). The skill hands over no scripted moves for it (row93, row104). Its one hand-over (M3):
     - A dir that is itself a link takes the relocate script's own fix (`relocate-claude-config.sh`, the message naming "the legacy tree-folded form"): replace the link with a real directory, and move into it the untracked content the folded directory holds. The skill leaves out that message's "Outside a Claude Code session" clause, because the hand-over lead already carries it. The skill adds one clause: remove the link with plain `rm '<linked dir>'`, with no `-r` and no trailing slash, as `docs/agent-branch-records.md:31` words the same removal. `<linked dir>` is the account dir's own path as the resume entry collected it, `<home>/.claude` or the dir as named, never its canonical form and never the start gate's `<dir>`. A trailing slash makes `rm` act on the directory the link names, which is the checkout's copy of the account's state (row104, row113, row115, row117).
     - Any other such dir has no link to replace. The engineer moves it outside both checkouts and points whatever names it at the new path.
     - Another fixed dir is re-linked from `<live>`, with whatever linked it first. The listing pointer below applies when it is unlisted (`README.md:507` today).
     - The hand-over ends with `--repair '<live>'` and its start tail when `~/.claude` was fixed, and with the gate on its own, under `~/.claude` and into `<live>`, when it was not. `--repair` leaves each untracked entry the engineer did not move in the checkout, unlinked, and prints a line naming it and where its content is (row109, row113).
   - For each unlisted dir other than `~/.claude`, point at the doc's moved text on what listing it does and what leaving it unlisted does (`README.md:469-470, 507` today; `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file"). The skill restates neither.
   - The engineer chooses per dir. The agent never edits `~/.claude/transcript-config-dirs` (row8).
3. Agent, optional: ask whether to set up the branch-records archive, showing with the question the doc's opening paragraph, which says what the key copies and that it defaults off (`docs/agent-branch-records.md:3`, row108). The default is skip, and the skill proceeds on a skip (row41). On a yes:
   - Run § "Setup" step 1, its `--check`, once per account dir in that dir's form (M2), and show each result under the dir's path. A run that prints no `Account:` line and no line starting `setup-branch-records-archive.py:` did not start: the skill reports it and stops (row61).
   - The engineer chooses which accounts to set up, and the skill pre-selects none (row40). For each chosen account, the skill follows § "Setup" from step 2, in that account's form. That section owns the folder choice, the exclusion confirmation, the real form for each `Root:` line, the `Account:` and `Root:` checks and every stop.
   - Each real run is one Bash call whose `timeout` is the tool's 600000 ms maximum, because no call in the script is time-capped (row61).
   - Show each real run's output. A run that ends through the script's own handlers, a caught signal included, prints a stderr line saying the key may be on and how to turn it off (`setup-branch-records-archive.py:167-173`, row115). A killed run that prints no such line is § "Setup" step 6's interrupted run, which the skill already follows, so the skill adds no line for it (row117).
4. Agent, only when a peer clone exists:
   - Check that the canonical `<peer>` is not the canonical `<live>`, an ancestor of it or a descendant of it. A hit stops the step.
   - Before the run, relay the import entry's trust sentence: the script's own git calls write nothing in the peer, but git may run commands the peer's attributes and config name (row62).
   - Run `import-peer-worktrees.sh '<peer>'` as one Bash call whose `timeout` is the tool's 600000 ms maximum, so the call's bound covers the whole run (row55).
   - Output without the `Import: complete` line stops the step (M4).
     - When the last line starts `import-peer-worktrees.sh: `, the skill shows it verbatim. For the `origin` token, it points at the doc's bullet on setting one clone's `origin` URL.
     - The skill relays the import entry's list of what a rerun cannot finish, an unfinished live worktree and stale `*.lock` files included. It relays that list only when either holds:
       - the output holds a report line;
       - the output's last line does not start `import-peer-worktrees.sh: `, as with a killed run.
     - Removing a lock is the engineer's act, after confirming that no git process runs in `<live>`.
   - Show the report. For each branch the live checkout already holds at the peer worktree's own path, say that the live tree takes the peer's ledger rows and diff-size override after the move (row54). On an `; agent-reviews copied` note, say that it also took the peer's `agent-reviews/` files.
   - Name each report item that the doc's § "Importing a peer clone's worktrees" gives a carry route for, and relay that route. The doc keys each route by the report's own words, so the skill keeps no list of item kinds of its own. A `; live worktree unfinished` note takes the import entry's fix.
   - Acknowledging an item leaves its work in the old copy.
   - Each route's commits, merges, fetches and pushes are the engineer's acts, as removing a lock is.
   - The engineer makes any fix in the peer during this step, because after a rename git no longer works in the peer's linked worktrees (M3). A rerun adds no worktree for a branch already imported.
   - The step ends when the engineer acknowledges each item any run in this step printed, because a rerun can drop an earlier run's item (`docs/scripts.md` import entry). When an earlier session ran the import, the skill says that session's items are not shown again, and that § "Keeping the old copy"'s `diff -r` check still covers the review copies.
5. Agent, then engineer:
   - Refuse a `<destination>` whose canonical form is inside the canonical `<peer>`. One that contains `<peer>` already exists, so the primary form refuses it (row7).
   - Only when `<destination>` is `<peer>` is the peer renamed aside, and the skill then checks that `<peer>.aside` does not exist. Otherwise the peer stays in place.
   - The alternates stop (row62):
     - Read `objects/info/alternates` under the canonical manifest path's `.git` or under `--git-common-dir`, never under `--git-dir`.
     - When the file exists, stop, show it and relay the import entry's alternates paragraph.
     - Go on only when the engineer says the file names no path in `<peer>`.
   - Only after the alternates stop passes does the skill name and ask what follows, so a stop discards no answer.
   - Name each account dir whose `settings.json` or `hooks` the resume entry's reads found resolving into the canonical `<peer>`, whatever its listing answer:
     - After a rename and move, it runs from the survivor.
     - When the peer stays in place, the engineer re-links it from `<destination>` after the move, with whatever linked it first, and step 6 rechecks it. The move skips a link that still resolves, so it stays on the old copy until then (row51).
   - Ask which account dir the step-6 session starts under. The default is `~/.claude`. The skill offers only a dir the move leaves resolving into `<destination>`:
     - `~/.claude`;
     - a listed dir whose `settings.json` the entry's reads found resolving into the canonical `<live>`;
     - when renaming, a dir whose `settings.json` the entry's reads found resolving into the canonical `<peer>`.

     It offers a dir other than `~/.claude` only when the entry's read of its `skills/repo-relocation/SKILL.md` resolves into the same checkout as its `settings.json`, because the start tail checks both (M3). The skill says that any other dir would resolve nowhere or into the old copy.
   - Hand over M3's block with the hand-over lead and step 5's two lead items, with the canonical `<destination>`, so the manifest the move writes is canonical (row66).
6. Agent, in a new session under `<destination>`:
   - Ask whether a relocate run printed `Done.` since the move, which every session the start tail starts follows (row69).
     - When the engineer cannot confirm one, point at the doc's § "Re-linking and recovery" for the cause that run's output named. Then hand over `--repair` in the trigger's form, with the start tail (M3). M3 says why the skill routes no failed run itself.
   - Run the dangling-link scan, and hand over `--repair` when M3's trigger fires, in the trigger's own form.
   - Check each account dir, as the resume entry read it, two ways. Name each dir that fails either check, and re-read it after the engineer acts:
     - Step 2's containment test: the dir's own canonical form must not lie at or under the canonical `<destination>`. A dir that fails takes step 2's fix.
     - Its `settings.json` and `hooks` must resolve under the canonical `<destination>`. For one that fails:
       - a link that dangles takes the doc's route: list the dir, then `--repair` (`README.md:507` today);
       - a link that still resolves into another copy was skipped by the move (row51), and the engineer re-links it from `<destination>` with whatever linked it first.
   - Run the marketplace check: `claude plugin marketplace list --json` for each account dir other than `~/.claude`, in that dir's form. For each account whose list holds a `claude-config` entry, ask whether to run `register-marketplace`, and run it, in that dir's form, only for the accounts the engineer chooses. Before asking, say what it does: it registers this repo's marketplace again, registers the account's declared GitHub marketplaces and installs each enabled plugin at user scope (row52).
     - Each run is one Bash call whose `timeout` is the tool's 600000 ms maximum.
     - The skill reports a run that exits non-zero or is killed, and reruns it if the engineer chooses.
     - Show its output, which names each plugin it installed, and rerun the check.
   - Close with four pointers, none a hand-over:
     - re-running `env -u CLAUDE_CONFIG_DIR '<destination>/install.sh'` from a plain terminal with every Claude Code session quit, without which `~/.claude` stays without the plugins the move uninstalled;
     - the per-project directory copy in the doc's § "State keyed by path";
     - each `transcript-config-dirs` entry, which keeps its effects until the engineer removes it;
     - the doc's § "Keeping the old copy".

   The runbook ends here (row47).

The skill starts every invocation at its resume entry. The entry collects the answers and reads that every step uses, then derives the phase:

- It asks for `<peer>`, the peer clone's path before any rename aside, or none.
  - When a peer exists, it checks at once that the session's repository is `<live>`, because the import takes the live checkout from its working directory (row62). It runs `git rev-parse --path-format=absolute --git-common-dir` in the session's own directory, with no `-C`, and the canonical form of what it prints must be the canonical `<live>` plus `/.git`.
  - When that check fails, the entry stops before its other questions, and the engineer starts a session from a tree of `<live>`. With no peer, no step reads the session's directory, so the check does not run.
- It asks for `<destination>`, with `<peer>` as the default (row35).
- It asks for every config dir on the machine besides `~/.claude` whose `settings.json` or `hooks` links into a checkout of this repo. "None" is a complete answer (row110).
  - Name each `~/.claude/transcript-config-dirs` entry the answer left out, and ask whether it is such a config dir on this machine.
  - Check that each is an existing directory with a `settings.json` entry, tested with `[ -e ]` or `[ -L ]`. The `[ -L ]` test passes a link that dangles, because step 6's account check routes it. One that fails stops the entry, and the skill names it and rechecks after the engineer acts.
  - Never search the home directory for more.
- For each account dir, `~/.claude` included, it reads whether `~/.claude/transcript-config-dirs` lists it, and where the dir, its `settings.json`, its `hooks` and, for a dir other than `~/.claude`, its `skills/repo-relocation/SKILL.md` resolve.
  - It reads `hooks` through `hooks/_lib.sh`, as step 6's account check does, so a folded and an unfolded `hooks` read alike (M3).
  - Every phase runs these reads, so step 5's naming and offers and step 6's account check never rest on an earlier session's reads.
- It derives the phase from checks alone: the manifest and whether `<peer>` and `<peer>.aside` exist. It runs no archive check, which step 3 runs only after a yes (row110).
- Before any step runs, it states the phase it derived and the manifest path that decided it.

The phases:

- **Before step 5.** The manifest names an existing path other than `<destination>`, and the renamed state below does not hold.
  - The entry asks the engineer to confirm that the checkout is still to move, from the manifest's path to `<destination>`. The states that land here:
    - where the move is still to come, so the engineer confirms:
      - a first run;
      - a leftover `<peer>.aside` with the peer still in place, which step 5's check names;
    - where the engineer answers no:
      - a finished stay-in-place move;
      - an undo;
      - a `<peer>.aside` answer for `<peer>`.
  - On a no, the entry:
    - re-asks `<peer>` and `<destination>`;
    - says that a `<destination>` answer of the manifest's path continues after a finished move;
    - derives the phase again.
  - What the phase runs:
    - step 2 in full, its stop included, because this phase and the renamed one start there;
    - step 3 skips what its `--check` shows done;
    - step 4 reruns the import.
- **Renamed, not moved.** The manifest names an existing path other than `<destination>`, nothing exists at `<peer>`, and `<peer>.aside` exists.
  - When `<destination>` is `<peer>`, the entry starts at step 2, reading the peer at `<peer>.aside`, and re-hands step 5's hand-over, whose guarded rename line then does nothing. This phase skips only step 5's aside-absent check.
  - For any other `<destination>`, the entry stops and says to keep `<peer>` as the destination or to rename `<peer>.aside` back first, because step 4's import would refuse `no-peer` (row62).
- **Manifest path missing.** The manifest names a path that does not exist: hand over `--repair`, per M3's trigger, with the start tail.
- **Step 6.** The manifest names `<destination>`: step 6, starting with its `Done.` question.

A later phase never reruns the import, which would refuse: `no-peer` after the rename, and `same-repo` after a move onto `<peer>` (row62).

The entry asks only for facts no check can supply:

- `<peer>`;
- `<destination>`;
- the account dirs;
- in step 6, whether a relocate run printed `Done.`;
- before any hand-over after step 5, which account dir this session runs under. That answer fills the start gate, and step 5's answer stayed in the earlier session (M3).
  - When `~/.claude` is the only account dir, the entry skips the question and uses `~/.claude`.
  - Otherwise it asks with no default, because a step-6 session runs under whichever account step 5 chose. It offers only `~/.claude` and the dirs whose `settings.json` and `skills/repo-relocation/SKILL.md` the entry's reads found resolving into the canonical `<destination>`.

**What PR 3 reads from the two merged scripts.** PR 1 (#1679) and PR 2 (#1699) have merged, and each item below cites the docstring, doc or test that states it (row61, row62). The skill and doc name nothing else of either script. For everything else they defer to `docs/agent-branch-records.md` § "Setup" and the `docs/scripts.md` import entry.

- `~/.claude/scripts/setup-branch-records-archive.py`, run in an account dir's form (M2):
  - The skill runs the script only through § "Setup", which owns its forms and the rules around them (`docs/agent-branch-records.md:7-37`). The forms are `--check`, `--default-folder`, `--folder '<dir>' --confirm-disk '<mount point>'` and the bare real form on `Root: ready`. The rules cover consent, the folder, the exclusion and the `Account:` and `Root:` checks.
  - Each run acts on one account: the one `CLAUDE_CONFIG_DIR` names, or `~/.claude` when it is unset. It writes no other account's config (docstring :12; `test_each_config_dir_spelling_writes_only_the_account_it_names`).
  - The archive root is shared, so an earlier account's run decides a later account's `Root:` line and which real form it takes (docstring :13; `TestLaterAccount`).
  - `--check` writes nothing, and prints no `Archive:` line when the key reads off (docstring :15, :45). A run exits 0 only after `Archive: ready`, 1 otherwise, and 2 for bad arguments (docstring :89).
  - A real run that called `config-set.sh` and does not end at `Archive: ready` leaves the key as it is, possibly on, and says so on stderr (docstring :84-85; `test_read_only_account_directory_ends_unavailable_and_keeps_the_archive`).
  - A run that prints neither an `Account:` line nor a prefixed stderr line did not start, and its reader reports it and stops (docstring :91-92).
  - No call is time-capped (docstring :95).
- `~/.claude/scripts/import-peer-worktrees.sh <peer>`, run from a tree of the live checkout:
  - It takes the live checkout from its working directory (script :11, :235-236).
  - The `docs/scripts.md` import entry owns what it imports, carries, skips and reports, and what a rerun cannot finish. The doc links that entry instead of restating it.
  - Its own git calls write nothing in the peer, but git may run commands the peer's attributes and config name (`docs/scripts.md` import entry; script :13-16).
  - It places each imported worktree at `<live>/.claude/worktrees/<branch>`, for a branch name holding at most one `/`, the two shapes the relocate script repairs (row24).
  - Among its refusals before any write (script :239-264) are these three:
    - origins whose owner/repo differ, compared case-insensitively with the host dropped (`_lib.sh:809-820`);
    - nothing git can read at `<peer>` (`no-peer`);
    - a `<peer>` that is a tree of the live checkout (`same-repo`).
  - The others are `no-repo`, `stowed-record`, `stowed-peer` and an origin that is unset or does not parse. Step 4's stop covers every refusal through the missing `Import:` line.
  - A refusal or a run-ending failure prints `import-peer-worktrees.sh: <token>: <message>` on stderr as its last line, and every origin refusal uses the token `origin` (script :25-27, :258-263; `test_import_peer_worktrees.py:469-502`).
  - The items whose work it leaves in the peer include `skipped <path>: uncommitted changes`, `skipped <path>: detached HEAD`, `skipped <path>: branch name not usable`, `skipped <path>: branch name has more than one /`, `unpushed <branch>` and `stashes <n>` with `<n>` above 0 (script :208, :220, :226, :229, :286, :291; `test_report_names_each_skip_outside_tree_held_branch_unpushed_branch_and_stash`).
  - Only a run with no refusal or failure ends with `Import: complete, <n> items`. It exits 0 only when `<n>` is 0, 1 otherwise and on any refusal, and 2 for bad arguments (script :293-294; `docs/scripts.md` import entry).
  - After this PR, its one fetch passes `--no-auto-maintenance` (row58, row60).

Alternatives set aside:

- **One PR holding all three parts.** The pre-split projection was about 1,300 changed lines, and the engineer chose the split (row27, row28).
- **This PR first, with the scripts after.** A stow user who pulled in between would get a checklist whose archive and import steps fail.
- **Doc only, no skill.** row2 asks for the checklist as a skill invoked by name, and row30 approves one.
- **Skill only, with the reference text inline.** The text would load into context on every invocation and overrun M2's 125-line budget.
- **Skill steps with inline commands in place of the two scripts.** CLAUDE.md sends a skill's multi-step shell recipe to a script (row17), and the engineer approved both scripts (row25, row31).
- **Draining the peer clone's PRs instead of importing.** The engineer chose the import (row25).
- **No README pointer.** row34 allows one line, and without it no user reaches the runbook before moving. A pointer in `usage()` or the `deny-repo-relocation.sh` text would also help, but neither fits this PR (Out of scope).
- **Mandatory archive setup for every stow user.** Nothing in the runbook removes a worktree through an archiving script, and the archive keeps ledger copies with no age bound (row37). It is opt-in, with skip as the default (row41).
- **A process check for git activity before the hand-over.** A check sees only the moment it runs. `lsof` exits 1 on an idle machine and is not among README § "Requirements"' tools. The repo's own scan in `_worktree-lib.sh` is a library function no installed command exposes.
  - The import's fetch, the one source the runbook runs itself, no longer starts maintenance (row58, row60).
  - Three sources remain: the engineer's own step-4 commits and merges, the SessionStart fetch on a non-default branch (row65), and scheduled `git maintenance start` runs.
  - By default auto maintenance runs only gc, and only past gc's thresholds, so the odds are low [unverified: a reviewer's reading of git-config(1), `maintenance.<task>.enabled`].
  - A collision's cost is a retry the exit-code bullets route [unverified: the reviewers' inference].
  - The doc's § "Per-machine procedure" carries the guidance instead, and step 5's hand-over points at it (M3).
- **`maintenance.auto=false` as a third config pair in the import's environment.** It would cover every git call the script makes, not only the fetch. The engineer chose the fetch flag (row58). The new test traces the whole run, so it shows whether any other call starts maintenance (M4).

**Root problem.** No single procedure takes one machine from "two clones, several accounts" to "one relocated checkout at the chosen path, by default the peer's former path, every account re-linked". The README section is a reference for one command. It is silent on the peer clone, the order of steps and the path-keyed state a move drops (row5, row9). The engineer needs the procedure on three machines and for every stow user (Ask). This PR delivers the procedure, and PRs 1 and 2 deliver the two scripts it runs.

**Givens** (fixed, outside this design's reach):

- **G1: `skillOverrides: name-only` applies only to non-plugin skills, on Claude Code v2.1.129 or later.** Vendor behavior. [verified: `docs/skills.md:70, 115`]
- **G2: the repo is public.** Plan, docs, skill and tests use placeholder paths and name no private project. [verified: repo-root `CLAUDE.md` § "Redact private-project-identifying content"]

**Rows:**

1. The engineer asked that relocation not be in the README. Row34 relaxes this to one pointer line. [unverified: carried from a handoff §1.5, "the repo relocation should not even be in the README"]
2. The engineer asked for the checklist as a `skillOverrides` name-only skill, invoked by name. Reading that as a new skill is the dispatching session's. [unverified: carried from a handoff §1.5, "you may want to add that to a skill override name only rule"]
3. The engineer asked that the agent, not the engineer, create the archive root and sentinel on the engineer's own machines, and that the runbook be self-contained. [unverified: carried from a handoff §6, "I'm not creating the archive root and sentinel that needs to be the agent"]
4. The engineer has not written a README-versus-docs altitude rule. [unverified: carried from a handoff §1.5, "I've been meaning to put a rule ... and I haven't done that"]
5. The README section runs from its `### Repo relocation` heading (line 441 today) through the macOS-hardening paragraph and the blank line after it (line 515), and its TOC entry is line 29. The `config-set.sh cost_ledger_recording true` block that `test_config_set_doc_call_sites.py` pins sits just above the heading (lines 435-437). Live references to the section are `docs/hooks.md:163`, the `relocate-claude-config.sh` entry in `docs/scripts.md` (line 518 today), `relocate-claude-config.sh:16, 55-56, 922` and the comment at `test_relocate_claude_config_declared_dirs.py:374`. `CHANGELOG.md:221` names it as a record. A grep finds no reference under `docs/reports/`. [verified: a grep for "Repo relocation" and `repo-relocation` and a read of `README.md:429-516`, after this branch's sync with `main`]
6. No test reads the README section or the script's printed `See README "Repo relocation".` line. Tests do pin other text of the same `print_manual_steps` heredoc: its `Not done by this command:` heading, and further lines through `test_relocate_claude_config_worktrees.py:40` and `test_relocate_claude_config_declared_dirs.py:919-939`. So line 922's edit leaves every other heredoc line as it is. [verified: grep of the relocate tests this session; `relocate-claude-config.sh:907-923`; `test_relocate_claude_config.py:73`, `test_relocate_claude_config_repair.py:62`]
7. The primary form refuses an existing destination before it changes anything. [verified: `relocate-claude-config.sh:307-314, 976-981`]
8. Relocation re-points a link in a listed account only when the link no longer resolves. [verified: `README.md:457-458`] The primary form quarantines only a dangling top-level `claude-skills` entry, and `stow --adopt` refuses a dangling entry in its way. `--repair` first quarantines every dangling entry directly under `~/.claude` and `~/.local/bin` whose name does not start with a dot. [verified: `relocate-claude-config.sh:388-395, 493, 1002-1015, 1037-1041`; `README.md:453`] What the primary form prints and exits when a dangling entry sits at a name the `claude` package ships is not established. [unverified: the rehearsal in Verification step 1 records it]
9. The code-review, plan-review and ready-for-review gates match markers by a `<repo-hash>.` prefix. [verified: `require-code-review.sh:235`, `require-plan-review.sh:300`, `require-ready-for-review.sh:433`] The branch ledger file is `<repo-hash>.<branch-hash>.jsonl`, hashed from `git rev-parse --show-toplevel`, which is the worktree's own path. [verified: `review-ledger.sh:262`; `_lib.sh:666-669, 5519-5529, 5932-5938`] So the move gives new keys to every tree whose path-and-branch pair the peer did not also hold, and each old ledger file stays until the retention sweep archives or deletes it [verified: `docs/agent-branch-records.md:176, 196, 199`]. Markers need only the path, but each matches only the content it reviewed [verified: `claude/.claude/CLAUDE.md` § "Safety", marker bullet]. A tree that lands on a pair the peer held picks up the peer's keyed state for it [unverified: this plan's inference from the keying above, row24 and row35; for an imported worktree it holds only when the import keeps the peer's name].
10. `review-ledger.sh clear-stale --dry-run` prints `Archive: ready (<account directory>)` or `Archive: unavailable (<reason>)` before any per-file line, copies nothing and needs no repository. [verified: `review-ledger.sh:371-384, 977-989`; `docs/agent-branch-records.md:194, 197`] With the `agent_branch_records` key off it prints no `Archive:` line. [verified: `review-ledger.sh:373, 380-383`; `setup-branch-records-archive.py:45`]
11. The new skill must satisfy these tests. [verified: the citations below]
    - The name-only count in `docs/skills.md` is written `21`, because `test_doc_counts.py`'s parser accepts digit strings or the words one to twenty only (`test_doc_counts.py:51-91, 530-562`).
    - `test_skills.py` requires a SKILL.md, no `disable-model-invocation`, and a `` | `/<name>` | `` table row for each name-only entry (`test_name_only_skill_has_skill_file`, `test_name_only_skill_does_not_carry_disable_flag`, `test_skill_overrides_documented_in_docs_skills_md`).
    - `test_skills.py` fails any SKILL.md fenced block that assigns a `$(...)` variable a later statement uses (`test_no_trigger_a_shape_in_corpus`).
    - `test_every_config_get_key_named_in_a_skill_is_in_the_config_schema` also reads the skill's `config-get.sh agent_branch_records`, a key the schema holds (`config-keys.psv:106`). — superseded by row115: "also reads the skill's `config-get.sh agent_branch_records`", because the skill no longer runs that key read
12. `docs/skills.md` now reads "twelve workflow-utility name-only skills", "Twenty skills in this repo use", "Thirteen skills carry no TRIGGER blocks: eleven of the twelve workflow utilities" and "The other seven carry TRIGGER blocks". [verified: `docs/skills.md:57, 70-72`] `settings.json` lists the name-only skills at lines 98-119. [verified]
13. `test_config_set_doc_call_sites.py` pins every `~/.claude/scripts/config-set.sh <key> <value>` line in README and `docs/`, by file. [verified: `test_config_set_doc_call_sites.py:1-53`] So no doc this plan edits spells such a line.
14. `CHANGELOG.md` `[Unreleased]` takes a new entry per change, and older entries are records. [verified: `CHANGELOG.md:5-30`; `.claude/rules/changelog-entries.md`]
15. A worktree's gitignored state includes `agent-reviews/` and `.claude/settings.local.json`, and the ignore file lists more, such as `evals/review_bench/.local/` and `.venv/`. [verified: `.gitignore`]
16. `select-tests.py` hangs on the engineer's machine. [unverified: the dispatching session's report; Verification step 2 tries it under a timeout first]
17. CLAUDE.md sends a skill's multi-step shell recipe to a dedicated script under `~/.claude/scripts/`. [verified: `claude/.claude/CLAUDE.md` § "Working Style"]
18. `CLAUDE_CONFIG_DIR` is the existing per-account selector. `docs/agent-branch-records.md` § "Setup" says the archive script acts on the account it names, or on `~/.claude` when it is unset, and that `env -u CLAUDE_CONFIG_DIR` and a `CLAUDE_CONFIG_DIR='<dir>'` prefix reach the two kinds of account. [verified: `docs/agent-branch-records.md:9`] `_lib_config_dir`, the single bash definition of config-dir resolution, reads the variable, refuses a relative value and falls back to `$HOME/.claude`. [verified: `claude/.claude/hooks/_config.sh:139-168`] The archive root is one shared directory, and the key is per account. [verified: `docs/agent-branch-records.md:3`; `setup-branch-records-archive.py:12-13`] PR 1's merged script takes its one account per run from `CLAUDE_CONFIG_DIR`, which serves row40 with no new flag. [verified: `setup-branch-records-archive.py:12`; `test_each_config_dir_spelling_writes_only_the_account_it_names`]
19. Hooks and text-matched permission rules judge only a script's outer call. [verified: `worktree-ensure.sh:62-64`] Whether the worktree-isolation Bash guard admits an outer call that names a path outside the session's worktree is open. [unverified: Verification step 6 probes it, and a clean probe leaves it open, because the guard's refusals do not reproduce on demand (`docs/worktree-bash-guard.md` § "Current status: does not reproduce on demand")]
20. This session's auto-memory loads from `<config-dir>/projects/<encoded main-checkout path>/memory/`. [verified: the memory path in this session's loaded context] Claude Code's naming rule for that directory is not documented here. [unverified]
21. A pending handoff or brief names the directory its resumed session starts in, which the shell resume route passes as `--cwd`. [verified: `docs/skills.md:25, 31-42`]
22. `relocate-claude-config.sh` is held to a recorded 1,100-line ceiling as a structural exception, and `test_code_file_size.py` fails a count that differs from the row in either direction. [verified: `code-file-size-exceptions.toml:256-259`; `wc -l` prints 1100] — superseded by row102: "1,100-line", because this PR raises the recorded ceiling to the script's new count
23. The moved text links `docs/hooks.md` and cites `docs/transcript-analysis.md`, so its relative markdown links change when it moves under `docs/`. A `§` citation stays in repo-root form. [verified: `README.md:445, 470`]
24. The primary form moves the whole checkout, `.claude/worktrees/` included, and runs `git worktree repair` as its last step. That repair relinks moved worktrees only at `<new>/.claude/worktrees/<name>` and `<ticket>/<name>`. It also reaches every other existing worktree the checkout records, and can create a `.git` file in a recorded directory that had none. [verified: `relocate-claude-config.sh:838, 1005-1020`; `README.md:471-473`]
25. The peer clone's clean worktrees are imported by script rather than drained. [engineer-verified: "Import script (Recommended)"]
26. This PR documents the review-state cost of the move and builds no re-keying script. [engineer-verified: "Document the cost (Recommended)"]
27. This plan is cut to a `Projected diff:` below 400 changed lines. [engineer-verified: "Split now"] — superseded by row101: "cut to a `Projected diff:` below 400 changed lines"
28. The cut into three PRs, with archive setup in PR 1, peer import in PR 2 and this PR merging last, is an architect consult's recommendation that the session put to the engineer before row27's answer. [unverified: the consult's output, not the engineer's words]
29. Moving the README section is an approved deliverable. [engineer-verified: "Move README section"]
30. A name-only skill is an approved deliverable. [engineer-verified: "Name-only skill"]
31. An archive setup script is an approved deliverable. [engineer-verified: "Archive setup script"] Under row28's cut it is built in PR 1, a separate branch, not in this plan.
32. CHANGELOG entries are an approved deliverable. [engineer-verified: "CHANGELOG entries"]
33. Asked whether the five `Ask:` quotes are the engineer's words and whether they approve the four extra deliverables, the engineer chose "All yours, approve all (Recommended)". [engineer-verified: "All yours, approve all (Recommended)"]
34. The README keeps a one-line pointer to the runbook. [engineer-verified: "You can have a one-line README pointer."]
35. On every machine the live checkout ends at the peer clone's current path. [engineer-verified: "For all machines, I want workflow-gates to ultimately end up at [the peer clone's current path]"] The bracket stands in for the path the engineer typed. Reading "workflow-gates" as the peer clone was the plan's, and row42 records the engineer confirming it.
36. The engineer accepted the review findings' fixes, other than their three questions. [engineer-verified: "otherwise sounds good."] It covers the round-1 fixes only. This revision's order and checks rest on row38, row39 and this plan's own design.
37. Archive setup is opt-in, with skip as the default, which row41 records as the engineer's decision. The reasons that follow are the plan's answer to the engineer's question "Why is archive setup necessary for every stow user?" No step in the runbook removes a worktree through an archiving script. Skipping leaves the sweep as it runs today. The move's only effect on it is that every in-flight branch's old ledger file stops taking rows at once. Each then comes due by its own last write and is deleted with no copy. Turning the archive on keeps those rows, and the copies have no age bound. [unverified: this plan's reasoning; the sweep facts rest on M1's archive bullet and its citation, and the decisions are row39's and row41's]
38. Asked whether to apply the platform reviewer's cut list, the engineer chose "Approve the cuts (Recommended)". The option text was the session's. It listed as cut the prunable comparison, `df -P`, the `--allow-outside-home` note, the macOS flag check and the config-digest probe. It listed as kept the dangling-link scan, the marketplace check and the peer realpath, URL and aside-absent checks. [engineer-verified: "Approve the cuts (Recommended)"] — superseded by row59: the skill's own origin-URL comparison, which the option listed as kept
39. On the engineer's own machines, they want the archive key on, for one account they named in the same sentence. This covers their machines only, not other stow users' default (row41). Row48 records that the sentence leaves their other accounts undecided. [engineer-verified: "I want the archive flag on for all my machines"]
40. Asked how far one yes to archive setup should reach, when the planned setup script had no account selector and covered `~/.claude`, the running account and every listed account dir, the engineer chose "Add account selector (Recommended)". [engineer-verified: "Add account selector (Recommended)"] Read against that question, one yes no longer reaches every covered account, and the engineer chooses which accounts get the archive. The selector's shape, one account per run named by `CLAUDE_CONFIG_DIR`, is this plan's (row18, M4).
41. Asked whether archive setup for other stow users is right as opt-in with skip as the default, the engineer chose "Opt-in, default skip (Recommended)". [engineer-verified: "Opt-in, default skip (Recommended)"] The question said this was the agent's answer and not yet the engineer's decision, so the label makes it the engineer's. The reasons stay row37's and are the plan's.
42. Asked whether the plan reads row35 right, the engineer chose "Yes, that's right (Recommended)". [engineer-verified: "Yes, that's right (Recommended)"] The question's reading was that the directory now at the path row35 quotes is the engineer's second clone of this repo, the peer clone. On every machine the live checkout moves to that path after importing the clone's worktrees and renaming it aside. The question's wording is the session's, and the label confirms it.
43. The five `Ask:` quotes are the engineer's words and still state the goal. [engineer-verified: "All mine, goal stands"] (anchors: root)
44. The README section move, the name-only skill, the archive setup script (built in PR 1) and the CHANGELOG entries stay in this plan's scope. [engineer-verified: "Keep all four (Recommended)"] (anchors: root)
45. The selections quoted in rows 25, 26, 27, 33 and 38 are the engineer's and still stand. [engineer-verified: "All five stand"] (anchors: root)
46. The typed sentences quoted in rows 34, 35, 36 and 39 are the engineer's and still stand. [engineer-verified: "All four stand"] (anchors: root)
47. Asked how the runbook should handle deleting the old second clone, after being told that the final step could delete the live checkout and that deleting a clone left in place could leave an account with no hooks or deny rules, the engineer chose "No deletion step (Recommended)". [engineer-verified: "No deletion step (Recommended)"] Read against that question, the runbook has no step that deletes the peer clone's old copy, renamed aside or left in place.
48. Asked what row39's typed sentence meant for their other accounts, with the question quoting that sentence in full, the engineer chose "Didn't decide others". [engineer-verified: "Didn't decide others"] Read against that question, the engineer has not decided about their accounts other than the one the sentence names. This plan does not write that account's name.
49. Asked what should happen to the testing reviewer's request for a permanent integration test of the move behavior the runbook relies on, given a projection that left little room under the 400-line split limit, the engineer chose "Follow-up (Recommended)". [engineer-verified: "Follow-up (Recommended)"] Read against that question, the permanent test is a separate follow-up and not part of this PR.
50. The option descriptions under rows 47 and 49 were the session's, and this plan adopts both as its design. Row47's said the runbook ends after the after-move checks and keeps the old copy, that the doc says what deleting it loses and when that is unsafe, and that deleting is the engineer's own later choice. Row49's said this PR keeps the one-time rehearsal. [unverified: the session's descriptions, not the engineer's words]
51. A listed dir's link that no longer resolves is re-pointed, by the primary form's listed-dir step and by `--repair`, when its text ends in `/<root>/<p>` for its own position `<p>` and the new checkout holds `<root>/<p>`, where `<root>` is `claude/.claude` or `claude-skills`. The walk descends through each real directory at a position the checkout holds, with no depth bound, and skips a link that still resolves with no output. [verified: `relocate-claude-config.sh:645-716, 1019, 1045`; `README.md:458`]
52. `register-marketplace` registers this repo's marketplace for an account, registers the GitHub marketplaces its `extraKnownMarketplaces` declares and installs each enabled plugin at user scope, printing `→ installing <plugin>` for each. It exits 0 with "nothing to register" when the account's `settings.json` is not found. [verified: `register-marketplace.sh:4, 55, 125-142`; `README.md:508`]
53. The Bash guard refuses any reference to `$CLAUDE_CONFIG_DIR` (its Trigger B), and neither `env -u CLAUDE_CONFIG_DIR` nor a literal `CLAUDE_CONFIG_DIR='<dir>'` prefix holds one. [verified: `docs/worktree-bash-guard.md:24`] A bare run reaches the account the session runs under, because the resolver reads the variable first. [verified: `_config.sh:155-168`] The trust record's file is `$CLAUDE_CONFIG_DIR/.claude.json` when the variable is set and `$HOME/.claude.json` otherwise, so a prefix naming `~/.claude` does not reach the same account state as an unset variable. [verified: `docs/hooks.md:359`] Whether the guard admits either form is row19's open question.
54. The diff-size gate's override writes `<config-dir>/.diff-size-prompt-latch.d/<repo-hash>.<branch-hash>`, and the gate then allows every later commit on that branch. [verified: `docs/hooks.md:184`] Its key is the round-state key, whose repo half hashes the repository root's path text, as row9's does. [verified: `_lib.sh:666-669, 5377-5380, 5519-5529`; `claude/.claude/hooks/tests/test_lib_diff_size.py:518`] Each account's trust record matches the exact repo-root path string, and a trusted root can have the plugins its checked-in settings enable installed at session start. [verified: `docs/hooks.md:355, 359`] That bootstrap hook is not a defense against repo-controlled content. [verified: `docs/hooks.md:365`] So each account's record for the old live path stays after the move, and anything later placed there opens as trusted for that hook. Whether Claude Code's own trust dialog is also skipped there is [unverified: vendor behavior].
55. The merged import script prints `Import: complete, <n> items` and then exits 1 unless `<n>` is 0. A caller needs a timeout covering the whole run, because a killed run prints no `Import:` line. The upstream is carried only when it is on `origin`. [verified: `import-peer-worktrees.sh:293-294` on `main`; `docs/scripts.md:451`; PR #1699 body § "Context for the reviewer"] The Bash tool's foreground `timeout` maximum is 600000 ms. [verified: the Bash tool's own parameter description] Whether the import finishes inside that bound on the engineer's peer clones is [unverified: Verification step 6 times one run against a real peer clone]. Whether a user's Claude Code configuration lowers that maximum is [unverified: vendor behavior, which no Verification step checks]. A killed run has step 4's route either way.
56. The import's fetch in the live checkout can leave a detached `git maintenance run --auto` writing the live repository after `Import: complete`, and PR 2 left the idle-git check to the relocation step. [verified: PR #1699 body § "Context for the reviewer"] That a detached maintenance process keeps the repository as its cwd, so `lsof -a -c git -d cwd` lists it, is [unverified: Verification step 1 probes it]. — superseded by row58: this PR's fetch flag removes that maintenance run, and the idle-git check and its `lsof` probe go
57. Asked, in a session that could not see the earlier ones, whether the five `Ask:` quotes and the quotes in rows 25-27 and 29-49 are the engineer's and still stand, the engineer chose "All mine, all stand". [engineer-verified: "All mine, all stand"] (anchors: root)
58. Asked whether to fix the idle-git hazard by having the import's one fetch pass `--no-auto-maintenance`, editing the merged import script and its tests inside PR 3 or in a small PR merged first, or to keep a reworked process check instead, the engineer chose "Flag inside PR 3". [engineer-verified: "Flag inside PR 3"] Read against that question, this PR adds the flag to the import's fetch with a test pinning it, and the runbook keeps no process check for git activity. The question's wording was the session's, not the engineer's.
59. Asked whether they accept M2's cut of the skill's own origin-URL comparison, which row38's approved option had listed as kept, given that the import refuses a mismatched origin itself, the engineer chose "Accept the cut (Recommended)". [engineer-verified: "Accept the cut (Recommended)"] Read against that question, the skill makes no origin-URL comparison of its own. The question's wording was the session's, not the engineer's.
60. git-fetch(1) documents `--no-auto-maintenance`, with `--no-auto-gc` as a synonym, as turning off the `git maintenance run --auto` that fetch runs at its end by default. [verified: the git-fetch(1) man pages of git 2.54 and 2.56 on this machine] git-config(1) says many git commands trigger automatic maintenance after they write into a repository, and that it detaches by default. [verified: git-config(1) of git 2.56, `maintenance.auto` and `maintenance.autoDetach`] The import unsets every variable `git rev-parse --local-env-vars` lists, `GIT_CONFIG_PARAMETERS` included, and exports its own `GIT_CONFIG_COUNT`, so no `-c maintenance.auto=false` from the skill's environment reaches its fetch. [verified: `import-peer-worktrees.sh:35-43`] That git 2.43, the README's floor, accepts the flag is [unverified: recalled as added in git 2.29, whose release notes on this machine introduce `git maintenance` without naming the flag]. CI runs the import tests on git 2.43.0 (`.github/workflows/tests.yml:143-150`), so a passing CI run closes it. That no other git call in the import starts maintenance is [unverified: the new test traces the whole run].
61. The merged archive script sends an agent to `docs/agent-branch-records.md` § "Setup" before any real run. That section owns the folder options, the `Account:` and `Root:` checks, the consent and exclusion rules and every stop, and it lets an agent create the root only through the real form. [verified: `setup-branch-records-archive.py:4-10`; `docs/agent-branch-records.md:7-37`] A real run that called `config-set.sh` and does not end at `Archive: ready` leaves the key as it is, possibly on. [verified: `setup-branch-records-archive.py:84-85`; `test_read_only_account_directory_ends_unavailable_and_keeps_the_archive`] A run with neither an `Account:` line nor a prefixed stderr line did not start. [verified: `setup-branch-records-archive.py:91-92`] No call is time-capped. [verified: `setup-branch-records-archive.py:95`] With one key on, the archive copies transcripts, `agent-reviews/` and ledger files. [verified: `docs/agent-branch-records.md:3, 199`] A transcript copy holds prompts, replies, recorded tool output and anything pasted. [verified: `docs/agent-branch-records.md:139`] Nothing prunes the archive. [verified: `docs/agent-branch-records.md:212`] Account directories are not an access boundary. [verified: `docs/agent-branch-records.md:122`] A volume that ignores POSIX modes exposes the transcripts to every local account that can read it and to anyone holding the drive. [verified: `docs/agent-branch-records.md:130`]
62. The import takes the live checkout from its working directory. [verified: `import-peer-worktrees.sh:11, 235-236`] It refuses `no-peer` when git cannot read `<peer>`, and `same-repo` when `<peer>` is a tree of the live checkout. [verified: `import-peer-worktrees.sh:239-247`] Its origin check compares owner/repo case-insensitively with the host dropped. [verified: `import-peer-worktrees.sh:257-264`; `_lib.sh:809-820`] A refusal or a run-ending failure prints `import-peer-worktrees.sh: <token>: <message>` on stderr as its last line, and every origin refusal uses the token `origin`. [verified: `import-peer-worktrees.sh:25-27, 258-263`; `test_import_peer_worktrees.py:469-502`] Its report's items include `skipped <path>: uncommitted changes`, `skipped <path>: detached HEAD`, `skipped <path>: branch name not usable`, `skipped <path>: branch name has more than one /`, `unpushed <branch>` and `stashes <n>`. [verified: `import-peer-worktrees.sh:208, 220, 226, 229, 286, 291`; `test_report_names_each_skip_outside_tree_held_branch_unpushed_branch_and_stash`] Its `docs/scripts.md` entry says git may run commands the peer's attributes and config name. The entry lists what a rerun cannot finish, a killed run's locks included. It says to check the live checkout's `.git/objects/info/alternates` before the peer is moved. [verified: `docs/scripts.md:451, 486-492`] The relocate script reads no alternates file. [verified: a grep of `relocate-claude-config.sh` for `alternates` finds nothing]
63. The relocate script refuses to stow through a symlinked target dir, naming the legacy tree-folded form. Its message gives the fix: outside a Claude Code session, replace the link with a real directory, move into it the untracked content the folded directory holds, then run the `--repair` command the output ends with. [verified: `relocate-claude-config.sh:478-482`] Its listed-dir step never re-links a dir inside the checkout. [verified: `relocate-claude-config.sh:774`] Before a move, the skill hands over `--repair '<live>'` as that fix's re-link for a folded `~/.claude`. [unverified: Verification step 1's folded-`~/.claude` variant applies it] Two outcomes rest on the security reviewer's trace, and Verification step 1 records the first [unverified]:
    - After a rename and move, an account dir resolving into `<peer>` reaches the survivor's copy of whatever the live checkout held at that position, another account's runtime state and credentials included.
    - A tree-folded `~/.claude` resolving into the live checkout starts without its state after the move, its `claude-config.toml` keys at their defaults. This one rests on Stow's unfolding at unstow. — superseded by row113: "Verification step 1's folded-`~/.claude` variant applies it" as the closer, because no Verification step runs that re-link (row110), so the re-link stays unverified
64. The script-existence test in `test_skills.py` leaves this plan's scope. [engineer-verified: "Drop it (Recommended)"] The question asked whether that test should leave PR 3's scope. It said the test's job was merge order, that PRs 1 and 2 have merged, and that a check across every skill would move to Out of scope. The question's wording was the session's, not the engineer's.
65. `check-branch-divergence.sh`, a SessionStart hook, runs `git fetch --no-tags --quiet origin <default>` without `--no-auto-maintenance`, when the session's branch is not the default and `timeout` or `gtimeout` is on PATH. [verified: `check-branch-divergence.sh:63, 70-87`; `claude/.claude/settings.json:132, 156`]
66. `install.sh` writes the manifest in canonical form, from `pwd -P`, and the primary form writes the destination as given. [verified: `install.sh:20, 475`; `relocate-claude-config.sh:131-133, 466, 976-1018`]
67. git-config(1) of git 2.56 makes `gc.autoDetach` the fallback for an unset `maintenance.autoDetach`, and git before 2.47 detaches only `git gc --auto`. [verified: git-config(1) of git 2.56, `maintenance.autoDetach`, "If unset, the value of gc.autoDetach is used as a fallback"; git's `RelNotes/2.47.0.adoc:232`, "Maintenance tasks other than "gc" now properly go background"; both as the platform reviewer quoted them in this plan's fourth review round]
68. The relocate script runs under `set -euo pipefail`. It prints its `Done.` line only from `report_relink_outcome`, its last step, when no package, listed-dir or linked-worktree repair failed, and it exits 3 after that step when one did. So a run that stops before that step, or records a relink failure, prints no `Done.` line. [verified: `relocate-claude-config.sh:70, 930-943, 1017-1024, 1043-1050`] The moved exit-code bullets route a failed run by the last stage line it printed, and say that the exit status does not identify the cause and that the output lines are the contract. [verified: `README.md:493, 499-502`] — superseded by row69: its last sentence, which holds only for the bullets it cites
69. The moved recovery bullets key their routes three ways. [verified: `README.md:463-467, 476-504`]
    - The primary form's exit-1 bullets and the bullets after a failed `claude` stow key on the last stage line printed (`README.md:493-497, 499-502`).
    - The exit-3 bullet and the `--repair` exit-1 bullet key on the exit status, with the cause on stderr (`README.md:480-492, 498`).
    - The interrupted-run and stall bullets key on the `checking line`, `walking the dir` and `repairing linked worktrees of` lines (`README.md:463-467, 476-479`).

    Apart from `--help`, a relocate run exits 0 only after printing `Done.`. Both run functions reach `report_relink_outcome` with no earlier return, it prints `Done.` only when nothing failed, and the run exits 3 after it otherwise. [verified: `relocate-claude-config.sh:930-946, 976-1025, 1027-1051, 1069`] The manifest is written after the re-stow, so a run that fails at its stow leaves the manifest naming the old path. [verified: `relocate-claude-config.sh:463-466, 1013-1018`]
70. On a case-insensitive APFS volume, given a spelling that differs from the on-disk name only in letter case, bash's builtin `pwd -P` and Python's `os.path.realpath` keep the spelling as typed, while `/bin/pwd -P`, zsh's builtin and git's `--path-format=absolute` print the on-disk name. [unverified: the platform reviewer's probe in this plan's fourth review round; Verification step 6 Part 1's case-variant control re-runs it] Step 6's account check reads links with Python's realpath. [verified: `_stow_migration_lib.sh:203-205`] A link text in a case variant would then make that check name the account, which fails closed. [unverified: this plan's inference from the probe above] — superseded by row108: "Verification step 6 Part 1's case-variant control re-runs it", because that control is cut and the probe stays unverified
71. direnv's bash and fish hooks run at the prompt, not on a `cd` inside a command line, so a session that a pasted line's `cd` and `claude` start keeps the launching terminal's environment apart from what the line sets. Its zsh hook also runs on `chpwd`. [unverified: the security reviewer's reading of `direnv hook bash|zsh|fish` output in this plan's fourth review round] — superseded by row73: its bash and zsh hook claims, and its reading that the session keeps the launching terminal's environment under every shell
72. Copying a long line from a rendered Claude Code reply can carry a hard newline where the line wrapped. [unverified: the platform reviewer's report from user reports, not reproduced; Verification step 6 Part 1 records it]
73. direnv's bash hook registers `_direnv_hook` only in `PROMPT_COMMAND`, and its zsh hook registers it in both `precmd_functions` and `chpwd_functions`. [verified: `direnv hook bash` and `direnv hook zsh` output on the engineer's machine, as the security reviewer read it in review round 1796993330] So under zsh a pasted line's `cd` runs direnv's hook before `claude` starts, and under bash it does not. [unverified: this plan's reading of bash's `PROMPT_COMMAND` and zsh's `chpwd_functions`] What direnv's fish hook does on a `cd` inside a command line is [unverified]. — superseded by row80: its unverified fish clause
74. `install.sh` runs `chmod 700` on a real `~/.claude`, because Claude Code narrows only a few paths of its own. It skips a symlinked `~/.claude` with a warning to replace the link with a real directory. [verified: `install.sh:483-491, 508-511`]
75. The relocate test helpers' `claude` shim handles only `plugin marketplace list`, `remove` and `add`, and prints `Unhandled:` for any other call, a bare `claude` included. [verified: `_relocate_helpers.py:102-147`] Every relocate run that reaches `finish_relocation` runs the marketplace sync, whose `add` that shim logs. [unverified: the testing and platform reviewers' reads of `relocate-claude-config.sh:422-465` in review round 1796993330]
76. The relocate run's own retry line is a bare `relocate-claude-config --repair` line with no account form [verified: `relocate-claude-config.sh:972`], and the moved bullets name bare forms too [verified: `README.md:465, 497, 507`]. The primary form's exit-1 bullet for output with no stage line says that a precondition failed and nothing changed. [verified: `README.md:494`]
77. The listed-dir walk prints `walking the dir on line <N> …` and then reads each child's link text with `readlink -n`, found through `PATH`. [verified: `relocate-claude-config.sh:689, 743, 777`] The repair stage runs `git worktree repair` from the checkout. [verified: `relocate-claude-config.sh:818`]
78. `[ -e '<path>' ]` follows a symbolic link and is false for a dangling one, and `[` is a builtin in bash, zsh and fish, so no `ls` alias reaches the gate. [unverified: the platform reviewer's statement in review round 1796993330; Verification step 6 Part 1's gate-term controls run the dangling case under bash and zsh] A common `ls` replacement, eza, reads `-L` as a tree depth. [unverified: recalled by that reviewer from eza's documentation] — superseded by row108: "Verification step 6 Part 1's gate-term controls run the dangling case under bash and zsh", because those controls are cut and the claim stays unverified
79. `git status` lists untracked entries per `status.showUntrackedFiles` unless `--untracked-files` is given, and under `no` it lists none. [verified: git-status(1) of the Command Line Tools, as the platform reviewer read it in review round 1796996153] The import already overrides that setting for every git call it makes. [verified: `import-peer-worktrees.sh:41-42`] Whether `--ignored` also lists nothing under `no` is [unverified: that reviewer's recall of git's status code]. The fix, `--untracked-files=normal` on each listing, holds either way. — superseded by row93: "each listing", because step 2's relay no longer lists with `git status`
80. direnv's fish hook, from direnv 2.38.2, defines `__direnv_cd_hook --on-variable PWD` at `fish_prompt` and erases it at `fish_preexec`. [verified: `direnv hook fish` output on the engineer's machine, as the platform reviewer read it in review round 1796996153] So under fish, as under bash, a `cd` inside a pasted line runs no direnv export before `claude` starts. [unverified: that reviewer's reading of the hook text]
81. `_stow_migration_lib.sh` creates its owner-only backup and run dirs with `mkdir -m 700 -p`, and its comment notes that `-p -m` narrows only the leaf. [verified: `_stow_migration_lib.sh:141, 145, 376, 380`] That `mkdir -m 700` gives the new directory mode 700 whatever the umask is [unverified: recalled from POSIX mkdir(1); the code above relies on it]. — superseded by row87: its use as the precedent for an owner-only relay directory, which the plan no longer creates
82. The relocate test helpers' `_make_repo` ships no `claude/.claude/settings.json`, and the helpers put the primary form's destination under the test `HOME`. [verified: a grep of `_relocate_helpers.py` for `settings.json` finds nothing; `_relocate_helpers.py:39, 258-265`] A listed dir's link under an unwritable subdirectory cannot be re-pointed, so a primary-form run over step 1's full fixture exits 3 with no `Done.`. [unverified: the testing reviewer's trace of `relocate-claude-config.sh:705, 732, 780, 1019-1023` in review round 1796996153; Verification step 1's Rename again arm records it]
83. A `held` line answers `uncommitted changes: unknown` when the peer worktree's status check fails, and that line counts as an item. A `skipped <path>: fetch failed` line also counts. Its causes include a diverged live branch and a stale lock a killed run left. [verified: `import-peer-worktrees.sh:146-149, 161-164, 172`; `docs/scripts.md:467, 479-484, 490`]
84. Asked whether a session may start after a relocate run exits 3, before any `Done.`, the engineer chose "Allow after exit 3 (Recommended)". [engineer-verified: "Allow after exit 3 (Recommended)"] Read against that question, a session may start after an exit 3. The question's wording was the session's, not the engineer's.
85. The option behind row84 described the session's mechanism: once the engineer has read the whole output, the doc's gate on its own may run after an exit 3, with `<dir>` the checkout's current path, as a clause on the rules' second exception. [unverified: the session's option text, not the engineer's words; this plan adopts it as its design] Exit 3 means the checkout already moved or `--repair` already linked the `claude` package. [verified: `README.md:480`] Both run forms call `finish_relocation`, which writes the manifest (row66), before `report_relink_outcome` decides on exit 3, so after an exit 3 the manifest names the path the run acted on. [verified: `relocate-claude-config.sh:1018, 1021, 1044, 1047`] — superseded by row88: its reading of an exit 3 from the status alone
86. Asked whether to add a static check for the owner-only mode in step 2's fix or to record that clause as deliberately unverified, the engineer chose neither and typed a reply. [engineer-verified: "Dude. There ARE no other local users on my machines and the threat model for this repo is single-user machines."] Read against that question, the engineer says their machines have no other local users and that the repo's threat model is single-user machines. The question's wording was the session's, not the engineer's.
87. This plan applies row86's threat model to every stow user. Step 2's fix creates its directory with no owner-only mode, and Verification checks no mode. `install.sh` still narrows a real `~/.claude` on its next run (row74), and a non-default account dir keeps the mode the umask gives it. [unverified: this plan's design choice, resting on row86]
88. The README says a failed `claude` stow, or a failed manifest or installed-copy write, exits with the failing command's own status, 3 included, and that the output lines, not the status, are the contract. [verified: `README.md:499-502`] The relocate script prints its `re-linking failed for:` line only from `report_relink_outcome`, which both run forms reach after their `claude` stow and `finish_relocation`. [verified: `relocate-claude-config.sh:955-961, 1015-1021, 1041-1047`] So that line, not the status, tells an exit 3 that follows the `claude` stow from one that does not. [verified: the two reads above together] The doc's exit-3 case does not require the line, because requiring it would narrow row84, and that narrowing is the engineer's to decide. [unverified: open with the engineer] — superseded by row92: its statement that the doc's exit-3 case does not require the line
89. `install.sh` derives a package's untracked entries as the top-level names `find -mindepth 1 -maxdepth 1` lists under `claude/.claude` that `git ls-files -z -- 'claude/.claude/*'` does not track. [verified: `_stow_migration_lib.sh:415-499`] Relocate's own `claude` stow passes no `--ignore`, so `--repair` links every entry left in the package dir. [verified: `relocate-claude-config.sh:1015, 1041`; `install.sh:398-412` passes one per untracked entry] A real `~/.claude/hooks` of per-file links is the layout the docs call the unsupported legacy one, where a file a pull adds stays unlinked until `./install.sh`. [verified: `docs/hooks.md:336, 585`; `README.md:94, 98`] A nested entry moved out of a tracked directory makes Stow leave that directory a real one. [unverified: the platform reviewer's reading of Stow and of `relocate-claude-config.sh:166-167, 184` in review round 1797023070; Verification step 1's folded variant records `hooks` after `--repair`] — superseded by row113: "Verification step 1's folded variant records `hooks` after `--repair`", because Verification has no folded variant (row110), so the claim stays unverified
90. `install.sh`'s un-adopt loop renames each untracked top-level entry that `~/.claude/<name>` links to into `~/.claude/<name>`. It acts only on `~/.claude`, and it skips the loop while a session may be active. [verified: `install.sh:272-316`; `_stow_migration_lib.sh:318-413`] Its session test is any `claude` process the user runs, so a run from inside an agent session skips the loop, and its own test runs the extracted loop with that test forced off. [verified: `install.sh:156-176`; `claude/.claude/hooks/tests/test_install_sh_un_adopt_loop.py:55-60`] — superseded by row95: "each untracked top-level entry", which the loop scopes to links into the running checkout's own package, `plans`, `handoffs` and `briefs` excluded
91. The agent's Bash tool has no terminal. [unverified: the testing reviewer's `tty` check in review round 1797023070]
92. Asked whether the doc's session start after an exit 3 should require the run's output to hold the `re-linking failed for:` line, the engineer chose "Require that line (Recommended)". [engineer-verified: "Require that line (Recommended)"] Read against that question, the doc's exit-3 case applies only to a run whose output holds that line. It narrows how the doc applies row84, whose own claim stands unchanged. The question's option text was the session's, not the engineer's.
93. Step 2 hands over no scripted moves for an account dir that sits inside a checkout. For a dir that is itself a link, it quotes the relocate script's own fix (row63). For `~/.claude`, it hands over only `--repair '<live>'` with its start tail, and it routes a recheck hit there to `./install.sh` from `<live>` (row90). The case arises only on the legacy tree-folded layout, because `install.sh` links the package's entries one by one into a real `~/.claude` (`README.md:94`), so a hand-guided fix costs little. The engineer picked none of the three options the session offered, and this is the plan's own choice. [unverified: this plan's design choice] — superseded by row104: "routes a recheck hit there to `./install.sh` from `<live>` (row90)", because step 2 has no recheck route and hands over no `./install.sh` run
94. `README.md:92-94` documents `./install.sh` as the command that links the entries of `claude/.claude/` one by one into a real `~/.claude`. Its `claude` stow passes no `--adopt`. It passes one `--ignore` per untracked package entry. It runs under `set -e`, so a refused stow ends the run. [verified: `install.sh:6, 382-383, 398-412, 451`] A real directory, a link elsewhere or a non-directory at `~/.claude/skills` makes it exit 1 without stowing `claude-skills`. [verified: `install.sh:346-354, 452-465`] Relocate's `--repair` stow passes `--adopt` and no `--ignore`. [verified: `relocate-claude-config.sh:1041`] With `--adopt`, Stow moves a real target file over the same-named package file and links it, leaving no copy of the package's version. [unverified: the security reviewer's scratch run of GNU Stow 2.4.1 in review round 1797026545]
95. `install.sh`'s un-adopt loop acts on `~/.claude/<name>` only when its realpath is the running checkout's own `claude/.claude/<name>`. [verified by code read, with no test of a link into another checkout: `_stow_migration_lib.sh:318-341`] It skips `plans`, `handoffs` and `briefs`. [verified: `_stow_migration_lib.sh:482-489`] Those three go through a migration that backs up, restores a real directory, leaves the package-side original and asks `[y/N]` on a terminal before deleting it. [verified: `install.sh:197-266`] Each entry the loop moves prints `[install] un-adopted ~/.claude/<name> from stow management to a real entry`. [verified: `_stow_migration_lib.sh:411`] A skipped loop or a failed entry prints a warning, and the run goes on. [verified: `install.sh:290-295, 313-315`] Whether a `claude` process stays running after every session quits, which would skip the loop every time, is [unverified: the first machine's `pgrep` record, Verification step 6 Part 1]. — superseded by row113: "the first machine's `pgrep` record, Verification step 6 Part 1" as the closer, because Verification takes no such record since row104 cut the `./install.sh` re-link, so the claim stays unverified
96. Step 2 re-links a fixed `~/.claude` with `./install.sh` from `<live>`, ended with the gate on its own, in place of `--repair '<live>'`, so the re-link overwrites nothing and links back nothing the engineer left (row94). Step 2's stop names the entries to move. On every pass it also stops on an account dir's direct-child link into a checkout's untracked entry, so no recheck has to cross the session start. Step 5 names the untracked entries left in either checkout's package before the rename. [unverified: this plan's design choice, revising row93 after review round 1797026545] — superseded by row98: "Step 5 names the untracked entries left in either checkout's package", because step 5 now stops on `<live>`'s and names only `<peer>`'s — superseded by row104: the whole row, because step 2 re-links with `--repair '<live>'` again and has no per-pass check
97. The primary form runs `stow -D` on the `claude` package, moves the checkout, then runs `stow -v --adopt -t "$HOME" claude` with no `--ignore`. The `mv failed` restore and `--repair` run the same adopt stow. [verified: `relocate-claude-config.sh:1003, 1009, 1015, 1041`] In a scratch run of that order, each untracked top-level entry left in the package was linked into `~/.claude`, and a same-named real file there replaced the package's copy, with no backup. [unverified: the security reviewer's scratch run of GNU Stow 2.4.1 in review round 1797028028, repeated by the product reviewer in round 1797029260; Verification step 1's row97 controls record it] A real directory at the package's `skills` made the stow abort, with `~/.claude` already unstowed. [unverified: the same two scratch runs and step 1's controls] — superseded by row109: "Verification step 1's row97 controls record it" and "step 1's controls", because the new relocate tests record the changed behavior instead; the row stays as the base script's behavior
98. Step 5 stops before its hand-over while `<live>`'s `claude/.claude/` holds an untracked top-level entry, so the move's adopt stow has nothing to link or adopt (row97). For `<peer>`, which the move never stows, step 5 only names the entries. Changing relocate's three adopt calls to `install.sh`'s per-entry `--ignore` form would remove the cause. The script sits at its line ceiling (row22), so that change stays out of scope unless the engineer widens it. [unverified: this plan's design choice after review round 1797028028] — superseded by row103: the whole row, because the engineer put the change in scope (row100)
99. The package stop has one route that keeps every entry: each link at any depth that resolves into an entry is replaced with the file it reaches, and each entry moves whole into a holding directory outside both checkouts. Step 2's move set misses entries made later, so a named entry can be the account's only copy, and nothing is deleted at that step. The same read gates every `--repair` hand-over, because `--repair` runs the same adopt stow (row97) and the "Manifest path missing" and step-6 entry points do not pass through step 5. [unverified: this plan's design choice after review round 1797029260] — superseded by row103: the whole row
100. The change of the relocate script's three `claude` stow calls to `install.sh`'s per-entry `--ignore` form stays in this plan's scope. [engineer-verified: "Fix it in this PR"] (anchors: root)
101. This plan goes ahead at its `Projected diff:` without a split. [engineer-verified: "Proceed anyway"] (anchors: root) The question's option wording and its estimate of about 445-470 lines were the session's, not the engineer's.
102. The relocate change (M6). Read facts: the primary form runs `stow -D` at line 1003, and the `mv failed` restore, the primary form and `--repair` run `stow -v --adopt -t "$HOME" claude` with no `--ignore` at lines 1009, 1015 and 1041. [verified: `relocate-claude-config.sh:1003-1015, 1037-1041`] The script sources no sibling file, and its 1,100-line ceiling is recorded in `code-file-size-exceptions.toml`, whose test fails a count that differs in either direction. [verified: `code-file-size-exceptions.toml:256-259`; row22] `install.sh` passes `--ignore='^\.claude/<name>$'` per untracked top-level entry, each name escaped by Python's `re.escape`, plus the three names `plans`, `handoffs` and `briefs`. [verified: `install.sh:398-411`; `_stow_migration_lib.sh:214-217, 423-499`] The design and its size are [unverified: this plan's design choice and line estimate after row100]:
    - a helper in the script lists each top-level entry of the package that `git ls-files` does not track, `plans`, `handoffs` and `briefs` included, and turns each into one `--ignore` in `install.sh`'s form;
    - the primary form computes the list before its `stow -D`, and `--repair` before its quarantine. A failure to compute it exits 1 before any change;
    - the three calls pass the list, and the script prints one line per entry it leaves unlinked;
    - about 30 changed lines in the script, and the recorded ceiling rises to its new count. — superseded by row109: the list's `git ls-files`-minus-`find` source, "computes the list before its `stow -D`", "A failure to compute it exits 1 before any change" and "about 30 changed lines", because the three calls drop `--adopt` and take `install.sh`'s form whole
103. Step 5's package stop, its `--repair` gating, its naming of `<peer>`'s untracked entries and their Verification cases are cut (rows 98, 99). The stop and the gating were compounding defensive engineering around the adopt stow that row102 removes in the script. The `<peer>` naming restated what the doc's § "Keeping the old copy" listing shows, which is gold plating under row105. [unverified: this plan's design choice under row105]
104. Step 2's hand-over goes back to the relocate script's own fix plus `--repair '<live>'` with its start tail. With row102's change, `--repair` neither links nor adopts an entry the engineer left, and it prints each one. These are cut, each for the reason given:
    - the `./install.sh` re-link, its five reading rules and the `y` answer: a step the script now does;
    - the named entries to move and the `skills` rule: gold plating, because the script prints each entry it leaves, and its package re-link refuses a real directory at a package entry with a line naming it and the `--repair` route (`relocate-claude-config.sh:489-491`);
    - the per-pass link check and its routes: compounding defensive engineering, because the script's re-stow leaves a legacy adopted entry unlinked and prints it;
    - the naming of what `--repair` quarantines: gold plating, because the run prints each move and its backup path (`relocate-claude-config.sh:361`).

    The `rm` clause stays, because the engineer's own step can delete the checkout's copy of the account's state, no script performs that step, and it is one clause. [unverified: this plan's design choice under row105] — superseded by row109: "its package re-link refuses a real directory at a package entry with a line naming it and the `--repair` route (`relocate-claude-config.sh:489-491`)" as the reason the `skills` rule goes, because that refusal is the `claude-skills` re-link's, and M6's ignore list is what leaves an untracked package `skills` alone
105. The engineer's rule for this plan: "Also you need to interpret additions to the runbook as signs that either (1) more steps need to be automated and/or (2) there's compounding defensive engineering and/or (3) gold plating". [engineer-verified: "Also you need to interpret additions to the runbook as signs that either (1) more steps need to be automated and/or (2) there's compounding defensive engineering and/or (3) gold plating"] (anchors: root)
106. The engineer's "Proceed anyway" choice (row101) stands at a `Projected diff:` of about 496 changed lines. [engineer-verified: "Still proceed (Recommended)"] (anchors: root) The question's option wording and its 496 estimate were the session's, not the engineer's.
107. The relocate script does not automate the legacy folded-layout fix, and step 2 stays a hand-over. [engineer-verified: "No (Recommended)"] (anchors: root) The question's option wording was the session's, not the engineer's.
108. Seven earlier additions, audited under row105. Each is cut down to what none of row105's three categories covers, and the reason for what stays is given:
    - The doc's cases for the gate on its own, gold plating:
      - Cut: the case where no relocate command ran and the case where a primary-form run changed nothing describe one state, so they merge into one item and the doc lists three cases.
      - Kept: the hand-over case, because the skill and § "Undoing a move" use it, and the exit-3 case, as rows 84 and 92 set it.
      - Set aside: the relocate script printing the gate as its own next command. The reasons:
        - It would cost about 40-50 changed lines for the print, its exit paths and a test per branch, taking the projection to about 535, past the 496 row106 covers.
        - It would give the gate's text a second home and could print only `~/.claude`'s form.
        - It would remove no step, because the hand-over case and the no-run case follow no relocate output, and the engineer still reads the whole output (row85).
    - Step 3's five quoted consent items, gold plating:
      - § "Setup" step 2 already says nothing prunes the archive (`docs/agent-branch-records.md:17`), and the opening paragraph says what the key copies (`docs/agent-branch-records.md:3`).
      - The access-boundary item concerns other local accounts, which row86's threat model excludes and row87 applies to every stow user.
      - A warning the archive's own procedure lacks, such as the POSIX-mode quote, belongs in § "Setup" for every setup, not in one caller of it.
      - Kept: one clause showing the opening paragraph with the question, because the opt-in question cannot be answered without it.
    - Part 1's SIGINT cases and their `readlink` and `git` wrappers, compounding defensive engineering, cut. The relocate script sets no `trap` [verified: a grep of `relocate-claude-config.sh` for `trap` finds nothing], so an interrupted run ends with a non-zero status and the start tail's `&&` stops, as the non-interactive failing runs already show [unverified: bash's and zsh's documented signal handling, not run this round].
    - Part 1's 80-column paste cases, gold plating past one case:
      - Cut: every paste but one. Whether a copy from a rendered reply carries a hard newline depends on the rendering, not on the shell or the hand-over.
      - Kept: one paste of step 5's block, the longest hand-over, into `cat`, with nothing run. It is row72's only evidence, every hand-over rests on it, and a split inside a quoted path changes the path with no error.
    - Step 1's real-CLI probe:
      - Cut, compounding defensive engineering: the canary, a read of the real account before and after every real-CLI run in steps 1 and 6, which finds a leaked `HOME` only after the leak's write. One comparison before the probe's first write prevents it, because every later real-CLI run uses the same shell.
      - Cut, gold plating: the contentless-plugin route's smallest-manifest retry, because a refused install already stops the probe as a fixture defect.
      - Kept: the probe and its positive control. The control keeps a failed install from reading as a dropped plugin, and the probe's result spares step 6 an unconditional `register-marketplace` offer to every account on every machine.
    - Part 1's spelling controls, gold plating past one control, because every path check uses the one canonical-form expression:
      - Cut: the account-dir control, which repeats the bad states' linked account dirs, whose stop already needs the canonical form.
      - Cut: the manifest control, which tests a state the hand-over's canonical `<destination>` prevents (row66).
      - Cut: the case-insensitive repeat, which re-runs the same expression for a spelling a user rarely types.
      - Kept: the control for a `<destination>` inside `<peer>`, given through a symlinked parent, because it alone exercises the rule's branch for a path that does not exist yet.
    - Part 1's gate-term controls and two of its three gate-on-its-own states, gold plating:
      - Cut: the gate-term controls, which test the shell's `[ -e ]` and `&&`, not the runbook.
      - Cut: two gate-on-its-own states. The gate's text and its `<dir>` read are the same in every case the doc allows.
      - Kept: the exit-3 state rows 84 and 92 settle.

    The merge takes one line off the doc, and step 3's cut about four off the skill. Verification's cuts change no diff line. [unverified: this plan's design choice and estimates under row105]
109. The three `claude` stow calls take `install.sh`'s form whole: one `--ignore` per untracked top-level entry, and no `--adopt` (M6). Read facts:
    - `install.sh`'s `claude` stow passes no `--adopt`, so a collision at a tracked path makes Stow refuse the whole call, and that is why a git failure that empties its ignore list is safe there. [verified: `install.sh:382-389, 413-415`]
    - The relocate script's own `claude-skills` re-link already stows with no `--adopt`. [verified: `README.md:456`; `relocate-claude-config.sh:497`]
    - Its linked-worktree repair runs git in a subshell with `GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR` and `GIT_INDEX_FILE` unset and `GIT_CEILING_DIRECTORIES` at the checkout's parent. [verified: `relocate-claude-config.sh:823-834`]
    - Its header names `<new-path>` as semi-trusted. [verified: `relocate-claude-config.sh:19-20`]
    - `_make_git_checkout`, with the `_fixture_env` and `_fixture_git` it calls, is defined in the worktrees test module and builds a committed checkout under an isolated git environment. [verified: `test_relocate_claude_config_worktrees.py:45-62`]

    The design [unverified: this plan's design choice; the end states are this plan's reading of Stow's unstow and `--ignore` rules, which the new test records]:
    - One function runs all three calls: `stow -v -t "$HOME"`, the ignore list and `claude`, from the checkout it is given.
    - The list is `plans`, `handoffs` and `briefs`, plus each top-level name that `git ls-files -z --others --directory -- claude/.claude/` prints, nested paths dropped. git runs under the repair's unset and ceiling, in a subshell. Each name is escaped with Python's `re.escape`, as `_stow_migration_lib.sh:214-217` does. [unverified: that `--others --directory` lists an untracked directory once and an empty one at all, per git-ls-files(1), not re-read this round]
    - A git or escape failure warns and goes on without those ignores, as `install.sh:407-414` does. With no `--adopt`, a missing ignore can only make Stow link that entry or refuse the whole call. So each call computes its own list, with no exit before `stow -D`.
    - For each package entry a call ignores, one line names the entry's path in the checkout and says four things:
      - this run left it unlinked;
      - a link into it from an account dir, which this run's `stow -D` removed or `--repair` quarantined, is not re-made;
      - its content is at that path;
      - an account that used it needs that content moved into the account dir.
    - `stow -D` at line 1003 takes no list. With one, a legacy link into an untracked entry would survive the unstow and dangle after the move. Step 6's trigger would then send it to `--repair`, whose quarantine ends at the same loss.

    End states:
    - Primary form and the `mv failed` restore: a legacy link into an untracked entry, at any depth, is removed by `stow -D` and not re-made, and the content stays in the checkout.
    - `--repair`: a dangling legacy link directly under `~/.claude` is quarantined, its move printed, and not re-made. A nested one is left dangling, so step 6's trigger hands `--repair` over again and the rerun changes nothing but reprints the entry's line. It needs a hand move and a nested legacy link together, because the primary form's `stow -D` removes nested links, so this plan adds no guard for it (row105). [unverified: this plan's inference]
    - A real file at an untracked entry's name and the package's copy of it are both untouched.
    - A real file at a tracked path makes the stow refuse, as `install.sh`'s does. The moved bullets after a failed `claude` stow route that exit.

    Alternatives weighed:
    - Dropping `--adopt` alone, with no list. Stow would link every untracked entry, and a real entry at an untracked name would make it refuse the whole call after the move. Row100 chose the per-entry form.
    - Keeping `--adopt` and hardening the list. The list would need an exit before `stow -D`, a compute-first order and an exit on each of three failures, all to make `--adopt` safe, and `--adopt` would still replace a tracked file with a local copy and keep no backup.
    - Sourcing `_stow_migration_lib.sh` from the checkout. It would run code from the semi-trusted `<new-path>`, and the script's size exception rests on its sourcing no sibling file (`code-file-size-exceptions.toml:259`).
    - The lib's tracked-set-minus-`find` derivation, ported. It needs about twice the lines of one `--others --directory` call for the same set of names.

    The script's M6 share is about 30 changed lines, re-derived against this form rather than the lib's port. — superseded by row113: "take `install.sh`'s form whole", "from the checkout it is given", "nested paths dropped" and "For each package entry a call ignores", which row113 completes and states as exact rules; "says four things" with its second and fourth items, "a link into it from an account dir, which this run's `stow -D` removed or `--repair` quarantined, is not re-made" and "an account that used it needs that content moved into the account dir", because the line claims only what the `claude` stow did and says nothing about account dirs; the `--repair` end state, which holds only for a name with no leading dot; and the `[unverified]` clause on `--others --directory`, which git-ls-files(1) settles
110. Round 1797032051's other findings, sorted under row105 [unverified: this plan's design choice under row105]:
    - Changed, adding no runbook step:
      - The entry's config-dir question asks only for dirs whose `settings.json` or `hooks` links into a checkout of this repo, so an account that never used this repo is not named. Wording only.
      - The entry derives the phase with no archive `--check`, which step 3 runs only after a yes. A deletion.
    - Not added:
      - A step-6 clause reporting a named dir that does not link this repo: gold plating, because the reworded question keeps such a dir out.
      - A sourced-seam test of the escape over `.`, `+`, `[` and a space: gold plating. The function calls `re.escape` unchanged, and with no `--adopt` an under-escape can only make Stow link that entry or refuse. The primary-form case's dotted name and its tracked sibling pin the escape and the anchor.
      - A `mv failed` restore case and a tracked-path collision case: gold plating. The restore runs the same function as the primary form, and a collision is Stow's own refusal.
    - Cut from Verification step 6 Part 1, gold plating:
      - the clean run of step 2's `--repair '<live>'` for a folded `~/.claude`;
      - the run of step 2's hand-over for a folded non-default dir.

      Step 6's `--repair` clean runs and the exit-3 gate case run the same tail and gate. The hand fix is the engineer's own act, and the `rm` clause names its one hazard. Step 2's render check uses the fixture's account dir linked to the first clone, so no fixture needs a folded `~/.claude`. — superseded by row113: "pin the escape and the anchor", because the sibling pins the escape only; and "a tracked-path collision case" among the cases not added, because the existing `claude-skills` collision case gains a `claude` arm
111. This plan goes ahead at a `Projected diff:` of about 535 changed lines, and that figure replaces row106's for Verification step 4's size gate. [engineer-verified: "Proceed at about 535 (Recommended)"] (anchors: root) The question's and option's wording and the 535 estimate were the session's, not the engineer's. — superseded by row114: "that figure replaces row106's for Verification step 4's size gate", because step 4's gate now keys to row114's about 555
112. The new relocate test file, `test_relocate_claude_config_untracked_entries.py`, stays in this PR and is not inside row49's deferral. [engineer-verified: "Stays in this PR (Recommended)"] (anchors: root) The question's and option's wording were the session's, not the engineer's.
113. Round 1797033884's corrections to M6's function, its tests and the ledger. Read facts:
    - `install.sh`'s `claude` stow also passes `--ignore=(^|/)\.DS_Store$`, and the relocate script's `claude-skills` re-link spells the same pattern. [verified: `install.sh:428, 451`; `relocate-claude-config.sh:496-497`]
    - With `--directory`, `git ls-files --others` prints a wholly untracked directory once, with a trailing slash. It lists an empty directory unless `--no-empty-directory` is given. It applies no ignore rules unless an `--exclude*` option is given. [verified: git-ls-files(1), git 2.54, its `--directory`, `--no-empty-directory` and `--ignored` entries] An untracked path inside a tracked directory therefore prints in full, as `claude/.claude/hooks/__pycache__/`. [unverified: inferred from the `--directory` entry, which the new test's `hooks` fixture records]
    - Stow ends-anchors every `--ignore` pattern itself, as `qr{($regex)\z}`. [verified: GNU Stow 2.4.1, `bin/stow:585`]
    - Stow exits 1 when a conflict aborts it. [verified: GNU Stow 2.4.1, `bin/stow:495-496`]
    - The `--repair` quarantine walks `"$dir"/*` with no `dotglob`, so it never visits a name starting with a dot. [verified: `relocate-claude-config.sh:372-385`]
    - The worktree repair canonicalizes the checkout before setting its git ceiling, and the three `claude` stow calls pass the path as given. [verified: `relocate-claude-config.sh:831, 876, 1009, 1015, 1041`]
    - The `claude-skills` re-link's lack of `--adopt` is pinned by a whole-script case, and no case pins it for the `claude` package. [verified: `test_relocate_claude_config.py:641-656`; a grep of `test_relocate*.py` for `adopt`]

    The function, completing row109 [unverified: this plan's design choice]:
    - Each stow call passes `stow -v`, the ignore list, the `.DS_Store` ignore, `-t "$HOME"` and `claude`, as `install.sh:451` does. One script-level variable holds the `.DS_Store` pattern, and line 497 uses it too.
    - git runs as `git -C <canonical checkout> ls-files -z --others --directory -- claude/.claude/`. `<canonical checkout>` comes from `canonicalize_for_comparison`, as line 876 does, so the ceiling is an absolute path. Stow's `cd` keeps the path as given.
    - The call passes no `--exclude-standard`, so ignored entries count, as they do in `install.sh`'s set.
    - A printed path enters the list only when no `/` remains after removing `claude/.claude/` and at most one trailing `/`. A path inside a tracked directory is dropped, never cut to its first component, because that component is tracked.
    - The list holds each name once.
    - M6's line prints once for each name in the list that exists at `<checkout>/claude/.claude/<name>`, a link included. So `plans`, `handoffs` and `briefs` print only when present.
    - The line names the entry's path in the checkout and claims only what this run's `claude` stow did: it left the entry unlinked, and `~/.claude` has no link to it. It says nothing about other account dirs, because the listed-dir walk re-points their dangling links into the checkout, untracked entries included. [verified: `relocate-claude-config.sh:662-705`]

    The `--repair` end state, in place of row109's:
    - `--repair` quarantines a dangling legacy link directly under `~/.claude` whose name does not start with a dot, prints the move, and does not re-make the link.
    - A legacy link that is nested, or whose name starts with a dot, stays dangling. Step 6's trigger then hands `--repair` over again, and the rerun changes nothing but reprints the entry's line. [unverified: this plan's inference from lines 372-385]
    - That residual arises only when the checkout moved by a route other than the primary form, such as the engineer's own `mv`, and such a link exists. The primary form's `stow -D` removes a legacy link before its move, at any depth and whatever its name. [unverified: this plan's reading of Stow's unstow]
    - This plan adds no guard for the residual (row105).

    The tests [unverified: this plan's design choice under row105]:
    - The fixture's names carry no leading dot, so the `--repair` arm stays inside the quarantine's reach.
    - A `.gitignore` at the checkout root names the untracked file and directory and `__pycache__/`, as this repo's `.gitignore` names its runtime entries. A helper that gained `--exclude-standard` would then drop them and fail the case.
    - An untracked `__pycache__` file under the committed `hooks` pins the nested-path rule.
    - Absence is an `os.path.lexists` check, so a dangling link fails it.
    - The untracked directory is named `plans`, so the static list and git's output both name it, as they do for a legacy entry this repo's `.gitignore` names (`.gitignore:33, 192, 195`). The untracked file `a.b` is a name only git's output gives.
    - The output assertion pins the exact set of M6 lines. That one assertion also fails on a line for `handoffs` or `briefs`, which are absent, on a line for `hooks`, on `plans` printed twice, and on no line for `plans`.
    - `test_conflicting_real_file_is_kept_not_adopted` gains a `claude` arm beside its `claude-skills` one, which pins the dropped `--adopt`. Row110's reason for not adding a collision case answered whether Stow refuses, not whether the script passes `--adopt`. The arm extends the sibling's existing case, so it adds no case.
    - The dot-position sibling pins the escape only. Stow's own `\z` makes a missing `$` change nothing, and the leading `^` guards no path a package holds, so the fixture gains no second sibling.

    The skill's `rm` clause keeps "no `-r`" as a plain instruction and gives only the trailing slash as the hazard, as `docs/agent-branch-records.md:31` words the same removal. An `rm -r` of a link with no trailing slash removes only the link. [unverified: the product reviewer's reading of GNU and BSD `rm` in review round 1797033884, not run]

    Ledger corrections:
    - Row104 voids row96 and restores step 2's `--repair '<live>'` ending. So the row96 markers on rows 63, 89 and 93 are replaced. Row63's and row89's markers now name a Verification closer that no step runs, and row93's names the `./install.sh` route row104 cut.
    - Row97's marker cites row109, whose text says the new tests record the end states.
    - Row95's closer names a record Verification no longer takes.
    - Row108 counts seven additions, one per top-level bullet.
114. This plan goes ahead at about 555 changed lines without a split. [engineer-verified: "Proceed at about 555 (Recommended)"] (anchors: root) The question asked whether to re-approve at about 555 now or keep Verification step 4's check, and the unchosen options were "Keep the step-4 check" and "Split the relocate change out". Read against that question, step 4's size gate keys to about 555 in place of row111's figure [unverified: this plan's reading of the answer]. The question's and options' wording and the 555 estimate were the session's, not the engineer's. — superseded by row116: "step 4's size gate keys to about 555 in place of row111's figure", because the gate now keys to row116's about 599
115. Two runbook additions are cut, under the engineer's rule at row105 that a runbook addition is cut or automated. [unverified: this plan's design choice]
    - Step 3's key read after a real run that does not end at `Archive: ready`. The skill shows each real run's output instead. A failed run's own stderr line already says the key may be on, what that costs and how to turn it off. [verified: `setup-branch-records-archive.py:167-173`]
    - Two clauses of step 2's folded-layout fix:
      - "outside a Claude Code session", because the hand-over lead's first item already says to quit every session and run from a plain terminal (M3);
      - "once `[ -L '<dir>' ]` holds", because a plain `rm` with no `-r` refuses a directory, so the guard protects nothing the `rm` clause leaves exposed. [unverified: POSIX `rm`'s rule for a directory operand without `-r`, not re-read] — superseded by row117: "A failed run's own stderr line already says the key may be on", which holds only for a run that ends through the script's handlers; and the `[unverified]` closer on `rm`, which a probe settles for macOS `/bin/rm`
116. This plan goes ahead at about 599 changed lines. [engineer-verified: "Proceed at about 599 (Recommended)"] (anchors: root) The question was "PR size, at 599". Its options were "Proceed at about 599 (Recommended)", "Trim toward 555" and "Split the relocate change out", and the engineer selected the first. Read against that question, Verification step 4's size gate keys to about 599 in place of row114's figure [unverified: this plan's reading of the answer]. The question's and options' wording and the 599 figure were the session's, not the engineer's. — superseded by row119: "Verification step 4's size gate keys to about 599 in place of row114's figure", because the gate now keys to row119's about 690
117. Round 1797047184's corrections to row115:
    - A real run that started the key write and ends through the script's own handlers, by an exit 1 or by SIGINT, SIGTERM or SIGHUP, prints the key line. After a caught signal it also prints a line routing to § "Setup" step 6. [verified: `setup-branch-records-archive.py:174, 397, 612, 617`]
    - A SIGKILL, or a call stuck in uninterruptible I/O past all three signals, can leave the key on with no key line. [verified: `setup-branch-records-archive.py:95-96, 101-106`] Step 3's 600000 ms Bash `timeout` makes such a kill reachable.
    - Whether the Bash tool's timeout sends SIGTERM, which the script catches, or SIGKILL is [unverified: vendor behavior, not run].
    - So the key read's cut covers every failure except a run killed past the script's handlers. That run is § "Setup" step 6's interrupted run (`docs/agent-branch-records.md:34`: rerun `--check`, report its lines, remove nothing), which the skill already follows, so the skill adds no line for it (row105). [unverified: this plan's design choice under row105] Verification step 5's comparison checks that step 6's wording covers a run the tool's timeout killed.
    - Plain `rm` with no `-r` refuses a directory operand: macOS `/bin/rm` exits 1 with "is a directory" and removes nothing. [verified: probe on macOS /bin/rm, round 14, run by the testing, security and platform reviewers] GNU `rm` was not run. [unverified: GNU `rm`]
    - Step 2's `rm` operand is the account dir's own path, never its canonical form, because a folded `~/.claude`'s canonical form is `<live>/claude/.claude`, the checkout's copy of the account's state. [unverified: this plan's design choice]
118. `claude/.claude/hooks/tests/test_stow_packages.py` joins this plan's Critical files. [engineer-verified: "Keep it (Recommended)"] (anchors: root)
119. This plan goes ahead at about 690 changed lines. [engineer-verified: "Proceed at about 690 (Recommended)"] (anchors: root) The question was "The branch is at 687 changed lines excluding the plan, and the step 6 check fix will add a few. The plan still records your approval at about 599; a later answer of about 681 reached me only through the handoff. Do you approve proceeding at about 690?", and the engineer selected "Proceed at about 690 (Recommended)". Read against that question, Verification step 4's size gate keys to about 690 in place of row116's figure [unverified: this plan's reading of the answer]. The question's and options' wording and the 687 and 690 figures were the session's, not the engineer's.

**Mechanism justifications:**

- **M1: move the section to `docs/repo-relocation.md` and leave the README one pointer line** (anchors: root, row1, row4, row5, row6, row8, row9, row13, row15, row20, row21, row22, row23, row24, row26, row29, row34, row38, row47, row50, row51, row54, row60, row62, row63, row65, row73, row74, row76, row79, row80, row83, row84, row85, row88, row92, row108, row109).
  - The doc opens with the README section's body, from the paragraph under `### Repo relocation` through the manifest paragraph (lines 443-512 today), then the macOS hardening paragraph (line 514 today). Only the heading levels, the relative links and the indentation of list items under a new heading change.
  - It adds these sections, whose new prose totals at most 77 lines:
    - § "Per-machine procedure": one paragraph saying the ordered checklist is `/repo-relocation`, this doc is its reference, and the archive step's reference is `docs/agent-branch-records.md` § "Setup". It also carries three items:
      - "The first machine is the canary: correct the runbook for any step that misfired before the next machine runs it."
      - "A correction uses placeholder paths and names, and quotes no path, branch name or output from the run." (G2)
      - Run step 5's hand-over only while no git command runs in either checkout or any of their worktrees, a pager or an editor's git integration included. Many git commands start a background maintenance run that detaches by default (git-config(1), `maintenance.autoDetach`; row60). It then lists when else to wait, one condition per item:
        - after the engineer's own commits, merges and fetches in either checkout;
        - after a session start there on a non-default branch, whose divergence check fetches (row65);
        - while a scheduled run that `git maintenance start` registered may be active.
    - § "Re-linking and recovery": a heading over the moved bullets from the one on the `claude-skills` package through those on the `re-stowing at` line (`README.md:456-504` today). It holds every route for a failed, stalled or interrupted run, the interrupted-run and stall bullets included (row69), so every hand-over and step 6 can cite it alone.
      - It opens with the session-start rules, their one home (M3). They govern every relocate command, whether `/repo-relocation` hands it over or a bullet below or the run's own retry line names it in its bare form (row76).
      - A lead sentence says that each such command runs from a plain terminal with every Claude Code session quit, as `env -u CLAUDE_CONFIG_DIR '<home>/.local/bin/relocate-claude-config' <arguments>`, so neither the terminal's `PATH` nor its `CLAUDE_CONFIG_DIR` picks the copy or the account. Then one item each:
        - End the command on the same line with the start tail, which M3 defines, its placeholders and both account forms spelled out.
        - Once every session is quit, start the next one, under any account, only through a relocate command's start tail or through the gate on its own in three cases. The start tail starts a session only after `Done.`. The reason: a failed run can leave `~/.claude/hooks` unstowed, and an account whose `settings.json` does not resolve loads no hooks or deny rules. The three cases:
          - where `/repo-relocation` or § "Undoing a move" hands it over that way, with the `<dir>` that hand-over names;
          - when nothing changed since the quit, because no relocate command ran or a primary-form run's output shows that nothing changed (`README.md:494` today), with `<dir>` the path `~/.claude-config-source` names (row85, row108);
          - when a run exited 3, its output holds the `re-linking failed for:` line, and the engineer has read the whole output, with `<dir>` that same path (row84, row92).
        - The first prompt in the session the gate starts is `/repo-relocation`, because a name-only skill runs only when named (`docs/skills.md:70`). After a run that changed nothing, it asks for the destination again. To continue after a finished move, such as one that left the peer in place, answer that question with the path `~/.claude-config-source` names.
        - That session keeps the launching terminal's environment, apart from `CLAUDE_CONFIG_DIR` and whatever a shell hook that runs on `cd` changes. direnv's zsh hook is one, so under zsh the session takes `<dir>`'s direnv scope (row73, row80).
      - The rules add no route, so nothing in the section contradicts the moved bullets.
    - § "Importing a peer clone's worktrees":
      - One bullet on the order: the import runs before the move, so the move carries the new worktrees (row24). The peer is renamed aside only when the destination is its path, and the `--repair` trigger in `/repo-relocation` decides whether `--repair` follows (M3).
      - After the rename, never run `git` in a linked worktree the peer recorded, inside the aside copy or outside it, because its `.git` file now names the live checkout's record. Copy files out instead.
      - Before the rename, carry the work each report item holds, one route per item, each keyed by the report's own words (row62):
        - `skipped <path>: uncommitted changes`: commit it in the peer and rerun. A stash leaves the work behind.
        - `stashes <n>` with `<n>` above 0, `skipped <path>: detached HEAD`, or a `skipped` line on the branch name: put the work on a branch with a name the import accepts, commit it in a peer worktree, and rerun.
        - Any `skipped` line not named above, `fetch failed` included: fix the cause it names, leave no stale lock, and rerun.
        - A `held` line answering `yes` or `unknown`, or a `skipped` line the rerun repeats: for `unknown` or a repeated `skipped` line, first check the peer worktree's status by hand. Then bring the commits or changes into the live branch by hand. The check comes first because a worktree whose status check cannot run may hold uncommitted work (row83, `docs/scripts.md:462`).
        - `unpushed <branch>`: fetch it into the live checkout, or push it from the peer, which publishes its commits to `origin`.
      - Work left behind stays only in the old copy. Copy files out of its linked worktrees, and read commits and stashes from its main tree with read-only commands.
      - When the import refuses two clones of one repository over their origins, such as after the repository was renamed or transferred, set one clone's `origin` URL to match with `git remote set-url` and rerun. The comparison ignores the host, so an SSH host alias alone is not a cause (row62).
      - It links the `docs/scripts.md` import entry for what the script imports, carries and skips, and records the rehearsal's result (Verification step 1).
    - § "Keeping the old copy":
      - The runbook keeps the old copy, `<peer>.aside` or a `<peer>` left in place, and deleting it is the reader's own later choice (row47).
      - Deleting it loses everything the import did not carry, which the linked `docs/scripts.md` entry lists (row15). The report's test for unpushed commits is only as current as the peer's last fetch.
      - Before deleting it, run the entry's `diff -r` check for each imported or held branch, with the peer worktree's path under `<peer>.aside` after a rename. The import never compares its `agent-reviews/` copy again after a run.
      - Deleting it is unsafe while the live checkout's `.git/objects/info/alternates` names a path in it, because the live checkout then borrows objects from it. The entry's alternates paragraph gives the repack route (row62).
      - Deleting it is unsafe while a link in `~/.claude`, `~/.local/bin` or any account dir resolves into it, because that account then loses its settings, hooks and deny rules. `/repo-relocation`'s account check names such accounts among the dirs it checked. Re-link one from the live checkout with whatever linked it first, because listing it and running `--repair` re-points only a link that dangles (row51).
      - It is also unsafe while `git -C <copy> -c core.fsmonitor=false status --ignored --untracked-files=normal --short` names a path from `.gitignore`'s "Claude Code CLI-managed runtime state" block, because that path holds an account's own state. `--untracked-files=normal` keeps a user's `status.showUntrackedFiles=no` from emptying the listing (row79), and `-c core.fsmonitor=false` pins the input the import also pins (`import-peer-worktrees.sh:43`).
    - § "Undoing a move", in this order:
      1. Run the primary form with the old path as the destination, in § "Re-linking and recovery"'s form for a relocate command but with no start tail, and give a retry of it none either.
      2. When the peer was renamed, rename `<peer>.aside` back only after step 1's run printed `Done.` (row69), with `[ -e '<peer>' ] || mv '<peer>.aside' '<peer>'`, so a misread result never moves the aside copy inside the checkout.
      3. Start the next session with the start gate on its own, with `<dir>` the old path. In it, answer `/repo-relocation`'s `<destination>` question with the old path. The manifest now names that path. The skill then runs the after-move checks, with `--repair` only on its trigger. Its account check names an unlisted dir that ran from the peer and resolves into `<peer>` again. Leave that dir as it is, and re-link only the listed ones, as step 4 says.
      4. After a rename, re-link into `<peer>` each listed account dir that ran from the peer, because the undo re-points its dangling links into the old path (row51).

      The section also says:
      - What stays dropped whatever the engineer does: markers and ledger rows keyed to the intermediate path, and any archive copies.
      - Undoing leaves the `agent_branch_records` key on wherever step 3 turned it on, and `docs/agent-branch-records.md` § "Ledger copies" says what turning it off does.
    - § "State keyed by path", which lists:
      - Review markers, the branch ledger, round state and the diff-size override (row9, row54), per origin:
        - These trees pick up the peer's keyed state: the root, an imported worktree that kept its peer name, and a live worktree on a path-and-branch pair the peer used.
        - Markers match only the content they reviewed, so they pass nothing unreviewed.
        - The diff-size override is not bound to content, so a "Proceed anyway" given on the peer's branch also releases the live tree's next commit on that branch.
        - Read a tree's inherited ledger rows with `review-ledger.sh render` before its next review.
        - Every other live-checkout tree loses its keyed state, so its next commit and push need fresh `/code-review` and `/ready-for-review`, and its earlier ledger rows no longer show (row26).
      - Claude Code's per-project directories, auto-memory and transcripts (row20), and each account's trust record for the root path (row54):
        - If Claude Code keys the directory by path, the survivor takes the one at the peer's former path.
        - Copying the live checkout's own directory over under `<config-dir>/projects/` is the engineer's manual step.
        - Keep a copy of the existing directory first, and merge same-named files such as `MEMORY.md` by hand rather than replacing them.
      - Place nothing at the old live path while any account's trust record for it, its `.claude.json` entry for that path, stands. The record stays after the move. Anything later placed at that path, such as a fresh clone of a fork, then opens as trusted, and the plugin bootstrap hook installs the plugins its checked-in settings enable (row54).
      - An account dir that itself resolves into either checkout keeps its runtime state there, credentials and `claude-config.toml` included (row63).
        - After a rename and move, one resolving into the peer reaches whatever the survivor holds at that position, another account's state included.
        - A tree-folded `~/.claude` resolving into the live checkout can start without its state, every key at its default.
        - `/repo-relocation` stops before the move until each such dir is a real directory outside both checkouts whose `settings.json` and `hooks` resolve into the live checkout.
      - The archive bullet, which this section holds once and the skill's step 2 shows: "The move gives each of the live checkout's in-flight branches a new ledger key, so their old ledger files all stop taking rows at once. The retention sweep that already runs on each `review-ledger.sh append` (30 days) and `clear-stale` (`cleanupPeriodDays`, floored at 30) then treats each like any other stale file. With the `agent_branch_records` key off, its default, the sweep deletes the file with no copy. With it on, the sweep copies the file first, and the copy has no age bound." [verified: `docs/agent-branch-records.md:3, 176, 196, 198, 199`]
      - Pending handoff and brief files naming an old worktree path, and the peer's own, which now start sessions in the survivor (row21).
    - § "State keyed by path" does not repeat the moved bullet on what outside the repo names the old path (`README.md:510` today).
  - Per-account state in the new prose is written `<config-dir>/...`, never as a literal `~/.claude/projects/` or similar path, because `test_per_account_path_contracts.py` fails on those.
  - No line in the doc spells a `config-set.sh <key> <value>` call (row13).
  - The README and reference edits:
    - README: it loses the TOC line `- [Repo relocation](#repo-relocation)` and the section from its `### Repo relocation` heading through the blank line before `### Private-project redaction` (lines 29 and 441-515 today). It gains one line pointing at `docs/repo-relocation.md` in its Docs section. The `config-set.sh cost_ledger_recording true` block above the heading stays (row5, row13).
    - References: the five live references re-point to the doc, label and URL both (row5).
    - Script: its three README-reference edits change no line count. M6's function changes it, and the size exception's ceiling follows the new count (row109). Line 922's text says "in the claude-config checkout", because the installed copy runs from any directory.
    - CHANGELOG: the record at line 221 stays.
  - Set aside: folding the section into `docs/scripts.md`'s entry. That file is a one-entry-per-script index, and a feature doc beside it is the existing shape (`docs/agent-branch-records.md`).
- **M2: a name-only `/repo-relocation` skill holding only the order and the checks** (anchors: root, row2, row11, row12, row18, row19, row27, row30, row37, row38, row39, row40, row41, row47, row52, row53, row55, row58, row59, row60, row61, row62, row63, row65, row66, row70, row74, row106, row108, row110, row115, row117, G1).
  - Each step names who runs it, its check, its action and its check after. Reference, recovery and output meanings stay in the doc, the merged scripts' docs and the scripts' output, so the skill restates none of them.
  - Keep rule: "A check stays in the skill only when its result changes the next command and no script's exit status or output can supply it." Its earlier second clause kept a check when an irreversible step followed. Row47 removed that step, so the clause is gone. The kept checks:
    - The `cmp` of the installed relocate copy and the manifest read. They decide whether `./install.sh` runs first, and a stale installed copy cannot report itself.
    - The session's common dir against the manifest, read at the resume entry only when a peer exists. The import takes the live checkout from its working directory, so from a third clone of the same origin it would import into a clone the move leaves behind, and no refusal names that case (row62). No other step reads the session's directory.
    - Each account dir's existence and realpaths, read at the resume entry in every phase. They decide which accounts get step 5's notice, which need re-linking and which the account questions offer. The move names a listed dir only by its line number and says nothing about a link that still resolves (row51).
    - The stop for an account dir that itself resolves into either checkout. The move never re-links a dir inside the checkout and refuses a folded target only after the move (row63).
    - § "Setup" step 1's `--check`, once per account dir. It shows which accounts the engineer still has to choose among, and the real form reports only after it writes.
    - The peer's realpath containment, the refusal of a destination inside the peer and `<peer>.aside` absent. The engineer's plain `mv` and the move refuse none of them.
    - The import's `Import: complete` line, because the import's exit 1 also covers a refusal (M4). The Bash call's `timeout` bounds the run, and a killed run fails this check (row55).
    - The alternates read before step 5's hand-over. Neither the import nor the move reads that file, and a live checkout that borrows objects from the peer loses them at the rename (row62).
    - The dangling-link scan and the per-account marketplace check (M3). The move reports their results, if at all, only to the engineer's terminal, and exits 0.
  - Cut, per row38: the `prunable` comparison, `df -P`, the `--allow-outside-home` statement, the macOS flag check and Verification's config digests.
    - The comparison had no carrier across the session boundary between steps 5 and 6.
    - The script's `mv failed` line names a cross-device rename and restores the stow state (`relocate-claude-config.sh:1007`), and the moved exit-1 bullets give the retry.
    - The script refuses a destination outside `$HOME` before any change and names the flag (`relocate-claude-config.sh:290, 299`).
    - The hardening flag becomes a reminder in step 5's hand-over, not a check.
    - "Writes nothing" is PR 1's and PR 2's claim, and their own tests own it.
  - Cut after row47, because the deletion was their only reason or a script's output supplies their result:
    - The pre-rename recheck (the import's dry run and `git -C <peer> status --ignored --short`), the aside listing and the `stash list` read.
    - The import's dry run before the real run. The real run writes only in the live checkout, and a rerun adds no worktree for a branch already imported.
    - The skill's own origin-URL comparison. The import refuses a mismatch itself, so one normalization rule replaces two that had to agree. Row38's option listed it as kept while the rename still led to a deletion, and row59 records the engineer accepting the cut.
    - The bounded `git worktree list --porcelain`. Its result changed no command, and the primary form prints the same records to the engineer (`relocate-claude-config.sh:858-864`).
  - Cut after row58: the `lsof` idle-git check, its stop and its repeat in the hand-over block. The import's fetch no longer starts the maintenance run it watched for (row60).
  - Account forms: the skill reaches `~/.claude` as `env -u CLAUDE_CONFIG_DIR <command>`, and every other account dir with a literal `CLAUDE_CONFIG_DIR='<dir>'` prefix (row53). A bare run would reach whichever account the session runs under, and a prefix naming `~/.claude` reaches different account state. So each account is offered once, under its own path.
  - Path comparisons use the canonical form of both sides, per the Approach's path rule. `install.sh` writes the manifest canonical, but the primary form writes the destination as typed (row66). A symlinked parent gives one directory two spellings, and so does a letter-case variant on a case-insensitive volume. Only the external `/bin/pwd -P` folds the letter case, whatever the shell (row70). A string comparison would then miss an equality or containment the resolved paths hold. The hand-over passes the canonical `<destination>`, so the manifest the move writes stays canonical.
    - Set aside: folding letter case on both sides, which is wrong on a case-sensitive volume, and `test -ef`, which answers equality but not containment.
  - The archive step restates no part of § "Setup". It shows the doc's opening paragraph with its question and follows that section for each chosen account (row61, row108).
  - The archive consent is the engineer's own message per account, which § "Setup" requires before each real run. No permission rule adds a second layer. Setting that account's key back to false stops further copies (`docs/agent-branch-records.md:11, 199`).
  - It runs to at most 125 lines, its cap, and the `Projected diff:` counts it at 112 (row106, row108). Commands stay inline except step 5's hand-over block, and no stop condition is dropped for length.
  - A gate step runs the skill only when the engineer asks, as `/resume-context` does.
  - The skill never edits `transcript-config-dirs` and never runs `git worktree prune`.
  - The denial rule and the two path rules head the Approach's order (CLAUDE.md § "Safety", "NEVER route around a denial"). A probe result never turns a refusal into a planned hand-over (row19).
  - Set aside:
    - A CLAUDE.md rule, which is always-loaded context for a once-per-machine task.
    - A plugin skill, which `skillOverrides` cannot set (G1).
    - `disable-model-invocation`, which `test_skills.py` bars for name-only skills (row11).
- **M3: the per-machine order and its stops** (anchors: row7, row8, row15, row24, row25, row35, row38, row42, row47, row51, row58, row60, row62, row63, row65, row66, row68, row69, row71, row72, row73, row75, row76, row78, row79, row84, row87, row88, row89, row90, row91, row92, row93, row94, row95, row96, row97, row98, row99, row102, row103, row104, row105, row107, row108, row109, row110, row113, row115, row117).
  - The order is the Approach's numbered steps, each with its condition, and it ends at the after-move checks with no deletion step (row47).
  - The account-dir stop runs at step 2, before the archive step and the import, so no account's setup or state lands in a dir the move would hand to another account (row63). It applies in either branch, because a dir resolving into the live checkout also loses its state at the move.
  - The import runs before the move, so the move carries the new worktrees (row24).
  - The destination is the engineer's answer, defaulting to `<peer>` when a peer clone exists (row35). The peer is renamed aside only when the destination is `<peer>`, because the primary form refuses an existing destination (row7).
  - A destination inside `<peer>` is refused, so the live checkout never sits inside a copy the engineer may later delete.
  - The check before the rename requires `<peer>.aside` absent, because a `mv` onto an existing directory moves the peer inside it. The resume entry reads an aside copy as progress only when nothing exists at `<peer>`, so a leftover with the peer still in place reaches this check.
  - The alternates stop runs before the hand-over in either branch. The import entry's repack route must run while `<peer>` still sits at its path, and in the stay-in-place branch the stop costs only the engineer's confirmation (row62).
  - No check looks for git activity (row58).
  - The session-start rules have one home, the opening of the doc's § "Re-linking and recovery" (M1). The engineer holds that doc with every session quit, and after a failed move `~/.claude/skills` can dangle, so the skill is out of reach exactly when a retry is due. Every hand-over cites the rules, and they govern every retry the moved bullets name.
  - The start gate is `[ -e '<account dir>/settings.json' ] && [ -e '<account dir>/skills/repo-relocation/SKILL.md' ] && cd '<dir>' && <account form> claude`. A relocate line's start tail is ` && ` followed by the gate. `<dir>` is the checkout the hand-over leaves live. `<account dir>` and its form (M2) are:
    - `<home>/.claude` at step 2;
    - the account the engineer named at step 5, in step 5's block;
    - after step 5, the account this session runs under, which the resume entry asks for with no default, or takes as `~/.claude` when that is the only account dir.
  - The doc holds the gate's text. The skill reads the doc's rules before its first hand-over and builds each hand-over from them with literal canonical paths (row66). Step 2's `rm` operand is the one exception: it is the account dir's own path, never its canonical form (row117).
  - Every relocate line the skill hands over ends with the tail: step 2's `--repair '<live>'`, step 5's primary form and every `--repair '<destination>'`. The skill hands the gate over on its own in one place only, to end step 2's fix of a dir other than `~/.claude` when `~/.claude` needed none. The doc's rules list every other case.
  - A session starts only when the relocate run exits 0, both files exist and `<dir>` exists. The run exits 0 only after printing `Done.` (row69). A failed, refused or interrupted run starts none, and the engineer reads its whole output where it printed. Exit 0 also means `~/.claude`'s hooks, which every account that loads this repo's `settings.json` runs, are stowed again.
  - The hand-over lead, defined once in the skill, opens every hand-over. One item each:
    - quit every Claude Code session, and run what follows from a plain terminal;
    - read the rules of § "Re-linking and recovery" first, in the copy of `docs/repo-relocation.md` where the checkout sits before the hand-over runs;
    - when no session starts, follow that section's routes in `<dir>`'s copy, or in the old path's copy when nothing moved;
    - the line's part from its first ` && [ -e` on is the start tail, which ends every retry;
    - the first prompt in the session it starts is `/repo-relocation`.
  - The lead's first and last items repeat two of the doc's rules. The lead is read in the session before it is quit, and the doc after, so each copy must stand alone (CLAUDE.md § "Engineering Judgment", single-source exception 2).
  - Step 5's hand-over, with literal canonical paths (row66). Its block holds only lines meant to run on paste, because native zsh runs a pasted `#` line as a command. Its lead is prose outside the fence: the hand-over lead, then two items of its own:
    - wait to run it as the doc's § "Per-machine procedure" says (row60, row65);
    - if the engineer set the macOS hardening flag on either checkout, run `chflags nouchg` on it first, because the flag blocks the rename and the move.
  - The fenced block, two lines:
    - `[ -e '<peer>.aside' ] || mv '<peer>' '<peer>.aside'`, only when renaming. A whole-block re-paste after a partial run then leaves the live checkout in place, because the relocate refuses the existing `<destination>` before any change (row7).
    - `env -u CLAUDE_CONFIG_DIR '<home>/.local/bin/relocate-claude-config' '<destination>'`, followed on the same line by the start tail. It names the installed copy step 2's `cmp` checked, in `~/.claude`'s account form (M2), so neither the terminal's `PATH` nor its `CLAUDE_CONFIG_DIR` picks the copy or the account.
  - The skill routes no failed run itself. The moved bullets key on the exit status, the error lines and the last stage line (row69). The terminal holds the whole output, an exit-3 run's `re-linking failed for:` line and its causes included (`relocate-claude-config.sh:955-972`), and a report relayed into a later session loses part of it. The skill restates none of the bullets, so it cannot contradict them.
  - The `--repair` trigger, which the skill carries verbatim: "Run `env -u CLAUDE_CONFIG_DIR '<home>/.local/bin/relocate-claude-config' --repair '<destination>'` when `~/.claude-config-source` names a path that does not exist, or when the scan finds a dangling link whose text ends in `/claude/.claude/<p>`, `/claude/.local/bin/<p>` or `/claude-skills/<p>`, where `<p>` is the link's path below the scanned dir and that same package path exists under `<destination>`."
    - `--repair` restores each such link: by re-stowing directly under `~/.claude` and `~/.local/bin`, and by re-pointing in a listed dir (row51).
    - Any other dangling link is reported and left, because `--repair` would not restore it.
    - A run the trigger starts also quarantines every other dangling entry directly under `~/.claude` and `~/.local/bin`, and prints each move with its backup path (`README.md:453, 492`; `relocate-claude-config.sh:361`). The skill does not name them beforehand, because the run's own lines do (row104).
    - The `--repair` path is never the old copy or inside it.
  - The after-move checks, in the step-6 session:
    - The dangling-link scan, `find -H '<dir>' -type l ! -exec test -e {} ';' -print -exec readlink {} ';'`, over `~/.claude`, `~/.local/bin` and each listed dir. It follows no link and has no depth bound, so it reaches every nested position the relocate command can re-point (row51). It prints each hit's text for the trigger.
    - The account check: each account dir's `settings.json` and `hooks` resolve to existing paths under the canonical `<destination>`, read in the repo's realpath form (`_stow_migration_lib.sh:203-205`). It reads `hooks` through `hooks/_lib.sh`, as the resume entry's reads do, so a folded and an unfolded `hooks` read alike. The move skips a link that still resolves with no output (row51), so only this check shows an account still on the old copy. It also applies step 2's containment test, because an account dir first named in the step-6 session never met step 2's stop.
    - `claude plugin marketplace list --json` for each account dir, in its form (M2), because the script's marketplace sync returns 0 on every failure (`relocate-claude-config.sh:437-460`). It names an account whose `claude-config` marketplace source is not `<destination>`. An account with no such entry is not named.
  - After the rename, each linked peer worktree, inside the aside copy or outside it, holds a `.git` file naming `<peer>/.git/worktrees/<name>`, which is now the live checkout's. Git run there acts on the live checkout's record when the names match [unverified: the rehearsal records it, Verification step 1]. The doc says never to run `git` there.
  - No step deletes the old copy (row47). The doc's § "Keeping the old copy" says what deleting it loses and when that is unsafe (row50).
  - Set aside:
    - A fixed destination with no question. A stow user with no peer clone needs one, and row35 sets the default only where a peer exists.
    - A phase read from the manifest alone, with no confirmation. The manifest names where the checkout sits, not where the engineer wants it, so a first run and a finished stay-in-place move look alike under the default `<destination>`.
    - Reading the session's own account from the Bash tool's `CLAUDE_CONFIG_DIR` in place of the post-step-5 account question. No row establishes that the tool's environment carries the variable exactly as the session was launched, and a set `~/.claude` spelling reaches different account state than an unset one (row53).
    - `--repair <peer>` with no move, making the peer the survivor. It drops the live checkout's stash, untracked and ignored state, and the engineer chose the import into the live checkout (row25, row35).
    - A deletion step guarded against inbound links, account state and containment. The engineer chose no deletion step (row47).
    - A hand-over block with no session start, leaving the engineer to start the step-6 session after checking the two files by hand. The start tail makes the gate mechanical with no added line, where that form rests on the engineer's reading.
    - The session-start rules and the hand-over items restated at each hand-over site. Three review rounds in a row each added the gate to one more site, and the doc's own retry bullets, which the engineer runs with every session quit, could carry no copy at all.
    - The rules in the skill alone. A failed move can leave `~/.claude/skills` dangling, and every retry runs with every session quit.
    - A wrapper command that runs a relocate command and then the gate. It would be a new installed script with its own tests.
    - The relocate script printing the gate as its own next command. It removes no step, and row108 gives its cost.
    - `ls -L` for the gate's two existence terms. An interactive alias can replace `ls` with a tool that reads `-L` as something else (row78).
    - A gate line of its own after the relocate line, checking only that the files resolve. It starts a session after a failed run whose links still resolve, such as an exit 3 or a refused relocate after a failed rename, and then needs the run's result relayed into that session.
    - Step 6 routing a failed run from the engineer's report of its output, from the last `re-stowing at` or `stowing at` line to the end. The report must cross a session start, so it is lost with the scrollback, and the agent would re-key text the doc already keys for the reader of the whole output.
    - A hand-over the skill writes to a file for the engineer to run. It ends the paste hazards, but adds a write outside the repository that the engineer must read before running it, and a rerun still needs the rename guard.
    - A block line that prints the relocate line's exit status. `$?` is not fish syntax, and the start tail already acts on the status.
    - A trigger clause for a non-zero exit after a `moving` line. `mv failed` always follows a `moving` line, and after it nothing moved (`relocate-claude-config.sh:1005-1010`, `README.md:496`). The moved bullets already route every exit.
    - A scan depth set per directory. A fixture can only echo the depth its author chose, and the walk it mirrors has no bound (row51).
    - A scripted relay for step 2's linked dir, with guarded lines that remove the link, make the directory and move each untracked top-level entry (row93). Each review round added a layer to it. A move set drawn in a live session misses entries made later. Its leftovers still needed the recheck and a route of their own. The layout it serves is legacy.
    - Re-linking a fixed `~/.claude` with `./install.sh`, and guarding leftovers with a per-pass link check and a step-5 package stop (rows 96, 98, 99). Each guarded a gap the relocate script's adopt stow made, and each round added clauses to them. With M6's change in the script, `--repair` and the move leave every untracked entry alone, so all three go (row103, row104).
    - Automating the legacy folded-layout fix in the relocate script. The engineer chose not to (row107), and it serves a layout `install.sh` no longer makes.
    - The checks row38 cut, those cut after row47 and the idle-git check cut after row58, which M2 lists.
    - A process check for git activity, which the Approach's alternatives set aside (row58).
- **M4: rely on the two merged scripts only through what their own docs and tests state, and make the import's fetch start no maintenance** (anchors: row3, row10, row17, row18, row25, row28, row31, row40, row58, row60, row61, row62, row64, row67).
  - The list "What PR 3 reads from the two merged scripts" holds only what the skill's checks and stop rules and the doc's text read:
    - each script's name and forms;
    - the archive script's one account per run, its shared root and its key after a failed run;
    - the `Account:` and `Archive:` lines and the reading of a run that did not start;
    - the import's `Import: complete` line, its refusals, the form of its refusal line and its exit codes;
    - the item kinds whose work the import leaves in the peer;
    - where the import places worktrees;
    - § "Setup" and the `docs/scripts.md` import entry, which the skill and doc defer to.

    Every other detail of either script is its own docs'.
  - The import's exit 1 covers both a finished report that names items and a refusal before any write. Only the `Import: complete` line tells the skill that a run finished.
  - The import change is the `--no-auto-maintenance` flag on its one fetch, in `import_record` (row58, row60). It carries at most one comment line, stating that no background maintenance may outlive the run. A test in `test_import_peer_worktrees.py` pins it:
    - Setup:
      - It turns `maintenance.auto` on in its live clone.
      - It sets `maintenance.autoDetach=false` and `gc.autoDetach=false` in that clone's local config, so that no maintenance outlives the test on git 2.43 or on current git (row67).
      - It runs the import with `GIT_TRACE` naming a file.
    - Assertions:
      - The trace holds the fetch's own `trace: built-in: git fetch` line, carrying the import's `refs/heads/<branch>:refs/heads/<branch>` refspec for the fetched branch. A bare `fetch` word is not enough, because the trace's paths sit under pytest's `tmp_path`, which takes its name from the test's.
      - The report holds the fetched branch's `imported` line.
      - The trace names no `maintenance run`.
    - The first two together show the fetch ran to its end. When the live branch already holds the peer's tip, the script skips the fetch and still prints `imported`. A failed fetch prints `skipped <path>: fetch failed` instead (`import-peer-worktrees.sh:170-172, 195`).
    - Its positive control is a plain `git fetch` from the peer in the same clone, whose trace must name `maintenance run`. The control asserts and never skips.
    - Its negative control is its run before the flag lands, which must fail on the maintenance run (Verification step 5).
    - A trace showing maintenance started by another of the import's git calls returns the plan for revision, with the third config pair the Approach sets aside as the candidate fix.
  - The PR body says this PR reverts first if PR 1 or PR 2 is reverted.
  - Set aside:
    - A skill step that checks for each script before running it. The skill and both scripts install from the same checkout, so any pull that brings the skill brings the scripts.
    - The script-existence test in `test_skills.py` that the earlier design held. Its purpose was merge order, which both merges settled, and with both scripts present its failing case could no longer be recorded. A check over the scripts every shipped skill names is its own change (Out of scope). The engineer dropped this skill's own test (row64).
- **M5: skill registration and counts** (anchors: row11, row12).
  - `settings.json` gains `"repo-relocation": "name-only"`.
  - `docs/skills.md` changes:
    - a list entry;
    - "thirteen workflow-utility name-only skills", with the name added;
    - "21 skills in this repo use";
    - "Fourteen skills carry no TRIGGER blocks: twelve of the thirteen workflow utilities";
    - a table row.
  - The skill's description carries no TRIGGER block, so "The other seven" stays.
- **M6: the relocate script's `claude` stow takes `install.sh`'s form, so it leaves every untracked package entry alone and adopts nothing** (anchors: row22, row97, row100, row101, row102, row105, row106, row109, row113).
  - One function in the script runs the three calls with one `--ignore` per untracked top-level entry, `install.sh`'s `.DS_Store` ignore and no `--adopt`, because the script sources nothing (row109, row113). A path inside a tracked directory never enters the list (row113).
  - This removes, in the script, the cause of the step-5 stop and the step-2 guards, so the runbook carries none of them (row103, row104). A README `--repair` run, which never passes through the skill, gets the same protection.
  - With no `--adopt`, a real file at a tracked path makes the stow refuse loudly, as `install.sh`'s does, in place of replacing the checkout's tracked file. A list that cannot be computed only costs those ignores, so the function warns and goes on, as `install.sh` does.
  - Each untracked entry present in the checkout gets one line naming its path in the checkout. The line says this run's `claude` stow left the entry unlinked and `~/.claude` has no link to it, and nothing about other account dirs (row113). It is the only place the run says where such an entry's content is, because row107 keeps the legacy fix a hand-over.
  - The alternatives weighed are row109's. The end states for a legacy link into an untracked entry are row109's, with row113's `--repair` end state in place of row109's.

## Critical files

One `code-writer` dispatch. Every file but the import pair shares one background: the README text being moved, the doc headings the skill cites, and the list of what PR 3 reads from the merged scripts. A split would restate that background in each prompt, which `plan-it/SKILL.md` § "Step 5 — Architecture design" bars. The import pair needs none of it, but it shares `CHANGELOG.md` with the rest, and one dispatch keeps that file's edits in one context.

The dispatch runs after Verification step 1, and its prompt carries that step's results. Its prompt also names `docs/agent-branch-records.md` § "Setup", the archive script's docstring and the `docs/scripts.md` import entry as the texts the skill defers to. Verify with the Verification list below.

- `claude/.claude/scripts/import-peer-worktrees.sh`: the fetch in `import_record` gains `--no-auto-maintenance`, with at most one comment line (M4, row58).
- `claude/.claude/scripts/tests/test_import_peer_worktrees.py`: the flag test from M4.
- `docs/repo-relocation.md` (new), per M1.
- `README.md`: delete the TOC line `- [Repo relocation](#repo-relocation)` and the section from its `### Repo relocation` heading through the blank line before `### Private-project redaction` (lines 29 and 441-515 today), and add the one pointer line, which names the old title "Repo relocation" and `/repo-relocation` as where a move starts. The `config-set.sh` block just above the heading stays (row5, row13).
- `docs/scripts.md`: re-point the `relocate-claude-config.sh` entry's `README "Repo relocation"` label and link to `repo-relocation.md`.
- `docs/hooks.md`: re-point line 163's label and link.
- `docs/skills.md` and `claude/.claude/settings.json`, per M5.
- `claude-skills/skills/repo-relocation/SKILL.md` (new), per M2 and M3, for every stow user with placeholder paths only (G2). Its steps follow the order in the Approach, and each fills in literal paths from `~/.claude-config-source` and the engineer's answers:
  - The path rule, the canonical-form rule and the denial rule.
  - M3's hand-over rules, stated once:
    - read the doc's session-start rules before the first hand-over;
    - end every relocate line with the start tail;
    - run the gate on its own only at step 2's fix of a dir other than `~/.claude` when `~/.claude` needed none;
    - fill `<account dir>` per step;
    - open every hand-over with the hand-over lead.
  - The skill file holds no copy of the gate's text.
  - The resume entry, where every invocation starts:
    - the `<peer>` question, for the path before any rename aside, with the session's common-dir check and its stop right after it only when a peer exists, and the `<destination>` question;
    - the account dirs, with the question on each unnamed `transcript-config-dirs` entry and the existence stop, which a dangling `settings.json` link passes;
    - each account dir's listing and realpaths, with the one `hooks/_lib.sh` reading of `hooks` and the `SKILL.md` read for a dir other than `~/.claude`;
    - the phase derivation, stated with the manifest path before any step runs;
    - the before-step-5 confirmation, the renamed phase's stop for another destination, and the import run only before step 5;
    - before any hand-over after step 5, the account question, skipped when `~/.claude` is the only account dir and otherwise asked with no default.
  - The gate step and the notice, which points at the doc's § "State keyed by path".
  - The prerequisite check: `cmp` of `~/.local/bin/relocate-claude-config` against the checkout's `claude/.claude/scripts/relocate-claude-config.sh`, and `~/.claude-config-source` naming the live checkout.
  - The accounts step:
    - each account dir's listing and realpaths, shown from the entry's reads;
    - the stop for a dir resolving into either checkout, with its one hand-over:
      - for a dir that is a link, the relocate script's fix from its message, less the session clause the hand-over lead carries, with the `rm` clause on the account dir's own path;
      - for any other dir, the move outside both checkouts;
      - for another fixed dir, its re-link with whatever linked it first;
      - the ending: `--repair '<live>'` with the start tail when `~/.claude` was fixed, or the gate on its own when it was not;
    - the pointer to the doc's text on listing and not listing.
  - The optional archive step:
    - the question, with the doc's opening paragraph;
    - § "Setup" step 1 per account dir;
    - the stop for a run that did not start;
    - § "Setup" from step 2 per account the engineer chooses (row40);
    - the 600000 ms bound;
    - each real run's output shown, with no key read (row115).
  - The import step:
    - the containment check;
    - the trust sentence;
    - the real run;
    - the `Import: complete` stop, with its refusal line and the entry's rerun cases;
    - the items whose work stays in the peer, named from the doc's carry routes, with the note that their acts are the engineer's;
    - the acknowledgment.
  - The destination step:
    - the destination refusal;
    - the rename checks;
    - the alternates stop, before any naming or question;
    - the naming of account dirs on `<peer>`, in both branches;
    - the step-6 account question, with its offered dirs;
    - the hand-over lead and step 5's two items, as prose outside the fence, and M3's two-line block, whose relocate line ends with the start tail.
  - The after-move step:
    - the `Done.` question, with the `--repair` hand-over when the engineer cannot confirm one;
    - the scan;
    - the `--repair` trigger, verbatim from M3;
    - the account check, over the entry's reads, with step 2's containment test and its two re-link routes;
    - the marketplace check, with the per-account `register-marketplace` choice and its 600000 ms bound;
    - the closing pointers.
  - No fenced block assigns a `$(...)` variable that a later statement uses (row11).
  - Commands stay inline except the hand-over block. No stop condition is dropped for length, and a draft past 125 lines returns to the plan instead (M2).
- `claude/.claude/scripts/relocate-claude-config.sh`:
  - replace the README references at lines 16, 55-56 and 922 with `docs/repo-relocation.md`. Do not merge lines 16-17 or 55-56;
  - M6's function, replacing the three `stow -v --adopt -t "$HOME" claude` calls at lines 1009, 1015 and 1041 (row109, row113). A one-line comment on it names `install.sh`'s `claude` stow as the form it mirrors.
  - one script-level variable for the `.DS_Store` pattern, which the function and line 497 both use (row113).
  - No existing test needs editing for M6 beyond the parametrized case and the `TestClaudeCliMissing` comment below. [verified: a grep of `test_relocate*.py` for `adopt` finds only `test_relocate_claude_config.py:641-642`; the exact-stderr assertions at `test_relocate_claude_config_declared_dirs_roots_file.py:114, 214` and `test_relocate_claude_config_declared_dirs_probes.py:63` run sourced functions, not the stow; `TestClaudeCliMissing` asserts only its exit, the moved checkout, the marketplace line and the source file, at `test_relocate_claude_config.py:325-328`]
- `code-file-size-exceptions.toml`: the script's `ceiling` becomes its new `wc -l` count (row22, row109).
- `claude/.claude/scripts/tests/_relocate_helpers.py`: gains `_fixture_env`, `_fixture_git` and `_make_git_checkout`, moved unchanged from the worktrees test module, so one helper builds every committed checkout. `_make_repo` stays as it is, so the tests that need a checkout with no `.git` keep one.
- `claude/.claude/scripts/tests/test_relocate_claude_config_worktrees.py`: imports those three from `_relocate_helpers` and drops its own copies.
- `claude/.claude/scripts/tests/test_relocate_claude_config_untracked_entries.py` (new), one case per branch:
  - The fixture: a `_make_git_checkout` checkout with these committed or planted before the run, every name with no leading dot (row113):
    - a committed sibling whose name differs from an untracked dotted file's name only where the dot is, such as `axb` beside `a.b`;
    - the untracked dotted file, with a same-named real file in `~/.claude`;
    - an untracked directory named `plans`, one of the three fixed names, with `~/.claude/plans` a link into it written with relative text, as Stow writes it;
    - an untracked file under the committed `hooks`, in a `__pycache__` directory;
    - a `.gitignore` at the checkout root naming the untracked file and directory and `__pycache__/`.
  - One case, parametrized over the primary form and `--repair`, each asserting one thing per line:
    - nothing exists at `~/.claude/plans` after the run, checked with `os.path.lexists` so a dangling link fails it;
    - the directory's content and the package's dotted file are byte-identical to before;
    - the real dotted file in `~/.claude` is unchanged and not a link;
    - the committed sibling and `hooks` are linked into the moved checkout;
    - the output's M6 lines are exactly one for `a.b` and one for `plans`, each naming its path in the checkout.
  - One case for the failure branch: a stowed checkout with no `.git`, run with `--repair` after `~/.claude/hooks`'s link is removed, so only the run's own stow can re-make it. It asserts two things:
    - the output holds the function's warning;
    - `hooks` is linked again.

    Together they show that a failed listing did not empty the stow.
- `claude/.claude/scripts/tests/test_relocate_claude_config.py`: `test_conflicting_real_file_is_kept_not_adopted` is parametrized over the package dir, `claude-skills` and `claude/.claude`, writing `notes.md` into it after `_stow` (row113). The `claude-skills` arm keeps its exit 3. The `claude` arm expects exit 1, Stow's conflict status under the script's `set -e`. Both arms keep the real-file assertions and add one that the checkout moved, so the exit came from a stow and not from an earlier refusal.
  - Edit `TestClaudeCliMissing`'s comment at line 305, which lists every external tool the run reaches. Afterwards it says that the `PATH` leaves off `claude`, `git` and `python3`, and that `command -v claude` therefore fails. With `git` and `python3` off the run's `PATH`, M6's list takes its warning path in that test.
- `claude/.claude/scripts/tests/test_relocate_claude_config_declared_dirs.py`: the line-374 comment says "the doc" for "the README".
- `CHANGELOG.md`: `[Unreleased]` entries for the skill, the moved section, the import's fetch flag and the relocate script's untracked-entry handling (row14, row32). The skill, moved-section and relocate entries each say that a pull plus `./install.sh` makes them live, because the installed relocate copy changes only then.
- `claude/.claude/hooks/tests/test_stow_packages.py` (row118): one case pinning that M6's function, `stow_claude_package`, passes the same `claude` stow arguments as `install.sh`'s stow block when nothing is untracked. Both run with `stow` stubbed to print its arguments, and the existing `_extract_stow_adopt_block` supplies `install.sh`'s block.

Changed lines per file, which the `Projected diff:` line below totals:

- README: 77.
- The new doc: at most 149, about 72 of them moved from the README and at most 77 new.
  - The carry routes' `held` route takes its own item, apart from the other `skipped` lines, which adds one line.
  - Its three wait-list items are offset by three lines M1 saves: the merged order bullets, the merged unpushed-commits sentence and the dropped repeat of `README.md:510`.
  - Widening § "Re-linking and recovery" to `README.md:456` moves no added line.
  - The session-start rules add 10: the lead sentence, four items, the three sub-items of the gate's cases and two blank lines. The 10 count each of the three cases as its own line (row108).
  - Keying the carry routes by the report's words adds none. Each of these is a clause on the existing line named, and adds none:
    - the `unknown` case and a repeated `skipped` line, on the `held` route's line, and `fetch failed`, on the other `skipped` lines' item;
    - the retry with no start tail, on the undo's step 1;
    - the guard and the `Done.` key, on the undo's step 2;
    - the `<destination>` answer and the unlisted-dir sentence, on the undo's step 3;
    - `--untracked-files=normal` and `-c core.fsmonitor=false`, on § "Keeping the old copy"'s listing line;
    - the `<dir>` value of the last two gate cases, on each case's item;
    - the rules' rationale, after the rule on the same line. A sentence after the three cases would cost 2 lines, a blank and the sentence;
    - the answer that continues after a finished move, on the first-prompt item;
    - the `re-linking failed for:` condition, on the exit-3 case's item (row92).
- The skill: at most 112, its per-account runs included.
  - Step 2's fix takes 6 lines: the stop, the quoted fix with its `rm` clause, the real-dir move, the other-dir re-link, and the two endings. The 119 the prior revision counted lose step 2's other 3 lines and step 5's package stop (row103, row104), which gives 116.
  - Step 3's question carries the doc's opening paragraph as a clause, in place of its five quoted items (row108). The 116 did not itemize those items, so this count subtracts 4, an estimate.
  - The entry's account ask and reads replace step 2's own ask and step 6's re-ask.
  - The stated phase, its confirmation, the renamed phase's stop and the account question's rules are clauses on the entry's existing lines.
  - These are clauses on existing lines and add none:
    - the common-dir check, moved from step 2 onto the `<peer>` question's line;
    - the phase list's start at step 2, on the entry's phase lines;
    - the containment test, on step 6's account-check line;
    - the dangling-link test and the re-ask's wording, on the entry's lines.
  - A draft past 125 returns to the plan (M2).
- The import script: at most 3. Its test: at most 24.
- The other files, about 235 together. Each figure past the first five is an estimate (row109, row113, row118):
  - `docs/scripts.md` 2, `docs/hooks.md` 2, `docs/skills.md` 6 (lines 57 and 70 change, plus a list entry and a table row), `settings.json` 1 and the declared-dirs test comment 2;
  - the relocate script about 45: 8 for the README references and about 37 for M6, of which about 7 are row113's `.DS_Store` variable with line 497's use of it, the canonical path, the de-duplication and the existence test;
  - `code-file-size-exceptions.toml` 2;
  - `_relocate_helpers.py` about 24, the three moved helpers and their imports;
  - the worktrees test module about 24, the same helpers removed and an import list changed;
  - the new relocate test about 62, row113's two fixture lines included;
  - `test_relocate_claude_config.py` about 12: the `claude` arm's parametrize, its moved write, its exit and its new assertion, about 10, and the `TestClaudeCliMissing` comment, 2;
  - `CHANGELOG.md` 8, four entries of one bullet each with at most one sub-bullet;
  - `test_stow_packages.py` about 45 (row118).

Projected diff: about 599 changed lines (row116). The per-file figures above are the plan's estimates and total about 600 (row109, row113, row118). The engineer approved going ahead at about 690 (row119).

## Verification

1. Before the `code-writer` dispatch, rehearse the move against a throwaway `HOME`, using the existing relocate test helpers and real Stow. It runs neither merged script, and it settles row8 and the first outcome in row63.
   - Isolation:
     - Every script run clears `CLAUDE_CONFIG_DIR`, `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE` and `GIT_COMMON_DIR` with `env -u`, and sets `HOME` to the throwaway.
     - Before the rehearsal, copy the real `~/.claude-config-source` and list the real `~/.claude-config-relocate-backup`. After it, `cmp` the manifest against the copy and list the backup dir again. Any difference holds the dispatch. No agent removes or changes an entry already in that backup dir; the engineer inspects it.
   - The session-start oracle, a rehearsal-local `claude` wrapper first on `PATH`, because the helpers' shim cannot see a session start and relocate's own marketplace sync writes its `add` log (row75):
     - It logs every call's argv, the `/bin/pwd -P` it runs in, and its `CLAUDE_CONFIG_DIR` or that the variable is unset.
     - A call with no argument exits 0. Every other call goes on to the helpers' shim.
     - A command's *starts* are the no-argument calls logged while it ran. Every expectation about a session start counts starts alone.
     - A start the tail or gate should make also has its cwd equal to the canonical `<dir>`, and its `CLAUDE_CONFIG_DIR` unset under `env -u` or equal to the dir the prefix names.
     - Before the first run, the record shows `command -v claude` printing the oracle's path in the environment every run uses, because the oracle's log cannot show a call that went past it.
   - Fixture, under a throwaway `HOME` outside the real `HOME`, such as a `mktemp -d` directory, so a run that leaks the real `HOME` meets relocate's outside-`$HOME` refusal before any write (M2):
     - two clones of one origin, both under the throwaway `HOME`, because no hand-over passes `--allow-outside-home` (row82);
     - the origin is the committed checkout `_make_git_checkout` builds (`test_relocate_claude_config_worktrees.py:57-62` today), so each clone tracks its `claude` package. No helper clones a checkout, so the rehearsal runs `git clone` for both under that module's isolated git environment;
     - the first clone named by the manifest, with both its `claude` and `claude-skills` packages stowed into the throwaway `HOME`, as `install.sh` stows them, by `_stow(..., with_claude_skills=True)` (`_relocate_helpers.py:68-80`);
     - the first clone's relocate script, installed at `<home>/.local/bin/relocate-claude-config`. It equals the clone's own so step 2's `cmp` passes. Only a relocate run's `finish_relocation` writes that copy (`relocate-claude-config.sh:463-468`), and every relocate hand-over runs it;
     - in both clones, a tracked stub `claude/.claude/settings.json` and a tracked stub `claude-skills/skills/repo-relocation/SKILL.md`, so both gate terms can pass for `~/.claude`, because the helpers ship no `settings.json` (row82);
     - in both clones, a tracked `.gitignore` naming the marker file's path and `__pycache__/`, so those files are ignored and not only untracked;
     - one marketplace directory outside both clones, shared by every real-CLI run, holding a `.claude-plugin/marketplace.json` with `name` set to `claude-config`, an `owner` and one plugin with no content, shaped like this repo's own file. The helpers' file has no `name` (`_relocate_helpers.py:64`), and the check keys on the `claude-config` entry;
     - in the second clone:
       - one worktree whose name a first-clone worktree also uses;
       - one stash;
       - one branch with no worktree and a commit no remote holds;
     - planted links, with relative text, as Stow writes it:
       - Under `~/.claude`, and again under `~/.local/bin`:
         - a dangling link at a name the `claude` package ships, into a missing third path, as the matching control;
         - a dangling link with unrelated text, at a name the package does not ship, as the non-matching control, so it never blocks the stow.
       - In a listed account dir:
         - a link into the second clone for a child both clones ship;
         - a link into the second clone for a child only the second has;
         - a matching dangling link at a nested position the package ships, under a subdirectory left unwritable during the primary form.
       - In a second listed account dir: `settings.json` and `hooks` linked into the second clone.
       - Two more account dirs, each itself a link: one to the first clone's `claude/.claude` and one to the second's. Each clone's `claude/.claude` holds its own untracked marker file (row63).
   - The clean variant is the same fixture with no direct matching controls and the listed subdirectory writable, because the full fixture's runs end at exit 3 or a refused stow (row82, row8):
     - Every case that needs its run to reach `Done.` runs on it.
     - Stay in place and Shared run on it too, because their checks read a finished move.
     - The Rename arm's `--repair` and Part 1's step-6 `--repair` case are the exceptions. Each follows the full fixture's failed run and restores write access first.
     - Each case that expects `Done.` records that its run printed it before its start count is read.
     - A case that expects `Done.` and prints none is rebuilt and re-run once. A second miss holds the dispatch.
     - A case that expects a failure names its injection. The `--repair` exit-1 case runs on the clean variant, whose non-matching controls are dangling entries `--repair` quarantines, with `~/.claude-config-relocate-backup` made unwritable so the quarantine move fails.
   - Each failing run, in this step and in step 6, records its exit status and the distinctive output line its case names, and counts only when both match.
   - Bad states, before any move. Each must stop, and each must pass in the unchanged fixture:
     - the step-2 `cmp`, with the installed relocate copy one byte different from the clone's script;
     - the step-4 containment check, with the peer set to the first clone;
     - the same check, with the peer set to the first clone's parent;
     - the same check, with the peer set to a directory inside the first clone;
     - step 5's refusal, with a destination inside the second clone;
     - the rename check, with `<peer>.aside` present;
     - step 2's account-dir stop, against each of the two linked account dirs;
     - step 5's alternates stop, against a variant fixture whose first clone is made with `git clone --shared` from the second.
   - Arms, each from a fresh fixture:
     - Rename:
       1. Rename the second clone aside.
       2. Run the primary form with its former path, ending with the start tail for `~/.claude`.
       3. Run the scan and the trigger.
       4. Restore write access, then run `--repair`, with the start tail, where the moved bullets or the trigger route to it.
       5. Record:
          - what `git -C <aside>/.claude/worktrees/<shared-name> rev-parse --git-dir` prints;
          - which marker file each linked account dir reaches;
          - what `git -C '<aside>' stash list` and `git -C '<aside>' log -1 --format=%H <branch>` print, for the stash and the branch with no worktree.
       6. Undo as the doc says.
     - Rename again runs only when the first rename arm's stow failed before the listed-dir step. It repeats the rename arm without the direct matching controls. Its purpose is to let the unwritable subdirectory produce exit 3.
     - Shared: on the `--shared` variant, rename and run the primary form as the rename arm does, with no alternates stop, then run `git fsck --full` in the survivor. Undo, and run it again.
     - Failed move: after the rename, make the destination's parent unwritable, run the primary form, restore access and run it again.
     - Stay in place: run the primary form with a destination other than the second clone's path, then the account check over `~/.claude` and the second listed dir. Then re-create the second listed dir's `settings.json` and `hooks` links into the destination, as the fixture made them, and run that account check again.
   - Expect:
     - Rename:
       - the primary form exits non-zero, either after `re-stowing at` or with 3, and the record says which;
       - it makes no start;
       - before `--repair`, the trigger matches the matching controls and any package link the move left dangling, such as `~/.claude/skills` when the stow stopped before the package re-link. [verified: step 1 rehearsal run this session, throwaway HOME, Stow 2.4.1]
     - Rename again, when it runs:
       - the primary form exits 3;
       - it names the listed dir by its line;
       - it makes no start.
     - After `--repair`:
       - it exits 0 and makes one start, from the canonical second clone's former path with `CLAUDE_CONFIG_DIR` unset;
       - every matching control resolves;
       - the direct non-matching controls sit in `~/.claude-config-relocate-backup`;
       - the scan names only the listed second-only link;
       - the shared-child links resolve with no output naming them.
     - `rev-parse --git-dir` prints `.git/worktrees/<shared-name>` under the second's former path, the first clone's record.
     - The account dir linked to the second clone reaches the first clone's marker, which is the hazard step 2's stop prevents.
     - Shared: `git fsck --full` fails in the survivor, which is the loss the alternates stop prevents. The record says whether it passes after the undo.
     - The aside's `stash list` names the stash, and its `log -1` prints the branch's unpushed commit.
     - Undo:
       - each clone sits at its first path;
       - the first clone's links resolve;
       - the shared-name worktree's `rev-parse --git-dir` names the second clone's own record;
       - before the doc's re-link of listed dirs, the second listed dir resolves into the first clone, as the doc's § "Undoing a move" says.
     - Failed move, with both runs ending with the start tail:
       - the first run prints `mv failed`, exits 1 and makes no start;
       - the first clone's links resolve;
       - the trigger does not fire;
       - the second run exits 0 and makes one start, from the canonical destination with `CLAUDE_CONFIG_DIR` unset.
     - Stay in place:
       - the second listed dir's `settings.json` and `hooks` still resolve into the second clone;
       - the primary form names neither;
       - the account check names that dir;
       - after the re-link, the account check passes.
   - Route each result:
     - Every expectation holds: the skill and doc stand as written. The doc's § "Importing a peer clone's worktrees" records whether a dangling entry at a shipped name blocked the stow, which closes row8.
     - `rev-parse` prints the aside copy's own record: the rule never to run `git` in a linked worktree the peer recorded stays, and the doc's reason for it changes to match.
     - The linked account dir does not reach the first clone's marker, or `git fsck --full` passes in the Shared arm: the matching stop stays, and the doc's reason for it changes to match what the record shows.
     - Either aside read fails: the doc drops its sentence on reading commits and stashes from the old copy's main tree, and step 4 says that acknowledging a stash or `unpushed` item loses its work at the rename.
     - The second listed dir resolves into the second clone before that re-link: the doc drops its undo sentence on re-linking listed account dirs into `<peer>`.
     - Any other result, a non-zero `--repair` or a failed undo included, holds the dispatch, and the plan returns for revision.
   - Separately, run the real `claude` CLI in a second throwaway `HOME` with `CLAUDE_CONFIG_DIR` unset: add the fixture's marketplace directory, install its plugin, remove the marketplace and add it back, then compare `claude plugin list --json` (row52).
     - That shell's `PATH` holds no session-start oracle, and the record shows `command -v claude` printing the real CLI's path before the first call. It is the one shell in this plan without the oracle, and every later real-CLI run uses it.
     - Before that shell's first write, its `claude plugin marketplace list --json` must differ from the real account's, read once from a shell without the throwaway `HOME`. Equal lists stop the probe before any write, because the CLI may then be reading the real account (row108).
     - The first `plugin list --json` must hold the fixture's plugin. If it does not, the probe stops as a fixture defect, and the record shows the install's output.
     - A missing plugin means the move's marketplace sync drops plugins. Step 6 then offers `register-marketplace` to every account dir other than `~/.claude` whose marketplace list holds a `claude-config` entry, and restores `~/.claude` through its closing `install.sh` pointer.
   - The `code-writer` dispatch prompt carries the results, with placeholder paths only (G2).
2. Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` under a timeout first and record whether it hangs (row16). If it does, run `scripts/venv-run.sh pytest` on these test directories, which its rule rows select for this diff's paths, plus the line-ceiling tests:
   - `claude/.claude/hooks/tests/`
   - `claude/.claude/scripts/tests/`, which holds every `test_relocate_claude_config*.py` module
   - `claude-skills/skills/tests/`
   - `claude/.claude/tests/`

   The rows are `select-tests.py:753` for the scripts dir, `:755` and `:969` for `SKILL.md`, `:1002-1003` for `docs/` and README, `:1007` for `settings.json` and `:1041` for the size check.
3. Lint with `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` and `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`.
4. Checks against the working tree, after `git add -N` on the new doc and skill so their lines count. `<base>` is what `git merge-base HEAD origin/main` prints after a fetch.
   - `git grep --untracked -n -e 'README "Repo' -e '#repo-relocation' -- ':!CHANGELOG.md' ':!.claude/plans'` lists nothing.
   - `git grep -n README -- claude/.claude/scripts/tests/test_relocate_claude_config_declared_dirs.py` lists nothing, because its line-374 comment now says "the doc".
   - `git grep -n -i 'relocat' -- README.md` lists only the installer sentence (line 102 today), the `CLAUDE_CONFIG_DIR` sentence (line 227 today) and the one pointer line.
   - `wc -l claude-skills/skills/repo-relocation/SKILL.md` prints at most 125.
   - `wc -l docs/repo-relocation.md` prints at most 149.
   - `git grep --untracked -n -F "SKILL.md' ] && cd '" -- docs/repo-relocation.md` lists one line, in § "Re-linking and recovery"'s rules, and the same grep over `claude-skills/skills/repo-relocation/` lists nothing, so the gate has one home (M3).
   - `wc -l claude/.claude/scripts/relocate-claude-config.sh` prints the `ceiling` that `code-file-size-exceptions.toml` records for it.
   - Each case of `test_relocate_claude_config_untracked_entries.py`, and the `claude` arm of `test_conflicting_real_file_is_kept_not_adopted`, run on its own against `<base>`'s relocate script, fails, and every case passes on this branch, so the change is what each case shows (M6, row113).
   - `git diff --shortstat <base> -- ':!.claude/plans'` gives the total the PR body reports. A total above the last figure the ledger records the engineer approving, about 690 in row119, goes to the engineer before `/ready-for-review`.
   - `diff -w` of the section body and the hardening paragraph at `<base>` (`git show <base>:README.md`, found by the `### Repo relocation` heading) against the doc's moved lines, the new headings and the session-start rules left out, shows only heading-level, link-target and list-indentation changes.
   - `git grep -n -e lsof -e 'idle-git' -- docs/repo-relocation.md claude-skills/skills/repo-relocation/` lists nothing (row58).
   - Every relative link in `docs/repo-relocation.md`, and each re-pointed link in `docs/hooks.md` and `docs/scripts.md`, resolves to an existing file from its doc's directory.
5. Evidence for M4:
   - Before the `code-writer` dispatch, run `scripts/venv-run.sh pytest claude/.claude/scripts/tests/test_setup_branch_records_archive.py claude/.claude/scripts/tests/test_import_peer_worktrees.py` and record that it passes, so the tests "What PR 3 reads from the two merged scripts" cites stand as evidence. An item whose cited docstring line, doc line or test no longer says what the item says is a mismatch, and the plan returns for revision.
   - During implementation, record that the M4 flag test fails before the flag lands, on the maintenance run, and passes after. CI's run on git 2.43.0 then closes row60's floor question.
   - Before `/ready-for-review`, compare the skill's archive step with every step of `docs/agent-branch-records.md` § "Setup", and its import step with the `docs/scripts.md` import entry. The archive comparison also confirms that § "Setup" step 6's "After an interrupted run" covers a real run the Bash tool's timeout killed (row117). Fix any restatement or contradiction in the skill or doc, then rerun steps 2 to 4.
   - Record each item's evidence in the PR body.
6. After step 5 and before step 7, once the skill is drafted, in two parts.

   Part 1 runs the skill's own stops, checks and hand-overs against states with known answers.
   - Isolation, for every shell and run in Part 1 but step 1's real-CLI shell, which keeps step 1's own rules:
     - each shell starts with step 1's isolation: `HOME` is the throwaway, `CLAUDE_CONFIG_DIR` and the four `GIT_*` variables are unset, and step 1's session-start oracle is first on `PATH`;
     - bash runs as `bash --norc --noprofile` and zsh as `zsh -f`, so no startup file reorders `PATH`;
     - before its first command, each such shell records that `command -v claude` prints the oracle's path;
     - step 1's manifest `cmp` and backup listing bracket Part 1 as they bracket step 1.
   - Rebuild step 1's fixture with no move. From a linked worktree of its first clone, run each bad state in step 1's list through the drafted SKILL.md's own command, with the fixture's paths filled in, the account-dir stop included.
   - Add one spelling control: a `<destination>` inside `<peer>`, given through a symlinked parent of `<peer>`, must meet step 5's refusal, as its resolved spelling does (row108).
   - Add a bad state for the common-dir check: from a linked worktree of the second clone, with the manifest naming the first, the drafted entry runs the check right after a `<peer>` answer, and it must stop. The second clone stands in for a third, because the check's result does not depend on which other repository holds the session. Its twin answers none for `<peer>` from the same worktree, and the entry runs no common-dir check and goes on.
   - Add a non-default-dir case: an account dir that is a real directory inside the first clone must stop step 2 with the any-other-dir route.
   - Stop cases at the resume entry, each of which must stop and name the entry: a `transcript-config-dirs` entry naming a missing path, and one naming a directory with no `settings.json` entry.
   - A step-6 case: an account dir first named after the move, whose canonical form lies under `<destination>`. The account check must name it with step 2's fix.
   - On Stay in place's state, the drafted account question offers `~/.claude` and does not offer the second listed dir, whose `settings.json` resolves into the unrenamed `<peer>`.
   - Run the drafted after-move checks against states whose answers step 1 fixes:
     - the scan and the trigger, on the Rename arm's state before `--repair`, match the matching controls, the nested one included, and any package link the move left dangling, such as `~/.claude/skills` [verified: step 1 rehearsal run this session, throwaway HOME, Stow 2.4.1];
     - the account check over `~/.claude` and the second listed dir, on Stay in place's state, names the second listed dir, and passes after the re-link;
     - the doc's old-copy listing, on the Rename arm's aside with `status.showUntrackedFiles=no` set in the aside's own config, lists the second clone's marker;
     - the marketplace check, run in step 1's real-CLI shell and second throwaway `HOME`, with the fixture's marketplace directory:
       - each run first records that the account's list holds a `claude-config` entry with a non-empty `.path`, so a check that matches no entry cannot pass;
       - it names no account with the marketplace added from `<destination>`;
       - it names that account with the marketplace added from another path.
   - A fresh-context agent, given only the drafted `SKILL.md`, the doc and the fixture's paths, runs these, because the drafting agent knows each expected answer:
     - the Stay in place account-offer case above;
     - the resume-entry, render and failing-run hand-over checks below.
   - Run the drafted resume entry against finished states, each assertion recorded on its own:
     - against Stay in place's end state, and again against the undo's end state, accepting the default `<destination>`:
       - before any step runs, it states the derived phase and the manifest path;
       - it asks the before-step-5 confirmation;
       - answering no with the manifest's path derives step 6;
     - against the renamed, not moved state with a `<destination>` other than `<peer>`:
       - it stops;
       - it names both ways on;
       - it runs no import;
     - against the same state with `<destination>` answered as `<peer>`:
       - it re-hands step 5's block;
       - the block's run prints `Done.`;
       - the run makes one start;
       - `<peer>.aside` stays in place;
     - against a step-6 state with one more account dir, unlisted, whose `settings.json` is a link that dangles:
       - the existence check passes it;
       - the account check names it with the dangling-link route.
   - Render, from the drafted skill, step 2's hand-over for the fixture's account dir linked to the first clone's `claude/.claude`, step 5's hand-over and one step-6 `--repair` hand-over. Each must open with M3's hand-over lead, all five items. Step 2's must carry the `rm` clause, with the fixture's linked account dir's own path as its operand and not that dir's canonical form, and end with the gate on its own, because `~/.claude` needs no fix.
   - The agent runs each case below non-interactively, because the start tail's `&&` logic needs no terminal and the agent's Bash tool has none (row91). Each hand-over's text, saved to a file, runs once as `bash --norc --noprofile <file>` and once as `zsh -f <file>`, each isolated as above. Each case starts from a fresh fixture, on the variant step 1's rule names, and counts starts as step 1 defines them.
   - Clean runs, one per hand-over that starts a session. Each makes one start, whose cwd and `CLAUDE_CONFIG_DIR` match the `<dir>` and account form that hand-over names:
     - step 5's block, in the rename shape, with `~/.claude` as the step-6 account;
     - the same block with the second listed dir as the step-6 account, which the fixture gives a stub `skills/repo-relocation/SKILL.md` linked into the second clone;
     - step 5's block in its stay-in-place shape, on Stay in place's fixture;
     - step 5's block on a one-clone fixture, with `<peer>` answered none;
     - step 6's `--repair '<destination>'` hand-over, after a rename-arm run that failed after `re-stowing at` and with write access restored, with this session's account answered as `~/.claude`. When step 1's Rename arm exited 3 instead, a `stow` wrapper first on `PATH` that fails only on the `claude` re-stow gives that failed state, and the record says which was used. The next case uses the same state;
     - the same hand-over with this session's account answered as the second listed dir, given a stub `skills/repo-relocation/SKILL.md` linked into the second clone, whose start carries that dir as `CLAUDE_CONFIG_DIR`;
     - on a fixture whose only account dir is `~/.claude`, the same hand-over, before which the drafted entry asks no account question.
   - The gate on its own, with `<dir>` read from `~/.claude-config-source` as the doc's rules say, after an exit 3 whose output holds the `re-linking failed for:` line, with `~/.claude` as the account (row84, row92). It makes one start, whose cwd is the canonical `<dir>`, and the record holds both `[ -e ]` terms. No start returns the plan for revision, with the term that failed. The doc's other cases run the same gate with the same `<dir>` read, so they add no evidence (row108).
   - The exit-3 state comes from Rename again, or from the Rename arm when its own run exited 3. When step 1 recorded neither, a `stow` wrapper first on `PATH` that fails only on the listed dir's re-link gives it, and the record says which state was used. The exit-3 failing run below uses the same state.
   - Failing runs of the block, each making no start:
     - in the rename shape, with the `mv` made to fail, the relocate then refusing the existing `<destination>`;
     - the stay-in-place shape and the one-clone shape, each with an existing `<destination>` that the relocate refuses;
     - the Rename arm's failed stow, when its run failed there;
     - the exit-3 state above;
     - Failed move's `mv failed`;
     - a `--repair` exit 1 from a failed move into the backup dir;
     - only when the Rename arm's run fails at its stow, the same run with the second listed dir as the step-6 account, given a stub `skills/repo-relocation/SKILL.md` linked into the second clone. Its files then resolve into the survivor while `~/.claude`'s hooks are unstowed.
   - For each failing run above, run the drafted resume entry against the state it leaves, with the answer that no `Done.` printed. It must hand over the command that the doc's bullet for that run's output names. The check reads no exit code and applies no fix by hand.
   - After a post-move failure in the rename arm, run the whole block again. The checkout must still sit at `<peer>`, and the block makes no start.
   - The engineer copies step 5's block, the longest hand-over, from a Claude Code reply rendered in an 80-column terminal, with paths as long as their own, and pastes it into `cat > '<file>'` in a plain terminal. The agent compares the file with the block's text, and the record says whether each command line arrived whole (row72). Nothing runs, so the case needs no fixture or isolation. A line that arrives split returns the plan for revision (row108).
   - Reviewed by reading only, with no known-answer case, so no record calls them covered:
     - § "Setup" step 1's `--check` per account dir;
     - the `Import: complete` stop;
   - Each bad state and control must pass in the unchanged fixture.
   - A stop that does not fire sends the skill back for a fix.

   Part 2: from an agent session whose Bash tool runs in a worktree of this checkout, run each command the drafted SKILL.md in this worktree runs, in the installed-path form and account form the skill uses. It is a probe that tests row19 but cannot close it, and times row55. Its precondition is that the live checkout's `main` holds PRs 1 and 2 and `./install.sh` has run there since, because `~/.claude/scripts/` resolves into the live checkout, which holds before this PR merges. The commands:
   - the `cmp`, the manifest read and the common-dir read;
   - the realpath read of an account dir, its `settings.json` and its `hooks`;
   - `setup-branch-records-archive.py --check`, for `~/.claude` and with a prefix naming a second account dir, or a temp config dir on a one-account machine;
   - the containment, `<peer>.aside` and alternates checks, against a path in another repo;
   - the dangling-link scan;
   - `claude plugin marketplace list --json`, in both account forms;
   - `import-peer-worktrees.sh` against the engineer's real peer clone, run from a throwaway local clone of the live checkout whose `origin` URL is set to the live checkout's, under the skill's `timeout`. The import's own git calls write nothing in the peer, and its other writes land in the throwaway (row62). The timed import is PR 2's installed copy, without this PR's flag.
     - Record the run time, the count of `imported` lines and whether the tool output held the whole report, with no path or branch name (G2). The record also says the run used the copy without the flag.
     - The timing counts toward row55 only when stdout's last line starts `Import: complete` and at least one `imported` line printed. Otherwise the record says what the run did, by its last line's token when that line starts `import-peer-worktrees.sh: `, and row55 stays unverified.
     - The record stays in the session.
     - The PR body says only whether a counted run finished inside the bound, or that no run counted.

   The probe's outcomes:
   - A hook or permission-rule denial of any command in this step, the import included, stops this PR. It goes to the engineer verbatim with the gate or rule that gave it (M2), and the engineer decides after reading it.
   - A line starting `import-peer-worktrees.sh: ` is the import's own refusal or failure, not a denial. It follows the timing rule above, and the doc's route for its token applies in the throwaway.
   - A clean pass leaves row19 open.
   - An import the bound kills returns the plan for revision.
7. `/skill-review` on `claude-skills/skills/repo-relocation/SKILL.md` (hook-enforced at commit), then `/code-review`.

## Out of scope

- **Any other change to the two merged scripts.** PR 1 (#1679) and PR 2 (#1699) merged with their own tests and docs (row28, row31, row25). This PR changes only the import's fetch flag and adds its test (row58).
- **An owner-only mode on the directory step 2's fix creates, and any check of a mode.** The engineer's threat model for this repo is single-user machines (row86), and this plan applies it to every stow user (row87).
- **Deleting the old copy.** The runbook has no deletion step (row47). The doc's § "Keeping the old copy" says what deleting it loses and when that is unsafe, and the deletion stays the engineer's later choice (row50).
- **A permanent integration test of the move behavior the runbook relies on.** The engineer chose it as a follow-up (row49). This PR keeps the one-time rehearsal in Verification step 1.
- **A test that the scripts a skill names exist, for this skill or every shipped skill.** The engineer dropped this skill's own test (row64), because its job was merge order and both merges settled it. A test across every skill is its own change (M4).
- **A README-versus-docs altitude rule.** The engineer has not written it (row4), and the `Ask:` line does not include it.
- **A pointer to the runbook in `relocate-claude-config`'s `usage()` or the `deny-repo-relocation.sh` denial text.** It helps users who reach relocation without the README, and the denial is where an agent asked to move the checkout lands. Each is its own change:
  - M6 is the relocate script's only behavior change in this PR (row100).
  - The projection already runs to about 599 (row116).
  - The hook is a `cooperative`-tier gate (`docs/hooks.md:78`), so its edit brings the threat-model review `.claude/rules/plan-files.md` § "Gate hooks in a plan" names.
- **Re-keying markers, ledger files or round state to the new paths.** Markers are written only by the review skills (CLAUDE.md § "Safety", marker bullet), and the path-keying is row9. Ledger and round-state re-keying would write gate inputs from a script and needs its own design. The doc states the cost instead (M1, row26).
- **Any change to `relocate-claude-config`'s behavior past M6.** Only these change: its README references, its three `claude` stow calls (M6's function), and one `.DS_Store` variable with line 497's use of it (row100, row109, row113). It is a standalone real-file copy that sources nothing, so it keeps working while `~/.claude` is broken (verified: `relocate-claude-config.sh:1-17`). The engineer chose not to automate the legacy folded-layout fix in it (row107), and printing the gate as its next command is set aside (row108).
