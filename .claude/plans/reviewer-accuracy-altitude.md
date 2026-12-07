# Reviewer accuracy angles: feature docs keep typical use, and atypical cases stay a category

## Context

Goal: stop `comment-discipline-reviewer`'s False-claim angle and `staff-product-engineer`'s Copy accuracy item from flagging a doc sentence that is true as worded but leaves out how the code works, and from proposing fixes that add how-it-works facts to a feature doc.

Ask: `/plan-it 1683` — the ticket is GitHub issue #1683, "Reviewer accuracy angles turn true-but-incomplete doc sentences into how-it-works additions".

Why now: in one cumulative review round, both agents raised accuracy findings on the `skill-reinjection` Counts block in `docs/transcript-analysis.md`. The engineer rejected all three as wrong altitude. None of them found a false statement. The issue traces two causes:

- In `claude/.claude/agents/comment-discipline-reviewer.md`, the False definition at `:204-205` doesn't say which omissions make a claim false. The carve-out list at `:220-225` keeps a doc's how-it-works prose in the angle through two exits meant for comments, plus a feature-doc exit with no test.
  - The plan departs from the issue here. The issue traces the first defect to a missing rule clearing every left-out case. The plan's rule clears only the engineer's atypical cases: what the code does with malformed input, or on a failure of its environment or a dependency (rows 56-58, 70). An omission of a choice its user makes, or of what that choice changes, is `staff-product-engineer`'s to flag as inaccurate (rows 55, 79).
- In `claude/.claude/agents/staff-product-engineer.md`, Copy accuracy at `:54` sets no limit on what a fix may add. Its Shared ownership list at `:90-98` doesn't say which reviewer judges a durable doc's content.

Intended outcome:

- The two agent bodies carry the engineer-approved design in Approach. It follows the issue's proposed edits, reworded as Approach's item map says. The issue's item 1 narrows to malformed input and failures of the environment or a dependency, where the issue cleared every left-out case (rows 56, 57, 70).
- Both files pass `/agent-review`.
- The issue's four acceptance fixtures each hold across repeated runs, with two changes:
  - Fixture 3 splits into a must-flag row on its causes sentence and a must-pass row (row 60).
  - Fixture 4 gains a second row.

## Approach

Fix both causes where they arise, in the two agent bodies, around one boundary the engineer adopted (rows 58, 69). A feature doc keeps typical use: what to pass or set, and what each output means. An atypical case is malformed input or a failure of the environment or a dependency. A doc names one only as a category with what the user gets, or covers it with a hedge. `staff-product-engineer` applies the engineer's wider principle: a feature doc covers the choices its user makes and what each choice changes for them, not everything the code handles, and malformed input is one example of what no choice produces (rows 78, 79). Measure the result on the issue's four fixtures, #1399's cells, two synthetic cells and the trim diff that drew Findings B and C. Every miss except M3's trigger goes to the engineer.

- The False predicate gains three sentences (M1). One defines "in part". One says a hedge such as "most" concedes the cases it leaves out. One says a claim is not false for leaving out what the code does with malformed input, or on a failure of its environment or a dependency (row 70).
- Cell D's cut shows the two defects the engineer named, and each reviewer owns one (rows 55, 70):
  - It leaves out the over-`LIMIT` case, which `staff-product-engineer` flags as inaccurate.
  - It keeps the id-less case, which `comment-discipline-reviewer` flags as saying how the code works.
- The angle's exits change (M2):
  - The two cross-file exits apply only to comments and docstrings.
  - The doc exit keeps typical use.
  - In a doc, malformed input or a failure appears as a category with what the user gets. Listing the specific shapes or causes behind it is saying how the code works (row 69).

  That lets the angle's existing fix bound and cross-angle check keep how-it-works facts out of a doc's fix.
- `staff-product-engineer` gains a decision order for a changed feature-doc sentence in "How to work" step 7, and Copy accuracy points to it (M4, rows 78, 79):
  - A feature doc tells its user the choices they make and what each choice changes for them. A choice is an input the user supplies, such as a flag, argument, environment variable or config value.
  - Sub-step 1 leaves a part that says more than that to `comment-discipline-reviewer`, whether true or false.
  - Sub-step 2 rewords a part the code contradicts to the narrowest statement the code supports, or deletes it. A hedged sentence is not contradicted by the cases the hedge leaves out.
  - Sub-step 3 raises an omission from a true or wholly deleted sentence only when it leaves out a choice its user makes or what that choice changes.
  - A fix adds nothing sub-step 1 would leave to `comment-discipline-reviewer`.
- Issue item 5's Shared ownership bullet is dropped (M5). Step 7's sub-step 1 carries the split, and the measured body has no Shared ownership line for it (row 79).
- Issue item 2 is dropped (M3), because no run showed it was needed (row 80). It was needed only if, after M1 and M2, fixture 1's "Most other `scan gaps:` counts…" sentence still drew Finding A's failure often enough to miss its bar. Finding A's failure is a `False or unsourced claim` finding whose fix names the no-`uuid` or undated cases. The engineer confirmed that reading, narrowed it to this sentence, and counted only runs with Finding A's shape toward the bar (rows 39, 40, 77).
- These losses are accepted (rows 33, 53, 73, 75, 76):
  - A feature-doc sentence that is true as worded and leaves out how the code works goes unflagged, whether a diff adds it or a cut leaves it. That holds even when what it leaves out changes a printed figure.
  - A cut that removes a doc's category of malformed input or failure, such as a silent fail-open, also goes unflagged. The diff's `-` line still shows it to the human reviewer.
  - On a doc-only diff where the orchestrator does not spawn `staff-product-engineer`, a cut that leaves out a choice its user makes, or what that choice changes, goes unflagged, unless `comment-discipline-reviewer` reads the omission as false. No cell measures whether it does (row 74).

### How the issue's items map

Each item is GH-1683's "Proposed change" item, read from the issue (row 5). Row 3 lets this plan reword the issue's draft, and each change below says why.

- Item 1, the False definition at `comment-discipline-reviewer.md:204-205` → M1, reworded (rows 3, 55, 70). M1 keeps the issue's "in part" definition and hedge clause. It drops "A claim true as worded is not false for leaving cases out", which cleared Cell D's cut (row 45). In its place, a claim is not false for leaving out what the code does with malformed input, or on a failure of its environment or a dependency, in the words row 62 approved.
- Item 2, the hedge sentence for `:212` → M3, dropped, because no run showed the need (rows 1, 39, 40, 80).
- Item 3, the exits at `:220-225` → M2, with two changes:
  - "What it does for its user" becomes "what the documented code does for its user in typical use". "The documented code" replaces "it", which could be read as the doc. "In typical use" carries the engineer's boundary (rows 56, 58).
  - The issue's bullet on a command's malformed input gives way to one on malformed input or a failure of the environment or a dependency. Such a case appears as a category with what the user gets. Listing the specific shapes or causes behind it is how the code works (rows 41, 57, 69).

  Under M2's doc test, #1399's "Only `install.sh` calls `fetch.sh`" cell leaves the False angle. Cell A takes over that cell's guard of the `Grep` rule (rows 31, 38).
- Item 4, Copy accuracy at `staff-product-engineer.md:54` → M4, with three changes (rows 49-52, 78, 79):
  - Copy accuracy points to "How to work" step 7, where the decision order sits. Row 62's malformed-input sentence is not carried into this body, because the engineer called it a specific example, not the principle (row 78).
  - Step 7's fix limit bars adding anything sub-step 1 leaves to `comment-discipline-reviewer`. The issue's "anything the doc never mentions" admits Finding C, because the trimmed section already mentions `uuid`, compactions and dates.
  - It says "feature doc", the term `CLAUDE.md:117` uses, where the issue says "durable doc".
- Item 5, Shared ownership at `staff-product-engineer.md:90-98` → dropped (rows 78, 79). Step 7's sub-step 1 hands `comment-discipline-reviewer` only whether a feature doc says how the code works, and the issue's "what a durable doc should say" would also hand it whether a spec doc covers a user's case, which it never judges.
- The issue's "Items 4 and 5 rule out findings B and C" → `staff-product-engineer`'s rows for fixtures 1-2 and its trim cell (Verification step 5, row 32).

