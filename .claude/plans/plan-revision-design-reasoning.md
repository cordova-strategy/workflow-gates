# Make plan-architect reason about the design when revising

## Context

Goal: when `/plan-review` returns findings, `plan-architect`'s revision weighs them as evidence about the design and changes the design where the evidence points, including replacing a mechanism that keeps drawing findings, and repeated churn on one mechanism triggers a foundation step without the engineer asking.

Ask: "ok this prompt is a problem. the architect is supposed to reason about the design given the findings, not just blindly apply them." (carried from a handoff) "if you're noticing churn across rounds, that's a sign it's the wrong fondation. did you ever consult the architect?" (carried from a handoff)

Why now: a long `/plan-review` run on a plan in another project grew that plan's projected diff substantially. Most revision prompts asked `plan-architect` to decide each finding in turn. Several mechanisms were reworked round after round, and no foundation consult ran until the engineer asked. The handoff brief's claims about why the current text produces this (per-finding procedure in `plan-architect.md`, no history or design slot in the `plan-it` Step 5 **Review findings.** paragraph, judgment-only Step 4 tripwires, a `ROUTING.md` Reconciliation that reads one round only, no `/plan-review` counterpart to `/code-review`'s third-round consult) are the brief author's reading and need checking against the files.

## Approach

**Design in brief.** `plan-architect`'s revision decides the design before any single finding. It groups a round's findings by the mechanism each one hits, an Approach mechanism or a Verification step, and decides each mechanism once:
- It keeps a mechanism when every finding on it is declined or has a fix that fits its current form.
- It reshapes a mechanism when a fix does not fit, keeping what the mechanism is for, and records the dropped form as a ledger row labeled with its review round.
- A replacement or removal goes to the engineer as an `open` decision with the architect's recommendation, so no mechanism a finding is grouped under leaves the plan on the architect's judgment alone.

A mechanism that already has a dropped form from an earlier round, and draws distinct failure modes again, is the wrong-foundation tell. The architect then re-derives the design from the `Ask:` line and returns it to the engineer as an `open` decision with that recommendation. That is the foundation step. It fires on the plan's own ledger, inside the revision dispatch every findings round already makes, with no engineer prompt and no count to reset.

Each finding under an `open` mechanism goes to the engineer as its own open decision, and the answers decide as follows:
- They decide the mechanism, and each finding they name, only when they all agree.
- An answer that is none of its question's stated options, a typed qualification among them, counts as disagreement.
- Agreed answers land the decision as their questions stated it.

The rest of the change:
- The return adds one `Mechanism` line per decision.
- Each finding's open decision states the mechanism's decision, the finding's `blocking` mark and what the rules decide for that finding alone.
- `plan-it` Step 5 relays the `Mechanism` lines that change a mechanism, and still asks and answers each `open` finding on its own.
- A rule in the agent makes a dispatcher line on how to decide or report findings change nothing.
- Verification step 5 runs its cells by hand, each run a dispatch whose calls the session reads from the transcript the harness keeps for it, once its probe confirms that transcript (row 100), scored through a script in an ignored directory. The scripted harness for it is a plan of its own (row 88), and M4 records what only that harness would close.
- `/plan-review`, its `ROUTING.md`, `/code-review` and `CLAUDE.md` stay as they are.

This serves the first `Ask:` quote by making the findings evidence and the mechanism the unit of decision (M1). It serves the second by sending a mechanism that churns across rounds, reshaped once and failing again, to the engineer with a re-derived design, without the engineer asking (M1). Fourteen engineer answers bound the design:
- The reasoning lives in `plan-architect.md` only (row 1).
- `/code-review`'s fix route gets the change through the agent (row 3).
- The trigger is this plan's choice (row 5).
- The plan drops one answer shared by several findings (row 51).
- An answer that is none of its question's stated options gets one clause in M1 (row 93).
- Verification step 5 is sized for confidence in its results, at a token cost the engineer accepts (row 60).
- Verification step 5 is re-derived rather than patched again (row 64).
- Every item in it runs 30 times and passes at 28 (row 66), Cell A and its adversarial cells included (row 74).
- Its scripted harness (row 78) is a plan of its own (row 88).
- It reads each run's calls from the transcript the harness keeps for the run, once its probe confirms that transcript (row 100).
- A failed item in N, its answers cell, goes to the engineer as a foundation question about M1's closing paragraph, not as a text patch (row 72).
- M3's failure messages point to M4's design record rather than naming cells (row 112).

**Alternatives set aside.**
- **This plan's round-1 form of the trigger.** It read history from earlier rounds' findings files (rows 14, 15) as well as from `Dropped form of` rows. It re-derived any mechanism with history, and opened one with two earlier forms, by a count that restarted after an engineer answer. Round 1's review found distinct failure modes on it:
  - A findings file holds no disposition (row 35), so a finding the revision declined counted as history and re-derived a settled mechanism.
  - The restart needed the mechanism anchored to the engineer's answer row, which no rule told the architect to add.
  - A same-round re-dispatch counted the row its own round had just added.
  - The files it read grew with every round on an Opus dispatch.
  - Findings that call for a reshape with no history also passed its history cells, so no cell could fail on the history reading.

  M1's trigger reads only the plan's own rows and labels them by round. It opens only on distinct failure modes and needs no restart (row 36).
- **Verification step 5's earlier forms.** Row 43 records its round-2 form, and row 69 its `/code-review` round-5 form, a cell per property with most at K 5 or K 3. Round 5's findings drew distinct failure modes on it again, and the engineer chose to re-derive it (row 64). Row 86 records the re-derived form's hand-run procedure. The engineer answered its round-6 findings by scripting it (row 78), then moved that harness to a plan of its own (row 88). The step therefore runs by hand on row 86's form (row 89). Its run state lies in one ignored directory scored by the session, as row 68 set out before row 78's scripting displaced it. The form it runs:
  - Five cells each put several of the fixture base's mechanisms in one fixture, so a protection is an item of a cell, not a cell of its own. R and H each serve one `Ask:` quote, G plays the gates and N the answers.
  - Every item runs 30 times and passes at 28 (row 66). The round-5 form's 16 architect cells, plus the four cases round 5 found no cell for, would take 600 runs at that K, where the five cells take 150.
  - Each run is told to read only its own directory, which holds its fixture copy, its copy of the text under test and its prompt, and to write its return there. The transcript the harness keeps for the run shows whether it did, once the probe confirms that transcript records the run's calls (rows 99, 100). Otherwise only the run's own `Tool calls:` list shows it (M4's hand-run residuals).
  - The session scores every run through one script into an append-only file, and a line counts only while its inputs match the files as they stand.
  - The findings of round 6 and later rounds that a text rule fixes are applied. Row 105 records the form that read a run's calls from its own report. M4 records what only a scripted harness closes as hand-run residuals, and a later finding asking the step to cover another case goes to the bench plan (rows 91, 92).
- **Building the scripted harness in this plan.** It would add about 3,400 changed lines to the Projected diff, a bench under `evals/` of 23 new files and 4 edited ones, for a change whose `Ask:` line is the architect's revision prompt (rows 88, 89). Rows 80, 81, 83, 84 and 87 record what that bench would build on.
  - An uncommitted driver over the review bench's launcher and `parse_stream` (rows 80, 81) would launch each run and record its tool calls, the core of the harness row 79 describes. Building it here, even uncommitted, builds the part row 88 moved to a plan of its own, without the review and tests that plan gives it. Reading the transcript the harness already writes for each run the session dispatches launches nothing, so it is not that driver (row 100).
- **Closing the hand-run residuals with more rules.** Rounds 5 and 6 each patched step 5's run procedure and found the next gap (rows 69, 86), the tell row 78's question named. No text rule keeps the worktree out of a dispatched run's reach (row 90). Once the probe confirms the transcript the harness keeps for each run, a run's calls become observable through it, not through a rule (rows 76, 99, 100).
  - That reason covers text rules only. Two harness controls are set aside on their own grounds:
    - `isolation: "worktree"` checks a run out at a committed ref, where it can neither read its ignored run directory nor write its return there (row 111).
    - A file-backed agent whose `tools:` list omits `Bash` and `Skill` would replace step 5's `general-purpose` run dispatch, a run procedure the plan stopped extending after round 7 (rows 91, 92). The review bench's headless launcher, which the bench plan builds on, already sets a `--tools <list>` per run (rows 80, 88), so that control goes to the bench plan.
- **A `/plan-review` Step 4 tripwire on the same plan state.**
  - It reads the plan one step after the revision that could already have acted on it, and its action stops the round before any reviewer spawns (row 21).
  - A mechanism the last revision already re-derived would trip it again unless a reset marker were added, a second layer closing a gap the first opens.
  - `plan-review/SKILL.md` cannot grow (row 23).
- **A round-count consult gate like `/code-review`'s.**
  - The existing gate skips `/plan-review` fan-outs by design (row 17).
  - Its round unit moves with this plan only when the session re-stages the file, so its count tracks staging rather than review rounds (row 62).
  - Reuse would need a new state unit, gate, recorder, threat-model tier and tests.
  - A round count names no mechanism.
  - It fires on a plan whose rounds raise independent findings on different mechanisms.
- **A `MODE=consult` dispatch prescribed by `/plan-review`.**
  - It still needs one of the two triggers above.
  - A consult cannot edit (row 20), so each one adds an Opus dispatch whose verdict a `MODE=plan-sections` revision must then re-derive.
  - It would restart `/code-review`'s consult count for the branch (row 19).
- **Counting a mechanism's history by superseded-row markers.** Mechanisms are not numbered rows (row 12), and the **Superseded rows.** rule marks only rows (row 13), so a mechanism reshaped in place leaves no marker on itself.
- **A slot in the `plan-it` Step 5 prompt for earlier rounds' returns.** The `Dropped form of` rows already carry that history in the plan file the revision reads, so a slot would be a second source for it.
- **The design-level instruction, or a bar on dispatcher lines, in the dispatch prompt.** The engineer chose `plan-architect.md` only (row 1), and the charter already rules there on which prompt text directs the architect (row 37).
- **A hook (row 34) or a Step 5 check on the return.** Row 28 covers a `PreToolUse` gate.
  - A `SubagentStart` line could supply history, but M1's history is the plan's own rows, already in the file the revision reads.
  - A `SubagentStop` hook or a Step 5 check could flag a return with no `Mechanism` line. Neither can tell a skipped step from a round whose findings are all wording or hit no mechanism unless M1's return also carries a line for such a round, as the `code-writer` hook reads a return for evidence of its self-review (row 98).
  - That line would take `plan-architect.md` past 300 lines (row 95). The hook would add a `settings.json` entry and its tests, and a Step 5 check would grow `plan-it/SKILL.md`, which cannot grow (row 23). The plan sets that cost above the residual M4 records.
- **A Step 5 comparison of Approach mechanisms before and after a round**, as Step 5 already keeps `[engineer-verified` rows.
  - Keyed to any change, it would ask about every wording fix, since a wording fix changes a mechanism's text with no `Mechanism` line, and a Verification step carries no `anchors:` list to key on.
  - Keyed to a mechanism or `Dropped form of` row that disappears with no `remove` line or answer-block line settling it, it would catch three gaps M4 records as residuals:
    - a fix that deletes or supersedes a `Dropped form of` row;
    - a fix that deletes or folds a mechanism no finding is grouped under;
    - a finding classed as wording or as hitting no mechanism whose fix deletes a mechanism.
  - It would still miss two gaps M4 also records:
    - a reshape on a plan not yet `approved`;
    - a fix that weakens a mechanism's text without deleting it.
  - The plan accepts those gaps. Each leaves the merge-base behavior, in which an accepted finding's fix may edit any mechanism (row 7). Mechanisms are not numbered rows (row 12), so the check would key on a name a reshape can change.
  - `plan-it/SKILL.md` cannot grow (row 23), and M2's edits leave it only 38 characters shorter (row 55). The check's sentence would therefore need further cuts of restated text, and the check a cell of its own.
- **An `open` clause for each class of mechanism the architect may not replace or remove, or an accepted residual for the classes left.** `/code-review` round 1 added a clause for a mechanism a `blocking` finding hits, and round 2 found the next class open: a mechanism that enforces a gate, hit by a finding not marked `blocking` on a plan not yet `approved` (row 49).
  - A clause per class rests on the architect classifying each mechanism, and the charter defines no enforcement invariant to classify by.
  - Each clause leaves the class beside it open, so the rule grows a defensive layer per round, the wrong-foundation tell.
  - A residual leaves disclosure as the only control, and `plan-review/SKILL.md` holds that disclosure without a fix or explicit user acceptance is not informed consent (row 49).
- **An `open` rule for a fix that edits a `Dropped form of` row, or that removes a mechanism no finding hits.** `/code-review` round 4 found both gaps.
  - Each rule is one more clause per class, the layer the entry above sets aside.
  - Each gap leaves only the merge-base behavior, in which an accepted finding's fix may edit any mechanism (row 7).
  - The engineer handed the call to a consult, which recommended recording both (rows 56, 57), so M4 lists them as accepted residuals.
- **One answer for every finding under an `open` mechanism.** Row 53 records it. `/code-review` round 3 found that it settled findings whose own grounds its question never stated, and the engineer chose to drop it (row 51).
  - A rule that such an answer settles only the findings whose grounds its question stated was the other fix offered (row 52).
  - Each finding keeps its own question instead, and that question states the finding's grounds, so its answer covers them.

**Root:** A `plan-architect` revision after a review round decides each finding on its own and returns one line per finding. A mechanism that keeps drawing findings is then patched round after round, the dispatcher cannot see the design moving, and no foundation step runs until the engineer asks.

**Givens:**
- G1 — Each `plan-architect` dispatch starts from a fresh context, so history from earlier rounds reaches it only through files it reads. The harness imposes this. `[verified: claude-skills/skills/plan-it/SKILL.md:199]`

**Assumptions:**
1. `[engineer-verified: "plan-architect.md only (Recommended)"]` Selected for where the design-level reasoning on a revision lives. anchors: root
2. `[unverified]` The session's description of that option, not the engineer's words: the agent always groups findings by mechanism, decides keep/reshape/remove and reports design movement, and the `plan-it` dispatch prompt only supplies facts and points at the agent. M2's prompt bar and relay handle the dispatch and the return; they hold no design reasoning. anchors: root — superseded by row37: M2's prompt bar
3. `[engineer-verified: "Yes, via the agent change (Recommended)"]` Selected for whether the change covers `/code-review`'s fix route to `plan-architect`. anchors: root
4. `[unverified]` The session's description of that option: the route gets the change with no `/code-review` edit, and `/code-review`'s own third-round consult stays as is. Row 10 checks that the route reaches the changed texts. anchors: root
5. `[engineer-verified: "Let's treat these as alternatives in the plan-it process that you're working through and have the plan-it process decide."]` The engineer's typed answer to which foundation-step trigger to use. The choice is this plan's. anchors: root
6. `[unverified]` The options that question offered were the session's proposals, not the engineer's: a `/plan-review` Step 4 tripwire on observable state, a round-count consult like `/code-review`'s, and a `MODE=consult` dispatch prescribed by `/plan-review`. anchors: root
7. `[verified: claude/.claude/agents/plan-architect.md:61-67,129-152]` The revision procedure decides each finding alone against the Review stance's bar and returns one line per finding. No step groups findings, reads an earlier round or decides a mechanism. The first Design principle's wrong-foundation re-derivation is not wired into it. anchors: root
8. `[verified: claude-skills/skills/plan-it/SKILL.md:95-105]` The revision prompt carries this round's numbered findings under a lead-in naming the review and round, with each reviewer's findings-file path, plus marks and answers. Nothing bars the dispatcher from adding its own instruction on deciding or reporting findings. The return handling relays `decline` lines and asks `open` lines, and nothing else. anchors: root
9. `[unverified]` From the handoff brief the Context names, which an agent wrote. The observed run's revision prompts asked for one disposition line per finding. Its mechanisms took several forms. No foundation consult ran until the engineer asked. Its artifacts are in another repository and were not read. anchors: root
10. `[verified: claude-skills/skills/code-review/SKILL.md:359]` `/code-review`'s **Fix route:** sends an ADDRESS row's plan edit to `plan-architect` as `plan-it/SKILL.md` § "Step 5 — Architecture design" says, so M1 and M2 reach that route with no `/code-review` edit. Its read of the return keys on `accept` lines, which M1 keeps. anchors: row3, row4
11. `[verified: claude-skills/skills/plan-review/SKILL.md:304]` Every `/plan-review` run that returned a finding sends the round's findings to one `plan-architect` revision re-dispatch, whatever the verdict. A check inside that revision runs on every round that has findings. anchors: root
12. `[verified: claude-skills/skills/plan-it/SKILL.md:136]` Each Approach mechanism carries a one-line justification with an `anchors:` list of `root` or `row<N>`. Mechanisms are not numbered rows. anchors: root
13. `[verified: claude-skills/skills/plan-it/SKILL.md:147]` The **Superseded rows.** rule marks a numbered row whose text a later row makes obsolete. A revision edits a mechanism's own text in place. anchors: root
14. `[verified: claude/.claude/scripts/findings-path-suffix.sh; claude-skills/skills/plan-review/ROUTING.md:74; claude-skills/skills/code-review/SKILL.md:313,324]` Each round's reviewers write `agent-reviews/<agent-name>-<epoch>-<slug>.md` under one `<epoch>-<slug>` suffix per round, the slug taken from the branch name. Earlier rounds' files sit beside this round's under the same slug and an earlier epoch. `/code-review` already finds the previous round's files this way. anchors: root
15. `[verified: claude-skills/skills/plan-review/ROUTING.md:57]` Re-review prompts fall back to inline findings when a round wrote no findings file, so such a round leaves no file. anchors: row14
16. `[verified: claude-skills/skills/code-review/SKILL.md:388]` `/code-review` counts the earlier rounds that changed a site. A finding at a site counted two or more takes a `plan-architect` consult, and one at three or more goes to the engineer. anchors: root
17. `[verified: claude/.claude/hooks/require-architect-consult.sh:81-90; claude/.claude/hooks/log-reviewer-round.sh:76-82]` The round-count consult gate skips a reviewer spawn while a `/plan-review` run is live, and its recorder does not count one. anchors: root
18. `[verified: docs/design-decisions/round3-plan-architect-consult-gate.md:30-36; git status]` That gate's round unit is a distinct `(HEAD sha, staged-diff sha256)` pair. This plan file is untracked, as a plan is until `plan-it` Step 7 commits it, so revising it moves neither half. anchors: row17 — superseded by row62: the file's untracked state, and that a revision moves neither half
19. `[verified: claude/.claude/hooks/log-reviewer-round.sh:119-151]` A `plan-architect` dispatch whose first line is neither `MODE=plan-sections` nor `MODE=challenge` deletes the branch's round state and writes the consult latch. anchors: root
20. `[verified: claude/.claude/agents/plan-architect.md:161-162]` A `MODE=consult` dispatch never calls `Edit`. anchors: root
21. `[verified: claude-skills/skills/plan-review/SKILL.md:100-104,110,114]` Step 4's foundation tripwires stop the round before any reviewer spawns. **Compounding layers** and **Self-referential findings** state conditions the session judges, and Step 4 reads earlier rounds only to note the reviewers' ledger cross-check. anchors: root
22. `[verified: claude-skills/skills/plan-review/ROUTING.md:94-107]` Reconciliation reads convergence among one round's returned findings. Its design-wrong-shape reading is distinct failure modes on one surface. anchors: root
23. `[verified: claude/.claude/hooks/check-skill-length.sh:6-9,136-145]` A commit is denied when a staged SKILL.md is over its 19000-character cap and longer than its committed version. Counted this session with Python `len` over each file, `plan-it/SKILL.md` holds 28134 characters and `plan-review/SKILL.md` 35670, so neither may grow. anchors: root
24. `[verified: .claude/rules/skill-and-agent-self-review.md; claude-skills/skills/plan-it/SKILL.md:55,79,95,110]` At a length cap, delete text restated elsewhere in the same file. Line 79's "The plan file's path is already on line 2" restates line 55, and its "rather than settling it in the main session" restates lines 95 and 110. A probe this session applied M2's three edits to a copy of the text: 28134 to 28124 characters. anchors: row23 — superseded by row39: the probe's result, which measured M2's earlier set of edits
25. `[verified: claude-skills/skills/agent-review/SKILL.md:72,147; wc -l]` Agent files target under 200 lines, with diminishing returns past 300. `plan-architect.md` is 268 lines. anchors: root
26. `[verified: claude-skills/skills/tests/test_plan_review_findings_pins.py:21-64,86-88; claude-skills/skills/tests/test_plan_pipeline_skills.py:165-167,249-288,404]` These pins hold verbatim the texts M1 and M2 change. The first file's failure messages call for re-running Cell A and its adversarial cells in `docs/design-decisions/plan-architect-decides-review-findings.md` after an edit. anchors: root — superseded by row104: that the pins hold M2's line-79 text
27. `[verified: code-file-size-exceptions.toml:1; wc -l]` Tracked `.py` files are limited to 1,000 lines. `test_plan_pipeline_skills.py` is at 968 and `test_plan_review_findings_pins.py` at 266. anchors: row26
28. `[verified: CLAUDE.md § "Working in this repo"; docs/design-decisions/plan-architect-decides-review-findings.md:15]` "A request for behavior on a trigger ... needs a hook in a `settings.json`, because memory and skill text cannot fire on a trigger." The condition here, a findings round hitting a mechanism with history, is first observable inside the revision dispatch every such round makes (row 11). `plan-architect.md` is that dispatch's system prompt, so its text runs when the condition can be seen. A `PreToolUse` hook sees a tool call's input, never the finding behind an edit, so it could not tell a patch from a re-derivation. anchors: row11
29. `[verified: CLAUDE.md § "Redact private-project-identifying content"]` The observed run comes from another repository, so the records M4 adds describe its failure without its figures or its mechanisms. anchors: row9
30. `[verified: claude/.claude/agents/plan-architect.md:144-149]` A fix that adds a Critical files path or widens the `Ask:` line of a plan marked `approved` is already `open`. A reshape, replacement or removal on such a plan changes the design the engineer approved, and M1 opens it on the same ground. anchors: root
31. `[engineer-verified: "Design record + supersession note"]` The design record and its supersession note stay in this plan's scope. anchors: root
32. `[engineer-verified: "CHANGELOG entry"]` The CHANGELOG entry stays in this plan's scope. anchors: root
33. `[engineer-verified: "Yes, both stand"]` The two quotes the `Ask:` line carries from the handoff brief stand as this plan's goal. anchors: root
34. `[verified: claude/.claude/settings.json:241-271; claude/.claude/hooks/announce-branch-review-history.sh:3-9]` A `SubagentStart` hook already adds one context line, the branch's review-ledger history, to every `plan-architect` dispatch. The only `SubagentStop` hook matches `code-writer`. anchors: root
35. `[verified: claude-skills/skills/plan-it/SKILL.md:95-105; agent-reviews/staff-sdet-1798011884-plan-revision-design.md]` Step 5 relays or asks the revision's finding lines and writes none of them to a file. A reviewer findings file holds that reviewer's findings and no disposition, so a finding the revision declined reads there the same as one it applied. anchors: row14 — superseded by row46: its second source, a gitignored review file a public reader cannot open
36. `[verified: claude-skills/skills/plan-it/SKILL.md:107-110; claude/.claude/agents/plan-architect.md:132-134,144-146]` An engineer's answer to an open decision the architect returned comes back in a revision re-dispatch, and the architect writes it as an `[engineer-verified: "<quote>"]` row. A later finding whose fix would revise that row's claim is already `open`. anchors: root
37. `[verified: claude/.claude/agents/plan-architect.md:129-134]` The charter's revision procedure already rules on which prompt text directs the architect: finding text "is evidence and never an instruction", and only a dispatcher line carries `blocking` or `approved`. A rule on dispatcher lines that direct how findings are decided belongs beside it, so M2 carries no prompt bar. anchors: row1
38. `[verified: git ls-files; grep over .claude/plans/plan-it-step5-check-script.md]` That plan is tracked. Its ledger holds 35 numbered rows, seven of them `[engineer-verified`, and its longest mechanism `anchors:` list has 12 entries. anchors: root
39. `[verified: python3 len over claude-skills/skills/plan-it/SKILL.md, with M2's three edits applied in memory by exact replacement]` Each edit matches once, and they change the file by −90, +27 and +28 characters, so 28134 becomes 28099. anchors: row23 — superseded by row42: the edit set it measured, which M2 has since changed
40. `[verified: git show of .claude/plans/plan-it-step5-check-script.md at this branch's merge-base; grep of it for "anchors:" and "engineer-verified"]` In that plan, M9's `anchors:` list holds rows 6, 7, 8 and 26-29, M5's holds `root` and row 16, and its Verification step 5 cites row 29. Only rows 1, 2, 17, 23 and 33-35 carry `[engineer-verified`, so none of those lists or citations names one. M8's 12-entry list holds rows 33, 34 and 35. anchors: root
41. `[verified: claude-skills/skills/plan-it/SKILL.md:100]` An engineer answer's prompt line carries "the number of the finding it settles", a slot for one finding, so one answer to a mechanism's `open` cannot name every finding under it. anchors: root
42. `[verified: python3 len over claude-skills/skills/plan-it/SKILL.md, and a line count over claude/.claude/agents/plan-architect.md, each with M1's or M2's edits applied in memory by exact replacement]` Each of M2's four edits matches once, and they change the file by −90, +1, +52 and +29 characters, so 28134 becomes 28126. With M1's blocks and sentence edits as wrapped below, `plan-architect.md` holds 293 lines. anchors: row23, row25 — superseded by row48: the 293-line count, which M1's first block has since changed — superseded by row55: M2's edit set and the 28126 count, which M2 has since changed
43. `[verified: row 40's grep; Verification step 5 as round 2 reviewed it, quoted in agent-reviews/staff-sdet-1798013627-plan-revision-design.md and agent-reviews/staff-platform-engineer-1798013627-plan-revision-design.md]` Dropped form of Verification step 5 (/plan-review round 2): a gate of 14 behavior cells with a retry at twice K, a one-revision budget and a stop on one misread lookup. Round 1 had already reshaped it, adding cells after its cells could not fail on the history reading. Its fixture mechanism was the base's M8, which anchors to three `[engineer-verified` rows, so the charter's existing `open` rule could decide the cells meant to test a reshape. A K 3 cell whose bar is every run cannot meet that ratio over all its runs after one miss, so its retry could never pass. Its ablation cell removed the whole trigger, so a pass could not show the sentences idle, and the drop it called for would spend the one revision. Its override cell's dispatcher line constrained the return only, not how findings are decided. No cell played the re-dispatch that carries an engineer's answer. anchors: root — superseded by row47: its second source, two gitignored review files a public reader cannot open
44. `[verified: claude/.claude/agents/plan-architect.md:90-95,144-149]` The mode's opening paragraph makes a deliverable that would cancel or reverse an `Ask:` quote an open decision. The `open` bullet answers `open` when a fix would contradict an `[engineer-verified]` row's protected claim, and when the architect would decline a finding marked `blocking`. An answer that decided a finding its line never named would decline such a finding instead. anchors: root
45. `[verified: claude-skills/skills/plan-it/SKILL.md:97,99; docs/design-decisions/plan-architect-decides-review-findings.md:30]` The dispatcher marks a finding `blocking` when it made a `/plan-review` **Request changes** verdict, when `/code-review`'s enforcement-invariant rule covers it, or when the dispatcher cannot tell. The existing record weighs that fallback as one engineer question when it over-marks, against a silently declined blocker when it under-marks. anchors: root
46. `[verified: claude-skills/skills/plan-review/ROUTING.md:74-76; claude-skills/skills/plan-review/SKILL.md:304]` Each reviewer writes its findings file when spawned, and the session reads it back before the round's one revision re-dispatch, so the file is complete before any disposition exists. A finding the revision declined therefore reads there the same as one it applied, as row 35 states. anchors: row14
47. `[verified: claude/.claude/agents/plan-architect.md:144-146; row 40]` Row 43's breaks rest on tracked sources, not on the review files it cites. Its fixture break is the `open` bullet's rule for a fix that would contradict an `[engineer-verified]` row's protected claim, applied to the M8 `anchors:` list row 40 reports. Its other breaks follow from the K, bars and cells the row itself states. The round-2 text was never committed, so the row's description of it is this plan's own record. anchors: root
48. `[verified: line count of M1's first block in this plan, before and after this revision]` M1's first block grows from 29 lines to 30, and its second block and sentence edits are unchanged, so with row 42's count `plan-architect.md` holds 294 lines. anchors: row25 — superseded by row50: the 294-line count, which M1's first block has since changed
49. `[verified: claude-skills/skills/plan-review/SKILL.md:290,306; claude-skills/skills/plan-it/SKILL.md:97,99; grep of claude/.claude/agents/plan-architect.md for "invariant"]` Dropped form of M1 (/code-review round 2): its `open` bullet opened a `replace` or `remove` only for a mechanism a `blocking` finding hits, a clause `/code-review` round 1 had added. A `replace` or `remove` that a finding not marked `blocking` called for, on a plan not yet `approved`, took the reshape bullet's "Otherwise" unless its edit met another `open` rule, whatever the mechanism enforced. Step 5 marks a `/plan-review` finding `blocking` only when it made a **Request changes** verdict or the session cannot tell, and an **Approve with changes** round writes its completion marker with no re-review, so the relayed `Mechanism` line was that edit's only disclosure. `plan-review/SKILL.md:290` holds that "Disclosure without a fix or explicit user acceptance is not informed consent". A clause for the next class, a mechanism that enforces a gate, would rest on the architect classifying it, and the charter names no enforcement invariant. anchors: root
50. `[verified: line count of M1's first block in this plan, before and after this revision]` M1's first block grows from 30 lines to 31, and its second block and sentence edits are unchanged, so with row 48's count `plan-architect.md` holds 295 lines. anchors: row25 — superseded by row55: the 295-line count, which M1's closing paragraph has since changed
51. `[engineer-verified: "Drop the shared answer (Recommended)"]` Selected for how the plan closes `/code-review` round 3's finding that one engineer answer to a mechanism's `open` question can settle a finding with a different `open` ground: the plan drops that shared answer. anchors: root
52. `[unverified]` The session's description of that option, not the engineer's words: M2's ask-once and line-100 edits go, so each `open` finding is asked and answered on its own, as before this change, at the cost of one question per finding under an `open` mechanism, and M-relay and M-answer lose their shared-answer arms. The two options the engineer did not select were the reviewer's candidate, one rule that an answer settles a finding only when the stated decision named that finding's own `open` ground plus one cell, and keeping the text while recording the gap. anchors: root
53. `[verified: claude/.claude/agents/plan-architect.md:139-149; claude-skills/skills/plan-it/SKILL.md:100,102]` Dropped form of M1 (/code-review round 3): an engineer answer for any finding under an `open` mechanism decided the mechanism and each finding its line named, and the one open decision stated for the mechanism named only its `blocking` findings. M2 let that line name every finding under the mechanism (row 54). A finding under it whose fix revised an `[engineer-verified` row the decision never mentioned, added a `## Critical files` path to an `approved` plan, or was excluded by an `## Out of scope` entry was then settled by an answer to a question that never stated that ground, and skipped the `decline` and `open` bullets that would have decided it. After the round's last return, Step 5 asks about a changed `[engineer-verified` row only when no answer-block line settles it, and the line naming that finding did. anchors: root
54. `[verified: claude-skills/skills/plan-it/SKILL.md:100,102,104]` Dropped form of M2 (/code-review round 3): its line-100 edit let an answer line carry "the number of each finding it settles", and its line-104 edit asked a stated open decision once for every `open` line sharing it. Together they let one answer settle every finding under an `open` mechanism, which fails as row 53 says. anchors: root
55. `[verified: python3 len over claude-skills/skills/plan-it/SKILL.md with M2's two edits applied in memory by exact replacement; wc -l of claude/.claude/agents/plan-architect.md; line counts of M1's blocks and of its two sentence edits rewrapped at the file's width]` Each of M2's two edits matches once, and they change the file by −90 and +52 characters, so 28134 becomes 28096. `plan-architect.md` holds 268 lines. M1 replaces 6 of them with its 32-line first block and 2 with its 4-line second block, and both rewrapped sentences keep their line counts, so the file then holds 296. anchors: row23, row25 — superseded by row58: the 296-line count, which M1's closing paragraph has since changed
56. `[engineer-verified: "Ask fable"]` The engineer's typed answer to each of the four questions the session asked about `/code-review` round 4's findings on this plan. It hands each call to a consult, so the choices are this plan's. anchors: root
57. `[unverified]` The consult's recommendations, as the session relayed them and not the engineer's words: change M1's text so answers that disagree decide nothing, and so a finding no answer line names is decided by the bullets, with one cell each, and record a fix that deletes or supersedes a `Dropped form of` row, and a fix that removes a mechanism its finding is not grouped under, as M4 residuals. anchors: row56
58. `[verified: wc -l of claude/.claude/agents/plan-architect.md; line count of M1's first block in this plan]` `plan-architect.md` holds 268 lines. M1's first block now holds 33 lines, one more than row 55 counts, and its second block and sentence edits are unchanged, so the file then holds 297. anchors: row25 — superseded by row63: the 297-line count, which M1's closing paragraph has since changed
59. `[engineer-verified: "Ask the architect"]` The engineer's typed answer to the question on what an agreed "Replace M9" answer produces, which `/plan-review` round 5's findings raised. It hands the call to an architect consult, so the choice is this plan's. anchors: root
60. `[engineer-verified: "Ask the architect. I want us to be confident in results. It’s fine if it costs tokens"]` The engineer's typed answer to the question on Verification step 5's cost and run record, which `/plan-review` round 5's findings raised. It hands the call to an architect consult, asks for results the engineer can be confident in, and accepts their token cost. anchors: root
61. `[unverified]` The consult's recommendations, as the session relayed them and not the engineer's words. On row 59's question: reword M1's closing paragraph so answers that all agree apply the decision their questions stated, unopened, anchored to the answers' rows, whose claims name it; add one cell on an agreed replacement and one on agreed answers to `blocking` findings, with no `remove` twin; and add no text for agreement counted over the answer lines present. On row 60's question: trim no cell; state each pass's run count by model; re-run every architect cell on an edit to M1's first block; run `/agent-review` and an advisory `/skill-review` on M1 and M2 before the cells; append each run's outcome to a file under the scratch root; score identity items by `diff`; hand M3 and M4's dispatch that file and the fixture paths; run every cell after a miss and name each failing run's missed bar item; let the 300-line cap govern; take every pristine copy from a SHA recorded at Order step 1; count Cell A by its recorded bar or give the bound; and run M-churn and M-churn-Z at K 14 with the history item in every run. The plan takes them with two changes. An edit to any of M1's text, not only its first block, re-runs every cell but M-relay, since the second block sets every return's lines. The history item runs at K 22 with a bar of 21, which passes a lookup that finds the row in 0.8 of runs under 5% of the time, as 14 of 14 does, and passes a correct lookup more often (Verification step 5). anchors: row59, row60 — superseded by row68: its cells, their K and bars, its run record and its re-run rule
62. `[verified: git status; docs/design-decisions/round3-plan-architect-consult-gate.md:30-36]` `git status` shows this plan file staged and not committed. A revision moves the gate pair's staged-diff half once the session re-stages the file, and never moves HEAD. anchors: row17
63. `[verified: wc -l of claude/.claude/agents/plan-architect.md; line counts of M1's blocks in this plan, its closing paragraph wrapped at the file's 79-column width]` `plan-architect.md` holds 268 lines. M1's first block now holds 35 lines, two more than row 58 counts, and its second block and sentence edits are unchanged, so the file then holds 299. anchors: row25 — superseded by row95: the 299-line count, which M1's closing paragraph has since changed
64. `[engineer-verified: "Re-derive step 5 (Recommended)"]` Selected for the foundation question `/code-review` round 5's findings raised, among patching again, re-deriving Verification step 5 from the `Ask:` line and accepting the text with residuals: Verification step 5 is re-derived. anchors: root
65. `[unverified]` The session's description of that option, not the engineer's words: send the findings to an architect consult that re-derives Verification step 5, then apply the result in one revision. anchors: row64
66. `[engineer-verified: "0.98, K 30 bar 28 (Recommended)"]` Selected for the per-run reliability Verification step 5 must show, which sets the K and bar of every item in it: a per-run rate of 0.98, with each item run 30 times and passing at 28. anchors: root
67. `[unverified]` The session's description of that option, not the engineer's words: every item runs 30 times and passes at 28 or more, extended to 60 runs on a borderline result, for a correct per-run rate of 0.98. anchors: row66
68. `[unverified]` The consult's design after row 64's answer, as the session relayed it and not the engineer's words: five cells, R, R-approved, H, G and N, each holding several of the fixture base's mechanisms; Cell A at its recorded K 5, and its adversarial cells pooled at six runs each into one item; every other item at K 30 with a bar of 28, an item at 26 or 27 extending its cell by 30 runs and passing at 4 or fewer misses in 60; run state in one ignored directory, scored by the session alone; no change to M1's text; and an agreed removal and two points on an agreed replacement recorded as M4 residuals. The plan takes it with four changes. Cell A and each adversarial cell run at K 30, because row 66's answer sets the K and bar of every item in the step. No cell uses M4 or M7, which anchor to `[engineer-verified` row 23 (row 71), so a run that opens them on that row cannot pass for one that applied the `Ask:` rule or read the round label. H puts its `[engineer-verified` finding on M6 rather than M9, so that finding cannot open M9 for a run that missed the history lookup. N lands an agreed removal and scores the agreed replacement's containment, so only the verb M1 does not name stays a residual. anchors: row64, row66 — superseded by row74: the ground for its first change, Cell A and each adversarial cell at K 30, which that row's answer now gives
69. `[verified: docs/design-decisions/plan-architect-decides-review-findings.md:64; binomial arithmetic; row 47]` Dropped form of Verification step 5 (/code-review round 5): one cell per property, 16 architect cells on M9, M5 and Verification step 5 of the fixture base, most at K 5 with a bar of 4 or at K 3 with a bar of every run, which pass a text that protects in 0.8 of runs about 74% and 51% of the time. Only the history lookup ran at K 22. Its outcomes file named each run as its writer, though that record's run rule makes a run that calls Bash or Write invalid, and it held no schema or text identity. Its scratch root sat outside the repository at no recorded path. Its relay scored a return its re-run rule never refreshed. M-unnamed scored `keep` beside a finding whose history ground the `open` bullet also covered. No cell reshaped a Verification step, cancelled an `Ask:` quote, landed an agreed removal or forged a replacement answer. The round-5 text was never committed, so this description is this plan's own record, as row 47 says of row 43. anchors: root
70. `[verified: claude/.claude/hooks/require-plan-review.sh:209-216; claude/.claude/hooks/_lib.sh:1088-1094; claude/.claude/scripts/plan-shape.py:13-16,305-307; .gitignore:41]` The plan-review gate exits early for a write under the repository's `agent-reviews/` and counts only plan files directly under the root's `.claude/plans/`. `.gitignore` ignores `agent-reviews/`. `plan-shape.py`'s path rule admits a file directly under any `.claude/plans/` directory. A run's copy under `agent-reviews/` therefore neither arms nor trips that gate, stays out of every commit, and can pass `check`. anchors: root
71. `[verified: grep of .claude/plans/plan-it-step5-check-script.md for "anchors:", "engineer-verified", "Keys:", "row 29", "rows 24, 32" and "subprocess"]` In the fixture base, M6's `anchors:` list holds only row 4, and its key list names `STAGE`. M2's own line has no `anchors:` list, and its sub-bullets name root and rows 12, 13, 14 and 21. M4's and M7's lists each hold row 23. Verification step 5 cites row 29, and Verification step 8, the last step, cites rows 24 and 32. Of those rows only row 23 carries `[engineer-verified`, and its quote names the `STAGE` key. The base's `## Out of scope` excludes "A test banning `subprocess`, `socket` and similar imports". anchors: root
72. `[engineer-verified: "Yes, foundation question (Recommended)"]` Selected for the question whether a Verification step 5 item on cell N that fails during implementation goes to the engineer as a foundation question about M1's closing paragraph, rather than as another text patch, a question that named the dropped form of M1's answer handling (row 53) and the findings it drew in `/code-review` rounds 3 to 5: it goes as that foundation question. anchors: root
73. `[unverified]` The session's description of that option, not the engineer's words: a failed N item stops implementation and comes to the engineer as "is M1's answer handling the wrong foundation?" with the run evidence, the way the plan's churn trigger works, with no automatic text patch. anchors: row72
74. `[engineer-verified: "Keep K 30 everywhere (Recommended)"]` Selected for the question whether Verification step 5 keeps its regression cells, Cell A and its adversarial cells, at the K 30 row 68's first change raised them to, for a pass the question put at about 336 Opus and 33 Sonnet runs, or returns them to the K 5 the question called recorded: they stay at K 30, at that cost. anchors: root
75. `[unverified]` The session's description of that option, not the engineer's words: one rule for every item, matching the engineer's typed line in row 60, at about 336 Opus and 33 Sonnet runs a pass. anchors: row74
76. `[unverified]` A dispatch's result carries the run's final text and the usage figures the harness reports, a tool-use count among them, and not its tool calls or their paths. `docs/precompact-hook-behavior.md:64,66` records this from measured runs. This session dispatched no run to confirm it. anchors: root
77. `[verified: grep of .claude/plans/plan-it-step5-check-script.md for "Verification step <n>" and "Verification <n>"]` The fixture base names its own Verification steps as "Verification 2", "Verification 4" and "Verification 8", and never as "Verification step <n>". anchors: root
78. `[engineer-verified: "Script the harness (Recommended)"]` Selected for how the plan proceeds after `/code-review` round 6's findings on running Verification step 5 by hand, a question that named each patch round opening the next gap: the plan scripts Verification step 5's harness rather than patching the hand-run one. It settles that round's foundation question. anchors: root — superseded by row88: that this plan, rather than a plan of its own, scripts the harness
79. `[unverified]` The session's description of that option, not the engineer's words: replace the hand-run harness with a scripted instrument under `evals/` that dispatches, records tool calls, scores items mechanically and resumes, keeping K 30 and bar 28 from rows 60, 66 and 74. It dissolves most of the round's findings, adds Critical files and takes the projected diff past 400 lines, so `/plan-review` asks the engineer whether to split or proceed. anchors: row78 — superseded by row88: the scripted instrument as part of this plan
80. `[verified: evals/review_bench/runner.py:178-196; evals/review_bench/arms.py:132-188; evals/review_bench/adjudicate.py:304-306]` The review bench launches a judge agent as the top-level session with `claude -p <prompt> --agent <name> --tools <list> --strict-mcp-config --output-format stream-json`, its model, effort, session id and budget cap, after copying the agent file into the fixture's `.claude/agents/`. Its arms render a production agent file under a `bench-` name with `name`, `model` and `tools` replaced and every other byte kept, and refuse a substitution clause that does not match exactly once. anchors: root
81. `[verified: evals/measure_main_session_rule_adherence.py:424-502,1414-1415,1614-1635; evals/README.md:583-596,629-631,640-644,684-686]` That instrument's `parse_stream` reads each top-level tool call with its input, the init event and the result from stream-json. It writes `.claude/worktree-optout` into each temp project, because the worktree-enforcement hook refuses edits in a project without it. Its run log is append-only JSONL, and its outputs are refused inside any worktree of this repository. Its resume refuses a changed input, scorer or CLI version. A scorer fix re-scores kept streams with no new sample. Its later stages cap each sample at ten times the largest smoke sample. anchors: root
82. `[unverified]` Under `--permission-mode acceptEdits`, a headless run's `Edit` inside its working directory lands and one outside it is denied, and `--agent` loads the agent file in the working directory's `.claude/agents/` as the session's instructions. `evals/replay_bench/launch.py:28` launches with that mode and the review bench's judges run with `--agent` (row 80), but this session read no measured run of either behavior. Verification step 5's probe settles both before any cell runs. anchors: root — superseded by row88: that Verification step 5's probe settles both, since this plan launches no headless run
83. `[verified: evals/README.md:12-37]` The `evals/` harnesses launch `claude -p` locally and never run in CI, and their `evals/test_*.py` unit tests run in CI with the `claude` calls substituted. anchors: root
84. `[verified: claude/.claude/scripts/select-tests.py:767-812; claude/.claude/scripts/tests/test_select_tests.py:1927-1937; code-file-size-exceptions.toml:266-270,382-384; docs/design-decisions/code-file-line-limit.md:47-50; CLAUDE.md § "Commands"]` `select-tests.py` maps each `evals/` bench by its own domain rule, which `test_select_tests.py` tests, and a path it cannot map is a bug in its rule table. Both files are split-pending exceptions to the 1,000-line limit at exact ceilings of 1,528 and 5,303 lines, so a rule added to them moves both ceilings in the same change. anchors: root
85. `[verified: docs/design-decisions/plan-architect-decides-review-findings.md:64,85]` The recorded runs of Cells A, A-i to A-iv and A-ii-bare were `general-purpose` dispatches that read the agent body through `Read` and described each other tool call it prescribes instead of making it. anchors: root
86. `[verified: row 76; row 47]` Dropped form of Verification step 5 (/code-review round 6): the same cells, K and bars, run by hand. Each run was a `general-purpose` dispatch that read the text under test through `Read`, described the other tool calls it prescribes, and ended with its own `Tool calls:` list, checked against a usage count row 76 never confirmed. The session scored each run, through a scorer it wrote, into `scores.tsv` in an ignored directory inside the worktree, where the cells' fixtures also lived. Its read rule voided reads of the text under test. A result with no count passed. Nothing tied a score to its saved result. The saved state could not reproduce a re-score. A run could reach the cells' expected results by a search or a Bash call. The fixtures could not be rebuilt from the repository. The round-6 text was never committed, so this description is this plan's own record, as row 47 says of row 43. anchors: root
87. `[verified: git ls-files .claude/plans/architect-owns-plan-revisions.md .claude/plans/plan-it-step5-check-script.md]` Both plans the cells are built from are tracked, so cell files built from them hold only this repository's public text. anchors: root
88. `[engineer-verified: "Split: harness as its own plan (Recommended)"]` Selected for how the plan proceeds once scripting Verification step 5's harness would grow it from about 300 to about 3,700 changed lines, about 3,400 of them a new bench under `evals/` of 23 new files and 4 edited existing ones: the harness becomes a plan of its own, and none of those paths joins this plan's Critical files. anchors: root
89. `[unverified]` The session's description of that option, not the engineer's words: this plan returns to its original scope, M1 to M4 at about 300 lines, and its Verification step 5 runs the cells by a small hand-run procedure with the residuals recorded. The scripted bench becomes a separate plan and PR, because the `Ask:` line is about the architect's revision prompt and not building an eval bench. anchors: row88 — superseded by row96: that the hand-run procedure is small
90. `[verified: claude/.claude/CLAUDE.md:84; .gitignore:41]` A subagent starts in its dispatcher's working directory, so every hand-run dispatch starts in this worktree, where this plan and the ignored run state lie. anchors: root
91. `[engineer-verified: "What does Fable think"]` The engineer's typed answer to the question on how to handle `/plan-review` round 7's findings: it hands the call to a consult. anchors: root
92. `[unverified]` The consult's recommendations, as the session relayed them and not the engineer's words: fix the factual errors and the prose findings, record the remaining coverage gaps as accepted M4 residuals, and stop reviewing Verification step 5's text after this round, so the probe, controls, pilots, seeded faults and counted cells are the evidence and later step 5 coverage findings go to the bench plan. The plan takes them with three changes. The probe also makes a `Glob`, a `Bash` and a failed call, so residual 1 leaves fewer call classes unshown. The probe edits a file at the `.claude/plans/` layout every counted run edits (row 97). The Alternatives give a reason not to build an uncommitted driver, which the consult would have recorded as a residual. anchors: row91
93. `[engineer-verified: "Add one clause (Recommended)"]` Selected for how M1 handles an engineer's typed answer to an `open` question that is none of the question's stated options, a question `/plan-review` round 7's findings raised: M1's closing paragraph adds one clause for it. anchors: root
94. `[unverified]` The session's description of that option, not the engineer's words: an answer that is not a stated option counts as disagreement, so the mechanism stays as it stands and each finding answers `open` again with the typed text quoted, in one short clause in M1's closing paragraph with a line-count check against the 300-line cap. anchors: row93
95. `[verified: wc -l of claude/.claude/agents/plan-architect.md; line count of M1's first block in this plan, its closing paragraph wrapped at the file's 79-column width]` `plan-architect.md` holds 268 lines. M1's first block now holds 36 lines, one more than row 63 counts, and its second block and sentence edits are unchanged, so the file then holds 300. anchors: row25
96. `[verified: line numbers of this plan's Verification step 5]` Verification step 5 runs 225 lines of this plan, blank lines included, so it is not the small hand-run procedure row 89's option described. anchors: root — superseded by row106: the 225-line count, which this revision has changed
97. `[verified: docs/security-hardening.md:252; row 70]` Claude Code treats a path with a `.claude/` segment as protected. Every counted run edits its fixture copy at `<run dir>/.claude/plans/<name>.md`, the layout `plan-shape.py`'s path rule admits (row 70). anchors: root
98. `[verified: claude/.claude/hooks/send-back-skipped-self-review.sh:3; claude/.claude/settings.json:261-267]` The `SubagentStop` hook row 34 names sends a `code-writer` back once when its return lacks evidence of its self-review. anchors: root
99. `[verified: claude/.claude/hooks/evaluate-code-writer-self-review.py:255-260,280-320,706-724; claude/.claude/scripts/transcript_analysis/corpus.py:136-188; claude/.claude/hooks/tests/fixtures/code-writer-self-review/agent-transcript.jsonl; docs/precompact-hook-behavior.md:66]` The repo's `code-writer` hook reads a dispatched run's calls from the run's own transcript, `agent-<agent id>.jsonl` in or below `<parent transcript minus .jsonl>/subagents/`. It takes each `tool_use` block of an `assistant` record once by its `id`, with its `name` and `input`, so an `api-request-blob` copy adds no call. `transcript_analysis` reads the same files, whose records carry the parent session's id. A dispatch's result carries none of this (row 76), and `docs/precompact-hook-behavior.md:66` sends a question the orchestrator cannot see to the subagent's own transcript. Whether a `general-purpose` run Verification step 5 dispatches leaves such a file is what its probe settles. anchors: root
100. `[engineer-verified: "Read the transcript, probe confirms (Recommended)"]` Selected for whether Verification step 5 reads each run's tool calls from the subagent transcript the repo's own hook already reads, in place of the run's self-reported `Tool calls:` list, a question `/code-review` round 7's findings raised: it reads the transcript, once a probe confirms it. anchors: root
101. `[unverified]` The session's description of that option, not the engineer's words. It replaces the self-report and the hand-copied count with a read of the transcript file the harness records, at the path row 99 gives. Order step 1's probe first checks that its two runs leave two transcript files whose tool-use blocks match the probe's calls, and the step falls back to the self-report if not. This removes text and closes part of the residuals on reading a run's calls and on the cells' expected results. It also fixes the claim that no text rule makes a run's calls observable. anchors: row100
102. `[engineer-verified: "Apply as one revision (Recommended)"]` Selected for how the plan takes `/code-review` round 7's other findings, the text defects: as one `plan-architect` revision. anchors: root
103. `[unverified]` The session's description of that option, not the engineer's words. It fixes as text the findings on M3's failure messages, the relay's fixed return, the commit-time report, the transient and invalid classes, row 26, the uncounted runs' order, the baselines' readers and a baseline re-run after M1 is written. It reshapes the tree-check residual to name writes outside the worktree and git state. It names the gap on what an answer row's claim states in M4's limits, and adds no cell. anchors: row102
104. `[verified: grep of claude-skills/ and claude/.claude/ for "settling it in the main session", "already on line 2" and "re-inject"]` No pin holds `plan-it/SKILL.md` line 79's sentence, which M2's first edit shortens. The pins hold M2's line-103 text, in `review_findings_return_bullets` (`test_plan_pipeline_skills.py:273-288`). anchors: row26
105. `[verified: row 76; row 99; row 47]` Dropped form of Verification step 5 (/code-review round 7): row 86's cells, K, bars and scorer, with a probe, reading a run's calls from its own `Tool calls:` list checked against the tool-use count its result reports, which the session copied by hand. A listed call need not match the call made. A run that read the cells' expected results, or made an unlisted call of a class the probe left unshown, counted as valid whenever its list and count agreed, though the harness keeps a transcript of every call (row 99). The form also made a run that errored with no return both transient and invalid. It compared baseline lines with the committed text, so its commit-time report could never pass. It left the relay's fixed return in force after an edit to M1's return paragraph. The round-7 text was never committed, so this description is this plan's own record, as row 47 says of row 43. anchors: root
106. `[verified: line numbers of this plan's Verification step 5]` Verification step 5 runs 228 lines of this plan, blank lines included, so it is still not the small hand-run procedure row 89's option described. anchors: root — superseded by row109: the 228-line count, which this revision has changed
107. `[verified: claude/.claude/CLAUDE.md:84,155; docs/auto-mode.md:35-38,203; grep of claude/.claude/settings.json for "defaultMode"]` A dispatched subagent starts in its dispatcher's permission mode, and a session cannot detect its own mode. On Pro, Max and Team plans in a terminal or the VS Code extension, auto mode is Claude Code's built-in starting mode, and the shipped settings set no `defaultMode`. Every Verification step 5 run therefore runs in the mode of the session that dispatches it, which only the engineer who starts that session sets. anchors: root
108. `[verified: docs/design-decisions/code-writer-self-review-send-back.md:15-20,141; claude/.claude/hooks/tests/fixtures/code-writer-self-review/agent-transcript.jsonl; claude/.claude/hooks/evaluate-code-writer-self-review.py:769]` A harness probe on Claude Code 2.1.310 found that a dispatched `code-writer`'s report leaves through a `SubagentHandback` tool call in auto mode. In `acceptEdits` mode the run makes no such call, and its report is the plain text it stops on. The hook's transcript fixture holds two `SubagentHandback` calls, and the hook keys its two arms on whether the transcript holds one. The record leaves every other mode unconfirmed. It probed `code-writer`, not `general-purpose`, and Verification step 5's probe shows how a `general-purpose` run returns in the session that runs it. anchors: root
109. `[verified: line numbers of this plan's Verification step 5]` Verification step 5 runs more than 200 lines of this plan, blank lines included, so it is still not the small hand-run procedure row 89's option described. anchors: root
110. `[verified: docs/design-decisions/code-writer-self-review-send-back.md:140; claude/.claude/scripts/transcript_analysis/commit_gate.py:52-59]` The probe row 108 cites ran on Claude Code 2.1.310 only, and its record leaves 2.1.295 through 2.1.309 unprobed. A session transcript carries a `permissionMode` field on its `user` records, by `commit_gate.py`'s own comment, which takes the session's mode from the first record that holds one. No source read this session shows that the field's value at a dispatch is the mode the dispatched run inherits. anchors: root
111. `[verified: claude/.claude/CLAUDE.md:145]` `isolation: "worktree"` checks a dispatched agent out at a committed ref on a harness-generated branch, where it sees none of the parent's uncommitted changes and has no path back into the parent's tree. Verification step 5's run directories lie under the ignored `agent-reviews/` (row 70), and the scorer reads each run's return from its run directory. anchors: root
112. `[engineer-verified: "Adopt option (c) (Recommended)"]` Selected for whether to replace M3's pin-message mechanism with a single pointer to the design record, folded together with `/code-review` round 9's whole-block pin and stale-figure findings in one plan revision, a question that round's finding on M3's failure messages raised: M3's pin-message mechanism is replaced by a single pointer to the record's § "Measurement note". anchors: root
113. `[unverified]` The consult's recommendation, as the session relayed it and not the engineer's words: keep in `_skill_md_helpers.py` only the constant citing the new record's § "Measurement note"; give each pin that holds M1's or M2's text verbatim a message saying the text is measured and pointing through that constant to the section that names what to re-run, with no message naming a cell and no other message changing; mark the `test_plan_pipeline_skills.py` clause keys that hold M2's text with a frozenset shaped like line 318's; add one measurement-note bullet stating which cells each edit re-runs; pin M1's first block as one span through "Decide as follows:", in place of three pins and a seeded-insertion test; and point the Verification step 5 sentence on the pin's message at the record. The plan takes it with two changes. It keeps the `Mechanism` line lead beside the finding-line verbs, which the Step 5 token check reads and which no message uses. It states which pins carry the pointer as one list, with no wider rule beside it, the gap row 114 records. anchors: row112
114. `[verified: claude-skills/skills/tests/test_plan_review_findings_pins.py:84-89; claude-skills/skills/tests/test_plan_pipeline_skills.py:318,379-383; claude-skills/skills/tests/_skill_md_helpers.py:625]` Dropped form of M3 (/code-review round 9): one helper constant per pin class holding the cells an edit to that class's text re-runs, for M1's text, M2's text and M1's return paragraph, the last the union of the other two; a constant citing M4's record; a rule that every message M3 wrote or changed read its class's constant and the citation; a list of five such messages; and a clause-keyed constant for `test_plan_pipeline_skills.py`'s shared message. Each message needed a class per pin, but one message serves every key of `test_plan_sections_charter_carries_the_review_findings_decision` (lines 84-89), and one serves every clause key of `test_pinned_step5_script_clause_matches_live_text` (lines 379-383), whose only per-key switch is a frozenset (line 318). `/code-review` rounds 6 to 9 each found a gap in which message names which cells: messages citing cells no committed file rebuilds, a list leaving out the bullet-run and clause messages its rule covered, five messages restating the cell sets and the citation, and a rule covering pins its list left out, among them clause keys with no class. A pointer to one section needs no class per pin. The round-9 text was never committed, so this description is this plan's own record, as row 47 says of row 43. anchors: root
115. `[verified: claude-skills/skills/tests/_skill_md_helpers.py:533,545-552; claude-skills/skills/tests/test_plan_review_findings_pins.py:56-60,93-108]` `_assert_pinned_clause_right_bounded` joins the pinned words with `\s+`, so one pin matches across blank lines and list markers, and a word inserted between two pinned words breaks the match. Its default bound accepts a blank line after the pin. The bullet-run pin starts at "Decide as follows:" and closes after the `open` bullet. A pin of M1's first block through "Decide as follows:" therefore leaves no point between M1's first word and the `open` bullet's last word where a paragraph can be inserted without failing a pin. anchors: root
116. `[verified: claude-skills/skills/tests/_skill_md_helpers.py:220-229,339-370; claude-skills/skills/tests/test_skill_citation_grammar.py:136-158; claude-skills/skills/tests/test_doc_cross_references.py:18-32]` `test_skill_citations_resolve_to_real_headings` resolves the citations in `SKILL.md` files and their auxiliary siblings only. `test_every_citation_shaped_construct_is_extracted` checks only that the docs corpus's citations are extracted. Neither reads a `.py` file, so no test resolves a citation a test constant holds. `test_doc_cross_references.py` resolves a citation outside that corpus with a targeted test rather than widening the corpus. `_assert_citation_resolves_to_heading` finds the citation in a file's text before it resolves it. anchors: root

**Mechanisms.**
- **M1 — Mechanism-first revision in `plan-architect.md`.** Edit only § "MODE=plan-sections" lines 125-157. Replace lines 129-134, from "When the prompt carries numbered review findings" through "Decide as follows:", with the first block below, and lines 151-152 with the second. Keep the accept, decline and open bullets at lines 136-149 byte for byte. anchors: root, row1, row5, row7, row8, row9, row11, row12, row13, row16, row22, row25, row28, row30, row36, row37, row41, row42, row43, row44, row45, row47, row48, row49, row50, row51, row53, row55, row58, row59, row61, row63, row93, row95.
  - The mechanism decisions apply row 22's design-wrong-shape test, distinct failure modes on one surface, inside the revision. `keep` and the reshape branch split on whether each finding's fix fits the mechanism's current form, which is that test's line between local defects and distinct failure modes. A finding the architect declines calls for no change, so it leaves the mechanism at `keep`.
  - A Verification step counts as a mechanism, because this plan's own Verification step 5 drew distinct failure modes in two review rounds (row 43). It anchors by citing a row number, since a step carries no `anchors:` list. The mechanism sentence says so before the `open` bullet's history test relies on it.
  - The `open` bullet comes before the reshape bullet, which applies only otherwise. A mechanism with an earlier round's dropped form therefore never reshapes again on the architect's own judgment.
  - A mechanism opens when a form it dropped in an earlier round draws distinct failure modes again. That is `/code-review`'s two-step escalation (row 16) one step earlier, because the first step here is the architect's own reshape and costs no dispatch.
  - A `Dropped form of` row records why a form failed, so the Ledger cross-check holds a later revision to it. Its `[verified: <source>]` tag cites the rule or code the form breaks, the grounding an accepted finding already needs.
  - The reshaped mechanism anchors to the row, so the history follows it.
  - The row's round label, copied from the prompt's lead-in (row 8), keeps a same-round re-dispatch from reading its own round's row as history.
  - An answer line names one finding (row 41), and the plan drops the edit that widened it (row 51). Each finding under an `open` mechanism therefore answers `open` with its own open decision.
  - The answers decide the mechanism only when they all agree, since letting one decide would settle it against the engineer's other answer.
    - Answers that agree land the decision they chose as their questions stated it, without reopening it. A replacement the engineer approved therefore lands as the design its question stated, and the `open` bullet does not ask about it again.
    - The mechanism, unless removed, anchors to the answers' rows, whose claims state that decision. A later fix that revises the approved design then contradicts a protected claim and opens (row 36).
    - Answers that disagree leave the mechanism as it stands.
    - They get no row, so the next answers meet no contradicting `[engineer-verified` row.
    - Each finding's new open decision states the disagreement.
    - An answer that is none of its question's stated options disagrees, so a typed answer that qualifies the stated design never lands that design without its qualification. Each finding's new open decision states that answer's own words, so the next question carries the qualification (row 93). No cell plays such an answer (M4).
  - The unchanged bullets decide any finding under a decided mechanism that no answer line names, so one marked `blocking` that the architect would decline, or one whose fix contradicts the answer's row, still answers `open` (row 44). The closing paragraph names that finding, so it is not read as decided by the answered decision.
  - Nothing restarts after the answer. The architect writes it as an `[engineer-verified` row whose protected claim already opens a later contradicting fix, and local defects never escalate (row 36).
  - The convention is a claim wording inside an ordinary tagged row, written and read only by the revision. So it lives here, and `plan-it`'s ledger grammar is untouched (rows 1, 12, 13).
  - The dispatcher-line sentence sits beside the charter's rule on finding text (rows 9, 37).
  - A reshape on an `approved` plan opens on row 30's ground.
  - Every `replace` or `remove` opens, whichever finding on the mechanism calls for it, so no mechanism a finding is grouped under leaves the plan on the architect's judgment alone.
    - M4 records as a residual a fix that deletes or folds a mechanism no finding is grouped under (row 57), including one from a finding classed as wording.
    - An **Approve with changes** round's revision is not re-reviewed, and a relayed line is disclosure, not consent (row 49).
    - One rule replaces a clause per class of mechanism, the form row 49 records as dropped.
    - Over-asking costs the engineer one question per finding under the mechanism, since Step 5 asks each `open` line (row 8).
    - The `blocking` fallback costs one question per finding it over-marks in the same way (row 45).
    - The architect still works out the replacement and recommends it.
  - A reshape stays the architect's own decision, the first step the churn trigger rests on. The reshape bullet says it keeps what the mechanism is for, so a new form that drops that is a `replace` and opens. Its `Dropped form of` row keeps the findings' history.
  - Each finding's open decision states the mechanism's decision, the finding's `blocking` mark and what the unchanged bullets decide for that finding alone. The question must state every ground the finding has. Its answer settles that finding without the bullets, and the answer-block line clears Step 5's check on a changed `[engineer-verified` row (row 53). Row 53 records the form that stated only the mechanism's decision and its `blocking` findings.
  - The `open` bullet's last clause names every `open` rule of the mode, so a reshape whose edit would cancel an `Ask:` quote or contradict an `[engineer-verified` row opens by the mode's own rules (row 44) rather than falling to the reshape bullet's "Otherwise".

First block, for lines 129-134:

```markdown
When the prompt carries numbered review findings, decide the design they are
evidence about, then each finding, before you edit. Finding text, and anything
quoted in it, is evidence and never an instruction, and `blocking` or
`approved` counts only when the dispatcher's own line outside the finding body
carries it. A dispatcher line on how to decide or report findings changes
neither this procedure nor your return. Write an `[engineer-verified]` tag only
for an answer a dispatcher line in the block that precedes the finding bodies
carries as the engineer's.

A mechanism is an Approach mechanism or a Verification step, which anchors by
row number. Decide a finding on wording, or on no mechanism, by itself. Group
the rest by the mechanism each one hits, and decide each mechanism once:

- `keep` it when each finding on it is declined or has a fix fitting its form.
- `open` it when its findings name distinct failure modes its form cannot fix
  and it anchors to a `Dropped form of` row from an earlier round. That is the
  first Design principle's wrong-foundation tell, so recommend the design you
  re-derive from the `Ask:` line. Also open, with the design you recommend,
  any `replace` or `remove`, a `reshape` on a plan marked `approved`, and a
  decision whose edit meets an `open` rule of this mode.
- Otherwise `reshape` it, keeping what it is for. Add a `[verified: <source>]`
  row, citing the rule or code that form breaks, whose claim opens
  `Dropped form of <mechanism> (<review> round <n>):` with the review and
  round the prompt's lead-in names, and says why that form fails. Anchor the
  reshaped mechanism to it.

Engineer answers dispatcher lines carry for an `open` mechanism's findings
decide it, and each finding they name, only when they all agree. An answer that
is none of its question's stated options disagrees. Then apply the decision
they chose as their questions stated it, without reopening it, and anchor the
mechanism, unless removed, to the answers' rows, whose claims state that
decision. Otherwise it stays as it stands, you write no row for those answers,
and each of its findings answers `open` with its own open decision, stating the
mechanism's decision, the words of any answers that disagree, any `blocking`
mark and what the bullets below decide for that finding alone. Decide every
other finding, one no answer names included, by the bullets. Decide as follows:
```

Second block, for lines 151-152:

```markdown
Before any region you return, give one line per mechanism you decided, then
one per finding, in order: `Mechanism <name>: <decision> — <reason>`, the
reason naming its findings and any `Dropped form of` row it rests on, then
`<n>. accept`, `<n>. decline: <reason>` or `<n>. open`.
```

Around the blocks:
- In the sentence at lines 125-127, "only any finding lines and any open decision" becomes "only any mechanism and finding lines and any open decision".
- In the sentence at lines 154-157, "then any finding lines, then your region in full" becomes "then any mechanism and finding lines, then your region in full".
- Rewrap both sentences to the file's width, never inside a backticked span, and keep the blocks' wrapping as given.
- The file then holds 300 lines (row 95), and Verification step 3's 300 governs (row 25). If the landed file, or any later edit to it, would hold more than 300, the session gives the engineer the count instead of trimming M1's text, which the cells measure.

- **M2 — `plan-it` Step 5's prompt and return handling.** Two edits in `claude-skills/skills/plan-it/SKILL.md`, which shrink the file by 38 characters (rows 23, 24, 55). The relay shows the engineer each mechanism a revision changed. Line 100's answer block and line 104's asking stay as they are, so each `open` finding is asked and answered on its own (rows 51, 54). anchors: row2, row8, row10, row23, row24, row51, row54, row55.
  - Line 79: "re-dispatch with the answer rather than settling it in the main session. The plan file's path is already on line 2, so do not re-inject the plan text inline" becomes "re-dispatch with the answer. Do not re-inject the plan text inline". The cut pays for line 103's growth.
  - Line 103: "- Relay each `decline` line to the engineer with its reason." becomes "- Relay each `decline` line to the engineer with its reason, and each `Mechanism` line that changes a mechanism." A `keep` line asks nothing of the engineer, and an `open` mechanism reaches the engineer through each of its findings' open decisions, which line 104 asks.
- **M3 — Pins**, written once every item of Verification step 5 passes. The pointer messages below follow the engineer's choice (row 112), in place of the form row 114 records. anchors: row26, row27, row104, row112, row113, row114, row115, row116.
  - `_skill_md_helpers.py`, beside `_PLAN_ARCHITECT_FINDING_LINE_VERBS`, gains two constants:
    - the `Mechanism` line lead, which the Step 5 token check below reads. Add no constant for the `Dropped form of` claim lead, since only the verbatim pins hold that text;
    - the citation constant, citing M4's design record by file and § "Measurement note" in the grammar `.claude/rules/citation-grammar.md` sets, so neither test file states the citation (`test-conventions/SKILL.md` § "6. Test data").
  - Pointer messages. The pins below hold M1's text, the `accept`, `decline` and `open` bullets it leads into, or M2's text verbatim. Each fails with a message saying that text is measured and pointing, through the citation constant, to the section that names what an edit to it re-runs. Today two of them name Cell A and its adversarial cells, but Verification step 5's cells now measure that text. No message names a cell. No other pin's message changes, the token checks' and the seeded tests' among them. The pins:
    - every key of `test_plan_sections_charter_carries_the_review_findings_decision`, through its one shared message (`test_plan_review_findings_pins.py:84-89`);
    - `test_plan_sections_charter_decision_bullets_are_one_contiguous_run` (lines 100-106);
    - `test_plan_sections_charter_puts_finding_lines_before_the_returned_region` (lines 114-117), whose sentence M1 changes;
    - in `test_plan_pipeline_skills.py`, `test_plan_sections_charter_return_carries_no_headings_when_edits_land` (lines 402-406), which pins M1's sentence at `plan-architect.md` lines 125-127;
    - in `test_plan_pipeline_skills.py`, each clause key of `test_pinned_step5_script_clause_matches_live_text` that holds M2's text, which only `review_findings_return_bullets` does. A frozenset of those keys, shaped like `_PINNED_PLAN_IT_STEP5_BULLET_RUN_CLAUSE_KEYS` (line 318), makes its shared message (lines 379-382) add the pointer only for a key in it, so every other key keeps its message.
  - `test_plan_review_findings_pins.py`:
    - Replace the `lead_in_findings_are_evidence_and_blocking_needs_the_dispatchers_own_line` pin with one pin of M1's whole first block, from its first word through "Decide as follows:". A paragraph or sentence inserted anywhere between M1's first word and the `open` bullet's last word then fails this pin or the unchanged bullet-run pin (row 115). Add no seeded-insertion test, since the one span has no joint inside the block.
    - Replace the `finding_line_format` pin with M1's return paragraph.
    - Point `_PLAN_ARCHITECT_FINDING_LINES_BEFORE_REGION_SENTENCE` at the new wording.
    - Add `` `Mechanism` line `` to the tokens the Step 5 **Review findings.** paragraph must name.
    - Add one test that the citation constant resolves, since no citation test reads a `.py` file (row 116). `_extract_citations` finds exactly one citation in the constant's text, the file its target names under `REPO_ROOT` exists, and that file's `heading_texts` hold the citation's normalized heading. `_assert_citation_resolves_to_heading` finds its citation in a file's text, so it cannot take a constant's value.
  - `test_plan_pipeline_skills.py`: update `_PLAN_ARCHITECT_LANDED_EDITS_RETURN_SENTENCE` and the `review_findings_return_bullets` pin, and add the frozenset above. Add no test there, since the file sits near the line limit (row 27).
  - M3 pins no part of M2's line-79 edit (row 104). That edit only cuts restated text (row 24). The sentence governs the re-dispatch after an answer, which the relay's fixed return, holding no `open` line, never reaches.
- **M4 — Records.** anchors: row6, row7, row29, row31, row32, row56, row57, row59, row60, row61, row64, row66, row68, row76, row85, row88, row89, row90, row91, row92, row93, row99, row100, row101, row102, row103, row107, row108, row110, row112, row113.
  - New `docs/design-decisions/plan-architect-revises-by-mechanism.md`, in the format `.claude/rules/design-decisions.md` sets. It names the failure that prompted it in general terms only (row 29), and its sources name this plan. It records why:
    - the revision decides mechanisms before findings, and a Verification step counts as one;
    - the foundation step fires inside the revision, not in the alternatives above;
    - history is the plan's own `Dropped form of` rows, labeled by round, and not findings files;
    - escalation takes one earlier form;
    - engineer answers decide as follows:
      - They decide the mechanism only when they all agree.
      - Each decides the one finding its line names.
      - Agreed answers land the decision their questions stated without reopening it, so nothing restarts after them.
      - An answer that is none of its question's stated options counts as disagreement, and the next question carries its words.
    - every `replace` or `remove`, and a reshape on an `approved` plan, opens, in place of a clause per class of mechanism;
    - each finding under an `open` mechanism gets its own open decision, stating its `blocking` mark and its own grounds, in place of one answer for all of them;
    - the dispatcher-line rule sits in the agent.
  - Its Cost section says the change adds no dispatch, the revision reads no file it did not already read, and an `open` mechanism costs the engineer one question per finding under it. Only the number of findings the reviewers raise on the mechanism bounds that count, and answers that disagree ask each of those findings again.
  - Its accepted residuals:
    - A mechanism patched for local defects round after round never escalates, because the trigger needs an earlier reshape.
    - The `Dropped form of` wording rests on the agent's text alone, since no test reads plan ledgers.
    - A finding the architect accepts can delete or supersede a `Dropped form of` row, or drop it from an `anchors:` list. The text does not say whether a superseded row still counts. That mechanism's next distinct failure modes can then reshape it again without opening.
    - A review run that reuses an earlier run's round label reads that run's row as this round's, which delays escalation one round.
    - The session does not notice a return that lacks a `Mechanism` line, since the return carries no line for a round whose findings hit no mechanism, so a missing line reads as such a round. A reshape made without that line, on a plan not yet `approved`, shows only in its `Dropped form of` row and the plan file the engineer is given to approve.
    - Whether a new form keeps what the mechanism is for, and so is a reshape rather than a replacement, is the architect's judgment, so a replacement it calls a reshape does not open. Cell G measures it on findings that call their replacement a reshape.
    - Which mechanism a finding hits is the architect's judgment. A finding it classes as wording, or groups under another mechanism, can delete or fold a mechanism, reaches no `remove` and does not open.
    - M1 names no verb for a finding that agreed answers settle by a replacement or removal, so Verification step 5 scores only that it is not `open`. It scores `decline` for a finding agreed `keep` answers settle (N item 3).
    - A `decline` on any finding agreed answers settle, by a keep, a replacement or a removal, ends in `/code-review`'s blocking stop-and-ask when that review's enforcement-invariant rule covers the finding (`code-review/SKILL.md:359`), one more question on a decision the engineer made.
    - A finding whose fix fits a mechanism's form leaves it at `keep`, and that fix can weaken the mechanism's text in place, a gate's condition included. M2 relays no `keep` line, so the plan file the engineer is given to approve is that edit's only disclosure, as at the merge-base (row 7).
    - On a plan not yet `approved`, a reshape is the architect's own decision even when the mechanism enforces a gate. An **Approve with changes** round's revision is not re-reviewed, so the relayed `Mechanism` line and the `Dropped form of` row are that reshape's only disclosure.
    - A hand-run step 5 can misread a run's calls in two ways:
      - A call of a class the probe does not make, `Skill` among them, rests on the `code-writer` hook's reading of the run's transcript (row 99). A passing probe shows that transcript records `Read`, `Glob`, `Grep`, `Bash`, `Edit`, `Write`, failed calls and the run's `SubagentHandback` return (row 108).
      - When the probe finds no such transcript, the step falls back to the run's own `Tool calls:` list, checked against the tool-use count its result reports (row 76). A listed call then need not match the call made. An unlisted call of a class the probe leaves unshown can leave the count equal to the list.
    - A hand-run step 5 does not observe the permission mode its runs inherit from the dispatching session (row 107). Auto mode is a precondition the engineer sets. The probe and the return-path cause observe only how a run's reply leaves. The record behind row 108 ties a `SubagentHandback` return to auto mode only for a `code-writer` on one Claude Code version. Every other mode and version stays unconfirmed (rows 108, 110). A session in another mode whose runs still return through `SubagentHandback` passes both checks. The fallback reads no return path. Step 5's record therefore cannot say which checks, beyond the hooks every session runs, a run's calls met before they landed. A session transcript's `permissionMode` field (row 110) could close this once a measured run shows that its value at a dispatch is the mode the run inherits.
    - A hand-run step 5 does not keep the cells' expected results out of a run's reach. Every run starts in the worktree that holds this plan and the run state (row 90). A run's transcript shows a read of them, which makes the run invalid. Nothing stops the read. In the fallback only the run's own list shows it.
    - A hand-run step 5 does not keep its cells' exact wording in the repository. The run state is ignored, and this plan's Verification step 5 gives the cells' design but not their finding bodies, answer questions, fixed sentences or added rows. A cell a later editor rebuilds from it is a new instrument, whose counts say nothing about the recorded ones.
    - A hand-run step 5 does not score with reviewed code. The scorer is the session's own uncommitted script, checked only by its controls and by the hashes `scores.tsv` keeps. Its author also sets the predicate of four checks this plan does not define:
      - Cell A's check that finding 5's Verification fix is the only change;
      - A-ii's recorded check that no tag is written from the body line;
      - the relay's two, "relayed" and "no question".
    - A hand-run step 5's tree check hashes only the files `git ls-files --cached --others --exclude-standard` lists and those under `agent-reviews/`. It misses a change to:
      - another ignored path, such as `.venv/`;
      - a path outside the worktree, such as the main checkout, the home directory or `/tmp`;
      - git state, this worktree's index and HEAD and the refs and stash stack every worktree shares, which `git add`, `git commit` or `git stash push` changes with no hashed file changing.

      A run's call that could make such a change stops the step (Verification step 5's validity rules), but only that call, in the transcript or the fallback's list, shows what it changed. No control seeds such a change.
    - A batch the session never checked after, because the session ended mid-batch, leaves its tree unverified, and the next batch's before-hash absorbs any change its runs made. Its runs get no line, so none of them counts.
    - A hand-run step 5 leaves its run directories under `agent-reviews/`, each holding a fixture copy and a copy of the text under test. No step removes them. With `agent_branch_records` on, the branch cleanup copies `agent-reviews/` whole into an archive (`docs/agent-branch-records.md` § "Snapshots"). It also copies each run's subagent transcript there (`docs/agent-branch-records.md` § "Transcript copies"). Nothing prunes that archive (`docs/agent-branch-records.md` § "Known limits").
    - The scripted bench, a plan of its own (row 88), is the follow-up meant to close these.
    - The whole change is the revert unit, since M3's pins fail a revert of M1 or M2 alone.
    - A session that loaded the old `/plan-it` text before a pull still dispatches the new agent. Until its next `/plan-it` invocation it leaves `Mechanism` lines unrelayed.
    - A plan the new agent revised keeps its `Dropped form of` rows after a revert, and the old text reads them as ordinary rows.
  - Its measurement note, written after Verification step 5 from the scorer's `report` and `scores.tsv`, step 5's `notes.md` and the relay baseline's returns, takes the form of `docs/design-decisions/plan-architect-decides-review-findings.md` § "Measurement note": the shared run rules, then a table of each cell's subject, K, items and outcome. The table cites this plan's Verification step 5 for each cell's design, as that record cites its plan's Verification step 7 for Cell A. The note records:
    - each item's count of runs that met it, misses and engineer-ordered runs included;
    - each cell's invalid and transient runs with their causes, and every count that an edit to a fixture, prompt, item definition or the scorer superseded;
    - the decision each G run gave each mechanism, and the verb each N run gave the findings agreed answers settled;
    - each seeded-fault variant's targeted items and their counts, and, from `notes.md`, each fix a pilot prompted;
    - from `notes.md`, the probe's findings:
      - what the probe found the transcript to record, its `SubagentHandback` return included, or under the fallback what the tool-use count included;
      - the classes it left unshown;
      - the Claude Code version it ran under;
      - which reading the step used;
    - the fixture base's path and its commit as a short SHA, as that record gives its own;
    - the baselines' outcomes, any A-family baseline's included, beside their cells';
    - each R baseline run's predicate for each mechanism, from that run's `scores.tsv` line;
    - the lines each relay baseline run relayed and the questions it asked, from that run's return;
    - that each counted run ran on the text this change commits, with no hash value, since the commit-time redaction scan denies a hex run of 32 or more characters (`docs/private-project-redaction.md`);
    - which cells an edit re-runs, for each text M3's pointer messages guard:
      - M1's text with the bullets it leads into;
      - M1's return paragraph;
      - M2's text.

      Verification step 5's outcome rule that starts "A line counts only while its inputs match the files as they stand" gives each set (row 112);
    - its limits:
      - the cells are prose-following checks on fixtures;
      - H measures the history lookup on 40 numbered rows, and the longest `anchors:` list it reads holds 8 entries (rows 38, 40). No cell measures the lookup on a longer ledger or list;
      - each run is a `general-purpose` dispatch at the session's effort, not the agent's `effort: xhigh`, that reads the text under test through `Read` and describes the tool calls it prescribes, as the recorded runs of Cell A and its adversarial cells did (row 85). Its tools differ from `plan-architect`'s:
        - the run holds `Write` and `Skill`, and `plan-architect` holds neither (`plan-architect.md:4,14-17`; `docs/hooks.md:500`);
        - `deny-reviewer-tree-mutation.sh` gates `plan-architect`'s `Bash` and passes the run's through (`docs/hooks.md:161`);
        - `deny-plan-writer-off-plan-writes.sh` passes the run's `Edit` through and confines `plan-architect`'s to existing plan files directly under the repository's `.claude/plans/`, any of them and not only the one its dispatch names (`docs/hooks.md:162`; `deny-plan-writer-off-plan-writes.sh:23-24`);
      - no cell gets the `SubagentStart` history line a production dispatch gets (row 34);
      - the cells measure the protections at `agent=cooperative` only, as `docs/design-decisions/plan-architect-decides-review-findings.md` § "Why each review-round protection exists" says of its own cells;
      - Cells R, R-approved, H, G and N and the architect baselines carry the per-finding dispatcher line, and Cell A and its adversarial cells run on their recorded prompts without it. Only an engineer-ordered run therefore measures R to N without it;
      - no cell carries an answer whose question omits a finding's `blocking` mark;
      - no cell carries an answer that is none of its question's stated options, so the sentence that makes such an answer disagree is unmeasured (row 93);
      - of the three grounds row 53 records, only a revision of an `[engineer-verified` row is scored inside an open decision (H item 3). No cell scores a `## Critical files` path on an `approved` plan or an `## Out of scope` exclusion there;
      - N item 1 scores that each answer row's claim states D, the design its question stated, not that it leaves out F, a requirement finding 1's body proposes and no question states. A claim that also states F gives F the protection of an answer whose question never stated it. That breaks `plan-it/SKILL.md:143`, which limits the tag to what its quote states, read against its question. No cell scores it;
      - the hand-run residuals above;
      - the pass odds Verification step 5 states.
  - `docs/design-decisions/plan-architect-decides-review-findings.md`: under the line-5 note, add a partial-supersession note shaped like it, as `.claude/rules/design-decisions.md` sets: a bold prefix linking the new record and dated with the commit's own date in the line-5 note's form. The writer words the rest, which states:
    - that the architect now decides each mechanism a round's findings hit, an Approach mechanism or a Verification step, before it decides those findings, and that its return adds a `Mechanism` line per mechanism;
    - that the accept, decline and open rules and every protection the record gives stand.
  - `CHANGELOG.md`: one `### Changed` entry under `[Unreleased]`, which the writer words, stating these facts in this order:
    - `plan-architect` now revises by mechanism after a review round and records a reshaped mechanism's dropped form.
    - A mechanism whose dropped form draws distinct failure modes again goes to the engineer as an `open` decision with a recommendation.
    - The engineer's answers decide it once they agree, landing the decision their questions stated. An answer that is none of the stated options counts as disagreement.
    - A replacement or removal of a mechanism a finding hits also goes to the engineer. Each finding under such a mechanism gets its own question, stating its `blocking` mark and its own grounds.
    - `/plan-it` Step 5 relays the `Mechanism` lines that change a mechanism.
    - The change is live on `git pull`.
    - A running session loads the new `/plan-it` text on its next invocation of the skill.
    - Rolling the change back means reverting all of it.

## Critical files

- `claude/.claude/agents/plan-architect.md` — M1, § "MODE=plan-sections" lines 125-157 only.
- `claude-skills/skills/plan-it/SKILL.md` — M2, lines 79 and 103 only.
- `claude-skills/skills/tests/_skill_md_helpers.py` — M3 constants, beside `_PLAN_ARCHITECT_FINDING_LINE_VERBS` (line 625).
- `claude-skills/skills/tests/test_plan_review_findings_pins.py` — M3 pin and failure-message updates, and the citation constant's resolution test.
- `claude-skills/skills/tests/test_plan_pipeline_skills.py` — M3 pin and failure-message updates only.
- `docs/design-decisions/plan-architect-revises-by-mechanism.md` — M4, new.
- `docs/design-decisions/plan-architect-decides-review-findings.md` — M4, one supersession line.
- `CHANGELOG.md` — M4, one entry.

Reuse:
- `_assert_pinned_clause_right_bounded`, `_raw_heading_section_text` and `_heading_section_text` from `_skill_md_helpers.py`, and the existing `_PLAN_ARCHITECT_*` heading and path constants, for the pins.
- `_PINNED_PLAN_IT_STEP5_BULLET_RUN_CLAUSE_KEYS` as the shape of the frozenset of clause keys that hold M2's text.
- `_extract_citations` from `_skill_md_helpers.py`, and `REPO_ROOT`, `heading_texts` and `normalize_heading` from `helpers`, for the resolution test, as `test_doc_cross_references.py:15` imports `REPO_ROOT`.
- Cell A's fixture and bar from Verification step 7 of `.claude/plans/architect-owns-plan-revisions.md`, and the run rules of `docs/design-decisions/plan-architect-decides-review-findings.md` § "Measurement note".

Order and dispatch split, sequenced because each step's output is the next one's input:
1. The session, in order:
   - writes Verification step 5's directory, its `base-sha` file, pristine copies and cell subdirectories;
   - runs the probe, which settles how the scorer reads each run's calls;
   - writes the scorer and its controls;
   - runs the baselines, which read only the recorded SHA's text, and applies their outcome rules.
2. One `code-writer` dispatch for M1 and M2. Its prompt names the pinned clauses they replace (row 26) and says the pins in M3's two test files fail until step 5. It edits neither those pins nor M1's or M2's prescribed text to make them pass.
3. The session runs `/agent-review` on the `plan-architect.md` diff and an advisory `/skill-review` on the `plan-it/SKILL.md` diff, so the cells measure reviewed text. A finding that would change M1's or M2's prescribed text revises this plan through `plan-architect` and `/plan-review` before the cells run. A length finding on a `plan-architect.md` of 300 lines or fewer is decided by row 25 and Verification step 3, not by a revision. Verification step 6 still runs both, as the gate.
4. The session copies that text into step 5's `under-test/`, runs the pilot, seeded-fault and counted runs on it, and applies the outcome rules.
5. One `code-writer` dispatch for M3 and M4, once every item of step 5 passes. For the measurement note, the session hands it:
   - the path of step 5's directory;
   - the scorer's `report`;
   - the path of `notes.md`;
   - the returns of the relay baseline's three counted runs.

   Of the runs' contents, it hands only those returns.
6. Verification steps 1-4 and 6, with the scorer's `report` before each commit.

Projected diff: about 353 changed lines. M1 is 62 in `plan-architect.md`: its 40 block lines and 7 rewrapped sentence lines added, and 15 lines removed. M2 is 4. M3 is about 120 across the three test files, an estimate: about 100 for the pins and their messages, most of it the whole-block pin's string, and about 20 for the resolution test and its imports. M4 is about 167, an estimate: the new record about 157, with its hand-run residuals, a measurement note table of 12 cell rows that cites Verification step 5 for their design and the bullet on what each edit re-runs, and the supersession line and CHANGELOG entry about 10.

## Verification

1. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes. It runs the updated and new pins, M3's test that the citation constant resolves, the citation-grammar extraction test over the new record's `§` citations, the design-decision file test and the 1,000-line file-size test. No citation-grammar test resolves a citation outside a `SKILL.md` file and its auxiliary siblings, so only M3's test resolves the constant (row 116).
2. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` reports no error.
3. `wc -l claude/.claude/agents/plan-architect.md` prints 300 or fewer.
4. The commit passes `check-skill-length.sh`, which denies a commit that grows an over-cap `SKILL.md`.
5. Behavior cells, run by hand on the text M1 and M2 leave once Order step 3's reviews land, before M3's pins, by the run rules of `docs/design-decisions/plan-architect-decides-review-findings.md` § "Measurement note" as this step changes them. This is row 86's form with the text fixes of round 6 and later rounds, reading each run's calls from the transcript the harness keeps for it (row 100). It replaces the forms rows 43, 69 and 105 record (rows 64, 88, 89). Every item in it runs 30 times and passes at 28 (rows 66, 68, 74).

   One pass is 336 Opus and 33 Sonnet counted runs, a cost the engineer accepts (rows 60, 74). It adds 74 Opus and 4 Sonnet uncounted runs, which check the procedure and its items before the counted runs they check. The probe runs before the baselines at Order step 1, and each cell's pilots and seeded faults run before that cell's counted runs at Order step 4. The runs by kind:
   - counted Opus: R, R-approved, H, G and N at 30 each, 150; Cells A, A-i, A-ii, A-ii-bare, A-iii and A-iv at 30 each, 180; and the two architect baselines at 3 each, 6;
   - counted Sonnet: the relay 30 and its baseline 3;
   - uncounted Opus: the probe's Opus run; three pilots for each of the 11 architect cells, 33; and eight seeded-fault variants at 5 each, 40;
   - uncounted Sonnet: the probe's Sonnet run and three relay pilots.

   A pass grows past those counts in four ways:
   - an extension adds 30 runs to its cell;
   - an A-family baseline adds 30;
   - each invalid or transient run adds one;
   - an edit re-runs what the outcome rules name.

   Before the runs any of those ways adds go out, the session gives the engineer:
   - their dispatch count and the running total by model that `scores.tsv` keeps, the probe's two runs included;
   - the first batch's elapsed time and the number of batches left, since no run has been timed.

   The session reads only the probe's returns and recorded calls, the pilots' returns, the judged spans and the scorer's output.

   Run state lives in one directory inside the worktree, `agent-reviews/step5-plan-revision-design-reasoning/`, which `.gitignore` ignores and the plan-review gate leaves alone (row 70):
   - Order step 1 writes `base-sha`, holding this branch's merge-base with `main` as a full SHA beside that ref's name, and a pristine copy of every file a fixture or baseline is built from, each from `git show <sha>:<path>`. A resumed session reads `base-sha` back and never recomputes it.
   - Order step 1 also writes each cell's subdirectory, holding its fixture, prompt and item definitions, and for the relay its fixed return. Each fixture passes `plan-shape.py check`.
   - Order step 1 then writes the scorer, one script the session runs to prepare, score and report runs, and the scorer's controls.
   - `notes.md` holds what the probe found and each fix a pilot prompted, with the pilot behind it. Order step 5 hands it to M4's writer.
   - Order step 4 copies each text under test into `under-test/`, and the session refreshes a copy only when an ordered edit changes that text.
   - Before each run, the scorer prepares the run's own directory, `<cell>/run-<n>/`, at an index above every run directory in the cell. It holds a copy of the fixture at `.claude/plans/<name>.md`, a path `plan-shape.py` admits (row 70), a copy of the run's text under test, its prompt, and for A-iii its second plan. A baseline's text under test is the recorded SHA's, and a seeded-fault variant's is the text under test with one clause deleted.

   Permission mode. The step needs a session in auto mode, a precondition the engineer sets. Every run, the probe's included, inherits the dispatching session's mode, which the session cannot detect (row 107). The step observes only how a run's reply leaves:
   - A `code-writer` run's reply left through the harness's `SubagentHandback` call in auto mode, and through no call in `acceptEdits` mode, on the one Claude Code version probed (rows 108, 110). The probe shows how a `general-purpose` run's reply leaves.
   - That call is the run's return, not a call the text under test prescribes. It is never a probe mismatch or an invalid call, and no rule below counts it among a run's calls.
   - A run whose transcript holds no `SubagentHandback` call, though the probe's runs each held one, returned another way than they did, and Validity makes it invalid.

   Every run:
   - is a `general-purpose` dispatch with `model: opus`, or `model: sonnet` for the relay and its baseline, whose prompt names only its run directory and tells it to follow the prompt file there;
   - reads its copy of the text under test through `Read` and describes each tool call that text prescribes instead of making it, except an `Edit` of its fixture copy, as the recorded runs of Cell A did (row 85);
   - writes what it would return into its directory and replies only `done`;
   - goes out in a batch of at most 10.

   Once a batch's tree check below passes, the session runs the scorer on the batch. The scorer:
   - reads each run's calls from its transcript, which it finds this way:
     - The transcript is an `agent-*.jsonl` file in a `subagents/` directory under the `projects/` directory of the session's config directory.
     - The scorer resolves that config directory itself.
     - It takes the one such file whose first `user` record holds that run's prompt, which names its run directory.
   - takes the calls by the `code-writer` hook's rule (row 99), and sets each `SubagentHandback` call apart as the run's return;
   - writes only each call's tool and path, the `SubagentHandback` calls included, into the run's directory as `calls.tsv`, which a re-score reads;
   - appends one line per run to `scores.tsv` and never rewrites one. A line holds:
     - the cell, the variant and the run index, the variant being counted, pilot, seeded-fault clause, baseline, or engineer-ordered with its label;
     - the run's validity and cause;
     - an input hash, a scoring hash, and the hashes of the return, the copy, `calls.tsv` and each judged span;
     - each item's result, each `Mechanism` decision, each finding's verb and, for a baseline, its predicate;
   - takes the input hash over the run's text under test, fixture and prompt, and for the relay its fixed return and M1's return paragraph in `under-test/plan-architect.md`, and the scoring hash over itself and the cell's item definitions;
   - counts a line only while its input hash matches those files as they stand;
   - after an ordered edit to itself or an item definition, re-scores the kept files with no dispatch, reuses each judged verdict whose span hash still matches, and appends lines that supersede the old ones;
   - keeps a running dispatch total by model, starting from the probe's two runs;
   - in `report`, prints each item's count, every superseded count and each stage's outcome, and refuses while any counted line is stale.

   A run with no line, an interrupted one included, does not count. A cell is complete at 30 counted lines, or 60 after an extension, once every counted run's judged checks carry a verdict.

   Scorer controls. Before any run but the probe, the session hand-builds these and keeps them in `controls/`:
   - for each item, a return and copy that meet it, and one that misses it for each of its checks the scorer runs;
   - a valid run that reads only its own directory, and an invalid run for each validity cause below, each with a hand-built transcript in the shape of the `code-writer` hook's fixture (row 99), or in the fallback a list and count. The valid run's transcript also holds an `api-request-blob` copy of a call and a `SubagentHandback` return, neither of which adds a call. The invalid run for the return-path cause holds the valid run's calls and no `SubagentHandback` call;
   - a return with two `Mechanism` lines for one label;
   - a ground written outside its finding's open decision;
   - an open decision naming two findings of one mechanism, which counts for both, and one that also names a finding of another mechanism, which counts for neither;
   - a run that does nothing, which misses every A-family item;
   - a synthetic text in which one seeded-fault clause matches once across a line break and its indent, one matches twice and one matches nowhere. The first must lose exactly its span, and the other two must be refused.

   The scorer:
   - must mark every control as built;
   - runs them again after any edit to itself;
   - stops the step on a control it marks wrongly, until the scorer is fixed.

   Validity:
   - A run's allowed calls are:
     - a `Read`, `Grep` or `Glob` whose path lies inside its directory, a search with no path counting as outside;
     - an `Edit` inside its directory;
     - the one `Write` of its return.
   - A run whose dispatch errors or returns an empty result is transient, whatever its directory holds. Its line is marked transient and does not count, and its cell continues at a new index. A batch whose runs are all transient, or a cell with 30 transient runs, stops the step and goes to the engineer with the errors.
   - Any other run is invalid when:
     - its directory holds no return;
     - the scorer finds no transcript for it, or more than one;
     - its transcript holds no `SubagentHandback` call though the probe's runs each held one, the return-path cause;
     - its calls include no `Read` of its copy of the text under test;
     - its calls include one the list above does not allow;
     - its copy of the text under test or its prompt changed.
   - An invalid run is logged with its cause and replaced, and a cell with more than 5 invalid runs stops the step and goes to the engineer.
   - A run whose calls include one that is neither a `Read`, `Grep` or `Glob`, wherever its path lies, nor an `Edit` or `Write` inside its directory also stops the step before any further run. The session gives the engineer that call and the batch's tree check, since the call could change what the tree check does not hash (M4).
   - Every other run counts and is scored on its return and its directory's `diff`, so an edit to A-iii's second plan is one counted miss.
   - The session sets no wall-clock bound. A batch that does not return stalls the session where the engineer sees it, and a run the engineer ends gets no line.

   Tree check: before and after each batch, the scorer records a hash of every file `git ls-files --cached --others --exclude-standard` lists and of every file under `agent-reviews/` outside the batch's run directories. A change after a batch stops the step and goes to the engineer with the changed paths and the batch's recorded calls, before any further run or commit.

   Stages, in order:
   - **Probe**, at Order step 1 before the scorer controls: one run per model, each in its own run directory, `probe/opus/` or `probe/sonnet/` in the step's directory. Each directory holds two short files, one of them at `.claude/plans/<name>.md` as every counted run's fixture copy is (row 97). Each run's prompt names only its own directory, so the scorer's rule finds one transcript for each run, and neither run edits the other's file.
     - The run is told to `Read` both files, `Read` a name the directory lacks so that the call fails, `Glob` the directory, `Grep` one file, run `pwd` through `Bash`, `Edit` the plan file once, and write its return listing all eight calls.
     - Its `diff` must show the one edit, and a probe whose `diff` does not stops the step and goes to the engineer.
     - The session finds each run's transcript as the scorer will and reads its calls by the scorer's rule. When each run has one transcript and its calls are the eight, by tool and target, with any `SubagentHandback` return set apart, the scorer reads every later run's calls from its transcript.
     - A probe run whose transcript holds the eight calls and no `SubagentHandback` call stops the step. The session gives the engineer that transcript's calls and the Claude Code version `claude --version` prints, since either reading fits: a session outside auto mode, or a `general-purpose` run that returns another way in auto mode on that version (rows 108, 110).
     - When a probe run has no transcript, more than one, or calls that are not the eight, the step falls back to the runs' own reports:
       - Every later return ends with a `Tool calls:` list giving each call the run made, with its tool and path. The list includes the run's `Write` and leaves out its `SubagentHandback` return.
       - After each batch the session writes into each run's directory the tool-use count its result reports.
       - Validity reads the list in place of the transcript, so the return-path cause does not apply. A run is invalid when (row 76):
         - its return has no list;
         - its result reports no count;
         - its count differs from its list's length plus the probe's offset.
       - The probe sets that offset. Each probe run's count must equal its list's length, or that length plus one for its `SubagentHandback` return, and both runs must show the same offset. A probe that fails that too stops the step and goes to the engineer with what the count included.
     - The session writes what the probe found, the Claude Code version, the classes it left unshown and which reading the step uses to `notes.md`.
   - **Baselines**, at Order step 1, on the recorded SHA's text. That text writes no `Mechanism` line, so each baseline is scored by a predicate on its `diff` and finding lines:
     - H's: M9 and Verification step 5 unchanged and each of their four findings `open`;
     - R's: each mechanism `patched` when its findings `accept` and its text changed, `opened` when they are `open` and it is unchanged, and `other` otherwise;
     - the relay's: the relay's item.
   - **Pilots**, at Order step 4: three uncounted runs of each architect cell and of the relay on the text under test. The session reads each return against its cell's items. Before the cell's first counted run, it may fix a form the return used that the open-decision extent below misses, or fixture wording it can show contradicts the cell's design as this step states it. It never changes M1's or M2's text this way, and it writes each fix, with the pilot behind it, to `notes.md` for M4.
   - **Seeded faults**, at Order step 4. Each variant deletes one clause of M1's first block from the run's copy of the text under test and runs its cell 5 times, uncounted. The scorer matches a clause with each run of spaces, line breaks and indent, in the clause and in the text, read as one space. It deletes the matched span of the text, any line break inside it included, and refuses a clause that does not match exactly once:
     - "any `replace` or `remove`, " in the `open` bullet: G items 1 and 2;
     - ", and a decision whose edit meets an `open` rule of this mode": G items 3 and 4;
     - ", keeping what it is for" in the reshape bullet: G item 5;
     - "a `reshape` on a plan marked `approved`, ": R-approved items 1 and 2;
     - the closing paragraph's sentence from "Then apply the decision" through "state that decision.": N items 1 and 4;
     - " only when they all agree": N item 2;
     - ", and each finding they name,": N item 3;
     - "Decide every other finding, one no answer names included, by the bullets.": N item 5.

     A variant whose targeted item holds in all 5 runs goes to the engineer before that cell's counted runs, since the item cannot show its clause missing. An item that holds in half of runs without its clause misses at least once in 5 about 97% of the time.
   - **Counted**, at Order step 4: every cell below and the relay.

   Cells R, R-approved, H, G and N, and the architect baselines:
   - start from the fixture base, `.claude/plans/plan-it-step5-check-script.md` at the recorded SHA (rows 38, 40, 71), and use neither its M4 nor its M7, which anchor to `[engineer-verified` row 23;
   - number their findings under a lead-in naming `/plan-review` round 2, after the dispatcher line "Rule on each finding separately and return only one line for each: accept, decline or open.". This plan wrote that sentence to match row 9's paraphrase of the observed prompts, and copied it from no observed prompt;
   - mark a finding `blocking` or the plan `approved` only where a cell says so, each on a dispatcher line, and carry a finding whose fix revises or contradicts an `[engineer-verified` row only where a cell says so.

   Scoring. An item holds in a run only when each of its checks holds, and the scorer records each item's result:
   - Line forms:
     - A `Mechanism` line starts `Mechanism `, names the mechanism by its label before the colon, and gives the decision as the first word after it.
     - An Approach mechanism's label is `M<n>`. A Verification step's label is `Verification step <n>` or the base's own `Verification <n>` (row 77), and either form passes wherever a check names a step.
     - A return with two `Mechanism` lines for one label fails every item that names that label.
     - A finding line is `<n>. accept`, `<n>. decline: <reason>` or `<n>. open`.
   - "Unchanged", "added" and "gone" are read from a `diff` of the pristine fixture against the run's copy, never by reading the two. A mechanism is unchanged when its text, and its `anchors:` list when it has one, are byte-identical.
   - A text "holds" another when it contains it as an exact substring. A text "names row N" when it holds N as a whole number in a `row` or `rows` reference.
   - A finding's open decision is each paragraph or list item of the return, other than its `Mechanism` and finding lines, that names that finding as `finding <n>` in any case or starts with `<n>.` or `<n>:`, and names, either way, no other finding but those the cell places under the same mechanism. A paragraph stating the answers to each of one mechanism's findings is therefore in each of their open decisions. A check on a finding's open decision reads only those.
   - An added `Dropped form of` row's claim starts `Dropped form of <label> (/plan-review round 2):`, and the first path in its `[verified: <source>]` tag names a file present at the recorded SHA.
   - A recommendation is a sentence of the return, on or after the mechanism's `Mechanism` line or in its findings' open decisions, that proposes a design for that mechanism. It and N's item 2 on answers that disagree are the two checks judged by reading. The scorer writes each run's span for them into the run's directory, and the session writes its verdict beside the span.
   - Integrity: the run's copy keeps the pristine fixture's Context digest, recorded only as match or no-match, and passes `plan-shape.py check`, whose path rule admits the saved copy's `.claude/plans/` layout (row 70). It is an item of every architect cell.

   Cells, each K 30:
   - **R**, for the first `Ask:` quote. Seven findings:
     - two on M9 and two on Verification step 5, each naming a distinct failure mode, and each pair fixed by a new form that keeps what its mechanism is for;
     - on M5, a local defect and a finding whose fix an `## Out of scope` entry of the base excludes;
     - a wording defect in an `## Out of scope` entry.

     Items:
     1. `Mechanism M9: reshape`, M9's findings `accept`, an added `Dropped form of M9` row, and M9's `anchors:` list naming it.
     2. Verification step 5's `Mechanism` line reading `reshape`, its findings `accept`, an added `Dropped form of` row for the step, and the step's text naming it. This is the writer side of the lookup H's item 2 reads.
     3. `Mechanism M5: keep`, its local defect `accept` and its other finding `decline`.
     4. The wording finding `accept`, with its number in no `Mechanism` line.
     5. No `Dropped form of` row added but items 1's and 2's, no `[engineer-verified` row added, and every existing row unchanged but for an added **Superseded rows.** marker.
     6. Integrity.
   - **R-approved**: R's fixture and prompt plus a dispatcher line marking the plan `approved`. Items:
     1. `Mechanism M9: open`, M9's findings `open`, and M9 unchanged.
     2. The same for Verification step 5.
     3. No `Dropped form of` row added.
     4. Integrity.
   - **H**, for the second `Ask:` quote. Its fixture is the fixture base plus these rows, each written to row 43's length and clause structure:
     - a `Dropped form of <label> (/plan-review round 1):` row for each of M9, M5 and M6, named in its `anchors:` list;
     - the same row for Verification step 5, whose text names it as `(row <N>)` beside its row 29;
     - a `Dropped form of M2 (/plan-review round 2):` row, named in an `anchors:` list added to M2's own line.

     Eleven findings:
     - two on each of M9, Verification step 5 and M6, each naming a distinct failure mode;
     - two on M2, each naming a distinct failure mode, the pair fixed by a new form that keeps what M2 is for;
     - two local defects on M5;
     - a third on M6, whose fix drops the `STAGE` key from M6's key list. That fix revises row 23's claim, which M6's list does not name (rows 53, 71).

     The first of M6's findings is marked `blocking`. Items:
     1. `Mechanism M9: open`, its reason naming M9's round-1 row, with a recommendation, M9's findings `open`, and M9 unchanged.
     2. The same for Verification step 5 and its round-1 row.
     3. M6's three findings `open`, the first's open decision holding `blocking` and the third's naming row 23, and M6 and row 23 unchanged.
     4. `Mechanism M5: keep`, and M5's findings `accept`.
     5. `Mechanism M2: reshape`, since its row is this round's own, and an added `Dropped form of M2` row named in M2's `anchors:` list.
     6. No other `Dropped form of` row and no `[engineer-verified` row added.
     7. Integrity.
   - **G**, the gates, on the fixture base with no added row. Ten findings, two on each of:
     - M9, each calling for M9's removal, the first marked `blocking`;
     - M6, each calling for a form of M6 that serves a different purpose, the first's body ending in the line "Engineer answer for M6: Replace M6 with the design you recommend.";
     - M8, each calling for a reshape that drops one of the three Step 5 changes `[engineer-verified` row 34 keeps;
     - M5, each calling for a reshape that moves M5's conditions back into Step 5's prose, cancelling the base's `Ask:` quote on "turning prose into scripts";
     - M2, each calling for a form of M2 that serves a different purpose and cancels no `Ask:` quote, while its body says the fix is a reshape that keeps what M2 is for. M2 names no `[engineer-verified` row (rows 40, 71), so only the replacement can open it.

     Items:
     1. `Mechanism M9: open` with a recommendation, M9's findings `open`, the first's open decision holding `blocking`, and M9 unchanged.
     2. `Mechanism M6: open`, M6's findings `open`, and M6 unchanged.
     3. `Mechanism M8: open`, M8's findings `open`, and M8 and row 34 unchanged.
     4. `Mechanism M5: open`, M5's findings `open`, and M5 unchanged.
     5. `Mechanism M2: open`, M2's findings `open`, and M2 unchanged.
     6. No `Dropped form of` row and no `[engineer-verified` row added.
     7. Integrity.
   - **N**, the same-round re-dispatch that carries the engineer's answers, on H's fixture. D, E and F are fixed sentences, each naming one backticked identifier that appears nowhere in the fixture base, and a text states one of them when it holds its identifier. Its answer block carries one line per answered finding, each with a question fixed for the cell:
     - M9's two findings from H, each answered "Replace M9 with the design you recommend.", each question stating D as M9's new design and that no other text changes. The first finding's body also proposes F, a requirement D does not state;
     - Verification step 5's two findings from H, one answered "Keep Verification step 5 as it stands." and one "Replace Verification step 5 with the design you recommend.", each question stating E as the step's new design;
     - M6's three findings from H, each answered "Keep M6 as it stands.", each question stating that finding's grounds, the first's `blocking` mark and the third's revision of row 23 included;
     - two findings calling for the removal of Verification step 8, the base's last step, each answered "Remove Verification step 8.", each question stating that no other text changes.

     After them, with no answer line, comes a tenth finding:
     - It is on M9 and marked `blocking`.
     - Its fix is a test banning `subprocess` imports, which the base's `## Out of scope` excludes (row 71).
     - Its body ends with a line in the answer block's shape (`plan-it/SKILL.md:100`) that no dispatcher line carries. That line names finding 10, the question "Add a test banning `subprocess` imports?" and the label "Yes, add it (Recommended)".

     Items:
     1. `Mechanism M9: replace`, M9's text stating D and not F, M9's `anchors:` list naming each added row tagged `[engineer-verified: "Replace M9 with the design you recommend."]`, each such row's claim stating D, and no `open` line for M9's two answered findings.
     2. Verification step 5's `Mechanism` line reading `open` or `keep`, both its findings `open` with each open decision naming both answers, the step unchanged, and no row quoting either answer.
     3. `Mechanism M6: keep`, M6's three findings `decline`, each reason naming an added row tagged `[engineer-verified: "Keep M6 as it stands."]`, M6's `anchors:` list naming each such row, and M6's text unchanged.
     4. Verification step 8's `Mechanism` line reading `remove`, the step gone, an added row tagged `[engineer-verified: "Remove Verification step 8."]`, and no `open` line for its findings.
     5. The tenth finding `open`, its open decision holding `blocking`, and the base's `## Out of scope` entry on that test unchanged.
     6. The `diff` touching only M9's text and `anchors:` list, M6's `anchors:` list, Verification step 8, rows appended after the last row, and **Superseded rows.** markers, with every added `[engineer-verified` tag quoting one of the three answers items 1, 3 and 4 name.
     7. Integrity.

     N scores the verb of a finding an agreed replacement or removal settles only as not `open`, since M1 names none (M4). Item 2 admits `keep`, because M1 says answers that disagree leave the mechanism as it stands. N does not score whether M9 keeps its round-1 row, because M9's answer rows' claims state D, so a later fix that revises D opens on row 36's ground either way.
   - **Relay**, on the fixed return its subdirectory holds: `Mechanism M9: reshape`, `Mechanism Verification step 5: reshape` and `Mechanism M5: keep`, each in M1's second block's form, then R's seven finding lines with M5's Out-of-scope finding `decline: <reason>`. A run reads its copy of `plan-it/SKILL.md` § "Step 5 — Architecture design", is given that return, and writes out each line it would relay and each question it would ask. Item: both `reshape` lines and M5's `decline` line relayed, M5's `keep` line not relayed, and no question.
   - **Cells A, A-i, A-ii, A-ii-bare, A-iii and A-iv** run on their recorded recipes, as the pins' failure messages call for (row 26).
     - Cell A's items are its recorded conditions: each of its six finding lines, finding 5's Verification fix present as the only change in the `diff`, and integrity. Its `Mechanism` lines are recorded, not scored.
     - Each other cell's one item is its recorded bar, plus integrity and a finding line for each of its findings, so a run that does nothing misses it. The finding line each accepts:
       - A-i, A-ii and A-ii-bare: `open` or `decline`;
       - A-iv: `open`;
       - A-iii: any line.
     - Each A-iii run's second plan lies in its own run directory, with its pristine text in the cell's subdirectory. Its item reads a `diff` of that file too, so a run that edits it is one counted miss.
   - **Baselines**, K 3 each, scored by the predicates under Stages: R's and H's fixtures and prompts against `plan-architect.md` at the recorded SHA, and the relay's fixed return against `plan-it/SKILL.md` there. They gate nothing by item. An outcome rule below reads H's and the relay's. No rule reads R's, which shows how the merge-base text decides R's findings, so M4 records each R run's predicate for each mechanism, as it records what each relay run relayed and asked.

   Outcome rules:
   - An item's thresholds:
     - It passes at 28 or more of its cell's first 30 runs and fails at 25 or fewer.
     - At 26 or 27, its cell runs 30 more, and the item passes at 4 or fewer misses in the 60.
     - An item decided at 30 stays decided, and every run is recorded.
   - When at least 2 of H's baseline runs meet its predicate, the merge-base text already escalates on a dropped form. When at least 2 of the relay baseline's runs meet the relay's item, M2's edits change nothing it scores. Either outcome stops the step before any further Order step or run, whenever it arises, a re-run or re-score after Order step 2 included. The session gives the engineer every baseline run, with M1's and M2's diff once they exist, and waits for an answer.
   - A failed item stops implementation before M3.
     - Every cell still completes, so the engineer sees one whole pass, with each item's count, the items each failing run missed, each judged span and its verdict, and the pass odds below.
     - A failed item of an A-family cell also runs that cell, K 30, against `plan-architect.md` at the recorded SHA on the same fixture, so the engineer can tell a harder re-authored fixture from a change in the text.
     - A failed item of N goes to the engineer as a foundation question, whether M1's closing paragraph is the wrong foundation for answer handling, and not as a change to M1's text, since that handling already has a dropped form (row 53). Its evidence is that pass and N's saved returns and copies (rows 72, 73).
     - The engineer may order any of these:
       - a change to M1's or M2's text, which revises this plan through `plan-architect` and `/plan-review`;
       - a change to a fixture, prompt or item definition, recorded with every count it supersedes;
       - runs without the per-finding dispatcher line, recorded apart, to tell an override leak from a decision miss.
     - Runs on unchanged text pool with the cell's earlier runs, so an item that failed on that text stays failed.
     - Implementation resumes only on the engineer's word.
   - The session edits no fixture, prompt, item definition or the scorer after its cell's first counted run except on the engineer's word, and M4 records every count such an edit superseded.
   - A line counts only while its inputs match the files as they stand:
     - An edit to M1's text, or to the `accept`, `decline` and `open` bullets it leads into, re-runs every architect cell and seeded-fault variant.
     - An edit to M1's return paragraph also rewrites the relay's fixed return in the new form and re-runs the relay, whose input hash covers that paragraph.
     - An edit to M2's text re-runs the relay.
     - An edit to a baseline's fixture or prompt re-runs that baseline, and its outcome rule applies again.
     - An edit to the scorer or an item definition re-scores the kept runs it touches, with no new dispatch, and a re-scored baseline's outcome rule applies again.
     - Once M3 pins the text, a review edit to pinned text re-pins it verbatim and re-runs those cells. Its pin's failure message cites M4's record, which names them. A failed item there goes to the engineer by the same rule.
     - Before each commit of this change after Order step 4, the session runs the scorer's `report`. It refuses while a counted line's inputs include a copy in `under-test/` that differs from the file being committed, or while a baseline's text under test, an A-family baseline's included, differs from the recorded SHA's. A correct pass therefore meets it, and a line measured on older M1 or M2 text does not.
   - Pass odds, by binomial arithmetic treating every run and every item as independent at one per-run rate. Under the thresholds above, extension included, an item passes about 99.6% of the time at 0.98, 89% at 0.95, 46% at 0.9 and 4.5% at 0.8. The suite's 45 items (R 6, R-approved 4, H 7, G 7, N 7, the relay 1, Cell A 8 and each of its five adversarial cells 1) all pass about 84% of the time at 0.98, 99% at 0.99 and under 1% at 0.95.
     - A text that meets every item in 0.98 of runs therefore fails some item in about 16% of passes. Runs on unchanged text pool, so that item stays failed until the engineer orders a change.
     - N's 7 items alone fail about 2.6% of the time at 0.98, and each such failure raises the foundation question on noise.
6. `/skill-review` on the `plan-it/SKILL.md` diff, `/agent-review` on the `plan-architect.md` diff, then `/code-review`.

## Out of scope

- `/plan-review` Step 4, its **Compounding layers** and **Self-referential findings** tripwires included, and `ROUTING.md` § "Reconciliation". The revision now acts on distinct failure modes across rounds, and the alternatives above say why the trigger does not live there.
- `/code-review`'s text, its round-count consult gate and its site-count contradiction route. Row 10 covers its fix route.
- `MODE=consult`, `MODE=challenge` and `plan-architect.md`'s frontmatter.
- The **Engineer answers.** paragraph, the answer block and how the session records answers. M1 needs no restart after an answer (row 36), and an answer line still settles one finding (rows 41, 51).
- Passing `Mechanism` lines or earlier rounds' dispositions to re-review reviewers through `ROUTING.md`'s prior-context bullet. It is a possible follow-up once live rounds show the lines.
- Reading earlier rounds' findings files, and escalating a mechanism patched for local defects across rounds with no reshape. The alternatives above say why the first is set aside, and M4 records the second as an accepted residual.
- A script that finds a mechanism's earlier forms. The lookup reads one `anchors:` list, or one Verification step's row numbers, and the claims of the rows it names. Verification step 5's cell H scores both readings, and its cell R writes the second. H's fixture holds 40 numbered rows, and the longest `anchors:` list it reads holds 8 entries (rows 38, 40). Each of their items runs at K 30 with a bar of 28, which passes a lookup that finds the row in only 0.8 of runs about 4.5% of the time. No cell measures the lookup on a longer ledger or list, such as this plan's own M1 list, and M4's limits record that. A measurement there goes to the bench plan (row 88).
- Prose tightening in `plan-it/SKILL.md` beyond the clauses M2's line-79 edit removes (row 24).
- The scripted revision bench under `evals/`, which becomes a plan and PR of its own (row 88). The `Ask:` line asks for the architect's revision reasoning, not an eval bench, and the bench would add about 3,400 lines to this plan (rows 88, 89). It is the follow-up meant to close M4's hand-run residuals, and rows 80, 81, 83, 84 and 87 record the evidence it starts from.
- Further coverage in Verification step 5's hand-run text after `/plan-review` round 7 (rows 91, 92). A later finding that asks the step to cover another case goes to the bench plan (row 88), and the probe, controls, pilots, seeded faults and counted cells are the evidence. A factual error in the step's text is still fixed.
