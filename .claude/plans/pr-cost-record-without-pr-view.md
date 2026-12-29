# Record PR cost without `gh pr view`

## Context

The goal of the three PRs in this plan (2b-A, 2b-B, 2b-C) is that `pr-cost --record` records a pull request's cost with no `gh pr view` call.

Ask: "Please do what that other session said" (carried from a handoff); "There shouldn't be anything with this repo that require a periodic manual action. Thats a defect" (carried from a handoff); "Yes, same hook (Recommended)" (carried from a handoff); "We can't have any silent failures and also we should be able to fix issues that cause these failures here." (carried from a handoff)

`pr-cost --record` calls `gh pr view` once per candidate PR. Since PR 2a, a failed or unusable call stops the run, so one PR whose call always fails blocks every PR after it on every plain run. A reply that GitHub cuts at 100 commits can also put a branch's spend in the wrong PR's row. No trigger may start an unattended run until this is gone. The intended outcome:

- A run records cost from the PR list and local transcripts alone.
- It leaves empty the seven columns that the call filled.
- On a branch name that several PRs share, it gives the row to the most recently merged one.

Series: the whole design is in `.claude/plans/automate-cost-ledger.md`. PR 1 and PR 2a are merged. Still to merge, in order:

- PR 2b-A removes the retry code in `gh_cli.py` (this branch).
- PR 2b-B makes the ledger accept empty cells.
- PR 2b-C records PR cost with no `gh pr view` call.
- PR 3 adds the runner, for the PR-cost ledger only.
- PR 4 has `cost-ledger` record closed weeks.
- PR 5 adds the failure notice.
- PR 6 adds the session-start hook that starts the runner and corrects the scheduled-caller docs.
- PR 7 adds the weekly ledger to the runner and hook.

This plan is for PR 2b-A, 2b-B and 2b-C, and PRs 3 to 7 follow them. PR 2b's requirements are the section of that name in the series plan, where row numbers are rows of `.claude/plans/pr-cost-gh-failure.md`.

## Approach

`pr-cost --record` builds each row from the PR lookup and the local transcripts, and makes no `gh pr view` call. It leaves the seven columns that the call filled empty, and on a branch name that several PRs share it records the most recently merged one or warns and exits 1.

The work ships as three PRs, merged in this order. Each branch starts from the default branch after the PR before it has merged, and each PR leaves the test suite passing on its own. This branch ships PR 2b-A and carries this plan file for all three.

- PR 2b-C alone meets the goal. After PR 2b-A and PR 2b-B, a run still calls `gh pr view`, so no trigger may land before PR 2b-C merges.
- PR 2b-C must not merge before PR 2b-B. It writes empty cells that only PR 2b-B's parser accepts.

**PR 2b-A: remove the retry code in `gh_cli.py`.** Every caller already asks for one try, so nothing that a user sees changes except the attempt count in the failure line. The `gh pr view` call goes through the renamed function until PR 2b-C removes it.

- `_gh_call_with_backoff` becomes a single call with no loop, no wait and no `max_attempts`. It is renamed `_gh_call`, because the old name would no longer be true. It still returns the payload and status that `period_cost.py` maps to its failure kinds.
- The line for a rate-limit or network failure keeps the command, the call's label and the kind, and loses the attempt count.
- The retry constants, the parser for GitHub's retry-after text, the `time` import and `_gh_pr_list`'s `max_attempts` go. So do `_PR_LIST_MAX_ATTEMPTS` in `period_cost.py` and the `recorded_sleeps` test fixture. `period_cost.py` keeps a comment that says why a failed list call is not retried.

**PR 2b-B: the ledger accepts an empty cell in the seven columns.** Nothing writes one in this PR, because every new row still takes all seven values from the `gh pr view` reply.

- `pr_cost_ledger.py` holds one tuple naming the seven: `commit_count`, `review_comment_count`, `distinct_top_level_dirs`, `distinct_file_extensions`, `tests_changed`, `plan_file_added` and `risk_surface_flag`. The parser reads an empty cell there as `None`, and the formatter writes `None` there as an empty cell. Today it writes a missing boolean as `false`. A stored `0` or `false` is a value and is written back as it is.
- The header does not change. Every other integer column still refuses an empty cell, and a malformed value in the seven is still refused.
- A later `--record` rewrites the whole ledger file, so the formatter must write an empty cell back empty. That is what lets PR 2b-C be reverted alone.
- `routing-study` run files carry ledger rows between machines, so `_STUDY_REVISION` goes up by one. A checkout without this PR then refuses such a file with the message that says to run every machine at the same commit. Without the change it would say to copy the file again, which cannot help (row 25). The change belongs here, so that reverting PR 2b-C keeps it.

