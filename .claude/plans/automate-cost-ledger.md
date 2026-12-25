# Automate cost-ledger recording

## Context

The goal is that the PR-cost ledger and the weekly cost ledger are recorded with no one running a command by hand.

Ask: "Please do what that other session said". That session's briefing, relayed and not typed in this session, asked to make PR-cost ledger recording automatic. "There shouldn't be anything with this repo that require a periodic manual action. Thats a defect" — accepted via label "Yes, that's mine". The goal widened to the weekly ledger by selected label "Yes, same hook (Recommended)", answering whether this change should automate `cost-ledger --record` too.

Today `pr-cost --record` and `cost-ledger --record` are the only writers of their ledgers, and the repo ships no scheduler or trigger for either. `docs/pr-cost.md` mentions a scheduled caller that does not exist. Transcripts age out after `cleanupPeriodDays` (default 30 days), so a PR or week recorded late or never is understated or lost. Ledger appends are permanent. The `routing-study` command reads only recorded PR-cost rows. The intended outcome: a consumer who has opted in gets both ledgers recorded as a side effect of using the harness, from a fresh clone. The opt-in gates stay. Whether an existing opt-in covers an unattended run, and which accounts such a run reads, are questions for the engineer in the plans for the PRs that add one.

## Approach

When a branch has exactly one pull request the ledger could join, this PR makes `pr-cost --record` check first whether that pull request can still be recorded. If it is already recorded or merged too recently, the command skips it without a `gh pr view` call.

This PR makes nothing automatic by itself. It is the first of eight PRs. When PR 7, listed under Out of scope, merges, the two ledgers are covered. Whether the Ask covers more than the two ledgers is an open question listed there.

**Why this slice is first.** An automatic run will repeat, and today every run calls `gh pr view` for each merged PR that still has local transcripts, recorded or not (row 9). The fix already helps anyone who runs the command by hand. It adds no flag, no trigger and no unattended run, and it changes no recorded value, so it is safe to merge alone. The later change to degraded results (PR 2) edits the same loop, and the two together would likely pass 400 lines, so it follows separately.

**The change** (`pr_cost.py`, the branch loop in `_pr_cost_report`):

- **One helper.** The as-of check and the unlocked already-captured check move into it. It takes one PR and one row status. When that PR cannot be recorded, it prints today's skip line and has the loop move on, or exits 1 on a single-account `--pr` run. `--force` still bypasses only the already-captured check.
- **Before the calls.** When the branch has exactly one joinable PR (`_pr_is_joinable`), the loop runs the helper on it with `_PR_COST_STATUS_OK`, the most permissive status. This cannot skip too much, because the branch always resolves to its only joinable PR, and no result of the call could make that PR recordable (row 9).
- **Several joinable PRs.** The loop calls `gh pr view` for each one, as it does today.
- **After the calls.** The loop runs the helper on the resolved PR with its real status. For a shared head name, this is the only as-of check on the PR that was chosen, because the check under the ledger lock does not repeat it (row 30). For an already-captured PR, it avoids the second transcript scan.
- **Under the ledger lock.** That check does not change. It is what stops a degraded result from replacing an `ok` row.

**What a user sees change:** a PR skipped by the early check no longer prints an `enriching PR` line. The `--pr` help text and the `--force requires --pr` refusal no longer say that `--pr` targets exactly one PR, because `--pr N` selects PR N's head branch (row 37). Skip lines and exit codes stay as they are.

**Accepted cost:** a head name that several joinable PRs share still costs one call per PR on every run that finds local activity on it. A long-lived head branch such as `staging` is the usual case. The cost per run is the same as today, but every automatic run pays it. PR 6's plan sets how often a run starts.

**Set aside:**

- Checking every PR on a shared head name and skipping the calls when none can be recorded. A PR that is never the one a run picks never gets a row (row 37), so a name with one such PR past the as-of window would still cost every call on every run. The check would also print the already-captured line for PRs that its `--force --pr N` advice cannot reach.
- Caching `gh pr view` results between runs, because it adds stored state, and a re-record must use the PR's current GitHub data.
- Asking for commits, reviews and files in the one bulk `gh pr list` call, because that fetches them for up to 1,000 merged PRs on every run.

