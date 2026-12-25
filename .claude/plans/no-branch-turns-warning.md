# Count `HEAD`-tagged turns toward a branch in every cost report

## Context

The goal is for the cost reports to count a session's `HEAD`-tagged turns that ran in the repository toward the branch they belong to, in the sessions each report reads, and to agree with each other on which branch that is.

Ask: "the warning should state its own size or head turns should count toward a branch" (carried from a handoff); "No you are not allowed to remove the block. It needs to be fixed" (carried from a handoff); "I think cost reports should march. Collaborate with the data engineer and architect"

A session filed in a directory above the repository can tag its records `HEAD` until it enters a worktree with `EnterWorktree` (`docs/transcript-analysis.md`, "A session started in a directory above the repo"). `cost --summary` drops those records under `--branches` and prints a fixed `TURNS ON NO BRANCH` line that gives no size. A reader of the block cannot tell whether the omission is negligible or most of the work. The other `--branches` reports drop the same turns from the branch.

## Approach

Count the turns, by one rule that every branch-filtered report shares. A main-thread `HEAD` turn counts toward branch X when both of these hold:
1. The session's main thread shows that X is the turn's branch, in either of two ways:
   - **Only branch.** X is the only branch it recorded besides `main`, `master` and `develop`.
   - **Same branch on both sides.** In the turn's own directory, X is the last branch it recorded before the turn and the first it recorded after it.
2. The turn ran in X's own worktree or in the main checkout, as far as the recorded paths and X's name show them.

The second way is for a rebase in a session that works in several worktrees one after another (rows 78 and 80). Where the first way finds a branch, the second can only name the same one, so the two never disagree.

A worktree is X's own when X was first recorded in it. When X was first recorded in the main checkout, X's own worktree is the folder named for it, `.claude/worktrees/<X>` in that checkout (rows 93 and 103). This repository's tooling puts a branch's worktree there (row 104).

Any other `HEAD` turn stays on no branch. `HEAD` is the absence of a branch name, so the rule never changes a turn that has one.

The `TURNS ON NO BRANCH` line stays. It fires only for a `HEAD` turn the rule leaves alone, and its sentence now says so.

The rule goes into the shared attribution in `scope.py`, so the PR cost block, `pr-cost`, `period-cost`, `review-round-cost` and the other commands that attribute a turn to a branch use it alike. `commit-gate` and `rearm-backtest` match the raw tag, so they do not. The block adds one limit: it credits a `HEAD` turn only when the turn's `cwd` is at or under one of this repository's listed worktrees.

| Names on the session's main thread | A `HEAD` turn that passes the directory test counts toward |
|---|---|
| `HEAD` and X, in any order: before the worktree is entered, during a rebase, or after | X |
| `main`, X and `HEAD`, in any order | X |
| X, `HEAD` and `worktree-agent-*` | X |
| X, `HEAD`, X in one directory, and Y at any other point of the session | X |
| X, Y and `HEAD` in any other order, with Y in this repository or another | no branch |
| `main` and `HEAD`, or `HEAD` alone | no branch, as today |

**The only branch besides `main`** (rows 60 and 79). Exactly one branch name appears on the session's main-thread records, once `main`, `master`, `develop`, `HEAD` and `worktree-agent-*` are set aside.
- The whole session counts, before any date window. Order and timestamps do not matter.
- Every main-thread record's name counts, with or without a `cwd`.
- A subagent record's own name never counts.
- A second branch recorded later takes the session's earlier `HEAD` turns back to no branch, except those the second way also places. A published figure can therefore fall at its next sync (row 63).

**The same branch on both sides** (rows 78, 80, 81 and 82). It reads the main-thread records whose `cwd` is exactly the turn's, compared as text, and that carry any name but `HEAD`.
- The nearest of them with an earlier timestamp and the nearest with a later one must both carry X.
- `main`, `master`, `develop` or a `worktree-agent-*` name on either side stops this way from placing the turn.
- A record that shares its timestamp with the turn, or with either of those two records, must carry X too.
- A record in another directory is never one of the two. A move to another worktree during the rebase therefore changes nothing.
- It never works out where a worktree begins or ends, so a branch name containing `/` cannot mislead it.
- It does not place a `HEAD` stretch that has no named record after it yet. An open PR's rebase turns therefore appear once the session records X there again.
- It does not place a turn with no timestamp.
- A branch recorded at a later time never takes such a turn back, because its record sorts after both of those that decided it.

**The directory test** (rows 61, 70 and 71). It applies to both ways. It compares paths as text, segment by segment, and runs no filesystem or git call.
- X's home is the `cwd` of the first main-thread record that carries X and an absolute `cwd`. The record's raw tag decides, not the branch the pre-branch step gives it.
- When the home is under a `.claude/worktrees/`, the worktree that holds it is X's only own worktree.
- When the home is in the main checkout `<repo>`, at its root or below it and outside `<repo>/.claude/worktrees/`, X's own worktree is the folder `<repo>/.claude/worktrees/<X>`. `<X>` is the branch's full name, any `/` in it included.
  - The session does not have to record X in that folder.
  - Every `HEAD` turn there passes the test, whenever in the session it ran (rows 105 and 108).
- When the home is under `<repo>/.claude/worktrees/`, the repository is `<repo>`. Otherwise it is the home itself, because nothing in the session shows how far that checkout reaches.
- A turn whose `cwd` is under a `.claude/worktrees/` ran in a worktree. It counts in two cases:
  - the home is under the same `.claude/worktrees/`, and one of the two directories is at or under the other;
  - the home is in the main checkout, and the turn's `cwd` is at or under X's folder there.
- Any other turn counts when its `cwd` is at or under the repository.
- A turn with no absolute `cwd` does not count.
- For the second way, the test keeps out a turn in another worktree whose neighbours carry X only because the tag did not follow a change of directory (rows 36 and 70).

| X was first recorded in | `HEAD` turns that count toward X | `HEAD` turns that stay on no branch |
|---|---|---|
| `<repo>/.claude/worktrees/feature/a` | in that worktree and below it; in `<repo>` and below it, outside `.claude/worktrees/` | in `<repo>/.claude/worktrees/feature/b` or any other worktree, one whose folder is named for X included; in a parent directory or another repository |
| `<repo>/.claude/worktrees/a/sub` | in `<repo>/.claude/worktrees/a`; in its `sub` and below it; in `<repo>` and below it, outside `.claude/worktrees/` | in `<repo>/.claude/worktrees/a/other`; in any other worktree |
| `<repo>` | in `<repo>` and below it, outside `.claude/worktrees/`; in `<repo>/.claude/worktrees/<X>` and below it | in any other worktree under `<repo>/.claude/worktrees/`, one where X was checked out later included; in a parent directory or another repository |
| `<repo>/sub` | in `<repo>/sub` and below it; in `<repo>/.claude/worktrees/<X>` and below it | in the rest of `<repo>`; in any other worktree under `<repo>/.claude/worktrees/` |
| a linked worktree outside `.claude/worktrees/` | in that worktree and below it | in its main checkout, outside that worktree; when that worktree is outside the main checkout, in any worktree under that checkout's `.claude/worktrees/` |

The last two rows leave out some main-checkout turns. The engineer accepted that, with the warning still shown (row 69).

**What the rule cannot see.** It reads recorded names, their order and path text, not what the work was for. Three results therefore differ from what the engineer was first told (rows 71 and 72). The engineer has since accepted all three as documented limits (row 77):
- Counted with no warning: work on a second branch whose name was never recorded, done under `HEAD` in the main checkout or in X's own worktree, where the directory test passes.
- Counted with no warning: a `HEAD` turn in another worktree that sits inside the main checkout but outside `.claude/worktrees/`, such as `<repo>/.worktrees/b`.
- Left out, with the warning: a `HEAD` turn in a subfolder of X's worktree beside the one where X was first recorded.

`HEAD` work on `main`, `master` or `develop` in those places also counts toward X with no warning, even when the session recorded that name. The engineer approved publishing the `HEAD` turns of such a session (row 79).

The second way adds one more result, which the engineer approved publishing (rows 83 and 87):
- Counted with no warning: `HEAD` work that was not for X, done between two stretches of X in the same directory, where the directory test passes. An example is a detached checkout of someone else's ref in X's own worktree, followed by a return to X. The session can have recorded that other branch elsewhere.

Counting a later worktree by its folder name (row 103) gives three more results:
- Counted with no warning, in the public block too: every `HEAD` turn in X's folder that one of the two ways gives to X (rows 105 and 110). That includes work done before X was checked out there, a detached look at another ref, and work done while the folder held something else. The engineer confirmed this result (row 108).
- Left out, with the warning: a `HEAD` turn in a later worktree of X whose folder has another name (row 103).
- Left out, with the warning: a `HEAD` turn in X's second worktree when X was first recorded in another worktree under `.claude/worktrees/`, even when the second folder is named for X (rows 100 and 106). A branch first recorded in a linked worktree outside the main checkout is treated the same way (row 101).

The path test has one more result, which the engineer keeps as a documented limit (rows 107, 109 and 111):
- Counted with no warning, in the public block too: a `HEAD` turn in another worktree placed below X's folder, or below the directory under `.claude/worktrees/` where X was first recorded. One cause is a directory that only holds worktrees, such as `.claude/worktrees/feature` above `feature/b`.

A subagent record takes the branch of the latest main-thread turn at or before its own time, as today. It therefore moves with a placed `HEAD` turn. The match is by time, not by which turn started the subagent, and the engineer chose to publish on that basis (rows 59 and 68).

**Where commands can still differ on a turn.** There are three causes.

The block's listed-worktree limit can leave out a `HEAD` turn that another command credits, for example when:
- the session's only branch has the PR's branch name but belongs to another repository;
- the turn ran in a linked worktree outside the main checkout, and that worktree has since been removed.

In a session filed above the repository, the block's commands drop the records outside it before they attribute the rest:
- They match a subagent record against in-repository main-thread turns only. They can therefore credit a subagent record that a full read leaves on no branch, because the latest main-thread turn before it ran outside the repository.
- They still count a branch recorded only out there as a second branch, and still know where each branch was first recorded, because the reader runs M1 over the whole session before it drops those records (M9).
- The second way reads the same neighbours as a full read, because the reader keeps or drops a record by its `cwd` alone (row 81).

The dollar and round figures merge the records of one request into one turn before they attribute it, and the turn keeps only the first record's tag. The spawn count and several other reports attribute each record by itself (row 89).
- The two can differ when the tag changes inside one request. For example, in a session with several branches, one response runs `git rebase` on X and then spawns an agent. The dollars count the turn toward X. The spawn's own record is tagged `HEAD`, and stays on no branch until X is recorded in that directory again.
- The commands already differ this way without this change, and this plan leaves it.

**Existing `pr-cost` rows.** `REVIEW_ROUND_RULE` moves from 2 to 3. The one number covers both ways and later worktrees, because no released checkout stamps 3 (row 84). Rule-2 rows stay as captured, and the round reports read them beside rule-3 rows, as the engineer chose (row 54).
- The new rule only adds rounds and dollars to a named branch, so a rule-2 row is still a correct count of what it recorded (row 24).
- A plain `--record` leaves a rule-2 row alone, because the engineer chose to keep these rows (row 31). It re-records only a row under a rule below every comparable one.
- A rule-1 row stops qualifying for that re-record once its branch gains `HEAD` turns, because its totals no longer reproduce (row 65). It then stays out of the round reports. The docs and the changelog name this cause and its remedy, `--record --force --pr N` within `cleanupPeriodDays`, with the flags that reproduce the row's original scope (row 90).
- A rule-3 row can hold rounds that a later capture does not, when its session records a second branch afterwards and only the first way had placed those rounds. `--force` then refuses the shorter capture (row 63). It does not refuse a capture that is lower only in dollars, tokens or turns (row 75).
- Each round report says how many of the PRs behind its figures are under the older rule.

**`routing-guard` captures.** `_CAPTURE_REVISION` stays at 1.
- A stored field keeps its meaning, which is a figure built from the rounds, turns and denies attributed to the branch.
- A bump would strand every capture file, those of branches with no `HEAD` stretch included, and a branch whose transcripts aged out cannot be captured again.
- An older file was built without the `HEAD` rounds. Its loops can be grouped differently, and its key states were worked out without those rounds, so its figures are not a lower bound (row 64). The docs give the delete-and-re-capture step.

