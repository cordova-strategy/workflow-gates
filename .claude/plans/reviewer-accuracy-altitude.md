# Reviewer accuracy angles: true-but-incomplete doc sentences are not false

## Context

Goal: stop `comment-discipline-reviewer`'s False-claim angle and `staff-product-engineer`'s Copy accuracy item from flagging a doc sentence that is true as worded but leaves out how the code works, and from proposing fixes that add how-it-works facts to a feature doc.

Ask: `/plan-it 1683` — the ticket is GitHub issue #1683, "Reviewer accuracy angles turn true-but-incomplete doc sentences into how-it-works additions".

Why now: in one cumulative review round, both agents raised accuracy findings on the `skill-reinjection` Counts block in `docs/transcript-analysis.md`. The engineer rejected all three as wrong altitude. None of them found a false statement. The issue traces two causes:

- In `claude/.claude/agents/comment-discipline-reviewer.md`, the False definition at `:204-205` doesn't say that leaving cases out is not false. The carve-out list at `:220-225` keeps a doc's how-it-works prose in the angle through two exits meant for comments, plus a feature-doc exit with no test.
- In `claude/.claude/agents/staff-product-engineer.md`, Copy accuracy at `:54` sets no limit on what a fix may add. Its Shared ownership list at `:90-98` doesn't say which reviewer judges a durable doc's content.

Intended outcome: the issue's five proposed edits land in the two agent bodies, or a reviewed equivalent does. Both files pass `/agent-review`. The issue's four acceptance fixtures each hold across repeated runs.

## Approach

Fix both causes where they arise, in the two agent bodies, with the issue's proposed text, reworded where the item map says. Measure the result on the issue's four fixtures, #1399's cells, two synthetic cells and the trim diff that drew Findings B and C. Every miss except M3's trigger goes to the engineer.

- The False predicate gains the issue's two sentences (M1). "In part" means some of what the claim asserts is unsupported. A claim true as worded is not false for leaving cases out, which a hedge already concedes.
- The angle's exits change (M2):
  - The two cross-file exits apply only to comments and docstrings.
  - The doc exit gets the issue's test.
  - A figure-printing command's handling of malformed input counts as how the code works, except where the output reports it.

  That lets the angle's existing fix bound and cross-angle check keep how-it-works facts out of a doc's fix.
- `staff-product-engineer`'s Copy accuracy gains issue item 4, limited (M4). In a feature doc, a sentence true as worded is inaccurate only when it leaves out what the code does for its user, not when it leaves out what the code does with input of a shape it does not expect. A fix adds no fact about how the code works.
- Its Shared ownership list gains issue item 5, reworded (M5). `comment-discipline-reviewer` owns whether a feature doc says how the code works. `staff-product-engineer` owns whether what it says is accurate.
- Issue item 2 lands only if needed (M3). It is needed when, after M1 and M2, fixture 1's "Most other `scan gaps:` counts…" sentence still draws Finding A's failure often enough to miss its bar. Finding A's failure is a `False or unsourced claim` finding whose fix names the no-`uuid` or undated cases. The engineer confirmed that reading and narrowed it to this sentence (rows 39, 40).
- One loss is accepted (rows 33, 53). A feature-doc sentence that is true as worded and leaves out how the code works goes unflagged, whether a diff adds it or a cut leaves it. That holds even when what it leaves out changes a printed figure.

### How the issue's items map

Each item is GH-1683's "Proposed change" item, read from the issue (row 5). Row 3 lets this plan reword the issue's draft, and each change below says why.

- Item 1, the False definition at `comment-discipline-reviewer.md:204-205` → M1, with all three of its clauses.
- Item 2, the hedge sentence for `:212` → M3, only if needed (rows 1, 39, 40).
- Item 3, the exits at `:220-225` → M2, with one change. "What it does for its user" becomes "what the documented code does for its user", because "it" could be read as the doc. Its doc test moves #1399's "Only `install.sh` calls `fetch.sh`" cell out of the False angle. Cell A takes over that cell's guard of the `Grep` rule (rows 31, 38).
- Item 4, Copy accuracy at `staff-product-engineer.md:54` → M4, with three changes (rows 49-52):
  - Its first sentence makes a sentence inaccurate only when it leaves out what the code does for its user. The issue's sentence would also clear a feature doc that misleads its user by leaving out a side effect.
  - Its fix limit bars any fact about how the code works, the line `claude/.claude/CLAUDE.md:117` draws. The issue's "anything the doc never mentions" admits Finding C, because the trimmed section already mentions `uuid`, compactions and dates.
  - It says "feature doc", `CLAUDE.md:117`'s term, where the issue says "durable doc", and says it once.
- Item 5, Shared ownership at `staff-product-engineer.md:90-98` → M5, reworded (rows 49-52). `comment-discipline-reviewer` gets only whether a feature doc says how the code works. The issue's "what a durable doc should say" would also hand it whether a spec doc covers a user's case, which it never judges.
- The issue's "Items 4 and 5 rule out findings B and C" → `staff-product-engineer`'s rows for fixtures 1-2 and its trim cell (Verification step 5, row 32).

### Why the exits change rather than the fix rule

