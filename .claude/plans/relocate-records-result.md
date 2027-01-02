# relocate-claude-config records its own result and says what to run next

## Context

Make `relocate-claude-config` carry the steps and the proof that a move currently leaves to the engineer and the agent.

Ask: "I want to reduce the friction in this repo's relocation process (the /repo-relocation skill, docs/repo-relocation.md and the relocate scripts)."

A real move showed four problems this PR addresses. The session that followed could not tell whether the move had finished, because nothing recorded the run and the start tail had covered its output. The engineer had to run `--repair` only to prove the move was done. Renaming the peer clone aside was a separate hand-pasted command. Recovering from a failed run meant reading `docs/repo-relocation.md` § "Re-linking and recovery" first.

The outcome is one hand-over the engineer runs with `source`, a record the next session can read, and a next-step message printed by the script itself.

This is the first of three PRs. The other two are still to merge.

Series:

1. `relocate-records-result`: the move script records each run, prints the next step and checks for running sessions, and the skill hands over one file to `source`, with the doc edits that forces
2. `relocate-check-script`: a read-only after-move check script, then the skill and doc rewrite that uses it and asks fewer questions
3. `relocate-carry-uncommitted`: the peer import carries uncommitted work and stashes without requiring commits

## Approach

The move script logs how each run started and ended, and one exit handler says where the checkout is and what to do next. The script also refuses to start while a session runs. The skill writes its shell lines to a file, the peer's rename included, so the engineer types one `source` command.

Exit codes, the split between stdout and stderr, and the progress lines do not change. Two existing texts do. The retry command that an exit 3 run ends with gains the form the docs require. The closing reminder not to run the command with sessions open goes, because the script now refuses to.

### The log

- The path is `~/.claude-config-relocate.log`. Each run appends to it.
- A run opens with a start line holding the time with its UTC offset, the pid and the arguments, each quoted so that it reads back as typed. It closes with an end line holding the time in the same form, the same pid, the exit status and one state word from the list in the next section.
- Between them is each `err` line of the run, and the notice that `git worktree repair` may write in a directory the script did not pass to it. The other progress lines and what Stow, git and `claude` print are not logged.
- One helper does every append. It prints nothing and always succeeds, so no failed write can change the run. It writes nothing to a log path that is a symlink or not a regular file.
- A run that cannot write the log prints no warning, because step 6 of the skill asks the engineer, as it does today, when the log holds no run for the destination.
- Each record is one line, with every control character in it replaced by `?`.
- The handler's message, with its `--repair` command, is not logged.
- Logging starts in `main` after the arguments parse, so `-h`, exit 2 and a test that sources the script write nothing.
- The times come from bash's own `printf` time format, because one existing test runs the script on a PATH without `date`.

### The exit handler

`main` sets one `EXIT` trap that passes the exit status to the handler, plus `HUP`, `INT` and `TERM` traps that only exit with 129, 130 and 143. The handler turns off exit-on-error, reads the state, writes the log's end line, prints the message to stderr, and exits with the status it was given.

It reads only globals that `main` sets before the trap. One of them records that the run is about to make its first change, which is the unstow in the primary form and the quarantine of dangling links in `--repair`. Both forms check the backup dir before that point. These are the states and what each message says:

- **`done`:** the run printed its closing text and exits 0. No message.
- **`unchanged`:** the run ended before its first change, refusals included. The message says that this run changed neither the checkout nor its links, leaves the next step to the error above it, and names the log as the record of earlier runs.
- **`not-moved`:** the unstow had started and only the old path exists. The checkout is still there and some links may be missing, so fix the error and run the same command again.
- **`moved`:** only the new path exists. The checkout moved and linking did not finish, so fix the error above, then run the `--repair` command that is stderr's last line.
- **`unclear`:** the unstow had started and both paths exist, or neither does. The message is words only, with no relocate command to paste:
  - It names both paths and says which exist.
  - When both exist, it says to compare them with `diff -rq`, keep the copy that lacks nothing the other holds, and move the other out of the way first.
  - If the old copy is the one kept, run the same command again.
  - If the new copy is the one kept, run `--repair` on it, in the form that `docs/repo-relocation.md` § "Re-linking and recovery" gives.