**Rollback.** Recovery is forward-only. An older checkout corrupts no row, but it drops every rule-3 row from the round reports and will not re-record or force over one (row 46). `_STUDY_REVISION` moves to 2, so `routing-study` refuses a run file from the other side of the change instead of silently dropping its rows.

**Alternatives set aside:**
- **State a size in the warning.** The total stays wrong, and the block's fixed lines carry no count by design (row 9).
- **Apply the rule in `cost` and `cost-counts` only.** The block and the `pr-cost` row for the same PR would then treat the same `HEAD` turn differently, which the engineer's answers rule out (rows 18 and 32).
- **Rename the tags before each command attributes.** Every command must then remember to call it, and one that forgets disagrees silently. The shared attribution already sits on every path (row 21).
- **Count every `HEAD` turn, with no `cwd` test.** Commands that read a session whole would count the parent-directory turns the engineer left out (rows 20 and 22).
- **Take the nearest branch before or after the turn, checkout by checkout.** This would also place a stretch with X on one side only. It has to work out which directories make up one checkout, and a path does not show where a worktree name containing `/` ends. The engineer chose the simpler rule (row 58), and then the narrower second way (row 78), which only compares `cwd` texts for equality.
- **Replace the second way with "the only branch recorded in the turn's exact directory".** The local reads gave no reason to prefer it (row 80). It would also place a stretch with X on one side only, where nothing shows that the work returned to X, and a branch recorded there later would take placed turns back. The engineer's answer was to a question about a stretch with the branch on both sides.
- **Take the nearest named records anywhere in the session, and require that they share the turn's `cwd`.** A move to another worktree during a rebase would leave its turns out. The block's reader drops records by `cwd`, so it would also have to keep the whole session's timeline to agree with a full read.
- **Skip the directory test for the second way.** A `HEAD` turn in another worktree would then count toward X when the tag did not follow a change of directory (row 36), which row 70 rules out.
- **Treat every worktree where X is recorded as X's own.** The first records in another worktree can carry X's tag from the directory the session left (row 36). The `HEAD` turns of a detached review worktree would then count toward X, which row 70 rules out.
- **Treat a later worktree as X's own when X is recorded on both sides of the turn there.** Two visits to another worktree, each arriving with X's tag, pass that test too.
- **Count a later worktree once the session's tag turns to X there.** The engineer chose the folder name instead (row 103). The tag rule also counts `HEAD` work done in that worktree before X was checked out there, whatever the folder is, and a tag that turns to X in a worktree holding something else (row 95). It leaves out a worktree the session entered with the tag already on X (row 97). It also needs rules for records that share a timestamp.
- **Count the folder named for X wherever X was first recorded.** This would count the second worktree of a branch first recorded in another one, which the engineer chose to keep as a documented limit (row 100).
- **Leave the second way out of the public block.** The block and the `pr-cost` row would then differ on every rebase in a session with several branches, which row 18 rules out.
- **Count only a leading `HEAD` stretch.** It misses the rebase stretch (row 2), so ordinary PRs would keep losing turns.
- **Keep every turn that was placed before a second branch appeared.** Apart from the turns the second way places, this would guess which branch they were for, and row 58 leaves them uncounted.
- **Treat worktrees whose paths share a first segment under `.claude/worktrees/` as one.** This would count every subfolder of X's worktree. It would also count `feature/b` for a branch first recorded in `feature/a`, which row 70 rules out.
- **Judge the block from the records inside the repository alone.** This would drop M9. The first way would then count `HEAD` turns in a session that also recorded a branch in another repository, which row 58 rules out, and the block would disagree with a command that reads the session in full.
- **Find the repository's root on disk.** Reports read sessions whose directories are gone (row 45), so the same transcripts would give a different figure once a checkout is removed.
- **Let the block use its worktree list to find the repository and tell its worktrees apart.** The commands with no such list cannot do the same, so the block and the `pr-cost` row would differ on the turns it changes, which row 18 rules out. Two groups of turns would change:
  - Main-checkout `HEAD` turns would count when the branch was first recorded in a linked worktree outside `.claude/worktrees/`, as row 56 reads. The engineer accepted leaving those out with the warning (row 69).
  - `HEAD` turns in another worktree inside the main checkout but outside `.claude/worktrees/` would stay out. The engineer accepted counting those (row 77).
- **Tell the reader to run `pr-cost --record` before pulling, to lift rule-1 rows.** The same run records every uncaptured PR under rule 2, without its `HEAD` turns, and a later plain `--record` leaves those rows alone (row 76). The instruction would also ship inside the pull it has to precede.
- **Rely on the shared rule alone for the block.** When a session's only branch has the PR's branch name but was first recorded in another repository, the block would publish that repository's `HEAD` turns (row 37).
- **Four other ways to treat existing `pr-cost` rows:**
  - Let a plain `--record` move each reproducing rule-2 row to 3. That re-prices rows the engineer chose to keep (rows 31 and 43).
  - Bump the rule and exclude every older row, as today's readers do. The engineer chose to read both together (row 54), and a row whose transcripts aged out would be lost to the round reports and the routing study for good (row 7).
  - Leave the stamp at 2. One stamp would then name two definitions.
  - Apply the rule to dollars and leave rounds on the old rule. `review-round-cost`'s branch totals would then disagree with `cost` (row 23), and a round opened on `HEAD` would stay out with no mark.

**Root:** the PR cost block leaves out turns tagged `HEAD` that belong to the PR's branch, and its warning does not say how much is missing.

**Givens:**
- G1. Claude Code writes `gitBranch: "HEAD"` both on a detached checkout and, in a session started outside a git repository, until the session enters a worktree. Reason: the vendor sets the tag.

