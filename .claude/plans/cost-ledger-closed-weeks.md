# Record only closed weeks in the weekly cost ledger

## Context

The goal of this PR is that `cost-ledger --record` records weeks that have closed, so that a later unattended run can write the weekly cost ledger without freezing a partial week.

Ask: "Please do what that other session said" (carried from a handoff); "There shouldn't be anything with this repo that require a periodic manual action. Thats a defect" (carried from a handoff); "Yes, same hook (Recommended)" (carried from a handoff); "We can't have any silent failures and also we should be able to fix issues that cause these failures here." (carried from a handoff); "I never run this command by hand. If it’s supposed to be run on a regular cadence it needs to be automated" (carried from a handoff)

Today `cost-ledger --record` writes only the current ISO week, which is still partial unless a person runs it at the very end of the week. A second record of the same week is refused without `--force`. Nothing labels a row that holds only part of a week. Transcripts are deleted after `cleanupPeriodDays`, so a week that is never recorded is lost. This is the fourth step of the series in `.claude/plans/automate-cost-ledger.md`, whose order rule says the weekly ledger does not join the automatic runner before this PR. The intended outcome: one `--record` run with no arguments about the week writes every closed week that can still be recorded whole, and says which weeks it could not.

PRs 1, 2a, 2b and 3 of that series have merged. This plan is for PR 4. PRs 5 to 8 are still to merge after it.

Series:

1. `cost-ledger-closed-weeks`: `cost-ledger` records weeks that have closed
2. `pr-cost-failure-notice`: a notice when an unattended run fails
3. `pr-cost-session-start-hook`: the session-start hook that starts the runner
4. `cost-ledger-runner`: the weekly ledger joins the runner and the hook
5. `routing-guard-auto-capture`: `routing-guard --capture` runs automatically

## Approach

`cost-ledger --record` writes one row for each closed ISO week (UTC) that has no row yet, and only when it could read and price all of that week (row 31). Otherwise it writes no row for the week, says what is missing and exits 1, so PR 5's failure notice can pick it up. Once the cause is fixed, the next run adds the row. It never writes the current week. It does not catch every loss, and "Out of scope" lists the ones it misses (rows 35 and 36).

Two choices are this plan's defaults, not decisions the engineer was asked to make:

- The run never writes the current week (row 2).
- It refuses a `cleanupPeriodDays` below 14. A setting from 8 to 13 still leaves one closed week whole on some days, and the refusal gives that week up.

**Which weeks a run records.** A target week is a closed week with no row for this machine, whose Monday is fewer than W days before today's UTC date. W is the smaller of 30 and the lowest `cleanupPeriodDays` among the scanned accounts. By that setting, nothing dated in such a week has reached the deletion age yet, even if cleanup runs during the scan (rows 3, 5 and 19). A recent raise of the setting is the exception.

- At the default of 30, the window holds four closed weeks on a Monday or Tuesday and three on other days. A week stays recordable for about three weeks after it closes, which is the time there is to fix a cause.
- W never goes above 30, because raising the setting does not bring back transcripts deleted under the old value.
- A raise from below 30 widens the window at once. A week whose Monday was already past the old value may have lost transcripts, and the run records what is left as if it were whole. That can include a week an earlier run reported lost.
- The run refuses a setting below 14 before any scan, because below 14 there are days when no closed week is still whole. The refusal:
  - names the setting and the account's `account-N` number;
  - gives the ways out: raise the value, scan fewer accounts, or turn the opt-in off;
  - says that weeks closed before a raise can be recorded short.
- The setting comes from `settings.json` in each scanned account's config directory (row 6). A missing file or key means 30. An unreadable file or unusable value stops the run with nothing written, because 30 is the widest window and so not a safe guess.

**What keeps a week from getting a row.**

- A transcript, a project directory or a scanned account's whole `projects/` directory that the scans could not read. It has no known week, so the run writes nothing at all (rows 16 and 33).
- Something missing in that week: tokens on a model with no price (row 34), turns with malformed usage, an existing but unreadable transcript of a reviewer that the reviewer scan scores, or a subagent sidecar that cannot be used (row 37). The other target weeks still get their rows. A bad sidecar has no known date, so it keeps back every target week in which its session was active.
- No priced turns and nothing missing. That is a quiet week, not an error. A week with only unpriced tokens or malformed usage is not quiet, although the dollar result leaves it out.

A reviewer transcript that is not there keeps nothing back, because there is nothing to repair. The run prints how many there were, with their week.

**The run, in order.**