- **`repair-incomplete`:** a `--repair` run made its first change and did not finish, so fix the error and run the same command again.

When re-linking fails, the script's own exit 3, the run logs `moved` or `repair-incomplete` and keeps its existing closing text in place of the message. A flag that `report_relink_outcome` sets decides this, not status 3, because Stow can also return 3.

Every message also says to start no session by hand until a run finishes, because the hooks may not be linked. `unchanged` says it too, because an earlier run may have broken the links.

One helper prints the `--repair` command, for `moved` and for exit 3:

- The form is `env -u CLAUDE_CONFIG_DIR <home>/.local/bin/relocate-claude-config --repair <resolved destination>`, with each path shell-quoted as the exit 3 line does today.
- `--allow-outside-home` is added when the run had it.

New text must not contain `unstowing`, `moving`, `mv failed`, `stowing at`, `could not move`, `is a real directory`, `The checkout moved to` or `Done.`. The docs or existing tests read those as signals.

### The session check

The primary form runs `pgrep -u <uid> -x claude` just before its first change, with `-a` added on every system but Linux. The script never receives another process's command line, which can hold a prompt.

- **Match:** refuse with exit 1, name the pids, and say to quit those sessions and then run the same command again. The refusal also gives the line `ps -o pid,tty,lstart -p <pids>`, with the pids joined by commas, which shows the terminal each one runs in.
- **No match:** go on.
- **`pgrep` missing or any other status:** warn that sessions could not be checked, and go on.

There is no override flag, because quitting the named process is always possible. `--repair` is not checked, because the hooks are already broken when it is needed.

### The hand-over

For each hand-over that has shell lines, the skill makes a new directory with `mktemp -d /tmp/relocate.XXXXXX` and writes two files in it:

- `start` holds the gate line from `docs/repo-relocation.md` § "Re-linking and recovery", rule 1.
- `handover` holds the hand-over's commands joined by ` && `, ending in the start tail when that hand-over has one. Step 5's rename keeps its own line before them.

The skill's rules for them, with `<hand-over dir>` as the directory's literal path:

- Hand over `source '<hand-over dir>/handover'`.
- Show the engineer both files as read back from disk.
- The start tail is ` && source '<hand-over dir>/start'`, and "the gate on its own" is `source '<hand-over dir>/start'`. Every other mention of either term in the skill stays right.
- Put neither `exit` nor `set -e` in either file, because it would end or change the engineer's own shell.
- When a hand-over needs a manual act, as step 2's fix of a linked dir does, give the acts as chat text. Only the commands after the last act go in the file.

If the directory is gone before a retry, `source` fails and starts no session, and the docs section that the hand-over names gives the full commands.

The gate line now ends in `claude '/repo-relocation'`, so the session it starts opens on the skill.

Step 5's `handover` file holds today's two lines, the first only when renaming:

```text
[ -e '<peer>.aside' ] || mv '<peer>' '<peer>.aside'
env -u CLAUDE_CONFIG_DIR '<home>/.local/bin/relocate-claude-config' '<destination>' <start tail>
```

After a refused or failed move the peer stays at `<peer>.aside`, and step 5 tells the engineer so. Running the same `source` line again skips the rename and goes on to the move.

### Assumption ledger

**Root:** after a move, neither the engineer nor the next session can tell whether the last run finished, where the checkout is, or what to run next, and the peer rename is a separate command to paste.

**Givens:**

- The script is one self-contained file that must run while `~/.claude` is broken. `code-file-size-exceptions.toml` records that as a structural exception, and changing how it is installed needs its own decision.
- Stow, git and `claude` choose their own exit statuses and output.
- A machine runs the copy its last `./install.sh` installed, so it gets this change only after a pull and an install. The engineer owns when that happens, and the skill's step 1 already asks for both.

**Rows:**