**Ledger:**
1. [verified: claude/.claude/scripts/transcript_analysis/scope.py:1458-1485; claude/.claude/scripts/transcript_analysis/cost.py:853-860] A main-thread record keeps its own tag, so a `HEAD` record never matches a `--branches` filter and `cost` skips it. — anchors: root
2. [verified: read-only reads of local transcripts, 2026-12-23] `HEAD` stretches take two shapes. One precedes the first named branch in a session started above a repository. The other sits between two stretches of one branch in a session filed under a worktree, usually starting at a `git rebase`. — anchors: root
3. [verified: docs/transcript-analysis.md:108-110; read-only reads of local transcripts, 2026-12-23] In a session filed above the repository, the `cwd` filter runs before attribution. Some of the first shape's turns have a `cwd` above the repository, so they are dropped before any branch rule sees them, and no line marks them. — anchors: root, row2
4. [verified: scope.py:1366-1394, 1441-1485; review_rounds.py:282-290; subagent_mix.py:354-358] `cost`, the spawn counter and the round counter all take branches from the records they are given. Renaming a record's tag beforehand therefore reaches all three, subagent records included, with no change to them. — anchors: row1 — superseded by row21: the rule sits inside the shared attribution, so no caller renames a tag beforehand
5. [verified: scope.py:1408-1438] A record renamed to a default branch keeps its own timestamp, so the pre-branch step moves it to the first branch entered when it precedes that entry. — anchors: row4 — superseded by row50: a `HEAD` turn takes a final branch, so the pre-branch step does not move it
6. [verified: review_rounds.py:46-58; ledger_rounds.py:91] `REVIEW_ROUND_RULE` must be bumped with any change to which branch a recorded round goes to, and the ledger readers exclude every row stamped with another value. — anchors: root
7. [verified: docs/design-decisions/review-orchestrator-routing-gate.md:97-104; docs/pr-cost.md:348-353] The routing study selects its PRs through that same exclusion. A plain `--record` restores a row only when its session, turn and token totals reproduce. A row whose transcripts aged out cannot be restored in full. — anchors: row6
8. [verified: .claude/plans/pr-cost-pre-worktree-spend.md:225-226] For the pre-branch rule, the engineer chose every per-record consumer, to avoid divergence among figures. No answer covers `HEAD`. — anchors: root — superseded by row18: "No answer covers `HEAD`"
9. [verified: docs/private-project-redaction.md:212-227, 245-252] The block's two fixed lines name no branch and no count. Sessions filed under a worktree's slug are read whole with no `cwd` test. A diff that widens either call's scope is a P1 finding. — anchors: root
10. [verified: grep for `compute_review_round_counts(` and `_spawn_counts_by_agent_type(` over `claude/` and `evals/`] Outside tests, only `cmd_cost_counts` calls either counter. Renaming records there changes no ledger cell, so `REVIEW_ROUND_RULE` stays at 2. — anchors: row6 — superseded by row21: the rule also reaches the rounds a ledger cell records, so `REVIEW_ROUND_RULE` moves to 3
11. [verified: docs/transcript-analysis.md:106, 3019] The block already differs from `pr-cost` and `period-cost` in the sessions it reads, and the docs list the differences. — anchors: row8
12. [verified: docs/transcript-analysis.md:1182; scope.py:1431-1438] A main-thread record with no timestamp stays where it is tagged. — anchors: root — superseded by row73: a `HEAD` record with no timestamp, which the rule can place
13. [verified: scope.py:1397-1400, 1422] `_names_no_pr_branch` covers `HEAD` and `worktree-agent-*`, and the pre-branch step already skips both when it picks a branch. — anchors: root
14. [verified: code-file-size-exceptions.toml; docs/design-decisions/code-file-line-limit.md:47-50] `scope.py` and `cost.py` sit at exact line ceilings, and any length change edits the file's row. — anchors: root
15. [verified: claude/.claude/scripts/tests/test_transcript_analysis_branch_attribution_structure.py; claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py] A new literal `gitBranch` read, a new package module and a new test file each need a table entry in these two tests. — anchors: root
16. [unverified] In the second `Ask:` quote, "the block" is the PR cost block. This design keeps the block and the `TURNS ON NO BRANCH` line, so it holds if the quote meant the warning instead. — anchors: root
17. [unverified] A `HEAD` stretch belongs to the branch before it, or else the first after it. A detached checkout of someone else's work inside a session is credited too, and the docs state that limit. — anchors: row2 — superseded by row22: the branch before or after must come from the same checkout — superseded by row58: the branch before or after the stretch no longer decides
18. [engineer-verified: "I think cost reports should march. Collaborate with the data engineer and architect"] The engineer's answer to whether the `HEAD` rule should also apply to the other branch-filtered commands, such as `pr-cost` and `period-cost`. — anchors: root
19. [unverified] "March" in row 18 means "match", so one `HEAD` rule applies in every command that attributes turns to a branch. Whether it also asks every report to read the same sessions as the block is an open decision. — anchors: row18 — superseded by row32: "Whether it also asks every report to read the same sessions as the block is an open decision"
20. [engineer-verified: "Leave out (Recommended)"] `HEAD` turns that ran in the parent directory, outside the repository, do not count toward the PR. — anchors: root
21. [verified: scope.py:1441-1492; review_rounds.py:281-290; review_trace.py:250-309; docs/transcript-analysis.md:1157-1163; test_transcript_analysis_branch_attribution_structure.py:150-219] Every `--branches` consumer takes a turn's branch from `scope._attributed_branch` or `scope._timeline_entry`. The two positional ones, round attribution and `review-trace`, carry `scope._branch_tag` forward instead. A structure test pins that list. A rule placed under both paths reaches every report. — anchors: row18, row19
22. [verified: read-only reads of local transcripts, 2026-12-23] A session started above a repository also holds `HEAD` turns whose `cwd` is outside the checkout it enters, some of them inside another repository. The block's `cwd` filter drops them only in a session filed above the repository. `period-cost`, and `pr-cost --projects '*'`, read such a session whole. — anchors: row20, row21
23. [verified: review_rounds.py:415-493] `review-round-cost`'s branch totals include turns outside any round, attributed by the same function that keys the rounds. — anchors: row21
24. [verified: review_rounds.py:255-295; scope.py:1431-1438] A round's window does not depend on its branch, and the rule never changes a turn that already has a named branch. A round can therefore only move from `HEAD` to a named branch. Every round and dollar that rule 2 gave a named branch stays there under rule 3. — anchors: row6, row21
25. [verified: pr_cost.py:486-523] A plain `--record` re-stamps an older-rule row only when its session, turn and token totals all reproduce, so it leaves a row that would gain `HEAD` turns as captured. `--force` compares round counts only between two cells under one rule. — anchors: row24
26. [verified: routing_study.py:330-349, 689] The routing study writes exclusion labels as `#` lines, which `--pool` skips when it reads a file. Rewording a label breaks no saved file. — anchors: row6
27. [verified: .claude/plans/pr-cost-pre-worktree-spend.md:228-229] For the pre-branch cutover, the engineer chose no backfill, existing `pr-cost` rows included. No answer covers this cutover. — anchors: root — superseded by row31: "No answer covers this cutover"
28. [verified: period_cost.py:203-217, 362-388, 497-510] `period-cost` anchors on `scope._timeline_entry`, and it already holds the two path helpers the same-checkout test needs. — anchors: row21 — superseded by row61: "the same-checkout test", because the inside-the-repository test now needs them
29. [verified: grep for `include_ancestor_sessions=True` over `claude/`] Only `cost` and `cost-counts` read sessions filed above the repository under `--this-repo`. A `pr-cost` row can therefore still be lower than its PR's block under the same rule. — anchors: row11, row19
30. [unverified] `HEAD` work in the main checkout after the session leaves a worktree belongs to the branch it left. How often that shape occurs was not measured. — anchors: row22 — superseded by row51: the turn takes that branch only when no different branch follows
31. [engineer-verified: "Keep them (Recommended)"] The engineer's answer to what should happen to `pr-cost` rows saved under the old rule. The question said that a row includes a count of review rounds, and that the new rule only adds rounds and dollars to a branch. — anchors: root
32. [engineer-verified: "Rule now (Recommended)"] The engineer's answer to whether the shared rule is enough for now. The question said that only the PR block reads sessions started above the repository, so a `pr-cost` row can show less than its PR's block. — anchors: root
33. [unverified] "Keep" in row 31 covers how the rows are read as well as their figures, so the round reports and the routing study go on counting rule-2 rows beside rule-3 rows. — anchors: row24, row31 — superseded by row54: the inference from row 31, because the engineer's answer now settles how the rows are read
34. [engineer-verified: "Both stand (Recommended)"] The two asks on the `Ask:` line that are carried from a handoff still stand as this plan's goal. — anchors: root
35. [engineer-verified: "Proceed anyway"] This plan goes ahead at its `Projected diff:` without a split. — anchors: root
36. [verified: docs/transcript-analysis.md:110, 2894-2896] A session's tag does not follow its `cwd`. Changing directory leaves the tag in place, the tag can lag a move into a new worktree, and a stale branch name can be carried into another repository's checkout. A record's own `cwd` therefore does not show which checkout its branch belongs to. — anchors: row22
37. [unverified] The first main-thread record that carries a branch name ran in that branch's checkout. A branch switched by path while the session stood in another directory breaks this. The block's repository boundary does not rest on it, because M6 tests the turn's own `cwd`. — anchors: row36
38. [verified: cwd_scope.py:42-76; scope.py:877-887; cost.py:686; subagent_mix.py:530-539] The block's two calls already build a test for "`cwd` at or under one of this repository's listed worktrees", and no other command builds it. — anchors: row9
39. [verified: cost.py:827; review_rounds.py:282, 599-633; subagent_mix.py:354] The block's dollars, rounds and spawns each build their own session context from the records, so that test reaches them only as an argument. — anchors: row38
40. [verified: claude/.claude/scripts/review-pr-checkout.sh:613-620] `/review-pr` adds a detached worktree for another PR under the main checkout's `.claude/worktrees/`. — anchors: row22
41. [unverified] How often a `HEAD` stretch sits between two different branches, or in a subdirectory of a checkout the session does not show, was not measured, because a hook denied the local count. The rule leaves both on no branch, so a wrong guess about their frequency costs coverage and never credits a wrong PR. — anchors: row2 — superseded by row67: the number of branches in the session now decides what is left out
42. [verified: docs/private-project-redaction.md:224-227] A change to what the block prints reopens the publication bar. No engineer answer covers publishing the turns this change newly counts. — anchors: row9 — superseded by row53: "No engineer answer covers publishing the turns this change newly counts"
43. [verified: pr_cost.py:508-523, 1181-1216; docs/pr-cost.md § "The re-record contract"] If only the constant moved to 3, a plain `--record` would re-record every rule-2 row whose totals reproduce. The new row takes the current rates and that run's join confidence and proxy columns. — anchors: row25, row31
44. [verified: routing_guard.py:60-62, 1078-1094; docs/transcript-analysis.md § "Known gaps" under `routing-guard`] A capture takes each round's and deny's branch from `_session_record_branches`, and a file is never rebuilt at the same revision. An earlier pricing change kept revision 1 and documented a delete-and-re-capture step. — anchors: row21
45. [verified: scope.py:859-866; docs/transcript-analysis.md, "Repository resolution" under `period-cost`] `pr-cost` and `period-cost` read sessions whose worktree or directory no longer exists. — anchors: row21
46. [verified: ledger_rounds.py:91; pr_cost.py:486-487, 513] A checkout without this change excludes a rule-3 row from the round reports, refuses `--force` over it and skips it under a plain `--record`. — anchors: row6
47. [verified: routing_study.py:39-40, 309-311, 336-345] `routing-study` refuses a `--pool` file whose study revision differs from its own, and skips `#` lines when it reads one. — anchors: row26
48. [verified: tests/_pr_cost_helpers.py:972-988; tests/test_transcript_pr_cost.py:3447-3453] The shared older-rule fixture seeds a cell one rule below the current one, with an extra round, and one test moves the rule number alone. Once the rule is 3, both describe a comparable row. — anchors: row25
49. [verified: cost.py:1088-1094; grep for `TURNS ON NO BRANCH` over `claude/`] The warning says that turns "recorded on no branch" are left out. The rule counts some of those turns, so the sentence becomes wrong. It is spelled out in `cost.py` and once in `_cost_report_helpers.py`. — anchors: row9
50. [verified: scope.py:1408-1438, 1458-1485; cost.py:860-865] The pre-branch run comes from the raw tags, so each naming record's final branch is known before a `HEAD` turn is placed. A `HEAD` turn can therefore take a final branch, and the full report's pre-branch line then counts none of them. — anchors: row21 — superseded by row60: "each naming record's final branch", because the branch a placed turn takes is never a default branch and is already final
51. [unverified] `HEAD` work in the main checkout after the session leaves a worktree belongs to the branch it left, when no different branch follows in that checkout or its worktrees. How often that shape occurs was not measured. — anchors: row22, row36 — superseded by row58: "when no different branch follows", because the session must hold no second branch at all
52. [unverified] The answer in row 35 was given when this plan projected about 700 lines. Whether it also covers the current projection is an open decision. — anchors: row35 — superseded by row55: "Whether it also covers the current projection is an open decision"
53. [engineer-verified: "Approve all three (Recommended)"] The engineer approves the public PR cost block counting: `HEAD` turns that ran inside this repository's worktrees and are matched to the PR's branch, with their dollars, tokens, models, turn and session counts, review rounds and agent spawns; subagents started during those turns, even ones that worked in another directory; and a reworded warning naming no branch or count. The question said a counted turn could still have touched another repository by path or one nested inside a worktree. — anchors: root
54. [engineer-verified: "Read together (Recommended)"] `review-cost-by-size` and the routing study read rule-2 rows together with rule-3 rows. — anchors: root
55. [engineer-verified: "Proceed anyway"] This plan goes ahead at its `Projected diff:` of about 1,200 lines without a split. — anchors: root — superseded by row88: "of about 1,200 lines"
56. [engineer-verified: "Include it (Recommended)"] `HEAD` turns run in the repository's main checkout are counted and published in the PR cost block. — anchors: root — superseded by row69: main-checkout `HEAD` turns stay uncounted when the branch was first recorded in a subfolder of the main checkout or in a linked worktree outside `.claude/worktrees/`
57. [engineer-verified: "Keep both (Recommended)"] The two report lines that count old rows and the routing study's new revision number stay in this plan's scope. — anchors: root
58. [engineer-verified: "Simpler rule (Recommended)"] The plan uses the simpler rule in place of the per-checkout one. The question described it as: count `HEAD` turns only when the session worked on exactly one branch besides main, and the turn ran inside that repository; sessions that worked on several branches leave `HEAD` turns uncounted, with the warning still shown. — anchors: root — superseded by row77: "sessions that worked on several branches leave `HEAD` turns uncounted, with the warning still shown", for the places row 77 names, when the session never recorded the other branch's name — superseded by row78: "count `HEAD` turns only when the session worked on exactly one branch besides main" and "sessions that worked on several branches leave `HEAD` turns uncounted", for a `HEAD` stretch with the same branch just before and just after it in the same folder
59. [engineer-verified: "Publish by timing"] In the public PR cost block, the engineer accepts that a background subagent is matched to a branch by when it ran, so one started during a turn that is not counted can be counted, even if it worked in another repository. — anchors: row53
60. [unverified] "One branch besides main" in row 58 also sets aside `master`, `develop`, `HEAD` and `worktree-agent-*`, the names no branch-to-PR join uses (`scope.py:1403-1405`). A branch counts as worked on when any main-thread record of the session carries its name. — anchors: row13, row58 — superseded by row79: `master` and `develop` as an inference, because the engineer's answer now covers them — superseded by row87: `worktree-agent-*` as an inference, because the engineer's answer now covers it
61. [unverified] "Inside that repository" in row 58 means at or under the main checkout when the branch was first recorded in one of its `.claude/worktrees/`, and otherwise at or under the directory where the branch was first recorded. A transcript shows no other repository boundary. A `HEAD` turn in the main checkout therefore stays on no branch when the branch was first recorded in a linked worktree outside `.claude/worktrees/`, or in a subdirectory of the main checkout. Whether the engineer accepts that narrowing of row 56 is an open decision. — anchors: row36, row37, row45, row56, row58 — superseded by row69: "Whether the engineer accepts that narrowing of row 56 is an open decision" — superseded by row71: "at or under", for a turn whose `cwd` is under a `.claude/worktrees/`
62. [verified: scope.py:368-411, 521-530] For a session filed above the repository, the block's reader drops the records outside it before attribution runs. Attribution therefore cannot see a branch recorded only out there. The reader holds all of the session's records just before it drops them. — anchors: row3, row58
63. [verified: scope.py:1441-1455; pr_cost.py:474-505] Attribution is rebuilt from the session's full records on every read, so a second branch recorded later takes back turns placed earlier. `pr-cost --force` refuses a capture that shows fewer rounds than the row it would replace. — anchors: row58 — superseded by row78: "takes back turns placed earlier", for a turn the second way places
64. [verified: routing_guard.py:914-933, 1109-1136, 1159-1178, 1198-1239] A `routing-guard` capture groups a branch's rounds into loops at each marker write, takes a loop's growth from its first and last rounds, and reads the key states at the rounds. A round missing from the branch can therefore change the grouping, the growth and the key states, not only lower a count. — anchors: row44
65. [verified: pr_cost.py:508-523; docs/pr-cost.md:350-361] A plain `--record` re-records a rule-1 row only when its session, turn and token totals reproduce, and they no longer do once the branch gains `HEAD` turns. `--force` over such a row runs no count check, because the two rules differ. — anchors: row25
66. [verified: routing_study.py:453-483, 563-576, 645-691] The routing study's ratios read a closed look's sample, the eligible PRs up to that look's close. The run file's eligible count also covers PRs merged after the close. — anchors: row47 — superseded by row74: "The routing study's ratios read a closed look's sample", because they read only part of it
67. [unverified] How often a session works on more than one branch besides main was not measured, as the question in row 58 said. Such a session's `HEAD` turns stay on no branch, so a high share costs coverage and credits no wrong PR. — anchors: row2, row58 — superseded by row78: "Such a session's `HEAD` turns stay on no branch", for the turns the second way places
68. [engineer-verified: "So keep in mind subagents can run probes in temp repos so I think you have to publish by timing"] The engineer keeps publishing by timing, after being told that a background subagent started while working in another repository can then be counted in the public PR block. — anchors: row59
69. [engineer-verified: "Accept (Recommended)"] The engineer accepts that `HEAD` turns in the main checkout stay uncounted when the branch was first recorded in a subfolder of the main checkout or in a linked worktree outside `.claude/worktrees/`, with the warning still shown. — anchors: row56, row61
70. [engineer-verified: "Skip other worktrees (Recommended)"] Also leave uncounted any `HEAD` turn that ran in a different worktree from X's. The question said a session can work in another worktree by changing folder only, so that branch is never recorded, and that the rule would otherwise count its `HEAD` turns for X. — anchors: row58 — superseded by row77: "any `HEAD` turn that ran in a different worktree from X's", for a worktree inside the main checkout but outside `.claude/worktrees/` — superseded by row99: "any `HEAD` turn that ran in a different worktree from X's", for a later worktree where the tag turned to X although X was not checked out there — superseded by row103: the row99 marker, because that rule is gone, and "any `HEAD` turn that ran in a different worktree from X's", for the folder named for X when X was first recorded in the main checkout — superseded by row109: "any `HEAD` turn that ran in a different worktree from X's", for another worktree placed below a directory that counts
71. [unverified] "A different worktree from X's" in row 70 is read from path text, by the directory test above. Two results depart from what the engineer was told. A transcript does not show where a worktree name containing `/` ends, so a subfolder of X's worktree beside X's first-record directory reads as another worktree, and its `HEAD` turns stay out. A worktree inside the main checkout but outside `.claude/worktrees/` reads as the main checkout, so its `HEAD` turns count for X with no warning. How often either occurs was not measured. Whether the engineer accepts them is an open decision. — anchors: row36, row45, row58, row61, row70 — superseded by row77: "Whether the engineer accepts them is an open decision" — superseded by row95: "is read from path text", for a branch first recorded in the main checkout, because the order of the tags now decides too — superseded by row103: the row95 marker, because the order of the tags no longer decides, and path text and X's name do
72. [unverified] The rule sees only branch names a main-thread record carries (row 60). A session can do another branch's work under `HEAD` in the main checkout, or in X's own worktree, without recording that branch (row 36). Those turns count for X with no warning. The question in row 58 said that sessions that worked on several branches leave `HEAD` turns uncounted, and row 70 covers only other worktrees. How often this occurs was not measured. Whether the engineer accepts it is an open decision. — anchors: row36, row56, row58, row60, row70 — superseded by row77: "Whether the engineer accepts it is an open decision"
73. [verified: scope.py:1431-1438] The pre-branch step needs a timestamp. M1 and the directory test read only branch names and directories, so the rule can place a `HEAD` record that has no timestamp. — anchors: row60, row61 — superseded by row95: "read only branch names and directories", because M1 also reads the timestamps of the records that name a branch — superseded by row103: the row95 marker, because M1 reads no timestamp
74. [verified: routing_study.py:563-611, 645-659] The routing study's ratios and per-arm means read only the PRs of a closed look's sample whose size bucket meets the per-arm floor. The run file prints them as "comparable PRs", beside the larger "sample PRs" count. — anchors: row47
75. [verified: pr_cost.py:498-504; docs/pr-cost.md:348] The `--force` count check compares only the round count and the summed `agents` per skill. A new capture that is lower only in dollars, tokens or turns is appended with no notice. — anchors: row63
76. [verified: pr_cost.py:1165-1216; docs/pr-cost.md:346-359] A plain `--record` also appends a row for every merged PR it can join that has none yet. Run before the pull, it stamps those rows 2 and leaves out their `HEAD` turns, and M4 leaves a rule-2 row alone afterwards. `--record --force --pr N` after the pull recomputes one row in full while its transcripts survive. — anchors: row43, row65
77. [engineer-verified: "Accept all three (Recommended)"] The engineer accepts three cases as documented limits: another branch's work done under `HEAD` in the main checkout or X's own worktree counts for X with no warning; the same for a worktree inside the main folder but outside `.claude/worktrees/`; and some turns in X's own subfolders stay uncounted, with the warning. The question said the first two also reach the public PR block. — anchors: row71, row72
78. [engineer-verified: "Add the rule now (Recommended)"] The plan adds a second way to place a `HEAD` turn. The question said that the turns still left out include rebases in sessions with several branches, that counting a `HEAD` stretch when the same branch sits just before and after it in the same folder should recover them, and that turns in experiment worktrees would be left out. — anchors: root
79. [engineer-verified: "Yes, cover them (Recommended)"] The approval to publish newly counted turns also covers the `HEAD` turns of a session that touched `master` or `develop` and one feature branch. — anchors: root
80. [verified: read-only reads of local transcripts, 2026-12-24] The reads pointed toward placing a `HEAD` turn that the first way leaves out when the same branch is recorded just before and just after it in exactly its own `cwd`, with the directory test kept. They gave no reason to prefer the wider rule that takes the only branch recorded in that `cwd`. — anchors: row2, row78
81. [verified: cwd_scope.py:101-124; scope.py:405-423] The block's filter keeps or drops a record by its `cwd` text alone, so it keeps every record that shares a kept `HEAD` turn's `cwd`. It can drop the record that sets a branch's home. — anchors: row62, row78
82. [verified: scope.py:1482-1494; pricing.py:343-369] The function that returns a record's branch is given one record and no position, and merging the blocks of one request makes a new object. A record's own `cwd` and timestamp are what it can look up. — anchors: row21, row78
83. [unverified] A `HEAD` stretch with X on both sides in its own directory is X's work. The X turns on either side already count toward X by their own tag, with no `cwd` test, so the stretch claims no more than they do. A session that detaches there for another ref and then returns breaks this, and how often that occurs was not measured. — anchors: row2, row36, row78
84. [verified: `git grep` on origin/main for `REVIEW_ROUND_RULE` and `_STUDY_REVISION`; a search of the local ledger for a cell stamped 3, 2026-12-24] The default branch stamps round rule 2 and study revision 1, and the local ledger read holds no rule-3 cell. — anchors: row6, row47, row78
85. [unverified] The approvals in rows 53, 58, 59, 68, 77 and 79 were given on a rule that left a session's `HEAD` turns out once it recorded a second branch, or before the second way was defined. This plan publishes the turns the second way places, because row 18 asks the reports to match. Whether the engineer approves that, the case in row 83 included, is an open decision. — anchors: row9, row18, row53, row58, row77, row78, row83 — superseded by row87: "Whether the engineer approves that, the case in row 83 included, is an open decision"
86. [unverified] The answer in row 55 was given at about 1,200 projected lines. Whether it also covers the current projection is an open decision. — anchors: row55, row78 — superseded by row88: "Whether it also covers the current projection is an open decision"
87. [engineer-verified: "Approve (Recommended)"] The engineer approves publishing in the public PR cost block the `HEAD` turns, with their cost, tokens and review rounds, of sessions that worked on several branches, even one in another repository, when the PR's branch appears just before and after in the same folder. The question said that detaching there to look at someone else's code and switching back counts too, with no warning; that subagents are matched by time; and that temporary `worktree-agent-*` branches are ignored when counting a session's branches. — anchors: root
88. [engineer-verified: "Proceed anyway (Recommended)"] This plan goes ahead as one PR at its `Projected diff:` of about 2,100 lines, without a split. — anchors: root
89. [verified: pricing.py:343-433; cost.py:801-829; review_rounds.py:649; period_cost.py:579-583; subagent_mix.py:353-358] The dollar and round figures build the branch context after merging one request's records, and a merged turn keeps the first record's tag. The spawn count builds its context from the unmerged records. — anchors: row39, row82
90. [verified: docs/pr-cost.md:348 on origin/main] A bare `--force` run reads the repo scope. An older bare run read the whole machine, and `--projects '*'` reproduces that scan. A row recorded with explicit scope flags needs the same flags again. — anchors: row65, row76
91. [engineer-verified: "Add it (Recommended)"] `claude/.claude/scripts/tests/_pr_cost_round_rule_helpers.py` joins this plan's Critical files. — anchors: root
92. [unverified] "A different worktree from X's" in row 70 also takes in a worktree under `.claude/worktrees/` where X is checked out later, when X was first recorded outside it, such as in the main checkout (`cwd_scope.py:79-95`). The recorded paths do not tell that worktree from one the tag was carried into (row 36). Its `HEAD` turns stay out, with the warning, although the questions in rows 58, 70 and 78 read as counting them. Rows 69 and 77 do not name this case, and how often it occurs was not measured. Whether the engineer accepts it is an open decision. — anchors: row36, row58, row61, row70, row71, row78 — superseded by row93: "Its `HEAD` turns stay out, with the warning" and "Whether the engineer accepts it is an open decision", for a branch first recorded in the main checkout — superseded by row95: "The recorded paths do not tell that worktree from one the tag was carried into", as a reason to leave it out, because the order of the tags does — superseded by row96: the rest of "Whether the engineer accepts it is an open decision" — superseded by row103: the row95 marker, because the folder's name now tells the two apart
93. [engineer-verified: "Count those turns"] The engineer's answer to whether to keep one gap as a documented limit. The question said that a branch first used in the main checkout can later get its own worktree under `.claude/worktrees/`, that detached-`HEAD` turns in that worktree, for example during a rebase, were not counted toward the branch, that the `TURNS ON NO BRANCH` warning then prints, and that the branch's cost reads low. — anchors: root — superseded by row103: "Count those turns", for a later worktree whose folder is not named for the branch
94. [verified: docs/transcript-analysis.md:110 and § "Branch attribution and its limit" under `period-cost`; read-only reads of local transcripts, 2026-12-24] `cwd` follows a move at once, and the tag can lag it. A lagging tag still carries the previous directory's name, so it repeats the name recorded just before the move. The reads pointed the same way, and they also pointed toward a finished rebase turning the tag from `HEAD` back to the branch in the same directory. — anchors: row36
95. [unverified] Where the tag turns to X in a worktree, X is checked out there. Row 37 makes the same assumption for the first record that carries a branch. A tag that changes, while the session stands in that worktree, to a branch checked out somewhere else breaks it. That worktree's `HEAD` turns then count toward X with no warning, in the public PR cost block too. Row 70 still stands for every worktree that is not X's, and the answer in row 93 does not name this case. How often it occurs was not measured. Whether the engineer accepts it is an open decision. — anchors: row37, row70, row93, row94 — superseded by row99: "Whether the engineer accepts it is an open decision" and "Row 70 still stands for every worktree that is not X's", for a later worktree where the tag turned to X — superseded by row103: the whole row and the row99 marker, because no rule reads a turn of the tag
96. [unverified] The answer in row 93 is read as covering a branch first recorded anywhere in the main checkout, a subfolder included. A worktree inside the main checkout but outside `.claude/worktrees/` reads as the main checkout here too (row 71). It does not cover a branch first recorded in one worktree under `.claude/worktrees/` and later checked out in another. This plan keeps the second worktree's `HEAD` turns out, with the warning, because that is how rows 70 and 71 were applied before the answer. The same evidence would find that worktree. How often this occurs was not measured. Whether the engineer accepts leaving it out is an open decision. — anchors: row70, row71, row93 — superseded by row100: "Whether the engineer accepts leaving it out is an open decision" — superseded by row103: "The same evidence would find that worktree", because the evidence is now the folder's name
97. [unverified] When the tag was already X on arrival in a later worktree and has not turned to X there since, the session's records do not tell that worktree from one the tag was carried into. Counting its `HEAD` turns would count the turns row 70 leaves out. They stay out, with the warning, until the session records X there after another name. git keeps one branch out of two worktrees at once by default, so the main checkout has to leave X first, and the session usually records another name in between. How often it does not was not measured. — anchors: row70, row93, row94 — superseded by row103: the whole row, because the folder's name decides, not the tag
98. [verified: claude-skills/skills/plan-review/SKILL.md:96] The question about the projected size is asked once per plan, and a row recording an answer covers later rounds. Row 88 therefore covers the current projection. — anchors: row88
99. [engineer-verified: "Accept that risk (Recommended)"] The engineer accepts one over-count in the rule for later worktrees. The question said that a later worktree counts for the branch once the session's recorded tag changes to that branch there. It said that the tag can change to the branch in a worktree that holds something else, if the session passed through the main checkout too briefly to be tagged there. It also said that detached-`HEAD` turns there are then counted for the branch with no warning, in the public PR cost block too. — anchors: row93, row95 — superseded by row103: the rule its question described, and the over-count accepted under that rule
100. [engineer-verified: "Document it (Recommended)"] The engineer keeps one case as a documented limit. The question said that the rule still misses a branch first used in one worktree under `.claude/worktrees/` and later checked out in a different one, and that detached-`HEAD` turns in the second worktree stay uncounted while the warning prints. — anchors: row96
101. [unverified] A branch first recorded in a linked worktree outside the main checkout, and later checked out in a worktree under `.claude/worktrees/`, is documented as the same limit as row 100. The question in row 100 did not name it. The result is the same: the later worktree's `HEAD` turns stay out, with the warning. How often it occurs was not measured. — anchors: row69, row92, row100
102. [unverified] The answer in row 99 is read as covering the over-count however the tag came to change in that worktree. The question gave one cause, a brief pass through the main checkout. An equally brief pass through a worktree the branch got later gives the same result. — anchors: row95, row99 — superseded by row103: the whole row, because row 99's rule is gone
103. [engineer-verified: "Folder name (Recommended)"] The engineer's answer to which rule should count a later worktree. The question said that the rule accepted before also counted detached-`HEAD` work done in that worktree before the branch was ever checked out there, and published it in the PR cost block. It described the simpler rule as: count a later worktree only if its folder is named for the branch, `.claude/worktrees/<branch>`, which is where this repository's tooling puts it. — anchors: root
104. [verified: claude/.claude/scripts/worktree-ensure.sh:192; claude/.claude/scripts/import-peer-worktrees.sh:169; docs/scripts.md:456; README.md:335; `git check-ref-format --branch`, run 2026-12-24] The script that creates a branch's worktree, the one that imports it from another clone, and both documented manual commands put it at `.claude/worktrees/<branch>` under the main checkout. git refuses a branch name that starts with `/` or has a segment starting with `.`, so that folder always lies below `.claude/worktrees/`. A worktree added by hand can have any other name, and its `HEAD` turns stay out, with the warning. — anchors: row93, row103
105. [unverified] The answer in row 103 is read as letting every `HEAD` turn in the folder named for X pass the directory test, whenever in the session it ran. That includes work done before X was checked out there, a detached look at another ref, and work done while the folder held something else. No warning prints, in the public PR cost block too. The question named the work done before the checkout as a gap in the earlier rule, and did not say that the folder rule still counts it inside X's own folder. The option's description, which the session wrote, said that the rule still counts any detached work inside that folder, even someone else's ref. Row 77 accepts the like case for X's own worktree, on a question asked before later worktrees counted. How often such work occurs was not measured. — anchors: row77, row93, row103 — superseded by row108: the reading as an inference, because the engineer's answer now covers it
106. [unverified] The answer in row 103 is read as changing how a later worktree is recognized, and not which branches can have one. A branch first recorded in another worktree under `.claude/worktrees/` (row 100), or in a linked worktree outside the main checkout (row 101), therefore gets none, even one whose folder is named for it. — anchors: row100, row101, row103
107. [unverified] A worktree placed below a directory that counts reads as part of it, because a path does not show where a worktree begins (row 71). Under `.claude/worktrees/`, that takes in another worktree below the directory where X was first recorded, or below the folder named for X. One cause is a session that first records X in a directory that only holds worktrees, such as `.claude/worktrees/feature` above `feature/b`, while the main checkout is on X. The `HEAD` turns of such a worktree count for X with no warning, in the public PR cost block too. Row 70's answer leaves other worktrees out, and no question in this ledger names this case. How often it occurs was not measured. Whether the engineer accepts it is an open decision. — anchors: row70, row71, row103 — superseded by row109: "Row 70's answer leaves other worktrees out, and no question in this ledger names this case" and "Whether the engineer accepts it is an open decision"
108. [engineer-verified: "Yes, count it (Recommended)"] The engineer confirms one result of the folder-name rule. The question said that under that rule everything done detached inside `.claude/worktrees/<branch>` counts for that branch, including work done there before the branch was checked out, and that it is published in the PR cost block with no warning. It also said that an earlier question, the one in row 103, had named this as a gap in the old rule. — anchors: row103, row105
109. [engineer-verified: "Document it (Recommended)"] The engineer keeps one case as a documented limit. The question said that if a second worktree sits inside the branch's folder, or a session stands in a folder that only holds worktrees, detached work there also counts for the branch with no warning. — anchors: row107
110. [unverified] "Everything" in the question of row 108 is read as the result of the directory test alone. One of the two ways must still give the turn to X. In a session with several branches, a `HEAD` turn in X's folder without X on both sides therefore stays out, with the warning, by the answers in rows 58 and 78. — anchors: row58, row78, row108
111. [unverified] The question in row 109 did not say that these turns also reach the public PR cost block. The plan publishes them on the approval in row 53, which covers `HEAD` turns that ran inside this repository's worktrees and are matched to the PR's branch, and because row 18 asks the reports to match. — anchors: row18, row53, row109
112. [engineer-verified: "Yes, move it (Recommended)"] `claude/.claude/scripts/tests/_ancestor_session_helpers.py` joins this plan's Critical files. — anchors: root