1. It reads the ledger. Without `--force`, when every closed week in the window has a row, it stops before reading any transcript and exits 0, so a repeated unattended run is not an error (row 7).
2. One cost scan covers all weeks. The run ends here if that scan left anything unread.
3. Each target week still to be written gets one denial scan and one reviewer scan. The denial function takes the week's limits (row 8). The reviewer function is given only the sessions active in that week, without their records from after the week's end, so its cell does not depend on the run date (row 26).
4. Under the ledger lock, it reads the ledger again, drops any week that a racing run added, and writes all rows at once.

All the scans share one gap counter, and the run checks it again before step 4.

**Exit status.**

- Exit 1 when a week was kept from getting a row by something missing, or when a week was lost (row 27). A lost week is too old, is not quiet, and is newer than this machine's newest row was before the run. Any older one is not an error, because the archive keeps such weeks for good and would fail every later run (row 18).
- The lost-week rule has three limits, and the docs give them all:
  - A week whose transcripts are all deleted looks quiet, so it is not reported. Exit 0 is not proof that no week was lost.
  - A week kept back until it is too old is not reported as lost once a later week has a row, or while this machine has no row. The failures that kept it back gave the last day to fix their cause.
  - A lost week fails every run until a later week gets a row.
- Exit 1 with nothing written when the retention setting is refused, when no turns are found in scope at all, or when the newest activity is in a week later than this machine's clock says it is (row 17).
- Exit 0 otherwise. A run without `--force` then says that the current week is recorded after it closes. One that stopped at step 1 also says that every closed week in the window has a row.
- The opt-in, git-tracked path, machine identity, malformed ledger and lock refusals stay as they are.

The exit-1 messages:

- Each names the week when there is one, says what is missing and points to the doc that gives the repair.
- For a week that was kept back, the message gives the last UTC day on which the week can be recorded.
- When unread input stopped the whole run, the message gives the oldest target week and its last day. Step 1 already knows both.
- For unpriced tokens, the message names the model IDs.
- No message prints an account's path.

**Notes and reviewer counts.**

- `--note` is removed (row 11), and argparse then refuses it with exit 2.
- The recorder leaves the note cell of a new row empty.
- The note checks stay in the parser, because notes already in the ledger stay valid and a person can still type one into the file.
- The reviewer share and coverage lines stay on stderr, name their week and keep no week from being written (rows 14 and 32).
- The procedure in `docs/cost-ledger.md` for copying those lines by hand goes.

**Counting unread transcripts at one account.** Whenever a gap counter is passed, `_resolve_project_scope` will send a single-account scan to the iterator that multi-account scans use. Today it refuses a counter for that scan, which is the default case (row 9). One side effect: `cost-ledger --record` with a `--projects` pattern that spans directory levels now exits 2 at one account, as it already does at several.

**Counts per week.** `compute_cost_trend_data` returns, for each week, unpriced turns, unpriced tokens by model and turns with malformed usage, instead of two totals (rows 10 and 30). A week with no priced turns stays absent from its dollar result. `cost-trend` sums the unpriced counts and prints what it prints today.

**Re-recording.** `--force` takes the week to record (row 22).

- `--record --force WEEK` computes that one week and replaces its row in place, or adds the row when this machine has none. It looks at no other week.
- It records the week even when something is missing, and prints what. That is the way out of a cause nobody can fix, such as malformed usage (row 32). It exits 0, because naming the week accepts the gap.
- It prints the old row as its ledger line before replacing it, so a redo that comes out smaller can be undone by hand. It keeps the old row's note (row 23). Both come from the read under the lock, so a note typed during the scan survives.
- It refuses a week that is open, outside the window, malformed or without priced turns, and leaves the existing row as it was. It also refuses to run without `--record`. Each of these exits 1, as `pr-cost --force` without `--pr` does.

The docs and changelog tell a user who upgrades which rows to redo with `--force WEEK`, one week per run: each row recorded before the upgrade that is still inside the window, and the row for the week of the upgrade, once that week closes. Such a row may hold only part of its week. Nothing in the row shows that, and the row blocks the whole-week one.

**Alternatives set aside.**

- *Writing a short row and marking it.* The engineer chose whole weeks only (row 31).
- *Judging which weeks an unread file can touch by its file time.* The gap counter keeps no paths, so this needs a change to an iterator that other commands share.
- *Requiring a live transcript older than the week as proof that cleanup had not reached it.* A new or quiet account would never get a row (row 21).
- *A command that edits notes.* The engineer chose removal (row 11), and a person can edit the text file.
- *A fixed 30-day window.* It would record weeks already partly deleted wherever the setting is lower.
- *Bare `--force` over every target week.* It rewrites up to four rows to fix one.
- *No `--force`, with the row deleted by hand first.* It adds a manual edit of a file that has no backup.
- *One scan per function for all weeks.* It means restructuring two functions that other commands share, to save time only on catch-up runs.