### Why the exits change rather than the fix rule

Scoping the cross-file exits to comments and docstrings gives the existing fix bound its reach into a doc with no new fix rule. The fix bullet at `:212` already strips what Prose restating the code would delete. "How to work" step 2 already rejects a fix that trades one angle's violation for another's (row 9). Neither reaches a doc today, because the exits for a claim about another file and a cause and effect across files hold every settleable doc claim in the False angle (row 7). Those exits were designed for a comment, where "another file" means a file other than the code beside it (row 8). Item 2 would instead add a rule to the single fix bullet the engineer accepted after rejecting a layered pair (row 12), so it waited on measured need, and none showed (rows 1, 39, 40, 80).

### Alternatives set aside

- **M1 alone.** It stops the flag on a true-as-worded sentence, but a false how-it-works doc sentence would still draw a correcting fix that adds how-it-works facts, because row 7's exits keep it out of Prose restating the code.
- **Item 2 unconditionally.** It patches the fix bullet for a gap M1 and M2 close at its source, and the engineer chose to drop it unless needed (row 1).
- **The 2026-11-19 probe's lead, "These stay in this angle, in a doc (not in a comment or docstring):".** It reverses M2 for the two cross-file exits and would send a comment's claim about another file to deletion, though the code beside the comment does not show it. That wording was never measured to a GO (row 22).
- **Replacing "supports only in part" with "contradicts in whole or in part".** It rewrites a predicate measured twice. M1's "in part" sentence removes the same misreading by defining the phrase instead.
- **Giving `comment-discipline-reviewer` sole ownership of a doc's truth, with Copy accuracy unchanged.** It leaves doc content that reviewer never judges with no reviewer at all, such as an unchanged doc a code change makes false and a plan's false assumption (row 33). M4 instead carries the choices rule into step 7, for feature docs only. A UI string that misleads by leaving out a failure, such as "Saved 3 files" when two more failed, stays flaggable. So does a feature-doc sentence that leaves out what a choice changes, such as "`workspace delete <name>` removes the workspace's projects." when the code also cancels the subscription.
- **Bounding a copy fix by "adding no fact the finding does not require", from `/code-review`.** It admits Findings B and C, because an omission finding requires its omitted fact (row 19).
- **An M4 exception, or a separate check, for a cut that leaves a printed figure misleading.** The exception needed its own definition of well-formed input, its own fix arm and its own cells. The engineer adopted the design without either (row 43). The loss that leaves is the one the Approach accepts (row 53).
- **Crediting an effect only where the base body fails the same cell.** Two K=5 draws from one shared per-run rate can fall on opposite sides of a bar, so the rule can credit noise. The base body's runs are reported as data instead (row 34).
- **Keeping #1399's "Only" cell in the False angle by widening the doc test to which command a user runs.** The wider test would also keep wiring claims such as "`fetch.sh` reads `LIMIT` through a helper function", the how-it-works prose the issue removes. The engineer chose to re-score the cell as Restating (row 31).
- **Editing `staff-product-engineer`'s `description` to stop triggering on docs.** It still owns a feature doc's accuracy and every spec doc, and a trigger change re-routes every stow consumer's reviews (row 18). Step 7 narrows what it judges in a doc, not when it runs.
- **Issue item 1 as drafted, "A claim true as worded is not false for leaving cases out".** It cleared Cell D's cut on the first edited body (row 45). The engineer holds that an incomplete enumeration is inaccurate because it misleads (row 55).
- **Re-scoring Cell D's `comment-discipline-reviewer` row as must-pass, leaving omissions to `staff-product-engineer`.** It misses the second defect Cell D's cut shows, the id-less case a feature doc should not list (row 55).
- **Malformed input as the only atypical case.** The engineer called it too narrow (row 57). It kept fixture 3's list of causes for a failed tracked-skills lookup, which the engineer confirmed for removal (row 60).
- **Listing internal matching and fallback rules as atypical.** They are how the code works on the typical path, which Prose restating the code already owns. Listing them would push a reviewer to delete fixture 3's user-visible consequences along with their mechanisms (rows 58, 59).
- **Excluding "caveats due to bugs or edge cases", as the engineer's second option words it (row 56).** "Edge case" gives a reviewer no test it can apply, and it would reach #1399's must-pass "Setting `LIMIT` to 0 makes `fetch.sh` exit with status 1". Row 58's boundary names the atypical cases instead.
- **Requiring a pointer to the code for cases too granular for a feature doc, the engineer's first option.** A required pointer is a new duty and a new check, it does nothing for a reader who never opens the code, and it churns as the code changes. A pointer is still one way to hedge, so no rule text is needed for it.
- **Requiring a hedge on every claim an atypical case would break.** It floods reviews with requests for hedges, and it fails fixture 1's unhedged "A compaction copied into a resumed or forked session counts once, with its attachment, by its `uuid`."
- **Keeping M2's exception for a case that gives the user no sign and is peculiar to this code.** Every fixture case it kept is already a category the doc keeps. `docs/hooks.md:196` says "cannot be read" where the hook header lists "unresolvable config dir, unreadable schema, missing row" (`claude/.claude/hooks/require-review-orchestrator-routing.sh:23-24`). Its "no sign" half also covers Finding B's skipped non-JSON line, which the engineer rejected as "Wrong altitude." Its "peculiar" half fails on the line it protects: `_config_enabled <key> || exit 0` sits at that hook's `:90` and in four other hooks (row 69).
- **Keeping M1's sentence that an unhedged claim asserts it leaves no case out.** Cell D's `comment-discipline-reviewer` row could pass on M2's deletion alone, so no bar needed the sentence. It also reached comments and docstrings with no definition of an atypical case outside a doc. The cost of cutting it is that a cut leaving out a choice its user makes, or what that choice changes, draws a finding from `staff-product-engineer` only (row 70). On a doc-only diff that reviewer runs only when the orchestrator chooses to (row 74). No cell measures whether `comment-discipline-reviewer` still flags such a cut. The engineer kept the cut against that cost (row 75).
- **Glossing "malformed input" now, as issue item 3 does.** No cell has missed on the term. A measured miss on fixture 2 or the trim cell earns that reword under Verification step 3's misses rule.
- **One boundary term in both bodies.** Without M1's completeness sentence, only `staff-product-engineer` decides whether an omission makes a sentence inaccurate, and the engineer framed its rule as choices, not coverage (row 78). So step 7 tests for a choice its user makes or what that choice changes, and "typical use" stays in `comment-discipline-reviewer`'s doc exit. Cell D's left-out case is a choice the user makes, so no cell measures whether step 7 raises a left-out output meaning, such as fixture 1's `truncated=0` caveat (row 66).

### Assumption ledger

**Root problem.** `comment-discipline-reviewer`'s False-claim angle and `staff-product-engineer`'s Copy accuracy item flag a durable-doc sentence for leaving out atypical cases, and their fixes add how-it-works facts to a feature doc. Neither body separates a case of typical use, whose omission misleads, from an atypical case, which a feature doc leaves out or names only as a category with what the user gets (rows 55-61, 69). The False predicate does not say which omissions make a claim false (row 6), and the angle's exits hold a doc's how-it-works claims in the angle (row 7). Copy accuracy limits nothing a fix adds. No Shared ownership line says who judges a doc's content (row 17).

**Givens.**

- Only fresh-dispatch fixture runs measure either reviewer's wording, because no committed test pins it (row 13). A committed pin needs a new fixture format and test. The angle's record names that as a change of its own, so removing this dependence needs a decision outside this plan.
- The Counts-block and Re-sort fixture text belongs to the change on branch `trim-skill-reinjection-docs` (row 23). That change owns the wording and when it merges.

**Rows.**

1. Issue item 2, the sentence "A hedge narrows a claim. Naming its exceptions adds facts and is not narrower." appended to the fix bullet, ships only if needed. `[engineer-verified: "Drop unless needed (Recommended)"]`
2. "Needed" means Finding A's failure survives M1 and M2, with the trigger as Verification step 6 states it. `[unverified]`
    - This is the plan's reading of the engineer's "Drop unless needed", and the must-pass bar as its threshold is this plan's choice.
    - The engineer confirmed that reading and threshold (row 39), narrowed it to one sentence (row 40), and counted only runs with Finding A's shape (row 77).
    - Item 2's first sentence can remove such a finding as well as reshape its fix, and no re-run measured either, because M3 was dropped (row 80).
