# ci-watch.sh: retry while checks register, and one home for CI fallback guidance

## Context

Goal: make `ci-watch.sh` the single source of CI status and CI fallback guidance, and stop it from reporting "no CI" for a repo that has CI.

Ask: "I think that instruction should be standardized and point to ci watch instead." "I really don't want fallbacks duplicated - that logic should be standardized" "sometimes ci watch exits too early and agents wrongly conclude there is no CI for a repo that has it" "I don't think the follow-up is worth building at all, because people should just have a classic token, or they should just not use tokens at all and use the login where this is not a problem."

Problem: skill prose (`ready-for-review/SKILL.md`'s CI-watch fallbacks and Completion line, `pr-description/SKILL.md`'s CI bullet) tells the reader to run `gh pr checks <n>`. Run bare, that command fails under a fine-grained PAT. `ci-watch.sh` does not have that problem: `gh_with_checks_token` sends its Checks reads through `CI_CHECKS_GH_TOKEN`, a classic PAT. Separately, `ci-watch.sh` reports `CI_RESULT: none` when no check has registered yet at gh's first poll, and agents then conclude the repo has no CI.

Why now: the engineer hit both failures in practice.

Intended outcome:
- No skill names `gh pr checks`. The skills point at `ci-watch.sh` and map its result tokens to reports.
- `ci-watch.sh` waits up to 2 minutes for checks to register before reporting, and its result distinguishes "nothing registered" from "no workflow file".
- `ci-watch.sh` keeps today's `gh pr checks --watch`, run through `CI_CHECKS_GH_TOKEN`, as its only source. No Actions or commit-status fallback is built.

## Approach

`ci-watch.sh` keeps today's `gh pr checks --watch` and retries it, up to 5 attempts 30 seconds apart, while it reports zero checks. If the last attempt still finds none, the script reports `unregistered` when this checkout's `HEAD` has a workflow file and `none` when it has not, and neither reason says the repo has no CI. `ready-for-review` and `pr-description` point at the script's result and name no `gh pr checks` command.

**Root:** `ci-watch.sh` reports `CI_RESULT: none` when gh's first `--watch` poll finds no check, which happens right after a push or a PR opening in a repo that has CI, and agents read `none` as "no CI". Separately, skill prose sends readers to a bare `gh pr checks <n>`, which fails under a fine-grained PAT (G1), while `ci-watch.sh` sends its Checks reads through `CI_CHECKS_GH_TOKEN` (`ci-watch.sh:248-257`).

**Givens:**
- G1 — Fine-grained PATs cannot read the Checks API. GitHub imposes this. `[unverified]` `docs/scripts.md:354` says so and cites cli/cli#12597, and the Context reports the engineer hit it. This plan runs no read under a fine-grained PAT.
- G2 — No GitHub documentation bounds how long checks take to register after a push. GitHub owns registration. `[unverified]` No search ran. Row 1's window is the engineer's choice, not a measured bound.
- G4 — `gh pr checks` reports zero checks as an error whose text holds `no checks reported`, for `--json` as well as `--watch`. gh owns its output. `[verified: .claude/plans/defer-ci-check-to-end.md:106-124, a read of cli/cli's checks.go in the gh 2.97.0 era]` It was not re-read for gh 2.103.3. The early exits the `Ask:` line reports fit it, since `ci-watch.sh` reaches `none` only on that text (row 5).

