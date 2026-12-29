# A runner that records PR cost unattended

## Context

The goal of this plan is a runner that records the PR-cost ledger for the session's repository with no one typing a command, ready for a later session-start hook to start it.

Ask: "Please do what that other session said" (carried from a handoff); "There shouldn't be anything with this repo that require a periodic manual action. Thats a defect" (carried from a handoff); "Yes, same hook (Recommended)" (carried from a handoff); "We can't have any silent failures and also we should be able to fix issues that cause these failures here." (carried from a handoff); "I never run this command by hand. If it’s supposed to be run on a regular cadence it needs to be automated" (typed, about `routing-guard --capture`).

Why now: `pr-cost --record` is the only writer of the PR-cost ledger and only a person runs it. Transcripts are deleted after `cleanupPeriodDays`, so a PR recorded late or never is understated or lost. PR 2 of the series is merged, so a `--record` run now stops with an error on a failed lookup instead of writing an incomplete row.

Neither PR in this plan adds a trigger. They build what the trigger will start.

Series: `.claude/plans/automate-cost-ledger.md` is the approved series plan, and its "Out of scope" section holds each later PR's scope. PRs 1 and 2 are merged. This plan is for PR 3a and PR 3b, which were PR 3 until the split chosen by label "Split, A first (Recommended)". Still to merge, in order:

- **PR 3a (this plan, Part A below):** `pr-cost --record` reads only opted-in accounts, no longer skips an opted-in account with exit 0, and exits 1 on an opt-in it cannot use.
- **PR 3b (this plan, Part B below):** the runner script, for the PR-cost ledger only.
- **PR 4:** `cost-ledger` records weeks that have closed.
- **PR 5:** the failure notice. It also covers a run that a failed PR lookup stopped, and one that exits 1 over a shared head name whose newest PR is too recent.
- **PR 6:** the session-start hook that starts the runner, a limit on how often and how many runs start, and corrections to the scheduled-caller passages in `docs/pr-cost.md`.
- **PR 7:** the weekly ledger joins the runner and the hook.
- **PR 8:** `routing-guard --capture` runs automatically, including a replacement for the branch list a person writes today. Added by the engineer's answer above, at the position chosen by label "Last, as PR 8 (Recommended)".

Order rules from the series plan: no trigger lands before PR 5, and the weekly ledger does not join the runner before PR 4.

## Approach

A new script, `record-cost-ledgers.py <directory>`, runs `pr-cost --record --all-accounts --this-repo` for the repository that holds the directory, and keeps the output of every run. Before it can run unattended, `pr-cost --record --all-accounts` changes in three ways:

- It checks an account's opt-in before it reads that account's transcripts.
- It tells an opt-in it cannot use apart from one that is off.
- It exits 1 when it skips an account that is opted in, or whose opt-in it cannot use.

The work has two parts. Part A changes `pr-cost` and the installer's legacy import, and part B adds the script. Part A can ship alone. Part B needs part A, because the script runs `pr-cost` and row 4 limits what that run reads.

**Part A: the account loop in `_pr_cost_report`, one check in `_config.py`, and the installer's legacy import**

- **Opt-in before reading.** Three changes:
  - The transcript scan and the lines it prints become one helper. Read mode calls it where the scan is today.
  - Under `--record`, the helper runs after the opt-in check and the check that the ledger is outside git. It still runs before the run's first write.
  - Under `--all-accounts --record`, the archive check moves from before the loop into it, one account at a time, between those two checks and the scan.

  Under `--all-accounts`, an account that is not opted in then has neither its transcripts nor its archive listed. No recorded value changes (row 9).
- **Single-account `--record` keeps its archive refusal.** That check stays ahead of the opt-in check and of any `gh` call, with the refusal's own line and exit code (`pr_cost.py:725-729`). Read mode does not change either.
- **Unusable opt-in.** A new function in `_config.py` reports an account's opt-in as unusable in any of these cases:
  - Its `claude-config.toml` exists but cannot be read. A dangling link counts, and so does a directory in the file's place.
  - A line that the reader rejects contains the key's name (row 38).
  - A line gives the key a value of the wrong type.

  When the function reports an account, `--record` reads no transcript of it. A single-account run exits 1, and `--all-accounts` skips the account. This wins over whatever the key otherwise reads as, on or off, and a valid line elsewhere in the file does not change it.

  The printed line says that the opt-in cannot be used, not that it is off, and under `--all-accounts` it names the account. The summary counts the account as skipped, not as "not opted in". Today's reader treats all three cases as if the key were absent (row 21).