3. The issue's wording for items 1-5 is a draft this plan may reword. `[engineer-verified: "Issue is a draft (Recommended)"]`
4. #1399's cells run as regression fixtures alongside the issue's four. `[unverified]` That is the session's option description. This plan runs them on row 13's grounds.
5. The issue's item text, and its four Acceptance fixtures with their bars, are as the item map and Verification step 5 use them. `[verified: GH-1683 title and body, from gh issue view 1683 output fetched this session]` Fixture 3's bar departs from the issue's, on the engineer's answer (rows 3, 60).
6. The False predicate is "contradicts or supports only in part", and nothing in the block says a claim that leaves cases out is not false. `[verified: claude/.claude/agents/comment-discipline-reviewer.md:204-205]`
7. The block sends "a doc passage on how the code works" to Prose restating the code, then keeps "A claim about another file." and "A cause and effect across files." in the angle with no surface limit. `[verified: comment-discipline-reviewer.md:217-225]` A doc sits beside no code, so every settleable claim in a doc names another file. Those exits therefore leave Prose restating the code nothing to own in a doc.
8. #1399 set the boundary test as whether a passage would be deleted even if true, and wrote the exit as "a claim about a file other than the one the prose sits with". `[verified: .claude/plans/prose-claim-truth-check.md:34-36]`
9. The fix bullet subtracts what Prose restating the code would delete, and step 2 rejects a fix that trades one angle's violation for another's. `[verified: comment-discipline-reviewer.md:212, :241-243]` Both reach a doc's how-it-works facts once row 7's exits stop covering docs, so M2 needs no fix-rule edit.
10. A feature doc states what it does for its user and how to use it, not how it works. `[verified: claude/.claude/CLAUDE.md:117]` M2's doc test turns that bullet into a test.
11. The record says a second False-angle clause saying what to keep would restate the Restating angle's test. `[verified: docs/design-decisions/false-or-unsourced-claim-checks.md:21]` M1 changes the predicate, not the fix. M3 says what is not narrower, not what to keep.
12. The engineer rejected arm 10's two fix bullets as layered wording, and the single bullet now at `:212` replaced them. `[verified: .claude/plans/comment-rule-false-angle-fix.md:74, :128]`
13. Re-running the angle cells after any edit to the angle's block is the record's honor-system rule, and each re-run gets a dated subsection under "How the wording was measured". `[verified: docs/design-decisions/false-or-unsourced-claim-checks.md:65, :96-98]`
14. #1399's angle cells use a synthetic tree, must-flag and must-pass diffs over `docs/usage.md`, K=5, the bars, the K=10 re-run, and a rule that a Restating finding on a settleable usage-doc claim counts against its cell. `[verified: .claude/plans/prose-claim-truth-check.md:196-221]` Must-flag "Only `install.sh` calls `fetch.sh`" and must-pass "Setting `LIMIT` to 0 makes `fetch.sh` exit with status 1" sit in the angle today through the two exits M2 scopes to comments.
15. Under M2, three cells come out as below. `[unverified]` This is load-bearing, and Verification steps 4-5 measure it. Rows 79 and 80 give the measured outcome.
    - #1399's must-pass "Setting `LIMIT` to 0 makes `fetch.sh` exit with status 1" stays in the angle, because `LIMIT` is something the user sets.
    - Cell D's cut sentence draws a `comment-discipline-reviewer` finding for naming the id-less case. It draws a `staff-product-engineer` finding for leaving out the over-`LIMIT` case.
    - "A malformed payload still denies, as for every gate." (`docs/hooks.md:196`) passes, because it names an atypical case as a category with what the user gets. "cannot be read" and "any failed skill or args read after the payload parsed", in the sentence before it, pass on the same ground.
