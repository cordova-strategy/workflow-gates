# transcript-analysis.py reference: branch attribution

This file holds the rules that decide which branch a record counts toward: subagent, detached-`HEAD` and pre-branch default-branch attribution, with their effects and limits. Commands in several other files rely on them.

[`transcript-analysis.md`](transcript-analysis.md) holds the index of which file has each subcommand, and the shared rules, which include scope and publication safety.

## Subagent attribution

In every subcommand the "Pre-branch default-branch attribution" block lists as applying both blocks, every sidechain (subagent) record, `isolation: "worktree"` or not, takes the branch its dispatching session's main thread was on at that record's timestamp.
- **Timeline.** That branch is the last main-thread record with a branch at or before the record's timestamp.
- **Predates the timeline.** The record falls forward to the session's earliest main-thread branch when it predates every main-thread record or carries no parseable timestamp.
- **No timestamps in the session.** When no branch-bearing main-thread record in the session has a parseable timestamp, the record takes the first main-thread branch in file order.
- **No branch in the session.** A session with no branch-bearing main-thread record at all renders `?` and is excluded from every `--branches`-filtered total. The `?` is the sentinel `review-trace`/`judgment-pair` already use for "no signal to carry forward".
- **Consumers with no `?` column.** Such a consumer treats the record as having no branch.
  - `subagents`, `buckets` and `duration` omit it with or without `--branches`.
  - The `skill-*` filters omit it under `--branches`.
  - `review-trace` prints `?`.
- **Session scope.** Attribution is scoped to the dispatching session only. A subagent record is never resolved against a *different* session's main-thread history.
- **Labels.** Provided its records carry the `isSidechain` flag (see Limits), a subagent's own branch name never becomes a label.
- **Own tag and `cwd`.** A subagent's spend counts toward its dispatching session's branch whatever its own tag or `cwd`, including a subagent this repo's session dispatched into another repo.
- **`worktree-agent-*`.** A `worktree-agent-*` record is one case of this rule.
- **Cross-repo.** For a subagent that worked in this repo from another repo's session, see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`", "A subagent dispatched from another repo's session".

## Detached-`HEAD` attribution

A main-thread record tagged `HEAD` counts toward branch X when one of the first two bullets below makes X its branch and it passes the directory test. `HEAD` is the absence of a branch name, so this block never changes a record that has one. A subagent record's own name never counts in either bullet.
- **Only branch.** X is the only name on the session's main-thread records once `main`, `master`, `develop`, `HEAD` and `worktree-agent-*` are set aside.
- **Same branch on both sides.** This reads the main-thread records whose `cwd` is the same text as the `HEAD` record's and that carry a name other than `HEAD`. X is the name that the nearest one with an earlier timestamp and the nearest one with a later timestamp both carry. `main`, `master`, `develop` and `worktree-agent-*` are never X.
- **Directory test.** The record ran in X's own worktree or in the main checkout, as far as the recorded paths and X's name show them. X's home is the `cwd` of the session's first main-thread record that carries X and an absolute `cwd`, so X can have another home in another session.
  - A home under a `.claude/worktrees/`: that worktree is the only one that is X's own. A record whose `cwd` is under a `.claude/worktrees/` counts only when the home is under the same one and either directory is at or under the other.
  - A home under no `.claude/worktrees/`: a record whose `cwd` is under a `.claude/worktrees/` counts only when it is at or under the folder `.claude/worktrees/<X>`, and the directory that holds that `.claude` also holds the home. For a home in the main checkout, that folder is X's own worktree, for the whole session, whether or not X is recorded in it.
  - A record whose `cwd` is under no `.claude/worktrees/` counts when it is at or under the main checkout. For a home under a `.claude/worktrees/`, the main checkout is the directory that holds that `.claude`. Otherwise it is the home itself.

The `--this-repo` form of `cost` and `cost-counts` adds one more test: the record's `cwd` is at or under one of this repository's listed worktrees. A placed record takes X, and the pre-branch step does not move it. A subagent record moves with a placed turn through "Subagent attribution". No report line marks a placed record.