**Mechanisms:**
- M1. A new function in `scope.py` reads a session's records once and returns every branch they name, once the set-aside names are left out, each with its home. — anchors: root, row2, row13, row14, row20, row22, row37, row58, row60, row61, row78, row79, row81
  - It collects names from every main-thread record, those with no `cwd` or no timestamp included. It parses no timestamp.
  - A branch that is never recorded with an absolute `cwd` is returned without a home, and neither way places a turn on it.
  - The first way applies only when the function returns exactly one branch.
  - It skips subagent records, and lines that are not objects, which the block's reader tolerates.
- M2. `_session_branch_context` stores that result, and a new `scope._main_thread_branch(rec, ctx)` returns a main-thread record's branch after the rule. `_timeline_entry` and both positional consumers call it in place of `_branch_tag`. — anchors: row1, row18, row21, row32, row50, row60
  - The rule replaces a tag only when it reads exactly `HEAD`. A `worktree-agent-*` record keeps its own.
  - The pre-branch run is still found from the raw index, before any `HEAD` entry is replaced.
  - The index sorts on the raw tag before `HEAD` entries are replaced in place, so tie order does not change.
  - `untimed_main_branch` goes through the rule too.
  - A `HEAD` record that the rule leaves alone keeps its tag.
- M3. `_conventional_worktree_main_checkout` and `_valid_cwd` move from `period_cost.py` to `cwd_scope.py`, beside the new directory test. — anchors: row28, row61, row69, row70, row71, row93, row96, row100, row101, row103, row104, row105, row106, row107, row108, row109
  - The test takes a turn's `cwd`, X's name and X's home. Two directories are under the same `.claude/worktrees/` when the first helper gives them the same main checkout.
  - It reads X's name only for a turn in a worktree, and only when the first helper gives the home no main checkout. The turn then counts when the home is at or under the turn's main checkout, and the turn is at or under `.claude/worktrees/<X>` there. The turn's own path names that main checkout.