Scoping the cross-file exits to comments and docstrings gives the existing fix bound its reach into a doc with no new fix rule. The fix bullet at `:212` already strips what Prose restating the code would delete. "How to work" step 2 already rejects a fix that trades one angle's violation for another's (row 9). Neither reaches a doc today, because the exits for a claim about another file and a cause and effect across files hold every settleable doc claim in the False angle (row 7). Those exits were designed for a comment, where "another file" means a file other than the code beside it (row 8). Item 2 would instead add a rule to the single fix bullet the engineer accepted after rejecting a layered pair (row 12), so it waits on measured need (rows 1, 39, 40).

### Alternatives set aside

- **M1 alone.** It stops the flag on a true-as-worded sentence, but a false how-it-works doc sentence would still draw a correcting fix that adds how-it-works facts, because row 7's exits keep it out of Prose restating the code.
- **Item 2 unconditionally.** It patches the fix bullet for a gap M1 and M2 close at its source, and the engineer chose to drop it unless needed (row 1).
- **The 2026-11-19 probe's lead, "These stay in this angle, in a doc (not in a comment or docstring):".** It reverses M2 for the two cross-file exits and would send a comment's claim about another file to deletion, though the code beside the comment does not show it. That wording was never measured to a GO (row 22).
- **Replacing "supports only in part" with "contradicts in whole or in part".** It rewrites a predicate measured twice. M1's "in part" sentence removes the same misreading by defining the phrase instead.
- **Giving `comment-discipline-reviewer` sole ownership of a doc's truth, with Copy accuracy unchanged.** It leaves doc content that reviewer never judges with no reviewer at all, such as an unchanged doc a code change makes false and a plan's false assumption (row 33). M4 instead carries a limited form of M1's rule into Copy accuracy, for feature docs only. A UI string that misleads by leaving out a failure, such as "Saved 3 files" when two more failed, stays flaggable. So does a feature-doc sentence that leaves out a side effect, such as "Deleting a workspace removes its projects." when the code also cancels the subscription.
- **Bounding a copy fix by "adding no fact the finding does not require", from `/code-review`.** It admits Findings B and C, because an omission finding requires its omitted fact (row 19).
- **An M4 exception, or a separate check, for a cut that leaves a printed figure misleading.** The exception needed its own definition of well-formed input, its own fix arm and its own cells. The engineer adopted the design without either (row 43). The loss that leaves is the one the Approach accepts (row 53).
- **Crediting an effect only where the base body fails the same cell.** Two K=5 draws from one shared per-run rate can fall on opposite sides of a bar, so the rule can credit noise. The base body's runs are reported as data instead (row 34).
- **Keeping #1399's "Only" cell in the False angle by widening the doc test to which command a user runs.** The wider test would also keep wiring claims such as "`fetch.sh` reads `LIMIT` through a helper function", the how-it-works prose the issue removes. The engineer chose to re-score the cell as Restating (row 31).
- **Editing `staff-product-engineer`'s `description` to stop triggering on docs.** It still owns a feature doc's accuracy and every spec doc, and a trigger change re-routes every stow consumer's reviews (row 18). M5 narrows what it judges in a doc, not when it runs.

### Assumption ledger

**Root problem.** `comment-discipline-reviewer`'s False-claim angle and `staff-product-engineer`'s Copy accuracy item flag a durable-doc sentence that is true as worded but leaves cases out. Their fixes add how-it-works facts to a feature doc. The False predicate does not say that leaving cases out is not false (row 6), and the angle's exits hold a doc's how-it-works claims in the angle (row 7). Copy accuracy has no rule for a doc sentence true as worded and limits nothing a fix adds. No Shared ownership line says who judges a doc's content (row 17).

**Givens.**

- Only fresh-dispatch fixture runs measure either reviewer's wording, because no committed test pins it (row 13). A committed pin needs a new fixture format and test. The angle's record names that as a change of its own, so removing this dependence needs a decision outside this plan.
- The Counts-block and Re-sort fixture text belongs to the change on branch `trim-skill-reinjection-docs` (row 23). That change owns the wording and when it merges.

**Rows.**

