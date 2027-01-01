# Keep a clean cumulative review when only the base moved

## Context

A clean full-PR review is not repeated merely because the base branch moved, whether the branch was then synced by merge or by rebase.

Ask: "keeping the review valid across merges of main, with conflict resolutions covered only by the commit-time review" — wording drafted by the session in a question; the engineer replied "Yeah makes sense but have the architect review your plan first". Changed for conflicted merges: asked "Which should the plan use: 1, 2 or 3?", where option 1 read "Review just the resolution … `/ready-for-review` reviews only what was resolved by hand, not the whole PR", the engineer replied "Option 1 is the clear winner". Extended to rebases: asked about a rebase after a review, the engineer typed "I would like it fixed but let's ask the architect whether it should he included here or left for a follow up", and later "If we move the sync rule to a follow up round that just delays the same problems we are having to a new session only with more tokens overall." Earlier answers approving changes to the sync guidance are withdrawn: told that a saved reviewed commit keeps a review across merge and rebase, then asked "Should I remove the merge-instead-of-rebase rules, rewrite the plan around the saved reviewed commit, and run that review round?", the engineer replied "Yeah I think so. Check with the architect first".
Why now: on PR #1841, five reviewers had returned clean, then a merge of main turned the `cumulative-review` marker `historical` and all five ran again. The rerun passed clean. The normalized PR diff differed at 57a7e653 and 925a216f in two places, each enough on its own. One was a conflict on a line-ceiling entry in `code-file-size-exceptions.toml`. The other was a clean merge that edited a line of `docs/cursor-adapter.md` inside the 3-line context of a PR hunk.

Intended outcome: after the base moves, `/ready-for-review` step 3 runs no cumulative review when the branch is the reviewed change re-applied to the new base. When it differs only by how conflicts were resolved, step 3 reviews that difference alone.

This plan replaces an earlier, uncommitted one for the same goal, which went through four review rounds. That one looked back through merge commits and changed the sync guidance so that branches would keep merge commits.

## Approach

Step 3's diff script saves which commit it handed to review, and the base it measured from. When the PR diff later matches no clean review, the script first checks whether work was added to the branch since the last one. If none was, it asks git to re-apply the reviewed commit to the current base, and compares the result with the branch:

- They are equal: step 3 runs no review.
- The re-apply hit only text conflicts: step 3 reviews everything that differs between the two, in every file.
- Anything else, including added work that the check finds: step 3 reviews the whole diff.

**Problem:** for every stow consumer, a moved base can change the normalized PR diff without changing the PR's own work, so step 3 of `/ready-for-review` reviews the whole PR again.

**Givens:**

- A clean `git merge` or `git rebase`, and a merge made on GitHub, creates commits that no commit gate sees, because git and GitHub own those steps.

**How it works:**

1. *Save.* `pr-diff-against-base.sh --record` also keeps one *record* per branch and checkout: a small file holding the diff's marker value, the commit and the merge-base. Every run that hands out a review replaces it, so it names the last pass the script handed out for this branch. A record alone proves no review. A `cumulative-review` marker holding the same value does.
2. *Look up.* When the script runs with both `--record` and `--diff-file`, as only step 3 does, it reads the branch's record before replacing it. The record is usable when one of this checkout's `cumulative-review` markers holds its value. Otherwise the latest pass did not end clean, and no older review stands in for it.
3. *Check for added work.* Git's reflog lists every commit the branch has pointed at, and the script reads it back to the reviewed commit. A commit or an amend keeps the merge-base, and a sync moves it. So the script compares the branch's files at the start and the end of each stretch between syncs. If they differ, work was added since the review, even if a later sync undid it. A change that the branch itself took back before the sync does not count, as today.
4. *Re-apply.* `git merge-tree` merges the reviewed commit onto the current merge-base, using the reviewed merge-base as the common ancestor, with merge settings fixed. Merges, rebases, squashes and a stacked branch whose parent landed all reduce to this one comparison.
5. *Decide.* The script prints one `REVIEW_FILE:` line, which step 3 follows. The first row that fits decides:

| What the script found | `REVIEW_FILE:` |
|---|---|
| no usable record, or anything git could not do | the whole diff |
| work added since the review | the whole diff |
| no conflict, same tree as the branch | `none` |
| no conflict, different tree | the whole diff |
| a conflict that is not plain text | the whole diff |
| only plain text conflicts | a file with everything that differs |

A conflict is plain text when git reports it as a text conflict and every version of the file has the same regular-file mode. The re-applied file then holds conflict markers that name commit ids, so the conflict always shows in the difference.

A clean review of the difference writes the `cumulative-review` marker for the current diff, so the next look-up starts there. After `none`, the script leaves the record alone and step 3 writes no marker, because no review ran. The next look-up starts from the same earlier review.

**What a wrong `REVIEW_FILE:` line lets through:** step 3 reviews too little, and step 7 then releases the push and the PR. Human review stands behind it, and CI where the repository has it. `none` needs equal trees, and the difference covers every file. That leaves four causes:

- a merge setting that hides a conflict (rows 7, 17 and 25);
- two different diffs that share one normalized value, a limit the marker already has;
- a marker written without a review, self-attested as today;
- work that was added and then undone by a sync where this branch's reflog does not show it: in another clone, on a detached HEAD, under another branch name, or typed into an earlier sync itself. The branch then still holds only the reviewed change on the new base.

**Assumption ledger:**

1. After a clean review and only base merges since, `/ready-for-review` reviews just what was resolved by hand. The option the engineer picked also said that the record mechanism goes away, `marker.sh` stays untouched, conflicts resolved on GitHub are covered, and a finding that needs a fix still leads to a full review. `[engineer-verified: "Option 1 is the clear winner"]` anchors: root — superseded by row2: that the record mechanism goes away — superseded by row15: that the engineer's words cover the `marker.sh`, GitHub and full-review clauses
2. The merge-instead-of-rebase rules are removed, and the plan is rewritten around the saved reviewed commit. The Context's `Ask:` line gives the question. `[engineer-verified: "Yeah I think so. Check with the architect first"]` anchors: root
3. This plan goes ahead at its `Projected diff:` without a split. The question was asked about the plan this one replaces. `[engineer-verified: "Proceed anyway"]` anchors: root — superseded by row16: that the answer covers this plan
4. The marker holds one normalized hash of the merge-base-to-HEAD diff, one value per session, overwritten by that session's next clean review. It names no commit. `[verified: claude/.claude/hooks/_lib.sh:1288; claude/.claude/scripts/marker.sh:745-756]` anchors: root
5. No hook reads this marker. `[verified: docs/hooks.md:498]` anchors: row4
6. On real repositories, the table above gives these verdicts:
   - `none` for a clean rebase, a clean merge and a squash-merged stack parent;
   - the difference for a conflicted rebase, a conflicted merge and PR #1841;
   - the whole diff for an amended clean rebase, a fix commit after a conflicted rebase, a squash then a fix, and a file kept over its deletion.

   `[verified: probe run on throwaway repositories and on PR #1841's commits, git 2.50.1]` anchors: root — superseded by row20: the plain-text conflict check, which the probe did not run — superseded by row24: how work added since the review is found, which the probe did by author times