- **No silent skip.** Under `--all-accounts`, an opted-in account whose ledger path is inside a git working tree is skipped today with exit 0 (row 10). That skip and the unusable opt-in skip now set the same exit-1 flag as an account whose archive refuses. The flag's name covers all three.
- **Legacy import.** `install.sh` runs `migrate-legacy-config.sh`, which copies each old per-key file into `claude-config.toml`. It no longer writes a key that already has a line there, even one whose value has the wrong type, because today it can turn an opt-out into an opt-in (row 44).
  - The import leaves the line as written and does not offer the key's legacy file for deletion.
  - The line still does not decide the key. The legacy file or the default does, until the line is corrected (row 21).
  - The import warns when it skips a key for this reason. The warning names the key, says that its value has the wrong type, and says what decides the key until the line is corrected.

The code stays in `pr_cost.py`, because the split that `code-file-size-exceptions.toml` names for that file keeps `_pr_cost_report` whole.

**Part B: `record-cost-ledgers.py`**

1. **Opt-in.** It checks `pr_cost_recording` for the session's own account, part A's new check included.
   - When the opt-in is unusable, or the config directory or the key's schema cannot be read, it says so on stderr and exits 1. This wins over "off".
   - Otherwise, when the key is off, it exits 0, starts nothing and writes nothing.
2. **Repository.** It asks git for the repository's common directory, as an absolute path with links resolved, and hashes that path into a key.
   - Every worktree of one repository has the same key.
   - The call has a 10-second limit, like the package's own local git calls (`scope.py:119-127`).
   - `GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR` and `GIT_INDEX_FILE` are removed from the environment, for this call and for `pr-cost` (row 23).
   - When git fails, the script says so on stderr and exits 1 with no run file. A directory outside any repository ends here.
3. **Directory.** It creates `<config-dir>/ledger-runs/` when that is missing, and writes the directory's `.gitignore`. An error in this step or the next goes to stderr with exit 1.
4. **Run file.** It creates a new file in the same directory. The name starts with the key and the start time, and is never reused, even by a run that starts at the same moment. The first line is JSON with the directory, the common git directory, the command and the start time.
5. **Run.** It starts `pr-cost` with these settings:
   - It runs in the given directory, under the script's own interpreter, from the `transcript-analysis.py` beside the script's own link-resolved path.
   - It has no stdin.
   - Its stdout and stderr both go to the run file, unbuffered so that the lines keep their order.
   - It has no time limit (row 22).
6. **End.** It adds a newline and then a last JSON line with the end time and the exit code, which is negative when a signal ended `pr-cost`. The script exits 0 when `pr-cost` did, and 1 otherwise.

**The run files:**

- **Keeping them.** The script deletes no run file, not even a successful run's. A successful run can print a line that no later run repeats (row 35), and its file is the only sign that it ran. PR 5 sets how long the files stay, before PR 6 adds a trigger.
- **What one holds.** It holds `pr-cost`'s output as printed. That includes other opted-in accounts' output (row 30). It also includes a config warning about any declared account, opted in or not, with that account's config path and up to 80 characters of the line (row 32).
- **Reading one.** The last line gives the result. A file with no last line is from a run that is still going, or from one that was stopped before `pr-cost` ended. A person tells the two apart by checking whether a `pr-cost --record` process is still running. PR 5 chooses how its notice does.
- **Permissions.** The directory is 0700 and its files are 0600, because the first line names a local path and a traceback can name others.
- **Git.** The `.gitignore` ignores everything in the directory, itself included, so a repository that holds the config directory does not pick the files up. Every run writes it before it creates a run file, even when the directory already exists.

The script imports only `_config` and `_config_dir`, not the `transcript_analysis` package, so a package that fails to import becomes a recorded failure instead of a crash nobody sees.

**Set aside:**

- A flag that makes only the unattended run skip the reading. By-hand runs would keep reading accounts they then skip, for no benefit.
- One log that every run appends to. It needs trimming, and trimming can drop a failure nobody has seen.
- A lock that stops two runs on one repository from overlapping. A hung run would hold it, and every later run would then exit 0 and record nothing (row 41). PR 6 decides how to limit overlapping runs (row 40), and nothing starts the script automatically before then.
- A shared state directory for all accounts. It would put every account's run files where every account's sessions read them.
- One `pr-cost` run per account, each with its run file in that account's own directory. It would keep other accounts' output out of the session account's run file (row 27). It is possible today, with the costs in row 39. The engineer was told that it is possible and kept one run for every opted-in account (row 31).
- Bash, as in `reconcile-project-plugins.sh`. Part A's new opt-in check needs Python (row 33).
- Making a line of the wrong type decide its key, so that `"off"` turns the key off. It would change how every hook and script reads every key, and would have to guess what the author meant.

**Assumption ledger**