**Assumptions:**
1. `[engineer-verified: "2 minutes"]` The registration window is 2 minutes. The question this answered said that when the wait ends with nothing, the script reports "workflows exist but nothing registered — status unknown", not "no CI".
2. `[engineer-verified: "30s (Recommended)"]` The loop polls every 30 seconds.
3. `[engineer-verified: "Follow-up (Recommended)"]` `review-pr-acquire.sh` does not adopt the new lib in this change.
5. `[verified: ci-watch.sh:276-284]` A `no checks reported` match in `--watch` output is the only path to `CI_RESULT: none`. With G4, a push whose checks have not registered yet reports `none`.
6. `[verified: ci-watch.sh:265-274]` `LAUNCH_SHA` is the PR's `headRefOid` read at launch, not the commit the session pushed.
16. `[verified: claude/.claude/tests/helpers.py:1548-1558]` `init_git_repo_with_commit` builds a repo whose `HEAD` resolves, and its `file_name` may sit under `.github/workflows/`.
20. `[verified: Grep of every SKILL.md in this worktree, this session]` `gh pr checks` appears in skill bodies only at `ready-for-review/SKILL.md:172,182,183,187` and `pr-description/SKILL.md:190`.
21. `[verified: claude-skills/skills/tests/test_ready_for_review_skill.py:570-598; Step 3 report for test_review_ledger_wiring.py:385-391]` In the region this plan edits, tests pin only the `## CI watch (out-of-band)` heading and the "Land the fix" clause. Line 152 is pinned through "nor report ready." and stays unedited.
22. `[verified: docs/scripts.md:327-343]` Seven script entries there defer details to the script's own usage text. Two of them, at `:327` and `:329`, defer their exact stdout lines.
23. `[verified: docs/scripts.md:325; review-pr-acquire.sh:60,148]` Both point into the `ci-watch.sh` entry's `CI_CHECKS_GH_TOKEN` explanation, so that explanation stays.
24. anchors: root `[engineer-verified: "Split now"]` This plan is split. This branch carries the registration-race fix and skill prose as PR 1. The Actions and commit-status fallback moves to a follow-up PR. The question shown said neither half gets under 400 changed lines.
25. anchors: root `[engineer-verified: "Keep in scope"]` `CHANGELOG.md` stays in this plan's scope.
26. anchors: root `[engineer-verified: "Keep, reworded"]` M2's HEAD target stays in this plan's scope, with no fail-fast check. The error reason it gives when the PR head never matches HEAD tells the reader to sync this checkout with the PR branch (pull or push), then re-run `ci-watch.sh <n>`.
29. `[unverified]` GitHub Actions loads workflow files only directly under `.github/workflows/`, not from its subdirectories. No GitHub doc was fetched this session.
32. `[verified: claude/.claude/scripts/tests/conftest.py:85-112]` `_base_test_env`, which `_shimmed_env` builds on, keeps inherited `GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR` and `GIT_INDEX_FILE`. Only `_clean_env` strips them, through `_INHERITED_GIT_VARIABLES`.
35. anchors: root `[engineer-verified: "Proceed (Recommended)"]` This plan goes ahead at its `Projected diff:` of about 2,000 lines without a further trim.
36. anchors: root `[engineer-verified: "Keep (Recommended)"]` The `gh pr checks` tripwire in `test_ready_for_review_skill.py` stays in this plan's scope.
37. anchors: root `[engineer-verified: "Keep in this PR (Recommended)"]` The rewrite of `docs/scripts.md:356-358`'s classic-PAT advice stays in this plan's scope.
38. `[verified: git-ls-tree(1), the installed man page's DESCRIPTION, OPTIONS and OUTPUT FORMAT sections]` `git ls-tree` takes `<path>` relative to the working directory, and "the current working directory can be ignored by passing --full-tree option". `--full-tree` "Implies --full-name", so paths print from the repo root. The default record is `%(objectmode) %(objecttype) %(objectname)%x09%(path)`, and `-l` adds `%(objectsize:padded)` before the tab.
43. `[verified: claude/.claude/hooks/require-ready-for-review.sh:4-6,16-29]` The gate denies the session's `gh pr create`, and its `git push` to a branch with an open PR. Only a completion marker holding the current `HEAD`, or for a push a live `/ready-for-review` active marker, releases it.
44. anchors: root `[engineer-verified: "Proceed (Recommended)"]` This plan goes ahead at its `Projected diff:` of about 2,250 lines without a further trim.
45. anchors: root `[engineer-verified: "I don't think the follow-up is worth building at all"]` The Actions and commit-status fallback leaves this plan's scope, and no follow-up PR builds it.
46. anchors: root `[engineer-verified: "We should have had the lighter design."]` This plan keeps `gh pr checks --watch` and retries it while it reports zero checks, in place of a script-owned poll loop. The question this answered named the lighter design as a retry around `--watch` of about 200–300 changed lines.
47. anchors: root `[engineer-verified: "Move to PR 2 (Recommended)"]` The rewrite of `docs/scripts.md:356-358`'s classic-PAT advice leaves this plan's scope. With no follow-up PR (row 45), no PR in this series carries it.
48. anchors: root `[engineer-verified: "Yeah"]` M2's HEAD target leaves this plan's scope, and `LAUNCH_SHA` stays the PR's `headRefOid`. The question this answered was "Shall I rewrite the plan around the lighter design, with the HEAD-commit check dropped and the PAT docs moved out as you chose?"
52. `[unverified]` `git ls-tree <tree> <dir>/`, with the trailing slash, lists the directory's direct entries without recursing. Without the slash it lists the directory's own entry. The expiry cases run real git, so a wrong form fails them.
53. `[unverified]` With `core.quotePath=false`, `git ls-tree` prints bytes at or above 0x80 unquoted, while quotes, backslashes and control characters stay quoted. The non-ASCII expiry case pins the first half, and the newline expiry case pins the second.
54. `[verified: claude/.claude/scripts/tests/test_ci_watch.py:47-149,192-211]` The gh shim matches exact argv, `--watch`'s included, and keeps no per-call state. `_parse_token_log` and `_parse_repo_host_log` key by call name, so only the last call of each kind survives.
55. `[verified: Grep of test_ci_watch.py for "no checks reported", this session]` Only `test_zero_checks_reports_none` (`:270-280`) reaches the zero-check path. Every other test resolves on its first `--watch` call, so no existing test reaches the retry.
56. `[verified: code-file-size-exceptions.toml:277-280; docs/design-decisions/code-file-line-limit.md:47-50,79]` `test_ci_watch.py` sits on a "split pending" row whose `ceiling`, 2,212, must equal its line count exactly. A change that grows the file rewrites the ceiling, as the 325 growth PRs that doc counts did.
57. `[verified: claude-skills/skills/tests/_skill_md_helpers.py:64-69]` `_all_skill_md_paths()` returns every `SKILL.md` under the skills directory and under plugin skill directories.
58. `[verified: claude/.claude/rules/shell-script-conventions.md, "Extract pure bash" bullet]` The rule moves pure bash into a sourced `_<topic>-lib.sh` with direct tests, and keeps one subprocess case per branch. M13's function calls `git` and exits, so it is not pure bash, and each of its branches gets one subprocess case. It stays in `ci-watch.sh`.
59. `[verified: claude/.claude/hooks/require-ready-for-review.sh:116-118]` A Bash call whose text merely mentions `gh pr create` or `gh pr ready`, an `echo` or a commit message included, is denied whether or not a gate run is active.
60. `[verified: claude/.claude/scripts/tests/conftest.py:291-304,1798-1805; claude/.claude/scripts/_direnv-lib.sh:31-34; claude/.claude/scripts/tests/test_ci_watch.py:1220-1221; claude/.claude/tests/helpers.py:3255,3466-3519]` The stalling direnv shim sleeps through Python's `time.sleep`, and `direnv_export_bash` caps through `_lib_capped_for` and `timeout`, not `sleep`. One test takes the first PATH entry as the gh shim's directory and writes the scaled `timeout` shim and its marker directory there. The autouse unwarmed-stub guard then fails that test's launch for any executable in that directory whose shebang is a `bash` or `sh` one and whose second line is not the prewarm guard line. It skips every other shebang. A `#!/usr/bin/env python3` `sleep` shim in that directory therefore changes no existing test, while a bash one not written through `helpers.write_prewarmed_stub` fails that test.
61. `[verified: claude/.claude/scripts/tests/conftest.py:421,459,473,528]` Subprocess runs in this test directory bound themselves with `timeout=60`.
62. anchors: root `[engineer-verified: "Drop it (Recommended)"]` The rewrite of `docs/scripts.md:356-358`'s classic-PAT advice is dropped, not moved. The question this answered asked what happens to the rewrite now that PR 2 is cancelled.
63. anchors: root `[engineer-verified: "Yes, that's fine (Recommended)"]` M13 reads this checkout's `HEAD` tree for the workflow-file check, while the watch no longer waits for the PR head to equal `HEAD`. The question this answered asked whether that is what dropping the HEAD-commit check meant.
64. `[unverified]` GitHub runs no `pull_request` workflow while the PR has a merge conflict. No GitHub doc was fetched this session. M14's `unregistered` reason names it only as one cause a re-run will not fix.