The commands in the list under "Pre-branch default-branch attribution" apply this block through the same shared attribution, with that list's raw-tag exceptions, and so does `period-cost`. They can still differ on a turn:
- The listed-worktree test can leave out a turn that another command credits. This happens when the branch the turn takes has the PR's branch name but belongs to another repository. It also happens when the turn ran in a linked worktree outside the main checkout that has since been removed.
- In a session filed above the repository, `cost` and `cost-counts` drop the records outside it before attributing. They match a subagent record against in-repository main-thread records only, so they can credit one that a full read leaves on no branch. They take each branch and its home from the whole session before dropping those records. A branch recorded only outside the repository therefore still counts as a second branch.
- The dollar and round figures merge the records of one request into one turn before attributing it, and the turn keeps the first record's tag. The `cost-counts` spawn counts and several other reports attribute each record by itself. The two can differ when the tag changes inside one request.

Limits of this block, where "first recorded" means first recorded in the turn's own session:
- A session whose main thread recorded several branches, one recorded in another repository included, keeps a `HEAD` turn on no branch unless one branch is on both sides of it in its own directory.
- A default branch other than `main`, `master` and `develop` counts as one of those branches.
- In such a session, a `HEAD` stretch after a record of X in its own directory, with no named record there after it yet, counts only once X is the next branch recorded there.
- In such a session, a `HEAD` turn with no timestamp never counts. Nor does one in a directory where X was not recorded before it, such as a subfolder of X's worktree.
- `HEAD` work between two stretches of a branch in one directory goes to that branch with no warning, where the directory test passes. That includes a detached checkout of someone else's ref there, and work for a branch the session recorded elsewhere. The two stretches can be any time apart, and work in other directories between them does not change this.
- Only recorded branch names are seen. In a session with one recorded branch, another branch's work done under `HEAD` in the main checkout, or in X's own worktree, therefore goes to X where the directory test passes, and no warning prints. `HEAD` work on `main`, `master` or `develop` there does the same, even when the session recorded that name.
- A second branch recorded later takes earlier `HEAD` turns back, except those whose nearest named record on each side, in their own directory, carries the first branch, so a figure can fall between two runs. `pr-cost --force` refuses such a capture when it holds fewer rounds or agents, except on a move into the repo scope (`docs/pr-cost.md` § "The re-record contract"). It appends one that is lower only in dollars, tokens or turns.
- In a session with one recorded branch, every `HEAD` turn that passes the directory test goes to it. That includes a detached checkout of someone else's work there, and `HEAD` work after the branch is left, unlike a later default-branch stretch.
- A `HEAD` turn in a worktree under `.claude/worktrees/` that is not the branch's own, such as the detached one `/review-pr` adds, stays on no branch unless it is nested with a directory that counts, as below.
- When the branch was first recorded in the main checkout, `HEAD` work in the folder named for it, `.claude/worktrees/<branch>`, goes to it with no warning whatever that work was for, in the PR cost block too. That includes turns made before the branch was checked out there, a detached look at another ref, and work done while the folder held something else. In a session with several branches, the turn also needs the branch on both sides of it.
- `review-trace` applies this block, so the `/ready-for-review` reviewer-spawn check can accept a reviewer dispatched in a `HEAD` turn that counted toward the branch while another ref was checked out. A later review of the branch that skips that reviewer is then not flagged. An architect consult dispatched that way counts for the branch too, so an earlier architect-consult gate denial on the branch is then not flagged.
- Only a `.claude/worktrees/` in its path marks a directory as a worktree. A worktree elsewhere inside the main checkout counts as the main checkout.
- A `HEAD` turn also stays on no branch in these cases:
  - The branch was first recorded in a subdirectory of the main checkout, and the turn ran in the main checkout outside that subdirectory.
  - The branch was first recorded in a linked worktree outside `.claude/worktrees/`, and the turn ran in the main checkout outside that worktree.
  - The branch was first recorded in the main checkout, and the turn ran in a later worktree of it that is under `.claude/worktrees/` but not in the folder named for it, or that is outside the main checkout.
  - The branch was first recorded in one worktree under `.claude/worktrees/`, or in a linked worktree outside the main checkout, and the turn ran in another worktree under `.claude/worktrees/`, even with the branch checked out there and the folder named for it.
  - The turn ran in a subfolder of the branch's worktree beside the one where the branch was first recorded.
- A path does not show where a worktree or checkout begins. These directories therefore count with no warning, though they can belong to another worktree or repository:
  - A directory nested inside one that counts, unless it is under a `.claude/worktrees/` inside that one. One cause is a directory under `.claude/worktrees/` that only holds worktrees.
  - A directory that holds the one where the branch was first recorded, under the same `.claude/worktrees/`.
  - When the branch was first recorded under no `.claude/worktrees/`, the folder `.claude/worktrees/<branch>` in any directory that holds that one, an enclosing repository's included.