Root: only a person starts `pr-cost --record`, so a PR that nobody records before its transcripts are deleted is understated or lost.

Givens:

- Claude Code deletes transcripts after `cleanupPeriodDays`. The vendor sets that behavior.
- `gh` availability, sign-in and rate limits, and which account a session is signed in to. GitHub and the consumer's own setup control them.

Rows:

1. An automatic run covers the repository of the session that triggers it. `[verified: .claude/plans/automate-cost-ledger.md row 1, an engineer answer]` anchors: root
2. An automatic run covers every opted-in account. `[verified: .claude/plans/automate-cost-ledger.md row 2, an engineer answer]` anchors: root
3. Turning on `pr_cost_recording` also allows an automatic run to record that account's PR costs, calling `gh` with no one typing. `[engineer-verified: "Existing opt-in covers it (Recommended)"]` anchors: root
4. The automatic run reads the transcripts of opted-in accounts only. `[engineer-verified: "Opted-in only (Recommended)"]` anchors: row2
5. A session in an account that is not opted in never starts a run for the accounts that are. `[engineer-verified: "No, never (Recommended)"]` anchors: row2
6. `routing-guard --capture` is automated last, as PR 8, so nothing here covers it. `[engineer-verified: "Last, as PR 8 (Recommended)"]` anchors: root
7. Row 3 needs no new setting, only an update to the key's prompt text and docs. This is the session's option description, not the engineer's words. The new text says what is true once this PR merges: the script can record an opted-in account's rows from any opted-in account's session, with no one typing `pr-cost`. `[unverified]` anchors: row3 — superseded by row26: what the new text says
8. Today the loop scans an account's transcripts before it reads that account's opt-in. Every account's archive is listed before the loop starts. `[verified: pr_cost.py:725-729, 752-772, 791]` anchors: row4
9. The scan uses nothing the three checks produce, and they use nothing from the scan, so the new order changes no recorded value. A skipped account no longer prints its scope lines. `[verified: pr_cost.py:745-907]` anchors: row8
10. Under `--all-accounts`, an opted-in account whose ledger is inside a git working tree is skipped with exit 0. A home directory kept in git causes this. The same case exits 2 in a single-account run. `[verified: pr_cost.py:881-899, 1192-1212]` anchors: root
11. The script keeps the whole output, because the exit code alone does not say why a run failed. Exit 1 covers a run that stopped early and one that finished with problems, and the reason is only in the printed lines. `[verified: pr_cost.py:1197-1212; docs/pr-cost.md § "Write-time check failures"]` anchors: root
12. A row with a failed cell counts as captured, so the next run skips it and exits 0. Only the first run's output shows the failure. `[verified: docs/pr-cost.md § "Write-time check failures"; pr_cost.py:1049-1058]` anchors: row11
13. Overlapping runs cannot damage a ledger or record a PR twice, because each write takes the ledger's lock and checks again under it for a captured row. `[verified: pr_cost.py:1036-1058; pr_cost_ledger.py _acquire_pr_cost_ledger_lock]` anchors: root
14. One scan of this repository on one account took 99 seconds. `[verified: time transcript-analysis.py cost --summary --this-repo]` anchors: root
15. The script is a process of its own, because three lighter choices fail. The PR 6 hook could start `pr-cost` with its output sent to a file, but without a lock, several sessions opened together would each run a scan as long as row 14's. An unattended mode inside `pr-cost` could not report a package that fails to import, and PR 7 adds a second command. `cron` and `launchd` have no session, so they lack the repository and account that rows 1 and 5 depend on. `[verified: rows 1, 5 and 14; transcript-analysis.py imports the package before any command runs, cli.py:8-105]` anchors: row14 — superseded by row28: the reasons the lighter choices fail
16. The time limit keeps a hung run from holding the lock forever, which would make every later run exit 0 without recording. `reconcile-project-plugins.sh` uses 600 seconds, and several accounts with two passes each could exceed that (row 14). No run has been timed near 3,600 seconds, so the value is a judgment. `[unverified]` anchors: row14 — superseded by row22: the time limit
17. The session's own account is always scanned first, so a failure in another account cannot stop its rows from being recorded. `[verified: scope.py:646-653]` anchors: row2
18. An inherited `GIT_DIR` that points at a repository whose worktrees do not hold the given directory makes `pr-cost` exit 1 before it writes. The script therefore does not clear the git variables. `[verified: scope.py:152-200]` anchors: row1 — superseded by row23: "The script therefore does not clear the git variables"
19. A commit that brings the branch to 400 or more changed lines is blocked until the engineer chooses to split or proceed. `[verified: _lib.sh:5479; require-diff-size-prompt.sh]` anchors: root
20. PR 3 ships as two PRs, Part A first and then Part B. `[engineer-verified: "Split, A first (Recommended)"]` anchors: row19
21. The config reader treats a `claude-config.toml` it cannot read as absent, with no message. It skips an invalid line with a warning. The legacy `.pr-cost-enabled` file or the default then decides, so the key can read as off or as on. `[verified: _config.py:248-278, 289-296]` anchors: row4
22. The script needs no time limit. Every git call, `gh` call and ledger-lock wait in a `pr-cost --record` run has its own, which leaves only local file reads unbounded. A limit on the whole run would need a value nobody has measured, and would leave `pr-cost`'s `git` and `gh` children running. `[verified: every subprocess.run call under transcript_analysis/ passes timeout; pr_cost_ledger.py _acquire_pr_cost_ledger_lock]` anchors: row14
23. The script clears four git variables, so the given directory alone decides which repository the lock and `pr-cost` use. `worktree-ensure.sh` clears the same four. `[verified: scope.py:117-202; worktree-ensure.sh:13]` anchors: row1 — superseded by row40: "the lock"
24. A lock descriptor passed to `pr-cost` keeps the lock until `pr-cost` ends, whether or not the script still runs. The `git` and `gh` processes that `pr-cost` starts do not keep it. `[verified: probe on macOS with fcntl.flock and Popen's pass_fds: held after the parent exited, free once the child exited while its own child still ran]` anchors: row13 — superseded by row37: the case of a script started with a standard stream closed — superseded by row40: the whole row, because the script takes no lock
25. A run that exits 0 can still print a line to act on. The ledger-upgrade notice and the new-machine-identity warning print once. Three others can repeat: a scope with no priced turn, a refused re-record, and an unusable line in `~/.claude/transcript-config-dirs`. `[verified: pr_cost.py:763-769, 1117-1123, 1153-1160; ledger_common.py:176-195; _config_dir.py declared_roots_matching]` anchors: row11 — superseded by row35: which lines print once and which can repeat
26. The opt-in lets the script, started from any opted-in account's session, send this account's branch names for that session's repository to its `origin` host. The send uses that session's `gh` sign-in. The key's prompt text and docs must say so, and must say that nothing starts the script yet. `[verified: docs/pr-cost.md § "`--record`'s capture"; gh_cli.py runs gh with the inherited environment]` anchors: row3 — superseded by row36: what the prompt text and docs must say
27. The session account's run file also holds other opted-in accounts' output for the same repository: PR numbers, machine ids and unattributed spend. A config warning or a traceback can add a path. Whether that is acceptable is an open decision. `[verified: pr_cost.py:576-583, 756-762, 1145, 1204-1210; _config.py:260-275]` anchors: row2 — superseded by row30: "Whether that is acceptable is an open decision"
28. The script is a process of its own, because three lighter choices fail. `[verified: rows 1, 5 and 14; transcript-analysis.py imports the package before any command runs, cli.py:8-105]` anchors: row14 — superseded by row33: the reason in the first bullet
    - The PR 6 hook starts `pr-cost` with its output sent to a file. The hook cannot wait for a scan as long as row 14's, so nothing would be left to record how the run ended.
    - An unattended mode inside `pr-cost`. It could not report a package that fails to import. PR 7 also adds a second command.
    - `cron` or `launchd`. Neither has a session, so both lack the repository and account that rows 1 and 5 depend on.