- M4. The round rule moves, and rule-2 rows stay readable and untouched. — anchors: row6, row7, row24, row25, row31, row43, row54
  - `REVIEW_ROUND_RULE` becomes 3.
  - `review_rounds.COMPARABLE_ROUND_RULES`, a named set holding 2 and 3, sits beside it. Its comment says that an older rule stays in the set only while every round it gave a named branch appears with identical figures under the current rule.
  - `ledger_rounds` excludes a row whose rule is outside the set.
  - A plain `--record` re-records only a row whose rule is below every member of the set.
  - The `--force` count check also runs between two rules in the set.
- M5. The `TURNS ON NO BRANCH` sentence says that a session "also has turns this report could not place on a branch". Its condition does not change, and neither does `NO PRICED TURNS`. — anchors: row9, row16, row49
- M6. `_session_branch_context` takes the block's `AncestorCwdScope` as an optional argument, and a `HEAD` record that its `record_in_repo` test rejects keeps its tag. — anchors: root, row9, row37, row38, row39
  - `cost` and `cost-counts` pass the scope they already hold under `--this-repo`.
  - `compute_review_round_counts`, `_session_record_branches` and `_spawn_counts_by_agent_type` pass it through.
  - Every other command passes none.
- M7. The two round reports show a mixed pool. — anchors: row26, row46, row47, row54, row57, row74
  - `ledger_rounds.LedgerPr` carries its row's rule.
  - `review-cost-by-size` prints one diagnostics line that counts the reported PRs under an older comparable rule.
  - `routing-study` writes one `#` line per arm with the same count. After a look has closed, it counts over the arm's "comparable PRs", the ones the ratios read. Until then, it counts over the arm's eligible PRs. The line names the set it counted.
  - `_STUDY_REVISION` becomes 2.
- M8. `_CAPTURE_REVISION` stays 1, and the docs carry the remedy. — anchors: row44, row64
- M9. Before the block's reader drops the out-of-repository records of a session, it runs M1 over all of the session's records and keeps the result on the `AncestorCwdScope`, by transcript path. — anchors: row58, row62
  - `_session_branch_context` takes the transcript path beside M6's argument, and uses a kept result in place of its own M1 pass. A session with no kept result was read in full.
  - Only M1's result, each branch and its home, crosses over. The dropped records still add no turn, dollar, round or spawn.
  - The home of every branch must cross, not only that of a sole one. The second way needs it in a session with several branches, and the filter can drop the record that sets it.
- M10. `_session_branch_context` also holds, for each exact `cwd`, the timestamps and names of the main-thread records that carry a name other than `HEAD`. `scope._main_thread_branch` looks a `HEAD` record up there by the record's own `cwd` and timestamp. — anchors: root, row2, row78, row80, row81, row82, row83
  - It comes from the records the context is given, so nothing more has to cross from the block's reader.
  - The directory test and M6's limit apply to its answer as they do to the first way's.
  - Both positional consumers and every subagent record get it through M2, with no change of their own.

**Publication scope.** — anchors: row9, row22, row38, row53, row56, row59, row62, row68, row70, row71, row72, row77, row78, row79, row83, row85, row87, row93, row96, row100, row101, row103, row105, row106, row107, row108, row109, row110, row111

`docs/private-project-redaction.md` says that its pre-clearance covers the newly counted turns, the subagents matched to them by time, and the reworded warning. The engineer approved publishing all three for the turns the first way places (rows 53, 56, 59, 68 and 79). Those turns include another branch's work done under `HEAD` in the main checkout, in the branch's own worktree, or in another worktree inside the main checkout but outside `.claude/worktrees/`. The engineer accepted that after being told that it reaches the public block (row 77), on a question asked before later worktrees counted.

The engineer also approved publishing the turns that only the second way places, after being told that a detached look at someone else's code between two stretches of the branch counts with no warning (row 87).

The `HEAD` turns in a later worktree count because the engineer asked for them (row 93), and only in the folder named for the branch (row 103). The engineer confirmed counting everything done detached in that folder, work done before the branch was checked out there included, after being told that it is published in the block with no warning (row 108). In a session with several branches, such a turn also needs the branch on both sides of it (row 110).

The engineer keeps as a documented limit that detached work in another worktree placed below the branch's own directory counts with no warning (row 109). That question did not name the public block, so the plan publishes these turns on the approval in row 53 (row 111).

`/code-review` gives the change to `ciso-reviewer`.

The doc states these facts:
- Both calls parse the same sessions as before and count more of their records.
- Newly counted: a `HEAD` turn that the shared rule places on the PR's branch, in either of its two ways, and whose `cwd` is at or under one of this repository's listed worktrees, the main checkout included. It brings its dollars, tokens, models, turn and session counts, review rounds and spawns.
- Newly counted: a subagent record written while such a turn is the latest main-thread turn among the records the call keeps.
  - A background subagent started during a turn that is not counted can therefore be counted, even one that worked in another repository.
  - In a session read whole, the call keeps every main-thread turn, and no test covers a subagent's `cwd`. The `cwd` test covers main-thread `HEAD` turns only.
  - In a session filed above the repository, the call keeps only records whose `cwd` is in the repository, a subagent's included. A subagent record can therefore count even when the latest main-thread turn before it ran outside the repository.
- Not counted: a `HEAD` turn outside those worktrees, in another repository or in a parent directory.
- Under `.claude/worktrees/`, a `HEAD` turn counts only in one of the branch's own worktrees:
  - the one where the branch was first recorded, except in a subfolder beside the one it was first recorded in;
  - the folder `.claude/worktrees/<branch>`, when the branch was first recorded in the main checkout. Turns there count whenever in the session they ran, before the branch was checked out there included.
- Not counted: a `HEAD` turn in any other worktree under `.claude/worktrees/`. That includes two that can hold the branch:
  - a worktree the branch got after the main checkout, in a folder that is not named for it;
  - a second worktree of a branch first recorded in another worktree under `.claude/worktrees/`, or in a linked worktree outside the main checkout, whatever its folder is named.