- A turn with no absolute `cwd` stays on no branch, and so does one whose path is spelled through a different symlink.
- A session that is only `HEAD` names no branch.
- `user-input` and `judgment-pair` under `--branches X` also print the placed turns' prompts and reviews.

## Pre-branch default-branch attribution

Within one session, a main-thread record tagged with a default-branch candidate (`main`, `master` or `develop`, mirroring `_lib_default_branch_or_guess`'s candidate list in `claude/.claude/hooks/_lib.sh`) and recorded before the main thread first moves to another branch counts toward that first branch. Planning that precedes a feature branch's creation is the usual source. A sidechain record first resolves through "Subagent attribution", and this block then applies to the branch it resolved to, so a subagent that ran during the leading run moves with it.
- **Skipped entries.** `HEAD` (the tag observed on a detached checkout in local transcripts) and `worktree-agent-*` main-thread entries are never the successor. This block leaves their tags alone, and "Detached-`HEAD` attribution" can replace a `HEAD` one.
- **Tie ordering.** Entries sort by timestamp, and entries that share a timestamp sort by branch name, not file order. When the first two distinct-branch entries share a timestamp, the name order decides whether a leading run exists. When two real branches share the boundary timestamp, the same name order picks the successor.
- **Boundary.** The first non-candidate main-thread entry sets the successor branch and the boundary timestamp.
- **Moves and stays.** A record strictly before the boundary moves. A main-thread record at or after it, or with no timestamp, stays. A sidechain record is compared by the timestamp of the timeline entry it resolved to.
- **Single successor.** Every candidate entry before the boundary, including a `main` to `develop` hop, folds into that one branch.
- **First leading run only.** Later default-branch stretches stay on the default branch, so planning between later PRs is not credited to them, and a later move from one real branch to another does not repeat the step.
- **Conservation.** The pre-branch step moves records between branches without changing unfiltered turn and record totals. `buckets`' per-branch Sess counts are the exception: a session counts only under the branches it is attributed to, so the default branch's Sess count excludes sessions whose only default-branch records were the leading run. The subagent step's cohorts under Effects can change totals in consumers that omit unbranched records.
- **Window.** The leading run is found from the session's full records, before any `--since`/`--until` filter.

These subcommands apply this block, except where the last bullet says otherwise, and this is the only list. Those in the first two bullets also apply "Subagent attribution":
- `cost`, `pr-cost`, `workstream-cost` and the startup-burn benchmark of `handoff-signal-response` apply both blocks. `pr-cost` and `workstream-cost` share `cost`'s per-branch totals pass, and the benchmark comes from `workstream-cost`'s computation. The `pr-cost` `review_rounds` column is the exception: "Subagent attribution" does not reach it.
- `subagents`, `skill-invocation --include-subagents`, `skill-pair` and `cost-counts` spawn counts apply both blocks. The `cost-counts` spawn counts read sidechain records. `cost-counts` reads the direct `subagents/*.jsonl` files of the sessions it scopes, with no flag to turn that off. `buckets` and `duration` apply both for a sidechain record that sits inline in a main transcript file.
- `fail-seq`, `struggle`, `user-input`, `judgment-pair`, `pr-link` and `skill-invocation` without `--include-subagents` exclude sidechain records, so "Subagent attribution" does not reach them.
- `review-round-cost` detects rounds and `subagent-mix` counts spawns from main-thread records only, so "Subagent attribution" does not reach them. Review-bench mining (`evals/review_bench`, not a subcommand) joins them through the same round attribution, so a round held before the branch exists joins the branch's group.
- Round attribution (`review-round-cost`, `cost-counts` round counts, the `pr-cost` `review_rounds` column, `routing-guard --capture`, review-bench mining) and `review-trace` are positional: they carry the last main-thread branch forward to every record, sidechain records included, and apply only this block to that carried value, using the record's own timestamp (`branch_attribution._attribute_carried_branch`). "Detached-`HEAD` attribution" has already applied to each main-thread record's branch before it is carried.
- Raw-tag exceptions: `commit-gate` and `rearm-backtest` select whole sessions by the literal tag, `turn-shape` ends a streak on a literal tag change, and `fail-seq` resets its pending test-run pairing on one. `subagents` also reads the literal tag of a main-thread `assistant` or `user` record to decide which branches print raw.

The full `cost` report under `--branches` prints one extra line, `Pre-branch default-branch records credited to this --branches filter: <N> turns, $<X>`. It counts only the turns this block moved into the filter set from outside it, so a filter that holds both the default branch and its successor prints nothing for that session. Unpriced turns count toward the turns but not the dollars. It never prints under `--summary` or `--share-only`. The shift from "Subagent attribution" has no audit line.

### Effects

- Startup burn includes a later session's cold-start turns on the default branch, so `workstream-cost`'s burn share, its sessions per branch and the `handoff-signal-response` benchmark move.
- `review-round-cost --pooled`'s branch units move.
- `duration`'s Span and Active include the leading default-branch records, and `buckets`' Date range for the branch entered starts at them, while the default branch's turn counts drop. The default branch's Sess count drops only for sessions whose only default-branch records were the leading run.
- `user-input`'s labels follow the attributed branch, and under `--branches` the prefix's first prompt becomes the branch's initial prompt, so its initial, follow-up and correction counts move. `--branches` is not a content-disclosure boundary for `user-input` and `judgment-pair`: under `--branches X` they also emit the same session's leading default-branch prompts and reviews. `judgment-pair` scopes which sessions are read with `--this-repo` (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`"); `user-input` has no `--this-repo` and scopes by `--projects GLOB` only.
- `skill-invocation --include-subagents` and `skill-pair` count a subagent invocation under the dispatching branch, whatever the subagent record's own tag.
- A subagent record whose own tag differs from its dispatching main thread's branch takes that branch, for example one still running after a switch.
- A subagent record with no tag of its own takes the main thread's branch.
- A session with no branch-bearing main-thread record leaves its subagent records unbranched.

### Limits

- A default branch outside `main`, `master` and `develop` gets no remap.
- Unrelated work done on the default branch before the branch is entered is folded in with the rest of the leading run.
- Only the first PR a session enters is credited with its pre-branch work; see "First leading run only" above.
- A leading stretch on a detached checkout is not credited by this block. It keeps the `HEAD` tag unless "Detached-`HEAD` attribution" places it.
- This block leaves a main-thread record with no timestamp where it is tagged. "Detached-`HEAD` attribution" can still place a `HEAD` one.
- Planning done in a separate session that stays on the default branch has no same-session successor and is not moved.
- `cost --summary`'s `Scope:` caption's "matched by directory path" means the bound does not test which repository each turn worked on. A session filed under a worktree is read whole, whatever a subagent's working directory (see "Subagent attribution"). A session filed above the repository is narrowed record by record on `cwd` (see `docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`", "A session started in a directory above the repo").
- Inside a review round's window, the round's own key governs every record.
- Rounds price a whole dispatch at its spawn record's branch, while per-record consumers split a subagent that straddles a switch.
- `review-trace` renders `?` where per-record consumers fall forward.
- `--include-subagents` output, in any form, can carry another project's skill names, because a subagent file under an in-repo session is read whatever repo the subagent worked in. A skill name can itself identify a private project. `--branches X` additionally counts such records under X. Treat all `skill-invocation --include-subagents` output as local-only.
- A default `skill-invocation` run, with or without `--include-subagents`, reads this repo's sessions in every declared account. A skill invoked in this repo's sessions in one account only, such as an account-level plugin or skill directory, therefore appears in its output by name, and that name can identify a private project. Treat a default run's output as local-only too. That holds at any number of declared accounts, and with a single top-level `--config-dir` named: no run of this command is a publication instrument (see `docs/private-project-redaction.md` § "This repository, one account"). An explicit `--projects GLOB` run is local-only for the same reason.
- A session that moves its working directory into another repo can name a foreign branch as the pre-branch successor, so the leading run goes to that name and this PR's branch loses it. A foreign-repo default-branch stretch followed by a branch here is credited to this PR.
- Sidechain records are identified by each record's own `isSidechain` flag, not by which file holds them. A record in a `subagents/*.jsonl` file without the flag is treated as a main-thread record: it keeps its own tag, and that tag enters the timeline, where it can attribute later subagent records and become the pre-branch successor. The subagent-format drift warning fires only when main-thread spawns are recorded and no flagged assistant turn is read, so it does not catch a partial loss of the flag. `pr-cost` and `workstream-cost` emit no drift warning.