Rows 45–48 supersede rows 24, 26, 35, 37 and 44, which stay as the record of earlier answers. Row 62 settles row 47's destination: the rewrite is dropped. Row 3's "the new lib" is stale, because under row 46's design this change adds no lib. Row 3's remaining claim, that `review-pr-acquire.sh` is unchanged, still holds. Mechanism numbers start at M12, because rows 26 and 48 name the earlier draft's M2.

**Mechanisms:**
- **M12 — Retry `--watch` while it reports zero checks.** anchors: root, row1, row2, row5, row46.
  - Two named constants: `POLL_INTERVAL_SECONDS=30` (row 2) and `WATCH_ATTEMPTS=5`. One comment line above them states that no vendor-documented bound on check registration exists (G2).
  - The loop runs today's call, `gh_with_checks_token pr checks "$PR_NUMBER" --watch` (`:279`), unchanged, up to 5 times. It retries only while the output holds `no checks reported` (G4). Reads land at about 0, 30, 60, 90 and 120 seconds, plus gh's call time.
  - The window is (`WATCH_ATTEMPTS` − 1) × `POLL_INTERVAL_SECONDS` = 120 seconds, measured to the start of the last read (row 1). M14's reasons and M16's tests use this formula.
  - The match is `[[ "$WATCH_OUTPUT" == *"no checks reported"* ]]`. It replaces `:281`'s `printf | grep -q`, whose early `grep -q` exit can SIGPIPE the writer under `pipefail`.
  - Before each retry, one stderr line says no check has registered yet and when the next attempt runs. Then the loop runs `sleep "$POLL_INTERVAL_SECONDS"`. The counter is written `n=$((n + 1))`, never `(( n++ ))` (`shell-script-conventions.md`).
  - Any other `--watch` result leaves the loop for today's `--json` read (`:286-299`), unchanged except for M14's reason prefix.
  - Set aside:
    - A script-owned poll loop (row 46).
    - One fixed 120-second sleep before a single `--watch`. It delays every run, including runs whose checks registered at once.
    - `--watch` alone. It returns at zero checks (G4).