**PR 2b-C: remove the call.**

- **Which PR gets the row.** `_resolve_branch_pr` takes the branch's merged PRs and returns the joinable one with the latest `mergedAt`. The higher number wins a tie, so the "ambiguous" outcome goes. The grade is:
  - `medium` when one merged PR used the name.
  - `low` when more than one did, a cross-repository PR included, as today. That keeps a name shared with a fork out of `review-cost-by-size`.
  - never `high`, which stays only on older rows.
- **One skip check.** The two skip checks become one, after the pick, because the pick now costs nothing. `_skip_unrecordable_pr` and `_reproduces_older_rule_row` lose their status argument. The `--all-accounts --pr N` skip for an account with no activity on the branch moves ahead of that check, so an account with nothing to lose prints no warning.
- **When a shared name's row is written.** After the write succeeds, the run prints a line. It says that several PRs share the name, which PR got the row, and that the row holds all of the branch's local spend. A skipped or refused PR prints no such line, and neither does a name shared only with a fork.
- **When a shared name's newest PR merged too recently.** A warning replaces the plain too-recent line. It says that the cost of the shared name is not recorded in this run and can be lost. It prints whether or not any PR on the name already has a row.
  - A name counts as shared here only when more than one joinable PR used it. The grade also counts cross-repository PRs, but a fork's author picks that name and must not be able to change this run's exit code.
  - A single-account `--pr N` run exits 1 there.
  - Any other run finishes its other branches and accounts, prints a closing line that gives the reason, and exits 1. That joins the exit condition that already ends `_pr_cost_report`. The closing line comes after the `--all-accounts` summary and before the count line for failed cells, which stays last.
  - A sole joinable PR that merged too recently keeps today's line and exit code. A single-account `--pr N` run refuses and exits 1, and any other run skips the PR and exits 0.
- **What the new lines may show.** The row line, the warning and the closing line give PR numbers. They give no repository, host or branch value and nothing else that `gh` printed. The redacted branch label printed just before says which branch it is.
- **The seven values.** `_new_pr_cost_row` takes the superseded row that was read under the lock, in place of the enrichment, the status, both globs and the `supersedes` string. It copies the seven values from an `ok` row, forced or not, and an empty cell copies as empty. Over a degraded row, or with no earlier row, it leaves them empty.
- **Flags.** `--plan-file-glob` and `--risk-surface-glob` go, and passing either exits 2.
- **Test double.** The fake `gh` and `git` runner loses its `gh pr view` and `git cat-file` answers. It raises on an unknown command, so every `--record` test then proves that neither command runs.

**Reverting.** To recover from a defect, turn `pr_cost_recording` off, then fix forward or revert PR 2b-C. PR 2b-B must stay, because once a run has written an empty cell, a checkout without PR 2b-B refuses the whole ledger. PR 2b-C's docs and changelog entry say so. They name each change by what it does, because these PR names mean nothing outside this plan.

The run that writes a ledger's first empty cell prints no notice for older checkouts. Such a checkout's own refusal is loud, the docs list its message, and any checkout updated since PR 2b-B reads the cell.

**Accepted costs**, which PR 2b-C's docs state:

- The commit, review and file data is lost if access to a repository is lost before someone fetches it.
- A late recording still understates.
- The newest PR on a reused name can be the wrong owner.
- A shared name whose newest PR is always too recent gets no row until merges on it pause, and every plain run that reaches it exits 1.
- `--pr N` on a shared name records the newest PR on the name, which may not be N. The row line names it.
- The first run after this change can add a row for a shared name whose earlier row went to another PR. Each row on one shared name holds all the spend seen so far, and neither the ledger nor an export says which rows share a name. A total that leaves out `low` rows avoids the double count (row 26), and it misses the spend that only those rows hold.

**Set aside:**

- Shipping PR 2b-B and PR 2b-C as one PR, because reverting that PR would also remove the parser that reads the empty cells.
- Zeros with a degraded status, because they read as measurements.
- A new status value, because it breaks an older checkout just as an empty cell does.
- Dropping the columns, because existing rows hold values in them.
- Calling `gh pr view` only for shared names, because it keeps all the failure handling for a guess graded `low`.
- Giving a shared name's row to the newest PR past the as-of window, because the row would include the unfinished newer PR's spend.
- Leaving the four fingerprint columns out for every row of a combined export when any row lacks them, as the series plan says. Every later combine would then also match older rows on less than they hold.

**Assumption ledger**