29. With `PR_COST_LEDGER_PATH` set and two or more accounts declared, `pr-cost --all-accounts` exits 2 before it reads anything, so every run fails. The script does not work around this, because one path for several accounts would mix their rows. `[verified: pr_cost.py:688-698]` anchors: row2 — superseded by row34: why the script does not work around it
30. The session account's run file may hold other opted-in accounts' output, which settles row 27's open decision. `[engineer-verified: "Accept it (Recommended)"]` anchors: row27
31. One run still covers every opted-in account, after the session was told that two environment variables already limit a run to one account. `[engineer-verified: "Still accept (Recommended)"]` anchors: row30
32. Run files keep the config warning text as printed, including a path or line from an account that is not opted in. `[engineer-verified: "Keep them"]` anchors: row27
33. The PR 6 hook could start `pr-cost` from a background shell that saves the output and the exit code. It fails for the reason Bash does: the lock and part A's opt-in check both need Python. `[verified: scripts/reconcile-project-plugins.sh:165-181 takes its lock through Python; _config.sh has no such opt-in check]` anchors: row14 — superseded by row40: the lock as a reason, which leaves the opt-in check
34. The script does not remove `PR_COST_LEDGER_PATH` from `pr-cost`'s environment. Each account's rows would then go to its default ledger, which is not where the user who set the variable asked for them. The run file holds `pr-cost`'s message, which says to unset it. `[verified: pr_cost.py:688-698; pr_cost_ledger.py:184-195]` anchors: row29
35. A run that exits 0 can still print a line to act on. This list holds the known ones and is not complete, so PR 5 builds its own from the code. `[verified: pr_cost.py:763-769, 1117-1123, 1146-1160; ledger_common.py:184-195; session_scan.py:402-411; _config.py:255-276; _config_dir.py:150-152]` anchors: row11
    - Printed once: the ledger upgrade, the new machine identity, and a row given to the newest of several PRs that share a head branch name.
    - Can repeat: a scope with no priced turn, a refused re-record, a `projects/` directory that cannot be listed, an unusable line in `~/.claude/transcript-config-dirs`, and a config line that is rejected for another key or names an unknown key. A misspelled `pr_cost_recording` is an unknown key.