1. The request names two things: steps asked of the engineer that could have been scripted, and a log that shows whether the process ended properly. `[engineer-verified: "things that could have been scripted that were asked of me, and the log you added that enables you to check if the process ended properly"]` anchors: root
2. The work may ship as more than one PR. `[engineer-verified: "Sure you can split"]` anchors: root
3. The engineer accepted the session's proposal for this PR as a whole and asked for this design pass first. `[engineer-verified: "That all sounds good. Before you start have the architect take a look at your plan"]` anchors: root
4. That proposal, in the session's words, had five parts: a log with start and end markers that is evidence and not the gate, a printed state and next command, a flag that renames the peer, a session check that sees the script's own ancestors, and a hand-over file run with `source`. The engineer restated none of them, so each part's form is open to this design. `[unverified]` anchors: row3 — superseded by row36: the flag that renames the peer
5. The manifest cannot prove that a run finished. The script writes it in `finish_relocation`, before it re-points listed dirs and repairs worktrees. `[verified: relocate-claude-config.sh:460-465, 1081-1085]` anchors: root
6. Readers depend on the two streams and their order. The docs read the last of the `unstowing` and `moving` lines on stdout and the `mv failed` line on stderr, and the exit-3 retry command must be stderr's last line. `[verified: docs/repo-relocation.md § "Re-linking and recovery"; relocate-claude-config.sh:1065-1071, 1035; test_relocate_claude_config.py:517]` anchors: root
7. A failed run never starts a session, so what Stow or git printed is still on the engineer's terminal. `[verified: docs/repo-relocation.md § "Re-linking and recovery", rule 2]` anchors: root
8. **The log holds only the script's own lines.** Each write is a plain append from the script, so it finishes before the exit and leaves both streams alone. No prototype is needed. Heavier forms set aside: a `tee` per stream lets the two copies swap order, which row 6 forbids; one merged `tee` loses the split; a `tee` in the hand-over line replaces the script's exit status, which row 7's start tail tests. anchors: row1, row5, row6, row7 — superseded by row34: the reason against a `tee` in the hand-over line — superseded by row37: that a plain append leaves both streams alone, which is false when the append fails
9. A run can exit 0 with something undone: marketplace registration failed, a link was left alone, or a recorded worktree is missing. Each prints one of the script's own lines, so each is in the log. `[verified: relocate-claude-config.sh:441, 456, 771, 925]` anchors: root — superseded by row37: that each is in the log, because a link left alone is reported on a progress line
10. Bash runs a trap set for a signal only after the current command ends, and a subshell does not inherit the script's traps. `[verified: bash manual, "SIGNALS" and "COMMAND EXECUTION ENVIRONMENT"]` anchors: root
11. Whether bash runs a lone `EXIT` trap when a signal kills it was not tested. The three signal traps turn each signal into an ordinary exit, so the design does not depend on it. `[unverified]` anchors: row10 — superseded by row29: that this was not tested
12. **One exit handler reads the state from which path exists.** That stays right when a run is interrupted mid-move, where a step variable could be stale. Lighter forms set aside: a message at each exit site misses `set -e` exits and signals, which have no site; the existing doc table is the reading this PR removes. anchors: root, row10 — superseded by row28: that which path exists is enough on its own, which is false before the unstow and once the peer is back in place
13. On macOS `readlink -f` returns 1 for a path whose last part does not exist, so the script must build a not-yet-existing destination from its parent. `[verified: run on Darwin this session]` anchors: root — superseded by row36: that the script must build that path, which only its own peer rename needed
14. Without `-a`, macOS `pgrep` leaves out its own ancestors. `install.sh:245` has no `-a`. `[verified: run on Darwin this session; pgrep(1)]` anchors: root
15. On Linux, `pgrep` accepts `-a`, where it means "print the full command line", and does not leave out ancestors. A test in this PR checks both on CI's Linux runner. `[unverified]` anchors: row14 — superseded by row27: that the test checks `-a` on Linux
16. **The session check refuses before the first change.** Lighter forms set aside: `install.sh`'s query misses the session that launched the script, per row 14; the existing reminder prints only after the move, at `relocate-claude-config.sh:957-966`. anchors: row14, row15 — superseded by row27: the reason against `install.sh`'s query on Linux, where the script now runs that same query
17. **The script renames the peer.** Two lighter forms were set aside. The guarded `mv` in the hand-over file runs before the script's own refusals and cannot be undone after a failed move. Renaming without a flag turns today's "already exists" refusal into a silent rename. anchors: row1, row13 — superseded by row36: the whole row
18. A sourced file that sources another still changes the caller's directory and fires zsh's directory hook, which direnv uses. `[verified: run in zsh this session; docs/repo-relocation.md § "Re-linking and recovery", rule 4]` anchors: root
19. Today the engineer must cut the start tail out of the hand-over line and add it to each retry. `[verified: repo-relocation/SKILL.md § "Rules", hand-over lead item 4]` anchors: root
20. **Two files run with `source`.** The start tail in its own file is a short fixed suffix for any retry. Lighter forms set aside: running the file with `bash` loses the directory change and the hook in row 18; pasting the lines keeps the splice in row 19. anchors: row18, row19 — superseded by row30: the reason against pasting the lines
21. The worktree gate allows a Write to a path in no git repository. Where the home directory is itself an enforced repository it denies, and the skill's existing rule on denials then stops and asks. `[verified: require-worktree-for-file-writes.sh, the repository walk]` anchors: row20
22. The session check stays in this plan's scope. `[engineer-verified: "Keep it (Recommended)"]` anchors: root
23. This plan goes ahead at its `Projected diff:` without a split. `[engineer-verified: "I meant to approve proceeding as one PR"]` anchors: root
24. Dropped form of the exit handler (/plan-review round 1): it put the peer back before reading which paths exist, so an untouched peer read as a partial copy. It also ended a refused run with a command, sometimes `--repair` on the manifest's word, which the script's own comment says not to trust alone. `[verified: relocate-claude-config.sh:198-207, 1043-1058, 1096]` anchors: root
25. Dropped form of the log (/plan-review round 1): it held each message unescaped, plus the next command for the skill to hand over. The script prints the destination as typed, so a newline in it could forge a record. The logged command also lacked the form the docs require. `[verified: relocate-claude-config.sh:312, 1035; docs/repo-relocation.md § "Re-linking and recovery"]` anchors: root
26. Dropped form of the hand-over files (/plan-review round 1): two fixed paths in the home directory. The worktree gate denies those writes where the home directory is an enforced repository, and a denied step stops the runbook. A fixed path also names a different command at each hand-over. `[verified: require-worktree-for-file-writes.sh:140-180; repo-relocation/SKILL.md § "Rules"]` anchors: root
27. **The session check passes `-a` everywhere but Linux.** Off Linux it adds the script's own ancestors and still prints pids only. On Linux it would only return command lines, and CI's Linux run of the real-`pgrep` test checks that ancestors are listed without it. anchors: row14, row15
28. **The handler reads the state before it puts the peer back.** A marker set just before the unstow tells a refusal from a stopped move, and after it the paths decide. Only a run that moved the checkout ends with a command. Any other failed run is repeated by running the same line again, start tail included. anchors: row10, row24 — superseded by row36: the put-back, because the script no longer renames the peer
29. A shell with only an `EXIT` trap that gets `TERM` runs that trap with status 0, so `done` needs the closing text as well as exit 0. With the handler's order as planned, a second signal and a failing step neither stopped it nor changed the first status. `[verified: run in bash on Darwin this session]` anchors: row10 — superseded by row38: the result for a second signal, which the handler no longer ignores
30. **Two files in a new directory for each hand-over, run with `source`.** The start tail's own file gives a retry a short suffix. The other file scripts the line the engineer would otherwise copy, which is the kind of step row 1 names. Two lighter forms were set aside. Pasting that one line needs no second file, but it leaves a composed command for the engineer to copy. Fixed paths under `~/.claude`, which the gate exempts, are lost in step 2's fix of a linked `~/.claude` unless the engineer moves them. anchors: row1, row18, row19, row26 — superseded by row36: the reason against pasting, because the engineer chose to put the rename line in the file
31. On the real move, the engineer was handed a paste block for the repair and wrote "why can't you script that up for me". This comes from another session's transcript. `[unverified]` anchors: row1
32. `claude` accepts a skill name as its first prompt. This repo's docs show only plain text there, in the `claude-auto` entry of `docs/scripts.md`. If it does not work, the engineer types the name, as today. `[unverified]` anchors: root
33. **The log gives state, never a command.** The skill builds every command it hands over from its own canonical paths, so nothing that can append to the log chooses what the engineer runs. anchors: row1, row25 — superseded by row37: that the log holds no command
34. A `tee` in the hand-over line can keep the script's exit status, in a subshell with `pipefail`. It is still set aside, because it merges the two streams in row 6 and records nothing when the script runs on its own. `[verified: run in zsh and bash this session]` anchors: row6
35. An unrelated plugin marketplace repository passes `repo_looks_legitimate`, which tests only for `.claude-plugin/marketplace.json`. The flag therefore also looks for this script at the path `finish_relocation` installs from. Comparing the two origins was set aside, because the parser for them is in `_lib.sh`, which this script must not source. `[verified: relocate-claude-config.sh:11-14, 119-121, 464; import-peer-worktrees.sh:259-264]` anchors: row17 — superseded by row36: what the flag checks, because there is no flag

