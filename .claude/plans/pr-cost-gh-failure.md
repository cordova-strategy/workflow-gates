# Write no PR-cost row when `gh pr view` fails

## Context

The goal of this PR, the second of the series in `.claude/plans/automate-cost-ledger.md`, is that a failed `gh pr view` call never leaves a PR-cost ledger row that later runs skip as captured.

Ask: "Please do what that other session said" [engineer-confirmed] (typed; the other session's message asked for /plan-it to make `pr-cost --record` automatic) (carried from a handoff); "There shouldn't be anything with this repo that require a periodic manual action. Thats a defect" [engineer-confirmed] (relayed by that session; accepted by label "Yes, that's mine" to "Did you say this?") (carried from a handoff)

Today, when `gh pr view` fails, `pr-cost --record` still writes a row with a degraded status and exits 0, and a later plain run skips that PR as already captured. When several merged PRs share a head branch name, a failed call for one of them can also put the branch's spend in another PR's row whose status is `ok`. No trigger for an automatic run may land before this is fixed, because an unattended run would write such rows with no one reading its output. The intended outcome: a run that cannot get what it needs from `gh pr view` leaves the PR unrecorded, so that a later run can record it.

## Approach

When a `gh pr view` call gives `pr-cost --record` nothing usable, the run writes no row for that branch, goes on to the next branch, and exits 1 at the end. Repeating the same command tries the branch again. The next plain run does too, when the PR has no row yet and the branch has local activity (row 18).

The rule holds for every `--record` run, typed or automatic (row 2), so there is no new flag. It reaches every stow consumer who turned on `pr_cost_recording`.

**The change** (`pr_cost.py`):

- **What counts as failed.** `_gh_pr_view_enrichment` returns the payload, or nothing. It returns nothing in two cases:
  - The call failed after its retries.
  - The call exited 0, but its output is not a JSON object that holds all three requested fields, each a list or `null`. Empty output and `null` output are in this case. Today both produce a row with status `ok` and zero columns (row 6), which nothing marks as incomplete. Checking the type as well as the presence of each field stops a wrong-typed field from producing the same row (row 19).
- **One helper for a branch's calls.** It calls `gh pr view` for each joinable PR on the head name and returns the payloads by PR number. At the first call with no usable result it stops, prints one line and returns nothing.
- **The branch loop.** When the helper returns nothing, the loop records that the run had a failed call and moves to the next branch. The end-of-run check that already exits 1 for a refused `--force` or a refused archive (row 8) also exits 1 for this. A single-account `--pr` run has one branch, so it needs no exit of its own.
- **Every row a run writes now has status `ok`.** The loop loses its map of degraded statuses and its row-status variable. `_skip_unrecordable_pr` loses its status parameter.
- **The parser still accepts the two degraded statuses,** because existing ledgers can hold them (row 11).

**One failed call stops the whole branch, even when other PRs share the head name.** The run picks the PR by counting matching commits, and a PR it could not read counts as zero (row 5). The unread PR may be the one that owns the spend, so no pick is safe.

**What a user sees change:**

- The new stderr line names the PR whose call failed. It says that no row was written for the branch and that repeating the same command tries again, and it points to `docs/pr-cost.md`. It promises nothing about a later plain run, so one text is true for a sweep, `--pr N` and `--force --pr N` (row 18).
- A line above it gives the cause. The retry code already prints one for a failed call. `_gh_pr_view_enrichment` prints one for unusable output, and that line carries only the PR number and a fixed reason.
- Neither line carries any part of `gh`'s output, a parser's exception message, or a branch, repository or host name.
- The run exits 1, where today it exits 0.
- `--force --pr N` with a failed call leaves the captured row current. Today it appends a degraded row over it. A later plain run skips that PR as captured, except under the re-record exception.
- Under `--all-accounts`, the other accounts still run and the summary still prints before the exit.

**Accepted costs:**

- **Late recording.** If the calls keep failing until all of a PR's transcripts are deleted, that PR is never recorded. If only some are deleted first, the PR gets an `ok` row that understates its cost, and the tool does not check for that (row 10). Transcripts in the branch-records archive are not affected.
- **Repeated waiting.** One failing call can wait about 15 minutes before it gives up (row 9). A run pays that wait for each branch whose call keeps failing, so a rate limit that outlasts the retries costs about 15 minutes per unrecorded branch. Today a PR costs that wait once, because the degraded row then counts as captured. Now each run pays it again until the call succeeds. Whether an automatic run needs a time limit is a question for PR 3's plan, which designs that run.
- **A blocked shared head name.** If one PR's call always fails, no PR on that head name can be recorded, and neither `--pr N` nor `--force` gets past it. The engineer accepted this, and the docs say that there is no override (row 17).
- **Exit 1 with no row due.** Exit 1 means that a `gh pr view` call the run made gave nothing usable, whether or not a row was due. Three cases that exit 0 today exit 1 when the call fails:
  - A sweep tries to re-record a captured row under the older-rule exception.
  - A sweep reaches a shared head name whose resolved PR is already captured or merged too recently. The run cannot rule out a due row here, because the unread PR may own the spend.
  - An `--all-accounts --pr N` run reaches an account with no local activity on the branch.

  The first and third could keep exit 0, but then a failed call would sometimes go unreported.

**Set aside:**

- Writing the degraded row and letting a later plain run replace it. This would save the dollar figures before transcripts are deleted. The engineer chose to write nothing (row 1), and it would not fix a row written for the wrong PR (row 5).
- Picking among the PRs whose calls succeeded. This is how spend reaches the wrong PR today.
- Ending the run at the first failed call, as a failed `gh pr list` does. One PR whose call always fails would then keep every later branch unrecorded on every run.
  - Under a real rate limit, stopping would lose no row and would save the waiting. The run cannot tell that case from a failure of one PR, because the error kinds do not separate them (row 20).
  - Sign-in and `GH_HOST` failures do affect the whole run, but they are not retried, so going on costs one quick call per branch.
- Handling only failed calls, and not unusable output. That leaves the worse case, a zero-column row marked `ok`.

**Assumption ledger**

Root: a failed `gh pr view` call leaves a ledger row that is incomplete or belongs to the wrong PR, and later runs skip that row as captured.

Givens:

- `gh` availability, sign-in and rate limits. GitHub and the consumer's own setup control them.
- Claude Code deletes transcripts after `cleanupPeriodDays`. The vendor sets that behavior.
- Ledgers already on disk can hold degraded rows. They belong to each consumer, and the ledger is append-only.

Rows:

1. When `gh pr view` fails, a run writes no row and a later run tries again, in answer to what a run should do instead of writing a row with zero columns. `[engineer-verified: "Write nothing, retry (Recommended)"]` anchors: root
2. This applies to every `--record` run, in answer to whether it should cover typed runs or only unattended ones. `[engineer-verified: "Every --record run (Recommended)"]` anchors: root
3. The run skips only the affected branch and exits 1. This is the session's option description for row 1, not the engineer's words. `[unverified]` anchors: row1
4. Today a branch with one joinable PR resolves to that PR whether or not its call succeeded. After a failed call the run writes its row with a degraded status and zero enrichment columns, and exits 0. `[verified: pr_cost.py _resolve_branch_pr, _pr_cost_report; test_transcript_pr_cost_gh.py TestPrCostPerPrEnrichmentRateLimitDegradesRowNotRun]` anchors: root
5. On a shared head name, a PR whose call failed counts as zero matching commits, so the row can go to another PR with status `ok`. `[verified: pr_cost.py _resolve_branch_pr, _pr_cost_report]` anchors: root
6. Today empty output from a call that exited 0 is read as an empty object, and `null` output is returned with the `ok` status. Both lead to an `ok` row with zero enrichment columns. `[verified: pr_cost.py _gh_pr_view_enrichment and the loop's status lookup, by reading]` anchors: row4
7. A requested field can be present but `null` when GitHub has no data for it. Today's readers treat that as an empty list, and this PR keeps that reading, because refusing it could block a real PR on every run. Whether `gh` ever prints it was not checked. `[unverified]` anchors: row6
8. `_pr_cost_report` already carries run-wide flags for a refused `--force` and a refused archive, and exits 1 on them after the summary. A single-account `--pr` run visits exactly one branch. `[verified: pr_cost.py _pr_cost_report]` anchors: row3
9. A rate-limit or network failure is tried 5 times, with waits that add up to 15 minutes at most, not counting the calls themselves. An auth or `GH_HOST` failure is not retried. The budget is per call, not per run. `[verified: gh_cli.py _gh_call_with_backoff and its constants]` anchors: row1
10. A PR recorded after some of its transcripts were deleted is understated, and the tool does not check for it. `[verified: docs/pr-cost.md § "The re-record contract" and § "Upgrading an existing ledger"]` anchors: row1
11. The ledger parser refuses a status outside `_PR_COST_STATUS_VALUES`, so removing the degraded values would make an existing ledger with such a row unreadable. `[verified: pr_cost_ledger.py, the status check in the row parser]` anchors: root
12. `_fake_pr_cost_subprocess_run` is the only test double for this call. It returns `{}` for a PR with no given payload, so the three-field check would fail most existing `--record` tests unless the double returns the three fields. Its file has 999 lines, so that edit must not add a line. `[verified: grep for the "pr", "view" argv over claude/.claude/scripts/tests; wc -l]` anchors: row6
13. Four existing tests make this call fail: three in `test_transcript_pr_cost_gh.py` and one in `TestUnforcedReRecordUnderAnOlderRule`. All four assert today's behavior. `[verified: grep for gh_pr_view_failure_stderr over claude/.claude/scripts/tests]` anchors: row4
14. A failed `gh auth status`, `gh repo view` or `gh pr list` ends the run before any row is written, so none of them needs a change. `[verified: pr_cost.py _pr_cost_report; gh_cli.py _pr_cost_abort_on_gh_failure]` anchors: root
15. The `Ask:` line's two carried quotes are the engineer's and still the goal. `[engineer-verified: "Yes, both still stand"]` anchors: root
16. Treating unusable output from a `gh pr view` call that exited 0 as a failed call stays in this plan's scope. `[engineer-verified: "Keep it (Recommended)"]` anchors: root
17. When several merged PRs share a head name, one PR whose `gh pr view` call always fails keeps every PR on that name from being recorded. There is no override, and the docs say so. `[engineer-verified: "Accept and document (Recommended)"]` anchors: row5
18. A plain run visits only branches with local activity in its scope. It skips a branch whose sole joinable PR already has a row, unless the re-record exception covers that row. So no later plain run retries a failed `--force --pr N` on a captured PR outside that exception, or a failed `--pr N` on a branch with no local activity. `[verified: pr_cost.py _pr_cost_report, _skip_unrecordable_pr]` anchors: row1
19. A requested field of the wrong type would pass a check for presence alone. An empty object or string would give an `ok` row with a zero column, and a non-zero number would end the run with a `TypeError`. No such `gh` output has been observed. `_require_well_formed_merged_prs` already checks field types in the merged-PR list. `[verified: pr_cost.py _new_pr_cost_row, _pr_cost_sha_overlap, _require_well_formed_merged_prs, by reading]` anchors: row6
20. `gh_cli.py` labels an HTTP 403 a rate limit, and any error text it does not recognize a network failure. Neither kind shows whether a failure affects one PR or the whole run. `[verified: gh_cli.py _classify_gh_error, _GH_RATE_LIMIT_ERROR_RE]` anchors: row9
21. Read mode's list of uncaptured PRs leaves out a head name that several joinable PRs share. `[verified: pr_cost.py _print_pr_cost_uncaptured]` anchors: row5
22. This plan goes ahead at its `Projected diff:` without a split. `[engineer-verified: "Proceed anyway"]` anchors: root

## Critical files

One dispatch to `code-writer` for every file except the series plan, verified with `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`.

- `claude/.claude/scripts/transcript_analysis/pr_cost.py`: the changes in the Approach. Name the three requested fields once, and use that name for both the `gh` argument and the check. Four pieces of existing prose become false and need correcting:
  - the `_gh_pr_view_enrichment` docstring;
  - the failure-handling part of the `_pr_cost_report` docstring;
  - the `_require_well_formed_merged_prs` docstring, where it contrasts discovery with a row that can be degraded;
  - the comment above the early skip, where it mentions the status argument.
- `claude/.claude/scripts/transcript_analysis/gh_cli.py`: comments and docstrings only. Four sites must say that `pr-cost` writes no row for a branch when a per-PR call fails, or drop the contrast:
  - the comment on the two call-level outcomes;
  - the `_gh_call_with_backoff` docstring;
  - the `_pr_cost_abort_on_gh_failure` docstring;
  - the `_gh_discover_merged_prs` docstring.

  Each now says or implies that a failed per-PR call marks a row's status.
- `claude/.claude/scripts/transcript_analysis/pr_cost_ledger.py`: the comment on the status values. It must say that `--record` writes only `ok`, and that the degraded values stay so that existing ledgers parse.
- `claude/.claude/scripts/tests/test_transcript_pr_cost_view_failure.py` (new): the new tests under Verification.
- `claude/.claude/scripts/tests/_pr_cost_record_helpers.py`:
  - `_stub_merged_prs` gains a way to give chosen PRs their own `gh pr view` result: exit code, stdout and stderr.
  - One builder for the new stderr line, used by every test that asserts it.
- `claude/.claude/scripts/tests/_pr_cost_helpers.py`: the double returns the three fields as empty lists when a test gives no payload, and fills in any field a test leaves out. This is a one-line edit that adds no line (row 12).
- `claude/.claude/scripts/tests/test_transcript_pr_cost_gh.py`: the three failure tests (row 13) keep their setup and assert the new behavior. Their class names, test names and docstrings follow.
- `claude/.claude/scripts/tests/test_transcript_pr_cost.py`: `test_a_degraded_fresh_status_over_an_ok_row_is_skipped_before_any_round_scan` asserts the new behavior, and its name follows.
- `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py`: the new test file joins `TEST_FILES`.
- `code-file-size-exceptions.toml`: the new line counts of `pr_cost.py`, `test_transcript_pr_cost.py` and `test_transcript_pr_cost_gh.py`. If a file ends at 1,000 lines or fewer, remove its row instead.
- `docs/pr-cost.md`:
  - § "`--record`'s capture": a new passage, next to the one on an unreadable merged-PR payload. It is the full account of a failed call, and it covers each of these:
    - what counts as failed;
    - no row is written for the branch, and a row already captured stays current;
    - on a shared head name, one failed call is enough, and there is no override if that call always fails (row 17);
    - repeating the same command tries again, and a later plain run does so only in the cases row 18 gives;
    - what is lost if transcripts are deleted first.
  - § "Row status": the degraded statuses appear only on rows that earlier versions wrote, and `--force --pr N` is still the way to recapture one. The sentence saying that a degraded row exits 0 goes.
  - § "Write-time check failures", two edits:
    - The list of what exit 1 means gains this case, which applies whether or not a row was due.
    - One sentence says what a run that ends with the count line has completed. It must allow for a branch skipped after a failed call.
  - § "The re-record contract", two edits:
    - The third condition for an unforced re-record becomes that the run's `gh pr view` call gave a usable result.
    - The sentence that introduces the already-captured line must not cover a skip after a failed call. That run prints the new line instead and exits 1.
- `docs/transcript-analysis.md` § "pr-cost": the list of reasons that a completed `--record` run exits 1 gains this case.
- `docs/transcript-analysis-architecture.md`: the description of the pr-cost tests names the new test file.
- `CHANGELOG.md`: one entry under "Changed". It covers each of these:
  - no row is written, and repeating the command tries again;
  - the exit code changes from 0 to 1;
  - existing degraded rows stay as they are;
  - a ledger can also hold wrong rows with status `ok`, which this change does not repair: a row with zero columns, and on a shared head name a row with another PR's spend.
- `.claude/plans/automate-cost-ledger.md` § "Out of scope": what this PR leaves to later plans, so that they pick it up.
  - The open questions gain one for PR 3: whether an unattended run needs a limit on its total waiting time, since each branch whose call keeps failing can wait about 15 minutes on every run.
  - PR 5's entry says that the notice also covers a branch skipped after a failed `gh pr view` call.

  This edit goes in the commit that adds this plan file, before the `code-writer` dispatch. An uncommitted change to any plan file blocks later edits until `/plan-review` covers it.

**Reuse:**

- `_arrange_record_run`, `_run_record`, `_merged_pr`, `_ledger_rows` and `_all_accounts_summary_line` from `_pr_cost_helpers.py`.
- `_stub_merged_prs`, `_viewed_pr_numbers` and `_write_account_session` from `_pr_cost_record_helpers.py`.
- `_two_declared_roots` from `conftest.py`.

The estimate counts about 105 lines in `pr_cost.py`, 30 in the other two modules' comments, 195 for the new test file and its helpers, 60 for edits to existing tests, and 40 in the docs, changelog and size table. The test figure follows the size of PR 1's new test file, 220 lines for 12 tests.

Projected diff: about 430 changed lines.

## Verification

Commands, from `CLAUDE.md` § "Commands":

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/
```

No test runs `--record` against a real ledger or calls the real `gh`. Tests that fail a call use an auth-shaped error, which is not retried, or replace the sleep, so none waits.

**New tests:**

1. A sweep over two branches, where PR 1's call gives no usable result and PR 2's succeeds. The run writes only PR 2's row, prints the new line for PR 1 and exits 1.
   - The cases are a failed call, output that is not JSON, empty output, `null`, an object missing one requested field (once for each of the three), and an object with an empty object where one field's list belongs.
   - The empty and `null` cases return exactly empty stdout and exactly `null`, with exit 0.
   - `gh`'s stderr carries a marker in every case. Its stdout carries one too, except in the empty and `null` cases. The run prints the marker nowhere.
   - The branch has a distinctive name. Neither that name nor the owner/repo value appears in stdout or stderr.
   - Every case except the failed call asserts the new line that gives the cause.
   - Every case asserts that each call's `--json` value names exactly the three fields, which the test spells out itself.
2. After such a run, a plain run whose calls all succeed records PR 1 with status `ok` and its real commit count, leaves PR 2's row unchanged and does not exit 1.
3. Two PRs share a head name. The older PR's call fails and the newer PR's succeeds. The run writes no row and exits 1. With the failing PR listed first, the run makes one call. With it listed second, the run makes two. In both orders the new line names the older PR, not the newer one that the branch would resolve to.
4. `--pr 1` with a failed call prints the new line and exits 1. With no captured row, no ledger file is created. With `--force` over a captured `ok` row, the ledger file is unchanged.
5. Under `--all-accounts`, the first account's only PR has a failed call and the second account's PR succeeds. The second account's row is written, the summary line counts one recorded and one skipped, and the run exits 1.
6. A call returns an object whose three fields are all `null`. The run writes an `ok` row with zero commit and review counts and does not exit 1 (row 7).

**Changed tests:**

- The three failure tests in `test_transcript_pr_cost_gh.py` cover a rate limit, an auth failure and a `GH_HOST` mismatch. Each asserts exit 1, no ledger file and the new line.
- The renamed test in `TestUnforcedReRecordUnderAnOlderRule` asserts exit 1, the new line, an unchanged ledger and no second transcript scan.

**Prove each test can fail:**

- Write the tests first. Every changed test and every new test except test 6 must fail on the unchanged `pr_cost.py`. Test 6 passes there, because it pins behavior that stays.
- Confirm five details with a temporary edit to the finished code:
  - Test 1's `--json` assertion fails when one field is dropped from the shared name.
  - Test 6 fails when the check refuses a `null` field.
  - Test 3 fails when the loop skips a branch only if the resolved PR's own call failed.
  - Test 3's call count fails when the helper goes on calling after a failure.
  - Test 5 fails when the run exits at the first failed call.

**Existing tests that must pass unchanged:** all of `test_transcript_pr_cost_enrichment_order.py`, which pins which PRs get a call.

## Out of scope

- **Degraded rows already in a ledger.** A plain run still skips them as captured, except under the round-rule exception in `docs/pr-cost.md` § "The re-record contract". `--force --pr N` recaptures one. Replacing them automatically would recompute old figures from whatever transcripts survive, and the append is permanent. No new ones appear, so this is not a periodic manual step.
- **Wrong rows already in a ledger with status `ok`.** Earlier runs could write a row with zero columns (row 6) or put a branch's spend in another PR's row (row 5). This PR repairs neither, for the reason above. The changelog entry says that they can exist.
- **Rows with a failed `model_breakdown` or `review_rounds` cell.** The run still writes them and later runs still skip them. No `gh pr view` failure causes them. PR 5's notice in `.claude/plans/automate-cost-ledger.md` is what makes them visible in an unattended run.
- **A requested field that is present but `null`** (row 7).
- **The status parameter of `_reproduces_older_rule_row`.** Its callers now always pass `ok`, so its degraded branch goes unused. Removing it changes no behavior and touches about ten test calls, so it goes in its own small PR.
- **A time limit on a whole run.** The Approach leaves this question to PR 3's plan, under "Accepted costs". The series plan gains it as an open question.
- **An end-of-run list of the skipped branches.** A person at the terminal has one stderr line for each. An unattended run needs more, because read mode leaves out a shared head name (row 21). PR 5's notice covers that, and the series plan gains it.