36. The key's prompt text and docs must say these facts, because the opt-in now covers them. `[verified: rows 3, 26, 27 and 30]` anchors: row3
    - The key also allows runs with no one typing, and nothing starts the script yet.
    - A run started from any opted-in account's session sends this account's branch names for that session's repository to its `origin` host, with that session's `gh` sign-in.
    - The run's output is kept under the account that started it. It can include this account's PR numbers, machine id, unattributed spend and paths.
37. Row 24 needs the script to start with stdin, stdout and stderr open. A closed one lets the lock take its number, and starting `pr-cost` then replaces the lock in the child. Overlapping runs stay safe (row 13), so the script does not guard against it, and PR 6 starts the script with all three open. `[verified: probe on macOS: with stdin closed the lock was descriptor 0 and was free while the child ran]` anchors: row24 — superseded by row40: the whole row, because the script takes no lock
38. A rejected line counts as the key's when the key's name appears anywhere in it, because the reader's line parser rejects a line without naming its key. That covers a trailing comment, a quoted `"false"`, a missing `=` and two rows joined on one line. A bad line for another key that mentions this one also counts, which stops the run instead of guessing. `[verified: _config.py:183-205; config-keys.psv has no other key whose name contains this one]` anchors: row21
39. `CLAUDE_CONFIG_DIR` and `TRANSCRIPT_CONFIG_DIRS_FILE` together already limit a `pr-cost` run to one account. The docs rule that pair out for a real run. Such a run also does not refuse `PR_COST_LEDGER_PATH`, so one run per account would put several accounts' rows in one file. `[verified: scope.py:646-653; docs/transcript-analysis.md § "Testing against a synthetic corpus"; pr_cost.py:688]` anchors: row31
40. PR 3b ships no run lock, and PR 6 decides how to limit overlapping runs. `[engineer-verified: "Remove the lock (Recommended)"]` anchors: row13
41. The script takes no run lock, because a hung run would hold it. Nothing limits a run's local file reads (row 22), so a run can hang. Every later run for the same account and repository would then exit 0 and record nothing. Without a lock, overlapping runs repeat the scan of row 14 but damage no ledger (row 13). `[verified: rows 13, 14 and 22]` anchors: row22
42. `claude/.claude/scripts/migrate-legacy-config.sh` and `claude/.claude/scripts/tests/test_migrate_legacy_config.py` join this plan's Critical files. `[engineer-verified: "Yes, fix here (Recommended)"]` anchors: root
43. `docs/config-file.md` joins this plan's Critical files. `[engineer-verified: "Yes, fix it (Recommended)"]` anchors: root
44. Today the import looks only for a line that the reader accepts, so it overwrites one whose value has the wrong type. `pr_cost_recording = "off"` beside `.pr-cost-enabled` becomes `true`, and a later `--record` run sends that account's branch names to GitHub. This affects the 11 keys the import can write. The three enforcement-critical keys with a legacy file are safe, because the import never writes the value their file gives. `[verified: migrate-legacy-config.sh _migrate_process_key; _config.sh _config_read_key_from_file and _config_set; config-keys.psv]` anchors: row42

## Critical files

Two `code-writer` dispatches, part A first, because part B's docs describe the behavior part A adds. Each is verified with `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`.

**Part A**