**Which PR delivers each engineer answer:**

- Fewer `gh` calls (row 26): this PR.
- The size limit (row 27): this PR, and the split under Out of scope.
- The two files added after approval (rows 43 and 44): this PR.
- The session's repository only, and all opted-in accounts (rows 1 and 2): PR 3 builds them and PR 6 turns them on.
- The failure notice (row 25): PR 5.
- The weekly ledger in the same hook (row 3): PR 7.

**Assumption ledger**

Rows 8, 9, 19, 26 to 28, 30, 31, 37, 38 and 42 to 44 carry this PR. Row 45 drops one item from this PR, and no later PR listed under Out of scope delivers that item. Each other row records an engineer answer that a later PR delivers, or backs an order rule, open question or exclusion under Out of scope. A missing number is a removed row.

Root: both ledgers are written only when a person runs a command, so a PR or week nobody records in time is lost once its transcripts are deleted.

Givens:

- Claude Code deletes transcripts after `cleanupPeriodDays`. The vendor sets that behavior.
- `gh` availability, sign-in and rate limits. GitHub and the consumer's own setup control them.
- The ledger columns and the re-record contract. Recorded rows and their readers depend on both, so changing either needs a decision outside this plan. That decision is made for the seven columns `gh pr view` fills (PR 2b below).

Rows:

1. The automatic PR-cost run covers the repository of the session that triggers it, in answer to which repositories an automatic run should cover. `[engineer-verified: "Session's repo only (Recommended)"]` anchors: root
2. The automatic run covers every opted-in account, in answer to whether it should cover all accounts. `[engineer-verified: "All opted-in accounts (Recommended)"]` anchors: root
3. The same hook records the weekly ledger, in answer to whether this change should automate `cost-ledger --record` too. `[engineer-verified: "Yes, same hook (Recommended)"]` anchors: root
4. A session in any account scans every declared account's transcripts, writes only to ledgers of accounts that enabled `pr_cost_recording`, and runs only if the session's own account is opted in. This is the session's option description for row 2, not the engineer's words. `[unverified]` anchors: row2
5. `cost-ledger --record` takes the week from today's date and refuses an existing (week, machine) row without `--force`, which replaces the whole row, note included. `[verified: cost_ledger.py _cost_ledger_report, _upsert_cost_ledger_row]` anchors: root
<!-- row 6 removed -->
7. The branch-records archive is never pruned, so a week older than the live transcripts can hold only part of its spend, with no label. `[verified: docs/transcript-analysis.md § "Archived transcripts"]` anchors: row5
8. A row recorded after `gh` enrichment failed is written with a degraded status and exit 0. A row with a failed cell is written with exit 1. A plain rerun skips both as captured. `[verified: pr_cost.py _pr_cost_report]` anchors: root
9. With one joinable match, `_resolve_branch_pr` returns that PR whether or not enrichment succeeded. `gh pr view` runs before the as-of and captured checks today. `_reproduces_older_rule_row` is true for the ok status whenever it is true for any other. `[verified: pr_cost.py _resolve_branch_pr, _pr_cost_report, _reproduces_older_rule_row]` anchors: row8
<!-- rows 10 to 18 removed -->
19. `pr_cost.py` and `_lib.sh` are over the 1,000-line limit and pinned at an exact line count, and `_pr_cost_helpers.py` is at 999 lines. `[verified: code-file-size-exceptions.toml; wc -l]` anchors: root
<!-- rows 20 to 24 removed -->
25. The failure notice stays in this plan's scope. `[engineer-verified: "Failure notice"]` anchors: root — superseded by row27: "this plan's scope" now means the PR series; PR 5 delivers the notice
26. The reduction in `gh` calls stays in this plan's scope. `[engineer-verified: "Fewer gh calls"]` anchors: root
27. This plan is cut to a `Projected diff:` below 400 changed lines. `[engineer-verified: "Split now"]` anchors: root
28. No existing pr-cost test asserts a `gh pr view` call, or its `enriching PR` line, for a captured or too-recent PR, so no existing test file needs an edit. `[verified: grep for call_log, enriching, "too recently" and "already captured" over test_transcript_pr_cost*.py and test_transcript_ledger_common.py]` anchors: row9 — superseded by row31: "so no existing test file needs an edit"
29. When several merged PRs share a branch name and `gh pr view` fails for one of them, that PR counts as zero matching commits. The branch's spend can then go to another PR's row whose own status is `ok`. `[verified: pr_cost.py _resolve_branch_pr, _pr_cost_report]` anchors: row8
30. The check under the ledger lock repeats the already-captured check with the row's real status. It does not repeat the as-of check. `[verified: pr_cost.py _pr_cost_report]` anchors: row9
31. The new tests need two pieces of setup that existing test files hold: `_write_account_session` in `test_transcript_pr_cost.py`, and a filter for `gh pr view` calls, written inline twice in `test_transcript_pr_cost_gh.py` and once in `test_transcript_pr_cost_capture_scope.py`. Sharing them edits those three files and changes no assertion's meaning. `[verified: grep for _write_account_session and the "gh", "pr", "view" argv prefix over claude/.claude/scripts/tests; test-conventions § "6. Test data"]` anchors: row28 — superseded by row38: "two pieces of setup" and "changes no assertion's meaning"
<!-- rows 32 to 36 removed -->
37. A run writes at most one row per branch, for the PR the branch resolves to. `--pr N` selects PR N's head branch, and nothing then compares the resolved PR with N. A PR that shares its head name and is never the one resolved never gets a row. `[verified: pr_cost.py _pr_cost_report, _resolve_branch_pr]` anchors: row9
38. The new tests also assert the "merged too recently" line. No shared builder for it exists, and two existing tests assert only fragments of it. Sharing the full line makes those two assertions stricter. `[verified: grep for "merged too recently" over claude/.claude/scripts/tests]` anchors: row31 — superseded by row42: "two existing tests" and "those two assertions"
<!-- rows 39 to 41 removed -->
42. Three existing tests assert only fragments of the "merged too recently" line. The third, `test_targeted_pr_merged_inside_asof_window_refuses_with_exit_1`, asserts only the word `refusing`, which other early refusals also print. Sharing the full line makes all three stricter. `[verified: grep for "asof", "as-of" and "too recent" over claude/.claude/scripts/tests, and the three tests' assertions]` anchors: row38
43. `docs/transcript-analysis.md` joins this plan's Critical files. `[engineer-verified: "Fix all (Recommended)"]` anchors: root
44. `claude/.claude/scripts/tests/test_transcript_pr_cost_archive.py` joins this plan's Critical files. `[engineer-verified: "Fix all (Recommended)"]` anchors: root
45. The `gh pr view` call description in `docs/pr-cost.md` leaves this plan's scope. `[engineer-verified: "Drop it (Recommended)"]` anchors: root

## Critical files

One dispatch to `code-writer`, verified with `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`.

- `claude/.claude/scripts/transcript_analysis/pr_cost.py`: the helper and its two uses. The change is control flow in `_pr_cost_report`'s loop, so it stays in this file. The `--pr` help text and the `--force requires --pr` refusal, also here, say that `--pr N` selects PR N's head branch, not exactly one PR (row 37).
- `claude/.claude/scripts/tests/test_transcript_pr_cost_enrichment_order.py` (new): the tests under Verification, except test 8.
- `claude/.claude/scripts/tests/_pr_cost_record_helpers.py` (new). It is a second module because `_pr_cost_helpers.py` has no room (row 19). It holds:
  - `_write_account_session` (row 31);
  - one filter that returns the `gh pr view` calls in a `call_log` (row 31);
  - `_viewed_pr_numbers`, which returns the PR numbers that those calls name;
  - one setup helper that fakes `subprocess.run` for a given list of merged PRs and returns its `call_log` (row 44);
  - one builder for the full "merged too recently" line, with its `-- refusing` or `-- skipped` ending (rows 38 and 42).