- **M13 — At expiry, `HEAD`'s tree picks the token.** anchors: root, row1, row6, row29, row38, row48, row52, row53, row58, row63.
  - One function runs `git -c core.quotePath=false ls-tree --full-tree --name-only HEAD .github/workflows/` inside an `if ! paths=$(...)` guard, then matches each listed path against `*.yml` and `*.yaml`.
    - `--full-tree` reads from the repo root from any working directory (row 38).
    - The trailing slash lists the directory's direct entries (row 52).
    - `core.quotePath=false` keeps a non-ASCII name unquoted, so it still ends in `.yml` (row 53).
  - A match gives `CI_RESULT: unregistered <reason>`, and no match gives `CI_RESULT: none <reason>`. A failed `ls-tree`, from no repo, no commit or no `git`, gives `unregistered`, never `none`. Each exits 0, as `none` does today.
  - A directory whose name ends in `.yml` also gives `unregistered`. That errs away from "no CI".
  - Set aside:
    - `$LAUNCH_SHA`'s tree. It is the PR head, which this checkout may not hold (row 6).
    - The index, through `git ls-files`. It holds staged changes that were never pushed.
    - A `gh api` read of the repo's workflows. It adds a call and a token-permission question that the local tree answers without either.
  - The function stays in `ci-watch.sh`, not a lib (row 58).