- `claude/.claude/scripts/transcript_analysis/pr_cost.py`: the new order, the scan helper, the unusable opt-in, the exit-1 flag, and the docstring's account of a skipped account.
- `claude/.claude/scripts/_config.py`: the new check. It shares the reader's file loading, line parser and type rule. For a line that the parser rejects, it only looks for the key's name (row 38), so no second parser exists.
- `claude/.claude/scripts/tests/test_transcript_pr_cost_archive.py`: tests 1 to 3. Rename `test_an_account_another_check_skips_never_reaches_the_archive_skip_or_sets_the_exit_status` and change the exit code it expects for the git case, which it pins at 0 today. `test_every_other_run_refuses_before_any_gh_call_or_read` does not change.
- `claude/.claude/scripts/tests/test_config_py.py`: test 4.
- `code-file-size-exceptions.toml`: the new line counts of `pr_cost.py` and `test_migrate_legacy_config.py`.
- `docs/pr-cost.md`:
  - § "Refusals", the `--all-accounts` paragraphs:
    - `--record` does not read the transcripts of an account that is not opted in, or whose opt-in cannot be used.
    - What makes an opt-in unusable, and what clears it: restore read access to the file, or correct or delete the line by hand. `install.sh` and `config-set.sh` refuse to write such a file (`docs/config-file.md:238-246`).
    - What clears the skip over a ledger inside a git working tree: move that account's config directory out of the repository, or turn its key off. `PR_COST_LEDGER_PATH` does not clear it when several accounts are declared (row 29).
  - § "Write-time check failures", in both the paragraph on the count line and the list of what exit 1 means without it: the two skips that now exit 1.
  - § "Redacted cross-account export", the paragraph that calls the export's opt-in gate the same as `--all-accounts`: the export does not refuse an unusable opt-in, and `--record` does.
- `docs/transcript-analysis.md` § "pr-cost": the same two skips in the list of when a completed `--record` run exits 1.
- `CHANGELOG.md`:
  - One entry under "Changed" for the three behaviors, naming the new exit code.
  - One entry under "Fixed" for the import. It says that the kept line still does not decide the key, so that nobody reads `"off"` as now honored.
- `claude/.claude/scripts/migrate-legacy-config.sh`: the skip and its warning. The existing could-not-write warning stays for a file that the import cannot write.
- `claude/.claude/scripts/tests/test_migrate_legacy_config.py`: the import test in § "Verification".
- `docs/config-file.md` § "Resolution precedence". It must say that a line whose value has the wrong type does not decide its key, that the legacy file or the default does until the line is corrected, and that the import does not rewrite the line. Two passages contradict this today, and both change:
  - the step that reads the legacy file only when the key is "entirely absent" from the file (`:102-104`);
  - the paragraph that says "once a key has any row", that row is authoritative (`:108-111`).

**Part B**

- `claude/.claude/scripts/record-cost-ledgers.py` (new).
- `claude/.claude/scripts/tests/test_record_cost_ledgers.py` (new): tests 5 to 11.
- `claude/.claude/scripts/_named_tests.py`: `ADDED_TESTS` maps these files to the new test file:
  - `pr_cost.py` and `scope.py`, where the flags are registered, so that a changed flag selects test 7;
  - `_config.py`, `_config_dir.py` and `config-keys.psv`, which the tests copy.
- `docs/scripts.md`: the script's entry. It covers:
  - the argument and the exit codes;
  - the run files, how to read one, and that one can hold other accounts' output, config paths and config lines, so it is not to be published;
  - the setup in which every run fails (row 29);
  - that no hook or other trigger may start the script until the two conditions that § "Out of scope" sets for PR 6 hold.
- `docs/pr-cost.md` § "Data": the paragraph on `pr_cost_recording` states row 36's facts. It also says that names of branches never pushed are sent, and points to the list of other projects' names the repository scope can include.
- `claude/.claude/hooks/config-keys.psv`: row 36's facts in the `pr_cost_recording` row's prompt text.
- `CHANGELOG.md`: one entry under "Added". It says that an existing opt-in now covers row 36's facts, and that nothing starts the script yet.

**Reuse:**

- `_config.config_enabled`, part A's new check and `_config_dir.config_dir`, for the opt-in check.
- `archived_sessions.REFUSALS` and `session_scan.classify_transcript_archives`, called with one root. It keeps each account's result, so the scan does not list the archive again.
- `spy_on_parsed_reads`, `_two_declared_roots`, `_opt_in_pr_cost` and `write_live_session`, for the part A tests.
- The copied script tree with a stand-in `transcript-analysis.py` in `test_pr_cost_section.py`, as the pattern for the part B tests.
- `_clean_env` and `_init_repo` from `tests/conftest.py`, for the part B tests.

If either part's finished diff would reach 400 changed lines, stop and ask the engineer (row 19). Part B could reach 410.

Projected diff: about 585 changed lines, about 250 for part A and about 335 for part B.

## Verification