36. The rename of the peer to `.aside` is a line in the hand-over file, not a flag of the move script. `[engineer-verified: "Line in the file (Recommended)"]` anchors: root
37. **The log holds the start line, the `err` lines and the end line, and no append can fail the run.** Under `set -e`, a failed append in `err` would end the run before the restore stow. Progress lines add nothing the state word or step 6 lacks, since step 6's scan finds a link left alone. Three `err` lines name a `claude plugin marketplace add` command, so the skill takes no command from the log. `[verified: by reading relocate-claude-config.sh:70, 427, 441, 456, 771, 1070-1074; repo-relocation/SKILL.md step 6]` anchors: row1, row6 — superseded by row41: that no progress line is logged, and that none adds anything step 6 lacks
38. **The handler does not ignore a second signal.** It renames nothing, so a second signal can cut off only the end line and the message, and which paths exist still shows the state. anchors: row10, row36
39. With sessions open, every process the query matched had a terminal, so no background `claude` process was found. If one ever blocks a move, the refusal's `ps` line shows its command. `[verified: run on Darwin this session]` anchors: row22 — superseded by row40: that the `ps` line shows the command
40. **The refusal's `ps` line leaves out the command.** `args` prints the command of every pid listed, and that can hold another session's prompt. An agent that ran the line would take those prompts into its own transcript. The pid and start time still identify a process with no terminal, a case row 39 did not find. anchors: row22, row39
41. **One progress line is logged: the notice that `git worktree repair` may write in a directory the script did not pass to it.** The start tail covers that line after a finished run, and step 6 has no check that would find it. The notice that Stow ignores an untracked entry stays out, because the entry's content stays in the checkout and `install.sh` ignores the same entries. `[verified: by reading relocate-claude-config.sh:522-562, 914-916; install.sh:478-491; repo-relocation/SKILL.md step 6]` anchors: row1, row6
42. `claude/.claude/scripts/tests/test_relocate_claude_config_repair.py`, `claude/.claude/scripts/tests/test_relocate_claude_config_untracked_entries.py` and `claude/.claude/scripts/tests/test_relocate_claude_config_declared_dirs_integration.py` join this plan's Critical files. `[engineer-verified: "Keep all three (Recommended)"]` anchors: root
43. `claude/.claude/hooks/tests/test_deny_repo_relocation.py` joins this plan's Critical files. `[engineer-verified: "Add it (Recommended)"]` anchors: root