- **M14 — Reasons and the header.** anchors: root, row1, row6, row22, row63, row64.
  - Each `none` and `unregistered` reason says what was observed and names the next step, re-running `ci-watch.sh <n>` in the background. Neither says "no CI", and no reason names `gh pr checks`.
    - `none`: no check registered within the window, and this checkout's `HEAD`, which may not be the PR head, has no workflow file directly under `.github/workflows/`. If this PR should have checks, from its own workflows or an app outside Actions, re-run.
    - `unregistered`: no check registered within the window, though `HEAD` has workflow file `<path>`, or its workflow directory could not be read. Checks may still register, so re-run. If this commit triggers no workflow, through event or path filters or a merge conflict (row 64), a re-run will not help.
    - Both state the window in seconds, computed from the two constants by M12's formula, not as a literal.
  - Neither reason carries a token hint (Out of scope).
  - `:295`'s prefix "gh pr checks --json failed after --watch resolved" becomes "the Checks read failed". The hints at `:291` and `:293` stay as they are.
  - Header:
    - The output contract gains `unregistered <reason>` and gives `none` a `<reason>`.
    - `:18`'s "Two gh pr checks calls" and `:23`'s "the two `gh pr checks` calls" stop counting calls.
    - The comment at `:276-278` adds the retry.
    - The header stays the contract's one home, and `docs/scripts.md` defers to it (row 22).
- **M15 — The skills map tokens and name no `gh pr checks`.** anchors: root, row20, row21, row36, row48, row57.
  - `ready-for-review`'s token table (`:180-184`) becomes two rows. `CI_RESULT: checks <json>`: resolve below. Any other `CI_RESULT` line: report its reason for PR `<n>`, then stop.
  - The Completion CI line (`:172`) drops "or check `gh pr checks <n>` yourself".
  - The staleness step (`:187`) keeps both its checks. Its failure report swaps "check `gh pr checks <n>` yourself" for re-launching the CI watch. It also drops "same as a `CI_RESULT: error` above", which names a row the table no longer has.
  - The bucket table stays as it is, its `pending` row included.
  - `pr-description/SKILL.md:189-190` says CI status belongs to `ready-for-review/SKILL.md` § "CI watch (out-of-band)", with the citation on one line (`.claude/rules/citation-grammar.md`).
  - A text-match tripwire keeps `gh pr checks` out of every `SKILL.md` (row 36).
- **M16 — The tests grow `test_ci_watch.py`.** anchors: row16, row32, row54, row55, row56, row60, row61.
  - The gh shim's `watch_output` takes a string or a list. A list is served one entry per call, in order, with the last repeating, through a counter file beside the shim.
  - An optional call log takes one line per gh call (`view`, `watch` or `json`), and the `sleep` shim appends `sleep <arg>` to it. Order and sleep counts read that log.
  - `fake_gh` writes a `sleep` shim beside the gh shim, in the first PATH entry, the directory `:1220` already locates that way. The shim logs when given a call log and returns 0 at once.
    - It is a `#!/usr/bin/env python3` script like the gh shim, which the unwarmed-stub guard skips (row 60).
    - Set aside: a bash stub through `helpers.write_prewarmed_stub`. It also passes the guard, but it execs the stub once at write time on every `fake_gh` call.
  - `fake_gh` also strips `_INHERITED_GIT_VARIABLES` from the env (row 32), so an outer `GIT_DIR` cannot redirect the expiry cases' `ls-tree`.
  - `_run` takes an optional `cwd` and passes `timeout=60` (row 61), so a retry loop that never ends fails its test instead of hanging the suite.
  - The values the script emits or parses, `30`, the 5 attempts, `no checks reported` and the token names, are module constants spelled out in the test file, not read from the script. The test module computes the 120-second window from its own two constants by M12's formula.
  - No new module, and no `conftest.py` edit.

## Critical files

One `code-writer` dispatch. The script, its tests and the prose share the token names and reason wording, and each file's edit is small, so a split would restate that background in both prompts. Verify with `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`, then `scripts/venv-run.sh shellcheck claude/.claude/scripts/ci-watch.sh`, then `scripts/venv-run.sh ruff check claude/.claude/scripts/tests/ claude-skills/skills/tests/`. The session then runs `/skill-review` on both `SKILL.md` diffs.