- `claude/.claude/scripts/tests/test_transcript_pr_cost.py`: `_write_account_session` moves out and is imported, and the swept and `--pr` too-recent tests assert the shared line.
- `claude/.claude/scripts/tests/test_transcript_pr_cost_gh.py`: the inline `gh pr view` filters become calls to the shared one, and the too-recent test asserts the shared line.
- `claude/.claude/scripts/tests/test_transcript_pr_cost_capture_scope.py`: its inline `gh pr view` filter becomes a call to `_viewed_pr_numbers`. Test 8 joins `TestJoinGuardInTheBranchWalk` here, because `_fork_pr` and the other shared-head-name fork test are already in this file.
- `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py`: the new test file joins `TEST_FILES`.
- `code-file-size-exceptions.toml`: the new line counts of `pr_cost.py` and `test_transcript_pr_cost.py`.
- `docs/transcript-analysis-architecture.md`: the new test file and helper module join the description of the pr-cost tests.
- `docs/pr-cost.md`:
  - § "`--record`'s capture": the sentence that says `--pr N` targets exactly one PR now says that it targets PR N's head branch, and that on a shared head name the run can resolve to another PR on that name, not N (row 37). The passage also says that a too-recent PR aborts a `--pr` run, except under `--all-accounts`, where it is skipped.
  - § "The re-record contract": the `--force` sentence makes the same "exactly one PR" claim and gets the same correction.
- `CHANGELOG.md`: one entry under "Changed", for the skipped calls and the missing `enriching PR` line. The `--pr` wording corrections get no entry, because they change no behavior.
- `docs/transcript-analysis.md`: the `--pr N` line no longer says that it targets exactly one PR. It says that with `--record` the flag selects PR N's head branch, and that read mode ignores it (rows 37 and 43).
- `claude/.claude/scripts/tests/test_transcript_pr_cost_archive.py`: `test_every_other_run_refuses_before_any_gh_call_or_read` gets its `call_log` from the shared setup helper instead of an inline copy of that setup (row 44).

**Reuse:**

- `_pr_cost_asof_window_ok`, `_latest_pr_cost_row` and `_reproduces_older_rule_row`, called from the new helper as the loop calls them today.
- `_arrange_record_run`, `_run_record`, `_merged_pr` and the `call_log` parameter of `_fake_pr_cost_subprocess_run`, for the tests. A first `--record` run creates each captured row, so the tests need no copy of `_seed_captured`.
- `_sample_pr_cost_row`, whose default machine is not the test run's own, for the other machine's row in test 9.

If the finished diff would reach 400 changed lines, stop and ask the engineer before committing, because row 27 is their limit. The diff measures 379 changed lines, so another 21 would reach 400. The count comes from `git diff --numstat --merge-base origin/main` and leaves out `.claude/plans/`.

The 379 lines are:

- 60 in `pr_cost.py`;
- 237 for the new tests;
- 64 for the helper module and the edits that share it;
- 18 in the docs, the size table and the file list.

Projected diff: about 380 changed lines.

## Verification