## Critical files

Two dispatches to `code-writer`, in this order, because the second describes what the first builds.

**First: the script and its tests** (Verification steps 1 to 4)

- `claude/.claude/scripts/relocate-claude-config.sh`: the log, the exit handler and the session check.
  - Reuse `err` and `canonicalize_for_comparison`.
  - Remove the closing reminder not to run the command while other sessions are active.
  - Correct the header where it goes stale: the causes of exit 1, and the sentence saying a 3 from Stow comes with no closing `--repair` line.
- `code-file-size-exceptions.toml`: this script's `ceiling`, set to its new exact line count.
- `claude/.claude/scripts/tests/_relocate_helpers.py`:
  - `_run_script` puts a `pgrep` stub that finds nothing first on PATH, kept outside the fake home. Without it, every primary-form test fails on a machine with a session open. A test can make the stub report sessions or leave it out.
  - It takes over what more than one test file needs: the PATH with only the basic tools, now inline in the marketplace tests, `_build_real_skills_dir_failure` and `_words_bash_reads_from` from `test_relocate_claude_config.py`, and any other helper the new file would otherwise copy.
  - A fixture plants the installed copy as `install.sh` does. `_run_printed_retry_line` keeps its check that the copy is there, so a printed command cannot reach a real installed one.
- `claude/.claude/scripts/tests/test_relocate_claude_config_run_record.py` (new): the log, the handler and the session check.
- `claude/.claude/scripts/tests/test_relocate_claude_config.py` and `claude/.claude/scripts/tests/test_relocate_claude_config_worktrees.py`: the three assertions on the first words of the exit 3 retry line take the form the docs require, and the assertion on the removed reminder goes. One existing worktree case for the `git worktree repair` notice also asserts that the log holds it.
- `claude/.claude/scripts/tests/test_relocate_claude_config_marketplace.py`: use the shared PATH setup.
- `claude/.claude/scripts/tests/test_relocate_claude_config_repair.py`
- `claude/.claude/scripts/tests/test_relocate_claude_config_untracked_entries.py`
- `claude/.claude/scripts/tests/test_relocate_claude_config_declared_dirs_integration.py`