**Assumption ledger**

Root: an unattended `cost-ledger --record` must leave one whole-week row for every week it can before the transcripts are deleted, and must show every shortfall, with nobody acting each week.

Givens:

- Claude Code deletes old transcripts on its own schedule. The vendor imposes it.

Rows:

1. Today `--record` computes only the current ISO week, and it refuses an existing (week, machine) row without `--force`. `[verified: cost_ledger.py _cost_ledger_report, _upsert_cost_ledger_row]` anchors: root
2. The current week is never written, because no column marks a row as partial and a later plain run would leave it that way. `[verified: docs/cost-ledger.md § "Schema"; .claude/plans/automate-cost-ledger.md rows 5 and 7]` anchors: root, row1
3. `cleanupPeriodDays` defaults to 30, has a minimum of 1, and covers session files and their `subagents/` files. `[verified: vendor settings and directory pages as quoted in .claude/plans/token-cost-per-pr-study.md; the setting's description in installed Claude Code 2.1.358]` anchors: root
4. Deletion goes by a file's last modification, so a session active in a week outlives that week's Monday by at least the setting. The vendor text says only "older than this period". `docs/case-studies/handoff-hard-block-position.md` saw older sessions kept while still being written, but also saw one machine lose transcripts early. If deletion goes by creation time, a row can miss sessions that began before its week. `[unverified]` anchors: row3 — superseded by row19: the doubt between modification and creation time
5. The target rule follows from rows 3 and 4. A file last written on or after Monday M is under (D + 1 − M) days old throughout UTC day D, so it is kept while D − M is below the setting. It inherits row 4's doubt, so the docs say the window judges a week by age and does not prove it whole. `[unverified]` anchors: row3, row4 — superseded by row20: row 4's doubt as the reason the window is not proof
6. Only each account's own `settings.json` is read. Project, managed and command-line overrides are not. The ledger sweep already reads the setting this way, and its limit is a recorded accepted risk. Lighter options fail: a constant ignores a lower setting, and a flag needs a person to keep it in step. `[verified: claude/.claude/hooks/_lib.sh _ledger_sweep_window_days; docs/transcript-analysis-reviewers.md § "author-outcome"]` anchors: row5 — superseded by row20: that the recorded accepted risk covers this use
7. An existing row must not be an error, because the runner returns 1 whenever its command exits non-zero. `[verified: claude/.claude/scripts/record-cost-ledgers.py]` anchors: root, row1
8. The denial and reviewer functions already take start and end times, and the cost function already buckets by week. No new scan code is needed. `[verified: review_trace.py compute_deny_summary_data; reviewer_yield.py compute_reviewer_yield_data; cost.py compute_cost_trend_data]` anchors: root — superseded by row26: that the reviewer function's end time covers all it counts
9. `_resolve_project_scope` raises when a gap counter is passed for a single-account glob scan, and `period-cost` already uses the multi-account iterator with one account for its counter. Two lighter options fail. `_scan_root_transcripts` misses an unreadable project directory and adds a pass. Counting inside today's single-account iterator cannot tell an empty session from an unreadable one. `[verified: scope.py _resolve_project_scope; session_scan.py _iter_glob_scoped_sessions, _scan_root_transcripts; period_cost.py _period_cost_report]` anchors: root
10. `compute_cost_trend_data` returns unpriced counts for the whole corpus, and `cost-ledger` discards them. Old unpriced turns would mark every new row. `[verified: cost.py compute_cost_trend_data; cost_ledger.py _cost_ledger_report]` anchors: root
11. `--note` is removed, and notes already recorded stay, which the question stated for every option. `[engineer-verified: "Remove --note (Recommended)"]` anchors: root
12. The recorder itself fills the note cell with counts of what it could not read or price, and a person can still type a note into the file. This is the session's description of the option in row 11, not the engineer's words. `[unverified]` anchors: row11 — superseded by row31: the counts in the note cell
13. A count in the note makes the run exit 1, because the row is short and can be fixed only while its week is inside the window. `pr-cost` exits 1 after it records a row with a failed cell. `pr-cost` does not do so for unpriced turns, and this plan does not change that. `[verified: pr_cost.py]` anchors: root, row12 — superseded by row31: writing a short row with a count in its note
14. The reviewer coverage counts do not cause exit 1, because a dispatch that never ran produces them too. They still replace the hand-copied counts. `[verified: docs/cost-ledger.md § "Schema"]` anchors: row11, row12 — superseded by row32: that they replace the hand-copied counts
15. `--force` takes the week to re-record. Every possible meaning changes today's contract, which the series plan reserves for the engineer, so this is returned as an open decision. `pr-cost --force` requires `--pr N` in the same way. `[unverified]` anchors: row1, row2 — superseded by row22: that this is an open decision
16. An unlistable account directory stops the run with nothing written. A row without a whole account would then need `--force`, while an unwritten week is retried by the next run. `period-cost` refuses for the same cause. `[verified: period_cost.py _period_cost_report]` anchors: row7, row9
17. The clock check refuses only activity in a week later than the clock's. Today's check refuses whenever the newest activity is not in the current week, but a quiet current week is ordinary once closed weeks are the target. A clock set ahead is no longer caught. `[verified: cost_ledger.py _cost_ledger_report]` anchors: row2
18. The archive is never pruned and can hold weeks older than any live transcript, so weeks that are too old never stop appearing. `[verified: docs/transcript-analysis.md § "Archived transcripts"]` anchors: row5
19. Cleanup goes by last modification and covers the whole account. In one account, a command-line session file created over 31 days ago but written since was still there after a recent cleanup. No session file unwritten for over 31 days was, in any project. The vendor's Desktop setting also names modification time. `[verified: file times under one account's projects/, listed this session with Claude Code 2.1.358 installed; vendor settings-reference, desktopSessionCleanupPeriodDays, as quoted in this session's web-fetch report]` anchors: row3
20. A session takes the period from the highest settings level that sets it. With row 19, that means one session under a shorter managed, project, local or `--settings` value deletes the whole account's transcripts early. This is inferred, not reproduced. The accepted risk row 6 cites is only about a project value above the account's, and the ledger sweep never goes below 30 days. `[verified: vendor settings page, precedence order, as quoted in this session's web-fetch report; docs/transcript-analysis-reviewers.md § "author-outcome"; claude/.claude/hooks/_lib.sh _ledger_sweep_window_days]` anchors: row6, row19
21. Each row counts the scanned accounts with no live session file last written before its Monday. Cleanup takes the oldest files first, so such a file shows that it had not reached the week. The failure has been seen: one machine lost transcripts early, cause unknown. A session that Claude Desktop keeps past the period can hide a gap. Two lighter options fail. Reading the other settings levels misses a `--settings` value and the files of removed project directories. Stating the limit only in the docs leaves a permanent short row unmarked. `period-cost` prints a similar COVERAGE WARNING. `[verified: docs/case-studies/handoff-hard-block-position.md; docs/transcript-analysis-cost-over-time.md; vendor claude-directory page, as quoted in this session's web-fetch report]` anchors: root, row12, row19, row20 — superseded by row31: the count on each row, and that a limit stated only in the docs is not enough
22. `--force` takes the week to re-record. `[engineer-verified: "--force WEEK (Recommended)"]` anchors: root, row1
23. The named week must be closed and inside the window, and a hand-typed note survives the redo. This is the session's description of the option in row 22, not the engineer's words. `[unverified]` anchors: row5, row22
24. The recorder's count of accounts with no transcript older than the week stays in this plan's scope. `[engineer-verified: "Keep the count (Recommended)"]` anchors: root — superseded by row31: keeping the count
25. This plan goes ahead at its `Projected diff:` without a split. `[engineer-verified: "Proceed anyway"]` anchors: root
26. Dropped form of the per-week reviewer scan (/plan-review round 1): passing the week's limits to the reviewer function and nothing more. Its end limit covers only dispatches, so an edit made after the week still counts and the cell changes with the run date. Dropping the later records first leaves that shared function alone. `[verified: reviewer_yield.py compute_reviewer_yield_data, _index_session_edits; test_transcript_reviewer_yield.py]` anchors: row8
27. Dropped form of the exit-status rule (/plan-review round 1): exit 0 for every week with no turns and every week that is too old. That hides a week whose sessions were all unread, and a week lost since the last recording. Today's command exits 1 when its week has no priced turns. `[verified: cost_ledger.py _cost_ledger_report; session_scan.py _iter_project_dir_sessions]` anchors: root, row18
28. Dropped form of the red run (/plan-review round 1): running every case against the merge base. The old recorder refuses a fixture that holds only closed weeks with one message, whatever the test asserts. `[verified: cost_ledger.py _cost_ledger_report]` anchors: row1
29. A declared account whose directory fails its check never becomes a scanned account, and an unreadable declared-roots file yields no accounts. So row 16's check sees neither, and the row would be short with no mark. `[verified: _config_dir.py declared_roots_matching; scope.py resolve_scan_roots]` anchors: row16
30. The scans already meet three more losses: a turn with malformed usage, an unreadable reviewer transcript and an unusable reviewer sidecar. `cost-ledger` drops all three without a mark, while `period-cost` reports the first and `reviewer-yield` the other two. `[verified: cost.py compute_cost_trend_data; period_cost.py; reviewer_yield.py compute_reviewer_yield_data, cmd_reviewer_yield]` anchors: root, row13 — superseded by row37: that an absent reviewer transcript is a loss, and that the sidecar count is only about reviewers
31. No row is written for a week until the week is complete, and the count of accounts with no transcript older than the week is dropped. `[engineer-verified: "Whole weeks only (Recommended)"]` anchors: root
32. The session, not the engineer, described the design in row 31 and its costs. Failures ignored for about three weeks lose the week. One unreadable file holds up every unrecorded week. `--force WEEK` can still record despite a problem nobody can fix. A week whose transcripts were deleted early looks like an ordinary low week. An account that keeps transcripts for under 14 days cannot record. The reviewer coverage counts stay in the run's output and block nothing. `[unverified]` anchors: row22, row31
33. An unread transcript has no known week, because the gap counter keeps only a level tag, with no path or date. `routing-guard --capture` already refuses on any scan gap. `[verified: session_scan.py _SCAN_GAP_ROOT, _iter_project_dir_sessions; routing_guard.py]` anchors: row9, row31
34. Only tokens on an unpriced model mean missing spend. The harness also writes zero-token records under a model ID with no price, and counting turns would block weeks that are whole. `[verified: pricing.py _SYNTHETIC_MODEL_ID, _usage_bearing_records; cost.py compute_cost_trend_data]` anchors: row10, row31
35. Holding a week back for a skipped declared account or an unreadable declared-roots file is left to the `cost-ledger-runner` PR, so this PR can write a week without such an account. `[engineer-verified: "Leave to runner PR"]` anchors: row29, row31
36. A damaged line inside a readable transcript, and an unreadable subagent file other than a reviewer transcript, do not hold a week back, and the docs say so. `[engineer-verified: "Accept and document (Recommended)"]` anchors: row31
37. Dropped form of the reviewer-file check (/plan-review round 2): keeping a week back for every reviewer transcript that failed to read. That count includes an absent file, and nothing can repair such a week. A reviewer saw a forked session that held its parent's dispatch record and sidecar without the transcript. For main transcripts an absent file is already not a gap. The sidecar count covers every agent type, for the whole session. `[verified: corpus.py _index_subagent_dispatches; reviewer_yield.py _scan_reviewer_transcript, compute_reviewer_yield_data; session_scan.py _failed_transcript_read_is_gap; live transcripts, where such sidecars exist]` anchors: row30, row31
38. `claude/.claude/scripts/transcript_analysis/session_scan.py` joins this plan's Critical files. `[engineer-verified: "Fix both and add (Recommended)"]` anchors: root
39. `claude/.claude/scripts/tests/test_transcript_scope.py` joins this plan's Critical files. `[engineer-verified: "Fix both and add (Recommended)"]` anchors: root
40. `claude/.claude/scripts/tests/test_transcript_session_scan.py` joins this plan's Critical files. `[engineer-verified: "Fix it and add (Recommended)"]` anchors: root

