# Deny when a gate's repo-root lookup fails

## Context

The goal is to stop three gates, `require-plan-review.sh`, `require-code-review.sh` and `require-ready-for-review.sh`, from releasing when their `git rev-parse --show-toplevel` lookup fails. The intended outcome is that a lookup git answers with exit status 128, its status outside a work tree, stays allowed while any other failed lookup denies.

Ask: "7 tests apparently keep failing on tbis machine because timeout is not installed but i thiught timeout is not essential to tests and that gtimeout is sufficient. if coreutils is a hard requirement i need to know for sure and to fix it please" (carried from a handoff) · "I agree with that order plus the optional third item as well" (typed as the `/handoff` argument, replying to "what's next?" advice: do the plan-review gate fix first, then the CI check for gtimeout-only machines; the optional third item was that `consume-durable-continuity-file-on-read.sh` and the `_lib_jq` helper in four plugins only look for `timeout`, so they run without a time limit on the engineer's Mac) (carried from a handoff) · "Option 1" (selecting the offered "All six capped gates plus the length-check gap") · "I'd want automated tests and CI check for the length checks. Follow up PR is fine for that" · "Still fix require ready for review" · "Accept this gap (Recommended)" (answering whether to leave the worktree check's allow on a failed first lookup, which narrows "Option 1")

Each of `require-plan-review.sh`, `require-code-review.sh`, `require-ready-for-review.sh` and `require-worktree-for-git-writes.sh` reads an empty result from that lookup as "not in a git repo" and allows the tool call. A lookup killed at `_lib_capped`'s time limit also returns an empty result. A test with only that lookup stalled made `require-plan-review.sh` return `allow`; the other three were read, not reproduced. The engineer accepted leaving `require-worktree-for-git-writes.sh`'s behavior unchanged (see Alternatives weighed). This is the first of the follow-ups to PR #1654.

## Approach

Add one helper to `claude/.claude/hooks/_lib.sh`, `_lib_gate_repo_root_status_or_deny STATUS`, and pass it the exit status of the repo-root lookup that `require-plan-review.sh`, `require-code-review.sh` and `require-ready-for-review.sh` already run. A status of 0, or git's 128 for a directory outside any work tree, lets the gate go on as it does today. Any other status, a fired cap included, denies. Each lookup line stays as it is (rows 9 and 30).

The design has these limits and costs:
- `require-worktree-for-git-writes.sh` keeps its code (row 20).
- The four gates' headers record the gaps the engineer accepted, by cause (rows 20-23, 25, 26, 28, 31 and 34). `CHANGELOG.md` records the new deny (row 35).
- While a lookup fails, `require-plan-review.sh` denies every Write, Edit, MultiEdit and ExitPlanMode, for users who never use plan review too (row 7). docs/hooks.md gains one recovery paragraph (row 17).
- git also exits 128 for a dubious-ownership refusal, a nonexistent directory, a corrupt config, a bare repository and a cwd inside `.git`, so each of those still allows (row 6).
- `require-ready-for-review.sh` now denies where its `cd "$CWD"` fails, where the base allowed (rows 6 and 30).

**Alternatives weighed.**
- *Deny only on the cap-kill statuses 124, 137 and 143.* Set aside: `_lib_capped_for`'s header says a caller that branches on the status "must fail closed on every status it does not recognise" (`_lib.sh:117-120`), and a 125, 126, 127 or git error is as unknown as a timeout.
- *Tell "not a repository" apart from the other 128s by matching git's stderr.* Set aside: that text is git's own and translatable, while all four status-classifying git lookups under `claude/.claude/hooks/` key on 128 (row 5).
- *Also resolve with `rev-parse --git-dir`, so a cwd inside `.git` or a bare repository still finds its repository.* Set aside: the engineer kept this PR to failed lookups and accepted that case as a known gap (row 21).
- *Include `require-worktree-for-git-writes.sh`.* Set aside: its first lookup runs before its opt-in check, so a deny there would also reach users who never opted in, and the engineer accepted its gap instead (row 20).
- *A helper that runs the lookup itself, given the directory.* Set aside: `require-ready-for-review.sh` enters `$CWD` with `cd`, so that helper needed a new prelude to name the directory `cd` enters, and the prelude brought its own allow branch and path-resolution premises (row 30).
- *A helper that also judges the output, denying status 0 with no root.* Set aside: each gate's empty-root check already allows that case, as at the base, and the bug needs no change there.
- *An inline status check at each of the three sites.* Set aside: the deny text would exist three times, against CLAUDE.md's rule to abstract a fix shared by two or more arms into one helper.
- *A pure classifier that returns 1 on an unknown status, as `_lib_linked_worktree_root` does (`_lib.sh:5957-5980`), with each gate writing its own deny.* Set aside: it copies the deny text into three gates. The `_or_deny` shape has a precedent: `_lib_parse_tool_input_or_deny` (`_lib.sh:495-569`) denies through the caller's `emit_deny`.
- *A recovery route per deny status.* Set aside: each route needed its own exceptions, while the user's own editor and terminal work for every blocked call but ExitPlanMode (row 17).
- *Change `_lib_repo_root` (`_lib.sh:600-616`).* Set aside: it reads the ambient cwd, and `marker.sh:214`, `pr-diff-against-base.sh:193` and `:225`, plus five `_lib.sh` headers citing its "same failure shape", rely on its two-outcome contract.
- *A new `_<topic>-lib.sh`, to keep `_lib.sh` under its ceiling.* Set aside: `.claude/rules/bash-unit-test-seams.md` places a helper that two or more hooks need in `_lib.sh`, and every hand-built isolated hooks directory that links `_lib.sh` by name would also need the new file.

**Root problem.** `require-plan-review.sh:94-98`, `require-code-review.sh:99-103` and `require-ready-for-review.sh:363-367` each allow on an empty `git rev-parse --show-toplevel` result. `_lib_capped` yields that empty result when it kills the lookup, and so does any other failure, so a stalled or failing lookup releases the gated call.

**Givens.**
- **G1 — git exits 128 both outside any work tree and on other fatal errors.** `_lib_linked_worktree_root`'s header names a dubious-ownership refusal, a DIR that no longer exists and a pruned worktree gitdir `[verified: claude/.claude/hooks/_lib.sh:5967-5970]`. The research subagent measured 128 for a corrupt config, a bare repository and a cwd inside `.git` on git 2.50.1 `[unverified]`. Fixed because git owns its exit statuses.
- **G2 — A cap kill exits 124, 137 or 143, and 137 and 143 also occur as a child's own signal death.** `[verified: claude/.claude/hooks/_lib.sh:107-120]` Fixed because GNU and BusyBox `timeout` set these statuses.

**Ledger rows.**

1. **The helper.** Add `_lib_gate_repo_root_status_or_deny STATUS` to `_lib.sh` directly after `_lib_repo_root` (`:611-616`). It runs no git and sets no variable. It has two outcomes:
   - STATUS 0 or 128 returns 0.
   - Any other STATUS, an empty or non-numeric one included, calls the caller-defined `emit_deny` and exits 0, as `_lib_parse_tool_input_or_deny` does (`:502-569`).

   `anchors: root`
2. **The deny reason** takes only the status, so no payload text reaches it. It says, in order:
   - that the repo-root lookup for the session's working directory failed with status N, so the gate is failing closed (row 27);
   - that the agent may retry once, and if the retry also fails, stops and reports this deny to the user, with the pointer `docs/hooks.md § "Gate deadlock recovery"` in the claude-config repository (row 17).

   The reason names no cap length, so `_lib_capped`'s value (`_lib.sh:50-52`) stays its only home.

   `anchors: row1`
3. **The helper's header**, one fact per line:
   - `# _lib_gate_repo_root_status_or_deny STATUS`
   - `# Returns 0 when STATUS, the exit status of a gate's git rev-parse --show-toplevel lookup, is 0 or is 128, git's status outside any work tree.`
   - `# 128 is also git's status for other fatal errors, such as a dubious-ownership refusal or a directory that does not exist.`
   - `# Any other STATUS, a fired cap included, calls the caller-defined emit_deny and exits 0.`
   - `# Call it in the hook's own shell, never in a command substitution or pipeline, so the exit reaches the hook.`

   `anchors: row1`
4. **The three call sites.** After the lookup line at `require-plan-review.sh:95`, `require-code-review.sh:99` and `require-ready-for-review.sh:364`, add two lines and no fallback (rows 9 and 33):
   - `REPO_ROOT_STATUS=$?`
   - `_lib_gate_repo_root_status_or_deny "$REPO_ROOT_STATUS"`

   The lookup line, the `[ -z "$REPO_ROOT" ]` allow block after it and each site's comments stay as they are.

   `anchors: row1, row9`
5. **Precedent.** All four status-classifying git lookups under `claude/.claude/hooks/` read 128 as an answer and deny or report unknown on every other nonzero status: `deny-pii-in-commits.sh:343-351` and `:472-477`, `deny-default-branch-push.sh:420-439`, and `_lib_linked_worktree_root` (`_lib.sh:5976-5980`). Each keys on git's exit status, not its stderr. `[verified: grep for "-(eq|ne|ge|gt|lt) 128", "128)" and "== 128" in claude/.claude/**/*.sh, and the cited lines]` `anchors: row1`
6. **What still allows, and what turns from allow to deny.**
   - A dubious-ownership refusal, a nonexistent directory, a corrupt config, a bare repository and a cwd inside `.git` all exit 128 (G1), so each allows, as at the base. A Write, Edit or MultiEdit from a session whose cwd hits one of them passes `require-plan-review.sh` unchecked (row 26), and so does an ExitPlanMode (row 28). A push from a session whose cwd is inside `.git` or a bare repository passes `require-ready-for-review.sh` ungated (row 21).
   - Status 0 with no root also allows, as at the base, through each gate's empty-root check.
   - Every other failed lookup turns from allow to deny, which is the fix.
   - At `require-ready-for-review.sh` that includes a cwd `cd` cannot enter, such as a removed one, because the failed `cd` gives the lookup status 1 (row 30). `require-plan-review.sh` and `require-code-review.sh` still allow for a removed cwd, because `git -C` answers 128 there (G1).
   - No lookup outcome turns from deny to allow.

   `anchors: G1, row30`
7. **What failing closed denies.** While the lookup fails with a status other than 128:
   - `require-plan-review.sh` denies every Write, Edit, MultiEdit and ExitPlanMode, plan-file writes and the review skill's own writes included. Bash stays open because this gate never sees it `[verified: require-plan-review.sh:78-82, :95, :204, :259]`.
   - That deny also reaches users and projects that never use plan review, because the lookup runs before the plan-directory check `[verified: require-plan-review.sh:95, :144]`. The PR body states this reach.
   - `require-code-review.sh` denies the commit-concluding commands it gates.
   - `require-ready-for-review.sh` denies push, `gh pr create` and `gh pr ready`, except that a live active marker's push release at `:351-353` runs before the lookup and is unchanged `[verified: require-ready-for-review.sh:342-367]`.

   The lookup runs before each gate's plan-file and completion-marker checks, so neither a completed review nor the condition-removal recipes in docs/hooks.md clear this deny `[verified: require-plan-review.sh:94-98; require-code-review.sh:99-103; docs/hooks.md:612-640]`. `anchors: row4`
8. **A missing git denies.** git is a required tool, so its absence (status 127) denying every gated call matches how a missing `jq` already denies every gate. `[verified: README.md:112; docs/hooks.md:560]` `anchors: row1`
9. **Each gate keeps its lookup line and passes that line's exit status.** The lookups at `require-plan-review.sh:95`, `require-code-review.sh:99` and `require-ready-for-review.sh:364` stay byte for byte, so each names the directory it names at the base, and `require-ready-for-review.sh`'s later `cd "$CWD"` lookups (`:373`, `:393`, `:406`) still enter the same one.
   - After an assignment holding a command substitution, `$?` is that substitution's status, as `require-code-review.sh:130-131` already relies on.
   - None of the three lookups holds a pipeline, so the gates' `pipefail` cannot change the status. `$?` and the assigned `REPO_ROOT` are always set under the gates' `set -u`.
   - At `require-ready-for-review.sh` the status is `cd`'s when `cd` fails (row 6), and `_lib_capped`'s otherwise.

   `[verified: require-plan-review.sh:52, :95; require-code-review.sh:40, :99, :130-131; require-ready-for-review.sh:173, :364-406]` `anchors: row1, row30`
10. **Scope is three gates.** `require-ready-for-review.sh` is included even though its header states the REPO_ROOT allow `[engineer-verified: "Still fix require ready for review"]`. Automated tests and a CI check for the length checks belong to a follow-up PR `[engineer-verified: "I'd want automated tests and CI check for the length checks. Follow up PR is fine for that"]`. `anchors: root`
11. **`check-skill-length.sh`, `check-claude-md-length.sh` and `_lib_staged_length_gate` stay unchanged in this PR**, as the engineer confirmed in row 19. `anchors: row10, row19`
12. **ready-for-review header**, one sentence per fact.
    - Replace the exemption sentence at `:61-63` with: "The default-branch bypass applies to every gated command, so `gh pr create` and `gh pr ready` from the default branch are also exempted."
    - In `:120-121`, change "a stalled filesystem, locked index, or hanging gh" to "a locked index or hanging gh". After `:121`, add: "The `cd "$CWD"` before the repo-root, current-branch, `gh pr view` and HEAD lookups has no time limit, so a session cwd on a stalled filesystem can still hang the gate."
    - Replace `:122-125` with: "A gh pr view timeout allows outright, through the same empty-output check that handles gh failing outright (see that call site's own comment below)."
    - Replace `:132` with two sentences:
      - "The repo-root lookup and CURRENT_HEAD fail closed on a timeout (see `_lib_gate_repo_root_status_or_deny` in `_lib.sh` and CURRENT_HEAD's own comment below)."
      - "The repo-root lookup also denies when `cd` cannot enter the session cwd."
    - After the bullet at `:105-107`, add one Known-gaps bullet:
      - "The gate judges the session cwd's repository, branch, PR and HEAD, not the command's target."
      - "So from the default branch, or from a branch with no open PR, a push of another branch skips the completion-marker check, even when that branch has an open PR."
      - "Not closed here: closing it means looking up the PR and the tip of each branch a push names, not only of the cwd's branch."
      - "The gate skips its checks when git answers the repo-root lookup with 128, as it does outside any work tree, inside `.git` and in a bare repository."

      That bullet records rows 21, 22, 25, 31 and 34.

    The tier is `cooperative, untrusted-input, irreversible`. Neither sentence `test_hook_alignment.py:2359-2362` pins is in `:61-132`, and no test pins a replaced sentence or phrase `[verified: require-ready-for-review.sh:3, :61-63, :105-132, :342-414; test_hook_alignment.py:2359-2362; a grep of the repository for "believed inert", "Only CURRENT_HEAD", "Two independent paths" and "stalled filesystem"]`. `anchors: row4, row23, row31, row34`
13. **worktree-for-git-writes header**, comment lines only (row 20). Add one Known-gaps bullet:
    - "The gate allows without parsing the command when its first repo-root lookup yields no root or that repository has enforcement off."
    - "So a write aimed at an enforced repository through `cd` or `git -C` is not judged from such a cwd, and no git write is judged while that lookup fails."

    That bullet records rows 20 and 25, for the lookup at `:228-231` and the enforcement check at `:234`. With enforcement on, the gate does judge each write's own effective cwd, so the bullet claims no gap there. The rest of the header stays as it is `[verified: require-worktree-for-git-writes.sh:28-41, :57-81, :228-234]`. `anchors: row20, row23`
14. **The helper's tests go in one new file, `claude/.claude/hooks/tests/test_lib_gate_repo_root.py`.** All three per-gate test files hold split-pending rows, and `code_file_size.py`'s first remedy is "Move the new code into a new module or test file" `[verified: code-file-size-exceptions.toml:186-199; claude/.claude/tests/code_file_size.py:414-419]`. Following `.claude/rules/bash-unit-test-seams.md`, the status matrix goes to direct tests, and each gate gets one subprocess case per branch.
    - *Shared literals.*
      - The file imports `HOOKS_DOC_GATE_DEADLOCK_RECOVERY` from `.test_bash_floor` and asserts its `.text`, as `test_hook_alignment.py:94` and `test_require_stow_reminder.py:30` do.
      - It imports the cause marker as `FAILING_CLOSED_CAUSE_MARKER`, which `_lib_sh_helpers.py` defines as `"failing closed"`. `test_lib.py`'s `_FORBIDDEN_CAUSE_MARKERS` (`:374`) uses that constant in place of its own copy, through its existing `._lib_sh_helpers` import (`:29`).
      - It defines once each other text it asserts: the status phrase and the shim condition that matches `--show-toplevel` in any argument position.
    - *Direct tests.* Each calls the helper through `_run_lib_call` (`_lib_sh_helpers.py:29`) with a stub `emit_deny` that prints its reason, then prints the helper's return status on a line that a deny's exit never reaches.
      - Statuses 0 and 128 return 0 with no deny.
      - Statuses `""`, `abc`, 1, 2, 124, 127, 137 and 143 each deny with exit 0, hold the cause marker and the runbook pointer, and never reach the status line. Each but `""` also names its status.
    - *Per-gate cases*, parametrized over the three hooks with `isolated_home` and a payload that reaches the lookup with `non_repo_dir` as its `cwd`: a Write, `git commit -m x` and `git push origin feature`.
      - Real git allows, asserted with `_assert_hook_allows` (`_lib_sh_helpers.py:287`).
      - A `git_timeout_shim` stub that exits 1 on the shared condition denies, and `run_hook_reason` returns a reason holding the status phrase with 1, the cause marker and the runbook pointer. Real git answers 128 there, so that reason also shows the stub matched the unchanged lookup. The stub's `exit_status` keeps the case from skipping (`conftest.py:338-339`).
    - *The altered `cd` path.* A `git push origin feature` to `require-ready-for-review.sh` whose payload `cwd` names a directory that does not exist denies with the cause marker. It is the deny test `docs/hooks.md:31` requires for the base's `cd` allow this change alters (row 6).
    - In `test_require_ready_for_review.py`, rename `test_repo_root_git_timeout_allows` (`:1096-1115`) to `test_repo_root_git_timeout_denies` and assert `deny`. Seed a completion marker at HEAD first, as `test_current_head_git_timeout_denies` does (`:1082-1084`), so a resolved lookup would allow, and say that in a one-line docstring. At the base the test asserts the allow this plan removes. It stays the real-cap case, marked `timing`.
    - Remove the uncommitted `test_repo_root_lookup_timeout_denies` (`test_require_plan_review.py:2306-2328`) and anything added with it, so that file ends unchanged from the base at its recorded 3049-line ceiling.

    `anchors: row1, row4`
15. **Size ceilings.** Write the values `test_code_file_size.py` prints for `claude/.claude/hooks/_lib.sh`, raised by the helper, and `claude/.claude/hooks/tests/test_require_ready_for_review.py`, changed by row 14's rename. That is remedy 3, "Add or raise the file's row". `_lib.sh`'s row is a structural exception whose reason defers its shape and ceiling to #1117 `[verified: code-file-size-exceptions.toml:43-46]`. #1117 bars neither a new helper nor a raised ceiling, and says a PR that changes the file's length updates its row `[verified: gh issue view 1117, read by the dispatching session in an earlier round]`.
    - A PR body that cites #1117 says "Part of #1117", never "Fixes" `[verified: gh issue view 1117, read by the dispatching session in an earlier round]`.

    `anchors: row1, row14`
16. **The carried quotes.** This plan does not revisit the first carried quote, about 7 tests failing on a machine without `timeout`. The base's last commit is `b0620dcf` "gtimeout only test failures (#1654)" `[unverified: whether #1654 fully answered that quote]`. The second carried quote sets an order. This plan is its first item, and the gtimeout-only CI check and the optional third item are later PRs `[unverified: carried from a handoff]`. `anchors: root`
17. **docs/hooks.md gains one recovery paragraph** in § "Gate deadlock recovery", after `:584`, so the condition-removal recipes it mentions (`:612-640`) sit below it. One sentence per fact:
    - `require-plan-review.sh`, `require-code-review.sh` and `require-ready-for-review.sh` deny when the repo-root lookup for the session's working directory fails with any status but 128, git's status outside a work tree.
    - On such a failed lookup, `require-plan-review.sh` denies every Write, Edit, MultiEdit and ExitPlanMode, and the other two deny only the commands they gate.
    - `require-ready-for-review.sh` also denies when it cannot `cd` into that directory, such as after the directory was removed.
    - The lookup runs before each gate's plan-file and completion-marker checks, so neither a completed review nor the condition-removal recipes below clears this deny.
    - A retry can clear a transient failure, such as a cap kill.
    - When the deny persists, the user makes a blocked Write, Edit, MultiEdit, commit, push or `gh pr` command from their own editor or terminal, where no hook runs, and repairs git or the filesystem from there.
    - An editor or terminal cannot perform a denied ExitPlanMode, so the agent retries it once the cause is repaired.
    - A headless run stops and reports the deny, so git and the filesystem must be healthy beforehand.

    The rest of docs/hooks.md and README.md stays as it is:
    - `:101` summarizes plan-review's trigger and links this section. `:132` and `:152` summarize their gates' normal triggers and link no section. None of the three lists its gate's other tooling denies, such as a missing `jq` or a failed `_lib.sh` source, and this deny's reason carries the pointer itself.
    - `:479` and `:482` describe which root the markers hash.
    - `:584`'s "documents a fail-open branch" stays true through the `gh pr view` allow.
    - `:159` and `README.md:296` describe `require-worktree-for-git-writes.sh`, whose behavior row 20 keeps.

    `[verified: docs/hooks.md:101, :132, :152, :159, :479, :482, :558-640; README.md:296]` `anchors: row2, row4, row7, row20`
18. **Both carried Ask entries are accurate.** `[engineer-verified: "Both are accurate"]` `anchors: root`
19. **Leaving the two length hooks and `_lib_staged_length_gate`'s work-tree check unchanged stays in this plan's scope.** `[engineer-verified: "Leave them unchanged (Recommended)"]` `anchors: root`
20. **`require-worktree-for-git-writes.sh` keeps its code.** Its first lookup still allows on any empty result, a failed or cap-killed lookup included `[engineer-verified: "Accept this gap (Recommended)"]`. `anchors: root`
21. **A cwd inside `.git` or a bare repository keeps allowing**, because git answers the lookup there with 128, so a push run there stays ungated `[engineer-verified: "Record as known gap (Recommended)"]`. `anchors: root`
22. **A gated command aimed at another repository from a cwd outside any work tree keeps allowing**, such as `git -C <repo> push` or `git -C <repo> commit`, because the gates resolve the repository from the session's cwd `[engineer-verified: "Accept and record (Recommended)"]`. `anchors: root`
23. **Each accepted gap goes in the affected gate's header and in the PR body with its rationale.** docs/hooks.md counts a gap discovered later as existing debt only once the human's answer to a blocking stop-and-ask accepts it and the commit message or PR body states the rationale `[verified: docs/hooks.md:20]`. `anchors: row20, row21, row22, row25, row26, row28, row31, row34`
24. **plan-review and code-review headers**, one sentence per fact.
    - In `require-plan-review.sh`, after `:13-15`, add these sentences:
      - "A repo-root lookup that fails with any status but git's 128 denies every gated call, ahead of the plan-file exemption above and the active marker below (see `_lib_gate_repo_root_status_or_deny` in `_lib.sh`)."
      - "Known gap: for a Write, Edit or MultiEdit, the gate checks only the plans of the session cwd's work tree, and only when the write's path lies under that tree."
      - "It checks nothing when git answers the repo-root lookup with 128, as it does from a folder above several repositories, inside `.git` and in a bare repository."

      The two known-gap sentences record rows 26, 28 and 31, and the PR body uses their wording. The first one's limits leave out ExitPlanMode, which the gate checks against its `planFilePath` file or the session tree's active plans (`:109-137`, `:175`).
    - Those sentences qualify the exemption at `:6-9`, the pass-through at `:13-15` and the active-marker bypass at `:18-22`, which stay as they are.
    - In `require-code-review.sh`, above the Known-gaps list at `:35-38`, add: "A repo-root lookup that git answers with 128 allows, and any other failed lookup denies (see `_lib_gate_repo_root_status_or_deny` in `_lib.sh`)." The list gains one bullet:
      - "The gate hashes the staged diff of the session cwd's work tree, not of the command's target, and allows when git answers the repo-root lookup with 128."
      - "So a commit aimed at another repository or worktree, such as `git -C <worktree> commit`, is judged on the cwd tree's staged diff or not at all."

      That bullet records rows 22, 25 and 31.

    `[verified: require-plan-review.sh:6-22, :95, :109-137, :175-211, :259; require-code-review.sh:35-38, :99, :129-136]` `anchors: row4, row22, row23, row25, row26, row28, row31`
25. **A gated command aimed at another repository or worktree is judged on the session cwd's repository from any cwd, not only from one outside any work tree.** `require-code-review.sh` and `require-ready-for-review.sh` can then release such a commit or push, and `require-worktree-for-git-writes.sh` does not judge a write aimed at an enforced repository from a cwd whose repository has enforcement off. This PR records these gaps rather than fixing them `[engineer-verified: "Record wider gap (Recommended)"]`. `anchors: root`
26. **A Write, Edit or MultiEdit from a session cwd where git answers 128 keeps skipping `require-plan-review.sh`**, such as from a folder above several repositories, inside `.git` or in a bare repository, even into a repository with an unreviewed plan. This PR records the gap rather than changing the gate `[engineer-verified: "Record as known gap (Recommended)"]`. `anchors: root`
27. **The new reason classifies as `helper-proc`, and three doc sentences change by one phrase each.**
    - Edit `docs/transcript-analysis.md:642`: add a gate's repo-root `git` lookup to the `helper-proc` definition. That definition names only `sed`/`tr`/`awk`/`grep` "missing, killed by the timeout backstop, or errored".
    - Edit `docs/cursor-adapter.md:169`: its two ways out become those of "a deny that says a review is missing".
    - Edit `docs/cursor-adapter.md:289`: its subject becomes "A completion gate's deny for a missing review".
    - Both cursor-adapter routes narrow because a completed review cannot clear a failed lookup's deny (row 7).
    - This deny's own reason routes the user to docs/hooks.md.
    - Row 2 gives the reason the phrase `failing closed` and none of the other three cause fragments. `transcript_analysis/denials.py` files such a deny as `helper-proc`, and a deny matching no cause fragment as `behavioral`, the agent tripping the gate.

    `[verified: claude/.claude/scripts/transcript_analysis/denials.py:286-302, :391-404; docs/transcript-analysis.md:642; docs/cursor-adapter.md:167-172, :285-292]` `anchors: row2, row4, row17`
28. **An ExitPlanMode from a session cwd where git answers 128 keeps leaving plan mode without `require-plan-review.sh` checking its plan**, such as from a folder above several repositories, inside `.git` or in a bare repository. The empty-root allow runs before the plan-mode branch, so this already happens at the base `[verified: require-plan-review.sh:94-98, :109-137]`. This PR records it as it records row 26's gap `[engineer-verified: "Record it too (Recommended)"]`. `anchors: root`
29. **This plan goes ahead at its `Projected diff:` without a split** `[engineer-verified: "Proceed anyway"]`. `anchors: root`
30. **Each gate keeps its current lookup command, and a shared helper judges only the lookup's result, so `require-ready-for-review.sh` blocks rather than allows when it cannot enter the session's working directory** `[engineer-verified: "Simplify (Recommended)"]`. `anchors: root`
31. **This PR records by cause the pre-existing gaps the question named**: writes into another worktree skipping plan review, `gh pr create` and `gh pr ready` skipping checks as push does, and `require-ready-for-review.sh`'s `cd` having no time limit `[engineer-verified: "Record by cause (Recommended)"]`. `anchors: root`
32. **The cause each header records is the one the selected option's description gave.** Commit, push and plan checks inspect the session's repository or worktree, not the command's or write's target, and skip their checks when the lookup returns 128. The PR leaves those gaps' behavior unchanged. The session, not the engineer, wrote that description `[unverified]`. `anchors: row31`
33. **The call sites carry no fallback for a missing helper** `[engineer-verified: "I think the safety fallback is gold plating and would recommend going with the architects approach"]`.
    - Each gate sources `_lib.sh` from its own directory, and `~/.claude/hooks` is one symlink into the checkout, so a gate and the helper load from the same copy `[verified: require-plan-review.sh:65; require-code-review.sh:53; ls -ld ~/.claude/hooks, run by the dispatching session]`.
    - They can differ only partway through a pull, after a hand edit of one file, or after a change that renames or removes the helper and misses a caller. Row 14's per-gate stub cases fail in CI in that last case `[unverified]`.
    - A call to a missing helper returns 127, and the gates run without `set -e`, so each goes on to its unchanged empty-root check. No input the base denied becomes allowed `[verified: require-plan-review.sh:52; require-code-review.sh:40; require-ready-for-review.sh:173]`.

    `anchors: root`
34. **From the default branch, or from a branch with no open PR, a push of another branch keeps skipping `require-ready-for-review.sh`'s completion-marker check, even when that branch has an open PR**, because the gate reads the session cwd's branch and that branch's PR `[verified: require-ready-for-review.sh:373-379, :392-396]`. This PR records the gap rather than fixing it `[engineer-verified: "Record as known gap (Recommended)"]`. `anchors: root`
35. **`CHANGELOG.md` gains one `### Changed` entry under `[Unreleased]`.** The file says it documents all notable changes, and this deny goes live for every stow user on `git pull` `[verified: CHANGELOG.md:3, :5-7]`. `:682-685` records a like change to `deny-pii-in-commits.sh`. The entry takes the shape of its neighbours, a bold lead sentence and sub-bullets, one fact per sentence:
    - The lead: `require-plan-review.sh`, `require-code-review.sh` and `require-ready-for-review.sh` now deny when the repo-root lookup for the session's working directory fails, a cap kill included, where they allowed before.
    - A lookup git answers with 128, its status outside a work tree, still allows.
    - `require-plan-review.sh`'s deny covers every Write, Edit, MultiEdit and ExitPlanMode, in projects that never use plan review too (row 7).
    - `require-ready-for-review.sh` also denies when it cannot `cd` into the session's working directory, such as after the directory was removed (row 6).
    - Recovery is in `docs/hooks.md` § "Gate deadlock recovery" (row 17).
    - The change is live on `git pull`.

    The entry claims no accepted gap closed (rows 20-22, 25, 26, 28, 31 and 34). `anchors: row4, row7, row17`

## Critical files

- `claude/.claude/hooks/_lib.sh`: add `_lib_gate_repo_root_status_or_deny` after `_lib_repo_root` (`:611-616`). Reuse the caller-defined `emit_deny` contract of `_lib_parse_tool_input_or_deny` (`:495-502`).
- `claude/.claude/hooks/require-plan-review.sh`: two lines after the lookup at `:95` (row 4), and header lines after `:13-15` (row 24).
- `claude/.claude/hooks/require-code-review.sh`: two lines after the lookup at `:99` (row 4), and a header line plus one Known-gaps bullet (row 24).
- `claude/.claude/hooks/require-ready-for-review.sh`: two lines after the lookup at `:364` (row 4), and the header at `:61-63`, `:105-107`, `:119-125` and `:132` (row 12).
- `claude/.claude/hooks/require-worktree-for-git-writes.sh`: one Known-gaps bullet, comment lines only (row 13).
- `docs/hooks.md`: one paragraph after `:584` in § "Gate deadlock recovery" (row 17).
- `docs/transcript-analysis.md`: the `helper-proc` definition at `:642` (row 27).
- `docs/cursor-adapter.md`: `:169` and `:289` (row 27).
- `CHANGELOG.md`: one `### Changed` entry under `[Unreleased]` (row 35).
- `claude/.claude/hooks/tests/test_lib_gate_repo_root.py` (new). Reuse:
  - from `claude/.claude/hooks/tests/_lib_sh_helpers.py`: `_run_lib_call`, `_assert_hook_allows` and the new `FAILING_CLOSED_CAUSE_MARKER`;
  - from `claude/.claude/tests/helpers.py`: `run_hook_reason`, `bash_input` and `write_input`;
  - from `claude/.claude/hooks/tests/conftest.py`: the fixtures `isolated_home`, `non_repo_dir` and `git_timeout_shim`, its `exit_status` argument included;
  - from `claude/.claude/hooks/tests/test_bash_floor.py`: `HOOKS_DOC_GATE_DEADLOCK_RECOVERY`.
- `claude/.claude/hooks/tests/_lib_sh_helpers.py`: define `FAILING_CLOSED_CAUSE_MARKER` (row 14).
- `claude/.claude/hooks/tests/test_lib.py`: `_FORBIDDEN_CAUSE_MARKERS` (`:374`) uses `FAILING_CLOSED_CAUSE_MARKER` (row 14).
- `claude/.claude/hooks/tests/test_require_ready_for_review.py`: rename and invert `test_repo_root_git_timeout_allows`, seeding a completion marker (row 14).
- `claude/.claude/hooks/tests/test_require_plan_review.py`: remove the uncommitted test, so the file ends unchanged from the base.
- `code-file-size-exceptions.toml`: the two printed ceilings (row 15).

One `code-writer` dispatch covers all of it, since the gates depend on the helper's contract and the tests on both. Write the tests first and run them as Verification step 1 describes.

Projected diff: about 215 lines (helper and its header about 11, three call sites 6, four gate headers about 42, docs/hooks.md paragraph about 9, the three one-phrase doc edits 6, the CHANGELOG entry about 7, new test file about 110, ready-for-review test inversion about 14, the shared cause-marker constant 4, ceilings 4).

## Verification

1. Write `test_lib_gate_repo_root.py` and row 14's inverted ready-for-review test before editing `_lib.sh` or any gate, then run `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_lib_gate_repo_root.py` and `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_require_ready_for_review.py -k repo_root_git_timeout`. At the base:
   - Each per-gate stub case fails because `run_hook_reason` returns `None`, a silent allow. That reproduces the bug at the two gates not yet reproduced.
   - The removed-cwd case fails the same way, on the base's `cd` allow.
   - Each direct case fails because the helper is undefined.
   - The real-git allow cases pass.
   - The inverted timing test fails on the base's allow, or skips with neither `timeout` nor `gtimeout`.
2. After the change, both commands pass. Report whether the timing test ran or skipped.
3. `scripts/venv-run.sh pytest claude/.claude/tests/test_code_file_size.py` passes once the two printed ceilings are written.
4. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes. That run covers `test_hook_alignment.py`, `test_shell_lib_function_liveness.py` and the four gates' own test files, `test_require_worktree_for_git_writes.py` included, and `test_lib.py`. If any test outside the Critical files asserts an allow on a failed lookup, stop and report it rather than editing an unlisted file.
5. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` and `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck` report nothing new.
6. `git grep -nE '^_lib_gate_repo_root_status_or_deny "\$REPO_ROOT_STATUS"$' -- 'claude/.claude/hooks/*.sh'` prints exactly one line in each of the three gates and nothing else. `git diff -U0 --merge-base origin/main -- claude/.claude/hooks/require-plan-review.sh claude/.claude/hooks/require-code-review.sh claude/.claude/hooks/require-ready-for-review.sh | grep -E '^-.*show-toplevel'` prints nothing, so no lookup line changed (row 9).
7. `git diff --merge-base origin/main -- claude/.claude/hooks/tests/test_require_plan_review.py` prints nothing. Comparing with the merge-base holds whether the change is unstaged, staged or committed.
8. `git diff -U0 --merge-base origin/main -- claude/.claude/hooks/require-worktree-for-git-writes.sh | grep -E '^[-+][^-+#]'` prints nothing, so that gate's diff holds comment lines only (row 20).

## Out of scope

- `check-skill-length.sh:123`, `check-claude-md-length.sh:115` and `_lib_staged_length_gate`'s work-tree check keep allowing when their lookup fails. The engineer's automated tests and CI check for the length limits are a follow-up PR (rows 10, 11 and 19).
- `require-worktree-for-git-writes.sh`'s code, both lookups included (row 20).
- Other lookups that allow on failure, outside the three gates in scope, stay as they are. The research subagent reported the first two as documented deliberate allows:
  - `require-diff-size-prompt.sh` and `require-architect-consult.sh:98`.
  - `guard-settings-session-keys.sh:81`.
  - The uncapped `require-worktree-for-file-writes.sh:132`, `deny-private-project-refs.sh:475` and `require-stow-reminder.sh:130`.
  - The skill-management, npm-semver and plugin-semver plugin gates.

  The new helper is available to them later.
- The later items in the engineer's agreed order are separate PRs (row 16): a CI check for gtimeout-only machines, then `consume-durable-continuity-file-on-read.sh` and the four plugins' `_lib_jq` probing only `timeout`.
- `_lib_capped_for`'s uncapped fallback stays as it is. With neither `timeout` nor `gtimeout` on PATH, each gate's lookup runs uncapped, so a stalled lookup returns no status. The gate then ends only at the harness's hook timeout, 600 seconds by default (docs/hooks.md:580). `_lib.sh:73-95` lists the routes that stay unbounded even with a cap. Making the fallback fail closed would change every caller of `_lib_capped` and `_lib_capped_for` under `claude/.claude/`, not just these three gates. The three gates' registrations set `onFailure: "block"` (`claude/.claude/settings.json:324`, `:400`, `:470`, `:516`), so on Claude Code 2.1.295 or later the harness blocks a timed-out gate. On an earlier version the call continues (`_lib.sh:89-95`).
- Capping `require-ready-for-review.sh`'s `cd "$CWD"` calls. Its header records them (rows 12, 31 and 32).
- Telling "not a repository" apart from the other fatal 128s, by stderr or by `--git-dir` (G1, rows 6, 21, 26 and 28).
- Resolving a gated command's or a write's target repository, or a push's target branch, instead of the session's cwd (rows 22, 25, 26, 31, 32 and 34). The engineer chose to record these gaps by cause, and their fix is separate work.
- `claude/.claude/scripts/tests/test_transcript_denials.py` stays as it is. Its deny-literal scan reads each hook's own source for the call shapes at `:547-550`, which the new call does not match, and its helper-proc census leaves `_lib.sh` call sites out (`:866-870`). The new file's assertions are what pin the new literal's `failing closed` (row 27).
- Checking an ExitPlanMode's plan-mode file when the lookup yields no root (row 28). That branch matches markers by the repository's hash (`require-plan-review.sh:128-129`), so it needs a root to check against.
- Other test files' own spellings of `Gate deadlock recovery` (`test_hook_alignment.py:3441`, `:3490`, `test_worktree_ensure.py:360`) and of `failing closed` (`test_deny_private_project_refs.py:4055`) stay as they are. The new file imports the shared constants instead of adding copies.
- `deny-pii-in-commits.sh` and `deny-default-branch-push.sh` keep their own 128 classification. They run different queries and sit outside the three gates.
- `_lib_repo_root` and its callers are unchanged.

This plan and the PR body are the only record of these deferrals. The plan opens no tracking issue for them.