**Second: the skill, the docs and one hook message** (Verification steps 1, 2, 5, 6 and 7)

- `claude-skills/skills/repo-relocation/SKILL.md`:
  - § "Rules": write the two files and hand over `source`, as **The hand-over** above says.
  - The hand-over lead keeps its first item. These replace the rest:
    - When no session starts, start none by hand.
    - Do what the run's last lines say. Run the same `source` line again, or run the command they end with, followed by ` && source '<hand-over dir>/start'`. Show that suffix with the real directory filled in.
    - If those lines do not settle it, read `docs/repo-relocation.md` § "Re-linking and recovery", in the copy the current third item names.
  - Step 5: its two lines go in the `handover` file, and the lead's items gain where the peer is after a refused or failed move.
  - Step 6, first bullet: read the log instead of asking whether a run printed `Done.`. Judge by the last run in it that names `<destination>` and is not `unchanged`:
    - It finished when its end line has the start line's pid, exit 0 and `done`. Show the engineer that run's lines, because a run that exits 0 can still report something left undone.
    - It did not finish when its end line says anything else or is missing. Show its lines and, as today, point at `docs/repo-relocation.md` § "Re-linking and recovery" for the cause they name, then hand over `--repair` in the trigger's form.
    - Ask as today when there is no log or no such run.
    - Take no command from the log.
- `docs/repo-relocation.md`:
  - Add the session refusal, the printed next step and the log.
  - For the log, state each of these:
    - its path, the fields of its start and end lines, and the state words;
    - what it leaves out;
    - that a run that cannot write the log prints no warning, so a start line with no end line means the run was killed or could not write the log.
  - § "Re-linking and recovery", rules 1 and 3: the gate passes `/repo-relocation` as the first prompt.
  - Correct what goes stale:
    - the text telling readers not to run the primary form while sessions are active;
    - the words saying the run's own retry line has the bare form;
    - the bullet saying an interrupted run prints no retry line.
- `docs/scripts.md`: the script's entry gains the refusal and the log.
- `claude/.claude/hooks/deny-repo-relocation.sh`: the denial message says that the engineer runs `relocate-claude-config`, from a plain terminal with every session quit, and names `/repo-relocation` as the walk-through.
- `CHANGELOG.md`: one entry under Unreleased, with a migration note to run `./install.sh` before the next relocation.
- `claude/.claude/hooks/tests/test_deny_repo_relocation.py`

Projected diff: about 530 changed lines: 150 in the script, 300 in tests, 80 in the skill, docs, hook message, changelog and exception table.

## Verification