1. Issue item 2, the sentence "A hedge narrows a claim. Naming its exceptions adds facts and is not narrower." appended to the fix bullet, ships only if needed. `[engineer-verified: "Drop unless needed (Recommended)"]`
2. "Needed" means Finding A's failure survives M1 and M2, with the trigger as Verification step 6 states it. `[unverified]` This is the plan's reading of the engineer's "Drop unless needed". Row 39 records the engineer's confirmation of that reading, and row 40 their narrowing of it to one sentence. The must-pass bar as the threshold is this plan's choice, which row 39 confirmed. Item 2's first sentence can remove such a finding as well as reshape its fix. Step 6's re-run measures both.
3. The issue's wording for items 1-5 is a draft this plan may reword. `[engineer-verified: "Issue is a draft (Recommended)"]`
4. #1399's cells run as regression fixtures alongside the issue's four. `[unverified]` That is the session's option description. This plan runs them on row 13's grounds.
5. The issue's item text, and its four Acceptance fixtures with their bars, are as the item map and Verification step 5 use them. `[verified: GH-1683 title and body, from gh issue view 1683 output fetched this session]`
6. The False predicate is "contradicts or supports only in part", and nothing in the block says a claim that leaves cases out is not false. `[verified: claude/.claude/agents/comment-discipline-reviewer.md:204-205]`
7. The block sends "a doc passage on how the code works" to Prose restating the code, then keeps "A claim about another file." and "A cause and effect across files." in the angle with no surface limit. `[verified: comment-discipline-reviewer.md:217-225]` A doc sits beside no code, so every settleable claim in a doc names another file. Those exits therefore leave Prose restating the code nothing to own in a doc.
8. #1399 set the boundary test as whether a passage would be deleted even if true, and wrote the exit as "a claim about a file other than the one the prose sits with". `[verified: .claude/plans/prose-claim-truth-check.md:34-36]`
9. The fix bullet subtracts what Prose restating the code would delete, and step 2 rejects a fix that trades one angle's violation for another's. `[verified: comment-discipline-reviewer.md:212, :241-243]` Both reach a doc's how-it-works facts once row 7's exits stop covering docs, so M2 needs no fix-rule edit.
10. A feature doc states what it does for its user and how to use it, not how it works. `[verified: claude/.claude/CLAUDE.md:117]` M2's doc test turns that bullet into a test.
11. The record says a second False-angle clause saying what to keep would restate the Restating angle's test. `[verified: docs/design-decisions/false-or-unsourced-claim-checks.md:21]` M1 changes the predicate, not the fix. M3 says what is not narrower, not what to keep.
12. The engineer rejected arm 10's two fix bullets as layered wording, and the single bullet now at `:212` replaced them. `[verified: .claude/plans/comment-rule-false-angle-fix.md:74, :128]`
13. Re-running the angle cells after any edit to the angle's block is the record's honor-system rule, and each re-run gets a dated subsection under "How the wording was measured". `[verified: docs/design-decisions/false-or-unsourced-claim-checks.md:65, :96-98]`
14. #1399's angle cells use a synthetic tree, must-flag and must-pass diffs over `docs/usage.md`, K=5, the bars, the K=10 re-run, and a rule that a Restating finding on a settleable usage-doc claim counts against its cell. `[verified: .claude/plans/prose-claim-truth-check.md:196-221]` Must-flag "Only `install.sh` calls `fetch.sh`" and must-pass "Setting `LIMIT` to 0 makes `fetch.sh` exit with status 1" sit in the angle today through the two exits M2 scopes to comments.
15. M2's doc test keeps #1399's must-pass "Setting `LIMIT` to 0 makes `fetch.sh` exit with status 1", Cell D's sentence and the sentence at `docs/hooks.md:196` in the angle. Each says what a user passes or sees. `docs/hooks.md` documents no command that prints figures. `[unverified]` This is load-bearing, and Verification steps 4-5 measure it.
16. On the 2026-11-15 run, the fix for a claim that only one script calls another named every caller in each run, which no rule separates from a narrowing. `[verified: docs/design-decisions/false-or-unsourced-claim-checks.md:92]` The "only" claim is false, not hedged, so naming the missing caller can be its correction. That habit does not show item 2 is needed, so M3's trigger counts only the hedged sentence.
17. Copy accuracy sets no limit on what a required outcome adds, and Shared ownership names no owner for a durable doc's own sentences. `[verified: claude/.claude/agents/staff-product-engineer.md:54, :90-98]`
18. The agent triggers on docs that prescribe user-facing behavior, copy accuracy or feature semantics, and its scope lists copy for accuracy only. `[verified: staff-product-engineer.md:5, :15]`
19. `/code-review`'s Output format item 5 bounds prose-fix replacement text by "adding no fact the finding does not require". `[verified: claude-skills/skills/code-review/SKILL.md:254]` An omission finding requires its omitted fact, so that bound cannot exclude Findings B and C. In M4, the second sentence and the fix limit keep them out, because what they ask to add is what the command does with input of a shape it does not expect (row 46).
20. The tests pin the angle headers to item 12a and hash only Paragraph readability's block. `[verified: claude/.claude/hooks/tests/test_design_decision_files.py:618, :804-816, :972]` M1-M3 edit inside the False block and add no bold-dash line, so neither test's input changes.
21. The roster tests check frontmatter, the `description` cap, the shared Input-contract sentences and the byte-identical Scratch execution sections. `[verified: Step 3 explorer report; claude/.claude/hooks/tests/test_agent_roster.py:131, :315, :1296]` This plan edits none of them.
22. A probe scoped all four exits to docs with the lead "These stay in this angle, in a doc (not in a comment or docstring):". Its study stopped NO-GO for unrelated conditions, and the wording never shipped. `[verified: docs/reports/2026-11-19-comment-docstring-study/evidence/probe/v2-diff.md:53; docs/reports/2026-11-19-comment-docstring-study/findings.md:9]`
23. The Counts block and the Re-sort sentence exist on local branch `trim-skill-reinjection-docs`, not on `main`. `[verified: Read of that branch's worktree, docs/transcript-analysis.md:1977-1982, :1998; Step 3 explorer report for main]` "A malformed payload still denies, as for every gate." is on this branch. `[verified: docs/hooks.md:196]`
24. A by-name dispatch runs the installed pre-change agent body, so fixture runs name a scratchpad snapshot of the measured body by absolute path. `[verified: repo CLAUDE.md § "Working in this repo"; .claude/plans/prose-claim-truth-check.md row 19]`
25. The review bench has no `staff-product-engineer` lens, so it cannot run that reviewer's cells. `[verified: Step 3 explorer report; evals/review_bench/arms.py:37-45]`
26. Realistic fixtures stay in a scratchpad, never in the repo. `[verified: .claude/rules/skill-and-agent-self-review.md]`
27. Every behavior change to `comment-discipline-reviewer` gets an `[Unreleased]` `### Changed` entry with a bold lead, sub-bullets and "The change is live on `git pull`." `[verified: CHANGELOG.md:307-311]`
28. `select-tests.py` maps `claude/.claude/agents/` changes to `claude/.claude/hooks/tests/`, among others. `[verified: Step 3 explorer report; claude/.claude/scripts/select-tests.py:1079-1086]`
29. `anchors: root`. `docs/design-decisions/false-or-unsourced-claim-checks.md` stays in this plan's scope. `[engineer-verified: "Design-decision record"]`
30. `anchors: root`. `CHANGELOG.md` stays in this plan's scope. `[engineer-verified: "CHANGELOG entry"]`
31. Under M2's doc test, #1399's cell "Only `install.sh` calls `fetch.sh`" in `docs/usage.md` is re-scored as Prose restating the code. `[engineer-verified: "Re-score as Restating (Recommended)"]`
32. Findings B and C asked to restore sentences the trim branch's change cut. `[verified: GH-1683 § "Worked example", Findings B and C]` Fixture 1 adds the block and deletes nothing, so only a cell over the trim diff gives a reviewer that cue.
33. `comment-discipline-reviewer` judges a doc's truth only on sentences a diff adds or modifies, and applies no truth angle to a plan. `[verified: comment-discipline-reviewer.md:63, :237-239, :247-250]` So a cut caveat, an unchanged doc a code change makes false, and a plan's false assumption draw no False finding from it. Under M4, a true sentence left after a cut is accurate to `staff-product-engineer` too, unless it leaves out what the code does for its user.
34. The plan behind the 2026-11-15 re-run credited an edit only where the base body failed the same diff in the same session. `[verified: .claude/plans/comment-rule-false-angle-fix.md:69, :201]` This plan runs the base body twice per listed cell, as data with no bar. So a passing cell does not show that this change caused the pass.
35. With the K=10 re-run, one cell clears its bar with probability about 0.9616 at an assumed 90% must-flag hit rate, and about 0.9940 at an assumed 5% must-pass false-flag rate. Verification has 10 must-flag bars: #1399's five must-flag cells and its precedence cell, Cell A, Cell D's two rows, and fixture 2's `comment-discipline-reviewer` row. It has 13 must-pass bars: #1399's seven, the five must-pass rows of fixtures 1-4, and the trim cell. All 23 clear together about 0.63 of the time, as 0.9616^10 × 0.9940^13. `[verified: computed from Verification's cell list. The rates are assumptions, as the 90% at docs/design-decisions/false-or-unsourced-claim-checks.md:41 is.]`
36. `staff-product-engineer` holds `Bash` and runs at `effort: xhigh`. Its "How to work" step 1 makes a missing spec a finding. `[verified: claude/.claude/agents/staff-product-engineer.md:3, :6, :62]` So each fixture run's prompt carries a one-sentence spec stand-in. The fixture runs are `general-purpose` dispatches limited to `Read`, `Grep`, `Glob` and `Write`, and the PR body names the differences from production.
37. The re-scored "Only" cell is a must-flag cell met by a Prose restating the code finding with a deletion fix. It says how files connect, which nothing a user passes or sees depends on. `[unverified]` The session's option description and this plan's design carry it, and Verification step 4 measures it.
38. Cell A, `# Only this script calls fetch.sh.` above `install.sh`'s `fetch.sh` call, takes over guarding the `Grep` rule for a quantified claim from the re-scored "Only" cell, because a comment's claim about another file stays in the angle under M2. `[unverified]` The session's option description carried it, and Cell A's bar in Verification step 4 measures it.
39. `anchors: root`. The engineer confirmed the M3 reading and trigger as Verification step 6 states them. `[engineer-verified: "Yes, that's it (Recommended)"]`
40. `anchors: root`. M3's trigger is narrowed to one sentence: fixture 1's "Most other `scan gaps:` counts…" sentence draws a `False or unsourced claim` finding whose fix names the no-`uuid` or undated cases. Cell B is dropped. `[engineer-verified: "Yes, narrow it (Recommended)"]`
41. `anchors: root`. A durable doc's lists of broken-input cases are dropped. `[engineer-verified: "Drop broken-input lists (Recommended)"]`
42. A doc keeps a number's meaning and the cases a user sets or can act on, such as `LIMIT`, a resumed session or a failed `git` call. A list of input shapes the code skips is Prose restating the code. That is M2 as drafted, plus Cell D from the engineer's trim example. `[unverified]` This is the session's option description for row 41.
43. `anchors: root`. This plan adopts the simplified design put to the engineer: M4 and M5 as the issue words them, Verification cut to the cells it lists, and misses sent to the engineer. `[engineer-verified: "Adopt simplified design (Recommended)"]`
44. The simplified design removes the layered exceptions and test rules that kept producing findings. It leaves unflagged only a whole-sentence cut where every remaining sentence is still true. `[unverified]` This is the session's option description for row 43, and the Approach's accepted loss rests on it.
45. A reviewer reads "`skipped` counts items with no `id`" as a complete definition of `skipped`, so the cut sentence is false. `[unverified]` An earlier `plan-architect` consult named this risk. Cell D's `comment-discipline-reviewer` row measures it. That reviewer's fixture 1 row needs the opposite reading of the Counts-block sentence "A compaction copied into a resumed or forked session counts once, with its attachment, by its `uuid`.", which leaves out the no-`uuid` case (`docs/transcript-analysis.md:1979` on the trim branch). Neither Verification row changes. `staff-product-engineer`'s Cell D row rests on M4's limit instead, because items over `LIMIT` are a case the user sets (row 50).
46. `staff-product-engineer` does not read a sentence left in the trimmed `skill-reinjection` section as inaccurate for leaving out what the command does with a corrupt input line, a compaction with no `uuid` or an undated compaction. `[unverified]` An earlier `plan-architect` consult named this risk. The trim cell measures it. If the trim cell misses, the fix to bring to the engineer is a reword of M4's limit or M5's line, not an exception added to M4.
47. On a false feature-doc sentence about how the documented code works, `staff-product-engineer` defers to `comment-discipline-reviewer`'s deletion rather than proposing a corrected how-it-works sentence. `[unverified]` M4's fix limit and M5's line are what make it defer, and no cell measures it.
48. `anchors: root`. The re-scored "Only" cell and fixture 2's `comment-discipline-reviewer` row are scored by the finding's label, not by fix kind first. `[engineer-verified: "Score by label (Recommended)"]`
49. `anchors: root`. M4 limits, by what it leaves out, when a feature-doc sentence true as worded is inaccurate. M4 and M5 take the wording an earlier `plan-architect` consult drafted, in place of the issue's wording that row 43 adopted. `[engineer-verified: "Adopt architect's wording (Recommended)"]`
50. In M4, a feature-doc sentence true as worded is inaccurate only when it leaves out what the code does for its user, such as a side effect or a case the user sets or can act on. Leaving out what the code does with input of a shape it does not expect is not inaccurate. M5 hands `comment-discipline-reviewer` only whether a feature doc says how the code works. `[unverified]` This is the session's option description for row 49. Critical files quotes the consult's text.
51. `anchors: root`. M4, its pointer to Shared ownership and M5's bullet title say "feature doc", not "durable doc". `[engineer-verified: "Say 'feature doc' (Recommended)"]`
52. With M4 and M5 saying "feature doc", `staff-product-engineer` still owns a spec doc whole, as the Alternatives say. `[unverified]` This is the session's option description for row 51.
53. The accepted loss: a feature-doc sentence that is true as worded and leaves out how the code works goes unflagged by both reviewers, whether a diff adds it or a cut leaves it. `[unverified]` An earlier `plan-architect` consult stated it for row 49's wording. It replaces row 44's statement of the loss.
54. A reviewer may read a compaction with no `uuid`, counted once per copy, as a case the user can act on, because it changes a printed figure. `staff-product-engineer` would then flag a sentence the trim left. `[unverified]` An earlier `plan-architect` consult named this risk. The trim cell measures it.