- Not counted: a `HEAD` turn of a session whose main thread recorded a second branch, in this repository or another, unless the PR's branch is recorded just before and just after the turn in the turn's own directory.
  - "Just before" and "just after" mean the nearest records in that directory that name a branch.
  - The two can be any time apart. Work in other directories between them, another repository's included, does not stop the turn from counting.
- `main`, `master`, `develop` and a `worktree-agent-*` name are never the second branch. The doc names `main`, `master` and `develop` wherever it says "second branch" or "another branch".
- Counted with no warning: `HEAD` work on another branch whose name the session never recorded, or on `main`, `master` or `develop` even when it did, when that work passed the directory test in one of these places:
  - the main checkout;
  - the worktree where the branch was first recorded;
  - the folder `.claude/worktrees/<branch>`, when the branch was first recorded in the main checkout. That includes a detached look at another ref there, and work done while the folder held something else;
  - another worktree inside the main checkout but outside `.claude/worktrees/`.
- Counted with no warning: `HEAD` work in another worktree placed below the folder `.claude/worktrees/<branch>`, or below the directory where the branch was first recorded when that directory is itself under `.claude/worktrees/`.
- Counted with no warning: `HEAD` work on any other ref, a branch the session recorded elsewhere included, when it passed the directory test and sits between two stretches of the PR's branch in the same directory.
- The limits the doc already lists for a `cwd` test apply to these turns too. One can have worked on another repository by path, or in another repository checked out inside a listed worktree.
- The reworded warning still names no branch and no count.

## Critical files

Paths under `claude/.claude/scripts/` unless they start with another top-level directory.

**Production:**
- `transcript_analysis/scope.py`:
  - M1, M2, M10 and M6's argument;
  - M9 in `_iter_project_dir_sessions` and its caller `_iter_exact_name_sessions`;
  - the docstrings of `_SessionBranchContext`, `_session_branch_index`, `_timeline_entry` and `_iter_project_dir_sessions`.
- `transcript_analysis/cwd_scope.py`: M3's helpers, M1's result type, M9's field on `AncestorCwdScope`, which holds that result for each filtered session, and the module docstring. It still imports nothing from `scope.py`.
- `transcript_analysis/period_cost.py`: M3's callers.
- `transcript_analysis/review_rounds.py`:
  - `_session_record_branches` calls `scope._main_thread_branch`;
  - M4's constants and the comment above them;
  - M6's argument.
- `transcript_analysis/review_trace.py`: `_review_trace_session_events` calls `scope._main_thread_branch`.
- `transcript_analysis/subagent_mix.py`: M6's argument in `cmd_cost_counts` and `_spawn_counts_by_agent_type`.
- `transcript_analysis/ledger_rounds.py`: M4's membership test and M7's field. `EXCLUDED_RULE` becomes "review-round rule not comparable with the current one".
- `transcript_analysis/pr_cost.py`:
  - `_reproduces_older_rule_row` holds only for a rule below every comparable one;
  - M4's `--force` count check, whose refusal now ends "under a comparable round rule";
  - the comment above that check, which says a higher-rule shrink is unguarded.
- `transcript_analysis/review_cost_by_size.py`: M7's diagnostics line.
- `transcript_analysis/routing_study.py`: M7's `#` lines, `_STUDY_REVISION`, and its comment, which adds a change to which round rules the study keeps.
- `transcript_analysis/cost.py`: M5's sentence, the comment above it, and M6's argument.
- `claude-skills/skills/transcript-analysis/SKILL.md`: the `--branches` caveat says that the filter matches the branch a report attributes, not the raw tag alone, except in `commit-gate` and `rearm-backtest`, which select whole sessions by the raw tag. It points at `docs/transcript-analysis.md`. Run `skill-management:skill-review` before the commit.
- `code-file-size-exceptions.toml` (repository root): the exact ceiling of every listed file whose length changes. Take the values the size check prints.

**Tests:**
- `tests/test_transcript_scope_head_attribution.py` (new), through `scope._attributed_branch`. Unless a case is about a missing one, every record carries an absolute `cwd`. Each table case asserts the branch of every record, not only the `HEAD` turn's.
  - Which branches count:
    - every row of the first Approach table, in each order it names, with the rows that name `main` parametrized over `main`, `master` and `develop`, spelled out in the test;
    - the orders `HEAD`, `main`, X and `main`, `HEAD`, `main`, X, where every `main` turn still goes to X. These fail when the pre-branch run is found after `HEAD` entries are replaced;
    - a second branch recorded only before X, only after the last `HEAD` turn, only on a record with no timestamp, and only on a record with no `cwd`, each giving no branch;
    - a sidechain record's own branch, which never counts as a second one.
  - The same branch on both sides, each case in a session that recorded two branches:
    - two worktrees, `.claude/worktrees/feature/a` and `.claude/worktrees/feature/b`, each with a rebase of its own branch. Each `HEAD` stretch holds at least two consecutive `HEAD` turns, and every one goes to its own branch;
    - Y recorded before the stretch's directory was entered, after it was left, and in another repository, each still counting the stretch toward X;
    - Y recorded in another directory between the X record and the `HEAD` turn, which changes nothing;
    - a `HEAD` turn that keeps X when Y is recorded afterwards, beside the existing case where a turn with no X after it loses X;
    - the same records in a different file order, giving the same branches;
    - another X record at the turn's own timestamp, at the earlier X's and at the later X's, where the turn still goes to X each time;
    - no branch when only one thing differs from a counted stretch, with each of these run on the earlier side and again on the later side:
      - Y, `main`, `master`, `develop` or a `worktree-agent-*` name nearest on that side, with X beyond it;
      - X on that side only at the turn's own timestamp;
      - Y at the timestamp of the nearest X on that side. A lookup that ignores ties must take X here, so in both name order and file order Y comes before X on the earlier side and after X on the later side;
    - no branch when only one other thing differs from a counted stretch:
      - no named record before it, or none after it;
      - `main` nearest on both sides;
      - X on one side recorded in a subfolder of the turn's directory, or in its parent;
      - X on one side carried only by a subagent record, a record with no timestamp, or a record with no `cwd`;
      - a `HEAD` turn with no timestamp;
      - Y at the turn's own timestamp;
      - X first recorded in the main checkout or in another repository, with the stretch and both its X records in a worktree whose folder is not named for X;
    - a leading `main` turn still goes to the first branch entered;
    - a subagent turn during the stretch moves with it;
    - a stretch that `record_in_repo` rejects keeps its tag.
  - Which directories count:
    - every cell of the second Approach table, a worktree nested under `.claude/worktrees/` inside X's own included;
    - X first recorded in one repository and later in another, with a `HEAD` turn in each, where only the first one counts;
    - X first recorded in `<repo>/sub` and later in `<repo>`, where a `HEAD` turn in `<repo>` stays out;
    - a first X record with no `cwd` and a second with one, where the second sets X's home;
    - `main` in `<repo>`, then X and `HEAD` in a linked worktree outside `.claude/worktrees/`. The `HEAD` turn goes to X, and the `main` turn still moves to X. This fails when the branch the pre-branch step gives a record decides X's home;
    - X recorded first by a sidechain record in another directory, which does not set X's home;
    - a sibling directory that shares a name prefix with the repository, a relative `cwd` and a missing one, each outside;
    - X never recorded with an absolute `cwd`, giving no branch.
  - The folder named for X, in sessions where X is first recorded in the main checkout. The path cases are in `tests/test_transcript_cwd_scope.py`:
    - a `HEAD` turn in that folder goes to X when the session never records X there, and when the turn comes before the session's first record of X;
    - in a session that also recorded Y in its own worktree, a `HEAD` turn between two records of X in X's folder goes to X;
    - a `HEAD` turn between two records of X in the folder named for Y stays on no branch, as when the session visits that worktree twice with X's tag carried in. Run it with X as the only branch and again with Y recorded too. Both runs fail when a record of X in a worktree makes that worktree X's. The second also fails when the folder is matched against any recorded branch;
    - a `HEAD` turn in the main checkout outside `<repo>/sub` stays on no branch when X was first recorded in `<repo>/sub`, beside a counted one in X's folder (row 69).
  - What else moves:
    - a `HEAD` record with no timestamp goes to X;
    - entries that share a timestamp resolve in the same order as before, with an X whose name sorts after the other tied name;
    - a subagent turn during a placed stretch moves with it, whatever its own `cwd` and tag;
    - a subagent turn during an unplaced stretch stays out.
  - The block's argument:
    - a `HEAD` record that `record_in_repo` rejects keeps its tag, and a subagent turn during that stretch stays out;
    - a subagent turn written after a counted `HEAD` turn is counted, even when the subagent was started during a rejected one (row 59).
- `tests/test_transcript_scope_ancestor_sessions.py`, for M9:
  - a session whose second branch was recorded only outside the repository leaves its in-repository `HEAD` turns on no branch;
  - one corpus read through the filter and in full gives each in-repository `HEAD` turn the same branch:
    - it includes a session whose X was first recorded outside the repository and then inside it;
    - it includes a session whose second branch was recorded only outside the repository, with a `HEAD` turn between two X records in one worktree, which goes to X;
    - it includes a session with two branches whose X was first recorded outside the repository, with a `HEAD` turn between two later X records in one worktree, which stays on no branch. This fails when M9 keeps only a sole branch's home;
    - the last two sessions carry timestamps;
    - the full side builds its context without the filtered read's scope object, or it would compare the kept result with itself;
  - a line that is not an object does not stop the read.
- `tests/test_transcript_cost.py`: the full report's `Pre-branch default-branch records credited` line leaves out a placed `HEAD` turn.
- `tests/test_transcript_cwd_scope.py`: the moved `TestConventionalWorktreeMainCheckout` cases, and M3's directory test. For the folder named for the branch:
  - a turn counts in the folder itself and in a subfolder of it, for a branch name with a `/` and one without, with the home at the main checkout root and in a subdirectory of it;
  - a turn does not count when only one thing differs from a counted case:
    - its folder shares only part of the branch's name. For a branch `feature/a`, these are `feature`, `a`, `feature/b` and `feature/a-2`;
    - the branch's name appears one level down, as in `.claude/worktrees/other/<branch>`;
    - it ran in a folder named for the branch that belongs to a worktree of its own, as in `.claude/worktrees/other/.claude/worktrees/<branch>`;
    - the home is in another repository, in a linked worktree outside the main checkout, or in another worktree under the same `.claude/worktrees/`;
  - a turn in another worktree placed below the branch's folder, or below the directory under `.claude/worktrees/` where the branch was first recorded, counts. This pins the limit in row 109.
- `tests/test_transcript_period_cost.py`:
  - remove the moved cases;
  - add a `HEAD` turn in the main checkout, then X in a worktree, that lands in X's PR group;
  - add a parent-directory `HEAD` turn that does not.
- `tests/test_transcript_analysis_branch_attribution.py`:
  - add to the cross-command agreement corpus a `HEAD` turn that carries a review skill call and one that carries a spawn, both expected under the branch, so `review-trace` and the count commands observe them;
  - add one parent-directory `HEAD` turn, expected outside it;
  - leave the existing `HEAD` tests as they are, because they carry no `cwd`;
  - keep the corpus to one branch. The second way reaches every command through the same function as the first, and the structure test below pins that;
  - keep the file under 1,000 lines.
- `tests/test_transcript_analysis_branch_attribution_structure.py`: no scanned file outside `scope.py` calls `_branch_tag`, and the two positional consumers are the only outside callers of `_main_thread_branch`. The assertion at 222-226 that each positional consumer calls `_branch_tag` changes to match.
- `tests/test_transcript_analysis_pr_cost_block_corpus.py`, through both wrapper calls. Leave the existing cases as they are.
  - Deny case for M6, over a session filed under a listed worktree and so read in full. The shared rule alone would count this shape:
    - the session's only branch has the wrapper's branch name and is first recorded in another repository, on a record with no usage;
    - a `HEAD` turn there has priced usage, a review call and a spawn;
    - the spawned subagent's transcript has priced turns whose `cwd` is inside this repository;
    - the calls count none of its dollars, turns, rounds or spawns.
  - Allow control: the same records with every `cwd` moved into one worktree of this repository, where the calls count all of it. Each of the four figures must therefore be above zero.
  - Deny case for a second branch in a session read in full: the PR's branch is recorded here, and another branch is recorded only in another repository. The in-repository `HEAD` turn adds to none of the four figures. This fails when M1 reads only the records that `record_in_repo` accepts.
  - Deny case for M9: a session filed above the repository that recorded the PR's branch here and another branch in another repository. Its in-repository `HEAD` turn adds to none of the four figures. The control is the same session without the other branch, where that turn adds to all four.
  - The second way, once in a session read in full and once in a session filed above the repository. Each also recorded another branch in another repository:
    - a `HEAD` turn between two records of the PR's branch in one worktree of this repository adds to all four figures;
    - in the session read in full only, the same three records moved into the other repository add nothing for the `HEAD` turn. This pins M6 for the second way. In a session filed above the repository, the reader drops all three before any rule runs, so the case would pass without M6.
  - A later worktree, once in a session read in full and once in a session filed above the repository. The PR's branch is first recorded in the main checkout:
    - a `HEAD` turn in `.claude/worktrees/<the PR's branch>` adds to all four figures;
    - the same turn in the current worktree, whose folder has another name, adds to none of them, which pins rows 70 and 103 for the public block.