## Critical files

One `code-writer` dispatch covers every file, because the command, its shared helpers, the tests and the docs all depend on the same rules. Its verification command is the first one under Verification.

Code, under `claude/.claude/scripts/transcript_analysis/`:

- `cost_ledger.py`:
  - It gets the target weeks, the retention setting, what keeps a week from getting a row, the records given to the reviewer scan, re-recording, exit status, flags and help text.
  - Its module docstring stops naming `.claude/plans/cost-trend-ledger.md` as the source of its error-path contracts.
  - The docstrings that describe `--note` or the current week are corrected.
  - The file has 739 lines and by estimate stays under the 1,000-line limit. If it would cross, the target-week and retention-setting helpers go to a new `cost_ledger_closed_weeks.py`, a name the new test file already fits. That module then also needs its own section in `docs/transcript-analysis-architecture.md` and an entry in `PRODUCTION_MODULES` in `test_transcript_package_module_prefixes.py`.
- `cost.py`: the per-week counts, the docstring and comment that say a turn with malformed usage is uncounted, and the sum in `_cost_trend_report`. Its ceiling in `code-file-size-exceptions.toml` is exact.
- `reviewer_yield.py`:
  - It gets a second count, of the failed reviewer reads whose file still exists. The count checks the path the read opened, so an unreadable archived copy counts.
  - The existing count and what `reviewer-yield` prints stay as they are.
  - The docstring of `_scan_reviewer_transcripts` loses its passage about `cost-ledger --record` scanning the full corpus, which is no longer true. The file has 997 lines, so that cut also makes room for the count.