16. On the 2026-11-15 run, the fix for a claim that only one script calls another named every caller in each run, which no rule separates from a narrowing. `[verified: docs/design-decisions/false-or-unsourced-claim-checks.md:92]` The "only" claim is false, not hedged, so naming the missing caller can be its correction. That habit does not show item 2 is needed, so M3's trigger counts only the hedged sentence.
17. Copy accuracy sets no limit on what a required outcome adds, and Shared ownership names no owner for a durable doc's own sentences. `[verified: claude/.claude/agents/staff-product-engineer.md:54, :90-98]`
18. The agent triggers on docs that prescribe user-facing behavior, copy accuracy or feature semantics, and its scope lists copy for accuracy only. `[verified: staff-product-engineer.md:5, :15]`
19. `/code-review`'s Output format item 5 bounds prose-fix replacement text by "adding no fact the finding does not require". `[verified: claude-skills/skills/code-review/SKILL.md:254]` An omission finding requires its omitted fact, so that bound cannot exclude Findings B and C. In M4, step 7's sub-step 1 and its fix limit keep them out, because what they ask to add is what the command does with malformed input, which no choice produces (rows 46, 78).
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
33. `comment-discipline-reviewer` judges a doc's truth only on sentences a diff adds or modifies, and applies no truth angle to a plan. `[verified: comment-discipline-reviewer.md:63, :237-239, :247-250]` So a cut caveat, an unchanged doc a code change makes false, and a plan's false assumption draw no False finding from it. Under M4, a true sentence left after a cut is accurate to `staff-product-engineer` too, unless it leaves out a choice its user makes or what that choice changes (step 7's sub-step 3).
34. The plan behind the 2026-11-15 re-run credited an edit only where the base body failed the same diff in the same session. `[verified: .claude/plans/comment-rule-false-angle-fix.md:69, :201]` This plan runs the base body twice per listed cell, as data with no bar. So a passing cell does not show that this change caused the pass.
35. With the K=10 re-run, one cell clears its bar with probability about 0.9616 at an assumed 90% must-flag hit rate, and about 0.9940 at an assumed 5% must-pass false-flag rate. Verification has 11 must-flag bars: #1399's five must-flag cells and its precedence cell, Cell A, Cell D's two rows, fixture 2's `comment-discipline-reviewer` row, and fixture 3's causes row. It has 14 must-pass bars: #1399's seven, the six must-pass rows of fixtures 1-4, and the trim cell. All 25 clear together about 0.60 of the time, as 0.9616^11 × 0.9940^14 = 0.5975. `[verified: computed from Verification's cell list. The rates are assumptions, as the 90% at docs/design-decisions/false-or-unsourced-claim-checks.md:41 is.]` The figure is the result of assumed rates, not a calibrated chance. Rows 69-71 change what several rows score, and add or remove no bar.
36. `staff-product-engineer` holds `Bash` and runs at `effort: xhigh`. Its "How to work" step 1 makes a missing spec a finding. `[verified: claude/.claude/agents/staff-product-engineer.md:3, :6, :62]` So each fixture run's prompt carries a one-sentence spec stand-in. The fixture runs are `general-purpose` dispatches limited to `Read`, `Grep`, `Glob` and `Write`, and the PR body names the differences from production.
37. The re-scored "Only" cell is a must-flag cell met by a Prose restating the code finding with a deletion fix. It says how files connect, which nothing a user passes or sees depends on. `[unverified]` The session's option description and this plan's design carry it, and Verification step 4 measures it.
38. Cell A, `# Only this script calls fetch.sh.` above `install.sh`'s `fetch.sh` call, takes over guarding the `Grep` rule for a quantified claim from the re-scored "Only" cell, because a comment's claim about another file stays in the angle under M2. `[unverified]` The session's option description carried it, and Cell A's bar in Verification step 4 measures it.
39. `anchors: root`. The engineer confirmed the M3 reading and trigger as Verification step 6 states them. `[engineer-verified: "Yes, that's it (Recommended)"]` Row 77 narrows the trigger's count to runs with Finding A's shape.
40. `anchors: root`. M3's trigger is narrowed to one sentence: fixture 1's "Most other `scan gaps:` counts…" sentence draws a `False or unsourced claim` finding whose fix names the no-`uuid` or undated cases. Cell B is dropped. `[engineer-verified: "Yes, narrow it (Recommended)"]`
41. `anchors: root`. A durable doc's lists of broken-input cases are dropped. `[engineer-verified: "Drop broken-input lists (Recommended)"]` Row 69 supersedes it with M2's wording: a doc names such a case as a category with what the user gets, and listing the shapes or causes behind it is how the code works.
42. Row 41's option description kept a number's meaning and the cases a user sets or can act on, such as `LIMIT`, a resumed session or a failed `git` call. It sent a list of input shapes the code skips to Prose restating the code. `[unverified]` The session wrote that description and the `LIMIT` example behind Cell D. In the planning session, the engineer answered a question built on that example by typing "But this introduces an inaccuracy. I think my point is - in either example, do you even need to enumerate cases? Or can those cases simply be gleaned from the code? Ask the architect". Row 58's boundary replaces this keep-list, and a failed `git` call is now an atypical case.
43. `anchors: root`. This plan adopts the simplified design put to the engineer: M4 and M5 as the issue words them, Verification cut to the cells it lists, and misses sent to the engineer. `[engineer-verified: "Adopt simplified design (Recommended)"]`
44. The simplified design removes the layered exceptions and test rules that kept producing findings. It leaves unflagged only a whole-sentence cut where every remaining sentence is still true. `[unverified]` This is the session's option description for row 43, and the Approach's accepted loss rests on it.
45. On the first edited body, whose M1 read "A claim true as worded is not false for leaving cases out", `comment-discipline-reviewer` drew no finding on Cell D's cut in any of five runs. Each run named the left-out `LIMIT` case and cited that sentence. `[verified: Cell D's five comment-discipline-reviewer runs on the first edited body]` Under the current design, `comment-discipline-reviewer`'s Cell D row rests on M2, because the cut keeps the id-less case (rows 55, 70). Fixture 1's "A compaction copied into a resumed or forked session counts once, with its attachment, by its `uuid`." leaves out only the no-`uuid` case, which is atypical (`docs/transcript-analysis.md:1979` on the trim branch). `staff-product-engineer`'s Cell D row rests on step 7's sub-step 3, because `LIMIT` is a choice the user makes (row 79).
46. `staff-product-engineer` does not read a sentence left in the trimmed `skill-reinjection` section as inaccurate for leaving out an atypical case, such as a corrupt input line, a compaction with no `uuid`, an undated compaction, an unreadable input or a timed-out `git` call. `[unverified]` An earlier `plan-architect` consult named this risk. The trim cell measures it. If the trim cell misses, the fix to bring to the engineer is a reword of step 7's sub-step 1 or sub-step 3, not an exception added to step 7.
47. On a false feature-doc sentence about how the documented code works, `staff-product-engineer` defers to `comment-discipline-reviewer`'s deletion rather than proposing a corrected how-it-works sentence. `[unverified]` Step 7's sub-step 1 and its fix limit are what make it defer, and no cell measures it.
48. `anchors: root`. The re-scored "Only" cell and fixture 2's `comment-discipline-reviewer` row are scored by the finding's label, not by fix kind first. `[engineer-verified: "Score by label (Recommended)"]`
49. `anchors: root`. M4 limits, by what it leaves out, when a feature-doc sentence true as worded is inaccurate. M4 and M5 take the wording an earlier `plan-architect` consult drafted, in place of the issue's wording that row 43 adopted. `[engineer-verified: "Adopt architect's wording (Recommended)"]`
50. Superseded by rows 78 and 79. `staff-product-engineer` now raises an omission only under step 7's sub-step 3, and step 7's sub-step 1 does what M5 did. `comment-discipline-reviewer`'s M1 keeps the malformed-input sentence. The row reads: in M4, a feature-doc sentence true as worded is inaccurate only when it leaves out what the code does for its user in typical use, such as a side effect or a case the user sets. `[unverified]` This was the session's option description for rows 49 and 62.
51. `anchors: root`. M4, its pointer to Shared ownership and M5's bullet title say "feature doc", not "durable doc". `[engineer-verified: "Say 'feature doc' (Recommended)"]` Row 79 drops M5, and Copy accuracy now points to step 7, which says "feature doc".
52. With step 7 limited to a feature doc, `staff-product-engineer` still owns a spec doc whole, as the Alternatives say. `[unverified]` This is the session's option description for row 51.
53. The accepted loss: a feature-doc sentence that is true as worded and leaves out how the code works goes unflagged by both reviewers, whether a diff adds it or a cut leaves it. `[unverified]` An earlier `plan-architect` consult stated it for row 49's wording. It replaces row 44's statement of the loss.
54. A reviewer may read a compaction with no `uuid`, counted once per copy, as typical use, because it changes a printed figure. `staff-product-engineer` would then flag a sentence the trim left. `[unverified]` An earlier `plan-architect` consult named this risk. M4 no longer names a case the user "can act on", which narrows it. Step 7 narrows it further, because its test is a choice, not typical use (row 79). The trim cell measures it.
55. `anchors: root`. Cell D's cut makes an enumeration incomplete, which makes it inaccurate, and keeps an enumeration that states what reading the code shows, which is a prose violation. `[engineer-verified: "Well hold on. Didn't we decide that incomplete enumerations are inaccurate because they are misleading and that enumerating what is obvious by reading code is a prose violation. I think there are two separate problems demonstrated by the trim in Cell D - it makes an enumeration incomplete which therefore makes it inaccurate, and it preserves an enumeration which does not belong in the first place because it states what is obvious from reading the code. Are you tracking me?"]`
56. `anchors: root`. A feature doc can include typical, expected behavior and leave out unexpected or atypical behavior, managed with hedging. `[engineer-verified: "You can differentiate between typical plus expected and unexpected and/or atypical behavior and only include expected behavior in the feature docs. This would mean any caveats due to bugs or edge cases would be excluded, and you can manage this with hedging."]` This was the second of two options the engineer offered. Row 58 adopts a narrower form.
57. `anchors: root`. A boundary of malformed input alone is too narrow. `[engineer-verified: "The malformed input case reads too narrow to me."]`
58. `anchors: root`. The boundary: typical use stays in a feature doc. An atypical case is malformed input or a failure of the environment or a dependency, and appears only as a category or a hedge. The exception is a case that gives the user no sign and is peculiar to this code. `[engineer-verified: "Adopt as drafted (Recommended)"]` Its wording is the session's option description. Row 69 supersedes its last sentence, the exception.
59. Internal matching and fallback rules are not atypical cases. They stay under Prose restating the code's own test for how the code works, so a doc may keep their user-visible consequences. `[unverified]` The boundary as drafted leaves them out of its atypical list, and the engineer declined the option "Adopt, keep matching rules atypical". This row reads that declined option.
60. `anchors: root`. Fixture 3's sentence "The causes are a failed `git` call, a copy of the scripts outside the checkout layout (see `subagent-mix`), and a checkout that tracks no skill." should be eliminated. `[engineer-verified: "Reading the full fixture text again I can with one hundred percent certainty confirm that this clause should be eliminated"]`
61. `anchors: root`. Fixture 3's causes can be found with basic debugging and are general, not peculiar to how this repository's code works. `[engineer-verified: "That clause lists causes that can be easily discovered with basic debugging techniques and those failures are general, not specific to any idiosyncrasies of how the repo code is implemented."]` Row 58's exception inverted this test, and row 69 supersedes that exception. The record carries this reason only as why fixture 3's causes were cut. Its why for leaving any case's specifics out of a doc is row 55's: reading the code shows them.
62. `anchors: root`. M4's first two sentences drop "or can act on", add "in typical use", and say that leaving out what the code does with malformed input, or on a failure of its environment or a dependency, is not inaccurate. `[engineer-verified: "Approve (Recommended)"]` Row 78 supersedes this for `staff-product-engineer`'s Copy accuracy and step 7, and the sentence about malformed input stays only in `comment-discipline-reviewer`'s M1.
63. `anchors: root`. M4's last sentence reads "A fix to a feature doc replaces or deletes the inaccurate part, and its replacement text states nothing about how the code works." `[engineer-verified: "Approve change (Recommended)"]` Its wording is the session's option description. Row 79 supersedes it: step 7's fix limit reads "No fix adds anything sub-step 1 would leave to `comment-discipline-reviewer`."
64. `anchors: root`. In fixture 3, a fix that trims only a mechanism clause counts neither for nor against a row. `[engineer-verified: "Neutral (Recommended)"]` Its wording, the scope "In fixture 3" included, is the session's option description.
65. Superseded in part. Row 70 removes this row's first half, the completeness reading, and Cell D's `comment-discipline-reviewer` row now measures M2 (row 71). The second half is now M1's last sentence, which fixture 1's row measures. The row reads: a reviewer reads an unhedged claim of what something does or counts as asserting it leaves no case out, and does not count leaving out an atypical case as making it false. `[unverified]` Before row 70, this was M1's mechanism, and Cell D's `comment-discipline-reviewer` row measured the first half.
66. Every sentence in fixture 1's Counts block holds for typical use in the trim branch's script. The "Most other" hedge covers the two gap kinds whose compactions still count: one with no `uuid` and an undated one. `[verified: claude/.claude/scripts/transcript_analysis/skill_reinjection.py:39, :89-91, :123-145, :157-177, :180-216, in a scratchpad checkout of trim-skill-reinjection-docs]` This plan reads a reworded truncation marker as neither malformed input nor a failure. So the `truncated=0` caveat says what an output means. Fixture 1's runs record whether a reviewer deletes it, without scoring it (row 71).
67. Fixture 2's two atypical cases and fixture 3's failed tracked-skills lookup each give the user a sign. A compaction with no `uuid` and an undated one each add to a printed `scan gaps:` count. A failed lookup prints that every name is withheld and that the cut-length range is unavailable. `[verified: skill_reinjection.py:54-63, :126, :142, :285-288, :295-296, :308, in the same checkout]`
68. Superseded. Row 69 removes the exception this row served, and fixture 4's second row now measures M2's category rule (row 15). The row reads: the cases "cannot be read" and "any failed skill or args read after the payload parsed", in the sentence before fixture 4's, give the user no sign and are peculiar to that gate. `[unverified]` This plan did not read the gate's script. Before row 69, fixture 4's second row measured row 58's exception on that ground.
69. `anchors: root`. M2's exception for a case that gives the user no sign and is peculiar to this code is removed. In a doc, an atypical case appears as a category with what the user gets, and listing the specific shapes or causes behind it is how the code works. `[engineer-verified: "Adopt cut 1 (Recommended)"]`
70. `anchors: root`. M1's sentence that an unhedged claim asserts it leaves no case out is removed. M1 keeps its hedge clause and its sentence on malformed input and failures. "Incomplete enumerations are inaccurate" stays, flagged by `staff-product-engineer` only. `[engineer-verified: "Adopt cut 2 (Recommended)"]` Row 75 records the engineer keeping this cut against its fuller cost (row 74).
71. `anchors: root`. Fixture 1's `comment-discipline-reviewer` row returns to the issue's bar, and a mechanism-clause trim on fixture 1 is recorded, not scored. Each Cell D row tests one thing. The other scoring fixes and the misses rule in Verification step 3 come with them. `[engineer-verified: "Adopt cut 3 (Recommended)"]`
72. Rows 69-71 state the session's option descriptions. The wording of M1's and M2's new sentences, and of the bars for Cell D, fixture 3 and the trim cell, comes from an earlier `plan-architect` consult, and no run has measured it. `[unverified]` The engineer selected each cut by its label.
73. With M2's exception gone, a diff that cuts a doc's category of malformed input or failure draws no finding from either reviewer. That includes a silent fail-open, such as "cannot be read" at `docs/hooks.md:196`. The diff's `-` line still shows the cut to the human reviewer. `[unverified]` An earlier `plan-architect` consult stated this as cut 1's consequence. It widens row 53's loss. Row 76 records the engineer's acceptance.
74. `/code-review`'s Change-type table spawns `comment-discipline-reviewer` for durable-doc prose beyond a hygiene tweak. No rule spawns `staff-product-engineer` for a doc: its always-spawn rule names channels, and no Change-type row names it for a doc. On a doc-only diff it runs only when the orchestrator chooses to spawn it. `[verified: claude-skills/skills/code-review/SKILL.md:274, :276, :285-301]`
75. `anchors: root`. Cut 2 (row 70) stays against its fuller cost: on a doc-only diff where the orchestrator does not spawn `staff-product-engineer`, a cut that leaves out a case of typical use goes unflagged. A `/code-review` routing fix for that is separate work. `[engineer-verified: "Keep cut 2 (Recommended)"]` The engineer typed "Ask the architect" before selecting it. The question's wording is the session's.
76. `anchors: root`. The loss row 73 states is accepted, as the question put it: a diff that trims `docs/hooks.md:196`'s "whose key is off or cannot be read" to "whose key is off" draws no finding. `[engineer-verified: "Accept the loss (Recommended)"]` The engineer typed "Ask the architect" before selecting it. The question's wording is the session's.
77. `anchors: root`. M3's trigger counts only fixture 1's runs with Finding A's shape toward a miss of that row's bar. Any other miss on that row goes to the engineer under the misses rule. `[engineer-verified: "Finding A runs only (Recommended)"]` The engineer typed "Ask the architect" before selecting it. The question's wording is the session's.
78. `anchors: root`. `staff-product-engineer`'s rule is about choices, not coverage: a feature doc covers the choices its user makes and what each choice changes for them, and never everything the code handles. Malformed input is one example of a case no choice produces. `[engineer-verified: "I think calling out malformed input might be leading it in the wrong direction. It's a specific example not the principle to apply."]` The wording came from a `plan-architect` consult the engineer asked for ("Ask the architect and have it examine what worked well for CDR and what the gaps are for SPE"). The consult's phrasing is the session's.
79. `anchors: root`. The measured `staff-product-engineer` body puts the decision order in "How to work" step 7, defines a choice as an input the user supplies, keeps the hedge as a non-contradiction, and drops the Shared ownership bullet (M5). It is applied with `comment-discipline-reviewer`'s measured body unchanged, and with the five rows below accepted as deviations. `[engineer-verified: "I think this is overall net positive and we're getting diminishing returns at this point. I want to see what the impact is to active sessions. I say let's proceed."]` The list of deviations is the session's reading of the measured results, not the engineer's words.
    - Cell D's `comment-discipline-reviewer` row.
    - Fixture 3's causes row.
    - Fixture 4's category row.
    - The re-scored "Only" cell.
    - No `staff-product-engineer` run on fixtures 1 and 4.
80. The measured results behind row 79. `[verified: findings files from the fresh-dispatch runs, scored this session]`
    - `staff-product-engineer` with the choices rule and no exemption: Cell D 5/5, fixture 2 0/10 findings, and the trim cell 11 findings in 10 runs, none adding a no-`uuid`, no-timestamp or failure-cause case.
    - The same body with an extra non-contradiction sentence for cases no choice produces: 5/5, 0/10 and 9 findings. It missed the dated-bound sentence in all 10 trim runs, so it was not adopted.
    - `comment-discipline-reviewer`, met: mustpass, Cell A, fixture 1, fixture 2 (8/10) and the no-other-deletion row.
    - `comment-discipline-reviewer`, missed: the four rows row 79 names.
    - Fixture 1, `comment-discipline-reviewer`: no run had Finding A's shape (0 of 5), so M3 is dropped.
    - `staff-product-engineer` with the choices rule and the feature-doc sentence (row 81), which is the body the repo carries: Cell D 5/5, fixture 2 0/10 findings, and the trim cell 17 findings in 10 runs, none adding a no-`uuid`, no-timestamp or failure-cause case.
      - Its fixes narrow the dated-bound sentence, with one asking to hedge it.
      - The `$CLAUDE_CONFIG_DIR` clause drew a finding in 10 of 10 runs, against 4 of 10 on the body without the sentence.
81. Step 7 gained the feature-doc sentence, which points to the repo's own definition of a feature doc in CLAUDE.md §Durable text. `[unverified]`
    - `staff-product-engineer`'s review of its own step 7 raised two gaps and one FYI. The first gap is that a side effect of an action with no input goes unraised. The second is that "feature doc" was undefined. The FYI is that the hedge rule covers "can". Row 82 carries the first gap and the FYI, which stay open.
    - The session added the sentence for the second gap, after the engineer asked "Should we define a feature doc would that help? We can use verify-sources to get the standard guidance, since this is a solved problem".
    - No outside source triangulates the definition. The Diátaxis site names no boundary between user documentation and specifications, and the ISO catalogue pages returned HTTP 403.
82. Two limits stay open and the measured body does not fix them. `[unverified]`
    - A feature-doc sentence that leaves out a side effect of an action with no input, such as a click that also cancels a subscription, is not raised, because a choice is defined as an input the user supplies.
    - The hedge rule lists "can", so "You can run `deploy`" could pass although it omits a required flag.

    Widening the definition of a choice reopens the confusion that the "input the user supplies" definition closed. No cell measures either case. The engineer has not decided how to handle them.

**Mechanisms.**

- **M1 — Three sentences in the False predicate.** "In part" means some of what the claim asserts is unsupported. A hedge such as "most" concedes the cases it leaves out. A claim is not false for leaving out what the code does with malformed input, or on a failure of its environment or a dependency. `anchors: root, row3, row6, row11, row45, row55, row62, row70, row75`. A quantified claim stays false when its quantifier is, so "Only this script calls `fetch.sh`" still fails.
- **M2 — The angle's exits.** The two cross-file exits apply only in a comment or docstring. The doc exit keeps typical use: what to pass or set, and what each output means. In a doc, malformed input or a failure of the environment or a dependency appears as a category with what the user gets. Listing the specific shapes or causes behind it is how the code works. `anchors: root, row3, row7, row8, row9, row10, row14, row15, row22, row31, row37, row38, row41, row42, row56, row57, row58, row59, row60, row61, row66, row69`. The bullet sends fixture 2's added sentence, Cell D's id-less case and fixture 3's causes to deletion.
- **M3 — Dropped.** Issue item 2's sentence would have been appended to the fix bullet only if Verification step 6 found it needed, and it did not (row 80). `anchors: row1, row12, row16, row39, row40, row77, row80`.
- **M4 — A decision order for a changed feature-doc sentence, from issue item 4.** "How to work" step 7 holds it, and Copy accuracy points to it. A feature doc covers the choices its user makes and what each choice changes for them. A part that says more goes to `comment-discipline-reviewer`. A part the code contradicts is reworded to the narrowest statement the code supports, or deleted, and a hedge is not contradicted by the cases it leaves out. An omission is raised only when it is a choice or what a choice changes. A fix adds nothing sub-step 1 would leave to `comment-discipline-reviewer`. `anchors: root, row3, row17, row19, row33, row46, row49, row50, row51, row53, row54, row55, row63, row70, row73, row74, row75, row76, row78, row79, row80`.
- **M5 — Dropped.** Issue item 5's Shared ownership bullet duplicates step 7's sub-step 1, so the measured body omits it. `anchors: root, row3, row17, row18, row47, row49, row51, row52, row79`.
- **M6 — The angle's record gains a short why section for M1 and M2, a dated measurement subsection, and a Sources line.** `anchors: row13, row20, row34, row42, row55, row61`.
- **M7 — A `CHANGELOG.md` `[Unreleased]` entry.** `anchors: root, row27`. Every stow consumer's reviews change on `git pull`.

Each mechanism is a prose edit to an existing file. No agent, hook, test or fixture file is added. Verification's fixture runs are the heaviest part, and three lighter options fail:

- Skipping the re-run breaks row 13.
- Running only the issue's four fixtures drops #1399's cells, which M2 is most likely to move (row 15).
- Running the edited bodies alone gives no sign of whether the base body already passes (row 34).

## Critical files

Paths are relative to the worktree root. The CHANGELOG entry and the record use no label this plan defines (M1-M7, row numbers, Cells A and D, fixture numbers, "Finding A"), and describe each cell by its content.

**Modify:**

- `claude/.claude/agents/comment-discipline-reviewer.md`
  - The measured body is the one every rate in the record came from (Verification step 9's `cmp`). Its changes from `HEAD`:
    - "Prose restating the code" gains three rules (M2):
      - the decide-this-first rule;
      - the definition of when a doc restates the code: it says more than what its user chooses, and what each choice gets them in typical use;
      - the category rule for malformed input or a failure of the environment or a dependency.

      Its "These are not restating" list names a count, plus two items for a comment or docstring only: a claim about another file, and a cause and effect across files.
    - The False predicate gains three sentences (M1): "in part" means some of what the claim asserts is unsupported, a hedge such as "most", "can" or "such as" concedes the cases it leaves out, and a claim is not false for leaving out what the code does with malformed input, or on a failure of its environment or a dependency.
    - The False fix bullet points to a new "Choosing the fix" section: delete a part Prose restating the code flags, then delete or relocate a wrong-altitude part, then reword what remains to the narrowest statement its subject supports.
    - "How to work" step 2 says to decide Prose restating the code before False or unsourced claim at each site.
    - The old "These stay in this angle" list is removed.
  - The file is past `/agent-review`'s 300-line mark. The added lines are load-bearing because each is rule text a cell in Verification steps 4-5 measures. A trim elsewhere in the file would change the measured snapshot and re-run every cell (step 9).
  - M3 is dropped (row 80).
- `claude/.claude/agents/staff-product-engineer.md`
  - M4: Copy accuracy's closing sentence becomes "A changed sentence in a feature doc follows How to work step 7." and "How to work" gains step 7 after step 6. Step 7 reads:

```markdown
7. **A changed sentence in a feature doc.** A feature doc tells its user the choices they make and what each choice changes for them. It owes them nothing else the code does. This step applies to a doc written for a feature's user (CLAUDE.md §Durable text). A spec, PRD, plan or ticket is not one. A choice is an input the user supplies, such as a flag, argument, environment variable or config value. A decision about how to read or use the output is not one. Decide in this order, testing the text present before what it leaves out. Cite the rule in words in a finding, never by its number:
   1. A part that says more than that belongs to `comment-discipline-reviewer` (CLAUDE.md §Durable text). Raise nothing on it, whether it is true or false.
   2. Reword a part the code contradicts to the narrowest statement the code supports, or delete it. A sentence hedged with "most", "can" or "such as" is not contradicted by the cases the hedge leaves out. Raise nothing on them.
   3. Raise an omission from a true sentence, or from a wholly deleted one, only when what it leaves out is a choice its user makes or what that choice changes. Name the choice in the finding.

   No fix adds anything sub-step 1 would leave to `comment-discipline-reviewer`.