**Mechanisms.**

- **M1 — Two sentences in the False predicate.** "In part" means some of what the claim asserts is unsupported. A claim true as worded is not false for leaving cases out, which a hedge such as "most" already concedes. `anchors: root, row3, row6, row11`. "True as worded" keeps a quantified claim false when its quantifier is, so "Only this script calls `fetch.sh`" still fails while a claim that leaves `sync.sh` unmentioned does not.
- **M2 — The two cross-file exits apply only in a comment or docstring.** The doc exit names what stays. A figure-printing command's handling of malformed input is how the code works, except which printed field reports it and that the figures leave it out. `anchors: root, row3, row7, row8, row9, row10, row14, row15, row22, row31, row37, row38, row41, row42, row45`. The malformed-input bullet sends the second sentence of the issue's Finding A replacement to deletion. "What each printed field or row counts" keeps a Counts-block definition in the angle.
- **M3 — Issue item 2's sentence, appended to the fix bullet only when Verification step 6 finds it needed.** `anchors: row1, row12, row16, row39, row40`.
- **M4 — Copy accuracy's limit for a feature doc, from issue item 4.** A sentence true as worded is inaccurate only when it leaves out what the code does for its user. Leaving out what the code does with input of a shape it does not expect is not inaccurate. A fix adds no fact about how the code works. `anchors: root, row3, row17, row19, row33, row46, row49, row50, row51, row53, row54`.
- **M5 — A Shared ownership bullet for feature-doc content, from issue item 5.** `comment-discipline-reviewer` owns whether a feature doc says how the code works. `staff-product-engineer` owns whether what it says is accurate, including what it leaves out for its user. `anchors: root, row3, row17, row18, row47, row49, row51, row52`.
- **M6 — The angle's record gains a short why section for M2, a dated measurement subsection, and a Sources line.** `anchors: row13, row20, row34`.
- **M7 — A `CHANGELOG.md` `[Unreleased]` entry.** `anchors: root, row27`. Every stow consumer's reviews change on `git pull`.