- `scope.py`: a gap counter on the single-account glob branch, with the one-level pattern check applied whenever a counter is passed.
- `session_scan.py`: the docstring of `_iter_glob_scoped_sessions`.
- `author_outcome.py`: a comment that names `review-ledger.sh clear-stale` as the only production reader of `cleanupPeriodDays` is no longer true.

Shell:

- `claude/.claude/hooks/_lib.sh`: the same comment above `_LEDGER_SWEEP_FLOOR_DAYS`. No code changes.

Tests, under `claude/.claude/scripts/tests/`:

- `test_transcript_cost_ledger_closed_weeks.py` (new): target weeks, the retention setting, what keeps a week from getting a row, exit statuses, re-recording, and the new racing and reviewer cases.
- `test_transcript_cost_ledger.py`. At 974 lines the file has no room for the new tests. Its changes are:
  - the record tests need a later "today";
  - the idempotence, degenerate-corpus, racing, CLI and population-line tests need new expectations;
  - the docstring that says a week can be recorded only while it is current is corrected;
  - the test that no population line prints must use the same match as a test that finds one, because the line now names its week.
- `test_transcript_cost_ledger_record_gates.py`: the later "today". The four `--note` refusal tests go, and the parser keeps its own tests for the same content.
- `test_transcript_ledger_common.py`: the later "today" in its record calls. A test that records twice also checks that the second run wrote a row.
- `test_transcript_scope_project_scope.py`: `TestScanGapCounter` pins the refusal that goes, so it pins the count instead.
- `test_transcript_scope.py`: the docstring of `TestSingleLevelProjectsGlob`.
- `test_transcript_session_scan.py`: the docstring of `TestGlobScopedSessionsSelection`.
- `test_transcript_cost.py`: the counts land on their own week. Its ceiling is exact.
- `conftest.py`: `_cost_ledger_args` loses `note` and takes a week for `force`. The shared "today" for record tests is defined once here. Its ceiling is exact.
- `test_transcript_package_module_prefixes.py`: the new test file in `TEST_FILES`.