7. A tracked `merge=union` attribute makes `git merge-tree` exit 0 on a conflict, and the settings under **Critical files** bring the conflict back. `merge.default` must be empty, because `text` still runs a driver that a config names `text`. `[verified: the probe of row 6; git show --remerge-diff 925a216f with merge.text.driver=false, git 2.50.1]` anchors: root
8. Whether `.git/info/attributes` still overrides `--attr-source` was not checked, so a non-empty file there gives the whole diff. `[unverified]` anchors: row7 — superseded by row17: that it was not checked
9. Git 2.43, the README floor, behaves like 2.50.1 here. CI's `tests` check runs the new tests on 2.43.0. `[unverified]` anchors: row6
10. `git merge-tree` fails visibly. It exits 128 on a missing commit and on an object directory it cannot write. It can exit 1 with no conflicted path when a directory was split. `[verified: the probe of row 6, and the same command against an unwritable object directory, git 2.50.1]` anchors: row6
11. `cache-hit` already counts as complete in step 7, and the run tracker accepts it for step 3. `[verified: claude-skills/skills/ready-for-review/SKILL.md:142; claude/.claude/scripts/ready-for-review-run.py:213]` anchors: root
12. Dropped form of the merge look-back (plan-review round 4): it compared the diff's value at each first parent of the base merges. A rebase drops those merges. Its `git show --remerge-diff` also exits 0 with no output when git cannot write an object, which it read as a clean merge. `[verified: git-rebase(1), --rebase-merges: "By default, a rebase will simply drop merge commits from the todo list"; the unwritable-directory run on 925a216f in that round, git 2.50.1]` anchors: root
13. Dropped form of the sync rule (plan-review round 4): it made a reviewed branch sync by merging, on the premise that nothing names the reviewed commit after a rebase. That premise is false, and the rule also needed exemptions for repositories that merge PRs only by rebase. `[verified: git-rebase(1): "The previous branch tip, however, is accessible using the reflog of the current branch"]` anchors: row2
14. The earlier decision not to narrow the cumulative pass measured passes that followed a fix. This plan gives those the whole diff. `[verified: docs/cost-levers-considered.md:728]` anchors: row1 — superseded by row21: that every pass after a fix gets it
15. The engineer also wants the rest of option 1's description, which the session wrote: `marker.sh` stays untouched, conflicts resolved on GitHub are covered, and a finding that needs a fix still leads to a full review. This plan does all three, the last with row 21's exception. `[unverified]` anchors: row1
16. The engineer accepts this plan's `Projected diff:` without a split. Nobody has asked. `[unverified]` anchors: row3 — superseded by row22: that nobody has asked
17. A `* merge=union` line in `.git/info/attributes` still applies under the settings below, so a non-empty file there must give the whole diff. `[verified: backend reviewer's probe in plan-review round 5, git 2.50.1]` anchors: row7
18. Dropped form of the record beside the review subject (plan-review round 5): it named each record by its diff value, and the look-up took the newest marker that had a record. A session's next review overwrites its marker, even on another branch. The look-up then fell back to an older review, and a dropped fix could read `none`. A later `--record` run could also replace the record behind a clean marker. `[verified: claude/.claude/scripts/marker.sh:754-757]` anchors: row4
19. The list of conflicted paths cannot tell conflict types apart, and it leaves out a split directory beside a text conflict. With `-z`, each conflict also carries a stable type string, and the markers name the commits merged. `[verified: git-merge-tree(1), "Informational messages" and "MISTAKES TO AVOID"; backend reviewer's split-directory probe in plan-review round 5, git 2.50.1]` anchors: row10
20. The type string of a text conflict is `CONFLICT (contents)`. This is recalled, and the plain-text check has not been run. If the string is wrong, conflicted syncs get the whole diff and the tests for the difference fail. `[unverified]` anchors: row19 — superseded by row27: that the string is recalled
21. A pass after one that did not end clean gets the whole diff, however the fix was committed, because step 3 writes a marker only on a clean pass. The exception is a fix folded into a conflicted sync after a clean pass, which gets the difference. `[verified: claude-skills/skills/ready-for-review/SKILL.md:97]` anchors: row14
22. This plan goes ahead at its `Projected diff:` of about 700 lines without a split, which answers row 16. The question asked was "Should I keep this as one PR at about 700 lines, and run that four-reviewer round?" `[engineer-verified: "Yeah sounds good"]` anchors: root
23. Dropped form of the author-time check (plan-review round 6): it looked for added work among the commits the branch still has, and only after a conflict. Step 1 syncs before step 3, and a rebase drops a commit that it leaves empty. So a fix that a sync undid read `none`. Running the check first would catch a merge but not a rebase. `[verified: git-rebase(1), --empty: "The commit will be dropped. This is the default behavior."; claude-skills/skills/ready-for-review/SKILL.md:62]` anchors: row21
24. A branch's reflog gains one entry per commit, merge or whole rebase, and a linked worktree reads the same list. On PR #1841's branch, the sync from 57a7e653 to 925a216f moved the merge-base. The commit from 29a4301f to 922c4745 kept it and changed the tree. `[verified: git rev-list -g and git merge-base on that branch, git log -g on a rebased one, run from a linked worktree, git 2.50.1]` anchors: row23
25. `merge.directoryRenames=true` moves a file into a renamed directory without a conflict. Git's default, `conflict`, reports `CONFLICT (directory rename suggested)`. `[verified: SDET reviewer's probe in plan-review round 6, git 2.50.1]` anchors: row7
26. A tracked `-diff` attribute reduces a file's `diff-tree` output to `Binary files a/f and b/f differ`. An empty `--attr-source` brings the lines back. `[verified: SDET reviewer's probe in plan-review round 6, git 2.50.1]` anchors: row7
27. Git prints `CONFLICT (contents)` for a conflict in a file's text and for a file added on both sides. The conflict in PR #1841 gives only that and `Auto-merging`. `[verified: backend and SDET reviewers' probes in plan-review round 6, git 2.50.1]` anchors: row20
28. Row 22's answer also covers the growth of `Projected diff:` to about 850 lines. About 120 of them move test helpers, unchanged, to a shared module. Nobody has asked. `[unverified]` anchors: row22
29. Step 3 may accept the branch when work added and lost again is invisible to this branch's reflog (another clone, a detached HEAD, another branch name) and what remains is what was already reviewed. The question began "One gap remains." and ended "Accept it?" `[engineer-verified: "Accept it (Recommended)"]` anchors: root
30. This plan stays one PR at its `Projected diff:` of about 850 lines, which answers what row 28 assumed. The question asked whether to keep it as one PR after the growth from about 700. `[engineer-verified: "One PR (Recommended)"]` anchors: row22
31. `claude/.claude/hooks/tests/test_marker_script.py` joins this plan's Critical files `[engineer-verified: "Keep it (Recommended)"]` anchors: root

**Mechanisms:**

- **One record per branch, beside the review subject.** The marker names no commit, and git needs both the reviewed commit and its base. The record also shows whether the latest pass ended clean. The directory already exists and is already guarded. anchors: row2, row4, row18, row21
  - *The branch's reflog* names the commit but not the base it was reviewed against, which differs once a stack parent is squash-merged or a PR is retargeted.
  - *The commit inside the marker* is lost when the session reviews another branch (row 4), and an older session's marker would then pass for the latest review.
- **One `git merge-tree` comparison.** It treats merges and rebases alike, and reports a failure by its exit status. anchors: row6, row7, row10, row12, row19, row20, row25, row26, row27
  - *Dropping context lines from the marker value* weakens the key for every use and still misses conflicts.
  - *Accepting any run of base merges by commit shape* misses rebases and hand edits.
- **The branch's reflog to find added work.** Work added after the last clean pass gets a full review when this reflog shows its commit or amend between syncs, whether the next sync keeps it, conflicts with it or undoes it. Git already keeps the list. anchors: row21, row23, row24
  - *Author times of the branch's commits* miss a commit that a rebase dropped (row 23).
  - *A commit count* misses it too when another commit takes its place, and misses an amend.
- **No new flag.** Only step 3 passes `--record` with `--diff-file`, so that pair asks the question. A second script would copy the base order. anchors: root
- **The verdict in its own sourced library.** It takes only commits and refs, so most tests are rows of built repositories and verdicts. anchors: root

**What this gives up:**

- Step 3 reviewers no longer see a base change that lands beside a PR hunk, or how base changes interact with the PR. Step 2 and CI read the merged tree only where they run. Step 2 skips a diff with no executable code, and a repository may have no CI, so after `none` human review can be the only check left.
- Work added during a conflicted sync is reviewed only as part of the difference. That covers a fix typed into the resolution, and commits from another clone that arrive in the same fetch as the sync.
- Where a merge attribute merged a file its own way, step 3 may review a difference that nobody resolved by hand.
- After `none`, `marker.sh status` still reads `historical`, and a run that lapses restarts instead of resuming, as today after a base change.
- Nothing prunes the one small record per branch, or the one difference file per session. The difference file holds source text, as the session's transcript in the same config directory does.

**What still gets a full review:**

- a branch whose reflog shows, between syncs, a later commit or amend that changed its files, a fix included, even when a later sync undid the change;
- a branch rebuilt on a moved base by `git reset` and `git cherry-pick`;
- a branch whose latest step 3 pass did not end clean, or whose marker the same session overwrote by reviewing another branch;
- a hand edit made in a later merge or rebase and still on the branch, or a reviewed one that a later sync dropped, when re-applying the reviewed change hits no conflict;
- a rebase that conflicted only on an intermediate commit, when the resolution changed the result;
- a conflict that is not plain text: a file kept over its deletion, a binary, a symlink, a submodule, a file mode, or a renamed or split directory;
- a repository whose `.git/info/attributes` is not empty, or a sync where a merge attribute gave a result that git's plain merge, without a conflict, does not;
- a branch whose reflog no longer holds the reviewed commit. By default git may drop an entry 90 days after it was made, or 30 days after when a rebase has replaced its commit;
- a review recorded elsewhere or not at all: another clone, worktree path or account, a detached HEAD, or a review from before this change;
- a run where git, or writing a file, failed.

## Critical files

One `code-writer` dispatch covers everything, because the script, tests, skill and docs share the `REVIEW_FILE:` line.

**Script**

- `claude/.claude/scripts/_review-reuse-lib.sh` (new) — two functions. Any git call that fails gives a "git could not check" reason, never an empty answer.
  - *The check for added work* takes the branch, the base ref, the reviewed commit and the current commit. It answers whether work was added, or gives a whole-diff reason.
    - Read `git rev-list -g --no-commit-header --format='%H %T' refs/heads/<branch> --`, newest first, down to the first entry that is the reviewed commit. The newest entry must be the current commit. A list without the reviewed commit gives its own whole-diff reason.
    - Take each entry's merge-base with the base ref. In every run of neighboring entries that share one merge-base, the newest and the oldest tree must be equal. Otherwise work was added.
  - *The comparison* takes the reviewed base, reviewed commit, current base and current commit, then the script's `diff-tree` options. It prints the verdict on its first line: `none`, `difference` or a whole-diff reason. After `difference` it prints the diff from the re-applied tree to the current commit, over the whole tree, with no pathspec. Its `merge-tree` and `diff-tree` calls both use the settings wrapper below.
    - Judge `merge-tree` by its status and output: 0 or 1, with a tree id first. Status 1 also needs at least one path.
    - Take the conflicts as plain text only when every type string is `Auto-merging` or `CONFLICT (contents)`, and the listed versions of each path share one mode, `100644` or `100755`.
- `claude/.claude/scripts/pr-diff-against-base.sh`:
  - Resolve HEAD to one commit id, and use it for the merge-base, the diff and the record.
  - Keep the record at `cumulative-review-subject-markers/<repo-hash>.<branch-hash>`, with the hash of the branch name from `_lib_hash_diff_text`. It holds three lines: the value from `_lib_cumulative_review_value`, the commit and the merge-base.
  - With `--record` and `--diff-file`, after a `DIFF_FILE:` line for a non-empty diff: source the library, look up, check for added work against `refs/remotes/origin/$BASE_REF`, compare, and print two stderr lines. First a `pr-diff-against-base.sh: review scope:` line, naming the reviewed commit or the whole-diff reason. Last, `REVIEW_FILE: <path>` or `REVIEW_FILE: none`.
  - Look up by reading the three lines only as plain hex of 40 or 64 digits, then asking `_lib_marker_value_present` whether a marker of this checkout holds the value.
  - Update the record last, on every `--record` run that resolves a session id and has a non-empty diff on a branch, unless the verdict was `none`:
    - Remove the old record, then write the new one.
    - Write no new record when the current value already has a marker, because that marker may come from a review of another commit.
    - A failed removal or write prints a stderr line and never changes the exit status, as for the script's other files.
  - Give the whole diff when the file at `git rev-parse --git-path info/attributes` is not empty, or the library cannot be sourced.
  - Write the difference to `cumulative-review-diff-markers/<repo-hash>.<session-id>.difference`, opening with what its removed and added lines mean.
  - Write both new files through `mktemp` and `mv`, cleaned up by the existing `EXIT` trap. `marker.sh deactivate` leaves both in place.
  - Correct the header's account of what the two flags write and what `deactivate` removes.

```text
GIT_ATTR_NOSYSTEM=1 GIT_DIFF_OPTS=-u3 git --attr-source=<id from: git hash-object -t tree /dev/null> \
  -c core.attributesFile=/dev/null -c merge.default= -c merge.renormalize=false \
  -c merge.directoryRenames=conflict <call>