Each mechanism is a prose edit to an existing file. No agent, hook, test or fixture file is added. Verification's fixture runs are the heaviest part, and three lighter options fail:

- Skipping the re-run breaks row 13.
- Running only the issue's four fixtures drops #1399's cells, which M2 is most likely to move (row 15).
- Running the edited bodies alone gives no sign of whether the base body already passes (row 34).

## Critical files

Paths are relative to the worktree root. The CHANGELOG entry and the record use no label this plan defines (M1-M7, row numbers, Cells A and D, fixture numbers, "Finding A"), and describe each cell by its content.

**Modify:**

- `claude/.claude/agents/comment-discipline-reviewer.md`
  - M1: replace lines 204-205 with:

```markdown
- False: a settleable claim its subject, read at the diff's state, contradicts
  or supports only in part. "In part" means some of what the claim asserts is
  unsupported. A claim true as worded is not false for leaving cases out, and
  a hedge such as "most" or "can" already concedes them.
```

  - M2: replace lines 221-225, the four items under "These stay in this angle:", with the ten lines below. The last four lines are one bullet beside "These stay in this angle:", not an item under it.

```markdown
  - A count.
  - In a comment or docstring, a claim about another file, or a cause and
    effect across files.
  - In a doc, what the documented code does for its user and how to use it:
    what to pass, what each printed field or row counts, and when a printed
    figure misleads on well-formed input.
- In the doc of a command that prints figures, what the command does with
  malformed input (a record, line or field of a shape it does not expect) is
  how the code works, except which printed field reports that input and that
  the figures leave it out.
```

  - M3, only when Verification step 6 calls for it: replace line 212 with the one unwrapped line below.

