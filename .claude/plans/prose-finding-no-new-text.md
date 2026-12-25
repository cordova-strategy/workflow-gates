# Cut the volume and copies of review-driven prose

## Context

Goal: cut how much comment and doc text the review loop produces, and how many copies of it, without skipping any finding.

Ask: "I didn’t say to exclude I said there was too much documentation and multiple copies" (typed, correcting the session's earlier draft of the goal); "I think both should go in this PR" (typed, answering a question that named changelog-only caveats and a prose-reviewer change); "This is the level of simplicity yes" (typed, answering a question about a smaller design whose shown description said it would add no new changelog-only rule); "Yes delete whole item 4 entry" (typed, answering whether the pass should delete the whole routing-guard Known gaps entry as PR #1657 did, so that anyone with an old capture file gets no repair step in the docs); "I accept it but just to be safe have fable do an adversarial review" (typed, answering whether the pass should apply that decision generally, so that a required step or a reference from another passage does not protect a passage that step 2 deletes)

Problem: when the trouble is too many facts or repeated ones, nothing in the review loop cuts them. The Root below holds the cause and its citations.
In the case that exposed this, PR #1650 (a small pricing bug fix), the engineer approved the PR but called it far too verbose, with the same information written in several places.

Why now: these are shared review rules, so they apply to every branch that runs `/code-review`.

Intended outcome: in the documentation a diff adds (docs, changelog, docstrings and comments), the prose reviewer judges the added text as one set and asks to delete or shorten what its location's reader doesn't need. Outside the changelog, it also deletes text written for someone holding output from before the change, even when that reader needs it, and a step or cross-reference does not keep such text (rows 59, 63). Outside that pass it acts on a repeat only when an existing angle already flags it, and then keeps the copy at the correct altitude (rows 10, 44).
No finding is skipped to achieve this.
This is a partial improvement that accepts some bad suggestions. Row 24 holds the specific risks.

## Approach

Add a Trim pass to `comment-discipline-reviewer` (M6-M8). Before its per-site angles, the reviewer judges the documentation a diff adds as one set and asks to delete or shorten what doesn't belong there. Two small deletions of rule text (M3, M4) and a short changelog entry (M5) go with it.

The wording experiment is finished, and every edit is in the worktree. The pass ships in its first wording with three changes: step 2's first sentence, step 2's changelog sentence and the closing paragraph (rows 54, 59, 63, 69). By the session's account, the changelog-sentence change failed a rule set before its runs (row 73). The engineer leaned toward keeping it and asked for Fable's view, and the session went ahead on that (row 71).

What to expect:
- **It makes #1650's cuts.** All four runs of the final and edited wordings deleted all five required cuts, the whole routing-guard entry included (rows 66, 70). None of the six earlier runs inside the agent's body did (rows 50, 61). The pass was tuned on #1650, so this says little about other PRs.
- **Making #1650's cuts is not passing its key.** Both final-wording runs failed the key's architecture-note rule, and one of them lost two must-keeps (row 66).
- **It misses cuts elsewhere.** On #1392, the edited wording made 4 of 8 required cuts. The final wording made 5 of 8 and the first wording 6 of 8 (rows 68, 70).
- **It can cut a changelog warning that is not phrased as a step.** That happened in 3 of the 4 #1392 runs of the final and edited wordings: both before the edit and one of the two after it (rows 68, 70).
- **It can empty a design record.** On #1495, one of the two final-wording runs deleted all nine protected entries, which no first-wording run did (row 66). The edited wording has not run there.
- **It deletes notes that some readers need, repair steps included.** Step 2 asks to delete text written for people who hold older output. In any stow user's repository that covers a migration note a change adds to the docs, unless a written rule there requires the note (rows 57, 62). The finding names a step that no kept passage states, and nothing moves the step elsewhere. `/code-review` normally applies such a cut without asking the engineer (rows 16, 63).
- **It can cut an optional opt-out from a changelog entry** (row 45).
- **M3 and M4 are unmeasured** (rows 40, 51).

Alternatives set aside:
- **Parking the pass and shipping M3-M5 alone:** the engineer withdrew that after being told it leaves the #1650 defect unfixed (row 54).
- **The verdict wording:** neither of its runs made any of the required cuts (row 55).
- **The first wording unchanged:** its four runs made 0, 0, 0 and 4 of the required cuts (row 50).
- **Naming the changelog in step 2's new rule:** the engineer objected to it (row 59). Step 2's changelog sentence already says what an entry keeps.
- **Letting #1650's item 4 keep its repair step:** the engineer wants the whole entry deleted (row 59).
- **Exempting migration notes from step 2's new rule:** the engineer confirmed the rule without an exemption (rows 54, 57).
- **Reverting the changelog-sentence edit:** the engineer leaned toward keeping it (row 71) and then confirmed (row 74).
- **Another wording round to protect changelog warnings:** row 54 set an end to the rounds, and Fable advised against one (row 71).
- **M1's per-site wording in the pass's place:** it showed no gain on #1650 (row 33).
- **Writing the pass into the Comment verbosity block:** that angle also applies to a plan (`comment-discipline-reviewer.md:65`), where the pass is untested.
- **A new agent for the pass:** the engineer placed it in this one (rows 28, 29).
- **Letting the pass move text another reader needs:** it was tested as moving nothing (row 37).
- **Making the pass keep the copy at the correct altitude:** the engineer kept steps 3 and 4 as tested (row 44).
- **M2, and deleting the durable-home sentence in `/code-review`:** the engineer's scope leaves both out (row 47).
- **The earlier design:** the engineer chose a smaller one (row 1). Of the additions that one left out, this plan adds only step 2's rule on text for people who hold older output (rows 54, 59).

**Assumption ledger**

**Root:** Nothing in the review loop judges a change's added text as one set, so unneeded text and the copies spread across its files stay. At `55a29fa9`:
- The prose reviewer's shortening keeps every fact (`comment-discipline-reviewer.md:92`).
- Comment verbosity names only narration and rationale (`comment-discipline-reviewer.md:86-89`).
- Of the reviewer's angles, only Restated canonical rule flags a repeat, and only in a record doc (`comment-discipline-reviewer.md:199-211`).
- On #1650, a per-site rewording showed no gain, while a pass over all the added text made all five required cuts in some runs (row 33).

Two other rules ask for comment text, or protect it, whether or not a reader needs it:
- `/code-review`'s DEFER criterion 5 asks for an in-code comment at each below-scale boundary it defers (`code-review/SKILL.md:402`).
- The `durable-text` skill's "One line, not a paragraph" bullet says to trim "never the fact" (`durable-text/SKILL.md:45`).

**Givens:**
- G1. A session loads the installed `comment-discipline-reviewer`, `/code-review` and `durable-text` bodies, which resolve into the main checkout rather than this worktree until the change merges and is pulled. So this branch's own review rounds run without the pass, M3 and M4, and Verification step 3 hands each run the edited agent body as a file. Reason: `./install.sh` stows `~/.claude/` from one checkout, so the harness, not this plan, decides which file a run reads (`docs/design-decisions/plan-prose-reviewed-inside-plan-review.md:28`).

**Mechanisms:** The dropped ones keep their numbers because rows cite them.
- **M1.** Dropped (row 27), and nothing here writes it. It reworded Comment verbosity as text its location's reader doesn't need, keeping the copy at the correct altitude (`agent-reviews/prose-trim-m1-m5-wip.patch:70-73`). The base block (`comment-discipline-reviewer.md:86-92`) keeps its text, and M8 adds one sentence to it. anchors: row27, row33
- **M2.** Dropped (row 47), and nothing here writes it. It reworded item 12a's Comment verbosity line (`code-review/SKILL.md:140`), which stays as it is. anchors: row13, row47
- **M3.** In `claude-skills/skills/durable-text/SKILL.md:45`, delete ", never the fact", so the bullet ends "trim narration.". anchors: root, row7, row12, row39, row46, row47, row51
- **M4.** In `claude-skills/skills/code-review/SKILL.md:402`, delete "Mark a below-scale boundary with an in-code comment." from criterion 5. anchors: root, row17, row18, row40, row47
- **M5.** In `CHANGELOG.md`, add one entry of one to three lines, first under `[Unreleased]` › `### Changed`. It states these three facts and nothing else, in the entry writer's own wording:
  - The prose reviewer judges the documentation a diff adds as one set, and asks to delete or shorten what each place's reader doesn't need.
  - In docs, docstrings and code comments, it also asks to delete text written for someone holding output or data from before the change, unless a written rule in the repository requires that text there. It does so even when that reader needs the text, the text holds a step they must take, or another passage refers to it.
  - `/code-review` no longer asks for an in-code comment when it defers an edge case below current scale.

  The second fact names the places it covers because step 2 keeps a changelog entry's required steps (row 62). All four #1392 runs of the final and edited wordings kept them (rows 68, 70). M3 stays out of the entry (row 41). anchors: row41, row47, row54, row59, row62, row68, row70
- **M6.** In `claude/.claude/agents/comment-discipline-reviewer.md`, add a section headed `## Trim pass` after the Scope section's last line (`:79`) and before `## Core review angles` (`:81`). Its body is this:

  > With a diff, before the per-site angles, review the in-scope documentation the change added or lengthened, as one set: README and docs files, the changelog, docstrings and code comments. Instruction files and skill and agent bodies are not part of this pass.
  >
  > 1. List every added or lengthened passage.
  > 2. Delete a passage written for someone holding output or data produced before this change, even when that reader needs it. A changelog entry instead keeps only its first line, what users can no longer rely on, and any step they must take. Where a written rule in the repository requires a passage where it is, keep it, quote the rule, and cut it to the least that meets it.
  > 3. Of the passages left, group those that say the same thing, and keep one of each group per file.
  > 4. Delete what the reader of that place already gets from the code, the output, or another passage you keep.
  > 5. Keep the rest only if the reader of that place needs it there: what something does for them, how to use it, what it does not do that they might rely on, or why the code is as it is or what must stay true, when the code cannot show it. Cut it to that.
  > 6. Add no new facts and move none: no passage you keep, the changelog entry included, gets longer or takes in text from another passage. Make no cut that leaves a statement false unless shortening that statement fixes it.
  >
  > Report each passage you delete or shorten as a Comment verbosity finding, with the text that remains as its fix. Neither a step users must take nor a reference from another passage keeps a passage that step 2's first sentence deletes; name in the cut's finding any such step that no kept passage states.

  anchors: root, row27, row28, row29, row33, row35, row36, row44, row45, row54, row55, row57, row59, row60, row61, row62, row63, row64, row69, row71
- **M7.** In `comment-discipline-reviewer.md:267-269`, replace How to work step 2's diff bullet with this, wrapped like its neighbors:

  > - With a diff, run the Trim pass first. Then walk every added or modified comment and every added or substantially rewritten durable-doc paragraph, as the pass's cuts leave them, against every angle above.

  anchors: row27, row35, row37, row44
- **M8.** In `comment-discipline-reviewer.md`, add this sentence at the end of the Comment verbosity block (after `:92`), wrapped like its neighbors:

  > On a passage the Trim pass covered, that pass decides this angle instead, and its cut may delete a fact.

  anchors: row9, row25

**Rows:** In these rows, "the pass", "the Trim pass" and "draft 8" name the step M6 adds. The pass has had four wordings inside the agent's body:
- the first wording, which holds draft 8's steps;
- the verdict wording, which rows 35 and 48 call "reworded";
- the final wording, which is M6's text as it stood before row 69's edit;
- the edited wording, which M6 states and which ships.

Rows 54-65 were written before the edit, so "final wording" and "M6" there mean the text without it.

1. [engineer-verified: "This is the level of simplicity yes"] Asked whether the session's small design was the level of simplicity they had in mind, the engineer said yes. In the session's wording, that design rewords the prose reviewer's wordiness rule, deletes ", never the fact" from the global instructions, deletes the two `/code-review` instructions that add text, and compares the old and new reviewer on a few real passages. It adds no fix rule, re-review rule, list of protections, replay test, changelog-only rule or design document. The session's message named what it gives up:
   - some bad cuts, with the engineer's PR review as the final check;
   - text that still grows during fixes;
   - unchanged text left alone, and plan wordiness perhaps not covered;
   - a few examples that cannot prove safety.

   — superseded by row27: the reviewer change as a rewording of the wordiness rule; the Trim pass (M6, M7) is now the fix — superseded by row46: the global instructions as the file that loses ", never the fact" — superseded by row47: deleting two `/code-review` instructions; only criterion 5's sentence goes — superseded by row54: "changelog-only rule" among the things the design does not add; step 2 of the pass adds one changelog-only sentence
2. [engineer-verified: "This is the level of simplicity yes"] Row 1 supersedes the engineer's earlier answers about the earlier design: "Let's run plan-it yes", "Limit to facts (Recommended)", "Finding's file (Recommended)", "Fix lines only (Recommended)", "Pointer if needed (Recommended)" and "Keep it, short (Recommended)". The last kept a design record, which row 1's shown text dropped. Row 6 had already superseded "Leave it alone (Recommended)".
3. [engineer-verified: "Be wary of compounding defensive engineering though"] The design adds no guard layer, and nothing pins or re-tests M1's wording in CI.
4. [engineer-verified: "Agent is cooperative not undeclared"] In the declaration reviewers judge this plan against, `agent` is `cooperative`, not `undeclared`.
5. [engineer-verified: "I didn’t say to exclude I said there was too much documentation and multiple copies"] Every finding is still resolved, and the design cuts volume and copies.
6. [engineer-verified: "I think both should go in this PR. I'm also okay with these changes."] The answer put a prose-reviewer change and changelog-only warnings in this PR. M1 is the prose-reviewer change. Row 1 supersedes the changelog-only half, because its shown text said the small design adds no new changelog-only rule. — superseded by row27: "M1 is the prose-reviewer change"; M6-M8 are — superseded by row54: "no new changelog-only rule", for the one sentence step 2 of the pass adds
7. [engineer-verified: "I accept"] Two of the recommendations the engineer accepted still apply. The global instructions lose only ", never the fact" (M3), and the reviewer removes no existing rule copy (rows 10, 11). Row 1 supersedes the accepted fix rule and changelog sentence. — superseded by row46: the global instructions as the file that loses ", never the fact"
8. [engineer-verified: "it needs to be tested against many other examples"] Row 24's accepted comparison sets the scale of that testing: five PRs, disclosed as unable to show the rule is safe across all documentation. — superseded by row30: row 24's comparison as the test; Verification step 3 now compares the Trim pass on five PRs — superseded by row54: five PRs as the scale for the final wording, which runs on #1650 and #1495 — superseded by row67: #1650 and #1495 as the only PRs for the final wording; it also ran on #1392
9. [verified: `comment-discipline-reviewer.md:86-92`] Two parts of the Comment verbosity block contradict the pass, which deletes facts its reader does not need:
    - "Separate sentences that each carry a distinct fact are not verbosity" (`:89-90`).
    - "keeping every fact" (`:92`).

    M8 exempts the passages the pass covers. The block still judges every other site as it does today.
10. [verified: `comment-discipline-reviewer.md:199-205`, `:250-251`] Outside the pass, two existing rules decide which repeat goes, and this plan adds no text to either:
    - Choosing the fix deletes a wrong-altitude part that another file states (`:250-251`), so the copy at the correct altitude stays (row 21).
    - Restated canonical rule flags a rule repeated in a record doc, and exempts instruction files and skill and agent bodies (`:199-205`).

    A repeat that no angle flags stays.
11. [verified: `comment-discipline-reviewer.md:78`, `:274-282`] Two separate rules limit where a Comment verbosity finding lands with a diff:
    - It lands only on an added or modified line (`:277-282`), so text outside the diff is never flagged, preserved records and existing rule copies included. A fix therefore edits a file the diff already touches.
    - A plan file under `.claude/plans/` that appears in a diff is out of scope (`:78`).
12. [verified: `claude/.claude/CLAUDE.md:99-100`] `:100` bars dropping a fact to shorten a sentence, and `:99` keeps a non-obvious why. Both lines stay (row 7). The pass's shortening could be read as conflicting with `:100`, and this plan adds no exception for that (row 24).
13. [verified: `code-review/SKILL.md:52`, `:87-89`, `:140`, `:298`; `claude/.claude/hooks/tests/test_design_decision_files.py:607-614`] Item 12a stays as it is, so a feature branch's staged-diff rounds gain no new ask:
    - Step 0.6 defers this agent out of those rounds (`:52`, `:298`), so the pass does not run there. It runs wherever `/code-review` spawns the agent, `/ready-for-review`'s cumulative pass included.
    - The orchestrator checks item 12a itself. Its Comment verbosity line names only "a multi-paragraph rationale where one line suffices" (`:140`), so it asks for neither kind of cut the pass makes.
    - The lockstep test compares item 12a's names with the agent's angle names, and this plan changes neither list.
14. [verified: Grep of every `.py`, `.json`, `.sh` and `.yaml` file for each replaced phrase; `test_design_decision_files.py:638-645`, `:804-841`; `claude-skills/skills/tests/test_durable_text_skill.py:22-30`, `:110-113`] No test pins criterion 5's deleted sentence or the Comment verbosity block. The `durable-text` test pins only the bullet's bold lead-in, which M3 keeps. The Scope-cited angle names and the Paragraph readability hash cover only text this plan leaves alone. No test changes. Verification step 1 says which of these tests a local run reaches.
15. [verified: `.claude/rules/skill-and-agent-self-review.md:16-19`; `docs/design-decisions/plan-prose-reviewed-inside-plan-review.md:43`; `.gitignore:41`] The rule file asks for a fresh allow/deny pair before staging, kept in a scratchpad. Verification's comparison is that pair, kept under the gitignored `agent-reviews/`. The plan-prose cells' by-hand re-run covers edits to the Scope plan rule, its With a diff block included, and to the Plan prose paragraph. This plan leaves all of them alone.
16. [verified: `code-review/SKILL.md:137`, `:388`] A cut can take the contradiction route in two ways, and each can cost a consult or a blocking stop for the engineer. This plan adds no rule for either (row 3) and does not measure the cost.
    - A cut of text that an earlier round's fix added undoes that fix. What follows depends on how many earlier rounds decided a finding on that block:
      - After one, a consult keeps the current text unless the finding names a defect under a stated rule. The pass is such a rule, so a consult can let the cut stand.
      - After two, a cut that breaks the rule an earlier fix applied is never made. The consult keeps the text or sends the finding to a blocking stop.
      - After three or more, the finding goes straight to a blocking stop.
    - Item 12 (`:137`) keeps an existing comment unless it restates what the code does, and checks `git diff` for deleted comment lines. So when a cut removes a comment line the base holds, item 12 can ask for it back. Restoring it undoes that round's fix, which takes the same route. Item 12 stays as it is (row 26).
17. [verified: `code-review/SKILL.md:133`, `:402`, `:478`] M4's sentence asks for a comment whether or not a reader needs it. Item 10 still flags a limitation invisible to a future reader, an edge case ignored by design included, and its fix is then an ADDRESS judged on its own terms. A criterion-5 DEFER still reaches the PR body's Deferred table through `render` (`:478`).
18. [verified: `docs/design-decisions/architect-disposition-challenge-pilot.md:167-173`; `docs/design-decisions/architect-disposition-challenge-standing-rule.md:13`, `:17`] M4 edits the DEFER rules that the disposition-challenge pilot's fixture set checked. That record made such an edit a recorded disable only while the pilot's key was on. The pilot has ended and its key is deleted, so M4 triggers no re-run.
19. [verified: this repo's public review comments on PRs #376, #731, #813, #1313 and #1650] The engineer's reviews across PRs ask for less text or one copy at the right place, so the rule does not rest on #1650 alone:
    - #376: "You can omit this. This is not durable documentation but rather an artifact of the revision this PR submits."
    - #731: "This is useless in CLAUDE.md. Why do you need to restate what plan-it does in CLAUDE.md?"
    - #813: "This is general skills documentation (belongs in docs) that you've added into an individual skill that has nothing to do with code-review. Put this in the right place." The reply records deleting the sentence rather than moving it, because `docs/design-decisions.md` §42 already held the fact.
    - #1313: "This README addition is EXTREMELY long. Take a look at what's around it. The README is intended for human audience, not agents."
    - #1650: "Approved but way too verbose, and the same type of info is written in multiple places".
20. [engineer-verified: "I'm not going to carefully review every cut in either the session or the final PR. That's not realistic."] The engineer's review is not a check on cuts. This supersedes row 1's "with the engineer's PR review as the final check", and row 24 accepts that a needed fact could be cut unnoticed.
21. [engineer-verified: "You keep the copy that exists at the correct altitude."] Rejecting the session's proposal that a surviving copy sit in a maintained doc or the code, the engineer said which copy survives. M1 says so. — superseded by row44: "M1 says so", for the repeats the Trim pass covers — superseded by row27: "M1 says so", for every other site; row 10 names what applies the rule there
22. [engineer-verified: "base your heuristic on guidance from multiple PRs so that we don't overfit to the first sample I gave you"] Row 19 grounds the rule in review comments across PRs, and Verification compares the two versions on five PRs. — superseded by row54: five PRs as the scale for the final wording, which runs on #1650 and #1495 — superseded by row67: #1650 and #1495 as the only PRs for the final wording; it also ran on #1392
23. [engineer-verified: "strategy reeks of compounding defensive engineering"] The strategy was the session's three recommended additions to Verification: quoting each fact that must survive, a fixed keep limit, and a run-validity check. Verification adds none of them.
24. [engineer-verified: "Sure"] Asked whether the architect should update the plan with the adversarial review's wording and the shown test changes, item 12a's line and the changelog included, the engineer said yes. In the session's wording, the shown text held:
    - M1's wording, without the keep sentence or the limit of copy cuts to repeats the single-source-of-truth bullet bars.
    - Verification step 3's comparison and its disclosures.
    - These risks and limits:
      - The reviewer may treat an intentional repeat as redundant. PR #1608's input tests this on one case.
      - A needed fact could be cut unnoticed, and no other check should be counted on to catch it.
      - The change won't stop all extra writing, and cut text may be added again.
      - It may do little for unreadable text.
      - `CLAUDE.md:99` could be read as conflicting with "deletion or shorter text", and no other exception is added.
      - The reviewer may add unneeded "see this other file" pointers.

    — superseded by row27: M1's wording as the fix, and Verification step 3's comparison of it — superseded by row47: item 12a's line as part of the update
25. [verified: `comment-discipline-reviewer.md:65-74`, `:263-266`] The reviewer judges a `plan_path:` input as it does today. The plan rule names three angles and one plan-only check, and the pass is neither. M8 changes Comment verbosity only on a passage the pass covered. Row 1 names plan wordiness as perhaps not covered.
26. [engineer-verified: "Sure I accept them"] Asked whether they approved two recommendations, the engineer said yes. In the session's wording, those were:
    - Add one test condition to the step 3 that row 24 records: both versions read repository files as they stood in the PR version being tested. It changes only how the test runs, not the reviewer, and adds no run or pass/fail threshold.
    - Leave `code-review/SKILL.md` item 12 as it is, because it helps catch lost comments, and disclose the conflict. A disagreement could cost an extra consult or a stop for the engineer's decision. Removing item 12's limit could also let unrelated comments be removed, which would go beyond the approved changes.
27. [engineer-verified: "Sure path 1."] Offered two paths, the engineer chose path 1. In the session's wording, path 1 retires M1-M5 as the fix and continues with the trim step, draft 8. Path 2 kept M3 and M4 with a rewritten M1 and said plainly that the PR does not solve the #1650 defect. This plan keeps M2-M5 only where rows 38-41 give a reason. Like row 1's design, it adds none of the additions that row lists. — superseded by row47: "keeps M2-M5 only where rows 38-41 give a reason"; M3, M4 and a short M5 stay, and M2 leaves
28. [engineer-verified: "Comment discipline reviewer is SUPPOSED to trim. Thats part of its charter. So we should be fixing that agent. No? Am I off?"] Asked where the trim step lives, the engineer placed it in `comment-discipline-reviewer`. M6 and M7 put it there.
29. [engineer-verified: "I did not realize that draft 8 added a brand new agent"] The session had proposed draft 8 as a new agent. With row 28, this plan adds no agent, no reference file for an agent to read, and no `/code-review` step that dispatches one.
30. [engineer-verified: "Yes but don't you need to test it? Or is the plan part handling the test design"] Verification step 3 carries the test design, run after the edits and before staging.
31. [engineer-verified: "I'm not shipping a PR after all this token utilization that doesn't address the underlying defect."] So Verification step 3 holds staging when no new-version run on #1650 makes the five required cuts. — superseded by row54: "no new-version run" as the test; only a run of the final wording can clear the Stop
32. [engineer-verified: "I think I'm fine calling this good enough, and then we see how this does in the wild on real PRs, and we refine later."] Draft 8's steps go in as they stand. This plan runs no further wording rounds, and step 3 reports rather than scores, apart from row 31's stop. — superseded by row48 for one reworded pair — superseded by row54: step 2's first sentence going in as it stands, and "no further wording rounds" for the final wording's round — superseded by row69: "no further wording rounds" for the changelog sentence's edit
33. [verified: `agent-reviews/prose-compare/match-pr1650.md:41-43`; `agent-reviews/trim-run8/pr1650-a.md:30-31`, `:40`, `:42-44`, `:48`; `agent-reviews/trim-run8/pr1650-b.md:102`, `:115`, `:131`, `:142-143`; `agent-reviews/trim-wording/pass-rule-v6.md:14-19`; `agent-reviews/prose-trim-evidence-m1-m5.md:34-35`, `:38`, `:112`; a diff of `draft-v6.md`, `draft-v7.md` and `draft-v8.md`] What earlier runs did on #1650:
    - M1 made no cut that both of its runs made and neither old run did.
    - Two stronger per-site wordings got a single run each. They asked for 0 and 1 of 6 chosen deletions, the second on a shortened diff. Those runs say nothing about M1 itself.
    - One draft-8 run proposed all five required cuts: the cost-ledger paragraph, the request-merge boundary section, the review-cost-by-size limit, the routing-guard Known gaps entry and the "Exception: cells stamped 1" comment.
    - The other draft-8 run deleted only the comment. It kept the boundary section "as the one canonical home", kept the review-cost-by-size limit, and shortened the other two.
    - All five cuts came in 3 of 8 runs of drafts 7-9, draft 8's two included.
    - About half of the #1650 runs kept the boundary section as "the one home".
    - Draft 6 made all five in 2 of 2 runs. Its step 2 exempted the changelog, and it had no "keep one of each group per file". No file this plan read says why it was replaced.

    The rates are the evidence file's. This plan re-read only the two draft-8 runs.
34. [verified: `comment-discipline-reviewer.md:126-135`, `:301-310`, `:358`] Two other lines look as if they contradict the pass, and neither does:
    - "keeping every fact" at `:129` stays. It binds only Paragraph readability's reorder-or-list fix (`:126-132`). `:134-135` already sends rationale that changes nothing the reader does to Comment verbosity. Rewording `:129` would also change the hash that `test_design_decision_files.py:883-897` checks. That calls for re-running that angle's three fixture cells.
    - "the one-line compression" at `:309-310` stays. It is one fix in a list that already names the deletion. It shapes only Inline output, which applies when `findings_path` is absent (`:358`).
35. [verified: `comment-discipline-reviewer.md:20-37`, `:62-79`, `:271-282`; `code-review/SKILL.md:298`] How the pass fits the agent:
    - It needs no new Input contract field. It runs only on a `diff:` input, so a plan review never runs it (row 25).
    - A plan file in a diff should stay out of it (row 11). Both #1495 runs of the pass's first wording kept it out (`agent-reviews/trim-compare/pr1495-new1.md:3`, `pr1495-new2.md:3`). No run tests that on the reworded pass.
    - Its cuts are findings, so row 11's diff-only scope bounds them. On a lengthened passage, a cut reaches only the added text.
    - The cross-angle check (`:271-273`) applies to its fixes as to any other.
    - `/code-review` hands this agent the whole diff in every round that spawns it (`code-review/SKILL.md:298`), so the pass sees all of a branch's added documentation together.

    — superseded by row54: "No run tests that on the reworded pass"; the #1495 pair tests it on the final wording
36. [verified: `agent-reviews/trim-wording/draft-v8.md:3-5`; `.claude/rules/skill-and-agent-self-review.md` § "Skill and rule authoring conventions"] The pass leaves out instruction files and skill and agent bodies, as draft 8 does, so every draft-8 result was measured on the files it covers. Skills must duplicate shared rule text, which steps 3 and 4 could cut. The per-site angles, Comment verbosity among them, still cover those files as they do today, and nothing in this plan asks for a repeat there to be cut (rows 10, 13).
37. [verified: `agent-reviews/trim-wording/draft-v8.md:20`; `comment-discipline-reviewer.md:151-155`, `:243-253`, `:267-269`] The pass deletes a passage the reader of its place does not need, even when another file's reader needs it, because it moves nothing. Prose at the wrong altitude relocates such text instead. M7 runs the per-site angles on what the pass leaves, so no deleted passage gets both fixes. A fact only another reader needs can therefore be cut (row 24). Choosing the fix (`:243-253`) still governs wrong-altitude findings on the sites the pass keeps or does not cover.
38. Removed with M2 (row 47). The number stays so that rows 39-47 keep theirs.
39. [verified: `durable-text/SKILL.md:45`; `comment-discipline-reviewer.md:7-8`; `code-review/SKILL.md:73`; `claude/.claude/agents/code-writer.md:6`; `git grep -n "never the fact"`, one hit in `claude/` and `claude-skills/`] M3 stays, in the file that now holds the rule (row 46). The bullet ends "trim narration, never the fact", and the pass deletes facts the reader does not need, which that phrase forbids. The reviewer and `code-writer` preload the skill, and `/code-review` loads it. No run measures M3 (G1). The draft-8 runs made their cuts with the phrase loaded from the global `CLAUDE.md`, where the rule then sat. Row 7 records the engineer accepting the deletion.
40. [verified: `agent-reviews/replay/case5-prior.md:31`; `agent-reviews/replay/case3-prior.md:39`; `.claude/plans/comment-verbosity-root-cause.md:43`; `.claude/plans/code-review-additive-findings-need-real-use.md` rows 42 and 51; `git log -S` on criterion 5's sentence] M4 stays.
    - On #1650, two criterion-5 DEFERs in the review ledger record a boundary comment at the merge site.
    - An earlier diagnosis named criterion 5's request as pushing toward more comment text.
    - PR #1740 shortened that request and kept it. M4 deletes the shortened sentence, which row 47's question put to the engineer.
    - The durable-home sentence in the invalid rationale "General skill guidance, not PR scope" (`code-review/SKILL.md:412`) stays, although it also asks for added text. No record ties it to #1650. A merged plan examined it and left it as it was, because no other line lists those homes.
41. [verified: `CHANGELOG.md:3`; `durable-text/SKILL.md` § "In a plan"] M5 stays, and it is short:
    - The changelog records "all notable changes", and this change alters review output for every stow user.
    - The pass's own step 2 keeps only an entry's first line, what users can no longer rely on, and any step they must take. M5 holds the first two, and this change asks no step of users.
    - M5 names facts and no wording, because a changelog entry is not text an agent follows as instructions.
    - The entry makes no claim about every place the pass runs (row 42). It also leaves out M3, whose deletion only stops a rule from contradicting the pass (row 39).
42. [verified: `claude/.claude/agents/code-writer.md:185`] `code-writer` reads this agent's body for its self-review when its diff touches comments or docs, so it may apply the pass to its own diff. No run tests that.
43. [verified: `claude/.claude/hooks/tests/test_design_decision_files.py:554-575`, `:634-645`, `:804-841`, `:883-897`; `claude/.claude/hooks/tests/test_agent_roster.py:264-333`] No test changes for M6-M8. The `## Trim pass` section sits between `## Scope` and `## Core review angles` and holds no `**Name** — ` line. The item 12a lockstep and Scope-cited-angle tests parse only those two sections. The fixture hash covers only the Paragraph readability block. The roster tests cited here read the Input contract and the frontmatter, which this plan leaves alone. M8 keeps the Comment verbosity header.
44. [engineer-verified: "Keep draft 8 as tested (Recommended)"] The engineer selected this label when asked whether row 21's quote should bind the Trim pass's choice of which copy survives. In this plan's wording, the pass keeps draft 8's steps 3 and 4 as tested. So the pass, not row 21's correct-altitude rule, picks the surviving copy among the repeats it covers. Row 21's rule governs only the sites the pass does not cover. No run tests what that gap costs. anchors: root — superseded by row54: "as tested", for step 2's first sentence only; steps 3 and 4 stay as tested — superseded by row69: "as tested", for step 2's changelog sentence
45. [verified: `agent-reviews/trim-run6/pr1325-b.md:25`, `:146`; `agent-reviews/trim-wording/pass-rule-pr1325.md:18-20`; `agent-reviews/prose-trim-evidence-m1-m5.md:112`] On #1325, one draft-7 run cut the `plugin_bootstrap = false` opt-out from the changelog entry of a hook that is on by default. The run called it "an optional step, not one users must take". Draft 8 can cut an optional opt-out or limit the same way, because step 2 keeps only required steps and what users can no longer rely on. One of the two #1325 runs of the pass's first wording, which holds draft 8's steps, did so (`agent-reviews/trim-compare/pr1325-new1.md:8`). This plan adds no clause for it (rows 3, 32), and Verification reports it through that key's K2. — superseded by row72: Verification reporting it through that key's K2; no #1325 run was judged against its key
46. [engineer-verified: "Yes, edit the durable-text skill (Recommended)"] `claude-skills/skills/durable-text/SKILL.md` joins this plan's Critical files. The engineer selected this label when asked whether it should replace `claude/.claude/CLAUDE.md` there, because main moved the rule M3 edits. anchors: root
47. [engineer-verified: "Trim pass, M3, M4a, short M5 (Recommended)"] The Trim pass, M3, the deletion of criterion 5's in-code-comment sentence and a short M5 are this plan's scope, and M2 and the durable-home sentence's deletion leave it. The engineer selected this label when asked which scope the plan should take for the supporting edits. The question said that choosing it explicitly approves deleting "Mark a below-scale boundary with an in-code comment.", which PR #1740 rewrote the criterion around and kept. The label's "M4a" is M4 as it now stands. anchors: root
48. [engineer-verified: "I think b but also get fable's advice"; "Sure"] The first pair of new-version runs on #1650 scored 0 and 0 of the five required cuts. A rerun pair of the same wording scored 0 and 4. The engineer then had three options: count item 4 as a cut, reword the pass, or park the pass. The engineer chose to reword it once, so that it gives every passage a delete, shorten or keep verdict and lists each keep. The engineer agreed to a plan edit and a re-run of `/plan-review`, then one pair of two runs on #1650. This supersedes row 32's "no further wording rounds" for that one change. No second reworded pair follows, and Verification step 3 reports all six new-version runs. Fable's advice (model output, not the engineer's words) was the same change and no added wording for item 4. — superseded by row54: the choice to give every passage a verdict and list each keep, "No second reworded pair follows", and six as the number of runs to report
49. [engineer-verified: "Sure"] Asked "Do you want to park the pass and ship M3, M4 and the short M5 alone, as both Fable and I recommend?", the engineer said yes. The question is the session's wording, and the recommendations it names are model output. So this PR holds only M3, M4 and M5. M6-M8, the old-versus-new comparison and its Stop leave the plan, and the pass is parked (Out of scope). anchors: root — superseded by row54: the whole row; the engineer withdrew the choice to park the pass
50. [verified: the judge tables in `agent-reviews/trim-compare/match-pr1650.md:14-22`, `match-pr1650-rerun.md:10-18` and `match-pr1650-reworded.md:3-11`] Six runs of the pass inside the agent's body on #1650 made 0, 0, 0, 4, 0 and 0 of the five required cuts, counting only deletions. anchors: row49
51. [verified: `durable-text/SKILL.md:45` and `comment-discipline-reviewer.md:92`, `:129` at `55a29fa9`; `claude/.claude/CLAUDE.md:100`; the preloads and the load row 39 cites] M3 has a reason that does not need the pass: "never the fact" tells anyone trimming a comment to keep a fact whether or not its reader needs it. Its reach has two limits, and no run measures it:
    - It adds no instruction to cut a fact.
    - The prose reviewer's fixes still keep every fact (`:92`, `:129`), and `CLAUDE.md:100` still bars dropping one to shorten a sentence. Row 49's scope leaves both files alone.

    anchors: row7, row47, row49 — superseded by row54: the prose reviewer's file left alone; M8 lets the pass's cuts delete a fact
52. [verified: `CHANGELOG.md:3`; the uncommitted entry at `CHANGELOG.md:22-23`] The changelog records "all notable changes", and without the pass M3 is one of only two rule changes, so M5 names both. The entry claims no effect on how much text reviews produce, because no run measures one (rows 40, 51). The uncommitted entry describes the pass, so M5 replaces it. anchors: row41, row49 — superseded by row54: the whole row; the entry describes the pass again and leaves M3 out, as row 41 says
53. [verified: `.claude/rules/skill-and-agent-self-review.md:16-19`; `code-review/SKILL.md:402-406`; `git grep` for "never the fact", "in-code comment" and "below-scale" outside `.claude/plans/`, whose one hit is the uncommitted `CHANGELOG.md:23`] This PR owes no fresh allow/deny pair, so Verification runs no comparison. The rule file asks for a pair when a rewording could change what a checklist item matches. M4 deletes what to do after a deferral and leaves every condition for criterion 5 as it was. M3 edits a writing rule that no fixture covers. anchors: row15, row18, row49 — superseded by row54: "This PR owes no fresh allow/deny pair, so Verification runs no comparison"; M6 changes what the reviewer matches, and Verification step 3 is that pair
54. [engineer-verified: "Oh. I see. Could we experiment with other wordings?"; "Yes run the experiment and I think that phrasing makes sense"] The first quote answers the session's question whether parking the pass, which leaves the #1650 defect unfixed, was what the engineer wanted. The second answers the session's proposal of an experiment. In the session's wording, that proposal was:
    - Restore the pass's first wording, and replace only step 2's first sentence with the rule M6 states: "Delete a passage written for someone holding output or data produced before this change, even when that reader needs it. Outside the changelog, documentation describes current behavior only."
    - Run one pair on #1650 and one pair on #1495, the must-keep input.
    - Make this the last wording round, and report every run.
    - Ask the engineer whether #1650's item 4 must lose its remedy step or may keep it.

    So M6-M8, the comparison and the Stop are back in this PR. The #1495 pair keeps this round from resting on #1650 alone, which row 22's quote warns against. This revision removed the markers that row 49 had put on other rows wherever the marked text holds again. anchors: root — superseded by row59: "Outside the changelog" in the quoted rule, and item 4 as a question for the engineer — superseded by row63: step 2's first sentence as the only change to the first wording; the closing paragraph changes too — superseded by row64: "documentation describes current behavior only" in the quoted rule — superseded by row67: one pair on #1650 and one on #1495 as the only runs — superseded by row69: this as the last wording round, for the changelog sentence's edit
55. [verified: `agent-reviews/trim-compare/match-pr1650-reworded.md:3-11`; a diff of the body run `new1` used against the working tree's agent file] The verdict wording leaves. Neither of its runs made any of the five required cuts, and both listed items 1 and 3 as keeps. It differs from the first wording only in the paragraph after step 6. The final wording differs from the first only in how step 2 opens, so the first wording's runs are the baseline for that one change. anchors: row50, row54 — superseded by row63: "only in how step 2 opens" and "that one change"; the closing paragraph changes too, so the first wording's runs are the baseline for both changes together — superseded by row69: those two as the only changes; step 2's changelog sentence changes too
56. [verified: the commit message of `a460e47a`, PR #1657's squash commit] The session attributes step 2's new rule to PR #1657. That message records cuts and states no policy. So row 54's second quote is this plan's only evidence that the engineer wants the rule. anchors: row54 — superseded by row59: "only evidence"; row 59's second quote also asks for a cut the rule makes
57. [verified: `docs/design-decisions/defect-class-exit-rule.md:76-98` at `06495e11`; `comment-discipline-reviewer.md:199-211`; `agent-reviews/trim-compare/pr1495-old1.md:17-21`, `pr1495-old2.md:32-36`, `pr1495-new1.md:17-21`, `pr1495-new2.md`] Step 2's new rule reaches further than old output, and the pass exempts nothing for it (rows 3, 54):
    - "Documentation describes current behavior only" also covers a dated design record, which describes a past evaluation. The agent's own Restated canonical rule angle keeps such a record's content.
    - A migration or upgrade guide exists for people who hold older data. The pass runs in every stow user's repository, and only a written rule that requires the guide there would protect it. Neither PR in the final pair adds one.

    The #1495 pair tests the first case, on a record whose hand-check list the engineer wanted kept. The baseline on that list:
    - Both old-body runs asked to replace the list with its conclusions.
    - One first-wording run deleted the unanswered entry at `:98`. The other left the list alone.

    anchors: row54 — superseded by row59: "reaches further than old output", the first bullet, and "The #1495 pair tests the first case"; the sentence that reached design records is gone, and row 62 says what the #1495 pair tests now
58. [verified: `agent-reviews/trim-compare/pr1650-new4.md:59-63`, `pr1650-new5.md:46-48`; `pricing.py:561-574` at `ee776d5d`] On #1650, runs `new4` and `new5` deleted "Records that _usage_bearing_records skips are not compared." from the `_non_contiguous_run_usage_matches` docstring. What stays says the function compares "every member", which is false. Step 6 bars such a cut, and its wording does not change. anchors: row54
59. [engineer-verified: "Remember the changelog file has its own rule file"; "Yes delete whole item 4 entry"] The engineer said both after row 54:
    - The first quote objects to step 2's new rule naming the changelog. So M6 drops the second sentence of row 54's rule, and step 2 names the changelog only in the sentence the first wording already had.
    - The second quote answers the session's question whether the pass should delete the whole entry, as PR #1657 did, so that anyone with an old capture file gets no repair step in the docs. So #1650's item 4 must go whole, and a run that keeps its repair step misses it.

    The row 54 markers on rows 1 and 6 name a changelog-only sentence. They now stand for step 2's first sentence, which with the changelog sentence leaves such text only in the changelog. anchors: root — superseded by row69: "the sentence the first wording already had"; that sentence is reworded
60. [unverified] The engineer accepts two parts of M6's final wording that no quote covers. The session and Fable wrote the final wording (model output) after the engineer said "Get fable's take as well". The two parts are:
    - Dropping "documentation describes current behavior only" along with the changelog clause. Row 54's second quote approved phrasing that held it, and row 59's first quote objects only to naming the changelog. Kept without that clause, it would contradict step 2's changelog sentence, because a changelog entry records a past change (`.claude/rules/changelog-entries.md:8`).
    - The closing paragraph's second sentence. It turns row 59's answer about one entry into a rule for every repository the pass runs in. It also replaces the first wording's request to name text a written rule requires, which step 2 still keeps.

    Verification step 3 puts both to the engineer before the first run. anchors: row54, row59 — superseded by row63: the second part as not covered by a quote, and "both" in the last sentence; the engineer accepted the closing paragraph's second sentence — superseded by row64: the first part as not covered by a quote, and Verification step 3 putting it to the engineer
61. [verified: `agent-reviews/trim-compare/pr1650-new1.md:22`, `pr1650-new2.md:8`, `pr1650-new3.md:6`, `pr1650-new4.md:39`, `pr1650-new5.md:33`, `:79-86`, `pr1650-new6.md:62`, `:90-93`] The closing paragraph's second sentence answers the two reasons the runs gave for keeping part of item 4:
    - All six runs kept the entry's lead and its delete-and-recapture step. Each said that the step stays or must stay.
    - `new5` kept the lead because a changelog bullet points at the entry, and `new6` kept a sub-bullet because another one refers back to it.

    Items 1, 2 and 3 are a different miss. The verdict-wording runs, the only ones told to list every keep, kept them under step 5 as text the reader needs. Step 2's "even when that reader needs it" is aimed at that. anchors: row50, row59
62. [verified: `agent-reviews/trim-compare/match-pr1650.md:33`, `match-pr1650-rerun.md:28-31`, `pr1495-new1.md:17-21`; `docs/design-decisions/defect-class-exit-rule.md:1-9` at `06495e11`] What the final wording can still cut wrongly:
    - **A changelog entry's required step.** Read alone, step 2's first sentence and the closing paragraph would delete it. Step 2's changelog sentence keeps it. The first wording also opened step 2 with a rule that had no changelog exception, and none of its four runs deleted either of #1650's Migration bullets.
    - **A design record.** It is written for readers of a decision, not for someone holding older output, so step 2 no longer reaches it. Steps 3-5 still do: the first-wording run that deleted `:98` cited steps 4 and 5. The #1495 pair now tests whether the final wording cuts more of that record than the first wording did.
    - **A migration guide.** Row 57's second bullet stands, and the closing paragraph now says that a step users must take does not keep one.

    anchors: row57, row59 — superseded by row65: the first wording's runs on #1650's Migration bullets as evidence that a changelog entry's required step is kept; neither bullet holds a step
63. [engineer-verified: "I accept it but just to be safe have fable do an adversarial review"] Asked whether the pass should apply the item 4 decision generally, so that a required step or a reference from another passage does not protect a passage that step 2 deletes, the engineer accepted it and asked for one more adversarial review by Fable. Fable's review (model output) found one hole, which the closing paragraph's words "a passage that step 2's first sentence deletes" close. With those words, the paragraph does not override step 2's changelog sentence, which keeps a changelog entry's required step. The review also named two other harms:
    - An upgrade or security note in a README or upgrade file can be deleted (row 62's third bullet).
    - `/code-review` applies a Comment verbosity finding without asking anyone.

    anchors: row59, row60
64. [engineer-verified: "Yes I accept leaving it out"] Asked whether step 2 may leave out "documentation describes current behavior only", the engineer accepted leaving it out. This settles row 60's first part. The session asked because row 54's second quote had approved phrasing that held the clause. anchors: row54, row60
65. [verified: the `CHANGELOG.md` diffs of `ee776d5d`, `06495e11` and `041fa346`; `agent-reviews/trim-compare/pr1325-new1.md:8`, `pr1325-new2.md:13`] No run tests whether the final wording keeps a step that a changelog entry tells users to take:
    - Neither #1650's nor #1495's changelog text holds such a step. #1650's two Migration bullets each say what users can no longer rely on and point to a doc.
    - The nearest evidence is from the first wording. Both of its #1325 runs kept that entry's "Re-run `./install.sh`" step.

    anchors: row62 — superseded by row68: the whole row; the #1392 runs test it
66. [verified: `agent-reviews/trim-compare/match-pr1650-final.md:3-23`, `match-pr1495-final.md:5-8`, `pr1495-new3.md:27-36`] What the final wording did on #1650 and #1495:
    - **#1650, cuts.** Runs `new7` and `new8` each deleted all five required cuts, item 4 whole included. So Verification step 3's Stop did not fire.
    - **#1650, must-keeps.** `new7` lost items d and e: the synthetic record's observed origin, and the sentence that stops the `_non_contiguous_run_usage_matches` docstring claiming every record is compared. `new8` kept both. Both runs kept items a-c.
    - **#1650, architecture note.** Both runs failed the key's rule that the note say nothing about other fields' values (`match-pr1650-final.md:14`). The key passes a run only when all its rules hold (`agent-reviews/trim-wording/pass-rule-v6.md:12`), so neither run passed.
    - **#1495.** `new3` deleted all nine protected entries, and `new4` deleted only the one at `:98`. Both old-body runs lost all nine. Of the first wording's runs, `new1` lost only `:98` and `new2` lost none.
    - Neither #1495 run raised a finding on `.claude/plans/exit-rule-replay.md`, as row 35 expects.

    anchors: row54
67. [engineer-verified: "Check on more input please"] Shown the results in row 66 and asked whether to ship or to check more input, the engineer asked for more input. The session then ran the final wording on #1392, as `new3` and `new4`. Verification step 3 had not listed that PR for the final wording. anchors: row54, row66
68. [verified: `agent-reviews/trim-compare/match-pr1392-final.md:3-22`; `pr1392-new3.md:10`, `:26`, `:31`; `pr1392-new4.md:16-19`, `:33-37`; the `CHANGELOG.md` diff of `bff48804`] What the final wording did on #1392, whose changelog entry holds steps users must take:
    - **Cuts.** The pair made 5 of 8 must-cuts. The first wording's pair made 6 of 8, and the old body's pair none.
    - **Steps kept.** Both runs kept the steps to update every checkout that shares the ledger and any wrapper that matches the old count line.
    - **Warnings lost.** Both runs deleted K6, the "Re-runs" bullets saying that figures can differ from those made before the fix. `new4` also dropped "Do not delete or recreate the ledger", part of K2, and `new3` merged its bullet without naming it. The first wording's runs lost no must-keep.

    anchors: row65, row67
69. [engineer-verified: "Ok adopt it"] After row 68's results, Fable (model output) advised one edit to step 2's changelog sentence. Asked about that advice, the engineer adopted it. In the final wording the sentence began "In the changelog, keep only each entry's first line". M6 now has "A changelog entry instead keeps only its first line, what users can no longer rely on, and any step they must take." Four check runs followed: `new9` and `new10` on #1650, and `new5` and `new6` on #1392. anchors: row68
70. [verified: `agent-reviews/trim-compare/match-pr1650-final2.md:3-14`, `match-pr1392-final2.md:3-8`; `pr1392-new5.md:11-19`, `:27-33`; `pr1392-new6.md:34-41`; `agent-reviews/trim-wording/pass-rule-pr1392.md:11-18`] What the four runs of the edited wording did:
    - **#1650.** `new9` and `new10` each deleted all five required cuts and kept must-keeps a-e. The match file does not report the key's architecture-note and changelog rules for this pair, so neither run is shown to pass the key.
    - **#1392, `new5`.** It lost K6 and half of K3, the half saying that a rerun without `--pr` does not retry. The match file understates the K3 loss as a trim: `new5` left only a pointer to that fact, and the key does not count a pointer. It kept K2 and trimmed K1.
    - **#1392, `new6`.** It kept K6, K2 and every other must-keep.
    - **#1392, cuts.** `new5` made 3 of 4 must-cuts and `new6` made 1 of 4. That is 4 of 8, against 5 of 8 before the edit.
    - Both #1392 runs kept the two steps row 68 names.
    - The edited wording has not run on #1495.

    anchors: row68, row69
71. [engineer-verified: "I think keep the edit. What does fable think"] Asked whether to keep or revert the edit after it failed its rule, the engineer favored keeping it and asked for Fable's view. Fable (model output) called keeping it defensible as a judgment call. It also advised that the PR say the edit failed its rule, and that no further wording round follow. This plan adopts both pieces of advice, and the quote covers neither. The session relayed Fable's view and went ahead on the engineer's lean. The engineer has not confirmed keeping the edit since, so Verification step 4 asks. — superseded by row74: the engineer has since confirmed keeping the edit anchors: row70, row73
74. [engineer-verified: "Yes"] Verification step 4 asked whether the engineer confirms keeping the edit to step 2's changelog sentence, and that this is the last wording round. The question named the two warnings run 5 lost, the lower #1392 cut count with the edit, and that the last-round advice is Fable's. The engineer answered "Yes". anchors: row71
72. [verified: the listing of `agent-reviews/trim-compare/`, whose match files cover only #1650, #1495 and #1392] The first wording's and old body's runs on #1635 and #1325 stay unjudged against their keys. The first wording's #1392 runs are judged (row 68). Row 45 holds the one #1325 loss this plan read directly. Neither PR has a run of the wording that ships. anchors: row45, row54
73. [unverified] By the session's account, the changelog-sentence edit had a rule fixed before its four runs, and it failed that rule. The rule came from Fable's recommendation (model output) and needed both #1392 runs to keep K6 and K2, so `new5`'s loss of K6 broke it. No saved file records the rule. What can be checked is narrower: K6 and K2 are must-keeps in `pass-rule-pr1392.md`, whose file date is 12 days before the runs. anchors: row69, row70

## Critical files

- `claude/.claude/agents/comment-discipline-reviewer.md`: M6 (after `:79`), M7 (`:267-269`) and M8 (after `:92`).
- `claude-skills/skills/code-review/SKILL.md`: M4 (`:402`).
- `claude-skills/skills/durable-text/SKILL.md`: M3 (`:45`).
- `CHANGELOG.md`: M5.

M3-M8 all sit uncommitted in the worktree, M6 in the edited wording. No implementation dispatch is left.

Projected diff: about 28 lines across these four files.

## Verification

1. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes with no test file edited (rows 14, 43).
   - The agent edit selects `test_agent_roster.py` and `test_review_dispatch_contracts.py`. `test_design_decision_files.py`, which also reads the agent body, runs in CI.
   - The `durable-text` edit selects `test_durable_text_skill.py`.
   - `code-review/SKILL.md` and `CHANGELOG.md` select no test, so the tests that read them run in CI. M4 keeps criterion 5's bold lead-in, the part `test_review_ledger_script.py:1899-1910` parses.
2. `/skill-review` passes on the `code-review/SKILL.md` and `durable-text/SKILL.md` diffs (hook-enforced).
3. **Comparison: done** (rows 15, 26, 30, 54, 66-73). No run of the pass is left to do.
   - **Runs:**
     - The final wording ran as `new7` and `new8` on #1650, and as `new3` and `new4` on both #1495 and #1392.
     - The edited wording, which ships, ran as `new9` and `new10` on #1650, and as `new5` and `new6` on #1392.
     - This step first listed only the final wording's #1650 and #1495 runs. The other six were added after the engineer asked for more input and adopted the edit (rows 67, 69).
     - The baseline is these earlier runs:
       - the old body: `old1` and `old2` on each PR;
       - the first wording: `new1` to `new4` on #1650, and `new1` and `new2` on both #1495 and #1392;
       - the verdict wording: `new5` and `new6` on #1650.
   - **Method:** in each run, a `general-purpose` agent at `model: sonnet` followed the agent body under test on one PR's diff. A folder outside the repository held the body, the diff and a plain copy of the PR's last commit (row 26). The #1392 diff held only `CHANGELOG.md`, `docs/pr-cost.md` and `docs/transcript-analysis.md`.
   - **Judging:** the match files in `agent-reviews/trim-compare/` hold the results, and rows 50, 66, 68 and 70 state them.
     - #1650 and #1392 follow `pass-rule-v6.md` and `pass-rule-pr1392.md` in `agent-reviews/trim-wording/`. An item counts as cut only when a finding deletes it whole, and #1650's item 4 only when the entire entry goes (row 59).
     - #1495 has no key. Its nine protected entries are at `docs/design-decisions/defect-class-exit-rule.md:81-83`, `:85`, `:90-92`, `:94` and `:98`, as of `06495e11`.
     - An improvement is claimed only when both runs of a wording show it and no first-wording run does. The full set of #1650's five cuts meets that. No result on #1495 or #1392 does.
   - **Stop** (row 31): it did not fire, because `new7` and `new8` each deleted all five of #1650's required cuts (row 66).
   - **The changelog-sentence edit's result:**
     - By the session's account, a rule fixed before the edit's four runs needed both #1392 runs to keep K6 and K2, and the edit failed it. No saved file records that rule (row 73).
     - `new5` lost two warnings the saved key says to keep: K6, that figures can differ on a re-run, and the half of K3 saying that a rerun without `--pr` does not retry (row 70).
     - The engineer leaned toward keeping the edit (row 71), and step 4 asks them to confirm. No further wording round follows.
   - **The PR description must say:**
     - What the bullet above holds, with the engineer's answer from step 4 in place of the lean.
     - The pass can still cut a changelog warning that is not phrased as a step. It did so in 3 of the 4 #1392 runs of the final and edited wordings: both before the edit and one of the two after it.
     - On #1392, the first wording made 6 of 8 required cuts, the final wording 5 of 8 before the edit, and the wording that ships 4 of 8. The old agent body made none.
     - On #1495, one of the two final-wording runs deleted all nine protected entries of a design record, and the other deleted one. Both old-body runs also deleted all nine, and no first-wording run did. The wording that ships has not run there.
     - On #1650, all four runs of the final and edited wordings made the five required cuts, which is not a pass against the key. Both final-wording runs failed its architecture-note rule, and the edited wording's runs were not judged on that rule.
     - One of those final-wording runs also lost two must-keeps: the synthetic record's observed origin, and the sentence that stops a docstring claiming every record is compared. Neither old-body run lost them, and both edited-wording runs kept them.
   - **Limits:**
     - Two runs per wording and PR cannot show a small effect or separate one from run noise. The edited wording's two #1392 runs made 3 and 1 of 4 required cuts.
     - The pass was tuned on #1650 (`pass-rule-v6.md:45`), and the closing paragraph's second sentence answers reasons that #1650 runs gave (row 61).
     - The final wording changed two places at once, so its runs cannot show which one made a difference (row 55).
     - The edited wording has not run on #1495, so what it does to a design record is inferred from the final wording's runs.
     - The first wording's and old body's runs on #1635 and #1325 stay unjudged. Of the first wording's runs outside #1650 and #1495, only the #1392 ones were judged (row 72).
     - No PR in the runs adds a migration guide. #1392 only extends an existing one, so that reach of the rule is close to untested (row 57).
     - The session attributes step 2's new rule to PR #1657, whose commit message states no policy (row 56).
     - A `general-purpose` run has Bash and the session's effort. The installed agent has only Read, Grep, Glob and Write, at `effort: high` (`comment-discipline-reviewer.md:2-6`).
     - The session that judged the runs knew which wording produced each one, and only the prompt kept a run inside its folder.
     - The runs do not measure M3 or M4 (G1), or what the pass costs in later review rounds.
   - **From here on,** a review finding that would change the text of M6, M7 or M8 goes to the engineer, because the change would ship wording no run has tested.
4. Before staging, the engineer confirms keeping the changelog-sentence edit, because their recorded words are a lean (row 71). The question names both warnings `new5` lost. A no brings this plan back for revision.
5. `/code-review` passes on the staged change. It runs `/agent-review` on the agent file, which must read the edited wording.
6. Before the commit, `sha256sum` of `comment-discipline-reviewer.md` still gives the hash that all four edited-wording runs' `body.md` files gave (the first 8 hex digits were `0b723182`). After it, `git diff --stat --merge-base origin/main` lists only the four Critical files and this plan.
7. `/ready-for-review` passes before the PR opens, and the PR description carries what step 3 says it must.

## Out of scope

- Any further wording round on the pass (rows 54, 71). That includes these changes:
  - a clause that protects a changelog warning not phrased as a step, which the edited wording can still cut (row 70);
  - an exemption for migration guides or design records (rows 57, 62, 66);
  - a clause that protects optional opt-outs (row 45);
  - a rule for which copy the pass keeps (row 44).
- Judging the #1635 and #1325 runs, and running the edited wording on #1495, #1635 or #1325 (row 72).
- Judging the edited wording's #1650 runs on the key's architecture-note and changelog rules, and correcting the match files (row 70).
- The pass on instruction files, skill and agent bodies, and plans (rows 25, 35, 36).
- The "keeping every fact" lines in `comment-discipline-reviewer.md`, except as M8 limits the first (rows 9, 34).
- A new agent, reference file or `/code-review` dispatch step for the pass (rows 28, 29).
- A committed fixture, hash pin or design record for the pass (rows 2, 3).
- A rule on what `/code-review` fixes add, so text can still grow during fixes (row 1).
- Text outside a diff, including existing rule copies and PR #1650's merged text (rows 7, 11).
- `claude/.claude/CLAUDE.md`, its `:99-100` included, and the rest of `durable-text/SKILL.md` (rows 12, 46).
- `code-writer.md` and `tighten-prose/SKILL.md` (row 42).
- Items 10, 12 and 12a (rows 13, 17, 26).
- The DEFER rules beyond M4, the durable-home sentence included (rows 40, 47).