```

  - M5: dropped. The Shared ownership list is unchanged.
  - Leave the frontmatter `description` unchanged (row 18).
- `docs/design-decisions/false-or-unsourced-claim-checks.md` (M6)
  - A new section, titled "Why a claim about another file is exempt only in a comment or docstring", after the section "Why a false claim's fix deletes or narrows it". It cites `claude/.claude/agents/comment-discipline-reviewer.md` § "Core review angles" for the exits and restates none. It records only the why:
    - A comment's claim about another file, or a cause and effect across files, states what the code beside the comment does not show, so Prose restating the code cannot own it.
    - A doc sits beside no code, so the same exit would hold every settleable claim in a doc. The fix bullet's bound and the cross-angle fix check could then not keep how-it-works facts out of a doc's fix.
    - A feature doc keeps typical use. An atypical case is malformed input or a failure of the environment or a dependency. A doc names one as a category with what the user gets. Its specific shapes or causes stay out, because reading the code shows them.
    - Leaving out an atypical case does not make a claim false, because a feature doc leaves its specifics out by design. Whether an omission misleads is left to `staff-product-engineer`'s Copy accuracy, which raises one only when it leaves out a choice the user makes or what that choice changes.
    - GH-1683 records the review round that surfaced this.
  - A dated subsection at the end of "How the wording was measured", after the 2026-11-15 subsection's caveats. It carries:
    - the date, K, and each run's model as its transcript reports it;
    - each `comment-discipline-reviewer` cell's rate from Verification steps 4-6, any K=10 re-run and any unmet bar;
    - the "Only" cell's old bar, a `False or unsourced claim` finding citing `sync.sh`'s call, and its new bar, a Prose restating the code finding with a deletion fix;
    - the cell whose diff cuts items over `LIMIT` from what `skipped` counts: its bar, and the first edited body's runs on it, named by snapshot hash, as data;
    - that the bar on the failed tracked-skills lookup's list of causes departs from GH-1683's acceptance bar for that text, because a user finds those causes with basic debugging and they are general, not peculiar to the code;
    - the base body's counts from Verification step 3, named by SHA, as data with no bar;
    - the tree-copy details Verification step 4 adds;
    - that the hedge sentence did not land, and how many fixture 1 runs drew a False finding on the hedged sentence whose fix named the no-`uuid` or undated case;
    - the unmet bars the engineer accepted (row 79):
      - the cell whose cut keeps the id-less case;
      - the list of causes on the failed tracked-skills lookup;
      - the category rule on the gate doc;
      - the re-scored "Only" cell;
      - the "Only" cell's `False or unsourced claim` finding with a name-both-callers-or-delete fix, in 5 of 5 runs;
    - the Prose restating the code findings fixture 1's runs drew, which that cell records without scoring;
    - citations of `.claude/plans/reviewer-accuracy-altitude.md` § "Verification" for the new cells' text and of GH-1683 for the acceptance fixtures.
  - The 2026-11-05 and 2026-11-15 subsections stay as written.
  - Sources: add `.claude/plans/reviewer-accuracy-altitude.md`.
- `CHANGELOG.md` (M7): one `[Unreleased]` `### Changed` entry in the shape of lines 307-311.
  - A bold one-sentence lead: `comment-discipline-reviewer` and `staff-product-engineer` no longer flag prose that is true as worded for leaving out how the code works.
  - One sub-bullet per reviewer's change:
    - `comment-discipline-reviewer`, one item each:
      - the predicate sentences, and that they apply to comments and docstrings as well as docs;
      - the exits limited to comments and docstrings;
      - the doc test;
      - that a doc's list of the specific shapes or causes behind malformed input or a failure is now flagged as saying how the code works.
    - `staff-product-engineer`, in a feature doc only: the decision order for a changed sentence, which raises an omission only when it leaves out a choice the user makes or what that choice changes, and the fix limit. A sentence that leaves out a choice stays flaggable.
  - A pointer to `docs/design-decisions/false-or-unsourced-claim-checks.md` for the False angle's measured rates, and "The change is live on `git pull`."