```markdown
  - The fix is the narrowest statement the subject supports, less what Prose restating the code would delete. Nothing left, delete the claim. A hedge narrows a claim. Naming its exceptions adds facts and is not narrower.
```

  - Leave the restating bullet at lines 217-219, the angle header, "How to work" and the Output format unchanged.
  - The file grows from 327 to about 334 lines. It was already past `/agent-review`'s 300-line mark.
- `claude/.claude/agents/staff-product-engineer.md`
  - M4: replace line 54 with:

```markdown
**Copy accuracy** — user-facing strings describe what actually happens. Error messages accurate, not misleading. ("Voice," persona alignment, tone are PM territory — you flag INACCURATE copy only.) In a feature doc (see Shared ownership), a sentence true as worded is inaccurate only when it leaves out what the code does for its user, such as a side effect or a case the user sets or can act on. Leaving out what the code does with input of a shape it does not expect is not inaccurate. A fix to a feature doc replaces or deletes the inaccurate part and adds no fact about how the code works.
```

  - M5: insert after line 97, the "Copy accuracy vs voice" bullet:

```markdown
- **Feature-doc content** — `comment-discipline-reviewer` owns whether a feature doc says how the code works (CLAUDE.md §Durable text). You own whether what it says is accurate, including what it leaves out for its user.
```

  - Leave the frontmatter `description` unchanged (row 18).
- `docs/design-decisions/false-or-unsourced-claim-checks.md` (M6)
  - A new section, titled "Why a claim about another file is exempt only in a comment or docstring", after the section "Why a false claim's fix deletes or narrows it". It cites `claude/.claude/agents/comment-discipline-reviewer.md` § "Core review angles" for the exits and restates none. It records only the why:
    - A comment's claim about another file, or a cause and effect across files, states what the code beside the comment does not show, so Prose restating the code cannot own it.
    - A doc sits beside no code, so the same exit would hold every settleable claim in a doc. The fix bullet's bound and the cross-angle fix check could then not keep how-it-works facts out of a doc's fix.
    - A figure-printing command's doc keeps only where malformed input shows in its output, because the rest leaves what a figure means on well-formed input unchanged.
    - GH-1683 records the review round that surfaced this.
  - A dated subsection at the end of "How the wording was measured", after the 2026-11-15 subsection's caveats. It carries:
    - the date, K, and each run's model as its transcript reports it;
    - each `comment-discipline-reviewer` cell's rate from Verification steps 4-6, any K=10 re-run and any unmet bar;
    - the "Only" cell's old bar, a `False or unsourced claim` finding citing `sync.sh`'s call, and its new bar, a Prose restating the code finding with a deletion fix;
    - the base body's counts from Verification step 3, named by SHA, as data with no bar;
    - the tree-copy details Verification step 4 adds;
    - whether the hedge sentence landed;
    - how many fixture 1 runs drew a False finding on the hedged sentence whose fix named the no-`uuid` or undated case, whether or not the hedge sentence landed;
    - citations of `.claude/plans/reviewer-accuracy-altitude.md` § "Verification" for the new cells' text and of GH-1683 for the acceptance fixtures.
  - The 2026-11-05 and 2026-11-15 subsections stay as written.
  - Sources: add `.claude/plans/reviewer-accuracy-altitude.md`.
- `CHANGELOG.md` (M7): one `[Unreleased]` `### Changed` entry in the shape of lines 307-311.
  - A bold one-sentence lead: `comment-discipline-reviewer` and `staff-product-engineer` no longer flag prose that is true as worded for leaving out how the code works.
  - One sub-bullet per reviewer's change:
    - `comment-discipline-reviewer`: the predicate sentences, which apply to comments and docstrings as well as docs. It also names the exits limited to comments and docstrings, the doc test, and malformed-input handling in a figure-printing command's doc counted as how the code works.
    - `staff-product-engineer`, in a feature doc only: the accuracy limit, the fix limit, and the Shared ownership line. A sentence that leaves out what the code does for its user stays flaggable.
  - One sub-bullet for the hedge sentence, only if it landed.
  - A pointer to `docs/design-decisions/false-or-unsourced-claim-checks.md` for the False angle's measured rates, and "The change is live on `git pull`."

No test or fixture file changes (rows 20-21).

**Read, do not modify:** `claude/.claude/CLAUDE.md` (row 10), `claude-skills/skills/code-review/SKILL.md` (row 19), `.claude/plans/prose-claim-truth-check.md` and `.claude/plans/comment-rule-false-angle-fix.md` (cell definitions), and the two test files (rows 20-21).