merge-tree --write-tree -z --merge-base=<reviewed base> <current base> <reviewed commit>
```

- `claude/.claude/hooks/_lib.sh` — correct the comment that lists the callers of `_lib_cumulative_review_value`. Keep the line count, which `code-file-size-exceptions.toml` pins.
- `claude/.claude/scripts/ready-for-review-run.py` — step 3's `cache-hit` text becomes "the `cumulative-review` line of `marker.sh status` read `live`, or the diff script printed `REVIEW_FILE: none`."
- `claude/.claude/scripts/_named_tests.py` — an override that gives `_review-reuse-lib.sh` both new test files, because the name match finds only the library's own.

**Tests**

Both new test files follow two rules:

- They run under `helpers.isolated_git_env`.
- Each asserts only the whole-diff reasons its own code prints.

The test files:

- `claude/.claude/scripts/tests/test_review_reuse_lib.py` (new) — one table of built repositories and expected verdicts, each from the check for added work and then the comparison. Each whole-diff row asserts its own reason:
  - `none`:
    - a clean rebase, and the same followed by a `git reset --soft` squash, which must not count as added work;
    - a clean merge that edits a line inside a PR hunk's context;
    - a rebase after a squash-merged stack parent, where the branch edits a line the parent added. It fails without `--merge-base`;
  - the difference:
    - a conflicted rebase that also hand-edits an unconflicted file and adds a file. The diff shows all three;
    - a conflicted merge, and a conflict resolved to the branch's own side;
    - a conflict in a file that a tracked `.gitattributes` marks `-diff`. The diff shows the file's removed and added lines, and the row fails when the `diff-tree` call loses the wrapper;
  - no conflict but different: a hand edit in a clean merge, and a branch reviewed on a stack base, then retargeted before the parent lands. The second gives `none` without `--merge-base`;
  - added work:
    - a fix that a rebase then dropped as empty, a fix that a merge then resolved away, and an amend that a rebase then undid. In each, the comparison alone gives `none`;
    - a fix made on a second branch, brought in by a fast-forward, then dropped by a rebase;
    - an amend after a clean rebase, and a fix after a conflicted rebase;
  - conflict not plain text, each beside a text conflict: a file kept over its deletion and then edited, sorting before the text conflict and after it, a binary resolved to the branch's side, a symlink, a file added on both sides with different text and modes, and a split directory;
  - git could not check:
    - a missing commit given straight to the comparison, and an unwritable object directory;
    - a branch with no reflog, and a reflog that does not hold the reviewed commit;
    - one failure each of the reflog listing, an entry's merge-base, the tree lookup and the `diff-tree`, and a `merge-tree` that exits 1 and prints nothing. These use `_git_shim_that_fails_on_subcommand` and assert `_shim_match_count`;
  - settings: a union merge from `.gitattributes`, `core.attributesFile` and `merge.default`, a driver named `text`, `merge.renormalize=true` with changed line endings and `core.autocrlf=input`, and `merge.directoryRenames=true` with a file added to a directory that the base renamed:
    - Take each setting out once to see its row fail. For the `text` driver, set `merge.default=text` instead.
    - A `git` shim shows that the calls carry `GIT_ATTR_NOSYSTEM`, in an environment that does not already set it.
- `claude/.claude/scripts/tests/test_pr_diff_against_base_review_file.py` (new) — the script's own branches, reusing `_make_repo_with_remote`, `_seed_session` and `_make_gh_pr_view_shim` from `.conftest`, and the helpers module below. Reviews are recorded with the real `marker.sh write cumulative-review`:
  - `none`, with a `review scope:` line that names the reviewed commit:
    - after the base moves, with `marker.sh status` reading `historical` before the run, and again after it moves twice with no marker written between;
    - after `marker.sh deactivate`, from a second session;
    - after a squash-merged stack parent whose added line the branch edits, which needs the record's merge-base;
  - a difference file, in a SHA-256 repository, from a subdirectory, with `diff.external` set:
    - it opens with the explanation, shows both sides of the conflict removed and the resolution added, and leaves out an unrelated PR line;
    - `DIFF_FILE:` still names the whole diff, and the `review scope:` line names the reviewed commit;
    - after a clean review of it, `marker.sh status` reads `live`. After one more base move, `none` names that review's commit;
  - the whole diff, each with its reason:
    - no record, a detached HEAD, and a record whose value only another checkout's marker holds;
    - a `merge-tree` that fails. The run exits 0, `REVIEW_FILE:` names the `DIFF_FILE:` path, and the record is replaced;
    - a latest pass that never ended clean, above an older clean review whose marker remains;
    - a latest pass that ended clean and lost its marker to the same session's review of another branch, above an older session's clean review. The sync has dropped the later fix;
    - a record whose value or id is not hex;
    - a non-empty `info/attributes`, from a subdirectory of the main worktree and from a linked worktree;
    - a merged commit that is only on the local base branch. Once that commit is pushed, the same branch gives `none`;
    - a difference file that cannot be written, and a missing library;
  - the record:
    - the record names the diffed commit when a `git` shim commits during the run;
    - `--record` alone replaces the record;
    - a run whose diff shares its value with a clean review of different content removes the record, so the next run gives the whole diff;
    - when the `mv` of a new record fails, the run exits 0 and still prints `REVIEW_FILE:`, and no older record remains, so the next run gives the whole diff;
  - no `REVIEW_FILE:` line on an empty diff, without a `DIFF_FILE:` line, or with either flag alone.
- `claude/.claude/tests/helpers.py` — prefix constants for the `REVIEW_FILE:` and `review scope:` lines beside `DIFF_FILE_LINE_PREFIX`, used by the script and skill tests.
- `claude/.claude/scripts/tests/_pr_diff_helpers.py` (new) — `_SCRIPT`, `_run_script`, `_diff_file_announced_path`, `_repo_hash` and `_mv_shim_source`, moved unchanged from the next file.
- `claude/.claude/scripts/tests/test_pr_diff_against_base.py` — imports those helpers from the new module. Its tests do not change, and its sessionless `--record` case still finds no file written.
- `code-file-size-exceptions.toml` — the ceilings of `helpers.py` and `test_pr_diff_against_base.py`, each of which must equal the file's new line count.
- `claude-skills/skills/tests/test_review_scope_rules.py` — the pinned step 3 cache and scope clauses.
- `claude-skills/skills/tests/test_ready_for_review_skill.py` — step 4's two pinned conditions. New pins: the "What to review." paragraph, step 3's `/code-review` sentence naming the `REVIEW_FILE:` path, its halt when that line is missing, and both stderr prefixes appearing in the script.
- `claude/.claude/scripts/tests/test_ready_for_review_run.py` — the pinned `cache-hit` text.
- `claude/.claude/hooks/tests/test_marker_script.py` — two changes:
  - The test that `marker.sh write <skill>` touches no other marker directory now compares the files in those directories before and after the write. It used to require the directories to be empty, but its `--record` setup now leaves the branch's record in one of them. It still fails when a write adds a file outside `<skill>-markers/`.
  - The names of the three `cumulative-review` directories come from constants that `helpers.py` gains for them.

**Skill**

- `claude-skills/skills/ready-for-review/SKILL.md`. The file may not grow, because it is over the skill length cap. These edits leave it about 45 characters shorter.
  - Cache rule: "already passed a full unnarrowed cumulative review" becomes "already passed this step".
  - New paragraph after the empty-diff one, as the block below gives it.
  - Scope rule:
    - "reviews the cumulative diff" becomes "reviews the whole `REVIEW_FILE:` file".
    - After "for why." add "Only the script decides that an earlier pass covers part of the diff."
    - In the last sentence, drop "cumulative" before "`/code-review`".
  - `/code-review` paragraph: both mentions of the `DIFF_FILE:` line become `REVIEW_FILE:`.
  - Cut from step 3: the `docs/worktree-bash-guard.md` parenthesis, the clause on what `> /dev/null` keeps out, the clause on why a reviewer without `Bash` needs the file, and "(per its rule)".
  - Step 4, the diff-file bullet:
    - "which is the same cumulative diff step 3 reviews" becomes "the whole cumulative diff".
    - "was a cache miss, reuse the path its `DIFF_FILE:` line named" becomes "printed a `DIFF_FILE:` line, reuse the path it named".
    - "If that step 3 took the cache-hit branch, nothing was computed: run" becomes "If it printed no `DIFF_FILE:` line, run".
    - Cut the clause on what the script prints.
    - Cut the reason after "do not recompute it".
  - Step 4, the dispatch bullet: cut the `docs/design-decisions.md` §12 parenthesis.

```markdown
**What to review.** The `REVIEW_FILE:` stderr line names this pass's subject:
- the `DIFF_FILE:` path: the whole diff.
- another path: only how this branch differs from the last clean pass's change re-applied to the current base. Give every reviewer this path to read in full, because current files do not show its removed lines. This is not the cumulative pass: its `--pass-kind` is `other`.
- `none`: there is no such difference. Report `cache-hit`; run no `/code-review`, and write no disposition record or cache marker.