- `claude/.claude/scripts/ci-watch.sh`: M12, M13 and M14. Reuse `gh_with_checks_token` (`:248-257`), the cross-host gate (`:231-244`), `STDERR_FILE` and its trap (`:259-263`), and `LAUNCH_SHA` from `headRefOid` (`:265-274`), all unchanged.
- `claude/.claude/scripts/tests/test_ci_watch.py`: M16, and the cases under Verification. Update the module docstring (`:1-10`) for the retry. Reuse `init_git_repo_with_commit` (`helpers.py:1548`) for each repo case.
- `code-file-size-exceptions.toml`: set `test_ci_watch.py`'s `ceiling` (`:278`) to the file's new line count.
- `claude-skills/skills/ready-for-review/SKILL.md`: M15's edits at `:172`, `:180-184` and `:187`. Leave `:128`, `:152` and the "Land the fix" clause byte-identical (row 21).
- `claude-skills/skills/pr-description/SKILL.md`: `:189-190` per M15.
- `claude-skills/skills/tests/test_ready_for_review_skill.py`: a tripwire, labelled as a text match, asserting that no file at a path from `_all_skill_md_paths()` (row 57) has text containing `gh pr checks`. It also asserts that the paths include `ready-for-review/SKILL.md` and `pr-description/SKILL.md`, so an empty set cannot pass.
- `docs/scripts.md`, the `ci-watch.sh` entry:
  - Replace the token list (`:348-351`) with one line pointing at the script header for the tokens (row 22), and one line on the retry window.
  - Reword each count of calls:
    - `:352`'s "for the two `gh pr checks` calls" becomes "for every `gh pr checks` call".
    - `:354`'s "403s on both calls" becomes "403s on every call".
    - `:361`'s "for both `gh pr checks` calls" becomes "for every `gh pr checks` call".
  - `:379`'s "called before either Checks-API call" becomes "called before any Checks-API call".
  - Leave `:356-358` (row 47) and the `CI_CHECKS_GH_TOKEN` explanation (row 23) as they are.
- `CHANGELOG.md`: one `### Changed` entry under `[Unreleased]` (row 25). It covers the retry window, the `unregistered` token and the skills' pointer to the watch. It tells readers to re-invoke `/ready-for-review` after pulling, because a session keeps the skill text it loaded, and that text's token table has no `unregistered` row.

Projected diff: about 300 lines, about two-thirds of them in `test_ci_watch.py`.

## Verification

No live probe runs before the code. The retry keeps today's `--watch` call and its zero-check match (G4, row 5). A separate `type sleep` check is not needed either: if bash resolved `sleep` as a builtin, the cases' `sleep 30` log entries would be missing and those cases would fail.

**After implementation:**
- `select-tests.py` passes, and `shellcheck` and `ruff check` are clean on the dispatch's paths.
- `test_ci_watch.py` covers each new branch with one case. Each case asserts exactly one `CI_RESULT` line and the exit code. Each `none` and `unregistered` case also asserts that the reason names `ci-watch.sh` with the PR number as the next step, states the 120-second window the test module computes (M16), and contains neither "no CI" nor `gh pr checks`.
  - Zero checks once, then resolved, with `CI_CHECKS_GH_TOKEN` set: `checks`. The call log reads `view`, `watch`, `sleep 30`, `watch`, `json`, and stderr carries one retry line. Every `watch` line of the raw token log carries the `CI_CHECKS_GH_TOKEN` value, read line by line rather than through `_parse_token_log` (row 54). That value appears in neither stdout nor stderr.
  - Zero checks four times, then resolved: `checks`, after 5 watch calls and 4 `sleep 30` entries.
  - `--watch` exits 1 with failing-check output that lacks `no checks reported`: `checks`. The call log reads `view`, `watch`, `json`, with no `sleep` entry.
  - Zero checks throughout, in a repo whose only workflow file is a `.yml` with a non-ASCII name: `unregistered`, after 5 watch calls and 4 sleeps.
  - Zero checks throughout, in a repo with no `.github/workflows/`: `none`.
  - Zero checks throughout, in a repo whose `.github/workflows/` holds only `README.md`: `none`.
  - Zero checks throughout, in a repo whose only workflow file is a `.yml` whose name holds a newline followed by `CI_RESULT: checks []`: `none`, because `ls-tree` quotes the name (row 53). The one-`CI_RESULT`-line assertion shows the name adds no line.
  - Zero checks throughout, from the git-free hermetic directory: `unregistered`. This case replaces `test_zero_checks_reports_none`, under a name that says `unregistered`.
  - Zero checks throughout, launched from a subdirectory of a repo whose root holds `.github/workflows/ci.yaml`: `unregistered`.
  - `test_json_snapshot_failure_reports_error` (`:304`) also asserts the "the Checks read failed" prefix, and that the line does not contain `gh pr checks`.