Commands, from `CLAUDE.md` § "Commands":

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/
```

No test calls the real `gh` or writes a real ledger.

**Part A tests**

1. Under `--record --all-accounts` in the repository scope, an account that is not opted in has a live session and an archive. The test records every directory that `os.listdir` and `Path.iterdir` list and every file the run parses. Neither record names that account's `projects/` or archive, and both name the opted-in account's. The run prints the skip line, records the opted-in account's row and exits 0.
2. Under `--record --all-accounts`, each of these accounts is skipped: an opted-in one whose ledger is inside a git working tree, and one whose opt-in is unusable, once beside the legacy `.pr-cost-enabled` file and once without it.
   - The skipped account's `projects/` is neither listed nor parsed.
   - Stderr names the account and the reason, and the summary does not count the account as "not opted in".
   - The other account's row is recorded, and the run exits 1.
3. A single-account `--record` run parses no transcript and exits 1 when the account is not opted in, and when its opt-in is unusable, with and without the legacy file. The unusable cases print a different line from the "not opted in" one.
4. The new `_config.py` check, called directly:
   - It reports a dangling `claude-config.toml` link and a directory in the file's place.
   - It reports a quoted `"false"`, `false` with a trailing comment, a line with no `=`, and a value of the wrong type. It still reports the quoted `"false"` when a valid `true` line precedes it.
   - It reports nothing for an absent file, a valid line, a comment that names the key, or a rejected line that does not contain the key's name.

**Part A import test.** For each of the 11 keys in row 44, `claude-config.toml` gives the key a value of the wrong type, and the key's legacy file exists. `migrate-legacy-config.sh` exits 0 and leaves that line as the key's only one. Its stderr names the key and says that the value has the wrong type. It does not offer the legacy file for deletion.

**How the part B tests run the script.** Each runs a copy of the script, `_config.py`, `_config_dir.py` and `config-keys.psv` in a temporary tree, where a stub stands in for `transcript-analysis.py`. That tree has no `transcript_analysis` package, so every test fails if the script imports it.

- The stub is a Python program that writes to both streams without flushing. The tests remove `PYTHONUNBUFFERED`, so the output keeps its order only if the script starts the stub unbuffered.
- The stub records the arguments, directory and environment it received, and the tests read those, not a constant from the script.
- `HOME` and `CLAUDE_CONFIG_DIR` point under the test's temporary directory.

**Part B tests**

5. The session's account is not opted in and another declared account is. The script exits 0, starts nothing and creates no directory.
6. The opt-in cannot be determined: the schema file is missing, the opt-in is unusable with and without the legacy file, or `CLAUDE_CONFIG_DIR` is relative. In each case the script exits 1, prints its own line on stderr with no traceback, and starts nothing.
7. The stub warns on stderr and exits 0. The script is started from an unrelated directory, with all four git variables of row 23 pointing at another repository.
   - The script exits 0. The run file stays and holds the first line, the warning and a last line with exit code 0.
   - The first line's directory and common git directory are those of the script's argument.
   - The stub ran once, in the given directory, without any of the four variables.
   - Its arguments parse with `cli.build_parser()` as `pr-cost` with `record`, `all_accounts` and `this_repo` set.
8. The stub writes to both streams, leaves its last line unfinished and exits 2. In a second case it ends itself with a signal.
   - The run file's first and last lines parse as JSON, and the output between them is in order.
   - The last line holds 2, or the negative signal number.
   - The script exits 1.
9. Two failing runs under a umask of 0, with the config directory inside a git repository. The test deletes the `.gitignore` between the runs.
   - Two run files remain.
   - The modes are 0700 and 0600.
   - After the second run, `git status --porcelain --untracked-files=all` in that repository lists no file under `ledger-runs/`. That mode names each untracked file, and the default one can show only the parent directory.
10. Runs from a subdirectory of a repository's main checkout and from a linked worktree of it leave run files whose names start with the same key. A run for a second repository leaves one whose name starts with a different key.
11. The script exits 1 with its own line on stderr and starts nothing for each of these: a directory in no repository, a directory that does not exist, and a file where `ledger-runs/` belongs.

**Prove each test can fail:**

- Tests 1 to 3 must fail on the unchanged `pr_cost.py`. Test 1 must also fail when only the archive check stays ahead of the loop.
- Tests 2, 3 and 6 fail when the new check runs only while the key reads as on, and when it runs only while the key reads as off.
- The import test must fail on the unchanged `migrate-legacy-config.sh`.
- Test 5 fails when the script asks whether any account is opted in instead of the session's own.
- Test 7 fails when the script's own git call keeps the git variables, or uses the directory the script was started from.
- Test 8 fails when the stub starts buffered, and when the last line is written without a newline before it.
- Test 9 fails when the script does not write the `.gitignore`, and when it writes it only on creating the directory.
- Test 10 fails when the key comes from the directory, and when it is the same for every repository.

**By hand, with a throwaway account.** This is the only check that starts the real `pr-cost`. Start the script through a link to it in another temporary directory, with this environment, so that no real transcript or ledger is touched:

- `CLAUDE_CONFIG_DIR` is a new temporary directory that is opted in and holds an empty `projects/`.
- `TRANSCRIPT_CONFIG_DIRS_FILE` is a path that does not exist.
- `PR_COST_LEDGER_PATH` is unset.

The calls to `gh` are real and read-only.

- For this repository, the script exits 0 and the run file ends with exit code 0.
- For a new local repository with no `origin`, it exits 1 and the run file holds `pr-cost`'s own message.

## Out of scope

**What this plan leaves for PR 5, the failure notice:**

- Showing failed runs, and deciding when to delete a run file. Nothing deletes one until then. No trigger exists before PR 6, so they do not pile up.
- Showing a failure that left no run file: an unusable opt-in, a failed git call, or an error in step 3 or 4. Today it reaches only stderr and the exit code. PR 5 decides where that stderr is kept, including when the config directory itself cannot be resolved, and shows it. PR 6's hook sends it there.
- Showing only a run's status and its run file's path, never the file's text, which can include other accounts' output (rows 30 and 32). This limit is from the session's option description for row 30, not the engineer's words.
- Deciding which successful runs to show, because one can print a line to act on (row 35).
- Noticing that runs have stopped. The age of a repository's newest run file tells, with one limit: a run leaves its file only under the account that started it, so one account's newest file can look old while another account's runs still record it.
- Noticing a run that was stopped, or one that never ends, since the script sets no time limit (row 22). Its run file has no last line, and neither has the file of a run that is still going. PR 5 sets the age after which such a file counts as unfinished.
- A rule for a run that can never succeed, so that the notice does not repeat without end:
  - a repository with no `origin`, or on a host `gh` cannot reach;
  - a declared account whose opt-in is unusable, which makes every other account's runs exit 1 too;
  - an account whose ledger is inside a git working tree;
  - `PR_COST_LEDGER_PATH` with several accounts (row 29).
- Treating run-file text as data. A directory's author chooses the path in the first line.

**What it leaves for PR 6, the hook:**

- **First, the crafted-directory risk.** PR 6's plan confirms it or rules it out. A reviewer raised it and could not confirm it.
- **Before its trigger lands, two conditions hold for an unattended run.** Today the directory's git data decides both (`scope.py:117-202`).
  - It reads only worktrees of the given directory's own repository.
  - It sends nothing to an `origin` host that has no stored `gh` sign-in. A token in the environment does not count as one. `period-cost` already has such a check (`period_cost.py:793-803`). The run file's first line then also records that host, and no more of the URL, which can hold a credential.
- Which directories may start a run. It starts none in a directory outside any repository, or in one the user has not trusted, as `bootstrap-project-plugins.sh` does.
- Sending the script's stderr to the place PR 5 decides.
- An interpreter for the script that the repository's `.python-version` cannot change, as in `reconcile-project-plugins.sh`.
- How often a run may start, which is a question for the engineer. Each run repeats the full scan (row 14).
- How to limit runs that overlap on one repository, from one account or from two (row 40). The limit must not let a hung run make later runs exit 0 with no record (row 41).
- The scheduled-caller passages in `docs/pr-cost.md`, and the sentences that say nothing starts the script yet (row 36).

**What it leaves for PRs 7 and 8:** part A's new check for the opt-in each one automates. PR 7 applies it to `cost_ledger_recording`, and PR 8 to `routing-guard --capture`, which reads `pr_cost_recording` (`routing_guard.py:549`).

**Not changed:**

- How `pr-cost-export`, `routing-study` and `routing-guard compute` read an unusable `pr_cost_recording` (`pr_cost_export.py:178`, `routing_guard.py:549`). The legacy file or the default still decides there. Only a person starts these commands, and no PR in this series automates them.
- `install.sh`'s opt-in prompt. Beside an old `.pr-cost-enabled` file, it can show and keep as enabled a `pr_cost_recording` whose line `--record` refuses, which is accepted because the import's warning names the key and the cause just before the prompt, and the refused run exits 1.
- Other copies of the rule that the legacy file counts only when the key has no line, in `docs/hooks.md`, `_config.sh`, `_config.py`, `config-set.sh`, `advance-past-commit-stall.sh` and `install.sh`. This plan does not change how any reader resolves a key, so they are no less exact than before, and `docs/config-file.md` holds the full rule.
- A session started in a subdirectory of the main checkout. `--this-repo` does not read it, and `docs/pr-cost.md` § "Capture scope, rounds absence and earliest activity" says so.
- `pr-cost`'s exit codes, beyond the two skips in part A. PR 5 can read the reason from the kept output.