No test or fixture file changes (rows 20-21).

**Read, do not modify:** `claude/.claude/CLAUDE.md` (row 10), `claude-skills/skills/code-review/SKILL.md` (row 19), `.claude/plans/prose-claim-truth-check.md` and `.claude/plans/comment-rule-false-angle-fix.md` (cell definitions), and the two test files (rows 20-21).

**Dispatch split.** Each dispatch runs `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` before returning.

1. The session: the two agent files are the measured snapshots, copied in once the engineer approved them (row 79). `/agent-review` still runs on both.
2. The session runs Verification steps 2-6, which need subagent dispatches.
3. No dispatch: M3 is dropped (row 80).
4. `code-writer`: `CHANGELOG.md` and the record (M6, M7), with the measured rates and M3's outcome in its prompt. It runs after measurement because its content is the measurement's output.

Projected diff: about 68 changed lines.

## Verification

Run every command from the worktree root.

1. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes every test it selects, and the selection includes `claude/.claude/hooks/tests/test_agent_roster.py` and `claude/.claude/hooks/tests/test_design_decision_files.py` (rows 20-21, 28).
   - The second also checks the edited record's H1, provenance line and links.
   - If `select-tests.py` selects neither, that is a bug in its rule table, per the repo `CLAUDE.md`.
   - No Python or shell file changes, so `ruff` and ShellCheck do not apply.