- `tests/test_transcript_cost_ancestor_sessions.py`:
  - `test_turns_tagged_head_before_the_worktree_was_entered_join_no_branch` becomes a test that they count, at $4.00 with no marker;
  - add the production shape: `HEAD` turns at the main checkout root and in a subdirectory of it outside `.claude/worktrees/`, then a turn on the branch in its worktree, all counted;
  - leave the other-branch and never-entered cases as they are.
- `tests/test_transcript_cost_summary_branch_warning.py`:
  - add two rebase-shaped sessions whose `HEAD` turn is priced with no warning, one with a single branch and one that also recorded a second branch;
  - add a `HEAD` turn, priced with no warning, in the folder named for a branch first recorded in the main checkout;
  - add three `HEAD` turns that still warn: one in a parent directory, one in another worktree under `.claude/worktrees/`, and one in a session that recorded two branches and never returned to the first;
  - update the module docstring.
- `tests/_cost_report_helpers.py`: M5's sentence.
- `tests/test_transcript_cost_counts.py`: a review round and a spawn recorded on `HEAD` count toward the branch. Keep the file under 1,000 lines.
- `tests/test_transcript_review_rounds.py`:
  - add a corpus shape that holds a named round, a `HEAD`-opened round and another named round. All its records carry an absolute `cwd` in one checkout, and both named rounds are on one branch, so rules 2 and 3 differ on it;
  - add a second shape with the same three rounds, followed by a round on another branch in another worktree, so that only the second way moves the `HEAD`-opened round;
  - record both under rule 2 by running them on the merge base, and under a new rule-3 set;
  - write by hand, not from a recorded projection, that each `HEAD`-opened round reads `HEAD` under rule 2 and the named branch under rule 3;
  - leave every existing rule-1 and rule-2 projection as it is;
  - assert that `COMPARABLE_ROUND_RULES` holds the current rule, and that every named-branch round of every member rule appears with identical figures under the current rule.
- `tests/test_transcript_ledger_rounds.py`:
  - the older-rule case uses a rule below every comparable one;
  - add a kept row under the comparable older rule, and assert the rule it carries.
- `tests/test_transcript_review_cost_by_size.py`:
  - the older-rule case uses a rule below every comparable one;
  - the positional `LedgerPr` at 796 gains M7's field;
  - M7's line counts reported PRs under the older rule, over a ledger that reports different numbers of older-rule and current-rule PRs and also holds an excluded rule-2 PR, which the line does not count;
  - keep the file under 1,000 lines.
- `tests/_routing_study_helpers.py` and `tests/test_transcript_routing_study.py`:
  - the study revision and the pinned exclusion label;
  - the `other-revision` case at 754 uses revision 1, which pins the refusal of a run file made before this change;
  - M7's lines with a different non-zero count per arm. A rule-2 row from a `--pool` file is counted. Three rule-2 PRs are not: an ineligible one, one merged after the look's close, and one in a size bucket below the per-arm floor;
  - M7's lines while no look has closed, counting eligible PRs.
- `tests/test_transcript_routing_study_command.py`: `test_a_file_in_another_format` (477) uses revision 1, because revision 2 becomes the current format.
- `tests/_pr_cost_helpers.py`: remove `_older_rule_row_of` and `_seed_an_older_rule_row`, which move to the file below. The new shared setup does not fit here, because the file was at 999 lines before this change.
- `tests/_ancestor_session_helpers.py` (row 112): the turn builder that two scope test files share.
- `tests/_pr_cost_round_rule_helpers.py` (new, row 91):
  - the two moved helpers, where `_older_rule_row_of` seeds a rule below every comparable one;
  - the shared steps that record a row and then replace or restamp it;
  - the stored rule numbers and the pinned refusal text, spelled out.
- `tests/test_transcript_pr_cost.py`:
  - `_prior_row_below_the_rule` and the gate-denied case seed a rule below every comparable one, so the existing re-record tests keep their meaning;
  - `test_a_cell_at_the_old_rule_holds_once_the_rule_moves_up_by_one` moves the comparable set with the rule;
  - the exception's false cases gain a comparable older rule;
  - a reproducible rule-2 row leaves the ledger byte-identical under a plain `--record`;
  - a row below every comparable rule, whose branch gains a placed `HEAD` turn, is skipped by a plain `--record`;
  - `--force` from rule 2 is refused with fewer rounds and allowed with at least as many;
  - a rule-3 row that counts a `HEAD`-opened round, then a later record on a second branch: `--force` is refused for fewer rounds;
  - the same shape with a record of the first branch between the `HEAD` turn and the second branch: `--force` appends the row with the same rounds and turns;
  - the first shape again where the `HEAD` turns opened no round and hold no round dispatch: `--force` appends the row with fewer dollars, tokens and turns;
  - the pinned refusal text.
- `tests/test_transcript_pr_cost_capture_scope.py`: the pinned refusal text.
- `tests/test_transcript_routing_guard_capture.py`: a round opened on `HEAD` is captured under its branch.
- `tests/test_transcript_package_module_prefixes.py`: add the new test file to `TEST_FILES`.

**Docs:**
- `docs/transcript-analysis.md`:
  - Add a "Detached-`HEAD` attribution" block beside "Pre-branch default-branch attribution". It covers:
    - the two ways a turn gets a branch;
    - the directory test that applies to both;
    - which worktrees are a branch's own:
      - the one where the branch was first recorded;
      - when the branch was first recorded in the main checkout, the folder `.claude/worktrees/<branch>` in that checkout, for the whole session;
    - the three causes that let commands still differ on a turn;
    - a pointer to the consumer list under "Pre-branch default-branch attribution", which it does not repeat;
    - that no report line marks a placed `HEAD` turn.
  - Its limits:
    - A session whose main thread recorded several branches, one recorded in another repository included, keeps a `HEAD` turn on no branch unless one branch is recorded just before and just after it in its own directory.
    - A default branch other than `main`, `master` and `develop` counts as one of those branches.
    - In such a session, a `HEAD` stretch that follows a record of the branch in its own directory, with no named record there after it yet, counts only once that branch is the next one recorded there.
    - In such a session, a `HEAD` turn with no timestamp never counts. Nor does one in a directory where the branch was not recorded before it, such as a subfolder of the branch's worktree.
    - `HEAD` work between two stretches of a branch in one directory goes to that branch with no warning, where the directory test passes. That includes a detached checkout of someone else's ref there, and work for a branch the session recorded elsewhere. The two stretches can be any time apart, and work in other directories between them does not change this.
    - The rule sees only recorded branch names. Another branch's work done under `HEAD` in the main checkout, or in X's own worktree, goes to X where the directory test passes, when the session never recorded that branch. No warning prints.
    - A second branch recorded later takes earlier `HEAD` turns back, except those with the first branch on both sides in the turn's own directory, so a figure can fall between two runs. `pr-cost --force` refuses the new capture only when it holds fewer rounds or agents. It appends one that is lower only in dollars, tokens or turns.
    - In a session with one recorded branch, every `HEAD` turn that passes the directory test goes to it. That includes a detached checkout of someone else's work there, and `HEAD` work after the branch is left, unlike a later default-branch stretch.
    - A `HEAD` turn in another worktree under `.claude/worktrees/`, such as the detached one `/review-pr` adds, stays on no branch.
    - When the branch was first recorded in the main checkout, `HEAD` work in the folder named for it, `.claude/worktrees/<branch>`, goes to it with no warning whatever that work was for, in the PR cost block too. That includes turns made before the branch was checked out there, a detached look at another ref, and work done while the folder held something else. In a session with several branches, the turn also needs the branch on both sides of it.
    - Only a `.claude/worktrees/` in its path marks a directory as a worktree. A worktree elsewhere inside the main checkout counts as the main checkout.
    - A `HEAD` turn also stays on no branch in these cases:
      - The branch was first recorded in a subdirectory of the main checkout, and the turn ran in the main checkout outside that subdirectory.
      - The branch was first recorded in a linked worktree outside `.claude/worktrees/`, and the turn ran in the main checkout outside that worktree.
      - The branch was first recorded in the main checkout, and the turn ran in a worktree the branch got later whose folder is not named for it.
      - The branch was first recorded in one worktree under `.claude/worktrees/`, or in a linked worktree outside the main checkout, and the turn ran in another worktree under `.claude/worktrees/`, even with the branch checked out there and the folder named for it.
      - The turn ran in a subfolder of the branch's worktree beside the one where the branch was first recorded.
    - Another repository or worktree nested inside a directory that counts is counted with it, with no warning. One cause is a directory under `.claude/worktrees/` that only holds worktrees. A worktree under a nested `.claude/worktrees/` is not counted.
    - A turn with no absolute `cwd` stays on no branch, and so does one whose path is spelled through a different symlink.
    - A session that is only `HEAD` names no branch.
    - `user-input` and `judgment-pair` under `--branches X` also print the placed `HEAD` turns' prompts and reviews.
  - Correct "Skipped entries", the detached-checkout limit and the no-timestamp limit in the attribution blocks. The last no longer covers a `HEAD` record.
  - In "A session started in a directory above the repo", say that the rule can place `HEAD` turns that ran inside a worktree, and point at the new block for when it does. Say that turns outside every worktree are still dropped with no mark.
  - Under `--summary`, restate when `TURNS ON NO BRANCH` prints.
  - Under `review-cost-by-size`:
    - restate the rule exclusion and its sample line, and add M7's line to the sample;
    - add to "Known limits" that a rule-2 row can read low on rounds and total dollars per PR, and either way on mean dollars per round;
    - add there that a missing earlier round shifts the later rounds' positions in the within-PR trend;
    - point the two `cost-counts` attribution bullets at the new block.
  - Under `routing-study`:
    - name M7's lines and which PRs they count;
    - say that a rule-2 row can read low on rounds and cost, and that one whose only code-review rounds opened on `HEAD` drops out as "no code-review round before merge".
  - Under `period-cost`:
    - in "Branch attribution and its limit", name the new block;
    - in "How a PR's row differs from its PR-body block", add the block's listed-worktree limit, and that the block matches a subagent record against in-repository main-thread turns only;
    - where that section sends a `HEAD` turn to the Other row, say that it is one the rule leaves alone.
  - In `routing-guard`'s "Known gaps":
    - say that a capture file last modified before the pull was built without the `HEAD` rounds, so its loops can be grouped differently and its key states can differ;
    - say that its figures are not a lower bound and that no field marks it;
    - point at the delete-and-re-capture steps and their `cleanupPeriodDays` condition.
- `docs/pr-cost.md`:
  - The re-record exception applies to a cell below every comparable rule. Change all four sites, which read "below the current round `rule`" (350), "below the round rule" (355 and 357) and "below the rule" (361).
  - The paragraph at 357 adds one more cause of a lasting skip: the branch gained `HEAD` turns, so the row's totals no longer reproduce. Its remedy is `--force --pr N` with the flags that reproduce the row's original scope, as the contract's first paragraph gives them, within the `cleanupPeriodDays` caveat. No count check runs for such a row, so a narrower run replaces it without a notice.
  - "`rule` and `rate_stamp`", the `--force` guard, the refusal list and the paragraph on adding counts across pooled rows use "comparable rule" where they require one `rule` value. The last names the values 2 and 3, because an export reader does not have the code's set.
  - The guard's shorter-list cause needs two edits:
    - At 398, add a second cause of a shorter list, a later record on another branch, which takes back a `HEAD` round unless the row's branch is recorded on both sides of it in the round's own directory. The line now names only a session transcript that is gone.
    - At 425, make the refusal's next step name that cause and say to keep the row.
  - The two statements that a higher-rule shrink is unguarded now cover only a rule that is not comparable.
  - The two statements that rounds follow only the pre-branch block now name the `HEAD` rule too.
  - In "Pre-branch and subagent attribution", add this cutover:
    - A cell stamped 3 marks a row captured under the new rule, and a row with no cell carries no mark.
    - A row stamped 2 can only read low on the columns that add up, such as dollars, tokens, turns and rounds.
    - `mean_context_at_turn` and `opus_dollar_share_pct` are ratios and can move either way.
    - "Comparing dollars across the cutover" and its pooled-total label apply to this cutover too, with the cell's `rule` as the marker.
    - `review-cost-by-size` and `routing-study` still read rows stamped 2 and 3 together, and a row stamped 2 reads low there, never high, on rounds and total dollars.
