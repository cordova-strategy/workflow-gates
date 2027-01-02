# A clean cumulative review survives a moved base

*2027-01-01.*

The `cumulative-review` marker's value covers the diff from the merge-base to HEAD, context lines included. A base that moves under a clean review can change that value while the branch's own work stays the same. A conflict resolution, or a clean merge that edits a context line of a PR hunk, is enough.

## The decision

A clean full-PR review is not repeated merely because the base branch moved, whether the branch was then synced by merge or by rebase. `pr-diff-against-base.sh --record --diff-file`, which only `/ready-for-review` step 3 runs, answers with one `REVIEW_FILE:` line:

- `none`: the branch is the reviewed change re-applied to the current base, and step 3 runs no review.
- A difference file: the re-apply hit only text conflicts, and step 3 reviews two comparisons with the branch, each covering every file:
  - One starts from the re-apply with its conflicts marked, and shows what a resolution dropped.
  - One starts from the re-apply with every conflict resolved to the current base. It shows every line the branch holds that neither the current base nor a cleanly applied reviewed change supplies.
- The `DIFF_FILE:` path: step 3 reviews the whole diff.

## How it works

- `--record` keeps one record per account, branch and checkout: the diff's marker value, the commit and the merge-base. Every run that hands out a review replaces it. A record alone proves no review; a `cumulative-review` marker of the same checkout holding its value does.
- A value that already has a marker gets no record, because that marker may come from a review of another commit.
- Work added by a commit or an amend is found in the branch's reflog. A commit or an amend keeps the merge-base with the current base and a sync with that base moves it, so the files must match at both ends of each stretch with one merge-base. A change the branch itself took back before a sync does not count.
- `git merge-tree` re-applies the reviewed commit to the current merge-base, with the reviewed merge-base as the common ancestor. Once the added-work check passes, merges, rebases, squashes and a stacked branch whose parent landed all reduce to this one comparison.
- The merge and diff run with attributes read from an empty tree and with the merge settings fixed, because either can merge a conflict silently. `.git/info/attributes` still applies under those, so a non-empty one gives the whole diff.
- A conflict is plain text when git reports only `CONFLICT (contents)` and every version of each conflicted file has one regular-file mode.

## Alternatives set aside

- **Dropping context lines from the marker value** weakens the key for every use and still misses conflicts.
- **Accepting any run of base merges by commit shape** misses rebases and hand edits.
- **Making a reviewed branch sync by merging** is not needed: the record names the reviewed commit, and its reflog keeps it reachable after a rebase. It would also need exemptions for repositories that merge PRs only by rebase.
- **Taking the reviewed commit from the reflog alone** gives no base, which differs once a stack parent is squash-merged or a PR is retargeted.
- **Storing the commit inside the marker** loses it when the session reviews another branch, and an older session's marker would then pass for the latest review.
- **Finding added work by author time or commit count** misses a commit that a rebase dropped as empty, and misses an amend.

## What a wrong `REVIEW_FILE:` line lets through

Step 3 reviews too little, and step 7 then releases the push and the PR. Human review stands behind it, and CI where the repository has it. `none` needs equal trees. That leaves these causes:

- a merge setting that hides a conflict and is not among those fixed above;
- two different diffs that share one marker value, [a limit the marker already has](cumulative-review-marker-keyed-on-normalized-diff.md);
- a marker written without a review, which is self-attested;
- work added and then undone by a sync where this branch's reflog does not show it: in another clone, on a detached HEAD or under another branch name. The branch then holds only the reviewed change on the new base, so no unreviewed code passes. The lost work goes unnoticed;
- a fix typed directly into a sync (a merge, or a rebase conflict resolution) rather than a separate commit, and lost in a second sync before the next clean review, even in the same clone and branch. Step 3 then runs no review, or reviews a difference that does not show the lost fix. No unreviewed code gets through;
- a later pass that ended with findings under another account, worktree path, branch name or detached HEAD, with nothing fixed since. It leaves this record as it was, so an older clean review still counts.

## Limits

- Step 3 reviewers do not see a base change that lands beside a PR hunk, or how base changes interact with the PR, a switch to another base branch included. Nor do they see the re-apply follow a base rename, which git's default rename detection does even where the user's git config has it off. Step 2 and CI read the merged tree only where they run, so after `none` human review can be the only check left.
- Work added during a conflicted sync is reviewed only through the difference file's two comparisons, not as part of the whole diff. That covers a fix typed into the resolution, and commits from another clone that arrive in the same fetch as the sync.
- Where a merge attribute merged a file its own way, step 3 may review a difference that nobody resolved by hand.
- After `none`, `marker.sh status` still reads `historical`, and a lapsed run restarts instead of resuming.
- Nothing prunes the record of each branch or the difference file of each session. The difference file holds source text.

## What still gets a full review

- a branch whose reflog shows, between syncs, a later commit or amend that changed its files, a fix included, even when a later sync undid the change;
- a stacked branch whose parent was later squash-merged, rebase-merged or force-pushed, when a sync since its last clean review brought in parent commits and none from the current base;
- a branch rebuilt on a moved base by `git reset` and `git cherry-pick`;
- a branch whose latest step 3 pass under the same account, worktree path and branch name did not end clean, or whose marker the same session overwrote by reviewing another branch;
- a hand edit made in a later merge or rebase and still on the branch, or a reviewed one that a later sync dropped, when re-applying the reviewed change hits no conflict;
- a rebase that conflicted only on an intermediate commit, when the resolution changed the result;
- a conflict that is not plain text: a file kept over its deletion, a binary, a symlink, a submodule, a file mode, or a renamed or split directory;
- a repository whose `.git/info/attributes` is not empty, or a sync where git's plain merge has no conflict and a merge attribute gave a different result;
- a branch whose reflog no longer holds the reviewed commit. By default git may drop an entry once it is 90 days old (`gc.reflogExpire`), or 30 days old (`gc.reflogExpireUnreachable`) when its commit is no longer reachable from the branch tip;
- a branch with no record here, as after a review only in another clone, worktree path or account or on a detached HEAD, and any run on a detached HEAD;
- a run where git, or writing a file, failed.

## The earlier verdict on narrowing the pass

[`cost-levers-considered.md`](../cost-levers-considered.md) records "Not pursued" for narrowing the cumulative pass to the increment since the last clean review. Its evidence measured passes that followed a fix. Those still get the whole diff. Step 3 writes a marker only on a clean pass, so a pass after a dirty one under the same account, worktree path and branch name finds no usable record. The exception is a fix folded into a conflicted sync after a clean pass, which gets the difference.