Configuration:

- `code-file-size-exceptions.toml`: the ceilings of `cost.py`, `conftest.py` and `test_transcript_cost.py`, where their line counts change.

Docs:

- `docs/cost-ledger.md`. The manual note procedure goes, and the pointer to `.claude/plans/cost-trend-ledger.md` no longer claims error-path contracts. The doc now covers:
  - what a run records and when, what keeps a week from getting a row and how long there is to fix it, the exit statuses, re-recording, the note column, and partial rows from before this change;
  - the 14-day minimum, and that one account below it blocks a ledger that covers several;
  - that after `cleanupPeriodDays` is raised, a week closed before the raise can be recorded short, one reported lost included, and that using `--force` or deleting the row only writes it short again;
  - that a shorter `cleanupPeriodDays` at another settings level can delete a week early, that such a week looks like an ordinary low week, and that the fix is to remove or raise the shorter value (row 20);
  - how to list and repair the unread entries under each account's live `projects/`, with a pointer to the archive recipes in `docs/transcript-analysis.md`;
  - how to find a sidecar that the run cannot use, live or archived, and that `--force WEEK` is the way out when it cannot be repaired;
  - that an unpriced model needs its base rate in the price table, from an update of this repo or added by hand;
  - which losses the run does not catch, as "Out of scope" lists them;
  - the three limits of the lost-week rule, so that neither exit 0 nor a failure that stops is read as proof that nothing was lost;
  - that the reviewer share and coverage counts are not for a PR, an issue or any other public artifact. That rule sits in the note procedure today and outlives it;
  - that rows from a run narrowed by `--this-repo` or `--projects` block the full rows for those weeks;
  - that no row marks a change in the declared accounts or in reviewer routing since the previous row.