Root: a `--record` run depends on one `gh pr view` call per candidate PR. A failed call stops every plain run at that PR, and a reply cut at 100 commits can put spend in the wrong PR's row.

Givens:

- `gh` can be missing, signed out, rate-limited or slow. GitHub and each consumer's machine own that.
- Claude Code deletes a transcript once it passes `cleanupPeriodDays`. The vendor imposes it.
- Ledgers on consumers' machines already hold degraded rows and rows with values in the seven columns. Each consumer owns that data.

Rows:

1. No `--record` run calls `gh pr view`, for a branch with one PR or for a shared head name. `[verified: .claude/plans/pr-cost-gh-failure.md rows 24 and 41, which quote the engineer]` anchors: root
2. On a shared head name, the most recently merged PR gets the row. `[verified: .claude/plans/pr-cost-gh-failure.md row 41, which quotes the engineer]` anchors: row1
3. When that PR merged too recently to record, the run warns and exits 1. The engineer does not allow shared names as a convention, so nothing more is built for them. `[verified: .claude/plans/pr-cost-gh-failure.md row 50, which quotes the engineer]` anchors: row2
4. The warning says that the cost is not recorded and can be lost. That wording was the earlier session's option description, not the engineer's. `[verified: .claude/plans/pr-cost-gh-failure.md row 51]` anchors: row3
5. The PR lookup already returns each PR's number, `mergedAt`, cross-repository flag and sizes, so the pick and the size columns need no other call. `[verified: gh_cli.py _GH_LOOKUP_PR_FIELDS]` anchors: row1
6. Only the seven columns come from the `gh pr view` reply. `[verified: pr_cost.py _new_pr_cost_row]` anchors: row1
7. No code acts on the values of the seven. The parser, the formatter and `pr-cost-export` pass them through. `[verified: .claude/plans/pr-cost-gh-failure.md row 27; pr_cost_export.py _pr_cost_export_rows]` anchors: row6 — superseded by row25: that only these three pass the seven through
8. A checkout without Part B refuses the whole ledger at the first empty cell, as `line N: non-numeric commit_count`. `[verified: pr_cost_ledger.py, the integer check in the row parser; .claude/plans/pr-cost-gh-failure.md row 36]` anchors: row6
9. The parser refuses an unknown status, and existing ledgers hold degraded rows, so the degraded values stay in the vocabulary. `[verified: .claude/plans/pr-cost-gh-failure.md row 11]` anchors: root
10. A plain `--record` can supersede a captured row after the review-round rule changes, so copying the seven values must not depend on `--force`. `[verified: pr_cost.py _reproduces_older_rule_row; .claude/plans/pr-cost-gh-failure.md row 37]` anchors: row6
11. `_pr_cost_report` reads the latest row for the PR again under the ledger lock, just before it builds the new row. The seven values come from that read, so a row landed by another run after the first read is the one copied. `[verified: pr_cost.py _pr_cost_report]` anchors: row10
12. The skip check after the calls exists only because the pick needed the calls. `[verified: pr_cost.py _pr_cost_report, the comment on the first check and the length test beside it]` anchors: row1
13. Today a same-repository PR that shares its name with a cross-repository PR is recorded at `low`, and `review-cost-by-size` leaves `low` rows out. `[verified: pr_cost.py _pr_cost_report; .claude/plans/pr-cost-gh-failure.md row 29]` anchors: row2
14. No caller of `_gh_call_with_backoff` retries. All of them pass one try. `[verified: pr_cost.py _gh_pr_view_enrichment; the three calls in gh_cli.py; period_cost.py _PR_LIST_MAX_ATTEMPTS]` anchors: root
15. `gh pr view --json commits,files` stops at 100 of each and exits 0. `[unverified]` anchors: root — superseded by row20: that the limit of 100 is unverified
16. GitHub's own API also limits the commits and files it lists for one PR. The session looks up both limits on docs.github.com before `code-writer` starts Part C, and the docs give them with that source. `[unverified]` anchors: row1 — superseded by row21: that the commit limit is still to be looked up
17. PR 2a changed 2,769 lines outside its plan files, against a plan figure of about 1,720. `[verified: git show --shortstat 36b0af65, leaving out .claude/plans]` anchors: root
18. PR 2b ships as three PRs. The question gave a total of about 2,500 changed lines and said that no split gets every PR under 400. `[engineer-verified: "Three PRs (Recommended)"]` anchors: root
19. The three PRs, in order, are PR 2b-A (the retry code), PR 2b-B (the empty cells) and PR 2b-C (the call). Rows above call them Parts A, B and C. This content and order were the session's option description, not the engineer's words. `[unverified]` anchors: row18
20. `gh` asks GitHub for a PR's first 100 commits and first 100 files, and its source requests no later page of either. `[verified: the query text in the installed gh binary; pkg/cmd/pr/shared/finder.go on cli/cli trunk, read by the session's lookup]` anchors: root
21. GitHub's REST API "Lists a maximum of 250 commits for a pull request." `[verified: docs.github.com/en/rest/pulls/pulls, "List commits on a pull request", read by the session's lookup]` anchors: row1
22. GitHub's REST API lists at most 3,000 files for one PR. The lookup got this from a model's summary, not from the page's own words. The session reads it on the page before PR 2b-C's docs state it. If the page does not say it, the docs leave it out. `[unverified]` anchors: row1
23. Reverting PR 2b-C alone leaves a checkout that reads every ledger and rewrites empty cells as empty. PR 2b-B's test 5 and PR 2b-C's live check 3 test this. `[unverified]` anchors: row8
24. PR 2b-A, the removal of the unused retry and wait code, stays in this plan's scope. `[engineer-verified: "Keep it (Recommended)"]` anchors: root
25. A `routing-study` run file also carries the seven cells, and another machine reads them back with the ledger parser. A row that does not parse is refused with advice to copy the file again. A different study revision is refused with advice to run every machine at the same commit. `[verified: routing_study.py _run_file_text, _parse_pool_row, _parse_pool_bytes, _POOL_FORMAT_REFUSAL]` anchors: row8
26. Per ledger and machine, a head name gets a row above `low` for at most one PR: the one recorded while no other merged PR had used the name. A row written from a PR list cut at 1,000 can break this. `[verified: pr_cost.py _pr_cost_report, the grade set when several PRs match; docs/pr-cost.md § "Upgrading an existing ledger"]` anchors: row2
27. `claude/.claude/scripts/tests/test_transcript_pr_cost_capture_scope.py` joins this plan's Critical files, in PR 2b-A, to share the not-found kind text. `[engineer-verified: "Add it (Recommended)"]` anchors: root
28. PR 2b-C also fixes what PR 2b-A's review left open: text that still describes the removed retry code or restates the code, and a missing test for a failed cell and a too-recent shared name in one run. `period_cost.py` and `test_transcript_gh_cli.py` join PR 2b-C's Critical files for the text edits. A handoff from an earlier session carries the engineer's two answers, each the label "Yes, fix in 2b-C (Recommended)". One covers the stale test name, its class docstring and the "retry-exhaustion" docstring, and the other covers the rest. What each answer covers comes from its question, not from the engineer's words. `[unverified]` anchors: root
29. The text cleanups and the missing test of row 28, with the two files they add, stay in this plan's scope. `[engineer-verified: "Keep both (Recommended)"]` anchors: root
30. `claude/.claude/scripts/tests/_pr_cost_helpers.py` joins this plan's Critical files, in PR 2b-B, to hold the seven column names that the tests spell out. `[engineer-verified: "Add it and move (Recommended)"]` anchors: root

## Critical files

Code paths are under `claude/.claude/scripts/transcript_analysis/`, and test paths are under `claude/.claude/scripts/tests/`. Each list is one PR's own file limit.

**PR 2b-A**

- Code:
  - `gh_cli.py`: the retry removal and the rename. The module docstring and the comments and docstrings that describe backoff, a retry budget or attempts change with it.
  - `period_cost.py`: drops `_PR_LIST_MAX_ATTEMPTS` and the argument. The comment that stays no longer names a removed constant.
  - `pr_cost.py`: only the renamed call and its dropped argument.
- Tests:
  - `test_transcript_gh_cli.py`: the retry tests go, and test 1 takes their place. The timeout, environment and other message tests move to the new name.
  - `test_transcript_period_cost.py`: two calls drop `max_attempts`.
  - `_gh_lookup_helpers.py` and `test_transcript_pr_cost_capture_scope.py`: the not-found kind text is defined once and shared.
  - `_gh_lookup_helpers.py`, `test_transcript_workstream_cost.py` and `test_transcript_pr_cost_gh.py`: the `recorded_sleeps` fixture and its uses go. The `gh pr view` failure tests otherwise stay until PR 2b-C.
- Docs and table:
  - `docs/transcript-analysis.md`: the `period-cost` line that gives a shared retry budget as its reason.
  - `docs/transcript-analysis-architecture.md`: the `gh_cli.py` entry.
  - `code-file-size-exceptions.toml`: the ceilings of the listed files whose line count changes, and the seam text of `test_transcript_gh_cli.py`.
- `CHANGELOG.md` is not touched. The one visible change is the attempt count in a failure line, and the unreleased text already says that a failed call is not retried.

**PR 2b-B**

- Code:
  - `pr_cost_ledger.py`: the tuple, the parser and the formatter. It has 830 lines, so it needs no size-table row.
  - `routing_study.py`: the study revision.
- Tests:
  - `test_transcript_pr_cost_ledger_uncollected_columns.py`, new: the parser, the formatter and a rewrite of the file.
  - `test_transcript_pr_cost_export_uncollected_columns.py`, new: exporting an empty cell. `test_transcript_pr_cost_export.py` is 34 lines below the limit.
  - `_routing_study_helpers.py`: the revision that the tests spell out.
  - `_pr_cost_helpers.py`: the seven column names that the tests spell out (row 30).
  - `test_transcript_routing_study.py`: a run file whose row has the seven cells empty.
  - `test_transcript_package_module_prefixes.py`: `TEST_FILES` gains the two new files.
- Docs:
  - `docs/pr-cost.md` § "Schema": an empty cell in the seven columns means that the value was not collected.
  - `docs/transcript-analysis-architecture.md`: the test-file list.
  - `CHANGELOG.md`, under `[Unreleased]`: an entry that PR 2b-C leaves as it is. It says:
    - The ledger accepts an empty cell in the seven columns, and this change makes no command write one.
    - Every machine needs this change before a pooled `routing-study` run, because run files from the two sides refuse each other.

**PR 2b-C**

- Code:
  - `pr_cost.py`:
    - These go: `_gh_pr_view_enrichment`, `_local_git_object_exists_batch`, `_pr_cost_sha_overlap`, `_pr_cost_plan_slug_from_files`, `_pr_cost_join_corroborated`, `_top_level_dir`, `_pr_cost_mechanical_proxies`, their constants and unused imports, and both flags.
    - These change: `_resolve_branch_pr`, `_skip_unrecordable_pr`, `_reproduces_older_rule_row`, `_new_pr_cost_row`, `_pr_cost_report`, the subcommand's help text and the module docstring.
    - The `_print_pr_cost_uncaptured` docstring no longer leaves a shared name to a manual audit.
  - `pr_cost_ledger.py`: only these comments, which then say what new rows hold and what only older rows hold:
    - the status and join-confidence comments;
    - the two comments in the frozen column tuple above `additions` and `distinct_top_level_dirs`. The second no longer calls the proxies configurable. The column order stays.
  - `gh_cli.py`: `_pr_cost_abort_on_gh_failure` loses `doc_pointer`, which only the removed call passes. The `_gh_host_qualified_repo` docstring no longer speaks for `pr-cost`, which stops using it. Two more sites change for row 28:
    - The module docstring loses "single-try", which contrasts the call with retry code that is gone.
    - The comment on `_GH_HOST_MISMATCH_ERROR_RE` loses "so it is its own kind rather than a network failure", which restates `_classify_gh_error`. It still says that the mismatch is in the local shell configuration.
  - `period_cost.py`: only the comment above the `_gh_pr_list` call in `_fetch_pr_lists` (row 28). Its first sentence, "A failed list call is reported, not retried.", goes. The comment still says why the call is not retried.
  - `ledger_rounds.py`: the `select_ledger_prs` docstring explains a degraded status by the call. The behavior stays.
- Tests:
  - `_pr_cost_helpers.py`: the test double and the two glob arguments of `_pr_cost_args`. The docstring of the double, `_fake_pr_cost_subprocess_run`, loses "retry-exhaustion", because no `gh` call retries (row 28).
  - `test_transcript_gh_cli.py`: only these comment, docstring and name edits (row 28). No assertion changes.
    - The module docstring loses "single-try".
    - The `_stub_failing_gh` docstring goes, because it restates the stub's code.
    - The `TestGhCallStderrMessages` docstring no longer says that a failure line explains why there is no retry.
    - `test_auth_failure_prints_not_retrying_message` gets a name for what it asserts: the line gives the failure kind and nothing more.
  - `_pr_cost_record_helpers.py`: the two `gh pr view` helpers go, and the shared-name lines' expected text goes in. `_fail_check_on_calls` moves here from `test_transcript_pr_cost.py`, so that file and `test_transcript_pr_cost_pr_selection.py` get a failed cell from one definition.
  - `test_transcript_pr_cost_gh.py`: `TestPrCostFailedGhPrViewStopsTheRun` goes, and the two pinning classes keep only their other calls.
  - `test_transcript_pr_cost_enrichment_order.py` is renamed `test_transcript_pr_cost_pr_selection.py`: which PR gets the row, which are skipped, and shared names.
  - `test_transcript_pr_cost_uncollected_columns.py`, new: what `--record` copies or leaves empty.
  - `test_transcript_pr_cost.py`:
    - The tie-break, join-confidence, corroboration and proxy classes go or shrink.
    - `TestPrCostBranchRedactionJoinIntegrity` stays. It moves to the new signatures and still asserts that the row holds the scrubbed `head_branch`.
    - `_row_from_agg` drops the removed arguments of `_new_pr_cost_row`.
    - The status argument goes from `TestReproducesOlderRuleRow`.
  - `test_transcript_pr_cost_capture_scope.py`:
    - The fork-share tests lose their `gh pr view` assertions. The one that asserts no "ambiguous branch-to-PR match" line loses that assertion too, because no code prints it any more.
    - Three tests outside that class also use the removed `gh pr view` helpers: the missing-size, two-uncaptured-PRs and off-branch-account tests. They keep their other assertions.
    - The removed-flag test joins the subparser class.
  - `test_transcript_package_module_prefixes.py`: `TEST_FILES` gains the new file and the new name.
- Docs, skills and table:
  - `docs/pr-cost.md`:
    - The opening sentence: a new row joins cost against PR size only.
    - § "Schema":
      - A new row leaves the seven columns empty.
      - `review_comment_count` holds the number of reviews.
      - An older `ok` row can hold zeros, counts cut at 100 or another PR's spend.
    - § "Write-time check failures": the list of what exit 1 means gains a run that finished its other branches and left a shared name unrecorded. A run that ends with the count line can also have left one.
    - § "Upgrading an existing ledger":
      - An older checkout refuses an empty cell as `line N: non-numeric commit_count`. That message can mean an old checkout, not a damaged ledger.
      - The fix is to update that checkout, never to fill the cell by hand.
      - The recovery under **Reverting** above.
    - § "Data", where `review-cost-by-size` and `routing-study` send a reader of that message: a pointer to its entry in § "Upgrading an existing ledger".
    - § "Join confidence" and § "`--record`'s capture": the new pick, grades, warning and exit 1. The passages on how a failing `gh pr view` call blocks later PRs go.
    - § "Join confidence" also says how a dollar or token total treats `low` rows. § "Comparing rows across rate stamps" and § "Combining exports" point to it where they describe a total.
      - The total leaves them out, as `review-cost-by-size` does, and says how many it left out.
      - A total that keeps them says that it can be overstated, because nothing shows which rows overlap.
    - § "Row status" and § "The re-record contract":
      - The seven values are copied, not recomputed.
      - A re-capture over a degraded row writes an `ok` row that leaves the seven empty. Neither section still says or implies that a re-capture restores what a degraded row lacks.
    - § "Default (read) output": the listing still omits a shared name, and `--record` records its newest PR. The text no longer sends such a name to a manual audit.
    - § "Redacted cross-account export", the paragraph on filtering degraded rows:
      - An `ok` row can lack the seven values.
      - An empty cell means unknown, not zero or false.
      - The rows that hold values are not a random sample of PRs, because holding them depends on when the PR was first recorded.
    - § "Combining exports", the match:
      - Rows that hold the four fingerprint columns are compared with each other on all eight fields, as today.
      - A row that leaves the four empty is compared on the other four fields. It joins the rows that share those values only when they are at most one PR and each input/account group holds at most one of them, this row included. Otherwise it is a collision and stays unmerged.
      - Matching on four fields makes both a false merge and a missed duplicate more likely.
    - § "Combining exports", a total or share over the seven:
      - It takes one value per matched PR and column, from that PR's latest `ok` row that holds one. A row that Layer 1 dropped can supply it. Layer 1's tie rule settles a same-date tie.
      - It says how many PRs had a value and how many had none.
    - Where GitHub keeps the commit, review and file data, that no command here fetches it, and the limits in rows 20 to 22.
    - The accepted costs above, and every remaining passage that describes the call or its flags.
  - `docs/transcript-analysis.md`: the `pr-cost` purpose, exit-1 list and flags, and the `review-cost-by-size` line on degraded status. The `period-cost` line on its one attempt loses "and never sleeps" (row 28).
  - `docs/transcript-analysis-architecture.md`: the `pr_cost.py` entry and the test-file list. The `gh_cli.py` entry loses "single-try" (row 28).
  - `CHANGELOG.md`, under `[Unreleased]`:
    - An entry covers:
      - the cells that new rows leave empty, and the message an older checkout then prints;
      - that no new or re-recorded row is graded `high`;
      - the shared-name rule and its exit 1;
      - that the first run can add a permanent row for a shared name whose earlier row went to another PR, holding spend already counted;
      - the removed flags;
      - the recovery under **Reverting** above.
    - Text about calling `gh pr view` less often, stopping on its failure and skipping it for a rule-2 row goes if it is still unreleased.
  - `claude-skills/skills/transcript-analysis/SKILL.md`: the `pr-cost` table row no longer promises rework and review-surface data.
  - `claude-skills/skills/review-loop-cost-audit/SKILL.md`: the parenthetical that ties a default glob to `--plan-file-glob` goes.
  - `code-file-size-exceptions.toml`: the ceilings of the listed files whose line count changes, and the seam text that names removed code. A file that falls to 1,000 lines or fewer loses its row.

Reuse instead of rewriting:

- In PR 2b-B:
  - `_sample_pr_cost_row`, `_current_ledger_text_with_cell` and `_export_ledger_rows` for test setup.
  - `_kept_row`, `_pool_text` and `_labelled_line` for the run-file test.
  - `_write_pr_cost_ledger_file` for the rewrite test.
- In PR 2b-C:
  - `_append_pr_cost_ledger_row` and `_write_pr_cost_ledger_file` for the write.
  - `_latest_pr_cost_row` for the superseded row.
  - `_assert_nothing_distinctive_printed` for the redaction test.
  - `_arrange_record_run`, `_run_record`, `_stub_merged_prs` and `_sample_pr_cost_row` for test setup.
  - `_write_ledger_row_on_lock_acquire` for the row that lands between the two reads.
  - `_fail_check_on_calls` and `_COUNT_LINE_STEM` for the failed-cell run under test 13.

Dispatch: one `code-writer` per PR, on that PR's own branch. In PR 2b-C, the session edits the two skills itself and runs `/skill-review` on them.

Projected diff: PR 2b-A about 700 changed lines, PR 2b-B about 320 and PR 2b-C about 1,850, so about 2,870 in all. PR 2b-A's figure comes from counting the test and code lines it removes or edits, and it was about 500 when the engineer chose the split (row 18). The other two are estimates that allow for added tests, given how far PR 2a overran its own figure (row 17).

## Verification

Each PR runs these commands from its own worktree root, with output sent to a file:

- `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`
- `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`

Each PR also proves that its tests can fail. Its "Break it" list names changes to make in a scratch state. See the named test fail after each one, then undo it.

Every live check runs `python3 <worktree>/claude/.claude/scripts/transcript-analysis.py`, with the literal path of the worktree that the step names. The copy under `~/.claude/scripts/` belongs to the stowed checkout, so it would not test the change. Live-check output holds one account's figures, so none of it goes in a PR.

**PR 2b-A**

Tests:

1. Each `gh` failure kind, a rate limit with a retry-after value included, makes exactly one `gh` call and returns its status. This holds for the shared call and for `_gh_pr_list`. For a network failure and for a rate limit, the test compares the whole of stderr, not the start of a line.

Break it:

- Add a second try to `_gh_call` (test 1).
- Drop the kind from the end of the failure line (test 1).

Search check: `backoff`, `max_attempts`, `recorded_sleeps` and `_PR_LIST_MAX_ATTEMPTS` appear nowhere in `transcript_analysis/`, `claude/.claude/scripts/tests/` or `docs/transcript-analysis-architecture.md`.

Live check before the PR opens: read-mode `pr-cost`, run with the PR worktree's script on this repository, exits 0, so the repository check and the PR lookup work through `_gh_call`.

**PR 2b-B**

Tests:

2. The seven columns, spelled out in the test instead of read from the tuple:
   - Each one reads empty as `None` and writes back empty.
   - `0` in the four integer columns and `False` in the three booleans write as `0` and `false`, and read back as those values.
3. An empty cell in every other integer column is still refused, and so is a malformed value in each of the seven.
4. The other two writers pass through a row whose seven cells are empty:
   - `pr-cost-export` writes the seven cells empty.
   - A `routing-study` run file that holds the row reads back through `--pool` with the seven still empty. Its first line carries the raised study revision.
5. A ledger file holds a row whose seven cells are empty and a row with real zeros and `false` in them. Rewriting it with a new full row added succeeds. In the file, the empty cells are still empty and the zeros still read `0` and `false`.

Break it:

- Drop one name from the tuple (test 2).
- Write a zero or `False` in the seven as an empty cell (tests 2 and 5).
- Put the study revision back (test 4).
- Write `None` in a boolean column as `false` again (test 5).

**PR 2b-C**

Tests:

6. A new PR's row holds seven empty cells, status `ok` and grade `medium`.
7. What a re-record copies, both under `--force` and under the older-rule exception:
   - Over an `ok` row with values, it copies each into its own column. The four integers differ from each other and one is `0`. Two sets of booleans, each with a `False`, give every pair of boolean columns different values at least once.
   - Over an `ok` row whose seven cells are empty, all seven stay empty.
   - Over a degraded row, the seven are empty.
8. A row that lands after the first read and before the lock is the one whose values are copied.
9. On a shared name the newest PR wins in either listing order, and the higher number wins a tie. The row is `low`.
10. The shared-name row line prints when the row is written. It does not print for a captured PR, a refused `--force`, a name shared only with a fork, or a ledger write that is refused.
11. `--pr N`, where N is an older PR on a shared name, records the newest PR and names it.
12. A shared name whose newest PR is too recent, with and without a row for an older PR. The shared name sorts before another recordable branch, so that branch is processed after the warning.
    - The warning prints, and the plain too-recent line for that name does not.
    - No row is written for that name, and the later branch is still recorded.
    - The closing line prints and the run exits 1.
13. The same case in other runs:
    - Single-account `--pr N` exits 1 at once.
    - Under `--all-accounts`, with the affected account first, a later account still records its row. The run then prints its summary and exits 1.
    - Under `--all-accounts --pr N`, an account with no activity on the branch prints no warning.
    - A run without `--pr` also records another branch's row with a failed cell. The closing line and the count line both print, the count line is last, and the run exits 1. This run stays separate from test 12, because a failed cell exits 1 by itself and would hide a shared name that does not.
14. A sole joinable PR that is too recent, both alone on its name and sharing it with a merged cross-repository PR:
    - A run without `--pr` prints the plain skip line, no warning and no closing line, and exits 0.
    - A single-account `--pr N` run prints the plain refusal line and exits 1.
15. The row line, the warning and the closing line print no distinctive repository, host, branch or `gh` value.
16. Each removed flag exits 2.
17. A `--record` run's `gh` calls are only the sign-in check, the repository check and the PR lookup.

Break it:

- Copy an empty cell as `0` or `False`, or a zero as empty (test 7).
- Copy the seven values from the first read instead of the locked one (test 8).
- Pick the oldest PR (test 9).
- Print the row line just before the write (test 10).
- Leave the shared-name case out of the final exit condition (test 12).
- Stop the branch loop at the warning (test 12).
- Reset the shared-name exit flag for each account (test 13).
- Exit at the closing line, before the count line (test 13).
- Count cross-repository PRs toward the warning (test 14).
- Put the branch name in the warning (test 15).

Search check: `gh pr view`, `plan-file-glob`, `risk-surface-glob`, `enrichment`, `doc_pointer`, `rework` and `manual audit` appear nowhere in `transcript_analysis/`, the pr-cost tests, the pr-cost doc passages or the two skills, apart from dated records and text that says one of these:

- what older rows hold
- where the data can be fetched
- that the flags were removed
- that a branch with no matching merged PR needs a manual audit

`single-try` and `and never sleeps` appear nowhere in `gh_cli.py`, `test_transcript_gh_cli.py`, `docs/transcript-analysis.md` or `docs/transcript-analysis-architecture.md`, with no exception.

Live check before the PR opens, run by the session on an opted-in account:

1. Run `pr-cost --record` with the PR worktree's script and with `PR_COST_LEDGER_PATH` naming a file that does not exist yet in a fresh `mktemp -d` directory. It records at least one row, which steps 3 and 4 need, and exits 0, or exits 1 with a reason that this plan or the docs name.
2. Read mode on that file with the PR worktree's script exits 0.
3. Read mode on that file with the script in a temporary worktree at the branch's merge-base also exits 0. That checkout has PR 2b-B but not PR 2b-C, which is what a revert of PR 2b-C leaves (row 23).
4. Read mode on that file with the script in a temporary worktree at the commit just before PR 2b-B merged refuses it with `non-numeric commit_count`, which confirms row 8.

## Out of scope

- A command that fetches commit, review or file data from GitHub for a study.
- Repairing rows already written, including zeros, counts cut at 100 and rows that hold another PR's spend.
- Splitting a shared name's spend between its PRs, and listing shared names among read mode's uncaptured PRs.
- Removing the degraded statuses, the `high` grade or any of the seven columns.
- Any unattended run, trigger or failure notice. PRs 3 to 7 of the series add them.
- `.claude/plans/automate-cost-ledger.md`, which still describes PR 2b as one PR. Its own PR has merged, so it stays as written.
- Dated records that describe the old call, such as case studies and `docs/reports/`.
