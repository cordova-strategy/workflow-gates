# Look up each local branch's PR instead of listing every PR

## Context

The goal of this PR is that `pr-cost --record` finds the PR for each local branch without listing the repository's whole PR history, and says so when it cannot. It is the first of two PRs that make up PR 2 of the series in `.claude/plans/automate-cost-ledger.md`. The second removes the `gh pr view` call, so that `--record` never loses or misrecords a PR's cost without saying so. This PR also makes `pr-link` report empty `gh pr list` output instead of showing a branch as having no PR.

Ask: "Please do what that other session said" [engineer-confirmed] (typed; the other session's message asked for /plan-it to make `pr-cost --record` automatic) (carried from a handoff); "There shouldn't be anything with this repo that require a periodic manual action. Thats a defect" [engineer-confirmed] (relayed by that session; accepted by label "Yes, that's mine" to "Did you say this?") (carried from a handoff); "We can't have any silent failures and also we should be able to fix issues that cause these failures here." (typed in the session that wrote this plan)

Today `pr-cost --record` calls `gh pr view` to fill seven columns about a PR's commits, reviews and files. That call can fail, and it can also exit 0 with incomplete data: `gh` returns at most 100 commits and 100 files. Either way the run writes a row that later runs skip as captured. The run also starts by listing merged PRs in one `gh pr list` call that stops at 1,000 without saying so, and a hung call is retried five times at 90 s each, with waits between. No automatic run may land before these are fixed. GitHub keeps a merged PR's commits, reviews and files, while transcripts age out, so only the figures from transcripts have to be captured when a row is written. In this PR, a failed or unusable `gh pr view` call stops the run with no row for that PR. Until the second PR merges, a reply cut at 100 commits or files still behaves as it does today.

## Approach

With this PR, `pr-cost` asks GitHub only about the branches that have local sessions, 20 names in one request, instead of listing the repository's merged PRs. Every `gh` call that `pr-cost` makes gets one try of 30 seconds. A call that fails, hangs or gives an unusable reply stops the run with an error. So a failed `gh pr view` call no longer writes an incomplete row. `pr-link` stops showing a branch as having no PR when `gh pr list` printed nothing. This is PR 2a, the first of two PRs. PR 2b removes the `gh pr view` call and gets its own plan. What PR 2b must deliver is in `.claude/plans/automate-cost-ledger.md`.

**Until PR 2b merges,** two problems with `gh pr view` stay, so no automatic run may land before both PRs have merged:

- The call can succeed and still return only 100 commits or 100 files, without saying so. The row's counts are then too low. On a shared branch name, the missing commits can put the spend in the wrong PR's row (row 85). This PR does not stop on a list of exactly 100, because such a PR would then block every run.
- A PR whose call always fails stops every plain run at its branch. The accepted costs below say what that means.

**Reach.** The changes hold for every `--record` run, typed or automatic, with no new flag. Row 2's answer was about a failed `gh pr view` call, and this plan extends it to the lookup. `--record` runs only for a stow consumer who turned on `pr_cost_recording`. Read-mode `pr-cost`, `workstream-cost`, `period-cost` and `pr-link` change for every stow consumer.

**The changes:**

- **Look up branches, not the whole history.** A new function in `gh_cli.py` takes branch names and PR states. It sends one `gh api graphql` request per 20 names, with one `pullRequests(headRefName: ..., states: ..., first: 100)` field for each name. It returns the PRs in the shape the list has today, so the code that joins a branch to its PR does not change. The two functions that list merged and closed PRs go.
  - GitHub ends a request at 10 seconds (row 74). A request for 50 names took 4.96 (row 75). The most that a request for 20 names can return is 2,000 PRs, and nobody timed that case: the request that returned 2,000 PRs in 1.82 seconds did not filter by branch name (row 92). A request that is too slow would fail the same way on every run, so the smaller size is worth the extra requests.
  - Each name goes in a GraphQL variable with `-f`, never in the query text. `-f` sends a plain string, so a name that starts with `@`, or that holds `=`, a quote or a brace, needs no special handling (rows 68 and 75). A PR number goes with `-F`, because GitHub refuses a string where the query declares an integer (row 93).
  - When a name has more than 100 PRs, a later request asks for its next page. So no PR is dropped, and there is no cut list to report. `workstream-cost` only needs to know whether a name has a PR, so it asks for one PR per name and no next page.
- **Which names.** `pr-cost` leaves out the names that never join a PR, such as `main` and a detached `HEAD`, because it skips them today whatever GitHub answers (row 72). It looks up each account's branches after that account's scan has found them, and before it writes that account's first row (row 71). With no names, it sends no request.
- **`--record --pr N`.** The run asks for PR N's head branch by number, then looks that branch up like any other. It sends no other branch name, whatever its scope. Read mode ignores `--pr`, as it does today, and looks up every branch in its scope. A PR that is not merged gets today's refusal. For a number that does not exist, `_classify_gh_error` gets a `not_found` kind, so the error does not blame the network (row 76).
- **One try, no waiting.** Each lookup request, the `gh repo view` call and each `gh pr view` call get one try of 30 seconds, through the existing `max_attempts` argument. A timeout, a network error or a rate limit stops the run with exit 1 and a line that names the kind. The next run does the work. The engineer chose this for the lookup and for `gh pr view` (rows 77 and 78), and `gh repo view` follows the same rule. An error text that `_classify_gh_error` does not know prints as `network or unrecognized`, the words `pr-link` already uses, because a lookup can fail for reasons that are not the network (rows 20 and 74). The line that `period-cost` prints for a failed call changes the same way, and the kinds in its report stay. No caller retries after this PR (row 86), and PR 2b removes the retry code.
- **A failed `gh pr view` call stops the run and writes no row for that PR.**
  - Every kind of failure stops it: a timeout, a network error, a rate limit, a sign-in error, a `GH_HOST` mismatch, and a PR that GitHub cannot find. Today each of these writes an incomplete row (row 4).
  - An unusable reply at exit 0 stops it too. The run accepts only a JSON object that holds a list for each of `commits`, `reviews` and `files`. An empty list is fine. A missing or `null` field is not, because reading it as empty would write zeros that nobody measured (rows 6 and 84).
  - On a shared branch name, one failed call stops the run before any PR on that name gets a row. So a failed call can no longer give a branch's spend to another PR (row 5).
  - The error line names the PR by number. Rows from the branches before it stay, and the next plain run comes back to the failed PR (row 87).
  - No run writes a degraded status any more. A ledger that already holds one still parses (row 11).
- **A lookup reply is complete, or the run stops.** The run stops on a reply that is empty, is not JSON, carries an `errors` entry, or lacks an answer for any name it asked about. So a partial reply never reads as "this branch has no PR", whatever exit status `gh` gives it. The check on a lookup's PRs also requires an integer for each of the three sizes, and `_new_pr_cost_row` reads them without a default. So a missing or `null` size stops the run with the command's error line and before any `gh pr view` call, where today a missing one is written as 0 (row 35).
- **An error names the command that runs.** `_resolve_pinned_gh_repo`, `_pr_cost_abort_on_gh_failure` and the new functions take the command name. `workstream-cost` passes its own, to the origin lookup too. Today these lines name `pr-cost` for it (row 48). The line for a failed call says that the run stopped and says nothing about rows, because under `--all-accounts` an earlier account may already have written some.
- **Forced color no longer breaks the JSON.** `gh` gets the environment that the caller supplied, or the process's own when the caller supplied none, minus `GH_FORCE_TTY` and `CLICOLOR_FORCE` and with nothing added. So `period-cost` still keeps its `gh` tokens away from other hosts. Today either variable makes every run exit 1 (row 39).

**What the lines may print.** No line that this PR adds or changes prints a repository, host or branch value, or anything that `gh` printed. The redacted labels in today's lines stay. `pr-link` is the exception for branches: its new line names the branch that the user typed in `--branches`, as its other failure lines do.

**Three other commands change too:**

- `workstream-cost --check-pr-status` uses the same lookup, for merged and closed PRs in one request.
  - It now needs `--this-repo`, as the engineer chose (row 88). Without that flag it exits 2 before the scan and names the flag, whatever `--projects` holds. A wider scope holds the branches of every repository on the machine, and the lookup would send their names to this repository's GitHub host (row 70). With the flag it still reads this repository's sessions in every declared account. Today the command also lists those branches as having no PR.
  - With both flags, the scan also reads this repository's removed worktrees, as `pr-cost` does (row 91), because the worktree of an abandoned branch may already be gone. So every figure that this run prints covers them too. `--this-repo` alone stays as it is.
- `period-cost` keeps its own `gh pr list` call, limit and timeout. On empty output it reports that repository's PR list as unavailable, where today it shows no PRs. `_gh_pr_list` gives empty output the status it gives text that is not JSON, so the kind is the existing `unparseable`. That kind's text now says that `gh pr list` printed nothing or text that is not JSON (row 47). A repository with no PRs is not affected, because `gh` prints `[]` for it (row 34).
- `pr-link` makes its own `gh` calls (row 54). Empty `gh pr list` output takes the path of output that is not JSON. The table shows `gh-err`, the existing `unparseable gh output` line prints, the other branches still run, and the exit code does not change. Its calls also lose the two color variables, because either one makes it show `gh-err` for every branch.

**Accepted costs:**

- **How long a run can wait on `gh`.** A hang costs at most 30 seconds, because the first call that hangs ends the run. On a slow connection where every call just succeeds, the calls add up: `gh auth status`, `gh repo view`, one request per 20 names and one `gh pr view` call per PR the run checks, at up to 30 seconds each. In the probes a request took 1.3 to 5 seconds (rows 66, 75 and 92).
- **Until PR 2b merges, one PR can block the ones after it.** A run visits branches in name order. So a PR whose `gh pr view` call always fails stops every plain run at its branch, and under `--all-accounts` it stops the later accounts too (rows 79 and 87). Waiting for the next run does not help. The spend of the PRs behind it can be lost if their transcripts are deleted before PR 2b merges. `--record --pr N` still records each PR behind it, and the docs say so.
- **On a shared branch name, that block has no way around it.** A run for any PR on the name, `--pr N` included, calls `gh pr view` for every joinable PR on it (row 95). So one PR whose call always fails keeps all of them from being recorded. The engineer accepted this, and the docs say so (row 17).
- **A long-lived branch name makes more calls, and any one of them can stop the run.** A plain run makes those calls every time, recorded PRs included, and their number has no cap now that the limit of 1,000 is gone (row 95). On a name such as `staging` with hundreds of PRs, one brief failure is enough to stop a run there. In this repository the latest shared name has three PRs (row 52).
- **A rate limit stops the run** instead of waiting it out (row 77). One request costs 1 point of the 5,000 an account has per hour (row 66).
- **The number of requests grows slowly.** Nothing prunes the archive a run reads, so the names add up with the repository's history (row 59). 500 names are 25 requests, which is about 30 seconds to 2 minutes at the 1.3 to 5 seconds that a request took in the probes.
- **A failed lookup is found after the transcript scan,** because the scan is what finds the names. A rerun scans again.
- **A run that stops early prints no closing lines.** It prints neither the `--all-accounts` summary nor the count of rows with failed cells. Earlier accounts' rows stay, and each row with a failed cell has already printed its own line, as `docs/pr-cost.md` § "Write-time check failures" says for any run that stops early.
- **Local branch names go to the repository's own GitHub host.**
  - The repository scope matches project directory names, not repository identity. So it can also send another project's names, and the docs already list directories that match this way (row 91).
  - A session that started in this repository and moved into another one is still filed under this one. So `pr-cost` and `workstream-cost --check-pr-status` also send the names of the branches it worked on there (row 98). They go only to the lookup for this repository. The engineer chose to document this, and the series plan holds a follow-up (row 99).
  - An explicit `pr-cost --projects` glob sends the names of every project it matches, in every account under `--all-accounts`. The engineer allows this, and the docs say so (row 90).
- **`workstream-cost --check-pr-status` no longer checks some of this repository's branches.** It misses a branch worked only from a subdirectory of the main checkout, from another clone, or from a removed worktree outside `.claude/worktrees/`. Row 102 has the full list. No flag widens the scope, and the output does not say that a branch was left out. The engineer accepted this, and the docs say so (row 101).
- **Older PRs can get rows once, and the rows are permanent.** The first `--record` run after this change can record PRs beyond the old limit of 1,000. Such a row understates when some of its sessions are gone, and on a reused branch name it can hold a newer PR's spend. A revert does not remove it.
- **Rows already written from a cut list stay.** Such a row can hold the spend of an older PR on the same branch name, graded `high` or `medium`. Nothing repairs it.

**Set aside:**

- One listing with a time cap, or fetched in pages. Both still fetch the whole history, which the engineer objected to (row 63).
- One `gh pr list --head` call per branch, or GitHub's REST equivalent. It takes one call per name, at about 0.6 seconds each, where one request answered 20 names in 1.58 seconds (row 66).
- 50 names in one request. That took half of the 10 seconds GitHub allows (row 75). A slower repository could pass the limit on every run, and nothing a user can set would fix it.
- `gh api graphql --paginate`, for a name with many PRs. It needs one `$endCursor` variable per query, so it cannot page 20 names at once (row 68).
- Stopping at a name with more than 100 PRs. One long-lived branch such as `staging` would then stop every run in that repository.
- Waiting out a rate limit. The waits add up to 15 minutes per request, and the engineer chose to stop (row 77).
- Skipping only the PR whose `gh pr view` call failed, going on, and exiting 1 at the end. After a lost connection or a rate limit, every later call would fail too, at up to 30 seconds each. The engineer chose to stop (row 78).
- Removing the retry code in this PR. It would add about 400 changed lines, by a count of the code and of the tests that pin it. PR 2b removes it.
- Asking only about names with no row yet. The ledger stores branch names redacted, so a run cannot match them.
- A repository-scope default for `workstream-cost --check-pr-status`. It would quietly change which branches the command reports. An error says what to pass, and the engineer chose it (row 82).
- Accepting a narrow `--projects` glob there. An empty value and `-*` both match every project, so a check on how the glob is spelled does not limit what is sent (row 88).
- Doing the whole change in one PR. The engineer chose two (row 42).
- A separate `period-cost` kind for empty output. Its docs and its skill list every kind, so each would need a new entry for a case with the same remedy (row 49).

**Assumption ledger**

Rows 1, 2, 4 to 7, 9, 11 to 20, 25, 30 to 35, 39, 42 to 49, 52 to 56 and 59 to 103 carry this PR. The other rows hold engineer answers and facts that PR 2b needs, or answers that a later row superseded. A `[verified]` row about the code describes it before this PR. Where a marker says that no run makes a `gh pr view` call, or that a pick needs none, it describes the code after PR 2b. Until then the call stays, so rows 1, 16 and 17 still apply to it, and so do the three-field check in row 12, the last sentence of row 18 and the type check in row 19.

Root: a `gh` call that fails or returns less than everything leaves a row that is incomplete or belongs to the wrong PR, or leaves a PR out, and the run does not say so.

Givens:

- `gh` availability, sign-in and rate limits. GitHub and the consumer's own setup control them.
- Claude Code deletes transcripts after `cleanupPeriodDays`. The vendor sets that behavior.
- Ledgers already on disk can hold degraded rows. They belong to each consumer, and the ledger is append-only.

Rows:

1. When `gh pr view` fails, a run writes no row and a later run tries again, in answer to what a run should do instead of writing a row with zero columns. `[engineer-verified: "Write nothing, retry (Recommended)"]` anchors: root — superseded by row24: the whole row, because no run makes a `gh pr view` call — superseded by row41: the whole row, for a shared head name
2. This applies to every `--record` run, in answer to whether it should cover typed runs or only unattended ones. `[engineer-verified: "Every --record run (Recommended)"]` anchors: root
3. The run skips only the affected branch and exits 1. This is the session's option description for row 1, not the engineer's words. `[unverified]` anchors: row1 — superseded by row24: the whole row, because no run makes a `gh pr view` call — superseded by row41: the whole row, for a shared head name
4. Today a branch with one joinable PR resolves to that PR whether or not its call succeeded. After a failed call the run writes its row with a degraded status and zero enrichment columns, and exits 0. `[verified: pr_cost.py _resolve_branch_pr, _pr_cost_report; test_transcript_pr_cost_gh.py TestPrCostPerPrEnrichmentRateLimitDegradesRowNotRun]` anchors: root
5. On a shared head name, a PR whose call failed counts as zero matching commits, so the row can go to another PR with status `ok`. `[verified: pr_cost.py _resolve_branch_pr, _pr_cost_report]` anchors: root
6. Today empty output from a call that exited 0 is read as an empty object, and `null` output is returned with the `ok` status. Both lead to an `ok` row with zero enrichment columns. `[verified: pr_cost.py _gh_pr_view_enrichment and the loop's status lookup, by reading]` anchors: row4
7. A requested field can be present but `null` when GitHub has no data for it. Today's readers treat that as an empty list, and this PR keeps that reading, because refusing it could block a real PR on every run. Whether `gh` ever prints it was not checked. `[unverified]` anchors: row6 — superseded by row24: "this PR keeps that reading", because those readers are removed — superseded by row41: "this PR keeps that reading", for a shared head name — superseded by row84: "this PR keeps that reading", while the call stays
8. `_pr_cost_report` already carries run-wide flags for a refused `--force` and a refused archive, and exits 1 on them after the summary. A single-account `--pr` run visits exactly one branch. `[verified: pr_cost.py _pr_cost_report]` anchors: row3
9. A rate-limit or network failure is tried 5 times, with waits that add up to 15 minutes at most, not counting the calls themselves. An auth or `GH_HOST` failure is not retried. The budget is per call, not per run. `[verified: gh_cli.py _gh_call_with_backoff and its constants]` anchors: row1 — superseded by row65: the retries and waits, for every call except `gh pr view` — superseded by row78: the retries and waits, for `gh pr view` too
10. A PR recorded after some of its transcripts were deleted is understated, and the tool does not check for it. `[verified: docs/pr-cost.md § "The re-record contract" and § "Upgrading an existing ledger"]` anchors: row1
11. The ledger parser refuses a status outside `_PR_COST_STATUS_VALUES`, so removing the degraded values would make an existing ledger with such a row unreadable. `[verified: pr_cost_ledger.py, the status check in the row parser]` anchors: root
12. `_fake_pr_cost_subprocess_run` is the only test double for this call. It returns `{}` for a PR with no given payload, so the three-field check would fail most existing `--record` tests unless the double returns the three fields. Its file has 999 lines, so that edit must not add a line. `[verified: grep for the "pr", "view" argv over claude/.claude/scripts/tests; wc -l]` anchors: row6 — superseded by row24: the three-field check and the need to return the three fields, because the test double loses its `gh pr view` branch — superseded by row41: the same two parts, for a shared head name
13. Four existing tests make this call fail: three in `test_transcript_pr_cost_gh.py` and one in `TestUnforcedReRecordUnderAnOlderRule`. All four assert today's behavior. `[verified: grep for gh_pr_view_failure_stderr over claude/.claude/scripts/tests]` anchors: row4
14. A failed `gh auth status`, `gh repo view` or `gh pr list` ends the run before any row is written, so none of them needs a change. `[verified: pr_cost.py _pr_cost_report; gh_cli.py _pr_cost_abort_on_gh_failure]` anchors: root — superseded by row30: "so none of them needs a change", because `gh pr list` can succeed with a cut list — superseded by row71: "before any row is written", because under `--all-accounts` an earlier account's rows can come first
15. The `Ask:` line's two carried quotes are the engineer's and still the goal. `[engineer-verified: "Yes, both still stand"]` anchors: root
16. Treating unusable output from a `gh pr view` call that exited 0 as a failed call stays in this plan's scope. `[engineer-verified: "Keep it (Recommended)"]` anchors: root — superseded by row24: the whole row, because no run makes a `gh pr view` call — superseded by row41: the whole row, for a shared head name
17. When several merged PRs share a head name, one PR whose `gh pr view` call always fails keeps every PR on that name from being recorded. There is no override, and the docs say so. `[engineer-verified: "Accept and document (Recommended)"]` anchors: row5 — superseded by row41: the block and its documentation, because the pick needs no `gh pr view` call
18. A plain run visits only branches with local activity in its scope. It skips a branch whose sole joinable PR already has a row, unless the re-record exception covers that row. So no later plain run retries a failed `--force --pr N` on a captured PR outside that exception, or a failed `--pr N` on a branch with no local activity. `[verified: pr_cost.py _pr_cost_report, _skip_unrecordable_pr]` anchors: row1 — superseded by row24: the last sentence, because no call can fail — superseded by row41: the last sentence, for a shared head name
19. A requested field of the wrong type would pass a check for presence alone. An empty object or string would give an `ok` row with a zero column, and a non-zero number would end the run with a `TypeError`. No such `gh` output has been observed. `_require_well_formed_merged_prs` already checks field types in the merged-PR list. `[verified: pr_cost.py _new_pr_cost_row, _pr_cost_sha_overlap, _require_well_formed_merged_prs, by reading]` anchors: row6 — superseded by row24: the case for a type check on `gh pr view` fields, because none are requested — superseded by row41: the same case, for a shared head name
20. `gh_cli.py` labels an HTTP 403 a rate limit, and any error text it does not recognize a network failure. Neither kind shows whether a failure affects one PR or the whole run. `[verified: gh_cli.py _classify_gh_error, _GH_RATE_LIMIT_ERROR_RE]` anchors: row9
21. Read mode's list of uncaptured PRs leaves out a head name that several joinable PRs share. `[verified: pr_cost.py _print_pr_cost_uncaptured]` anchors: row5
22. This plan goes ahead at its `Projected diff:` without a split. `[engineer-verified: "Proceed anyway"]` anchors: root — superseded by row26: the whole row, because it answered for a projection of about 430 lines
23. On a branch with one PR, a failed call writes an incomplete row at once and a later run fills it in, in answer to whether to reverse row 1 for such a branch. `[engineer-verified: "Write, then repair (Recommended)"]` anchors: row1 — superseded by row24: the whole row, because no run makes a `gh pr view` call
24. Recording keeps what would otherwise be lost (cost, tokens, review rounds) and what the merged-PR list already gives, and makes no `gh pr view` call for a branch with one PR. A study that needs commit or file data fetches it from GitHub then, with a step that does not exist yet. The ledger changes format. This was the session's proposal, in answer to whether to rewrite the plan that way. `[engineer-verified: "Yes"]` anchors: root
25. No failure may be silent, and this work fixes the causes of these failures instead of only reporting them. `[engineer-verified: "We can't have any silent failures and also we should be able to fix issues that cause these failures here."]` anchors: root
26. How to split work of about 1,050 lines goes to the architect, in answer to whether to split it or keep it in one PR. The Approach gives the architect's recommendation under "Size". `[engineer-verified: "Ask the architect not si the architect"]` anchors: root — superseded by row42: the open question of how to split, and the pointer to "Size"
27. No code reads the values of the seven `gh pr view` columns. The parser, the formatter and `pr-cost-export` pass them through. `ledger_rounds.py` reads `additions`, `deletions` and `join_confidence`, and `routing_study.py` reads none of the seven. `[verified: grep for each column name over claude/.claude/scripts, claude-skills, evals and plugins]` anchors: row24
28. On a shared head name the run makes no call and gives the row to the most recently merged joinable PR. That is already today's rule when no PR has more matching commits than another. Row 24's proposal covered a branch with one PR and said that shared names still needed handling, so the engineer has not been asked about this pick. `[unverified]` anchors: row24, row25 — superseded by row41: "so the engineer has not been asked about this pick"
29. Code checks that `join_confidence` holds a known value, prints it in read mode, and leaves `low` rows out of `review-cost-by-size`. Nothing treats `high` and `medium` differently. `[verified: grep for join_confidence over claude/.claude/scripts/transcript_analysis; ledger_rounds.py]` anchors: row24
30. The merged-PR list stops at 1,000 with no message. This repository had 1,280 merged PRs when measured, and one shared head name straddled the cut. `[verified: gh_cli.py _PR_COST_GH_PR_LIST_LIMIT and _gh_discover_merged_prs, by reading; the counts were measured in this plan's adversarial review and not repeated since]` anchors: root
31. Listing with the seven fields this command asks for took 47.9 seconds for this repository's 1,280 merged PRs and 175.6 seconds for 5,000 of rust-lang/rust, a public repository. `[verified: measured in this plan's adversarial review; not repeated since]` anchors: row30
32. `period-cost` derives its own deadline from `_GH_PR_LIST_TIMEOUT_S` and detects a cut list by comparing with `_PR_COST_GH_PR_LIST_LIMIT`, so raising either constant would change that command. `[verified: period_cost.py _RUN_DEADLINE_S, _reached_list_limit]` anchors: row30
33. `_gh_pr_list` reads empty output from a call that exited 0 as an empty list. A `--record` run then finds no merged PR for any branch and exits 0. `period-cost` documents and tests the same reading, as a repository with no PRs. `[verified: gh_cli.py _gh_pr_list; pr_cost.py _pr_cost_report; test_transcript_period_cost.py]` anchors: row25
34. `gh pr list --json` prints `[]`, not nothing, when no PR matches. So the change for row 33 does not make a repository with no merged PR exit 1. `[verified: the session that wrote this plan ran gh pr list --state merged --head <a name no branch has>, which printed []]` anchors: row33
35. A listed PR with no `additions`, `deletions` or `changedFiles` is recorded with zeros for them. `[verified: pr_cost.py _new_pr_cost_row, _require_well_formed_merged_prs]` anchors: row25
36. A checkout without this change refuses a ledger with an empty cell in these columns, as `line N: non-numeric commit_count`. It exits 1 and writes nothing. `[verified: pr_cost_ledger.py, the integer check in the row parser; pr_cost.py _pr_cost_report]` anchors: row24
37. After the review-round rule changes, a plain `--record` appends a superseding row for a captured PR whose figures it reproduces, and readers take the latest row. `[verified: pr_cost.py _reproduces_older_rule_row, _pr_cost_report; pr_cost_ledger.py _latest_pr_cost_row]` anchors: row24
38. GitHub still returns the commits, files and reviews of this repository's four oldest merged PRs. Only the seven `gh pr view` columns depend on this, because everything else a row holds is captured at record time. `[verified: the session that wrote this plan read pulls/N/commits, /files and /reviews for those four PRs]` anchors: row24
39. With `GH_FORCE_TTY` or `CLICOLOR_FORCE` set, `gh` prints colored text instead of plain JSON and exits 0. The run's first `gh repo view` call then fails to parse, so the run exits 1 before any row. `[verified: run in this plan's adversarial review; gh_cli.py _resolve_pinned_gh_repo, by reading]` anchors: row25
40. The procedure for combining exports matches one PR across accounts on eight fields, and four of them are `commit_count`, `distinct_top_level_dirs`, `distinct_file_extensions` and `tests_changed`. `[verified: docs/pr-cost.md § "Combining exports"]` anchors: row24
41. When several merged PRs share a head name, the most recently merged one gets the cost row, with no `gh pr view` call, in answer to which PR should get it. The question said that this removes the block in row 17, and that the newest PR may be the wrong one if two people reused a name. `[engineer-verified: "Newest PR (Recommended)"]` anchors: row25
42. The work ships as two PRs, in answer to how to split about 1,200 changed lines. `[engineer-verified: "Two PRs (Recommended)"]` anchors: root
43. The first PR is the merged-PR list and the second removes the call. This is the session's option description for row 42, not the engineer's words. `[unverified]` anchors: row42
44. `workstream-cost --check-pr-status` calls both listing helpers and lists each branch that neither list names as having no PR. `[verified: workstream_cost.py, the --check-pr-status block]` anchors: row33
45. `gh` gives an integer for all three sizes of every merged PR. If one were missing, the size check would stop every run in that repository. The read-mode run under Verification settles it for this repository. `[unverified]` anchors: row35 — superseded by row64: the size check, because the list it would have checked goes — superseded by row96: that there is no size check, because the lookup's PRs get one
46. Removing `GH_FORCE_TTY` and `CLICOLOR_FORCE` from the environment `gh` gets stays in this plan's scope. `[engineer-verified: "Keep it (Recommended)"]` anchors: root
47. `workstream-cost` and `period-cost` treating empty `gh pr list` output as an error stays in this plan's scope, with the error line naming the command that runs and saying that `gh pr list` printed nothing. `[engineer-verified: "Yes let's fix this please"]` anchors: root — superseded by row64: `gh pr list` in the line that `workstream-cost` prints, because it no longer makes that call; an empty reply is still an error that names it
48. Every error line that `workstream-cost --check-pr-status` gets from `gh_cli.py` starts with `pr-cost:`, because it passes no name and most of these functions take none. The lines for a failed call, for unreadable `gh repo view` output and for an unreadable merged-PR list also speak of rows. The closed-PR list's unparseable line does not. `[verified: gh_cli.py _git_remote_origin_host_and_owner_repo, _resolve_pinned_gh_repo, _pr_cost_abort_on_gh_failure and the two listing helpers; workstream_cost.py, the --check-pr-status block]` anchors: row47
49. `period-cost` maps each `_gh_pr_list` status to a kind, and shows a status it does not know as `unexpected payload`. A test pins each kind's action text, and the skill and the docs list the kinds. `[verified: period_cost.py _GH_STATUS_TO_KIND, _gh_kind_for_status, _GH_UNAVAILABLE_ACTIONS; test_transcript_period_cost.py test_each_unavailable_kind_carries_its_pinned_action_text; period-cost-report/SKILL.md; docs/transcript-analysis.md]` anchors: row47
50. In PR 2b, when several merged PRs share a head name and the newest one merged too recently to record, the run warns and exits 1, in answer to what PR 2b should have to do about such a name losing its cost. `[engineer-verified: "Warn and exit 1 but keep in mind several PRs sharing a branch name is hypothetical. I intentionally don’t allow that as convention"]` anchors: row41
51. The warning says that this name's cost is not recorded yet and can be lost. This is the session's option description for row 50, not the engineer's words. `[unverified]` anchors: row50
52. In this repository, 10 head names have more than one merged same-repository PR, out of 1,284 merged PRs. The latest case has three PRs, the last merged on 2026-11-10. So shared names have occurred here, although row 50's answer calls them hypothetical. Row 50's rule is the same either way. `[verified: the session that wrote this plan ran gh pr list --state merged --limit 5000 on this repository]` anchors: row50
53. `claude/.claude/scripts/transcript_analysis/pr_link.py` and `claude/.claude/scripts/tests/test_transcript_pr_link.py` join this plan's Critical files, in answer to whether this PR should fix `pr-link` showing `none` when `gh pr list` prints nothing. `[engineer-verified: "Fix it here (Recommended)"]` anchors: root
54. `pr-link` calls `gh` without `gh_cli.py`'s call helper, once per branch for the PR and twice for its comment counts. It reads empty `gh pr list` output as an empty list and shows `none`. For output that is not JSON, colored output included, it prints a failure line and shows `gh-err`. Its comment calls print nothing for a PR with no comments, so empty output from them is not a failure. `[verified: pr_link.py cmd_pr_link, _pr_link_gh_failure_kind, by reading]` anchors: row53
55. Raising `period-cost`'s limit of 1,000 PRs leaves this plan's scope, as a follow-up. `[engineer-verified: "Follow up later (Recommended)"]` anchors: row32
56. In this repository, the 1,000 PRs that `period-cost` can list go back to 2026-05-28. So its reports on recent months are complete here, although its cut-list notice still shows. `[verified: the session that wrote this plan ran gh pr list --state all --limit 1000 on this repository]` anchors: row55
57. `gh pr list` returns the most recently created PRs first, so a cut drops the ones created earliest. A PR opened long ago and merged yesterday can be among them. Row 56's dates fit this order, but nobody checked the order itself. `[unverified]` anchors: row30 — superseded by row64: the whole row, because no list is cut
58. `gh pr list --state closed` may return merged PRs too. Then the second list of `workstream-cost` is at least as long as the first, and the docstring of `_gh_discover_closed_unmerged_pr_branches`, which says that the two states never overlap, is wrong. The branches with no PR come out the same either way, because a branch that either list names is left out. Verification has the check. `[unverified]` anchors: row44 — superseded by row64: the whole row, because neither list is made
59. A `pr-cost` run also reads the sessions in the branch-records archive, and nothing prunes that archive. So the number of branches with local activity grows with the repository's history. `[verified: docs/pr-cost.md § "Upgrading an existing ledger" and § "Write-time check failures"]` anchors: row30
60. This plan goes ahead at its `Projected diff:` without a split. `[engineer-verified: "Proceed anyway"]` anchors: root
61. `pr-link` dropping `GH_FORCE_TTY` and `CLICOLOR_FORCE` from the environment it gives `gh` stays in this plan's scope. `[engineer-verified: "Keep it (Recommended)"]` anchors: root
62. A listing that can hang for 90 minutes is a defect, said about a version of this plan that listed it as an accepted cost. `[engineer-verified: "Uhhhh a hung listing can run for 90 minutes. Thats obviously a defect"]` anchors: root
63. A run does not fetch the merged PRs in one call, and the need to fetch so many is in question. This was said about a proposal to cap the listing at 5 minutes and 5,000 PRs, or to fetch it in pages. `[engineer-verified: "Dude do not fetch in one call. Also I still don't understand why you need to fetch so many PRs"]` anchors: row62
64. A run looks up only the local branches' PRs, through GitHub's GraphQL API. The lookup by branch, for `pr-cost` and `workstream-cost`, was the session's proposal, and GraphQL is the engineer's addition, in answer to whether to rewrite the plan that way and review it again. `[engineer-verified: "Yes and you can probably also use graph ql to make this more efficient no? I imagine github has an apj you can use as opposed to hacking gh pr view"]` anchors: row63
65. The same proposal said: 30 seconds per call, no retry on a timeout, the first failure stops the run, `--pr N` is looked up by number, and rate-limit retries still wait. This plan drops only the last one, because a wait can reach 15 minutes per request. The engineer has not been asked about dropping it. These are the session's words, not the engineer's. `[unverified]` anchors: row62, row64 — superseded by row77: that the engineer has not been asked about dropping it
66. One `gh api graphql` request with one `pullRequests(headRefName: $bN, states: MERGED, first: 20)` field per name took 1.58 seconds for 20 names, 4.56 for 60 and 3.61 for 100. Each request answered every name and cost 1 rate-limit point of 5,000. One `gh pr list --head` call took about 0.6 seconds. `[verified: the session that revised this plan ran them on this repository]` anchors: row64
67. GitHub's documented GraphQL limits are 1 to 100 for `first`, 500,000 nodes per request, and 10 seconds before GitHub ends a request. The rate limit is 5,000 points per hour for a user. A request for 50 names with `first: 100` can return at most 5,000 nodes. The limits are from memory of GitHub's page "Rate limits and query limits for the GraphQL API", which the author could not open. Verification has the check. `[unverified]` anchors: row66 — superseded by row74: that the limits are from memory, and the check
68. `-f` adds "static string parameters". Only `-F` converts a value or reads a file for one that starts with `@`. In a GraphQL request, "all fields other than `query` and `operationName` are interpreted as GraphQL variables". `--hostname` picks the host. `--paginate` needs a query that accepts one `$endCursor` variable. `[verified: gh-api(1) of GitHub CLI 2.103.3]` anchors: row64
69. `gh api graphql` exits 1 when the reply has an `errors` entry, a partial reply included. For a PR number that does not exist, its error text says "Could not resolve to a PullRequest". The design does not depend on the exit status, because it refuses a reply with an `errors` entry either way. It depends on the text only for the `not_found` kind. Verification has the check. `[unverified]` anchors: row64 — superseded by row76: that this is unchecked, and the check
70. `workstream-cost` reads every project directory of every declared account unless `--this-repo` or `--projects` narrows it. `pr-cost` reads its own repository unless `--projects` widens it. `[verified: scope.py _resolve_project_scope and _add_project_scope_args; docs/transcript-analysis.md § "workstream-cost"; pr_cost.py _pr_cost_report]` anchors: row64
71. A run knows an account's branch names only after that account's transcript scan. Each account's scan runs inside the account loop, after an earlier account's rows are written. `[verified: pr_cost.py _pr_cost_report]` anchors: row64
72. `pr-cost` skips a default-branch candidate, a detached `HEAD` and a `worktree-agent-*` name before it looks for a PR, and read mode lists none of them. An empty branch name never reaches the lookup, because the scan counts it as no branch. `[verified: pr_cost.py _pr_cost_report, _pr_is_joinable, _print_pr_cost_uncaptured; scope.py _branch_never_joins_a_pr, _branch_tag]` anchors: row64
73. Row 60's answer was given when the projection was about 500 changed lines. The projection is now about 1,100, and the engineer has not been asked again. `[unverified]` anchors: row60 — superseded by row80: that the engineer has not been asked again
74. GitHub's page confirms the limits in row 67. `first` "must be within 1-100". A call "cannot request more than 500,000 total nodes". GitHub ends a request that takes more than 10 seconds, with a 502 or 504. A query that uses too many resources returns "partial results along with an error". The page states no limit on query size or on the number of aliases. `[verified: docs.github.com "Rate limits and query limits for the GraphQL API", read by the session that revised this plan]` anchors: row66
75. One request for 50 names at `first: 100` took 4.96 seconds, exited 0 with no `errors` entry and cost 1 point. Two of the names were `@no-such-branch` and `a=b=no-such`, passed with `-f`, and both came back with an empty list. `[verified: the session that revised this plan ran it on this repository]` anchors: row66, row68
76. One request for a PR number that exists and one that does not exited 1. Its stdout held `data`, with `null` for the missing PR, beside an `errors` entry of type `NOT_FOUND`. Its stderr held `gh: Could not resolve to a PullRequest with the number of 999999.` `[verified: the session that revised this plan ran it with gh api graphql]` anchors: row64
77. When GitHub rate-limits the new branch lookup, `pr-cost` stops with an error, in answer to whether it should do that or wait and retry. `[engineer-verified: "Stop with error (Recommended)"]` anchors: row62
78. A `gh pr view` call gets one try, and the run then stops, in answer to whether to fix that call's hang in this PR too. `[engineer-verified: "One try, then stop (Recommended)"]` anchors: row25, row62
79. The run stops after 30 seconds with an error and writes no row for that PR, so the next run retries it. A PR that always fails blocks the ones after it until PR 2b. This is the session's option description for row 78, not the engineer's words. `[unverified]` anchors: row78
80. This plan goes ahead as one PR, in answer to a projection of about 1,100 changed lines, about 470 of them removals. `[engineer-verified: "Proceed (Recommended)"]` anchors: root
81. Row 78's change to `gh pr view` was not in the projection that row 80 answers. It adds about 350 lines, which makes the projection about 1,450. The engineer has not been asked about that number. `[unverified]` anchors: row80 — superseded by row97: the number
82. `workstream-cost --check-pr-status` needs a narrower scope than its machine-wide default, in answer to what it should do at that default. `[engineer-verified: "Require narrower scope (Recommended)"]` anchors: row70
83. In `workstream-cost`, `--projects` defaults to `*`, so the command cannot tell an explicit `--projects '*'` from the default. `[verified: scope.py _add_project_scope_args; workstream_cost.py _add_workstream_cost_subparser]` anchors: row82 — superseded by row88: the whole row, because `--check-pr-status` accepts no `--projects` value
84. While the call stays, a `null` field in a `gh pr view` reply stops the run. Whether `gh` ever prints one for a real PR was not checked, and a `null` for every PR with no reviews would stop every run. Verification has the check. `[unverified]` anchors: row78 — superseded by row94: that this is unchecked, and the check
85. `gh pr view` returns at most 100 commits and 100 files and exits 0 either way. The Context says so, and the author of this row did not check it again. On a shared head name, the missing commits lower that PR's count of matching commits, and that count decides which PR gets the row. `[unverified]` anchors: row5
86. After this PR no caller of `_gh_call_with_backoff` retries. `period-cost` already passes one try, and `pr-link` does not use the function. `[verified: grep for _gh_call_with_backoff, _gh_pr_list and max_attempts over claude/.claude/scripts/transcript_analysis]` anchors: row78
87. A run visits branches in name order. It writes one branch's row before it calls `gh pr view` for the next branch, and it skips a captured PR before the call when that PR is the only joinable one on its name. So a stop keeps the earlier rows, and the next plain run comes back to the PR that failed. `[verified: pr_cost.py _pr_cost_report, _skip_unrecordable_pr]` anchors: row78
88. `workstream-cost --check-pr-status` runs only with `--this-repo`, in answer to how to limit it, given that `--projects ''` and `-*` still read every project and would send those projects' branch names to this repository's GitHub host. `[engineer-verified: "--this-repo only (Recommended)"]` anchors: row70, row82
89. That choice refuses any `--projects` value, includes this repository's removed worktrees, and makes nothing depend on how a glob is spelled. This is the session's option description for row 88, not the engineer's words. `[unverified]` anchors: row88
90. An explicit `pr-cost --projects` glob stays allowed, in answer to whether to keep allowing it, given that it sends the branch names of every project the glob matches, in every account under `--all-accounts`, to this repository's GitHub host. `[engineer-verified: "Allow and document (Recommended)"]` anchors: row70
91. `--this-repo` matches project directory names. `_resolve_project_scope` adds removed worktrees only for a caller that asks, and `pr-cost` asks while `workstream-cost` does not. The match also takes in a foreign checkout under this checkout's `.claude/worktrees/`, and a checkout elsewhere whose path maps to the same directory name. `[verified: scope.py _resolve_project_scope, _with_removed_worktree_slugs; pr_cost.py _resolve_pr_cost_scope; docs/pr-cost.md § "Capture scope, rounds absence and earliest activity"]` anchors: row70
92. One request with 1, 2, 5, 10 or 20 `pullRequests(states: MERGED, first: 100)` fields, each with the lookup's fields and its page information, took 4.38, 2.36, 1.26, 3.70 and 1.82 seconds. Each exited 0. The smallest returned 100 PRs and the largest 2,000. The fields did not filter by branch name, and only this repository was measured. `[verified: the session that revised this plan ran them on this repository]` anchors: row74
93. A query that declares `$n: Int!` exits 1 with `-f n=1762`, because GitHub could not coerce the string to an integer. It exits 0 with `-F n=1762`. `[verified: the session that revised this plan ran both on this repository]` anchors: row68
94. `gh pr view <N> --json reviews` printed `{"reviews":[]}` for a merged PR with no reviews. A merged PR's `commits` and `files` printed as lists. `[verified: the session that revised this plan ran it on this repository]` anchors: row84
95. A run that reaches a shared head name calls `gh pr view` for every joinable PR on it, recorded or not, because only a sole joinable PR gets the check before the call. A `--pr N` run does the same for N's head name. Today the list of 1,000 PRs limits the number of these calls. `[verified: pr_cost.py _pr_cost_report]` anchors: row17, row64
96. The check on a lookup's PRs requires an integer for each of the three sizes. The author remembers GitHub's schema as never giving `null` for them and did not check it. If one were missing, every run that looks up that PR's branch would stop. The runs under Verification settle it for this repository. `[unverified]` anchors: row35
97. The third review round adds about 180 lines, most of them tests, which makes the projection about 1,630. The engineer has not been asked about that number. `[unverified]` anchors: row80 — superseded by row103: the number
98. `--this-repo` reads a matched project directory whole, with no test of where each record was made, and a main-thread record keeps its own branch. So the branch names of a session that started in this repository and moved into another one join the lookup of `pr-cost` and of `workstream-cost --check-pr-status`. That such a session stays filed here, with the other repository's branch on its records, comes from the docs and was not probed again. `[verified: scope.py _iter_exact_name_sessions, _timeline_entry; cost.py _compute_pr_cost_branch_totals; docs/transcript-analysis.md § "Terms" and the bullets on branch attribution under § "cost"]` anchors: row70
99. This PR documents that route, in answer to what it should do about a session that started in this repository and moved into another one, whose branch names `pr-cost` and `workstream-cost --this-repo` can send to this repository's GitHub host. `[engineer-verified: "Document it (Recommended)"]` anchors: row88, row90
100. The docs and this plan name the route, the series plan notes a follow-up, and the names go only to GitHub's lookup for this repository. This is the session's option description for row 99, not the engineer's words. `[unverified]` anchors: row99
101. `workstream-cost --check-pr-status` may stop checking branches worked only from a subdirectory, another clone, or a worktree outside `.claude/worktrees/`, in answer to whether that loss is acceptable. `[engineer-verified: "Accept and document (Recommended)"]` anchors: row88
102. With removed worktrees included, `--this-repo` reads each listed worktree wherever it sits, and every project directory under the main checkout's `.claude/worktrees/` prefix, subdirectories included. It does not read a session started in a subdirectory of the main checkout or of a worktree elsewhere, in a removed worktree elsewhere, in another clone, or in a directory above the repository. So a live worktree outside `.claude/worktrees/` is still checked, which makes the loss smaller than row 101's question said. `[verified: scope.py _resolve_project_scope, _with_removed_worktree_slugs; docs/pr-cost.md § "Capture scope, rounds absence and earliest activity"; docs/transcript-analysis.md, "What --this-repo does not cover"]` anchors: row101
103. The fourth review round adds about 90 lines, most of them tests, which makes the projection about 1,720. The engineer has not been asked about that number. `[unverified]` anchors: row80

## Critical files

One `code-writer` dispatch, verified with `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. The series plan's edits are not part of that dispatch.

- `claude/.claude/scripts/transcript_analysis/gh_cli.py`:
  - The function that looks up branches, the function that finds a PR's head branch by number, and the one request-and-check step both use. A caller can ask the first one for one PR per name. The number of names in a request and the number of PRs on a page are module constants. The comment on the first gives the measurements in rows 75 and 92, that the ones in row 92 had no branch-name filter, and GitHub's 10-second end.
  - `_gh_discover_merged_prs` and `_gh_discover_closed_unmerged_pr_branches` go.
  - `_resolve_pinned_gh_repo` takes the command name and makes one try. `_pr_cost_abort_on_gh_failure` takes the command name in place of the status, because the line that `_gh_call_with_backoff` prints just before it already names the kind. The error lines of both say nothing about rows. The default name stays `pr-cost`, as on `_gh_pr_list`.
  - `_classify_gh_error` gets the `not_found` kind, matched only on the text for a missing pull request, because "Could not resolve host" is a network error.
  - One function gives the printed text of a kind, which is `network or unrecognized` for the `network` kind. `_gh_call_with_backoff` and `pr_link.py` use it.
  - The docstrings of `_gh_call_with_backoff` and `_pr_cost_abort_on_gh_failure`, and the comment on the statuses at the top of the file, stop saying that a failed `gh pr view` call marks a row.
  - `_gh_pr_list`, which only `period-cost` still calls, returns `_GH_PR_LIST_UNPARSEABLE` for empty output.
  - The comments and docstrings that describe a merged-PR listing are corrected. The one on `_PR_COST_GH_PR_LIST_LIMIT` must stop saying that this repository has a few hundred merged PRs.
  - One function builds the environment without the two color variables. `_gh_call_with_backoff` uses it for a call that passes `env` and for one that does not.
- `claude/.claude/scripts/transcript_analysis/pr_cost.py`:
  - `_pr_cost_report` looks up PRs inside the account loop. Read mode does it after it prints the ledger's rows, and `--record` after it reads the ledger under the lock.
  - With `--record --pr N`, a head branch that never joins a PR gets today's refusal before any lookup of that name.
  - `_require_well_formed_merged_prs` stays and checks each lookup's result. It also requires an integer for each of the three sizes. Its message names the sizes and still asks the user to report a repeat. It loses three things:
    - the name `gh pr list`;
    - the advice to update `gh`, because the fields come from this tool's query and GitHub's reply;
    - the claim that the run joins no PR, because under `--all-accounts` an earlier account may already have joined some.
  - `_new_pr_cost_row` reads the sizes without a default.
  - `_gh_pr_view_enrichment` makes one try and checks the reply. It returns only a usable reply and ends the run otherwise, through `_pr_cost_abort_on_gh_failure` for a failed call.
  - The branch loop drops its record of degraded statuses and writes `ok`. The status argument of `_skip_unrecordable_pr` and `_reproduces_older_rule_row` then has one value. PR 2b removes it with the two checks it rewrites.
  - The docstrings of `_pr_cost_report`, `_gh_pr_view_enrichment` and `_print_pr_cost_uncaptured`, and the comment about a `--pr` target's branch, stop describing one list for the whole run or a row that a failed call marks.
- `claude/.claude/scripts/transcript_analysis/pr_cost_ledger.py`: the comment on the status values. It says that a ledger can hold a degraded status and that `--record` writes only `ok`.
- `claude/.claude/scripts/transcript_analysis/workstream_cost.py`:
  - `cmd_workstream_cost` refuses `--check-pr-status` without `--this-repo` before it scans. It passes `include_removed_worktrees` to `_resolve_project_scope` only with `--check-pr-status`. It looks up its branches with the new function, one PR per name, and passes `workstream-cost` to every `gh_cli.py` function it calls.
  - The flag's help, the subcommand's help and the docstring of `cmd_workstream_cost` say that `--check-pr-status` needs `--this-repo`. The subcommand's help stops calling that mode corpus-wide.
- `claude/.claude/scripts/transcript_analysis/pr_link.py`: empty `gh pr list` output is no longer read as `[]`, its three `gh` calls get the environment from `gh_cli.py`'s new function, and `_pr_link_gh_failure_kind` takes the text of a kind from there too.
- `claude/.claude/scripts/transcript_analysis/period_cost.py`:
  - The action text for `unparseable` says that `gh pr list` printed nothing or text that is not JSON, and still says to report it.
  - The docstring that says empty output means a repository with no PRs.
- `claude/.claude/scripts/tests/_gh_lookup_helpers.py` (new): one function that answers a GraphQL lookup from a list of PRs, for both test doubles below, as GitHub would:
  - It returns only the names, states and fields that the request asks for, pages by the request's `first`, and gives `mergedAt` as `null` for a PR that did not merge.
  - For a PR number it does not hold, it gives the reply in row 76: exit 1, `data` with `null` beside an `errors` entry on stdout, and the `gh:` line on stderr.
  - It raises on a query, field or argument that it cannot read, on a `first` above 100, and on an integer variable passed with `-f` (row 93).
- `claude/.claude/scripts/tests/_pr_cost_helpers.py`: `_fake_pr_cost_subprocess_run` answers the GraphQL request where it answered `gh pr list`, `withheld_fields` included. For `gh pr view`, it fills any of the three fields a test leaves out with an empty list, and it can print text that a test supplies. The file must stay at 1,000 lines or fewer.
- `claude/.claude/scripts/tests/test_transcript_gh_cli.py`:
  - The tests of the two removed functions go, and the lookup's tests arrive.
  - `TestResolvePinnedGhRepoRetryExhaustion` pins one try and no wait.
  - The tests that pin empty output as an empty list, `env` passed as `None`, or `(network)` in a printed line follow the change. `test_env_argument_reaches_subprocess_run` stays as it is.
- `claude/.claude/scripts/tests/test_transcript_pr_cost_gh.py`:
  - The two tests that check `--repo` on the list call check the host, owner and name of the lookup instead.
  - The two test classes about a failed `gh pr view` call go, because they pin a degraded row. The new tests of that call take their place.
  - The run-level tests of a failed lookup go here too, because this file holds `pr-cost`'s tests of its `gh` calls. If the file stays over the line limit, its table row gets the new count.
- `claude/.claude/scripts/tests/test_transcript_pr_cost.py`: `test_a_degraded_fresh_status_over_an_ok_row_is_skipped_before_any_round_scan` goes, because such a run now stops. Test 6 below covers its case.
- `claude/.claude/scripts/tests/test_transcript_pr_cost_capture_scope.py`:
  - `_PAYLOAD_REFUSAL_LINE` follows the new message. Every entry in the payload cases gains the three sizes, `_FLAGLESS_ENTRY` and the three entries written out in full included. So each refused entry differs from an accepted one only in the field that its case names.
  - `test_a_payload_missing_the_cross_repository_flag_exits_1_and_writes_no_ledger` gets a session on the PR's branch. Without one the run has no name to look up, so neither mode would send a request and refuse its reply.
  - The new tests of which names a run sends, and of what `--pr N` accepts, go here, because this file holds the scope and join-guard tests.
- `claude/.claude/scripts/tests/test_transcript_workstream_cost.py`:
  - Its `gh` test double answers the lookup, its `--check-pr-status` tests pass `--this-repo` with `_stub_repo_slugs`, and the new tests arrive.
  - `test_auth_preflight_failure_exits_1_with_stderr_message` asserts that no `gh api graphql` call was made, because its check for `gh pr list` could no longer fail.
- `claude/.claude/scripts/tests/test_transcript_pr_link.py`: the new tests of empty output and of the environment.
- `claude/.claude/scripts/tests/test_transcript_period_cost.py`:
  - `test_empty_stdout_and_an_empty_array_both_read_as_a_repository_with_no_prs` pins that reading. The empty array keeps it, and empty output becomes the `unparseable` kind.
  - The test that pins each kind's action text follows the change.
- `docs/pr-cost.md`:
  - § "`--record`'s capture":
    - A run looks up only the branches it found, after the scan, and how `--pr N` is looked up.
    - A failed or incomplete lookup stops the run.
    - A failed or unusable `gh pr view` call stops the run too:
      - While that PR's call keeps failing, every plain run stops at the same PR. So the branches after it, and the later accounts under `--all-accounts`, are not recorded by waiting, and their spend is lost once their transcripts are deleted. `--record --pr N` records one of them now.
      - On a shared head name, a run calls `gh pr view` for every joinable PR on it, recorded ones included, and any one failure stops it. `--pr N` does not get past that, and there is no override (rows 17 and 95).
      - A `--pr` run that stopped has to be repeated by hand, because a plain run does not always come back to its PR (row 18).
    - Which names reach GitHub, in read mode too (rows 90, 91 and 98). The names are those in the run's scope. The scope matches directory names, so the passage points to the doc's list of another project's sessions in the repository scope. It adds the session that started in this repository and moved into another one. It does not say that these are all the cases. An explicit `--projects` glob sends the names of every project it matches, in every account under `--all-accounts`. A `--record --pr N` run sends only PR N's head branch.
    - The paragraph on an unreadable merged-PR payload: the check now runs on each account's lookup. In read mode the ledger's rows have already printed, and under `--all-accounts` an earlier account's rows may already be written. The fields it checks now include the three sizes. It stops telling the user to update `gh`.
  - Each passage that offers a wider glob to a run without `--pr` points to what such a run sends. Two of them are the one on a shortened directory name in § "Capture scope, rounds absence and earliest activity" and the list of two commands in § "The re-record contract". Advice about `--force`, its help text included, stays as it is, because `--force` needs `--pr`.
  - Each sentence that says which commands' `--this-repo` reads removed worktrees names `workstream-cost --check-pr-status` too.
  - § "Row status" and the condition on enrichment status in § "The re-record contract": no run writes a degraded row now. A ledger can still hold one, and what its columns mean does not change.
  - § "Upgrading an existing ledger": the limit of 1,000 goes, so the first run after this change can record older PRs, and those rows are permanent. The section says how such a row can be wrong, and that rows already written from a cut list are not repaired.
  - § "Refusals": the lookup runs once per account, and how the confirmed repository is pinned on it.
  - Every sentence that calls it the bulk discovery call or points to the 1,000 limit.
- `docs/transcript-analysis.md`:
  - The two bullets under `review-cost-by-size` that name the bulk discovery call. The one about the 1,000 limit now covers only rows already written from a cut list.
  - § "pr-cost": read mode's `gh` calls, and that a failed lookup exits 1.
  - § "workstream-cost":
    - `--check-pr-status` needs `--this-repo`, and why. With both flags, every figure covers removed worktrees too.
    - Which of this repository's sessions such a run does not read, and that no flag widens it (row 102).
    - It sends the branch names from this repository's sessions in every declared account to the repository's GitHub host. The passage points to the one in `docs/pr-cost.md` on another project's names, because the same cases apply (rows 91 and 98).
  - § "Scoping to this repo: `--this-repo`": the sentence on the subcommands that default to every project gets this exception. Each passage there that offers a `--projects` value for sessions that `--this-repo` misses, the prefix glob included, says that `--check-pr-status` refuses it. The sentences there and in § "Archived transcripts" that name `pr-cost` as the exception that reads removed worktrees name this command too.
  - § "pr-link" and § "period-cost": that `unparseable gh output` and `unparseable` cover empty output.
- `docs/transcript-analysis-architecture.md`: the description of `gh_cli.py`, for the functions that go and arrive, the ones that take a command name, the names `pr_link.py` and `workstream_cost.py` read, and what environment `gh` receives.
- `CHANGELOG.md`: the unreleased entry about calling `gh pr view` less often loses its clause about a PR that is skipped after that call fails. One new entry under "Changed" covers:
  - that `pr-cost` looks up local branches, with no limit on the repository's size, and stops on the first failed call without retrying;
  - that a failed `gh pr view` call no longer writes a degraded row, that it stops every plain run at that PR for as long as it keeps failing, and that `docs/pr-cost.md` says what to run;
  - the older PRs that the first run can record, for good, and that rows already written from a cut list are not repaired;
  - that local branch names, those of branches never pushed included, now go to the repository's GitHub host, that `pr-cost` with or without `--record` and `workstream-cost --check-pr-status` send them, and that `docs/pr-cost.md` says which names;
  - as a migration, that `workstream-cost --check-pr-status` needs `--this-repo`, then reads removed worktrees too, and no longer checks branches worked only in sessions that this scope misses;
  - that the commands work with `GH_FORCE_TTY` or `CLICOLOR_FORCE` set;
  - what else changes for `period-cost`, `pr-link` and `workstream-cost`.
- `code-file-size-exceptions.toml`: new line counts for the files above that it lists, and seam text that names no removed test class. A file that falls to 1,000 lines or fewer loses its entry.

**The series plan:** `.claude/plans/automate-cost-ledger.md` holds PR 2b's requirements, which cite rows of this plan's ledger. The session commits these edits to it with this plan, before the `code-writer` dispatch:

- PR 2a's line describes the lookup and the stop on a failed `gh pr view` call.
- The rule that no trigger lands before PR 2a and PR 2b gives the reason for each.
- PR 3's two questions about a time limit on waiting and a faster listing go, because this PR settles both.
- PR 5's notice covers a run that a failed lookup stopped, in place of one over a cut list.
- PR 2b's entry says what this PR leaves for it: the retry code, which no caller uses after this PR, the status argument with one value, the tests of a failed `gh pr view` call, and the docs on the PRs that such a call blocks. Its size estimate grows by the retry code.
- A follow-up covers the branch names of a session that moved into another repository (row 99).

**Reuse:**

- `_gh_call_with_backoff` with `max_attempts=1`, as `period-cost` calls it today.
- `gh api --hostname`, as `pr-link` calls it for a GitHub Enterprise origin.
- `include_removed_worktrees` of `_resolve_project_scope`, as `pr-cost` passes it today.
- `_arrange_record_run`, `_run_record`, `_merged_pr`, `_ledger_rows` and `_stub_repo_slugs` from `_pr_cost_helpers.py`, and `_stub_merged_prs` from `_pr_cost_record_helpers.py`.

The estimate for this PR is 345 lines of code, 1,270 of tests and 105 of docs, changelog and size table. About 640 of these are removals, and most of those are tests: of the two removed functions, and of the degraded row. None of it was measured on a trial change. The engineer's answer in row 80 was about 1,100 lines. The `gh pr view` change and the last two review rounds add the rest (rows 81, 97 and 103).

Projected diff: about 1,720 changed lines.

## Verification

Commands, from `CLAUDE.md` § "Commands":

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/
```

No test runs `--record` against a real ledger or calls the real `gh`.

**New tests:**

1. The lookup sends its names in batches. 21 names make two requests, 20 names make one, no names make none, and the PRs of all 21 come back. No name appears in the query text. Names that start with `@`, or that hold `=`, a quote or a brace, reach `gh` unchanged after `-f`.
2. A name with more PRs than one page holds gets a further request, which asks for that name's next page and not for the names already answered. A name with three pages gets all its PRs back, and so do two names in one batch that each have a next page. When the caller asks for one PR per name, no further request is made.
3. The lookup by branch and the lookup by number exit 1 on each of these replies at exit status 0. The line starts with the command's name, and the tests pass a name other than the default:
   - empty output, for which the line says that `gh` printed nothing;
   - text that is not JSON, and `null`;
   - an `errors` entry beside a complete answer;
   - an answer that is missing or `null`, which for the lookup by branch means one of two names;
   - a `null` PR in an answer.
4. A timeout, a network error and a rate limit each make one call with a limit of 30 seconds and no wait, then exit 1 with the kind in the line. This runs for the lookup, for the lookup by number, for `gh repo view` and for `gh pr view`. For the lookup:
   - When the first of two batches fails, the second is not sent.
   - A failed call or an empty reply on the second batch, or on a second page, exits 1 too.
   - An error text that `_classify_gh_error` does not know prints `network or unrecognized`.
5. Runs of `_pr_cost_report`:
   - `--record` asks about the local branches only, and not about `main` or a `worktree-agent-*` branch.
   - `--record` with a failed lookup writes no row and exits 1. This covers a run over 21 branches where only the second request fails.
   - `--all-accounts --record`, where the second account's lookup fails, keeps the first account's row and exits 1.
   - `--all-accounts --record`, where one account is not opted in but has local branches, sends no lookup request for that account.
   - `--record --pr N` records a merged PR whose branch has no local session, refuses an open PR with today's line, and exits 1 with the `not_found` kind for a number that does not exist.
   - `--record --pr N`, under a glob that also reads other branches, puts no branch name but PR N's in any request.
   - Under a GitHub Enterprise origin, the lookup by number carries that host, owner and name.
   - A read run with a failed lookup prints the ledger's rows, then exits 1 without the uncaptured heading.
   - A read run with `--pr N` lists the same uncaptured PRs as one without it, PRs on other branches included.
   - A PR in the reply with any one of the three sizes missing or `null` stops the run with the payload refusal line, writes no row and leads to no `gh pr view` call.
6. A failed `gh pr view` call under `--record`:
   - A timeout, a network error, a rate limit, a sign-in error and a `GH_HOST` mismatch each write no row and exit 1. The line names the PR and the kind.
   - Each of these replies at exit status 0 does the same: empty output, text that is not JSON, `null`, a JSON list, and an object where one of `commits`, `reviews` and `files` is missing, is `null`, or is `{}`. The last three run for each field.
   - A reply with three empty lists writes a row with the status `ok`.
   - Of three branches, the second one's call fails. The first one's row is in the ledger, and the third one's call is not made. A second run, where every call works, records the other two.
   - Two PRs share a branch name and the call fails for one of them. Neither gets a row, whichever one fails, and a `--pr` run for the other PR exits 1 with no row too.
   - The ledger holds a row under an older review-round rule, and the scan reproduces it. When its PR's call fails, the run exits 1 and leaves the ledger unchanged.
7. `workstream-cost --check-pr-status`:
   - Without `--this-repo` it exits 2 and makes no `gh` call: with no scope flag, with `--projects ''`, and with a glob that matches one project.
   - With `--this-repo`, and with `projects` at its default `*`, it sends this repository's branch names, one from a removed worktree included, and no name from another project.
   - With `--this-repo` and no `--check-pr-status`, the command's figures leave out a removed worktree's sessions.
   - Under a GitHub Enterprise origin, its lookup carries that host, owner and name.
   - For a branch with two PRs, its request asks for one PR per name, and no request for a next page follows.
   - A branch whose only PR closed without merging is not listed as having no PR. A branch whose only PR is open is listed.
   - It stops with an error line that starts with `workstream-cost:` when the origin lookup, `gh repo view` or the lookup fails, when either `gh` call prints nothing, and when `gh repo view` names another repository. No error line names `pr-cost` or speaks of a row.
8. `_gh_pr_list` returns `_GH_PR_LIST_UNPARSEABLE` for empty output, and `[]` still reads as no PRs.
9. The environment `gh` gets equals the caller's `env` minus the two color variables. With no `env`, it equals the process's own minus the same two. Comparing the whole environment shows that nothing was added.
10. `pr-link` with two branches, where `gh pr list` prints nothing for the first. That row shows `gh-err` and not `none`, one failure line prints, and the second branch gets its normal row.
11. With both color variables set, none of `pr-link`'s three `gh` calls receives them.

Tests 3 to 7 give the repository, the host, a branch and `gh`'s own error output distinctive values, and check that none of them appears in anything printed to stderr.

**Prove each test can fail.** Some tests need no new function. Write them first, while the test double still answers `gh pr list`, and confirm that they fail on an assertion on the unchanged code. These are test 4 for `gh repo view` and `gh pr view`, tests 6 and 8 to 11, and three kinds of case in test 7: the refusal, a failed origin lookup, and `gh repo view`. Two cases pass there, because they pin behavior that stays: the `[]` case in test 8 and the three empty lists in test 6. Confirm the rest with a temporary edit to the finished code:

- Test 1 fails when the names after the first batch are dropped, and when a name is put in the query text.
- Test 2 fails when only one further page is requested, and when two names share one cursor.
- Test 3 fails for the `errors` case when only the answers are checked, and for the missing answer when only `errors` is checked.
- Test 4 fails for the lookup when it uses the default number of tries, and when a failure after the first request returns the PRs found so far.
- The `main` case of test 5 fails when no name is left out, its 21-branch case when rows are written between requests, and its glob case when a `--pr` run looks up the whole scope. Its case of the account that is not opted in fails when the lookup comes before the opt-in check, and its read run with `--pr N` when `--pr` alone picks the names.
- The `null` field case of test 6 fails when only the presence of the three fields is checked, and the `{}` case when only `null` is refused.
- The case of test 7 with both flags fails when removed worktrees are left out, and when the refusal reads `args.projects`. Its `--this-repo` case without `--check-pr-status` fails when that flag alone includes removed worktrees. Its GitHub Enterprise case fails when the lookup gets `github.com`, and its two-PR case when the command asks for a full page.
- Test 9 fails when the process's environment is merged into the one the caller passed.

**Before the `code-writer` dispatch,** nothing is left to check. The checks that earlier versions of this plan asked for are done (rows 74 to 76 and 94).

**Before the PR opens,** the session runs these on this repository. They only read. Their output holds this account's figures, so it stays out of the PR. If one fails, stop and tell the engineer.

- The finished code's own requests must work on GitHub, because no test double can show that GitHub accepts a query:
  - From a one-off Python command, call the lookup with the page-size constant set to 1, and record the arguments of each `gh` call it makes. Give it the head names of the 30 newest merged PRs that `gh pr list` prints, and one name that several merged PRs share (row 52). Every one of those PR numbers must come back, which needs a second batch. At least one recorded call must ask for a next page. Without that, the constant did not take effect, and GitHub never saw that query.
  - From the same command, call the lookup by number for one merged PR. It must return that PR's head branch.
  - `workstream-cost --check-pr-status --this-repo` must exit 0. It sends the query for merged and closed PRs.
- `pr-cost` in read mode, once from this branch and once from the merge-base. The run from this branch must exit 0. Every uncaptured PR that the merge-base lists must be listed too, unless its branch name is shared with a PR beyond the old limit. If the merge-base lists none, this comparison shows nothing, and the lookup call above is the check.
- `grep` for `1000 merged`, `limit 1000`, `few hundred merged` and `bulk discovery` over `claude/`, `claude-skills/` and `docs/` finds only text about `period-cost`'s own limit. Dated reports and committed plans are records and stay as they are.

## Out of scope

- **Removing the `gh pr view` call, the retry code, and everything else in PR 2b's entry.** It ships as its own PR (row 42).
- **Telling a reply cut at 100 commits or files from a full one.** A list of exactly 100 can be either, and stopping on it would block that PR and the ones after it. PR 2b removes the call (row 85).
- **Repairing rows already in a ledger.** A re-record would recompute old figures from whatever transcripts survive, and the append is permanent.
- **A time limit on a whole run.** Every `gh` call that `pr-cost` makes ends within 30 seconds, and none waits to try again. The transcript scan takes as long as it does today.
- **The limit and timeout that `period-cost` uses.** It already reports a cut list (row 32). The limit is a follow-up in the series plan (row 55).
- **More handling for several PRs on one branch name.** The engineer does not allow them as a convention (row 50). The lookup returns every such PR, and today's rule picks one until PR 2b. This PR adds no cap on the `gh pr view` calls for such a name (row 95).
- **Leaving out the branch names of a session that moved into another repository.** The engineer chose to document this route (row 99). The series plan holds the follow-up.
- **Retries and exit codes in `pr-link`.** A failed call stays a line and a table cell, as today.