- `docs/transcript-analysis-cost-over-time.md`: the `cost-ledger` flags, row and error paths.
- `docs/transcript-analysis.md`: which commands count scan gaps and refuse on them, the one-level pattern rule, and the two archive passages that say `cost-ledger --record` drops sessions silently and writes only the current week.
- `docs/transcript-analysis-architecture.md`: the `cost_ledger.py` and `reviewer_yield.py` sections and the test split.
- `docs/pr-cost.md` § "Residual replication paths the git-tree check doesn't close": when two machines share one `machine-id`, the second machine's week is now skipped as already recorded, with no error.
- `README.md` § "Cost ledger recording": it says the command appends this ISO week.
- `CHANGELOG.md`: a new entry. Existing entries stay as records. Its migration steps are:
  - `--record` records closed weeks, not the current week;
  - `--note` is gone, and `--force` takes a week;
  - an existing row no longer exits 1;
  - unread, unpriced or malformed data now keeps a week from getting a row and exits 1;
  - a lost week now exits 1;
  - at one account, a `--projects` pattern that spans directory levels now exits 2 with `--record`;
  - at a `cleanupPeriodDays` below 14, nothing can be recorded, and an unreadable `settings.json` or unusable value there now stops `--record`;
  - which rows to redo, as "Re-recording" says.

Reuse:

- `_parse_cost_ledger_iso_week` for the `--force` argument.
- `_upsert_cost_ledger_row` and `_write_cost_ledger_file` for writing.
- `_orchestrator_coverage_line` and `_orchestrated_active_share_line` for the stderr lines.
- `session_scan._redaction_ordinals` for the `account-N` number in a message.
- `archived_sessions.ARCHIVE_GAP_NOTE` for the archive pointer in the unread message.
- `reviewer_yield._is_at_or_after` for dropping records from after the week.
- `session_scan._failed_transcript_read_is_gap` for telling an absent reviewer transcript from an unreadable one.

Projected diff: about 1,100 changed lines, mostly tests and date changes in existing tests. This is an estimate, not a measurement.

## Verification