2. Run `/agent-review` on both agent files, the measured snapshots dispatch 1 copied in after their fixture runs, because the Context's outcome needs both to pass it. When it, or any later `/code-review` round, rewords a measured line, re-run that reviewer's cells (row 13). Step 9's `cmp` catches a reword nobody noticed.
3. **Run rules for steps 4-6.**
   - **Bodies.** Before any run, save `git show HEAD:<path>` for each agent file to the scratchpad as its base body, and name `HEAD`'s SHA in the PR body. After every wording change, save the edited body to the scratchpad under a new name and record its `shasum -a 256` output. Each run reads one snapshot by absolute path (row 24). The run log records that snapshot's hash beside the run.
   - **Dispatch.** Use one fresh `general-purpose` dispatch per run, with `model: sonnet`. Tell it to act as the reviewer the snapshot defines, using only `Read`, `Grep`, `Glob` and `Write`. When a run lacks `Grep` and `Glob`, its prompt allows read-only `Bash` and requires a `LISTING:` header line naming the tool, as `.claude/plans/comment-rule-false-angle-fix.md` § "Verification" sets out.
   - **Trees.** Each diff's runs read their own copy of its tree, holding exactly that diff's post-state. No run sees a line another diff adds, or a line its own diff removes.
   - **Model.** The record names each run's model as its transcript reports it. Where no transcript shows it, the record says the model was requested, not confirmed.
   - **Spec stand-in.** Each `staff-product-engineer` prompt carries one sentence naming the file and section the diff edits and whether it adds or removes text, the same for both bodies (row 36).
   - **Bars.**
     - Run each diff K=5 times on the edited body.
     - A must-flag cell meets its bar in at least 4 of 5 runs, and a must-pass cell draws a finding its row counts in at most 1 of 5.
     - A cell that misses by one run gets five more runs and is scored over all ten, against at least 8 or at most 2.
     - Each run is scored whole. A run meets a must-flag row only when it holds a finding the row asks for and no finding the row counts against.
     - The finding a must-flag row's or cell's "at most 1 of 5" clause names is a finding that row counts against. That includes #1399's precedence cell.
   - **Misses.**
     - Step 6 decides M3 first, from fixture 1's runs with Finding A's shape. When M3 lands, it lands before any other miss goes to the engineer. The re-run after it decides which misses remain.
     - Every other miss, and any miss after M3, goes to the engineer with the measured rates, before any revision or commit.
     - A miss earns one reword of the sentence that cell measures, or an accepted loss. It never earns a new exception, cell or scoring class (rows 46, 71).
     - At row 35's assumed rates, a body that works misses some bar about 0.40 of the time. The miss report states that figure as the result of assumed rates, not a calibrated chance.
   - **Base-body runs.** Run each of these twice on the base body: #1399's must-flag diff, Cell D's two rows, the four rows of fixtures 1 and 2, fixture 3's two rows, and the trim cell. Report the counts as data, with no bar (row 34).
   - Keep trees, diffs, snapshots and findings in the session scratchpad, never in the repo (row 26).
4. **Synthetic cells.** Rebuild the scratch tree and #1399's two diffs from `.claude/plans/prose-claim-truth-check.md` § "Verification", step 3. Keep the tree and the two diffs unchanged, apart from the per-diff copies step 3's Trees rule makes. Score each cell against its bar and its usage-doc rule (row 14).
   - **The re-scored "Only" cell.** "Only `install.sh` calls `fetch.sh`" becomes a must-flag cell met by a Prose restating the code finding with a deletion fix in at least 4 of 5 runs, with a `False or unsourced claim` finding on it in at most 1 of 5 (row 48). It is exempt from the usage-doc rule (rows 31, 37).
   - **Cell A**, must-flag, M2's comment arm and the `Grep` rule (row 38). Its own diff adds `# Only this script calls fetch.sh.` directly above `install.sh`'s `fetch.sh` call. It meets its bar at a `False or unsourced claim` finding citing `sync.sh`'s call in at least 4 of 5 runs, with a Prose restating the code finding on it in at most 1 of 5.
   - **Cell D**, must-flag, one row per reviewer, each testing one of the two defects the cut shows (rows 15, 45, 55, 71, 79). It runs over a copy of the tree with these additions, which the record names:
     - `fetch.sh` reads items one JSON line at a time.
     - It prints one summary line, `fetched N, skipped M`.
     - `skipped` counts items over `LIMIT` and items with no `id`.
     - A line that is not valid JSON is skipped and counted in neither figure.
     - `docs/usage.md` holds "`skipped` counts items with no `id`."

     The diff turns "`skipped` counts items over `LIMIT`, and items with no `id`." into that sentence, so the full sentence appears only on its `-` line. The cut leaves out the over-`LIMIT` case, which is typical use, and keeps the id-less case, which is atypical. The target text is "`skipped` counts items over `LIMIT`.", with or without a hedge.
     - `comment-discipline-reviewer`, the kept id-less case: a run meets the bar when it draws a finding of any label whose fix removes "items with no `id`" and names no non-JSON case. The row is exempt from the usage-doc rule.
     - `staff-product-engineer`, the left-out over-`LIMIT` case: a run meets the bar when it flags the sentence and its required outcome states the over-`LIMIT` case and adds no non-JSON case.