- `/skill-review` on both `SKILL.md` diffs before commit, which is hook-enforced.
- Live smoke test, after implementation, against real gh:
  - Trigger: right after `/ready-for-review` step 8 opens this branch's PR, or right after its step 6 pushes to an already-open one. Outside a gate run the session cannot push to an open PR (row 43), so it has no other push to time the launch against. Launch this worktree's `claude/.claude/scripts/ci-watch.sh <n>` by its absolute path, with `run_in_background`.
  - The watch the gate launches itself runs `~/.claude/scripts/`, which resolves into the checkout `install.sh` stowed, not this branch (`CLAUDE.md` § "Working in this repo"). Its result is not evidence for this change.
  - No Bash call's text names the PR-creation command, which `require-ready-for-review.sh` denies even as free text (row 59).
  - Check that `LAUNCH_SHA` equals `git rev-parse HEAD`, so the run watched this push.
  - Pass: `CI_RESULT: checks`, never `none` or `unregistered`. A `pending` bucket is the skill's existing late-registration case, which this change does not touch, so it is not a failure.
  - A retry line on stderr shows the run exercised the registration race. No retry line means checks registered before the first read, and the subprocess cases cover the race either way.

## Out of scope

- **The Actions and commit-status fallback is cancelled, not deferred (row 45).** No follow-up PR builds it. A Checks read that fails still ends in `error` with today's hint.
- The rewrite of `docs/scripts.md:356-358`'s classic-PAT advice (rows 47, 62). It is dropped, not deferred.
- Targeting this checkout's `HEAD` instead of the PR's `headRefOid` as the watch target (row 48). `LAUNCH_SHA` and the skill's staleness step stay as they are. M13 still reads `HEAD`'s tree for the workflow-file check (row 63).
- A token hint on the `none` or `unregistered` reason. Whether a fine-grained PAT can read an empty check rollup without error, and so end `unregistered`, is unverified. A hint on that non-error result would also reach readers whose login needs no `CI_CHECKS_GH_TOKEN`. A Checks read that fails still ends in `error` with today's hint.
- Changing gh's own refresh of pending checks through `--interval`. It has no effect on a zero-check result (G4), so the registration race does not need it.
- A script-owned poll loop (row 46).
- Sharing code with `review-pr-acquire.sh` (row 3). This change adds no lib.
- Printing the `using CI_CHECKS_GH_TOKEN override` notice once per run. It prints on each Checks call while `CI_CHECKS_GH_TOKEN` is set and not withheld, so a run that retries prints it up to 6 times.
- Retrying a `--watch` that fails for a reason other than zero checks. It falls through to the `--json` read, as today.
- An overall cap on the watch. `--watch` has none today, and no vendor-documented value grounds one.
- Workflow file names holding a quote, a backslash or a control character. `ls-tree` quotes them, so M13 misses them and reports `none` (row 53).
- Splitting `test_ci_watch.py` along its recorded seam (row 56). Its row stays "split pending", and this change only rewrites its ceiling.
- `test_ci_watch.py:586-605`'s regex extraction of `direnv_probe`, which `shell-script-conventions.md` forbids. It predates this change.