Run each command with its output sent to a file outside the working tree:

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/
scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck
```

New and changed tests cover these cases. Every one uses a temporary ledger and config directory and an injected "today".

1. One run writes several closed weeks and never the current week:
   - The weeks differ in dollars, denials and reviewer gap, and each row holds its own figures and an empty note.
   - One denial falls on a Monday at 00:00.
   - Another machine's row for one of the weeks does not stop it.
   - The run says that the current week is recorded after it closes.
2. Target weeks are right on each weekday at settings 14 and 30, and across the end of a 53-week year. In a full run at the default, a week whose Monday is 29 days old is recorded and one at 30 days is not. A full run at a setting of 14 records last week.
3. A lower setting in the second of two scanned accounts narrows the window. A setting above 30 does not widen it.
4. The retention setting:
   - A missing file or key gives 30 silently.
   - An unreadable file, invalid JSON, JSON that is not an object, and a boolean, zero, negative or string value each exit 1 with nothing written.
   - A setting of 13 in the second of two accounts refuses before any scan. The message names that account's number and says that weeks closed before a raise can be recorded short.
5. A second run changes nothing and exits 0:
   - When every closed week in the window has a row, no transcript is read.
   - That run says that every one has a row, and when the current week is recorded.
   - The same spy records reads when one of them has no row.
6. Two racing runs leave one row per week, and both exit 0. The test holds both past the first ledger read before either takes the lock.
7. Unread input:
   - At one account, an unreadable transcript and an unreadable project directory each exit 1 with nothing written. The message gives the oldest target week and its last recordable day. Once the input is readable again, the next run writes the weeks.
   - At two accounts, an unlistable account directory and a project directory that cannot be resolved each do the same, with no traceback.
   - A transcript that reads in the cost scan and fails in a later scan exits 1 with nothing written.
   - A transcript whose every line is damaged, beside one that reads, does not keep the week from getting a row (row 36).
8. Unpriced tokens, a turn with malformed usage, a reviewer transcript that exists but cannot be read, and an unusable sidecar each keep their week from getting a row, and the run exits 1. Each session here stays in one week.
   - The other weeks are written.
   - The message names the week and its last recordable day, and for unpriced tokens the model.
   - A week with only unpriced tokens, and one with only malformed usage, are kept back in the same way.
   - A reviewer sidecar with no transcript keeps nothing back: the row is written, the count is printed and the run exits 0.
9. A week with only zero-token records, and one with no turns between two active weeks, each get no row, and the run exits 0. A zero-token record in a week with priced turns does not stop its row.
10. The reviewer scan per week:
    - Coverage gaps are printed with their week, the row is written and the run exits 0.
    - One session spans two weeks with different counts in each, and each week's line holds its own.
    - An edit made after the week's end does not change that week's cell.
11. Weeks that are too old, with turns and no row:
    - One older than this machine's newest row exits 0.
    - One newer than that row is named and exits 1, although another machine has a newer row. The run still writes the target weeks, and the next run exits 0.
    - One with only unpriced tokens, and one with only malformed usage, are each named and exit 1 too.
    - When every target week is quiet, the next run exits 1 again.
    - With no rows yet, the run exits 0.
12. Where the newest activity is:
    - A current week with no activity does not stop the closed weeks from being written.
    - When the only activity is in the current week, the run writes nothing and exits 0.
    - Activity in a week later than the clock's exits 1 and leaves the ledger as it was, although a closed week could be recorded.
    - A scope with no turns exits 1.
13. `--force WEEK`:
    - It replaces only this machine's row for that week, prints the old row exactly as its line stood in the file, and keeps its typed note. Another machine's row and another unrecorded target week stay as they were.
    - It replaces the named row when every closed week in the window already has one.
    - A note typed into the old row during the scan is in both the new row and the printed old one.
    - It adds the row when this machine has none.
    - It writes the row, prints what is missing and exits 0 with each of an unreadable transcript, an unreadable reviewer transcript, an unusable sidecar, and unpriced tokens or malformed usage beside priced turns.
    - It exits 1 and leaves the row as it was for an open, too-old, malformed or unpriced week, and without `--record`. The parser refuses it without a week.
14. `--note` is refused by the parser, and a ledger holding hand-typed notes still reads. `--record` on a malformed ledger exits 1 before any scan.
15. A `--projects` pattern that spans directory levels exits 2 with `--record` at one account, and read mode still accepts it.
16. `cost-trend` prints the same unpriced totals as before, over two weeks of which one has only unpriced turns, and over a corpus with no priced turn.

The messages in cases 4 and 7 are also checked to hold no config directory path. Tests that remove read permission use the existing skip for the root user.

**Show that each case can fail (row 28).** Each case names the assertion that fails.

- Cases 1 and 14 fail against the merge base's `transcript_analysis/`, on the closed week and the flag. An import error or another refusal does not count.
- Every other case fails on the new code with only its own mechanism turned off. Examples are the lowest setting across accounts, the check under the lock, the gap counter and the filter in front of the reviewer scan.
- Case 16 passes on the merge base. It fails on the new code when the totals leave out a week with no priced turn.

The PR body names any case that was not shown to fail.

## Out of scope

- Running the weekly ledger unattended, whether the existing opt-in covers that, and which accounts it reads. That is `cost-ledger-runner`. Its plan should weigh that a blocked or quiet week, which has no row, makes every run repeat the cost scan, archive included.
- Refusing when a declared account was skipped or the declared-roots file cannot be read (row 29). The engineer left that to `cost-ledger-runner` (row 35). Until then such a run writes the week without that account and exits 0. A skipped account prints a warning. For an unreadable file, only the scope line says so.
- The notice for a failed run. That is `pr-cost-failure-notice`. This PR only makes the exit status usable for it.
- Changing how the unattended runner learns that a command failed. It goes by the exit status, which `cost-ledger` can set itself (row 7). Any other signal would have the runner read the command's output or a status file, and nothing here needs that.
- Adding, renaming or removing a ledger column. Recorded rows and their readers depend on the columns. A column that marks a partial row would let a run write the current week, but that row would still have to be replaced once the week closed.
- Read mode. It keeps listing every week that has turns and no row, without saying which can still be recorded.
- Rebuilding weeks already lost, or partial rows already outside the window. Their transcripts are gone.
- Reporting a week whose transcripts are all deleted. Nothing left tells it from a quiet week.
- Detecting damaged lines inside a transcript, or an unreadable subagent file other than a reviewer transcript. The engineer accepted both, to be documented (row 36). The session reader that every command shares skips them without reporting them. It skips a `subagents/` directory that cannot be listed in the same way, a case that row 36's question did not name.
- Detecting an unreadable transcript of a reviewer that the reviewer scan does not score, which is one dispatched by a subagent other than `review-orchestrator`.
- Detecting a clock that is set ahead. The run can then write the current week as a closed one (row 17), because to it that looks the same as a quiet current week.
- Detecting turns without a usable timestamp. Such a turn belongs to no week and cannot be repaired, so it would block every later week.
- Reading `cleanupPeriodDays` from any level other than the account's own `settings.json`, or detecting a week that a shorter value there deleted early. Such a week looks like an ordinary low week (rows 20 and 32), and the docs say so. A longer value only makes the run skip or refuse weeks it could still have recorded.
- Detecting a week partly deleted before the account's own `cleanupPeriodDays` was raised. The run sees only today's value, so it can record such a week short. The refusal message and the docs say so.
- `pr-cost --record`, which still drops unreadable sessions without a count. It has its own ledger contract.
- A command that edits notes.