Quote the script's `review scope:` line in the Completion summary.
```

**Docs**

- `docs/design-decisions/cumulative-review-survives-base-moves.md` (new) — the decision, the alternatives set aside, what a wrong `REVIEW_FILE:` line lets through, the limits, and what still gets a full review. It also says why the earlier decision not to narrow the pass stands (row 14), with row 21's exception.
- One "Superseded in part" line under the provenance line of each of these files in `docs/design-decisions/`:
  - `cumulative-review-marker-keyed-on-normalized-diff.md`, which names `marker.sh` as the marker's only reader;
  - `ready-for-review-cumulative-diff-cache.md`, which says only an identical diff reuses a review;
  - `cumulative-review-marker-not-recomputed.md`, which quotes the step 3 rule on writing the marker;
  - `ready-for-review-base-drift.md`, which says step 3 reuses a review only for a diff identical after normalization;
  - `comment-discipline-reviewer-deferred-to-cumulative-pass.md`, which says every pushed HEAD gets an unnarrowed pass;
  - `ready-for-review-fix-loop-convergence.md`, which says the step text guarantees every pushed HEAD a full cumulative review.
- `docs/cost-levers-considered.md` — a dated follow-up after the 2026-10-23 one: the pass now narrows for a conflicted sync only, and the narrowed-pass row's verdict stands for a pass after a fix, with row 21's exception.
- `docs/hooks.md` — the `cumulative-review` marker entry, the `--diff-file` paragraph with both new files, and the sentence "Only `marker.sh` does".
- `docs/scripts.md`, the `pr-diff-against-base.sh` entry — the record, the two stderr lines, and the sentence on when step 4 runs the script itself.
- `CHANGELOG.md` — one entry under `[Unreleased]` § Changed: what users gain, what still gets a full review, and a link to the decision file. On the per-file stow layout the library needs `./install.sh`, and until then every pass reviews the whole diff.

Projected diff: about 850 changed lines, more than half of them tests. About 120 of them move test helpers unchanged.

## Verification

Send each check's output to its own file in a fresh `mktemp -d` directory.

- `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes, and its selection includes both new test files.
- `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`
- `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`
- `wc -m claude-skills/skills/ready-for-review/SKILL.md` prints 29784 or less.
- Replay PR #1841 through the finished library's comparison, with the reviewed base `c0eb71c4`, reviewed commit `57a7e653`, current base `925a216f^2` and current commit `925a216f`. It prints `difference`, and the diff touches only `code-file-size-exceptions.toml`, the one file history shows was resolved by hand. This is the first run of the plain-text check on a real conflict (row 20).

## Out of scope

- **The sync guidance.** `git-feature-branch-sync` stays as it is (row 2). Rebasing a branch that holds a merge still drops that merge's hand edits, as today.
- **Reviewing how base changes interact with the PR.** The Ask accepts this.
- **`marker.sh`, the commit gate and the push gate.** The design does not need a change to `marker.sh` (row 15), and nothing here changes what the gates check.
- **A pass kind of its own in the review ledger.** `code-review/SKILL.md` already names `other` for a round that reviews neither the staged diff nor the cumulative diff.
