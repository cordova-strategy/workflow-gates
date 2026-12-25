# Say when pr-cost's merged-PR list is cut short or unreadable

## Context

The goal of this PR is that `pr-cost --record` says so whenever the merged-PR list it starts from may be cut short or cannot be read. It is the first of two PRs that make up PR 2 of the series in `.claude/plans/automate-cost-ledger.md`. The second removes the `gh pr view` call, so that `--record` never loses or misrecords a PR's cost without saying so. This PR also makes `pr-link` report empty `gh pr list` output instead of showing a branch as having no PR.

Ask: "Please do what that other session said" [engineer-confirmed] (typed; the other session's message asked for /plan-it to make `pr-cost --record` automatic) (carried from a handoff); "There shouldn't be anything with this repo that require a periodic manual action. Thats a defect" [engineer-confirmed] (relayed by that session; accepted by label "Yes, that's mine" to "Did you say this?") (carried from a handoff); "We can't have any silent failures and also we should be able to fix issues that cause these failures here." (typed in the session that wrote this plan)

Today `pr-cost --record` calls `gh pr view` to fill seven columns about a PR's commits, reviews and files. That call can fail, and it can also exit 0 with incomplete data: `gh` returns at most 100 commits and 100 files. Either way the run writes a row that later runs skip as captured. The merged-PR list the run starts from also stops at 1,000 PRs without saying so. No automatic run may land before these are fixed. GitHub keeps a merged PR's commits, reviews and files, while transcripts age out, so only the figures from transcripts have to be captured when a row is written. Until the second PR merges, a `gh pr view` call that fails or returns too little behaves as it does today.

## Approach

With this PR, a `pr-cost --record` run lists up to 10,000 merged PRs instead of 1,000, and it says so whenever that list may be cut short or cannot be read. `pr-link` stops showing a branch as having no PR when `gh pr list` printed nothing. This is PR 2a, the first of two PRs. PR 2b removes the `gh pr view` call and gets its own plan. What PR 2b must deliver is under "The series plan" in Critical files.

**Until PR 2b merges,** a `gh pr view` call that fails or returns too little still does what it does today. It leaves an incomplete row, or puts a branch's spend in the wrong PR's row, and the run does not exit 1 (rows 4 to 6). No automatic run may land before both PRs have merged.

**Reach.** The changes hold for every `--record` run, typed or automatic, with no new flag. Row 2's answer was about a failed `gh pr view` call, and this plan extends it to the list. `--record` runs only for a stow consumer who turned on `pr_cost_recording`. Read-mode `pr-cost`, `workstream-cost`, `period-cost` and `pr-link` change for every stow consumer.

**The changes:**

- **Higher limit.** The two helpers that list merged and closed PRs ask for up to 10,000 and allow 900 seconds for each try. Listing takes about 36 seconds per 1,000 PRs (row 31), so a full list takes about 6 minutes, and 900 seconds is about 2.5 times that. Today's 90 seconds was set at about 2.6 times a measured 34. `period-cost` depends on the current constants (row 32), so these are new ones, passed as arguments to `_gh_pr_list`.
- **A cut list is reported.** When the number of PRs that `gh` returned reaches the limit, the helper prints one line. It names the list (merged or closed) and the limit, and it says that the PRs created earliest may be missing (row 57). The helper also tells its caller that the list was cut.
  - `--record` still records what it can match, then exits 1. It says why after its last branch: the merged-PR list was cut, the listed PRs were still processed, and a rerun ends the same way.
  - A read run prints the line, and its exit code does not change.
  - Over a cut list, every later line that concludes something from a PR's absence says that the PR may only be missing from the list. Five lines do: the refusal of a `--pr N` that is not in the list, the two skip lines for a branch with no merged PR or with only cross-repository ones, the heading of read mode's uncaptured PRs, and the heading of `workstream-cost`'s branches with no PR.
- **Empty output is an error.** When `gh pr list` exits 0 and prints nothing, `_gh_pr_list` returns a new status for that instead of reading it as zero PRs (row 33). The status is separate from the one for text that is not JSON, so the error can say that `gh pr list` printed nothing. A repository with no matching PR is not affected, because `gh` prints `[]` for it (row 34).
- **An error names the command that runs.** `_resolve_pinned_gh_repo`, `_pr_cost_abort_on_gh_failure` and the two listing helpers take the command name, as `_gh_call_with_backoff` and `_gh_pr_list` already do. `workstream-cost` passes its own, to the origin lookup too. Today all of these name `pr-cost` for it (row 48). `pr-cost`'s lines keep saying that no row was captured. `workstream-cost`'s lines leave that out, because it never writes one.
- **Missing sizes are an error.** `_require_well_formed_merged_prs` also requires `additions`, `deletions` and `changedFiles` to be integers. Today a missing one is written as 0 (row 35).
- **Forced color no longer breaks the JSON.** `gh` gets the environment that the caller supplied, or the process's own when the caller supplied none, minus `GH_FORCE_TTY` and `CLICOLOR_FORCE` and with nothing added. So `period-cost` still keeps its `gh` tokens away from other hosts. Today either variable makes every run exit 1 (row 39).

**What the lines may print.** No line that this PR adds or changes prints a repository, host or branch value, or anything that `gh` printed. The redacted labels in today's lines stay. `pr-link` is the exception for branches: its new line names the branch that the user typed in `--branches`, as its other failure lines do.

**Three other commands change too:**

- `period-cost` keeps its own limit and timeout. On empty output it reports that repository's PR list as unavailable, where today it shows no PRs. The kind it shows stays `unparseable`, and that kind's text now says that `gh pr list` printed nothing or text that is not JSON. That is broader than row 47's wording, because the one kind covers both cases.
- `workstream-cost --check-pr-status` gets the higher limit and the new line, and still exits 0 over a cut list. On empty output it exits 1 with an error that names `workstream-cost` and says that `gh pr list` printed nothing. Today it can list a merged branch as having no PR (row 44).
- `pr-link` makes its own `gh` calls (row 54). When its `gh pr list` call prints nothing, it treats the branch as it treats one whose call failed, with a failure line that says so. The table shows `gh-err`, the other branches still run, and the exit code does not change. Its calls also lose the two color variables, because either one makes it show `gh-err` for every branch.

**Accepted costs:**

- **A repository with 10,000 or more merged PRs exits 1 on every `--record` run,** with no override. The listed PRs still get their rows. A PR outside the list never gets one. At exactly 10,000 the list is complete, but the run cannot tell. Exiting 0 would let an automatic run miss PRs with nobody told (row 25).
- **On a cut list, a head name shared with a PR outside the list is graded as if it were not shared.** The row gets `high` or `medium` instead of `low`, and it holds the older PR's spend too. That happens today at 1,000, with no message, so a ledger can already hold such rows. Nothing repairs them.
- **Every run pays for the whole list.** That is about 36 seconds per 1,000 PRs, and about 48 seconds in this repository when measured (row 31). `workstream-cost --check-pr-status` lists twice. A command limit of 120 seconds therefore stops one listing above about 3,300 PRs, and can stop `workstream-cost` from about half that (row 58). The docs give these times, so that a caller can raise its limit.
- **A run can take about 90 minutes to give up.** That is five tries of 900 seconds plus the waits, when `gh` hangs. Whether an automatic run needs a time limit stays a question for PR 3's plan.
- **Near the limit, a connection more than about 2.5 times slower than the measured one records nothing.** Every try times out and the run exits 1. Today such a repository records from its newest 1,000 PRs.
- **One listed PR without a size stops every run in that repository,** read mode included, although read mode uses no size. No such `gh` output is known (row 45).
- **Older PRs can get rows once, and the rows are permanent.** The first `--record` run after this change can record PRs beyond the old limit of 1,000. Such a row understates when some of its sessions are gone, and on a reused branch name it can hold a newer PR's spend. A revert does not remove it.

**Set aside:**

- Stopping at a cut list. A repository that large would then record nothing, which is worse than today.
- Raising the two constants that exist. That would also change `period-cost`'s deadline and its own cut-list check (row 32).
- Listing without a limit, by paging in this repository's own code. A higher limit plus a line when it is reached needs far less code.
- Listing by local head name, as `pr-link` does. No limit would be reached, but it takes one call per branch, and the number of branches only grows, because nothing prunes the archive a run reads (row 59). Each call can also fail alone, so a run would need the per-branch failure handling that PR 2b removes. PR 3's plan weighs it again as a faster listing.
- Doing the whole change in one PR. The engineer chose two (row 42).
- A separate `period-cost` kind for empty output. Its docs and its skill list every kind, so each would need a new entry for a case with the same remedy (row 49).

**Assumption ledger**

Rows 2, 8, 9, 14, 15, 25, 30 to 35, 39, 42 to 49 and 53 to 59 carry this PR. The other rows hold engineer answers and facts that PR 2b needs, or answers that a later row superseded. Where a marker says that no run makes a `gh pr view` call, it describes the code after PR 2b.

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
7. A requested field can be present but `null` when GitHub has no data for it. Today's readers treat that as an empty list, and this PR keeps that reading, because refusing it could block a real PR on every run. Whether `gh` ever prints it was not checked. `[unverified]` anchors: row6 — superseded by row24: "this PR keeps that reading", because those readers are removed — superseded by row41: "this PR keeps that reading", for a shared head name
8. `_pr_cost_report` already carries run-wide flags for a refused `--force` and a refused archive, and exits 1 on them after the summary. A single-account `--pr` run visits exactly one branch. `[verified: pr_cost.py _pr_cost_report]` anchors: row3
9. A rate-limit or network failure is tried 5 times, with waits that add up to 15 minutes at most, not counting the calls themselves. An auth or `GH_HOST` failure is not retried. The budget is per call, not per run. `[verified: gh_cli.py _gh_call_with_backoff and its constants]` anchors: row1
10. A PR recorded after some of its transcripts were deleted is understated, and the tool does not check for it. `[verified: docs/pr-cost.md § "The re-record contract" and § "Upgrading an existing ledger"]` anchors: row1
11. The ledger parser refuses a status outside `_PR_COST_STATUS_VALUES`, so removing the degraded values would make an existing ledger with such a row unreadable. `[verified: pr_cost_ledger.py, the status check in the row parser]` anchors: root
12. `_fake_pr_cost_subprocess_run` is the only test double for this call. It returns `{}` for a PR with no given payload, so the three-field check would fail most existing `--record` tests unless the double returns the three fields. Its file has 999 lines, so that edit must not add a line. `[verified: grep for the "pr", "view" argv over claude/.claude/scripts/tests; wc -l]` anchors: row6 — superseded by row24: the three-field check and the need to return the three fields, because the test double loses its `gh pr view` branch — superseded by row41: the same two parts, for a shared head name
13. Four existing tests make this call fail: three in `test_transcript_pr_cost_gh.py` and one in `TestUnforcedReRecordUnderAnOlderRule`. All four assert today's behavior. `[verified: grep for gh_pr_view_failure_stderr over claude/.claude/scripts/tests]` anchors: row4
14. A failed `gh auth status`, `gh repo view` or `gh pr list` ends the run before any row is written, so none of them needs a change. `[verified: pr_cost.py _pr_cost_report; gh_cli.py _pr_cost_abort_on_gh_failure]` anchors: root — superseded by row30: "so none of them needs a change", because `gh pr list` can succeed with a cut list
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
45. `gh` gives an integer for all three sizes of every merged PR. If one were missing, the size check would stop every run in that repository. The read-mode run under Verification settles it for this repository. `[unverified]` anchors: row35
46. Removing `GH_FORCE_TTY` and `CLICOLOR_FORCE` from the environment `gh` gets stays in this plan's scope. `[engineer-verified: "Keep it (Recommended)"]` anchors: root
47. `workstream-cost` and `period-cost` treating empty `gh pr list` output as an error stays in this plan's scope, with the error line naming the command that runs and saying that `gh pr list` printed nothing. `[engineer-verified: "Yes let's fix this please"]` anchors: root
48. Every error line that `workstream-cost --check-pr-status` gets from `gh_cli.py` starts with `pr-cost:`, because it passes no name and most of these functions take none. The lines for a failed call, for unreadable `gh repo view` output and for an unreadable merged-PR list also speak of rows. The closed-PR list's unparseable line does not. `[verified: gh_cli.py _git_remote_origin_host_and_owner_repo, _resolve_pinned_gh_repo, _pr_cost_abort_on_gh_failure and the two listing helpers; workstream_cost.py, the --check-pr-status block]` anchors: row47
49. `period-cost` maps each `_gh_pr_list` status to a kind, and shows a status it does not know as `unexpected payload`. A test pins each kind's action text, and the skill and the docs list the kinds. `[verified: period_cost.py _GH_STATUS_TO_KIND, _gh_kind_for_status, _GH_UNAVAILABLE_ACTIONS; test_transcript_period_cost.py test_each_unavailable_kind_carries_its_pinned_action_text; period-cost-report/SKILL.md; docs/transcript-analysis.md]` anchors: row47
50. In PR 2b, when several merged PRs share a head name and the newest one merged too recently to record, the run warns and exits 1, in answer to what PR 2b should have to do about such a name losing its cost. `[engineer-verified: "Warn and exit 1 but keep in mind several PRs sharing a branch name is hypothetical. I intentionally don’t allow that as convention"]` anchors: row41
51. The warning says that this name's cost is not recorded yet and can be lost. This is the session's option description for row 50, not the engineer's words. `[unverified]` anchors: row50
52. In this repository, 10 head names have more than one merged same-repository PR, out of 1,284 merged PRs. The latest case has three PRs, the last merged on 2026-11-10. So shared names have occurred here, although row 50's answer calls them hypothetical. Row 50's rule is the same either way. `[verified: the session that wrote this plan ran gh pr list --state merged --limit 5000 on this repository]` anchors: row50
53. `claude/.claude/scripts/transcript_analysis/pr_link.py` and `claude/.claude/scripts/tests/test_transcript_pr_link.py` join this plan's Critical files, in answer to whether this PR should fix `pr-link` showing `none` when `gh pr list` prints nothing. `[engineer-verified: "Fix it here (Recommended)"]` anchors: root
54. `pr-link` calls `gh` without `gh_cli.py`'s call helper, once per branch for the PR and twice for its comment counts. It reads empty `gh pr list` output as an empty list and shows `none`. For output that is not JSON, colored output included, it prints a failure line and shows `gh-err`. Its comment calls print nothing for a PR with no comments, so empty output from them is not a failure. `[verified: pr_link.py cmd_pr_link, _pr_link_gh_failure_kind, by reading]` anchors: row53
55. Raising `period-cost`'s limit of 1,000 PRs leaves this plan's scope, as a follow-up. `[engineer-verified: "Follow up later (Recommended)"]` anchors: row32
56. In this repository, the 1,000 PRs that `period-cost` can list go back to 2026-05-28. So its reports on recent months are complete here, although its cut-list notice still shows. `[verified: the session that wrote this plan ran gh pr list --state all --limit 1000 on this repository]` anchors: row55
57. `gh pr list` returns the most recently created PRs first, so a cut drops the ones created earliest. A PR opened long ago and merged yesterday can be among them. Row 56's dates fit this order, but nobody checked the order itself. `[unverified]` anchors: row30
58. `gh pr list --state closed` may return merged PRs too. Then the second list of `workstream-cost` is at least as long as the first, and the docstring of `_gh_discover_closed_unmerged_pr_branches`, which says that the two states never overlap, is wrong. The branches with no PR come out the same either way, because a branch that either list names is left out. Verification has the check. `[unverified]` anchors: row44
59. A `pr-cost` run also reads the sessions in the branch-records archive, and nothing prunes that archive. So the number of branches with local activity grows with the repository's history. `[verified: docs/pr-cost.md § "Upgrading an existing ledger" and § "Write-time check failures"]` anchors: row30
60. This plan goes ahead at its `Projected diff:` without a split. `[engineer-verified: "Proceed anyway"]` anchors: root
61. `pr-link` dropping `GH_FORCE_TTY` and `CLICOLOR_FORCE` from the environment it gives `gh` stays in this plan's scope. `[engineer-verified: "Keep it (Recommended)"]` anchors: root

## Critical files

One `code-writer` dispatch, verified with `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. The series plan's edits are not part of that dispatch.

- `claude/.claude/scripts/transcript_analysis/gh_cli.py`:
  - The list changes in the Approach: two new constants, limit and timeout arguments on `_gh_pr_list`, the line for a cut list in both listing helpers, and the empty-output status with its error line in both.
  - Each listing helper returns its result together with whether the list was cut. It counts what `gh` returned, before it drops or merges anything. The printed line, the exit and the later notes all follow that one answer. A payload that is not a list counts as not cut, because `_require_well_formed_merged_prs` refuses it later.
  - The command name on `_resolve_pinned_gh_repo`, `_pr_cost_abort_on_gh_failure` and both listing helpers. Every line they print uses it, the cut-list line included, and they pass it to the calls they make. The default stays `pr-cost`, as on `_gh_pr_list`.
  - One helper holds the words that say no row was captured and gives them only for `pr-cost`. The lines that `pr-cost` prints today do not change, and its new empty-output line says it too.
  - The comments on the new constants give the measurement in row 31 and the room it leaves. The comment on `_PR_COST_GH_PR_LIST_LIMIT` must stop saying that this repository has a few hundred merged PRs. Any comment or docstring that names `_GH_PR_LIST_TIMEOUT_S` as the only bulk-list timeout is corrected.
  - One function builds the environment without the two color variables. `_gh_call_with_backoff` uses it for a call that passes `env` and for one that does not.
  - The docstring of `_gh_discover_closed_unmerged_pr_branches`, if the check for row 58 finds a merged PR.
- `claude/.claude/scripts/transcript_analysis/pr_cost.py`:
  - `_require_well_formed_merged_prs` checks the three sizes, and its message names them.
  - `_new_pr_cost_row` reads the sizes without a default.
  - Over a cut list, the `--pr N` refusal, the two skip lines and the uncaptured heading carry the note from the Approach. Their text does not change for a full list.
  - A `--record` run over a cut list exits 1 at the end, through the check that already exits 1 for a refused `--force` (row 8). Its closing line prints after the `--all-accounts` summary and before the count line of rows with failed cells, which `docs/pr-cost.md` describes as the last line. The `_pr_cost_report` docstring names this case.
- `claude/.claude/scripts/transcript_analysis/workstream_cost.py`: `cmd_workstream_cost` passes `workstream-cost` to the origin lookup, `_resolve_pinned_gh_repo` and both listing helpers. Its heading carries the note when either list was cut.
- `claude/.claude/scripts/transcript_analysis/pr_link.py`:
  - Empty `gh pr list` output takes the path of a failed call, and `_pr_link_gh_failure_kind` gets a kind for it, separate from the one for text that is not JSON.
  - Its three `gh` calls get the environment from `gh_cli.py`'s new function.
- `claude/.claude/scripts/transcript_analysis/period_cost.py`:
  - The new status maps to the `unparseable` kind. Without the entry it would show as `unexpected payload` (row 49).
  - The action text for `unparseable` says that `gh pr list` printed nothing or text that is not JSON, and still says to report it.
  - The docstring that says empty output means a repository with no PRs.
- `claude/.claude/scripts/tests/test_transcript_gh_cli.py`: new tests, and the existing ones that pin the limit, empty output as an empty result, `env` passed as `None`, and what the two listing helpers return. The existing tests of `pr-cost`'s exact error lines, and `test_env_argument_reaches_subprocess_run`, stay as they are.
- `claude/.claude/scripts/tests/test_transcript_workstream_cost.py`: the new tests of the error lines and of a cut list. Its `gh` test double must be able to give each list a failed call, empty output or text that is not JSON.
- `claude/.claude/scripts/tests/test_transcript_pr_link.py`: the new tests of empty output and of the environment.
- `claude/.claude/scripts/tests/test_transcript_period_cost.py`:
  - `test_empty_stdout_and_an_empty_array_both_read_as_a_repository_with_no_prs` pins that reading. The empty array keeps it, and empty output becomes the `unparseable` kind.
  - The tables that pin each status's kind and each kind's action text follow the change.
  - The tests of which `gh` token variables a list call carries stay as they are.
- `claude/.claude/scripts/tests/test_transcript_pr_cost_capture_scope.py`:
  - `_PAYLOAD_REFUSAL_LINE` follows the new message.
  - In every refusal case, the bad entry is valid in every field, the three sizes included, except the one its id names. So `_GOOD_ENTRY` and `_FLAGLESS_ENTRY` gain the sizes, and the cases `missing-number`, `missing-head-ref-name` and `missing-merged-at` build their entry from `_GOOD_ENTRY`. Otherwise these cases would pass because of the missing sizes.
  - The new size and cut-list tests go here, because the merged-PR payload tests are already here and the file has room under the line limit.
- `docs/pr-cost.md`:
  - § "Default (read) output": what the uncaptured heading says over a cut list.
  - § "`--record`'s capture": the merged-PR payload rule gains the three sizes and empty output. A new passage covers a cut list: what is recorded, that the run exits 1 every time, that a PR outside the list is never recorded, and how a head name shared with one is graded.
  - § "Write-time check failures": what exit 1 means, with and without the count line, gains the cut list and its closing line.
  - § "Upgrading an existing ledger": the sentence that gives 1,000 as the number of merged PRs listed points to the limit's home below instead. The section also says that the first run after this change can record older PRs, that those rows are permanent, and that rows already written over a cut list are not repaired.
- `docs/transcript-analysis.md`:
  - The limit under `review-cost-by-size`'s "Known limits", which `docs/pr-cost.md` already names as the number's home. The time a listing takes per 1,000 PRs and the 900 seconds go there too.
  - § "pr-cost": the exit 1 reasons, and a pointer to the listing time.
  - § "workstream-cost": what `--check-pr-status` does over a cut list and on empty output, that it lists twice, and a pointer to the listing time.
  - § "pr-link": the new failure kind.
  - § "period-cost": that the `unparseable` kind covers empty output.
- `docs/transcript-analysis-architecture.md`: the description of `gh_cli.py`:
  - the new status, the functions that take a command name, and the names that `pr_link.py` reads;
  - which timeout bounds each caller of `_gh_pr_list`, because `_GH_PR_LIST_TIMEOUT_S` no longer bounds the two listing helpers;
  - what `gh` receives when a caller passes `env`, and when it does not.
- `CHANGELOG.md`: one entry under "Changed". It covers:
  - the new limit, the cut-list line and its exit 1, and the two new refusals;
  - the older PRs that the first run can record, for good;
  - that a ledger can already hold a row with an unlisted older PR's spend, graded `high` or `medium`, which nothing repairs;
  - that the commands work with `GH_FORCE_TTY` or `CLICOLOR_FORCE` set;
  - what changes for `period-cost`, `pr-link` and `workstream-cost`, including the name in `workstream-cost`'s errors.
- `code-file-size-exceptions.toml`: new line counts for the files above that it lists.

**The series plan:** `.claude/plans/automate-cost-ledger.md`. The session commits these edits with this plan, before the `code-writer` dispatch:

- PR 2 becomes PR 2a, this plan, and PR 2b, whose entry is below. Every other PR keeps its number. No trigger lands before both have merged, and the Approach's count of PRs becomes eight.
- The given that changing a ledger column needs a decision outside that plan: the decision is made (row 24).
- PR 3's questions:
  - The one about glob values goes, because PR 2b removes the flags.
  - The one about total waiting time is now about the one list call, which can take about 90 minutes to give up.
  - A new one asks for a faster listing, because every automatic run pays for the whole list.
- PR 5's entry: the notice covers a run that exits 1 over a cut list, and one that exits 1 over a shared head name whose newest PR is too recent (row 50). It no longer covers a branch skipped after a failed `gh pr view` call.
- The excluded item about fewer `gh pr view` calls for a shared head name is settled by PR 2b.
- A follow-up outside the series: `period-cost`'s limit of 1,000 PRs (rows 55 and 56).

**PR 2b's entry in the series plan** says the following. Its row numbers cite this plan's ledger, by this file's path, instead of repeating the evidence.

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
  - The test double in `_pr_cost_helpers.py` loses its `gh pr view` and `git cat-file` answers. It raises on an unknown command, so every `--record` test then proves that no such call is made. The four tests that make the call fail go (row 13).
  - `test_transcript_pr_cost_enrichment_order.py` needs a new name, in `TEST_FILES` too.
  - `ledger_rounds.py` and four comments or docstrings in `gh_cli.py` explain a degraded status by the call.
  - `review-loop-cost-audit/SKILL.md` ties its default glob to a removed flag, and the command table in `transcript-analysis/SKILL.md` promises the seven columns' data.
  - The unreleased changelog entry about calling `gh pr view` less often is replaced.
- **Size:** about 1,010 changed lines, two-thirds of them removals. This is an estimate, not a measurement.

**Reuse:** `_arrange_record_run`, `_run_record`, `_merged_pr` and `_ledger_rows` from `_pr_cost_helpers.py`, and `_stub_merged_prs` from `_pr_cost_record_helpers.py`.

The estimate for this PR is 160 lines of code, 270 of tests and 70 of docs, changelog and size table. None of it was measured on a trial change. The estimate before this revision was 300. `pr-link`, the notes over a cut list and their tests make up most of the difference.

Projected diff: about 500 changed lines.

## Verification

Commands, from `CLAUDE.md` § "Commands":

```bash
scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py
scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/
```

No test runs `--record` against a real ledger or calls the real `gh`.

**New tests:**

1. Both listing helpers pass the new limit and timeout, which the test spells out. A call to `_gh_pr_list` that gives neither, as `period-cost` makes, still passes today's values.
2. With the limit replaced by a small number, a list that reaches it prints one line that names the list and the limit, and one that is one PR short prints nothing. This runs for the merged and the closed helper. In the closed list that reaches the limit, two PRs share a head name, so a count of names would fall short.
3. Runs of `_pr_cost_report` over a cut merged-PR list, with the limit replaced the same way. The list reaches the limit only when its cross-repository PR counts.
   - `--record` writes the row it can match, prints the cut-list line, prints the closing reason after its last `recorded` line, and exits 1.
   - `--record` when no local branch has a listed PR writes no row, puts the note on its skip line, and still exits 1 with the closing reason.
   - `--record` on a branch whose listed PRs are all cross-repository puts the note on that skip line.
   - `--record --pr N` for a PR outside the list refuses with the note and exits 1.
   - A read run prints the cut-list line, puts the note on the uncaptured heading, and does not exit 1.
4. `gh pr list` exits 0 with empty output. `_gh_pr_list` returns the new status, and each listing helper exits 1 with a line that says `gh pr list` printed nothing and does not call the output JSON. `[]` still reads as no PRs in all three.
5. A merged PR with one size missing, or given as a string, `null` or `true`, makes `_require_well_formed_merged_prs` exit 1 with its refusal line. This runs for each of the three sizes.
6. The environment `gh` gets equals the caller's `env` minus the two color variables. With no `env`, it equals the process's own minus the same two. Comparing the whole environment shows that nothing was added.
7. `workstream-cost --check-pr-status` stops with an error line that starts with `workstream-cost:`, and no error line names `pr-cost` or speaks of a row. A failing `gh` call uses an auth error, which is not retried. The run exits 2 when `gh repo view` names another repository and 1 in the other cases:
   - the origin lookup fails;
   - `gh repo view` fails or prints nothing;
   - either list fails, prints nothing or prints text that is not JSON.
8. `workstream-cost --check-pr-status` over a cut merged list, and over a cut closed list, prints a line that starts with `workstream-cost:`, puts the note on its heading and exits 0.
9. `pr-link` with two branches, where `gh pr list` prints nothing for the first. That row shows `gh-err` and not `none`, one failure line says that `gh` printed nothing, and the second branch gets its normal row.
10. With both color variables set, none of `pr-link`'s three `gh` calls receives them.

Tests 2, 3, 4 and 8 give the repository, the host, a branch and `gh`'s own error output distinctive values, and check that none of them appears in anything printed to stderr.

**Prove each test can fail:**

- Add the two new constants first and nothing else, so that a test that replaces the limit does not fail in its setup. Then write the tests and confirm that each one fails on an assertion. These cases pass there, because they pin behavior that stays: the call without arguments in test 1, the one-short list in test 2, and the `[]` case in test 4.
- Confirm these details with a temporary edit to the finished code:
  - Test 2 fails for the closed list when the helper counts the names it returns.
  - The first case of test 3 fails when the run exits at the cut list before it records, and when only joinable PRs count.
  - The second case of test 3 fails when the exit depends on a written row.
  - The read case of test 3 fails when the exit does not depend on `--record`.
  - Test 6 fails when the process's environment is merged into the one the caller passed.

**Before the `code-writer` dispatch,** the session runs `gh pr list --state closed --limit 100 --json state` in this repository (row 58). If any entry is `MERGED`, the dispatch includes the docstring correction, and the docs say that `workstream-cost` lists the merged PRs twice.

**Before the PR opens:**

- The session runs `pr-cost` once in read mode from this branch, in this repository. Read mode writes nothing. The run must exit 0 with no cut-list line, which also shows that the real list passes the size check (row 45). If it does not pass, stop and tell the engineer.
- `grep` for `1000 merged`, `limit 1000` and `few hundred merged` over `claude/`, `claude-skills/` and `docs/` finds only text about `period-cost`'s own limit. Dated reports and committed plans are records and stay as they are.
- The series plan holds every item listed for PR 2b's entry.

## Out of scope

- **Removing the `gh pr view` call, and everything else in PR 2b's entry.** It ships as its own PR (row 42).
- **Repairing rows already in a ledger.** A re-record would recompute old figures from whatever transcripts survive, and the append is permanent.
- **A time limit on a whole run, and a faster listing.** The series plan carries both as questions for PR 3's plan, which designs the automatic run.
- **The limit and timeout that `period-cost` uses.** It already reports a cut list (row 32). The limit is a follow-up in the series plan (row 55).
- **One listing in place of `workstream-cost`'s two.** It would halve the time only if the closed list also holds the merged PRs, which is unchecked (row 58).
- **Retries and exit codes in `pr-link`.** A failed call stays a line and a table cell, as today.