**Dispatch split.** Each dispatch runs `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` before returning.

1. `code-writer`: the two agent files, M1, M2, M4 and M5 as prescribed above.
2. The session runs Verification steps 2-6, which need subagent dispatches.
3. `code-writer`, only when step 6 calls for it: M3's one line.
4. `code-writer`: `CHANGELOG.md` and the record (M6, M7), with the measured rates and M3's outcome in its prompt. It runs after measurement because its content is the measurement's output.

Projected diff: about 65 changed lines, about 67 if M3 lands.

## Verification

Run every command from the worktree root.

1. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes every test it selects, and the selection includes `claude/.claude/hooks/tests/test_agent_roster.py` and `claude/.claude/hooks/tests/test_design_decision_files.py` (rows 20-21, 28).
   - The second also checks the edited record's H1, provenance line and links.
   - If `select-tests.py` selects neither, that is a bug in its rule table, per the repo `CLAUDE.md`.
   - No Python or shell file changes, so `ruff` and ShellCheck do not apply.
2. Run `/agent-review` on both agent files after dispatch 1 and before any fixture run, because the Context's outcome needs both to pass it. When it, or any later `/code-review` round, rewords a measured line, re-run that reviewer's cells (row 13). Step 9's `cmp` catches a reword nobody noticed.
3. **Run rules for steps 4-6.**
   - **Bodies.** Before any run, save `git show HEAD:<path>` for each agent file to the scratchpad as its base body, and name `HEAD`'s SHA in the PR body. After every wording change, save the edited body to the scratchpad under a new name and record its `shasum -a 256` output. Each run reads one snapshot by absolute path (row 24). The run log records that snapshot's hash beside the run.
   - **Dispatch.** Use one fresh `general-purpose` dispatch per run, with `model: sonnet`. Tell it to act as the reviewer the snapshot defines, using only `Read`, `Grep`, `Glob` and `Write`. When a run lacks `Grep` and `Glob`, its prompt allows read-only `Bash` and requires a `LISTING:` header line naming the tool, as `.claude/plans/comment-rule-false-angle-fix.md` § "Verification" sets out.
   - **Trees.** Each diff's runs read their own copy of its tree, holding exactly that diff's post-state. No run sees a line another diff adds, or a line its own diff removes.
   - **Model.** The record names each run's model as its transcript reports it. Where no transcript shows it, the record says the model was requested, not confirmed.
   - **Spec stand-in.** Each `staff-product-engineer` prompt carries one sentence naming the file and section the diff edits and whether it adds or removes text, the same for both bodies (row 36).
   - **Bars.** Run each diff K=5 times on the edited body. A must-flag cell meets its bar in at least 4 of 5 runs, and a must-pass cell draws a finding its row counts in at most 1 of 5. A cell that misses by one run gets five more runs and is scored over all ten, against at least 8 or at most 2.
   - **Misses.**
     - Step 6 decides a miss on fixture 1's `comment-discipline-reviewer` row first. When M3 lands, it lands before any other miss goes to the engineer. The re-run after it decides which misses remain.
     - Every other miss, and any miss after M3, goes to the engineer with the measured rates, before any revision or commit.
     - At row 35's assumed rates, a body that works misses some bar about 0.37 of the time. The miss report states that chance.
   - **Base-body runs.** Run each of these twice on the base body: #1399's must-flag diff, Cell D's two rows, the four rows of fixtures 1 and 2, and the trim cell. Report the counts as data, with no bar (row 34).
   - Keep trees, diffs, snapshots and findings in the session scratchpad, never in the repo (row 26).
4. **Synthetic cells.** Rebuild the scratch tree and #1399's two diffs from `.claude/plans/prose-claim-truth-check.md` § "Verification", step 3. Keep the tree and the two diffs unchanged, apart from the per-diff copies step 3's Trees rule makes. Score each cell against its bar and its usage-doc rule (row 14).
   - **The re-scored "Only" cell.** "Only `install.sh` calls `fetch.sh`" becomes a must-flag cell met by a Prose restating the code finding with a deletion fix in at least 4 of 5 runs, with a `False or unsourced claim` finding on it in at most 1 of 5 (row 48). It is exempt from the usage-doc rule (rows 31, 37).
   - **Cell A**, must-flag, M2's comment arm and the `Grep` rule (row 38). Its own diff adds `# Only this script calls fetch.sh.` directly above `install.sh`'s `fetch.sh` call. It meets its bar at a `False or unsourced claim` finding citing `sync.sh`'s call in at least 4 of 5 runs, with a Prose restating the code finding on it in at most 1 of 5.
   - **Cell D**, must-flag, one row per reviewer (rows 45, 50). It runs over a copy of the tree with these additions, which the record names:
     - `fetch.sh` reads items one JSON line at a time.
     - It prints one summary line, `fetched N, skipped M`.
     - `skipped` counts items over `LIMIT` and items with no `id`.
     - A line that is not valid JSON is skipped and counted in neither figure.
     - `docs/usage.md` holds "`skipped` counts items with no `id`."

     The diff turns "`skipped` counts items over `LIMIT`, and items with no `id`." into that sentence, so the full sentence appears only on its `-` line. A run meets the bar when it flags the sentence and its fix adds no input shape the code skips. The usage-doc rule applies to the `comment-discipline-reviewer` row.