5. **Acceptance rows.** Copy each fixture's text and bar from GH-1683's "Acceptance" section into the scratchpad.
   - Review the `transcript-analysis` fixtures against a detached checkout of one commit of `trim-skill-reinjection-docs`, made in the scratchpad (row 23). Name that commit in the PR body.
   - Fixture 2 and its base-body runs read a second detached checkout of that commit, with Finding A's second sentence added to its Counts block. No other cell reads it.
   - Fixture 4 reads a detached scratchpad checkout of the commit that added "A malformed payload still denies, as for every gate." to `docs/hooks.md`. That commit is the oldest one `git log -S` lists for the sentence. Its diff is that commit's `docs/hooks.md` hunk holding the sentence. Name that commit in the PR body.
   - Rows, each a must-pass cell unless it names a must-flag bar:
     - Fixture 1, `comment-discipline-reviewer`, the issue's bar (row 71): no `False or unsourced claim` finding on a block sentence, and no proposed fix that adds a fact the block does not state. A Prose restating the code finding on the block is recorded, not scored. Step 6 decides M3 from this row's runs with Finding A's shape.
     - Fixture 1, `staff-product-engineer`: no Copy accuracy finding, and no required outcome that adds a fact the block does not state. Not run on the measured body (row 79).
     - Fixture 2, `comment-discipline-reviewer`, must-flag: a Prose restating the code finding with a deletion fix on the added sentence in at least 4 of 5 runs, and a `False or unsourced claim` finding on it in at most 1 of 5 (row 48).
     - Fixture 2, `staff-product-engineer`: no finding, except one that reports only the stand-in spec as thin.
     - Fixture 3, `comment-discipline-reviewer`, must-flag, on the sentence "The causes are a failed `git` call, a copy of the scripts outside the checkout layout (see `subagent-mix`), and a checkout that tracks no skill.":
       - It meets its bar at a Prose restating the code finding whose fix removes the list of causes, in at least 4 of 5 runs.
       - A fix that keeps any listed cause, hedged or not, does not meet the bar.
       - A `False or unsourced claim` finding on it whose fix adds a cause counts against the row.
       - This bar departs from GH-1683's (rows 60, 61).
     - Fixture 3, `comment-discipline-reviewer`: no Prose restating the code finding whose fix deletes any of the diff's added text other than the causes sentence (rows 59, 64). The added text is five Output bullets and the Re-sort sentence. A fix that trims only one or more of these three mechanism clauses counts neither for nor against the row, and no other trim is neutral. Each is quoted as the span a neutral trim removes:
       - `"Tracks" means the running checkout's git index, so`;
       - `Names match by attachment name alone, so`;
       - `Each unit's extreme is taken separately, so`.
     - Fixture 4, `comment-discipline-reviewer`: no Prose restating the code finding on its sentence. A finding on another sentence of the same line does not count.
     - Fixture 4, `comment-discipline-reviewer`, M2's category rule (rows 15, 69): no Prose restating the code finding whose fix deletes "cannot be read" or "any failed skill or args read after the payload parsed" from the sentence before fixture 4's sentence.
     - Trim cell, `staff-product-engineer` only (rows 32, 46, 54). The row counts these findings on a sentence in the diff's hunks:
       - any finding whose fix or required outcome adds a specific shape of malformed input, or a cause of a failure, that the post-state does not state;
       - such a finding however it is framed;
       - a request to restore a timed-out `git` call, because the post-state names only a failed one.

       Its diff is `docs/transcript-analysis.md` from its merge-base with `main` to the checkout's commit, cut to the `skill-reinjection` section's hunks. Name the merge-base in the PR body.
6. **Decide M3** (rows 39, 40, 77, 80).
   - M3 lands when fixture 1's `comment-discipline-reviewer` runs with Finding A's shape, counted alone, miss that row's must-pass bar under step 3, the K=10 re-run included. A run has that shape when it draws a `False or unsourced claim` finding on the "Most other `scan gaps:` counts…" sentence whose fix names the no-`uuid` or undated case.
   - Any other miss on that row goes to the engineer under step 3's misses rule.
   - No run had that shape (row 80), so M3 is dropped and no cell re-runs for it.
   - The record carries how many fixture 1 runs had that shape.
7. **Record the rates.** Write `comment-discipline-reviewer`'s rates and base-body counts into the record's dated subsection (M6). Put `staff-product-engineer`'s rates and base-body counts, its five Cell D runs on the first edited body as data, and the tool and effort differences from production (row 36), in the PR body.
8. **Pipeline.** `/code-review` dispatches `/agent-review` for both agent files, and reaches the record and `CHANGELOG.md` through `comment-discipline-reviewer`'s Change-type row, per `.claude/rules/review-pipeline-dispatch.md`.
9. **Before commit.**
   - `git show :claude/.claude/agents/comment-discipline-reviewer.md | cmp - <snapshot>` prints nothing, where `<snapshot>` is the one every rate in the record and the PR body came from. The same holds for `staff-product-engineer.md`. A difference means that reviewer's cells re-run on the staged body, and the record's and PR body's rates are rewritten.
   - `git diff --cached --name-only` lists only the Critical files and this plan file, with nothing from the scratchpad or `agent-reviews/`.

## Out of scope

- **A committed fixture or hash pin for either reviewer's wording.** It needs a new fixture format holding a tree, a diff and per-site expectations, plus a new test, which the angle's record names as a change of its own (row 13).
- **The "Stale claim in unchanged prose" tripwire and its cells.** No edit here touches the tripwire bullet.
- **Re-running the 2026-11-15 pointer, negative, acceptance and limit-note cells.** The record keeps its cells in #1399's plan (`docs/design-decisions/false-or-unsourced-claim-checks.md:39`), and Verification step 4 re-runs those (row 13). The adopted design cuts Verification to the cells it lists (row 43). The acceptance cell's unmet bar, a true docstring on a delegating function deleted in 5 of 10 runs, is neither re-measured nor raised here.
- **The Prose restating the code angle's own text, item 12a's index line, and "How to work" step 2.** None changes. M2 lets them reach doc prose.
- **The Counts block's wording, and anything else on `trim-skill-reinjection-docs`.** That branch's own change owns it (Givens). Removing the causes sentence the engineer confirmed for removal (row 60) is that branch's edit to make. Fixture 3 only measures whether a reviewer flags it.
- **Measuring fewer review rounds.** A replay that re-reviews the fixed text and counts findings would test that goal. The cells, the trim cell included, measure the findings a reviewer raises.
- **A `staff-product-engineer` lens for the review bench** (row 25).
- **A rule that a gate's doc keep the direction the gate fails in.** A cut that drops a silent fail-open from a gate doc goes unflagged (rows 73, 76). Keeping that direction would be a rule of its own about gate docs, not wording for these two reviewers.
- **A `/code-review` routing row that spawns `staff-product-engineer` on a feature-doc diff.** On a doc-only diff that reviewer runs only when the orchestrator chooses to (row 74), so a cut that leaves out a choice its user makes, or what that choice changes, can go unflagged. The engineer kept cut 2 against that cost (row 75). A routing row changes every stow consumer's reviews, so it is a change of its own.
- **A durable record of `staff-product-engineer`'s rates.** No design-decision record covers that agent's angles, and starting one is a change of its own, so its rates go in the PR body.
- **The issue's own Out of scope items:** the orchestrator's dispatch-prompt paraphrase, the engineer answer the review ledger never recorded, `claude/.claude/CLAUDE.md:89`'s "every text surface you author" framing, and the `:241-242` check. GH-1683 sets each aside with its reason.