1. Run the selected tests: `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. The existing relocate tests pass, and the only assertions in them that change are the four that Critical files names.
2. Run both linters: `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` and `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`.
3. The run-record tests cover:
   - a finished run logs matching start and end lines with exit 0 and `done` and prints no warning about sessions, an awkward destination name reads back from the start line, a second run appends, and a failed marketplace registration is in the log;
   - each state gives its word and its message, which says to start no session by hand and holds none of the reserved phrases above;
   - `not-moved` comes from a failed unstow, and `repair-incomplete` from a `--repair` whose quarantine move fails, so a first-change marker that is set too late fails the test;
   - exit 3 gives `moved` or `repair-incomplete` by mode and prints its closing text once;
   - the printed `--repair` line is not in the log and succeeds when run as printed, for `moved` and for exit 3, after a first run with `--allow-outside-home` and the awkward name;
   - an `mv` shim that copies everything and then fails gives `unclear` with no relocate command, and `--repair` on the new copy succeeds once the old one is moved away;
   - a Stow failure with status 3 still gets the handler's message;
   - `HUP`, `INT` or `TERM` while a Stow shim blocks the re-stow after the move gives `moved` and the `--repair` line, with 129, 130 or 143:
     - the run starts in a process group of its own, with all three signals at their default action;
     - the test sends each signal to that group, which ends the shim too and never reaches the test runner;
     - the shim reports that it is blocking before the test sends the signal, with no fixed sleep, and the wait for the run to end is bounded;
   - a refusal by the backup-dir guard, in either form, for an existing destination or for a missing destination parent exits 1 with the `unchanged` message and no command;
   - an `mv` shim that makes the log read-only and then fails still leaves the `claude` links restored and the exit status 1, with no shell error about the log (skipped for root, which can still write it);
   - a symlink at the log path leaves its target unchanged, and a refused destination name holding a newline and an escape character gives one `err` record with no control character in it;
   - exit 2 writes no log, and neither does a sourced run that calls `err`.
4. The session-check tests cover:
   - a stub that reports two pids gets a refusal with nothing changed, the `unchanged` message and one `ps` line, which is the whole line above with both pids, and `--repair` succeeds under the same stub;
   - no `pgrep` on PATH warns and the move succeeds, and so does a stub that exits 2;
   - neither the refusal nor that warning holds a reserved phrase;
   - with a `uname` stub, the arguments `pgrep` gets are the whole query above, with `-a` for Darwin and without it for Linux, whatever system runs the test;
   - with the real `pgrep` and a copy of bash named `claude` as the ancestor, that ancestor's pid is among those named. CI's Linux run of this test settles row 15's claim about ancestors.
5. Check step 5's hand-over by hand in a scratch home, with a stub `claude`, a stub relocate command and a scratch peer directory. Write both files as the skill says, then `source` the hand-over in `zsh -f` and in `bash`:
   - with the relocate stub failing, the peer is at `<peer>.aside` and `claude` does not start;
   - with it succeeding on a second `source` of the same file, the rename is skipped, and `claude` starts in the destination with `/repo-relocation` as its argument.
6. Run `claude '/repo-relocation'` once from the checkout and quit at the skill's first question. If the skill does not load, take the argument out of the gate line and have the hand-over lead say to type the name (row 32).
7. Run `/skill-review` on the skill change, which the commit gate requires.

## Out of scope

- The after-move check script, the wider rewrite of the skill and doc, and asking fewer questions: they are the second PR in the Series list.
- Carrying uncommitted work and stashes across from the peer: it is the third PR in the Series list.
- Making a second primary run act as `--repair` when the checkout already moved. The destination could hold a peer instead, and the script cannot tell the two apart in every case, so the run refuses and names the log.
- Logging what Stow, git and `claude` print. Row 7 says why it is not needed for this goal.
- Adding `-a` to `install.sh`'s own session check. Raise it with the engineer as a separate fix. It has the blind spot in row 14, but it guards the installer's migrations, which this request does not cover.
- Re-quoting the three `claude plugin marketplace add` commands that the script already prints. The skill hands over none of them, and its own marketplace check covers a failed registration.
- Moving the object-alternates check into the script. The skill already stops on it before the hand-over.
- Detecting open Cursor sessions, which the check by process name does not see.