- `docs/private-project-redaction.md`:
  - restate the `TURNS ON NO BRANCH` bullet;
  - state the **Publication scope** facts above;
  - correct the sentence that sessions filed under a worktree are read whole "with no `cwd` test", which now holds for everything except a main-thread `HEAD` turn;
  - extend the pre-clearance to the newly counted turns, the subagents matched to them by time and the reworded warning.
- `docs/design-decisions/review-orchestrator-routing-gate.md`: append one dated note, with the existing text left as it is.
  - The study now reads rule-2 and rule-3 rows together. A rule-2 row can lack rounds opened on `HEAD` as well as their cost, and one with no other code-review round leaves the study.
  - When such rows fall mostly in the off arm, both ratios move toward worse, and mostly in the on arm, toward better. The run file counts the rule-2 rows per arm. Once a look has closed, it counts them over the comparable PRs, the ones the ratios read, and until then over the eligible PRs.
  - The cost guard's older captures were built without the same rounds, and its revision did not move.
- `docs/transcript-analysis-architecture.md`: the changed parts of the `scope.py`, `cwd_scope.py` and `review_rounds.py` sections, including that the block's reader keeps every branch of a filtered session with its home, and the new test file in its "Tests" section.
- `CHANGELOG.md`: a new entry under Unreleased, "Changed", with the existing entries left as they are.
  - The entry names both ways a `HEAD` turn gets a branch.
  - It says which worktrees count as the branch's: the one where the branch was first recorded, or, when that was the main checkout, only the folder `.claude/worktrees/<branch>`. A later worktree in any other folder stays uncounted, with the warning.
  - It says that `cost --summary`'s `TURNS ON NO BRANCH` line is reworded, and that only a `HEAD` turn the new rule leaves on no branch now triggers it. A `HEAD` turn placed on another branch does not.
  - Branch figures can rise in every `--branches` report except `commit-gate` and `rearm-backtest`, and in `pr-cost`, `period-cost`, `workstream-cost`, `review-round-cost --pooled` and the `handoff-signal-response` benchmark. One can fall again when its session later records a second branch.
  - An open PR's block changes at its next sync. Recorded `pr-cost` rows keep their figures.
  - For a user who enabled the PR cost block, the block now publishes more turns than before. The entry points at `docs/private-project-redaction.md` § "This repository, one account" for what it covers.
  - **Migration:** a `pr-cost` row under round rule 1 whose branch gains `HEAD` turns no longer reproduces, so a plain `--record` skips it and it stays out of the round reports.
    - To restore it after the pull, run `pr-cost --record --force --pr N` with the flags that reproduce its original scope, on the machine that captured it.
    - Those flags are not always the original run's. A row with an empty `capture_scope`, recorded by a run with no scope flags, needs `--projects '*'`, because such a run now reads only this repository. The entry points at `docs/pr-cost.md`, "The re-record contract", which gives them.
    - Do so only while every session of that PR is inside `cleanupPeriodDays`, because the command recomputes the row from the transcripts that survive.
  - **Migration:** a checkout without this change leaves rule-3 rows out of `review-cost-by-size` and `routing-study`. Pull every machine before a pooled `routing-study` run, because run files from the two sides refuse each other.
  - **Migration:** an older `routing-guard` capture was built without the `HEAD` rounds, with a pointer to "Known gaps".

**Reuse:** `scope._branch_tag`, `scope._branch_never_joins_a_pr`, `scope._DETACHED_HEAD_BRANCH`, `cwd_scope.AncestorCwdScope`, and the two helpers M3 moves. In tests, `_priced`, `_attr_ts`, `with_cwd`, `ancestor_scope_for`, `_cell_of`, `spy_on_parsed_reads` and the `_cost_report_helpers` markers.

**Dispatch split:** one `code-writer` dispatch, because the shared rule, its callers, the tests and the docs all restate one rule. The second way is one further dispatch on top of the first: M10, the wider M1 and M9 results, and their tests and docs. Later worktrees (row 93) are a third dispatch, on top of the code for both ways, which is written and staged. Each verifies with the first two commands under Verification.

The third dispatch changes this in the staged files:
- `cwd_scope.head_turn_ran_in_branch_checkout` also takes the branch's name, and gains the one arm M3 describes for a turn in a worktree when the home is in the main checkout.
- `scope._main_thread_branch` passes the branch it found, and still places nothing when that branch has no home.
- `cwd_scope.BranchHomes`, `scope._session_branch_homes`, the reader's `keep_branch_homes`, `_session_branch_context`, `_branch_on_both_sides`, the positional consumers and the commands stay as they are.
- In the four test files whose bullets above name a folder named for the branch or a later worktree, add those cases. The staged `HEAD` cases keep their expected results, because no staged case ran in a folder named for a branch that was first recorded in the main checkout. The direct calls in `tests/test_transcript_cwd_scope.py` gain the branch's name.
- The docs and the changelog entry take every fact under **Docs** that the staged text lacks or contradicts. In `docs/private-project-redaction.md`, that covers the **Publication scope** facts on later worktrees, on another worktree below the branch's own, and on which main-thread turns the subagent match reads. In `docs/transcript-analysis.md`, it covers the directory test, which worktrees are a branch's own, and the limits. In `CHANGELOG.md`, it covers which worktrees count and the changed warning.

Projected diff: about 2,200 lines.

## Verification

1. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`
2. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`
3. The existing cases in `tests/test_transcript_analysis_pr_cost_block_corpus.py` pass unedited, which shows that neither call parses a different set of sessions. They show nothing about which records count. The new deny cases and their allow control in that file show that.
4. In `git diff origin/main -- claude/.claude/scripts/tests/test_transcript_review_rounds.py`, every existing rule-1 and rule-2 golden projection is unchanged, and rule 2 gains only the two new `HEAD` shapes.
5. For each of the four shapes below, pick one local branch that fits. From `main` and from this branch, run `transcript-analysis.py cost --this-repo --branches <branch>`, once as the full report and once with `--summary`.
   - Shapes 1 and 2, one for each of row 2's two shapes. The branch has an ended session that meets all of these:
     - it has that shape;
     - it holds priced `HEAD` turns in the worktree where the branch was first recorded, or in the main checkout;
     - it recorded no other branch, the set-aside names left out.
   - Shape 3, the second way. Only the second way can raise this branch's count, because the first way places nothing in a session with two branches. The branch meets both of these:
     - it has priced `HEAD` turns between two of its stretches in the worktree where it was first recorded;
     - every session that recorded it has ended and recorded at least two branches, the set-aside names left out.
   - Shape 4, the folder named for the branch. Only that folder can raise this branch's count. The branch meets all of these:
     - it was first recorded in the main checkout, in every session that recorded it;
     - its sessions hold priced `HEAD` turns, all of them in `.claude/worktrees/<branch>`;
     - every session that recorded it has ended and recorded no other branch, the set-aside names left out, so the first way places those turns.

   This compares totals only, and the unit tests show where each turn goes. Expect all of these for each shape:
   - the priced-turn count in the summary is higher than on `main`, and an equal count fails the step;
   - the `HEAD` count in the full report's exclusions table falls by at least that rise. The fall alone shows nothing, because other branches' sessions lower that count too;
   - the summary prints `TURNS ON NO BRANCH` only while that `HEAD` count is above zero.

   Record a shape as not run when no local branch fits it.
6. Measure how many `HEAD` turns the rule still leaves out (rows 67, 71 and 72). From `main` and from this branch, run the full report `transcript-analysis.py cost --this-repo --branches <name>`, with a name no branch has, and read the exclusions table's `HEAD` row.
   - The row on `main` counts every turn attributed to `HEAD`. The row on this branch counts only the turns the rule did not place.
   - The count must be lower on this branch. No share passes or fails beyond that.
   - Give the engineer both counts before merge. A large remainder means that many PR blocks still print the warning.
   - The counts do not show how many placed turns belong to another branch.
   - Read the sessions behind the remainder, and find why the rule leaves each turn alone. These reasons are by design:
     - The session recorded no branch, once the set-aside names are left out.
     - The branch the turn would go to has no home, or the turn fails the directory test against it or M6's limit (rows 20, 69, 70, 77, 100, 101 and 103).
     - The session recorded several branches, and the turn has no timestamp.
     - The session recorded several branches, and one branch is not recorded on both sides of the turn in its own directory, by the rules for the second way under Approach.
     - The turn is a subagent's, matched to a turn left out for one of these reasons.
   - Investigate before merge any turn that none of these reasons explains, because the rule should have placed it.
7. The cross-command agreement class in `tests/test_transcript_analysis_branch_attribution.py` passes over the new `HEAD` shapes, which shows that the commands it covers agree on a session read in full. It does not show that the shared answer is right.
8. Run `review-cost-by-size` from `main` and from this branch, on a ledger that holds at least one reported row stamped 2. Both report the same number of PRs and the same rule-exclusion count, which shows that no such row dropped out. Record the step as not run when the ledger has no such row, because it then shows nothing.

Keep the figures from steps 5, 6 and 8 out of commits, the PR body and this plan. Those steps read local transcripts and the local ledger.

## Out of scope

- **Reading sessions filed above the repository in `pr-cost` and the other reports.** Only the block's two commands read them (row 29), so a `pr-cost` row can still be lower than its PR's block. Adding them changes what a row's `repo` capture scope means. The engineer chose the shared rule alone for now (row 32).
- **Turns taken outside the repository.** They stay out by the engineer's answer (row 20). The block prints no mark for them in a session filed above the repository.
- **Other `HEAD` turns of a session whose main thread recorded several branches.** Without one branch on both sides in the turn's own directory, they stay uncounted by the engineer's answer (rows 58 and 78), with the warning still shown.
- **`HEAD` turns in another worktree under `.claude/worktrees/`.** They stay on no branch by the engineer's answer (row 70), with the warning still shown, except in a worktree placed below a directory that counts (row 109). The detached worktrees a session creates for an experiment are one case, and the question in row 78 left them out. Two worktrees that can hold the branch stay out too:
  - a later worktree of a branch first recorded in the main checkout, when its folder is not named for the branch, by the engineer's answer (row 103);
  - a second worktree of a branch first recorded in another worktree under `.claude/worktrees/`, by the engineer's answer (row 100), or in a linked worktree outside the main checkout (row 101). A folder named for the branch does not change this (row 106).
- **`HEAD` turns the session does not show to be in the repository.** The branch was first recorded in a subdirectory of the main checkout, or in a linked worktree outside `.claude/worktrees/`, and these turns ran in the main checkout outside that directory. They stay on no branch by the engineer's answer (row 69), and the warning covers them under its existing condition.
- **A report line that counts the placed `HEAD` turns.** The full report's exclusions table already shows the `HEAD` turns left out, and the subagent step also moves turns with no line of its own. The ask is for the turns to count, so a new line would be a separate output to add and maintain.
- **Re-recording existing `pr-cost` rows.** They keep the figures they were captured with, by the engineer's answer (row 31).
- **A session that is only ever tagged `HEAD`.** It names no branch to credit. `NO PRICED TURNS` still covers a block with nothing priced.
- **Refreshing the cost block on any existing PR.** That needs the engineer's go-ahead.
- **The docs' assumption that a session started above the repository is refiled under a worktree while inside it.** Local transcripts read this session were still filed above the repository after ending inside a worktree. Either filing is already covered by the pre-clearance, and correcting the statement needs a live check.
- **Commands that match the literal tag on purpose**, such as `commit-gate`, `rearm-backtest` and `turn-shape`.