Commands, from `CLAUDE.md` § "Commands":

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/
```

No test runs `--record` against a real ledger or calls the real `gh`. The new tests use the pr-cost fixtures, which put the ledger and the config directory in temporary paths and fake every `gh` and `git` call.

**New tests:**

1. A sweep over a captured PR, a too-recent PR and a new PR calls `gh pr view` once, for the new PR. It prints the other two PRs' own skip lines and leaves the captured row unchanged.
2. `--pr` makes no `gh pr view` call and exits 1 in three cases: a captured PR, a too-recent PR, and a too-recent PR with `--force`. Each case also asserts its own refusal line, because other early refusals exit 1 with no call too.
3. `--pr --force` on a captured PR still makes the call and appends the correcting row.
4. With an as-of window of 1 day, a PR merged 2 days ago is fetched and recorded.
5. Two PRs share a head name. The first listed is captured and has the older `mergedAt`. The second is past the as-of window and not captured. The run makes two calls and adds exactly one row, for the second PR.
6. Two PRs share a head name. The one with the newer `mergedAt` is too recent, and the other could be recorded. The run makes two calls, writes no row and prints the "merged too recently" line for the newer PR.
7. Under `--all-accounts`, an account that has the PR's row makes no call, while an account without it makes one and records the PR.
8. A captured PR shares its head name with a cross-repository PR that is listed first and is past the as-of window. The run makes no `gh pr view` call, prints the captured PR's own skip line and adds no row. This shows that the early check reads the joinable PRs, not every PR on the name.
9. The ledger holds a row for the PR from another machine only. The run makes one call and adds this machine's row.

Tests 10 to 12 pin that a `--pr` run on a shared head name takes its result from the resolved PR, not from the PR that `--pr` names (row 37). In each one, two PRs share a head name, `--pr` names the one with the older `mergedAt`, and the run makes two calls.

10. The named PR is captured. The newer PR is past the as-of window and not captured. The run adds one row, for the newer PR, and does not exit 1.
11. The named PR could be recorded, and the newer PR is too recent. The run prints the "merged too recently" line with its `-- refusing` ending for the newer PR, exits 1 and writes no row.
12. The named PR is not captured, and the newer PR is. The run prints the newer PR's already-captured line, exits 1, leaves the ledger unchanged and makes no second transcript scan.

**Prove each test can fail:**

- Write the tests first. The call counts in tests 1, 2, 7 and 8 must fail on the unchanged `pr_cost.py`.
- Confirm tests 3 to 6 and 9 to 12 with a temporary edit to the finished code, because they pass on the unchanged code:
  - Test 3 fails when the early check ignores `--force`.
  - Test 4 fails when the helper uses the default window instead of the flag's.
  - Test 5 fails when the early check runs on the first joinable PR of a shared head name.
  - Test 6 fails when the as-of check after the calls is removed, and when the early check skips a branch because any of its PRs is too recent.
  - Test 9 fails when the helper looks up a row from any machine.
  - Test 10 fails when the early check runs on the PR that `--pr` names, whether or not other joinable PRs share its head name.
  - Tests 11 and 12 fail when the check after the calls skips the resolved PR without exiting 1.
  - Test 12 also fails when the already-captured check after the calls is removed, because the second transcript scan then runs.

**Existing tests that must pass unchanged,** in `TestUnforcedReRecordUnderAnOlderRule`:

- `test_a_row_the_fresh_scan_reproduces_is_re_recorded_once_and_a_second_run_changes_nothing` fails if the early check skips too much.
- `test_a_degraded_fresh_status_over_an_ok_row_is_skipped_before_any_round_scan` fails if the already-captured check after the calls is lost, because the second transcript scan then runs.

## Out of scope

**Later PRs, in this order.** Each gets its own plan, which sets its own requirements and asks the engineer its own questions. This list names only what each PR delivers. Three rules bind the order:

- No trigger lands before PR 2a and PR 2b.
  - Before PR 2a, a failed `gh` call can leave an incomplete row that later runs skip as captured (row 8), or put a branch's spend in the wrong PR's row (row 29).
  - Between the two, one PR whose `gh pr view` call always fails stops every plain run at its branch, so the PRs after it go unrecorded. A reply cut at 100 commits can also still put spend in the wrong PR's row.
- No trigger lands before PR 5, because later runs also skip a row with a failed cell (row 8), and without the notice nobody sees that an unattended run wrote one.
- The weekly ledger does not join the runner before PR 4, because an automatic plain run would freeze the current week while it is still partial (row 5), and nothing labels a row that holds only part of a week (row 7).

The PRs:

- **PR 2a:** look up only the local branches' merged PRs, and stop with an error when a lookup or a `gh pr view` call fails (`.claude/plans/pr-cost-gh-failure.md`).
- **PR 2b:** record PR cost with no `gh pr view` call (requirements below).
- **PR 3:** the runner, for the PR-cost ledger only (rows 1 and 2).
- **PR 4:** `cost-ledger` records weeks that have closed.
- **PR 5:** the failure notice (row 25). It also covers a run that a failed PR lookup stopped, and one that exits 1 over a shared head name whose newest PR is too recent.
- **PR 6:** the session-start hook that starts the runner, and the corrections to the scheduled-caller passages in `docs/pr-cost.md`.
- **PR 7:** the weekly ledger joins the runner and the hook (row 3).

**A follow-up outside this order:** `period-cost` lists at most 1,000 PRs of a repository, whatever the period. It prints a notice when the list is cut, but its figures can still miss older PRs. In this repository the list goes back to 2026-05-28, so reports on recent months are complete. The follow-up decides whether to raise the limit, and its evidence is in rows 32, 55 and 56 of `.claude/plans/pr-cost-gh-failure.md`.

**A second follow-up outside this order:** a session that started in one repository and moved into another is still filed under the first. So `pr-cost` and `workstream-cost --check-pr-status`, run in the first repository, can send the second one's branch names to the first one's GitHub host. PR 2a documents this. The follow-up decides whether to send only names from records made inside the repository's own worktrees, and its evidence is in rows 98 to 100 of `.claude/plans/pr-cost-gh-failure.md`.

**PR 2b's requirements.** Row numbers in this list are rows of `.claude/plans/pr-cost-gh-failure.md`, not of this plan.

- **Decided by the engineer:**
  - No `--record` run calls `gh pr view` (row 24 for a branch with one PR, row 41 for a shared head name), so there is no failure handling and no repair step.
  - On a shared head name, the most recently merged PR gets the row (row 41).
  - When that PR merged too recently to record, the run warns and exits 1 (row 50).
- **Which PR gets the row, by this design:**
  - A branch with one joinable PR gets status `ok` and grade `medium`. `high` stays only on older rows, and no code treats the two differently (row 29).
  - On a shared name, the row is graded `low`, and the higher number wins an equal `mergedAt`. The run prints a line only when it goes on to write that row. The line says that the name is shared, which PR gets the row, and that the row holds all of the branch's local spend.
  - The too-recent warning says that the cost of a shared branch name is not recorded yet and can be lost (row 51). It prints whether or not an older PR on the name has a row. A run without `--pr` still finishes its other branches, then exits 1 and says why at the end.
  - Both lines give PR numbers, with no repository, host or branch value and nothing else that `gh` printed. The redacted label that the run already prints says which branch it is. A test checks both lines for this.
  - One skip check replaces today's two.
  - PR 2b builds nothing more for shared names, because the engineer does not allow them as a convention (row 50).
- **What PR 2a leaves for PR 2b to remove:**
  - The check that stops a run on a failed or unusable `gh pr view` call, and its tests. PR 2a adds both because the engineer chose to stop there until PR 2b removes the call (row 78).
  - The retry and wait code of `_gh_call_with_backoff`, its `max_attempts` argument and that code's tests. After PR 2a no caller retries (row 86), so this does not depend on removing the call.
  - The status argument of the skip checks. After PR 2a it is always `ok`.
  - The passages in `docs/pr-cost.md` that say how a failing `gh pr view` call blocks the PRs after it, and every PR on a shared head name (rows 17 and 95).
- **The seven columns the call filled** are `commit_count`, `review_comment_count`, `distinct_top_level_dirs`, `distinct_file_extensions`, `tests_changed`, `plan_file_added` and `risk_surface_flag`:
  - New rows leave them empty, which means "not collected". The header does not change, and an empty cell stays refused in every other integer column.
  - A row that supersedes an `ok` row, forced or not, copies its seven values from the row read under the ledger lock (row 37). One that supersedes a degraded row leaves them empty.
  - Existing rows stay as they are, and the parser still accepts the degraded statuses (row 11).
- **Removed flags:** `--plan-file-glob` and `--risk-surface-glob`. Passing either one exits 2.
- **No full revert.** Once a run has written an empty cell, a checkout without PR 2b refuses the whole ledger (row 36), and reverting PR 2b gives everyone that checkout. To recover from a defect, turn `pr_cost_recording` off, then fix forward or revert only the part that writes rows. The parser must keep accepting the empty cells. The docs and the changelog say so.
- **What the docs must say:**
  - Where GitHub keeps the data, and that no command here fetches it. `gh pr view --json commits,files` stops at 100 of each without saying so, and GitHub's own API has caps too, which that plan looks up.
  - When any row in a combined export leaves its four fingerprint columns empty, the match leaves those four out for every row (row 40). A total skips empty cells and says how many rows it covers.
  - An older checkout refuses an empty cell. The fix is to update it, never to fill the cell by hand (row 36).
  - `review_comment_count` holds the number of reviews. An older `ok` row can hold zeros, counts cut at 100 or another PR's spend (rows 5 and 6).
  - Rows on one shared name each hold all the spend seen so far, so they are never added up.
- **Accepted costs:**
  - The commit, review and file data is lost if access to a repository is lost first (row 24).
  - A late recording still understates (row 10).
  - The newest PR on a reused name can be the wrong owner (row 41).
  - A shared name whose newest PR is always too recent gets no row until merges on it pause. Every run says so and exits 1 (row 50).
- **Set aside, with reasons:**
  - Accepting empty cells in a release before the one that writes them adds a third PR, and a revert that keeps the parser change is just as safe.
  - Zeros with a degraded status read as measurements.
  - A new status value breaks older checkouts just as an empty cell does.
  - Dropping the columns loses what existing rows hold.
  - Calling only for shared names keeps all the failure handling for a guess graded `low`.
  - Giving a shared name's row to the newest PR past the as-of window would include the unfinished newer PR's spend.
- **Not built:** a command that fetches the data for a study, a repair of existing rows, a split of a shared name's spend, and shared names in read mode's uncaptured list (row 21).
- **Sites that are easy to miss:**
  - The test double in `_pr_cost_helpers.py` loses its `gh pr view` and `git cat-file` answers. It raises on an unknown command, so every `--record` test then proves that no such call is made. PR 2a already replaced the four tests in row 13, and its replacements go.
  - `test_transcript_pr_cost_enrichment_order.py` needs a new name, in `TEST_FILES` too.
  - `ledger_rounds.py` and comments and docstrings in `gh_cli.py` explain a degraded status by the call.
  - `review-loop-cost-audit/SKILL.md` ties its default glob to a removed flag, and the command table in `transcript-analysis/SKILL.md` promises the seven columns' data.
  - The unreleased changelog entry about calling `gh pr view` less often is replaced.
- **Size:** about 1,400 changed lines, most of them removals. The retry code and its tests are about 400 of those. This is an estimate, not a measurement.

**Open questions.** The engineer has answered none of these. The plan for the PR named asks each one:

- **PR 3:** does the Ask's "anything with this repo" cover `routing-guard --capture`? It is also run by hand, but it needs an owner-written note saying which branches are in the sample, so a trigger alone cannot run it.
- **PR 3, and PR 7 for the weekly ledger:** does an existing opt-in cover an unattended run, and which accounts' transcripts does such a run read? The weekly ledger needs its own answer, because `cost-ledger --record` reads every declared account's transcripts into one row but checks only the opt-in of the session's own account.
- **PR 3:** does a session in an account that is not opted in start a run for the accounts that are? Until the engineer answers, row 4 assumes it does not.
  - If it does not, an opted-in account's PRs go unrecorded in a repository whose later sessions all belong to accounts that are not opted in.
  - If it does, that session starts an unattended run that calls `gh` with the session's own sign-in and writes other accounts' ledgers, although its own account never opted in.
- **PR 4:** what replaces the weekly `--note`, which a person adds before the week ends (`docs/cost-ledger.md`)? Today's command cannot add one to a closed week (row 5).

**Excluded from the whole series:**

- `routing-study`, `--force` refills of rows whose `review_rounds` cell is empty, and opting more accounts in. The briefing excludes all three.
- Filing or commenting on a GitHub issue about this defect, which needs the engineer's go-ahead.
- Fewer `gh pr view` calls for a head name that several joinable PRs share. The Approach gives the reason under "Set aside". PR 2b removes those calls, which settles this.
- Repositories no session opens in time. If no later session starts in a repository after a PR passes the as-of window and before its transcripts are deleted, that PR is not recorded. This follows from row 1.
- Weeks already lost or already recorded as partial. Neither can be rebuilt from the remaining transcripts.
- Old PRs whose sessions were partly deleted before they were archived. `pr-cost --record` already records these with an undercount no field marks (`docs/pr-cost.md` § "Upgrading an existing ledger"), and an automatic first run does the same.
