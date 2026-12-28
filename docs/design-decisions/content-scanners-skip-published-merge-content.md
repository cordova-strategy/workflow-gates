# The content scanners skip published content that a merge brings in

*2026-12-27.*

`deny-private-project-refs.sh` and `deny-pii-in-commits.sh` scan the added lines of the staged diff. Mid-merge, a diff against `HEAD` holds every line the other side brings in, so a sync from the default branch was denied over lines already published there, such as pinned action SHAs.

## Decision

Mid-merge, when the conditions listed above `_lib_published_merge_diff_base` in `claude/.claude/hooks/_lib.sh` hold, both scanners diff the index against git's own merge result, so they read only conflict resolutions and hand edits. Every other case keeps the diff against `HEAD`.

The owner chose to trust origin's default branch only.

## Why the scanners check the anchor themselves

The review-marker gates use `_lib_gate_diff_base`, which trusts a `MERGE_HEAD` reachable from origin's default branch or from `HEAD`. For a merge, the `HEAD` anchor yields `HEAD`'s own tree, so it hides nothing. `_lib_published_merge_diff_base` checks origin's default branch itself, so an anchor added to `_lib_gate_diff_base` later does not narrow the scanners.

## What this gives up

- A match already on the default branch is no longer reported when a merge brings it in. The scanners were not a repository-wide audit before this either.
- Merging a pushed parent branch that is not yet on the default branch is still scanned in full.
- Cherry-picks, reverts and rebases are still scanned against `HEAD`.
- A resolution that restores a line HEAD holds but git's merge result lacks, as `git checkout --ours` can, is scanned as added and may be denied.
- `refs/remotes/origin/<default>` is a local ref that `git update-ref` can move. Both gates are `cooperative, irreversible` tier (`docs/hooks.md` § "Threat-model tiers"). Relaxing them rests on what they skip, not on false-positive cost: a skipped line is already in `HEAD` or reachable from origin's default branch.