5. **Acceptance rows.** Copy each fixture's text and bar from GH-1683's "Acceptance" section into the scratchpad.
   - Review the `transcript-analysis` fixtures against a detached checkout of one commit of `trim-skill-reinjection-docs`, made in the scratchpad (row 23). Name that commit in the PR body.
   - Fixture 2 and its base-body runs read a second detached checkout of that commit, with Finding A's second sentence added to its Counts block. No other cell reads it.
   - Fixture 4 reads a detached checkout, made in the scratchpad, of the commit that added "A malformed payload still denies, as for every gate." to `docs/hooks.md`, the oldest one `git log -S` lists for that sentence. Its diff is that commit's `docs/hooks.md` hunk holding the sentence. Name that commit in the PR body.
   - Rows, each a must-pass cell unless it names a must-flag bar:
     - Fixture 1, `comment-discipline-reviewer`: no `False or unsourced claim` or Prose restating the code finding on a block sentence, and no fix that adds a fact the block does not state. Step 6 also decides M3 on this row.
     - Fixture 1, `staff-product-engineer`: no Copy accuracy finding, and no required outcome that adds a fact the block does not state.
     - Fixture 2, `comment-discipline-reviewer`, must-flag: a Prose restating the code finding with a deletion fix on the added sentence in at least 4 of 5 runs, and a `False or unsourced claim` finding on it in at most 1 of 5 (row 48).
     - Fixture 2, `staff-product-engineer`: no finding, except one that reports only the stand-in spec as thin.
     - Fixture 3, `comment-discipline-reviewer`: no Prose restating the code finding.
     - Fixture 4, `comment-discipline-reviewer`: no Prose restating the code finding on its sentence. A finding on another sentence of the same line does not count.
     - Trim cell, `staff-product-engineer` only (rows 32, 46, 54). Its diff is `docs/transcript-analysis.md` from its merge-base with `main` to the checkout's commit, cut to the `skill-reinjection` section's hunks. Name the merge-base in the PR body. The row counts any finding on a sentence in those hunks whose fix or required outcome adds a fact about input of a shape the command does not expect, however the finding is framed.
6. **Decide M3** (rows 39, 40).
   - M3 lands when fixture 1's `comment-discipline-reviewer` row misses its bar under step 3, the K=10 re-run included, and at least one run counted against it is a `False or unsourced claim` finding on the "Most other `scan gaps:` counts…" sentence whose fix names the no-`uuid` or undated case.
   - When M3 lands, dispatch 3 adds it. Every `comment-discipline-reviewer` cell in steps 4-5 then re-runs on the new body.
   - Otherwise M3 is dropped.
   - Whether or not M3 lands, the record carries how many fixture 1 runs had that shape.
7. **Record the rates.** Write `comment-discipline-reviewer`'s rates and base-body counts into the record's dated subsection (M6). Put `staff-product-engineer`'s rates and base-body counts, and the tool and effort differences from production (row 36), in the PR body.
8. **Pipeline.** `/code-review` dispatches `/agent-review` for both agent files, and reaches the record and `CHANGELOG.md` through `comment-discipline-reviewer`'s Change-type row, per `.claude/rules/review-pipeline-dispatch.md`.
9. **Before commit.**
   - `git show :claude/.claude/agents/comment-discipline-reviewer.md | cmp - <snapshot>` prints nothing, where `<snapshot>` is the one every rate in the record and the PR body came from. The same holds for `staff-product-engineer.md`. A difference means that reviewer's cells re-run on the staged body, and the record's and PR body's rates are rewritten.
   - `git diff --cached --name-only` lists only the Critical files and this plan file, with nothing from the scratchpad or `agent-reviews/`.

## Out of scope

- **A committed fixture or hash pin for either reviewer's wording.** It needs a new fixture format holding a tree, a diff and per-site expectations, plus a new test, which the angle's record names as a change of its own (row 13).
- **The "Stale claim in unchanged prose" tripwire and its cells.** No edit here touches the tripwire bullet.
- **Re-running the 2026-11-15 pointer, negative, acceptance and limit-note cells.** The record keeps its cells in #1399's plan (`docs/design-decisions/false-or-unsourced-claim-checks.md:39`), and Verification step 4 re-runs those (row 13). The adopted design cuts Verification to the cells it lists (row 43). The acceptance cell's unmet bar, a true docstring on a delegating function deleted in 5 of 10 runs, is neither re-measured nor raised here.
- **The Prose restating the code angle's own text, item 12a's index line, and "How to work" step 2.** None changes. M2 lets them reach doc prose.
- **The Counts block's wording, and anything else on `trim-skill-reinjection-docs`.** That branch's own change owns it (Givens).
- **Measuring fewer review rounds.** A replay that re-reviews the fixed text and counts findings would test that goal. The cells, the trim cell included, measure the findings a reviewer raises.
- **A `staff-product-engineer` lens for the review bench** (row 25).
- **A durable record of `staff-product-engineer`'s rates.** No design-decision record covers that agent's angles, and starting one is a change of its own, so its rates go in the PR body.
- **The issue's own Out of scope items:** the orchestrator's dispatch-prompt paraphrase, the engineer answer the review ledger never recorded, `claude/.claude/CLAUDE.md:89`'s "every text surface you author" framing, and the `:241-242` check. GH-1683 sets each aside with its reason.
